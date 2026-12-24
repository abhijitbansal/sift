"""The RSS feed: one item per issue, listing its stories.

Dates come from the week an issue covers, never from the clock, and an item's
guid is its page URL, so rebuilding does not make readers see it as new.
"""

from __future__ import annotations

from datetime import datetime, time, timezone
from email.utils import format_datetime
from html import escape
from pathlib import Path

from sift.config import Config
from sift.issues import Issue, clean_text, load_issues
from sift.meta import abs_url
from sift.weeks import week_end

MAX_ITEMS = 20


def _date(week: str) -> str:
    """Noon UTC on the Sunday the week ends, which is when issues go out."""
    moment = datetime.combine(week_end(week), time(12), tzinfo=timezone.utc)
    return format_datetime(moment, usegmt=True)


def _xml(text: str) -> str:
    return escape(clean_text(text), quote=True)


def _item(issue: Issue, cfg: Config) -> str:
    page = abs_url(cfg.site_url, f"digests/{issue.week}.html")
    rows = "".join(
        f'<li><a href="{escape(page)}#story-{story.rank}">{escape(story.title)}</a><br>'
        f"{escape(story.summary)}</li>"
        for story in issue.stories
    )
    title = f"Week {issue.week}: {issue.lead}" if issue.lead else f"Week {issue.week}"
    return (
        "<item>\n"
        f"<title>{_xml(title)}</title>\n"
        f"<link>{_xml(page)}</link>\n"
        f'<guid isPermaLink="true">{_xml(page)}</guid>\n'
        f"<pubDate>{_date(issue.week)}</pubDate>\n"
        # The list is HTML, escaped once more so the XML carries it as text.
        f"<description>{_xml(f'<ol>{rows}</ol>')}</description>\n"
        "</item>\n"
    )


def feed_from(issues: list[Issue], cfg: Config) -> str:
    items = "".join(_item(issue, cfg) for issue in issues[:MAX_ITEMS])
    built = f"<lastBuildDate>{_date(issues[0].week)}</lastBuildDate>\n" if issues else ""
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n'
        "<channel>\n"
        "<title>Sift</title>\n"
        f"<link>{_xml(cfg.site_url)}</link>\n"
        "<description>The week in AI, published on Sundays.</description>\n"
        "<language>en</language>\n"
        f'<atom:link href="{_xml(abs_url(cfg.site_url, "feed.xml"))}" rel="self" '
        'type="application/rss+xml"/>\n'
        f"{built}{items}"
        "</channel>\n"
        "</rss>\n"
    )


def feed(archive: Path, cfg: Config) -> str:
    return feed_from(load_issues(archive), cfg)
