"""Page bodies built from the archive and content/*.md. The shell is chrome.py.

The home page is one function per section, in reading order, so a new opening can
replace ``home_lead`` without touching the rest.
"""

from __future__ import annotations

from datetime import timedelta
from html import escape
from pathlib import Path

import markdown as md

from sift import iso, render, scene, storylines, theme
from sift.archive import WeekItems
from sift.chrome import ARROW_SVG, PALETTE
from sift.config import Config
from sift.issues import Issue, StoryRef, clean_text, load_issues, load_week_items
from sift.meta import abs_url
from sift.urls import safe_href
from sift.weeks import week_end, week_range

# The seven pipeline steps, drawn by sift.iso.
PIPELINE_STEPS = (
    ("fetch", "Fetch", "Read every configured RSS and Atom feed. A dead or slow feed is logged and skipped; it never stops the run.", "fetch.py", False),
    ("filter", "Filter", "Drop anything already considered for an earlier issue, and anything older than the last one published (at most 21 days).", "archive.py", False),
    ("dedup", "Dedup", "Group near-identical headlines by string similarity, so one story carried by five feeds arrives as one.", "dedup.py", False),
    ("rank", "Rank", "One Claude call merges what covers the same event, picks the stories, scores and summarises them, and flags claims without a primary source.", "rank.py", True),
    ("weight", "Weight & cut", "Apply each feed's trust weight, drop weak scores and keep the top stories.", "filters.py", False),
    ("render", "Render", "Write each issue as a self-contained HTML page and a JSON file.", "render.py", False),
    ("deliver", "Publish", "Save the week to the archive branch, then build and deploy this site.", "site.py", False),
)

# Markers a content/*.md file can use to place a generated graphic.
PIPELINE_MARKER = "<!--sift:pipeline-->"
GLYPHS_MARKER = "<!--sift:category-glyphs-->"
SIEVE_MARKER = "<!--sift:sieve-->"
SOURCES_MARKER = "<!--sift:sources-->"

# Where each retired page's readers are sent.
REDIRECTS = {
    "how-it-works.html": "about.html#how-it-works",
    "features.html": "about.html#how-it-works",
    "sources.html": "about.html#sources",
    "guide.html": "about.html#run-your-own",
    "roadmap.html": "about.html",
}

# week id -> (storyline page relative to the site root, stories in it)
StorylineLinks = dict[str, tuple[str, int]]


def next_week_id(week: str) -> str:
    """The ISO id of the week after ``week`` — used to label the pending slot."""
    ending = week_end(week)
    if ending is None:
        return ""
    year, number, _ = (ending + timedelta(days=7)).isocalendar()
    return f"{year}-{number:02d}"


def weeks_in_order(issues: list[Issue]) -> list[tuple[str, Issue | None]]:
    """Every week from the first issue to the latest, oldest first; a week with
    no issue is paired with None so it can be shown as a gap."""
    by_week = {issue.week: issue for issue in issues}
    if not by_week:
        return []
    current, last = week_end(min(by_week)), week_end(max(by_week))
    weeks = []
    while current <= last:
        year, number, _ = current.isocalendar()
        week = f"{year}-{number:02d}"
        weeks.append((week, by_week.get(week)))
        current += timedelta(days=7)
    return weeks


# ------------------------------------------------------------------ home page


def render_home(archive: Path, cfg: Config) -> str:
    """The home page body: this week's lead, its stories, what was cut, and
    every week so far."""
    issues = load_issues(archive)
    if not issues:
        return home_empty()
    latest = issues[0]
    items = load_week_items(archive, latest.week)
    links = storyline_links(storylines.build_chains(issues))
    return "".join(
        (
            home_lead(latest, items),
            scene.section_html(latest.digest, items, PALETTE),
            home_stories(latest, links),
            home_fell_through(items),
            timeline(issues, prefix=""),
        )
    )


