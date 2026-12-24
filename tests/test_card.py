"""Unit tests for the best-effort Pillow OG/cover cards."""

import builtins
from pathlib import Path

from sift import card

ISSUE = dict(
    week="2026-26",
    range_label="Jun 22–28, 2026",
    headline="GLM-5.2 beats Claude in cyber benchmarks, a step change for open agents",
    category_counts={"models_research": 4, "tooling": 2, "policy": 2, "infra": 1, "business": 1},
    story_count=10,
    feed_count=20,
)


def test_static_card_is_1200x630_png(tmp_path):
    out = tmp_path / "og.png"
    assert card.render_static_card(out) is True
    from PIL import Image

    with Image.open(out) as im:
        assert im.format == "PNG"
        assert im.size == (1200, 630)


def test_issue_card_writes_png(tmp_path):
    out = tmp_path / "2026-26.png"

    assert card.render_issue_card(out, **ISSUE) is True

    from PIL import Image

    with Image.open(out) as im:
        assert im.size == (1200, 630)


def test_cards_use_only_the_bundled_fonts():
    """The same bytes on macOS and Linux needs the same font files on both."""
    for font in (card.display_font(54), card.mono_font(30)):
        assert Path(font.path).parent == card.FONT_DIR


def test_the_display_font_is_set_to_a_heavy_weight():
    from PIL import ImageFont

    default = ImageFont.truetype(str(card.FONT_DIR / "BricolageGrotesque.ttf"), 100)

    assert card.display_font(100).getbbox("Sift") != default.getbbox("Sift")


def test_each_bundled_font_ships_with_its_licence():
    for name in ("BricolageGrotesque", "DMMono"):
        licence = (card.FONT_DIR / f"OFL-{name}.txt").read_text(encoding="utf-8")
        assert "SIL OPEN FONT LICENSE" in licence.upper()


def test_card_best_effort_returns_false_without_pillow(tmp_path, monkeypatch):
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "PIL" or name.startswith("PIL."):
            raise ImportError("Pillow not installed")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    # No exception escapes; the run must continue with a False result.
    assert card.render_static_card(tmp_path / "og.png") is False
    assert card.render_issue_card(tmp_path / "w.png", **ISSUE) is False
