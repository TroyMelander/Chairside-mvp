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
IMAGE_MODEL = "gemini-2.5-flash-image"


@dataclass
class ConsultationOutput:
    result: ConsultationResult
    preview_images: list[Image.Image | None]


def _get_client() -> genai.Client:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY not found. Check your .env file or Streamlit Secrets.")
    return genai.Client(api_key=api_key)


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
        f"Return exactly 3 realistic, chair-ready recommendations."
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
    front_bytes: bytes,
    edit_prompt: str,
) -> Image.Image | None:
    """Generate one virtual hair try-on image preserving face and lighting."""
    strict_prompt = (
        "Edit ONLY the hair on the person in this photo. "
        "Keep their exact face, skin tone, facial expression, ears, clothing, "
        "head angle, lighting, and background completely unchanged.\n\n"
        f"Target hairstyle: {edit_prompt}"
    )

    response = await client.aio.models.generate_content(
        model=IMAGE_MODEL,
        contents=[
            strict_prompt,
            types.Part.from_bytes(data=front_bytes, mime_type="image/jpeg"),
        ],
        config=types.GenerateContentConfig(
            response_modalities=["IMAGE"],
        ),
    )

    if not response.candidates:
        return None

    for part in response.candidates[0].content.parts:
        if part.inline_data and part.inline_data.data:
            return Image.open(io.BytesIO(part.inline_data.data))
    return None


async def _generate_all_previews(
    client: genai.Client,
    front_bytes: bytes,
    prompts: list[str],
) -> list[Image.Image | None]:
    """Run all 3 virtual try-on edits concurrently."""
    tasks = [
        _generate_single_preview(client, front_bytes, prompt)
        for prompt in prompts
    ]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    previews: list[Image.Image | None] = []
    for item in results:
        if isinstance(item, Image.Image):
            previews.append(item)
        else:
            print("Image generation error:", item)
            previews.append(None)
    return previews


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

    edit_prompts = [rec.image_edit_prompt for rec in result.recommendations]
    previews = asyncio.run(_generate_all_previews(client, front_bytes, edit_prompts))

    return ConsultationOutput(result=result, preview_images=previews)