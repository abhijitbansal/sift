"""Small archives for the site tests, written through the real archive module."""

from pathlib import Path

from sift import archive, site
from sift.config import Config, Feed

REPO = Path(__file__).resolve().parents[1]


def make_cfg(*feeds):
    return Config(
        feeds=feeds or (Feed("Feed One", "https://f.example/rss", None, 1.0),),
        model="m",
        max_items_per_digest=10,
        interest_profile="x",
        site_url="https://x.test/sift/",
    )


def story(title="A headline", **overrides):
    data = {
        "title": title,
        "category": "tooling",
        "score": 7,
        "rationale": "why it matters",
        "summary": "what happened",
        "needs_verification": False,
        "links": [{"url": "https://example.com/a", "source": "Example"}],
    }
    data.update(overrides)
    return data


def item(title="An item", *, url="https://example.com/a", source="Example", in_story=1):
    return archive.ItemRecord(title, url, source, None, None, in_story)


def seed_week(root, week="2026-26", *, stories=None, items=None, counts=None, **extra):
    """Publish one week into ``root/archive``."""
    stories = [story()] if stories is None else stories
    items = [item()] if items is None else items
    digest = {"week": week, "stories": stories, **extra}
    archive.write_week(
        root / "archive", digest, archive.WeekItems(week, tuple(items), **(counts or {}))
    )
    return root / "archive"


def seed_content(root, **pages):
    content = root / "content"
    content.mkdir(parents=True, exist_ok=True)
    defaults = {"about": "# About\n\nWorld paragraph."}
    for name, text in {**defaults, **pages}.items():
        (content / f"{name}.md").write_text(text, encoding="utf-8")
    return content


def build(root, cfg=None, out="site"):
    if not (root / "content").exists():
        seed_content(root)
    site.build_site(root / "archive", root / out, cfg or make_cfg(), root / "content")
    return root / out


def read(out, name):
    return (out / name).read_text(encoding="utf-8")


def tree(out):
    """Every file under ``out`` with its bytes, for byte-stability checks."""
    return {
        str(path.relative_to(out)): path.read_bytes()
        for path in sorted(out.rglob("*"))
        if path.is_file()
    }
