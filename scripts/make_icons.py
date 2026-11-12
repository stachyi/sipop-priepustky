"""Vygeneruje ikony PWA (lístok priepustky na modrom pozadí) do static/icons/.

Spustenie: python scripts/make_icons.py
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent.parent / "static" / "icons"
INK = (31, 78, 140)
WHITE = (255, 255, 255)
FONT = Path(r"C:\Windows\Fonts\arialbd.ttf")


def draw_icon(size: int, padding: float) -> Image.Image:
    """Modrý štvorec, v ňom biely lístok s perforáciou a písmenom P."""
    img = Image.new("RGB", (size, size), INK)
    d = ImageDraw.Draw(img)
    pad = int(size * padding)
    left, top, right, bottom = pad, int(size * 0.27), size - pad, int(size * 0.73)
    radius = int(size * 0.06)
    d.rounded_rectangle((left, top, right, bottom), radius=radius, fill=WHITE)

    # výrezy po stranách lístka a perforácia
    notch = int(size * 0.055)
    cut_x = left + int((right - left) * 0.36)
    for cy in (top, bottom):
        d.ellipse((cut_x - notch, cy - notch, cut_x + notch, cy + notch), fill=INK)
    dash = max(2, size // 40)
    y = top + notch + dash
    while y < bottom - notch - dash:
        d.rectangle(
            (cut_x - max(1, size // 128), y, cut_x + max(1, size // 128), y + dash), fill=INK
        )
        y += dash * 2

    font = ImageFont.truetype(str(FONT), int((bottom - top) * 0.62))
    text_x = (cut_x + right) // 2
    d.text((text_x, (top + bottom) // 2), "P", font=font, fill=INK, anchor="mm")
    d.ellipse(  # pečiatka v ľavej časti
        (left + (cut_x - left) // 2 - size // 14, (top + bottom) // 2 - size // 14,
         left + (cut_x - left) // 2 + size // 14, (top + bottom) // 2 + size // 14),
        outline=INK, width=max(2, size // 64),
    )  # fmt: skip
    return img


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    draw_icon(192, 0.14).save(OUT / "icon-192.png")
    draw_icon(512, 0.14).save(OUT / "icon-512.png")
    draw_icon(512, 0.22).save(OUT / "maskable-512.png")  # väčší okraj pre orezanie do kruhu
    draw_icon(180, 0.14).save(OUT / "apple-touch-icon.png")
    draw_icon(32, 0.08).save(OUT / "favicon.png")
    print("ikony hotové")


if __name__ == "__main__":
    main()
