from pathlib import Path
from PIL import Image

QR_FILE = "Chairside-QR.png"

# (card_input, output_file, qr_width_ratio, y_center_ratio)
CARDS = [
    ("card_4x6.jpeg", "print_ready_4x6.jpeg", 0.48, 0.525),
    ("card_3x3.jpeg", "print_ready_3x3.jpeg", 0.48, 0.50),
]


def stamp_card(
    qr_path: str,
    card_path: str,
    output_path: str,
    width_ratio: float,
    y_ratio: float,
) -> None:
    if not Path(card_path).exists():
        print(f"Skipped {card_path} (file not found)")
        return

    card = Image.open(card_path).convert("RGBA")
    qr = Image.open(qr_path).convert("RGBA")

    w, h = card.size
    qr_size = int(w * width_ratio)
    qr_resized = qr.resize((qr_size, qr_size), Image.Resampling.LANCZOS)

    x = (w - qr_size) // 2
    y = int(h * y_ratio) - (qr_size // 2)

    # Use qr_resized as its own alpha mask in case the PNG has transparent corners
    card.paste(qr_resized, (x, y), qr_resized)
    card.convert("RGB").save(output_path, format="PNG", dpi=(300, 300))
    print(f"Saved {output_path} ({w}x{h}px)")


if __name__ == "__main__":
    if not Path(QR_FILE).exists():
        raise FileNotFoundError(f"Put {QR_FILE} in the same folder as stamp_qr.py")

    for src, dst, w_ratio, y_ratio in CARDS:
        stamp_card(QR_FILE, src, dst, w_ratio, y_ratio)