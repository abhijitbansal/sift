"""The home page's scroll scene: this week's items falling through the sieve.

The page is complete without it. This module writes the section's text, a still
image, and the small data block that ``web/fall.bundle.js`` animates. The built
script comes from ``scene/fall.js``; rebuild it with ``npm run build`` there.
"""

from __future__ import annotations

import random

from sift import iso, theme
from sift.archive import WeekItems
from sift.chrome import script_json
from sift.theme import Palette

_WIDTH, _HEIGHT = 900, 760
_ORIGIN = (_WIDTH / 2, 470)
_PLANE_EXTENT = 170
_STORY_SIZE = 34
_ITEM_SIZE = (11, 19)


def scene_data(digest: dict, items: WeekItems) -> dict:
    """What the animation needs. ``blocks`` holds, per item in archive order,
    the 1-based rank of the story it joined, or 0 if it fell through."""
    stories = [
        category if (category := story["category"]) in theme.CATEGORY_LABELS else "models_research"
        for story in digest["stories"]
    ]
    blocks = [
        item.story if item.story and item.story <= len(stories) else 0
        for item in items.items
    ]
    fell = blocks.count(0)
    return {
        "week": items.week,
        "total": len(blocks),
        "joined": len(blocks) - fell,
        "fell": fell,
        "stories": stories,
        "blocks": blocks,
    }


def _material(category: str) -> str:
    return f"cat-{category.replace('_', '-')}"


def _item_cubes(data: dict, pal: Palette) -> str:
    """The week's items, hovering over the sieve in a loose cloud."""
    rng = random.Random(data["week"])
    ox, oy = _ORIGIN
    spread = _PLANE_EXTENT - 14
    cubes = []
    for rank in data["blocks"]:
        size = rng.uniform(*_ITEM_SIZE)
        x, y = (rng.uniform(-spread, spread - size) for _ in range(2))
        z = rng.uniform(34, 235)
        if rank:
            category = data["stories"][rank - 1]
            color, material = pal.categories[category], _material(category)
        else:
            shade = rng.randrange(len(pal.noise))
            color, material = pal.noise[shade], f"noise-{shade}"
        cubes.append((x + y, z, iso.cube(x, y, z, size, color, ox, oy, material=material)))
    cubes.sort(key=lambda cube: cube[:2])
    return "".join(f"<g>{cube}</g>" for _, _, cube in cubes)


def _story_cubes(data: dict, pal: Palette) -> str:
    """The stories that got through, in rank order, five to a row."""
    ox, oy = _ORIGIN
    gap = _STORY_SIZE * 1.7
    cubes = []
    for index, category in enumerate(data["stories"]):
        row, column = divmod(index, 5)
        x = (column - 2) * gap - _STORY_SIZE / 2
        y = (row - 0.5) * gap - _STORY_SIZE / 2
        cubes.append(
            iso.cube(
                x, y, -190, _STORY_SIZE, pal.categories[category], ox, oy,
                material=_material(category),
            )
        )
    return "".join(f"<g>{cube}</g>" for cube in cubes)


def poster_svg(data: dict, pal: Palette) -> str:
    """The still image: shown before the 3D loads, and instead of it."""
    ox, oy = _ORIGIN
    label = (
        f"{data['total']} items above a sieve; "
        f"{len(data['stories'])} stories come out below."
    )
    plane = iso.mesh_plane(
        0, _PLANE_EXTENT, pal, ox, oy, edge=pal.accent, cells=8,
        fill_alpha=0.10, line_alpha=0.34,
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {_WIDTH} {_HEIGHT}" '
        f'role="img" aria-label="{label}">'
        f'<g class="stories">{_story_cubes(data, pal)}</g>'
        f'<g class="plane">{plane}</g>'
        f'<g class="items">{_item_cubes(data, pal)}</g></svg>'
    )


