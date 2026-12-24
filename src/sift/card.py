"""Generate the static-raster OG / cover cards (1200×630 PNG).

Best-effort by design: any failure (Pillow not installed, no usable font, disk
error) is logged and returns False, so the weekly run never breaks — callers fall
back to the committed static ``docs/assets/og.png``. Pillow is imported lazily
inside the functions so a missing dependency surfaces as a caught ImportError."""

from __future__ import annotations

import logging
from pathlib import Path

from sift import theme

log = logging.getLogger("sift.card")

W, H = 1200, 630


def _rgb(hex_color: str) -> tuple[int, int, int]:
    value = hex_color.lstrip("#")
    return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))


# Colors come from the shared palette, so a palette switch restyles the share
# cards along with the site and the digest.
_PALETTE = theme.palette()
BG = _rgb(_PALETTE.bg)
ACCENT = _rgb(_PALETTE.accent)
INK = _rgb(_PALETTE.text)
MUTED = _rgb(_PALETTE.muted)
CAT_COLORS = {
    category: _rgb(color) for category, color in _PALETTE.categories.items()
}

# The site's own two faces (OFL, licences alongside), bundled so a card comes out
# the same on the Mac and on a Linux runner. System fonts are never consulted.
FONT_DIR = Path(__file__).resolve().parent / "fonts"
DISPLAY_WEIGHT = 700


def _load(name: str, size: int):
    from PIL import ImageFont

    # Basic layout: the optional shaping library differs between platforms.
    return ImageFont.truetype(str(FONT_DIR / name), size, layout_engine=ImageFont.Layout.BASIC)


def display_font(size: int):
    """Bricolage Grotesque, bold, with its optical size matched to the text."""
    font = _load("BricolageGrotesque.ttf", size)
    # Axis order in the file: optical size, weight, width.
    font.set_variation_by_axes([min(96, max(12, size)), DISPLAY_WEIGHT, 100])
    return font


def mono_font(size: int):
    return _load("DMMono-Regular.ttf", size)


def _wrap(draw, text: str, font, max_w: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for word in words:
        trial = (cur + " " + word).strip()
        if draw.textlength(trial, font=font) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def _base():
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, W, 12], fill=ACCENT)  # top accent rule
    draw.text((72, 60), "SIFT", font=display_font(132), fill=INK)
    return img, draw


def render_static_card(path: Path) -> bool:
    """Brand card for the prose pages and the universal fallback. Returns True
    on success, False (logged) on any failure."""
    try:
        img, draw = _base()
        draw.text(
            (76, 232),
            "Weekly AI signal — curated for one reader",
            font=display_font(44),
            fill=MUTED,
        )
        draw.text(
            (76, 520),
            "one Claude call  ·  everything else local & free",
            font=mono_font(30),
            fill=ACCENT,
        )
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        img.save(path, "PNG")
        return True
    except Exception:  # noqa: BLE001 - best-effort; caller falls back to committed og.png
        log.exception("Static OG card generation failed")
        return False


def render_issue_card(
    path: Path,
    *,
    week: str,
    range_label: str,
    headline: str,
    category_counts: dict[str, int],
    story_count: int,
    feed_count: int,
) -> bool:
    """Per-issue cover card (also the digest's og:image). Returns True on
    success, False (logged) on any failure."""
    try:
        img, draw = _base()
        draw.text(
            (76, 224),
            f"WEEK {week}  ·  {range_label}",
            font=mono_font(34),
            fill=ACCENT,
        )
        head_font = display_font(54)
        y = 300
        for line in _wrap(draw, headline, head_font, W - 150)[:3]:
            draw.text((76, y), line, font=head_font, fill=INK)
            y += 64
        # category-mix bar
        total = sum(category_counts.values()) or 1
        x, bar_y, bar_w = 76, 522, W - 152
        for cat, count in category_counts.items():
            seg = int(bar_w * count / total)
            if seg <= 0:
                continue
            draw.rectangle([x, bar_y, x + seg, bar_y + 26], fill=CAT_COLORS.get(cat, MUTED))
            x += seg
        draw.text(
            (76, 568),
            f"{story_count} stories  ·  {feed_count} feeds  ·  one Claude call",
            font=mono_font(28),
            fill=MUTED,
        )
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        img.save(path, "PNG")
        return True
    except Exception:  # noqa: BLE001 - best-effort
        log.exception("Issue OG card generation failed for %s", week)
        return False
