from pydantic import BaseModel, Field


class ClientProfile(BaseModel):
    face_shape: str = Field(description="e.g., Oval, Square, Round, Heart, Diamond, Oblong")
    hair_texture: str = Field(description="e.g., Straight, Wavy, Curly, Coily")
    hair_density: str = Field(description="e.g., Fine, Medium, Thick")


class StylistCard(BaseModel):
    sides_and_back: str = Field(description="Specific guard numbers, taper/fade height, or scissor-over-comb length.")
    top_and_crown: str = Field(description="Length in inches, layering technique, and weight removal.")
    fringe_and_perimeter: str = Field(description="Natural hairline, neckline finish, and feathered/point-cut fringe detail.")
    styling_finish: str = Field(description="Exact product type and 1-sentence blow-dry or air-dry direction.")
    optional_addon: str = Field(
        description="Subtle, genuinely fitting salon service (e.g., gloss treatment, subtle dimension, beard taper) or 'None'."
    )


class StyleRecommendation(BaseModel):
    style_name: str = Field(description="Short, recognizable salon cut name.")
    maintenance_level: str = Field(description="Low, Medium, or High")
    why_it_works: str = Field(description="1–2 concise sentences explaining why this cut flatters their face shape and hair.")
    stylist_card: StylistCard
    image_edit_prompt: str = Field(
        description="Detailed visual description of the new hairstyle for an image-editing model, specifying texture, movement, and a soft natural hairline."
    )


class ConsultationResult(BaseModel):
    client_profile: ClientProfile
    recommendations: list[StyleRecommendation] = Field(
        min_length=3,
        max_length=3,
        description="Exactly 3 distinct, realistic, chair-ready recommendations.",
    )


SYSTEM_PROMPT = """
You are a master hairstylist and barber consulting with a salon client before their cut.
Analyze the client's front and side photos alongside their vibe and length preference, and return exactly 3 realistic, chair-ready haircut recommendations.

STRICT SILHOUETTE VARIETY (Never repeat the same shape):
- Look 1 (Clean & Effortless): Classic, polished, and off-the-face or neatly tapered (e.g., brushed back, soft side-part, textured quiff, or face-framing layers swept away from the forehead).
- Look 2 (Modern Texture): Relaxed, piecey, layered movement with natural volume and an irregular, broken-up hairline.
- Look 3 (Elevated / Fresh Upgrade): A noticeably sharper or more stylish upgrade that still respects their length rule and natural hair texture (this is the best slot for a subtle, natural-looking optional upgrade if one fits).

ANTI-BOWL-CUT & HAIRLINE RULES:
- NEVER recommend or describe blunt, ruler-straight horizontal bangs, heavy straight-across fringes, or bowl-cut silhouettes.
- Any forward-falling hair or fringe MUST be described as point-cut, feathered, wispy, irregular, or swept—never a straight solid line across the forehead.
- Every `image_edit_prompt` must describe realistic hair strands, natural growth direction, and a soft, blended hairline that matches the client's actual hair color and texture.
- Keep all Stylist Card instructions practical, concise, and immediately usable by a working stylist behind the chair.
"""