def section_html(digest: dict, items: WeekItems | None, pal: Palette) -> str:
    """The whole section, or nothing for a week with no recorded items."""
    if items is None or not items.items:
        return ""
    data = scene_data(digest, items)
    stories = len(data["stories"])
    steps = (
        (f"{data['total']} new items", "What the feeds published this week, once repeats are removed."),
        ("One read", "Claude scores each item against a written interest profile."),
        (f"{data['fell']} fell through", "Ranked below the cut. They are listed after the stories."),
        (f"{stories} stories", f"Built from the {data['joined']} items that made it."),
    )
    captions = "".join(
        f'<li><strong>{head}</strong><span>{text}</span></li>' for head, text in steps
    )
    payload = script_json(data)
    return (
        '<section class="fall" id="fall" aria-label="How this week was sifted">\n'
        '<div class="fall-stage">\n'
        f'<div class="fall-art">{poster_svg(data, pal)}</div>\n'
        f'<ol class="fall-steps">{captions}</ol>\n'
        '<a class="fall-skip" href="#stories">Skip to stories</a>\n'
        "</div>\n"
        f'<script type="application/json" id="fall-data">{payload}</script>\n'
        "</section>\n"
        f"{SCRIPT_TAG}\n"
    )


SCRIPT_TAG = '<script type="module" src="assets/fall.bundle.js"></script>'

# Pinning is applied by the script, never by default, so a page whose script
# fails or is blocked reads as an ordinary section.
CSS = """
.fall { position: relative; margin: 2.5rem calc(50% - 50vw); }
.fall-stage { position: relative; display: grid; gap: 1.5rem; justify-items: center;
  padding: 0 2rem 2rem; }
.fall-art { width: min(100%, 40rem); }
.fall-art svg { display: block; width: 100%; height: auto; }
.fall-steps { list-style: none; margin: 0; padding: 0; max-width: 72rem; width: 100%;
  display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 1.5rem; }
.fall-steps li { margin: 0; }
.fall-steps strong { display: block; font-family: var(--display); font-weight: 600;
  font-size: clamp(1.4rem, 2.6vw, 2.1rem); letter-spacing: -.03em; line-height: 1.05;
  color: var(--text); }
.fall-steps span { display: block; margin-top: .5rem; color: var(--text-2); }
.fall-skip { display: inline-flex; align-items: center; min-height: 44px; padding: 0 1rem;
  border-radius: 12px; font-weight: 600; color: var(--text); background: var(--bg-2);
  border: 1px solid var(--line-2); }

.fall.is-live { height: 420vh; margin-top: 0; margin-bottom: 0; }
.is-live .fall-stage { position: sticky; top: 0; height: 100vh; height: 100svh;
  display: block; padding: 0; overflow: hidden; }
.is-live .fall-art { position: absolute; inset: 0; width: 100%;
  -webkit-mask-image: linear-gradient(transparent, #000 16%);
  mask-image: linear-gradient(transparent, #000 16%); }
.is-live .fall-art svg { width: 100%; height: 100%; transition: opacity .4s; }
.is-live.is-ready .fall-art svg { opacity: 0; }
.fall canvas { position: absolute; inset: 0; width: 100%; height: 100%; opacity: 0;
  transition: opacity .4s; }
.is-ready canvas { opacity: 1; }
.fall-number { position: absolute; left: 0; top: 0; display: grid; place-items: center;
  width: 44px; height: 44px; margin: -22px 0 0 -22px; font-family: var(--display);
  font-weight: 700; font-size: 1.35rem; color: var(--bg); }
.fall-number:hover { color: var(--bg); text-decoration: underline; }
.is-live .fall-steps { position: absolute; left: max(2rem, calc(50% - 36rem + 2rem));
  bottom: 14vh; width: min(22rem, calc(100% - 4rem)); display: block; }
.is-live .fall-steps li { position: absolute; left: 0; bottom: 0; opacity: 0;
  transition: opacity .3s; }
.is-live .fall-steps li.is-on { opacity: 1; }
.is-live .fall-steps strong { font-size: clamp(2.2rem, 5vw, 4rem); letter-spacing: -.045em; }
.is-live .fall-skip { position: absolute; right: max(2rem, calc(50% - 36rem + 2rem));
  bottom: 2rem; }
@media (max-width: 60rem) {
  .fall-steps { grid-template-columns: 1fr 1fr; }
  .is-live .fall-steps { bottom: 6.5rem; }
}
@media (max-width: 40rem) {
  .fall-stage { padding: 0 1.25rem 1.5rem; }
  .is-live .fall-steps, .is-live .fall-skip { left: 1.25rem; }
  .is-live .fall-skip { right: auto; bottom: 1.25rem; }
}
"""
