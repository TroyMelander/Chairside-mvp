import asyncio
import io
import os
from dataclasses import dataclass

from dotenv import load_dotenv
from google import genai
from google.genai import types
from PIL import Image, ImageOps

from prompts import ConsultationResult, SYSTEM_PROMPT

load_dotenv()

ANALYSIS_MODEL = "gemini-3.5-flash-lite"
MAX_AUTO_PREVIEWS = 3  # Set to 1 for lowest latency/cost; remaining looks get an on-demand button

_CACHED_IMAGE_MODELS: list[str] | None = None


@dataclass
class ConsultationOutput:
    result: ConsultationResult
    preview_images: list[Image.Image | None]
    preview_errors: list[str | None]
    image_model_used: str | None = None


def _get_client() -> genai.Client:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY not found. Check your .env file or Streamlit Secrets.")
    return genai.Client(api_key=api_key)


def _get_image_models(client: genai.Client) -> list[str]:
    """Discover Gemini image-editing models enabled on this API key (newest Flash first)."""
    global _CACHED_IMAGE_MODELS
    if _CACHED_IMAGE_MODELS is not None:
        return _CACHED_IMAGE_MODELS

    candidates: list[str] = []
    for m in client.models.list():
        name = (m.name or "").replace("models/", "")
        lower = name.lower()
        if "gemini" in lower and "image" in lower:
            candidates.append(name)

    flash_models = sorted([c for c in candidates if "flash" in c.lower()], reverse=True)
    other_models = sorted([c for c in candidates if "flash" not in c.lower()], reverse=True)
    _CACHED_IMAGE_MODELS = flash_models + other_models
    return _CACHED_IMAGE_MODELS


def _prepare_jpeg_bytes(image: Image.Image, max_size: int = 1024) -> bytes:
    """Fix mobile EXIF rotation, convert to RGB, and resize for fast API upload."""
    img = ImageOps.exif_transpose(image).convert("RGB")
    img.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    img.save(buffer, format="JPEG", quality=88)
    return buffer.getvalue()


def analyze_photos(
    client: genai.Client,
    front_bytes: bytes,
    side_bytes: bytes,
    vibe: str,
    length_pref: str,
) -> ConsultationResult:
    """Analyze front and side photos and return structured Stylist Cards."""
    user_prompt = (
        f"Client preferences:\n"
        f"- Vibe: {vibe}\n"
        f"- Length preference: {length_pref}\n\n"
        f"Image 1 is the front view. Image 2 is the side view. "
        f"Return exactly 3 distinct, realistic, chair-ready recommendations."
    )

    response = client.models.generate_content(
        model=ANALYSIS_MODEL,
        contents=[
            user_prompt,
            types.Part.from_bytes(data=front_bytes, mime_type="image/jpeg"),
            types.Part.from_bytes(data=side_bytes, mime_type="image/jpeg"),
        ],
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=ConsultationResult,
            temperature=0.4,
        ),
    )

    if response.parsed is not None:
        return response.parsed
    return ConsultationResult.model_validate_json(response.text)


async def _generate_single_preview(
    client: genai.Client,
    model_names: list[str],
    front_bytes: bytes,
    edit_prompt: str,
) -> tuple[Image.Image | None, str | None, str | None]:
    """Generate one virtual hair try-on image with flattering portrait lighting and soft bokeh."""
    if not model_names:
        return None, "No Gemini image-editing model is enabled on this API key.", None

    strict_prompt = (
        "Edit the hairstyle on the person in this photo to match the target hairstyle below.\n\n"
        "IDENTITY PRESERVATION:\n"
        "- Keep their exact facial features, bone structure, skin tone, eye gaze, facial expression, "
        "ears, neck, head angle, and clothing completely unchanged.\n\n"
        "HAIR REALISM:\n"
        "- Match their natural hair color and texture unless specified.\n"
        "- Avoid harsh, blunt, ruler-straight horizontal bangs, bowl-cut edges, or heavy helmet-like hairlines. "
        "Keep the hairline and any fringe feathered, point-cut, irregular, and naturally blended.\n\n"
        "PORTRAIT POLISH:\n"
        "- Balance the photo with soft, flattering, even natural daylight (neutralize harsh overhead glare or colored room lighting) "
        "and apply a gentle portrait-mode background blur (shallow depth of field) while keeping the original background recognizable. "
        "Output a crisp, realistic photograph.\n\n"
        f"Target hairstyle: {edit_prompt}"
    )

    last_error = "No image returned by the model."
    for model_name in model_names:
        try:
            response = await client.aio.models.generate_content(
                model=model_name,
                contents=[
                    strict_prompt,
                    types.Part.from_bytes(data=front_bytes, mime_type="image/jpeg"),
                ],
                config=types.GenerateContentConfig(
                    response_modalities=["TEXT", "IMAGE"],
                ),
            )

            if response.candidates and response.candidates[0].content:
                for part in response.candidates[0].content.parts:
                    if part.inline_data and part.inline_data.data:
                        return Image.open(io.BytesIO(part.inline_data.data)), None, model_name
            last_error = f"{model_name} returned text only (no image)."
        except Exception as e:
            last_error = f"{model_name}: {e}"
            if "404" not in str(e) and "NOT_FOUND" not in str(e):
                break

    return None, last_error, None


async def _generate_all_previews(
    client: genai.Client,
    model_names: list[str],
    front_bytes: bytes,
    prompts: list[str],
) -> tuple[list[Image.Image | None], list[str | None], str | None]:
    """Run up to MAX_AUTO_PREVIEWS virtual try-on edits concurrently."""
    count = min(MAX_AUTO_PREVIEWS, len(prompts))
    tasks = [
        _generate_single_preview(client, model_names, front_bytes, prompts[i])
        for i in range(count)
    ]
    results = await asyncio.gather(*tasks)

    previews: list[Image.Image | None] = [None] * len(prompts)
    errors: list[str | None] = [None] * len(prompts)
    model_used: str | None = None

    for i, (img, err, used) in enumerate(results):
        previews[i] = img
        errors[i] = err
        if used:
            model_used = used

    return previews, errors, model_used


def generate_single_look(
    front_image: Image.Image,
    edit_prompt: str,
) -> tuple[Image.Image | None, str | None]:
    """On-demand generator for a single tab if it wasn't auto-generated or failed."""
    client = _get_client()
    model_names = _get_image_models(client)
    front_bytes = _prepare_jpeg_bytes(front_image)
    img, err, _ = asyncio.run(
        _generate_single_preview(client, model_names, front_bytes, edit_prompt)
    )
    return img, err


def run_consultation(
    front_image: Image.Image,
    side_image: Image.Image,
    vibe: str,
    length_pref: str,
) -> ConsultationOutput:
    """Single entry point called by app.py."""
    client = _get_client()
    front_bytes = _prepare_jpeg_bytes(front_image)
    side_bytes = _prepare_jpeg_bytes(side_image)

    result = analyze_photos(
        client=client,
        front_bytes=front_bytes,
        side_bytes=side_bytes,
        vibe=vibe,
        length_pref=length_pref,
    )

    model_names = _get_image_models(client)
    edit_prompts = [rec.image_edit_prompt for rec in result.recommendations]
    previews, errors, model_used = asyncio.run(
        _generate_all_previews(client, model_names, front_bytes, edit_prompts)
    )

    return ConsultationOutput(
        result=result,
        preview_images=previews,
        preview_errors=errors,
        image_model_used=model_used,
    )