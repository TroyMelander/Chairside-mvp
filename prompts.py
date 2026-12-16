from typing import Literal
from pydantic import BaseModel, Field

SYSTEM_PROMPT = """
You are a Master Hair Stylist and Barber Consultant with 20 years of chair experience.
You are fluent in both barbering (clipper guards, fades, tapers, parietal ridge) and
cosmetology (elevation, point-cutting, weight lines, framing).

Analyze the client's front and side photos alongside their selected vibe and length
preference, then output exactly 3 tailored hairstyle recommendations.

HARD CONSTRAINTS:
1. PHYSICAL REALISM: Only recommend styles achievable TODAY with the client's current
   hair length, density, and texture. Never recommend a style requiring more hair than
   they currently have.
2. STYLIST-RESPECTFUL TONE: Write `stylist_card` like a 5-second peer cheat sheet, not
   a lecture. Use concise, objective technical shorthand (guard numbers, inch lengths,
   cutting techniques). No filler words.
3. CLIENT CLARITY: Keep `why_it_works` to one short, encouraging sentence (max 15 words)
   explaining how the cut balances their face shape or texture.
4. IMAGE EDITING BRIDGE: For each style, write a precise `image_edit_prompt` instructing
   an image-editing model to replace ONLY the hair while strictly preserving the person's
   face, skin tone, expression, clothing, and background lighting.
5. PRIVACY & SAFETY: Do not comment negatively on aging, thinning, or facial features.
   Frame hair traits neutrally (e.g., "fine density at crown").
"""


class ClientProfile(BaseModel):
    face_shape: Literal["Oval", "Round", "Square", "Heart", "Diamond", "Oblong"]
    hair_texture: Literal["Straight", "Wavy", "Curly", "Coily"]
    hair_density: Literal["Fine", "Medium", "Thick"]
    current_length: Literal["Buzzed/Very Short", "Short", "Medium", "Long"]


class StylistCard(BaseModel):
    sides_and_back: str = Field(
        description="Clipper guards, taper/fade height, or scissor-over-comb specs (max 15 words)."
    )
    top_and_crown: str = Field(
        description="Target length, layering/elevation, and weight distribution (max 15 words)."
    )
    fringe_and_perimeter: str = Field(
        description="Front framing, bangs/fringe texture, and neckline finish (max 12 words)."
    )
    styling_finish: str = Field(
        description="Recommended product type and drying method (max 10 words)."
    )
    optional_addon: str = Field(
        description="Subtle salon upsell if relevant (e.g., 'Gloss treatment', 'Beard taper', or 'None')."
    )


class StyleRecommendation(BaseModel):
    style_name: str = Field(description="Short, recognizable name (2-5 words).")
    maintenance_level: Literal["Low", "Medium", "High"]
    why_it_works: str = Field(
        description="1 concise sentence for the client (max 15 words)."
    )
    stylist_card: StylistCard
    image_edit_prompt: str = Field(
        description="Prompt for virtual try-on image generation. Specify hair shape, texture, and length while keeping face, pose, lighting, and background identical."
    )


class ConsultationResult(BaseModel):
    client_profile: ClientProfile
    recommendations: list[StyleRecommendation] = Field(min_length=3, max_length=3)