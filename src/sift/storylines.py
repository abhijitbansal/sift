"""Storylines: stories that carried on from one week into later ones.

A story's ``continues`` is honoured only when it names a story in an earlier
week. That rules out cycles and self-references, and keeps a storyline's id (its
first story) the same as it grows.
"""

from __future__ import annotations

from pathlib import Path

from sift.issues import Issue, StoryRef, load_issues


def build_chains(issues: list[Issue]) -> list[list[StoryRef]]:
    """Storylines of two or more stories, the most recently active first; the
    stories in each are oldest first."""
    stories = sorted(
        (story for issue in issues for story in issue.stories),
        key=lambda s: (s.week, s.rank),
    )
    by_ref = {story.ref: story for story in stories}
    root_of: dict[str, str] = {}
    members: dict[str, list[StoryRef]] = {}
    for story in stories:
        parent = by_ref.get(story.continues)
        earlier = parent is not None and parent.week < story.week
        root = root_of[parent.ref] if earlier else story.ref
        root_of[story.ref] = root
        members.setdefault(root, []).append(story)
    chains = [chain for chain in members.values() if len(chain) > 1]
    return sorted(chains, key=lambda c: (c[-1].week, -c[-1].rank), reverse=True)


def chains(archive: Path) -> list[list[StoryRef]]:
    return build_chains(load_issues(archive))


def chain_id(chain: list[StoryRef]) -> str:
    """The storyline's page name."""
    return f"{chain[0].week}-{chain[0].rank}"
