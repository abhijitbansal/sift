"""The archive page and the storyline pages."""

from __future__ import annotations

from html import escape

from sift import storylines
from sift.issues import Issue, StoryRef
from sift.pages import next_week_id, timeline, weeks_in_order
from sift.weeks import week_end, week_range


def _meta_line(issue: Issue) -> str:
    bits = [f"{len(issue.stories)} stories"]
    if issue.cost_usd:
        bits.append(f"${issue.cost_usd:.2f}")
    return " &middot; ".join(bits)


def _row(week: str, issue: Issue | None) -> str:
    label = (
        f'<span><span class="wk">{escape(week)}</span>'
        f'<span class="rng">{escape(week_range(week))}</span></span>'
    )
    if issue is None:
        return f'<li class="gap">{label}<span class="lead">No issue this week</span></li>'
    return (
        f'<li><a href="{escape(week)}.html">{label}'
        f'<span class="lead">{escape(issue.lead)}</span>'
        f'<span class="meta">{_meta_line(issue)}</span></a></li>'
    )


def _next_slot(latest: Issue) -> str:
    return (
        '<div class="next-issue">'
        f'<span class="wk">{escape(next_week_id(latest.week))}</span>'
        '<span class="pulse"><i></i><span data-next-issue '
        f'data-week-end="{week_end(latest.week)}">The next issue is due on a Sunday</span>'
        "</span></div>\n"
    )


def _search_box() -> str:
    return (
        '<section class="search" aria-labelledby="search-h">\n'
        '<h2 id="search-h">Search every story</h2>\n'
        '<label for="search-input">Words from a headline, summary or source</label>\n'
        '<input id="search-input" type="search" autocomplete="off" '
        'data-index="../assets/search.json">\n'
        '<p id="search-status" role="status"></p>\n'
        '<ul id="search-results" class="search-results"></ul>\n'
        "<noscript><p>Search needs JavaScript. Every issue is listed below.</p></noscript>\n"
        "</section>\n"
        '<script src="../assets/search.js" defer></script>\n'
    )


def archive_body(issues: list[Issue]) -> str:
    if not issues:
        return "<h1>Archive</h1>\n<p>No digests yet. The first one appears here when it is published.</p>"
    rows = "\n".join(_row(week, issue) for week, issue in reversed(weeks_in_order(issues)))
    return (
        "<h1>Archive</h1>\n"
        "<p>Every issue, with the weeks that have none shown as gaps. "
        '<a href="../feed.xml">Follow by RSS</a>.</p>\n'
        f"{timeline(issues, prefix='../')}{_search_box()}"
        '<p><a class="more-link" href="../storylines/index.html">'
        "Storylines: stories that ran over several weeks</a></p>\n"
        "<h2>All issues</h2>\n"
        f'<ul class="archive">\n{rows}\n</ul>\n'
        f"{_next_slot(issues[0])}"
    )


def _chain_card(chain: list[StoryRef]) -> str:
    first, latest = chain[0], chain[-1]
    return (
        f'<li><a href="{escape(storylines.chain_id(chain))}.html">{escape(latest.title)}</a>'
        f"<span>{len(chain)} stories, from week {escape(first.week)} to {escape(latest.week)}</span></li>"
    )


def storylines_body(chains: list[list[StoryRef]]) -> str:
    """The list of storylines, the most recently active first."""
    if not chains:
        listing = (
            "<p>No storylines yet. When a story carries on from an earlier issue, "
            "the two are linked here.</p>"
        )
    else:
        cards = "\n".join(_chain_card(chain) for chain in chains)
        listing = f'<ul class="threads">\n{cards}\n</ul>'
    return f"<h1>Storylines</h1>\n<p>Stories that ran over more than one week.</p>\n{listing}\n"


def _step(story: StoryRef) -> str:
    week = escape(story.week)
    return (
        f'<li><p class="kicker">Week {week} <span class="dot">·</span> '
        f"{escape(week_range(story.week))}</p>\n"
        f'<h2><a href="../digests/{week}.html#story-{story.rank}">{escape(story.title)}</a></h2>\n'
        f"<p>{escape(story.summary)}</p></li>"
    )


def storyline_body(chain: list[StoryRef]) -> str:
    """One storyline, told from its first story to its latest."""
    steps = "\n".join(_step(story) for story in chain)
    return (
        f"<h1>{escape(chain[-1].title)}</h1>\n"
        f"<p>A storyline of {len(chain)} stories, oldest first. "
        '<a href="index.html">All storylines</a></p>\n'
        f'<ol class="steps">\n{steps}\n</ol>\n'
    )
