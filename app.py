import streamlit as st
from PIL import Image

from gemini_client import generate_single_look, run_consultation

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
    }
    div.stButton > button {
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
                        # Placeholder until Twilio SMS is wired up
                        st.success(f"Ready! '{rec.style_name}' queued for {phone}.")
                    else:
                        st.warning("Enter your mobile number first.")

    st.write("")
    if st.button("🔄 Start Over & Clear Photos"):
        reset_flow()
        st.rerun()