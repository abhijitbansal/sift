"""The home page's falling-items scene: its data and its still image."""

from __future__ import annotations

import gzip
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from sift import scene, theme
from sift.archive import ItemRecord, WeekItems

BUNDLE = Path(scene.__file__).parent / "web" / "fall.bundle.js"
SVG = "{http://www.w3.org/2000/svg}"


def _digest(count: int = 3) -> dict:
    categories = list(theme.CATEGORY_LABELS)
    return {
        "week": "2026-51",
        "stories": [
            {"title": f"Story {n}", "category": categories[n % 5], "links": []}
            for n in range(count)
        ],
    }


def _items(*stories: int | None) -> WeekItems:
    records = tuple(
        ItemRecord(f"Item {n}", f"https://a.test/{n}", "Feed", None, None, story)
        for n, story in enumerate(stories)
    )
    return WeekItems("2026-51", records)


@pytest.fixture
def pal():
    return theme.palette()


def test_one_block_per_item_in_order():
    data = scene.scene_data(_digest(), _items(1, None, 2, 2, None, 3))
    assert data["blocks"] == [1, 0, 2, 2, 0, 3]


def test_counts_come_from_the_items():
    data = scene.scene_data(_digest(), _items(1, None, 2, 2, None, 3))
    assert (data["total"], data["joined"], data["fell"]) == (6, 4, 2)


def test_stories_carry_their_category_in_rank_order():
    data = scene.scene_data(_digest(2), _items(1, 2))
    assert data["stories"] == ["models_research", "tooling"]


def test_an_item_naming_an_unknown_story_counts_as_fallen():
    assert scene.scene_data(_digest(2), _items(1, 9, 2))["blocks"] == [1, 0, 2]


def test_a_story_without_items_still_lands():
    data = scene.scene_data(_digest(3), _items(1, None))
    assert len(data["stories"]) == 3


def test_poster_draws_every_item_and_story(pal):
    data = scene.scene_data(_digest(), _items(1, None, 2, 2, None, 3))
    root = ET.fromstring(scene.poster_svg(data, pal))
    groups = {g.get("class"): g for g in root.iter(f"{SVG}g") if g.get("class")}
    assert len(groups["items"]) == 6
    assert len(groups["stories"]) == 3


def test_poster_is_deterministic(pal):
    data = scene.scene_data(_digest(), _items(1, None, 2))
    assert scene.poster_svg(data, pal) == scene.poster_svg(data, pal)


def test_poster_stays_inside_its_viewbox_for_a_busy_week(pal):
    data = scene.scene_data(_digest(10), _items(*([None] * 110 + list(range(1, 11)))))
    root = ET.fromstring(scene.poster_svg(data, pal))
    _, _, width, height = map(float, root.get("viewBox").split())
    for polygon in root.iter(f"{SVG}polygon"):
        for pair in polygon.get("points").split():
            x, y = map(float, pair.split(","))
            assert 0 <= x <= width and 0 <= y <= height


def test_section_reads_completely_without_javascript(pal):
    html = scene.section_html(_digest(), _items(1, None, 2, 2, None, 3), pal)
    assert "6 new items" in html
    assert "3 stories" in html
    assert "2 fell through" in html
    assert "<svg" in html


def test_section_offers_a_way_past_the_animation(pal):
    html = scene.section_html(_digest(), _items(1), pal)
    assert re.search(r'<a [^>]*href="#stories"[^>]*>Skip to stories</a>', html)


def test_section_embeds_only_numbers_and_categories(pal):
    digest = _digest()
    digest["stories"][0]["title"] = "</script><script>alert(1)</script>"
    html = scene.section_html(digest, _items(1, None), pal)
    assert "alert(1)" not in html
    raw = re.search(r'<script type="application/json"[^>]*>(.*?)</script>', html, re.S)
    assert json.loads(raw.group(1))["blocks"] == [1, 0]


def test_a_week_with_no_items_has_no_section(pal):
    assert scene.section_html(_digest(), None, pal) == ""
    assert scene.section_html(_digest(), _items(), pal) == ""


def test_the_built_scene_fits_its_budget():
    assert len(gzip.compress(BUNDLE.read_bytes(), 9)) <= 200 * 1024


def test_an_unknown_category_cannot_break_the_build_or_the_page():
    digest = {"week": "2026-26", "stories": [{"category": "</script><script>alert(1)"}]}
    items = WeekItems("2026-26", (ItemRecord("t", "https://e.com", "s", None, 0, 1),))
    html = scene.section_html(digest, items, theme.palette())
    assert "alert(1)" not in html