def home_empty() -> str:
    return (
        '<section class="week-lead">\n<h1>No issues yet</h1>\n'
        "<p>The first issue appears here when it is published.</p>\n</section>\n"
    )


def _week_stats(issue: Issue, items: WeekItems | None) -> str:
    """This week's own numbers. A count that was never recorded is left out."""
    stats = []
    if items is not None:
        stats += [(items.fetched, "fetched"), (items.seen, "already seen"), (items.stale, "too old")]
        stats.append((len(items.items), "new items"))
    stats.append((len(issue.stories), "story" if len(issue.stories) == 1 else "stories"))
    cells = "".join(
        f"<span><b>{int(count)}</b> {label}</span>"
        for count, label in stats
        if isinstance(count, int)
    )
    return f'<p class="week-stats">{cells}</p>\n'


def home_lead(issue: Issue, items: WeekItems | None) -> str:
    """The top of the page: the week's lead headline, readable at once."""
    week, ending = escape(issue.week), week_end(issue.week)
    page = f"digests/{week}.html"
    headline, deck = "A quiet week", ""
    if issue.stories:
        top = issue.stories[0]
        headline = f'<a href="#story-1">{escape(top.title)}</a>'
        deck = f'<p class="deck">{escape(top.summary)}</p>\n'
    return (
        '<section class="week-lead">\n'
        f'<p class="kicker">Week {week} <span class="dot">·</span> {escape(week_range(issue.week))}</p>\n'
        f"<h1>{headline}</h1>\n{deck}{_week_stats(issue, items)}"
        '<div class="hero-cta">'
        f'<a class="btn btn-primary" href="#stories">Skip to stories{ARROW_SVG}</a>'
        f'<a class="btn btn-ghost" href="{page}">This week\'s issue page</a></div>\n'
        f'<p class="next-due" data-next-issue data-week-end="{ending}">A new issue every Sunday</p>\n'
        f'<p class="stale" data-stale data-week-end="{ending}" role="status" hidden>'
        "This is the latest issue there is, and it is more than 9 days old.</p>\n"
        "</section>\n"
    )


def storyline_links(chains: list[list[StoryRef]]) -> StorylineLinks:
    return {
        story.ref: (f"storylines/{storylines.chain_id(chain)}.html", len(chain))
        for chain in chains
        for story in chain
    }


def _story_card(story: StoryRef, links: StorylineLinks) -> str:
    primary = story.links[0]["url"] if story.links else ""
    flag = '<p class="flag">needs verification</p>\n' if story.needs_verification else ""
    why = f'<p class="why"><b>Why it ranked:</b> {escape(story.rationale)}</p>\n' if story.rationale else ""
    thread = ""
    if story.ref in links:
        href, count = links[story.ref]
        thread = f'<a class="more-link" href="{escape(href)}">Storyline: {count} stories{ARROW_SVG}</a>\n'
    return (
        f'<li class="story" id="story-{story.rank}" data-cat="{escape(story.category)}">\n'
        f'<p class="story-meta">{iso.category_glyph(story.category, PALETTE)}'
        f"<span>{escape(theme.category_label(story.category))}</span>"
        f"<span>Importance {int(story.score)}/10</span></p>\n"
        f'<h3><a href="{escape(safe_href(primary))}">{escape(story.title)}</a></h3>\n'
        f"{flag}<p>{escape(story.summary)}</p>\n{why}"
        f'<div class="sources">{render.source_chips(story.links)}</div>\n{thread}</li>'
    )


def home_stories(issue: Issue, links: StorylineLinks) -> str:
    cards = "\n".join(_story_card(story, links) for story in issue.stories)
    return (
        '<section id="stories" aria-labelledby="stories-h" tabindex="-1">\n'
        '<h2 id="stories-h">This week\'s stories</h2>\n'
        f'<ol class="stories">\n{cards}\n</ol>\n</section>\n'
    )


