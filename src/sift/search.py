"""The search index: one entry per published story, newest week first.

web/search.js reads it. It carries no URLs: the script links each result to its
story on the issue page, built from the week and rank.
"""

from __future__ import annotations

from pathlib import Path

from sift.issues import Issue, load_issues


def index_from(issues: list[Issue]) -> list[dict]:
    return [
        {
            "week": story.week,
            "rank": story.rank,
            "title": story.title,
            "summary": story.summary,
            "source": ", ".join(dict.fromkeys(link["source"] for link in story.links)),
            "category": story.category,
        }
        for issue in issues
        for story in issue.stories
    ]


def build_index(archive: Path) -> list[dict]:
    return index_from(load_issues(archive))
