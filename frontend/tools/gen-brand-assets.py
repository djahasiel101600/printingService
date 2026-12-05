#!/usr/bin/env python
"""Regenerate the brand assets the frontend serves from the master artwork.

``public/logo.png`` is the artwork the shop supplies. The browser should not
download a 1536x1024 master for a 28-pixel header slot, and a tab favicon needs a
square plate rather than a wide wordmark, so this script writes the derivatives
the app actually loads:

    public/brand/logo.png        full artwork, trimmed, transparent
    public/brand/logo-mark.png   the printer glyph alone, transparent
    public/brand/icon-{16,32,48}.png   glyph on a white plate (square)
    public/favicon.ico           the same plate at 16/32/48/64/128/256
    public/apple-touch-icon.png  180x180 plate, opaque like Apple requires

The plate is white because the artwork is drawn in navy ink: on a dark tab strip
or the header's blue band, transparent navy pixels disappear. White is the one
ground that always holds both inks.

Run it with the backend virtualenv, which carries Pillow:

    ../backend/.venv/Scripts/python.exe tools/gen-brand-assets.py [--preview]

``--preview`` also writes tools/.brand-preview.png, a contact sheet of every icon
size on light and dark grounds, for eyeballing before a commit.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw

FRONTEND = Path(__file__).resolve().parents[1]
MASTER = FRONTEND / "public" / "logo.png"
BRAND_DIR = FRONTEND / "public" / "brand"
ICO_PATH = FRONTEND / "public" / "favicon.ico"
APPLE_PATH = FRONTEND / "public" / "apple-touch-icon.png"
PREVIEW_PATH = FRONTEND / "tools" / ".brand-preview.png"

FULL_WIDTH = 640  # The widest slot is the hero lockup at ~320 CSS px, so 2x.
MARK_HEIGHT = 256  # The UI renders the mark at 40px at most, so 2x with room.
GLYPH_HEIGHT = 512  # Kept larger only so the 256px ICO frame stays crisp.
PLATE_SIZES = (16, 32, 48)
ICO_SIZES = (16, 32, 48, 64, 128, 256)
PLATE_INK = (255, 255, 255, 255)
PLATE_PAD = 0.09  # Share of the tile left clear around the glyph.
PNG_SAVE = {"optimize": True, "compress_level": 9}


def opaque_rows(image: Image.Image, threshold: int = 128) -> list[int]:
    """Per-row count of visible pixels, sampled on a 4px stride."""
    alpha = image.getchannel("A").load()
    width, height = image.size
    return [
        sum(1 for x in range(0, width, 4) if alpha[x, y] > threshold)
        for y in range(height)
    ]


def split_mark_and_wordmark(image: Image.Image) -> int:
    """Row where the artwork stops being the glyph and becomes the wordmark.

    The two blocks sit either side of a clear horizontal band, so the widest empty
    run *between* two rows that carry art is the boundary. Margins are excluded by
    construction: a lockup with no such band returns the full height, and the crop
    degenerates to the whole artwork, which is harmless.
    """
    rows = opaque_rows(image)
    content = [y for y, count in enumerate(rows) if count > 0]
    if not content:
        return image.size[1]
    top, bottom = content[0], content[-1]
    best_length, best_start, run_start = 0, bottom + 1, None
    for y in range(top, bottom + 1):
        if rows[y] == 0 and run_start is None:
            run_start = y
        elif rows[y] > 0 and run_start is not None:
            if y - run_start > best_length:
                best_length, best_start = y - run_start, run_start
            run_start = None
    return best_start if best_length > (bottom - top) * 0.02 else bottom + 1


def trimmed(image: Image.Image) -> Image.Image:
    box = image.getchannel("A").getbbox()
    return image.crop(box) if box else image


def scaled(image: Image.Image, height: int) -> Image.Image:
    """Resize to a height, keeping the artwork's own ratio."""
    return image.resize(
        (max(1, round(image.width * height / image.height)), height), Image.LANCZOS
    )