def home_fell_through(items: WeekItems | None) -> str:
    """Every item that was considered and did not join a story."""
    if items is None:
        return ""
    dropped = [item for item in items.items if item.story is None]
    if not dropped:
        return ""
    rows = "\n".join(
        f'<li><a href="{escape(safe_href(clean_text(item.url)))}">{escape(clean_text(item.title))}</a>'
        f"<span>{escape(clean_text(item.source))}</span></li>"
        for item in dropped
    )
    return (
        '<section class="fell" aria-labelledby="fell-h">\n'
        '<h2 id="fell-h">What fell through</h2>\n'
        f"<p>{len(dropped)} of the {len(items.items)} new items did not make a story.</p>\n"
        f"<details>\n<summary>Show all {len(dropped)}</summary>\n"
        f'<ul class="fell-list">\n{rows}\n</ul>\n</details>\n</section>\n'
    )


def _timeline_cell(week: str, issue: Issue | None, prefix: str) -> str:
    number = int(week.split("-")[1])
    head = (
        f'<span class="wk">Week {number}</span><span class="rng">{escape(week_range(week))}</span>'
    )
    if issue is None:
        return f'<li class="gap"><div>{head}<span class="lead">No issue</span></div></li>'
    return (
        f'<li><a href="{prefix}digests/{escape(week)}.html" data-week="{escape(week)}">{head}'
        f'<span class="lead">{escape(issue.lead or "A quiet week")}</span></a></li>'
    )


def timeline(issues: list[Issue], *, prefix: str) -> str:
    """A sideways strip of every week, oldest to newest, gaps included. It
    opens at the newest end and scrolls inside its own box."""
    cells = "\n".join(_timeline_cell(week, issue, prefix) for week, issue in weeks_in_order(issues))
    if not cells:
        return ""
    return (
        '<section class="timeline" aria-labelledby="timeline-h">\n'
        '<h2 id="timeline-h">Every week</h2>\n'
        '<div class="timeline-scroll" tabindex="0" role="region" '
        'aria-label="Timeline of issues, oldest to newest. Scrolls sideways.">\n'
        f"<ol>\n{cells}\n</ol>\n</div>\n</section>\n"
    )


# -------------------------------------------------------------- content pages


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


def render_prose(path: Path, cfg: Config) -> str:
    """Markdown to HTML, with any ``<!--sift:...-->`` marker replaced by the
    graphic it names."""
    if not path.exists():
        return f"<p><em>Content file missing: {escape(path.name)}</em></p>"
    html = md.markdown(path.read_text(encoding="utf-8"), extensions=["extra", "sane_lists"])
    for marker, build in (
        (PIPELINE_MARKER, pipeline_html),
        (GLYPHS_MARKER, category_glyphs_html),
        (SIEVE_MARKER, sieve_html),
        (SOURCES_MARKER, lambda: configured_feeds_html(cfg)),
    ):
        if marker in html:
            html = html.replace(marker, build())
    return html


def sieve_html() -> str:
    return f'<div class="hero-art">{iso.hero_sieve(PALETTE)}</div>\n'


def redirect_page(target: str, cfg: Config) -> str:
    """What an old address serves now: an immediate move to ``target``."""
    href = escape(target)
    return (
        '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        f'<meta http-equiv="refresh" content="0; url={href}">\n'
        f'<link rel="canonical" href="{escape(abs_url(cfg.site_url, target))}">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        '<title>Sift — this page has moved</title>\n</head>\n<body>\n'
        f'<p>This page is now part of <a href="{href}">About</a>.</p>\n</body>\n</html>\n'
    )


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
        '<p class="pipeline-note"><i></i>Only Rank calls a model. Each issue records what its run cost.</p>\n'
    )


def category_glyphs_html() -> str:
    """The five ranked categories, each with its own isometric primitive."""
    items = "".join(
        f"<span>{iso.category_glyph(category, PALETTE)}{escape(label)}</span>"
        for category, label in theme.CATEGORY_LABELS.items()
    )
    return f'<div class="glyph-row">{items}</div>\n'
