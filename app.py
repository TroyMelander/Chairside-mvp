import io
import os
import re

import streamlit as st
from dotenv import load_dotenv
from PIL import Image
from twilio.rest import Client
from PIL import Image, ImageOps

from gemini_client import generate_single_look, run_consultation

load_dotenv()

st.set_page_config(
    page_title="Chairside AI",
    page_icon="✂️",
    layout="centered",
    initial_sidebar_state="collapsed",
)

# Clean, thumb-friendly mobile styling
st.markdown(
    """
    <style>
    #MainMenu, footer, header {visibility: hidden;}
    .block-container {
        max-width: 480px;
        padding-top: 1.5rem;
        padding-bottom: 3rem;
        .camera-tip {
        background-color: #f6f5f2;
        border: 1px solid #e5e2dc;
        color: #333333;
        padding: 0.6rem 0.85rem;
        border-radius: 10px;
        font-size: 0.85rem;
        margin-bottom: 1rem;
}
    }
    div.stButton > button,
    div.stDownloadButton > button {
        width: 100%;
        border-radius: 12px;
        padding: 0.75rem 1rem;
        font-weight: 600;
    }
    .privacy-badge {
        background-color: rgba(46, 125, 50, 0.12);
        color: #2e7d32;
        padding: 0.4rem 0.75rem;
        border-radius: 8px;
        font-size: 0.82rem;
        text-align: center;
        margin-bottom: 1.25rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# Initialize session state
defaults = {
    "step": 1,
    "vibe": "Trending",
    "length_pref": "Keep Length",
    "front_image": None,
    "output": None,
}
for key, val in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = val

# Optional salon branding from QR URL (e.g., ?salon=Sunset+Clipps)
salon_name = st.query_params.get("salon", "Sunset Clipps")

st.markdown(f"### ✂️ {salon_name} · Style Preview")
st.markdown(
    '<div class="privacy-badge">🔒 Zero Face Storage — Photos are never saved or sold.</div>',
    unsafe_allow_html=True,
)


def reset_flow() -> None:
    st.session_state.step = 1
    st.session_state.front_image = None
    st.session_state.output = None


def _image_to_jpeg_bytes(img: Image.Image) -> bytes:
    """Convert PIL image to JPEG bytes for 1-tap mobile download."""
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def send_look_sms(raw_phone: str, salon: str, rec) -> None:
    """Send the selected Stylist Technical Card via Twilio SMS."""
    digits = re.sub(r"\D", "", raw_phone)
    if len(digits) == 10:
        to_number = f"+1{digits}"
    elif len(digits) == 11 and digits.startswith("1"):
        to_number = f"+{digits}"
    else:
        raise ValueError("Enter a valid 10-digit US mobile number.")

    sid = os.getenv("TWILIO_ACCOUNT_SID")
    token = os.getenv("TWILIO_AUTH_TOKEN")
    from_number = os.getenv("TWILIO_FROM_NUMBER")
    if not all([sid, token, from_number]):
        raise ValueError("Twilio credentials missing in .env or Streamlit Secrets.")

    card = rec.stylist_card
    addon_line = (
        f"\n- Optional Upgrade: {card.optional_addon}"
        if card.optional_addon and card.optional_addon.lower() != "none"
        else ""
    )

    body = (
        f"{salon} · Your Style Preview\n"
        f"Look: {rec.style_name} ({rec.maintenance_level} maint.)\n\n"
        f"Show Your Stylist:\n"
        f"- Sides & Back: {card.sides_and_back}\n"
        f"- Top & Crown: {card.top_and_crown}\n"
        f"- Front & Neck: {card.fringe_and_perimeter}\n"
        f"- Finish: {card.styling_finish}"
        f"{addon_line}"
    )

    client = Client(sid, token)
    client.messages.create(body=body, from_=from_number, to=to_number)


# ------------------------------------------------------------------
# SCREEN 1: VIBE & LENGTH PILLS
# ------------------------------------------------------------------
if st.session_state.step == 1:
    st.caption("STEP 1 OF 3 · PICK YOUR DIRECTION")

    vibe = st.pills(
        "What's the vibe today?",
        options=["Keep It Clean", "Trending", "Fresh Change"],
        default=st.session_state.vibe,
    )
    length_pref = st.pills(
        "Length rule",
        options=["Keep Length", "Go Shorter"],
        default=st.session_state.length_pref,
    )

    st.write("")
    if st.button(
        "Next: Snap 2 Quick Photos →",
        type="primary",
        disabled=not (vibe and length_pref),
    ):
        st.session_state.vibe = vibe
        st.session_state.length_pref = length_pref
        st.session_state.step = 2
        st.rerun()


# ------------------------------------------------------------------
# SCREEN 2: FRONT & SIDE PHOTO CAPTURE
# ------------------------------------------------------------------
elif st.session_state.step == 2:
    st.caption("STEP 2 OF 3 · TWO QUICK ANGLES")

    input_mode = st.segmented_control(
        "Photo method",
        options=["Camera", "Upload"],
        default="Camera",
        label_visibility="collapsed",
    )

    if input_mode == "Camera":
        front_file = st.camera_input("1. Front view (look straight ahead)")
        side_file = st.camera_input("2. Side profile (turn head slightly)")
    else:
        front_file = st.file_uploader("1. Upload front photo", type=["jpg", "jpeg", "png"])
        side_file = st.file_uploader("2. Upload side profile photo", type=["jpg", "jpeg", "png"])

    st.write("")
    col1, col2 = st.columns([1, 2])
    with col1:
        if st.button("← Back"):
            st.session_state.step = 1
            st.rerun()
    with col2:
        generate_clicked = st.button(
            "Preview My 3 Looks ✨",
            type="primary",
            disabled=not (front_file and side_file),
        )

    if generate_clicked and front_file and side_file:
        front_img = Image.open(front_file)
        side_img = Image.open(side_file)

        with st.spinner("Analyzing face shape & generating tailored looks..."):
            try:
                st.session_state.front_image = front_img
                st.session_state.output = run_consultation(
                    front_image=front_img,
                    side_image=side_img,
                    vibe=st.session_state.vibe,
                    length_pref=st.session_state.length_pref,
                )
                st.session_state.step = 3
                st.rerun()
            except Exception as e:
                st.error(f"Couldn't generate previews right now: {e}")


# ------------------------------------------------------------------
# SCREEN 3: RESULTS & STYLIST TECHNICAL CARD
# ------------------------------------------------------------------
elif st.session_state.step == 3:
    output = st.session_state.output
    if output is None:
        reset_flow()
        st.rerun()

    profile = output.result.client_profile
    recs = output.result.recommendations
    previews = output.preview_images

    st.caption(
        f"DETECTED: {profile.face_shape} Face · {profile.hair_texture} · {profile.hair_density} Density"
    )

    tab_labels = [f"Look {i + 1}" for i in range(len(recs))]
    tabs = st.tabs(tab_labels)

    for i, tab in enumerate(tabs):
        rec = recs[i]
        card = rec.stylist_card
        img = previews[i] if i < len(previews) else None
        err = output.preview_errors[i] if i < len(output.preview_errors) else None

        with tab:
            if img is not None:
                st.image(img, use_container_width=True)
                safe_name = re.sub(r"[^a-z0-9]+", "_", rec.style_name.lower()).strip("_")
                st.download_button(
                    label="💾 Save Preview Photo",
                    data=_image_to_jpeg_bytes(img),
                    file_name=f"{safe_name or f'look_{i + 1}'}.jpg",
                    mime="image/jpeg",
                    key=f"download_{i}",
                )
            else:
                if err:
                    st.warning(f"Preview unavailable: {err}")
                if st.session_state.front_image is not None:
                    if st.button(f"✨ Generate Preview for Look {i + 1}", key=f"gen_{i}"):
                        with st.spinner("Generating hair preview..."):
                            new_img, new_err = generate_single_look(
                                st.session_state.front_image,
                                rec.image_edit_prompt,
                            )
                            output.preview_images[i] = new_img
                            output.preview_errors[i] = new_err
                            st.rerun()

            st.markdown(f"#### {rec.style_name}")
            st.caption(f"Maintenance: **{rec.maintenance_level}**")
            st.write(rec.why_it_works)

            with st.container(border=True):
                st.markdown("**📋 Show Your Stylist**")
                st.markdown(f"- **Sides & Back:** {card.sides_and_back}")
                st.markdown(f"- **Top & Crown:** {card.top_and_crown}")
                st.markdown(f"- **Front & Neck:** {card.fringe_and_perimeter}")
                st.markdown(f"- **Finish:** {card.styling_finish}")
                if card.optional_addon and card.optional_addon.lower() != "none":
                    st.markdown(f"- **Optional Upgrade:** {card.optional_addon}")

            with st.expander("📲 Text this look + stylist notes to my phone"):
                phone = st.text_input(
                    "Mobile number",
                    placeholder="(619) 555-0199",
                    key=f"phone_{i}",
                )
                if st.button("Send My Look", key=f"send_{i}", type="primary"):
                    if phone.strip():
                        try:
                            send_look_sms(phone, salon_name, rec)
                            st.success(f"Sent! Check your texts for '{rec.style_name}'.")
                        except Exception as e:
                            st.error(f"Couldn't send text: {e}")
                    else:
                        st.warning("Enter your mobile number first.")

    st.write("")
    if st.button("🔄 Start Over & Clear Photos"):
        reset_flow()
        st.rerun()