def plate(glyph: Image.Image, size: int) -> Image.Image:
    """Glyph centred on an opaque white square, sized for a tab or icon slot."""
    tile = Image.new("RGBA", (size, size), PLATE_INK)
    room = max(1, int(size * (1 - 2 * PLATE_PAD)))
    factor = min(room / glyph.width, room / glyph.height)
    scaled = glyph.resize(
        (max(1, round(glyph.width * factor)), max(1, round(glyph.height * factor))),
        Image.LANCZOS,
    )
    tile.alpha_composite(scaled, ((size - scaled.width) // 2, (size - scaled.height) // 2))
    return tile


def preview(glyph: Image.Image, paths: list[Path]) -> None:
    """Contact sheet: every generated icon on a light and a dark ground."""
    cell, gap = 96, 12
    columns = len(paths)
    sheet = Image.new("RGB", (columns * (cell + gap) + gap, (cell + gap) * 2 + 40), (245, 245, 245))
    draw = ImageDraw.Draw(sheet)
    draw.text((gap, 6), "light ground / dark ground (tab strip)", fill=(60, 60, 60))
    for index, path in enumerate(paths):
        icon = Image.open(path).convert("RGBA")
        for row, ground in enumerate(((238, 240, 244), (16, 32, 64))):
            x = gap + index * (cell + gap)
            y = 30 + row * (cell + gap)
            draw.rectangle([x, y, x + cell, y + cell], fill=ground)
            side = min(cell - 8, max(16, icon.width if path.suffix == ".png" else 48))
            shown = icon.resize((side, side), Image.LANCZOS)
            sheet.paste(shown, (x + (cell - side) // 2, y + (cell - side) // 2), shown)
    sheet.save(PREVIEW_PATH)
    print(f"preview -> {PREVIEW_PATH}")


def main() -> int:
    if not MASTER.exists():
        print(f"missing master: {MASTER}", file=sys.stderr)
        return 1
    BRAND_DIR.mkdir(parents=True, exist_ok=True)

    master = Image.open(MASTER).convert("RGBA")
    artwork = trimmed(master)
    mark = artwork.crop((0, 0, artwork.width, split_mark_and_wordmark(artwork)))
    mark = trimmed(mark)

    # `scaled` works from a height, so the height is the one that lands the width
    # on FULL_WIDTH.
    full = scaled(artwork, round(artwork.height * FULL_WIDTH / artwork.width))
    full_path = BRAND_DIR / "logo.png"
    full.save(full_path, **PNG_SAVE)

    glyph = scaled(mark, GLYPH_HEIGHT)
    mark_path = BRAND_DIR / "logo-mark.png"
    scaled(mark, MARK_HEIGHT).save(mark_path, **PNG_SAVE)

    written = [full_path, mark_path]
    for size in PLATE_SIZES:
        path = BRAND_DIR / f"icon-{size}.png"
        plate(glyph, size).save(path, **PNG_SAVE)
        written.append(path)

    ICO_PATH.write_bytes(_as_ico(glyph))
    written.append(ICO_PATH)
    plate(glyph, 180).convert("RGB").save(APPLE_PATH, **PNG_SAVE)
    written.append(APPLE_PATH)

    for path in written:
        print(f"{path.relative_to(FRONTEND)}: {path.stat().st_size / 1024:.1f} KB")
    print(f"master kept at {MASTER.relative_to(FRONTEND)}: {MASTER.stat().st_size / 1024:.1f} KB")

    if "--preview" in sys.argv:
        preview(glyph, written)
    return 0


def _as_ico(glyph: Image.Image) -> bytes:
    """Multi-size .ico so the tab is crisp from 16px to a 256px shortcut."""
    from io import BytesIO

    buffer = BytesIO()
    plate(glyph, 256).save(
        buffer, format="ICO", sizes=[(s, s) for s in ICO_SIZES], bitmap_format="png"
    )
    return buffer.getvalue()


if __name__ == "__main__":
    raise SystemExit(main())
