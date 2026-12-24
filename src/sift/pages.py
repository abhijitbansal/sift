"""Page bodies built from the archive and content/*.md. The shell is chrome.py."""

from __future__ import annotations

from datetime import timedelta
from html import escape
from pathlib import Path

import markdown as md

from sift import iso, theme
from sift.chrome import ARROW_SVG, PALETTE
from sift.config import Config
from sift.issues import Issue
from sift.urls import safe_href
from sift.weeks import week_end, week_range

HERO_TITLE = "Signal,<br>not <em>noise.</em>"
HERO_DECK = (
    "A weekly AI-news digest for one reader. Sift fetches the feeds you care about, "
    "drops what you've already seen, clusters duplicates locally, then makes "
    "<strong>one</strong> Claude call to rank and summarize the week."
)

# The seven pipeline steps, drawn by sift.iso.
PIPELINE_STEPS = (
    ("fetch", "Fetch", "Pull every configured RSS/Atom feed over HTTP. A dead or slow feed is logged and skipped — it never kills the run.", "fetch.py", False),
    ("filter", "Filter", "Drop anything already considered or older than the last issue. Most of the firehose disappears here, for free.", "archive.py", False),
    ("dedup", "Dedup", "Cluster near-identical headlines with local string similarity, so the same story from five feeds collapses into one cluster.", "dedup.py", False),
    ("rank", "Rank", "One Claude call merges clusters that still cover the same story, assigns a category, scores importance 1–10 against your interest profile, writes a two-sentence summary, and flags non-primary-source claims.", "rank.py", True),
    ("weight", "Weight & cut", "Apply per-feed trust weights and drop anything below your min_score, then keep the top N.", "filters.py", False),
    ("render", "Render", "Write a self-contained HTML digest (and JSON), so it also works in email and offline.", "render.py", False),
    ("deliver", "Publish", "Commit the week to the archive, optionally email it, and rebuild this site.", "deliver.py · site.py", False),
)

# Markers a content/*.md file can use to place a generated graphic.
PIPELINE_MARKER = "<!--sift:pipeline-->"
GLYPHS_MARKER = "<!--sift:category-glyphs-->"


def next_week_id(week: str) -> str:
    """The ISO id of the week after ``week`` — used to label the pending slot."""
    ending = week_end(week)
    if ending is None:
        return ""
    year, number, _ = (ending + timedelta(days=7)).isocalendar()
    return f"{year}-{number:02d}"


def configured_feeds_html(cfg: Config) -> str:
    """The live list of feeds Sift scans, read from config."""
    rows = []
    for feed in cfg.feeds:
        meta = []
        if feed.category_hint:
            meta.append(escape(feed.category_hint))
        if feed.weight != 1.0:
            meta.append(f"weight {feed.weight:g}")
        meta_html = f' <span class="feed-meta">{" &middot; ".join(meta)}</span>' if meta else ""
        rows.append(
            f'<li><a href="{escape(safe_href(feed.url))}">{escape(feed.name)}</a>{meta_html}</li>'
        )
    return '<ul class="feeds">\n' + "\n".join(rows) + "\n</ul>\n"


def render_prose(path: Path) -> str:
    """Markdown to HTML, with any ``<!--sift:...-->`` marker replaced by the
    graphic it names."""
    if not path.exists():
        return f"<p><em>Content file missing: {escape(path.name)}</em></p>"
    html = md.markdown(path.read_text(encoding="utf-8"), extensions=["extra", "sane_lists"])
    for marker, build in (
        (PIPELINE_MARKER, pipeline_html),
        (GLYPHS_MARKER, category_glyphs_html),
    ):
        if marker in html:
            html = html.replace(marker, build())
    return html


def pipeline_html() -> str:
    """The seven-step pipeline, each step drawn as an isometric block."""
    stages = []
    for index, (kind, title, blurb, module, paid) in enumerate(PIPELINE_STEPS, start=1):
        stages.append(
            f'<div class="stage{" paid" if paid else ""}">'
            f"{iso.stage_block(kind, PALETTE)}"
            f'<span class="n">{index:02d}</span>'
            f"<h4>{escape(title)}</h4>"
            f"<p>{escape(blurb)}</p>"
            f'<span class="mod">{escape(module)}</span>'
            "</div>"
        )
    return (
        f'<div class="pipeline">{"".join(stages)}</div>\n'
        '<p class="pipeline-note"><i></i>Everything except Rank is local and free.</p>\n'
    )


def category_glyphs_html() -> str:
    """The five ranked categories, each with its own isometric primitive."""
    items = "".join(
        f"<span>{iso.category_glyph(category, PALETTE)}{escape(label)}</span>"
        for category, label in theme.CATEGORY_LABELS.items()
    )
    return f'<div class="glyph-row">{items}</div>\n'


def home_hero(latest: Issue | None) -> str:
    """The home page's opening: the sieve object and the pitch."""
    read_cta = (
        f'<a class="btn btn-primary" href="digests/{escape(latest.week)}.html">'
        f"Read this week's issue{ARROW_SVG}</a>"
        if latest
        else f'<a class="btn btn-primary" href="digests/index.html">Browse the archive{ARROW_SVG}</a>'
    )
    return (
        '<section class="hero">\n'
        '<div class="hero-copy">\n'
        '<p class="kicker">Weekly <span class="dot">·</span> one Claude call</p>\n'
        f"<h1>{HERO_TITLE}</h1>\n"
        f'<p class="deck">{HERO_DECK}</p>\n'
        f'<div class="hero-cta">{read_cta}'
        f'<a class="btn btn-ghost" href="about.html">How it works</a></div>\n'
        "</div>\n"
        f'<div class="hero-art">{iso.hero_sieve(PALETTE)}</div>\n'
        "</section>\n"
    )


def latest_strip(latest: Issue | None) -> str:
    if latest is None:
        return ""
    ending = week_end(latest.week)
    return (
        '<section class="latest" aria-label="Latest issue">\n'
        '<div class="cell"><span class="lab">Latest issue</span>'
        f'<span class="val"><a href="digests/{escape(latest.week)}.html">Week {escape(latest.week)}</a>'
        f"<small>{escape(week_range(latest.week))}</small></span></div>\n"
        '<div class="cell"><span class="lab">Stories</span>'
        f'<span class="val">{len(latest.stories)}</span></div>\n'
        '<div class="cell"><span class="lab">Schedule</span>'
        f'<span class="val" data-next-issue data-week-end="{ending}">Sundays</span></div>\n'
        "</section>\n"
    )
