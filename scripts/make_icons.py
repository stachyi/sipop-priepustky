"""Vygeneruje ikony PWA zo znaku internátu (static/img/sipop-znak.png) do static/icons/.

Zdroj loga: www.sipop.sk (Školský internát, Karpatská 9, Poprad).
Spustenie: python scripts/make_icons.py
"""

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
EMBLEM = ROOT / "static" / "img" / "sipop-znak.png"
OUT = ROOT / "static" / "icons"
WHITE = (255, 255, 255, 255)


def icon(size: int, padding: float) -> Image.Image:
    """Biely štvorec so znakom v strede; `padding` = okraj v pomere k veľkosti."""
    canvas = Image.new("RGBA", (size, size), WHITE)
    inner = round(size * (1 - 2 * padding))
    emblem = Image.open(EMBLEM).convert("RGBA").resize((inner, inner), Image.Resampling.LANCZOS)
    offset = (size - inner) // 2
    canvas.alpha_composite(emblem, (offset, offset))
    return canvas.convert("RGB")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    icon(192, 0.06).save(OUT / "icon-192.png")
    icon(512, 0.06).save(OUT / "icon-512.png")
    icon(512, 0.16).save(OUT / "maskable-512.png")  # väčší okraj pre orezanie do kruhu
    icon(180, 0.08).save(OUT / "apple-touch-icon.png")
    icon(32, 0.02).save(OUT / "favicon.png")
    print("icons ok")


if __name__ == "__main__":
    main()
