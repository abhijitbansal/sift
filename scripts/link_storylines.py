"""One-off: fill in "continues" for issues published before it existed.

usage: ANTHROPIC_API_KEY=... uv run python scripts/link_storylines.py <archive-dir>

One API call over every issue's headlines and summaries. A link is kept only if it
points to a real story in an earlier issue. Changes only the "continues" fields.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import anthropic
from replay import BUDGET_USD, RESERVE_USD, record, spent

from sift import archive, cost

MODEL = "claude-opus-5-6"
SCHEMA = {
    "type": "object",
    "properties": {
        "links": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"id": {"type": "string"}, "continues": {"type": "string"}},
                "required": ["id", "continues"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["links"],
    "additionalProperties": False,
}
SYSTEM = (
    "You receive every story from a weekly AI-news digest, oldest issue first. Find "
    "storylines: where a story is a new development of a story from an earlier issue. "
    "Link it to the most recent earlier story it continues. The two must be about the "
    "same thing developing: a release and its follow-up, a bill and its next step, a "
    "dispute and its next turn. Sharing a topic, a company or a product category is not "
    "enough. Return only the stories that continue another; most will not."
)


def ask(stories: list[dict]) -> tuple[object, float]:
    with anthropic.Anthropic().messages.stream(
        model=MODEL,
        max_tokens=32000,
        system=SYSTEM,
        messages=[{"role": "user", "content": json.dumps(stories, indent=1)}],
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
    ) as stream:
        response = stream.get_final_message()
    usage = response.usage
    spend = cost.usage_cost(MODEL, usage.input_tokens, usage.output_tokens).total_usd
    record([{"what": "link storylines", "cost_usd": spend}])
    return response, spend


def valid_links(raw: list[dict], known: dict[str, str]) -> dict[str, str]:
    """Links between two real stories, the second in an earlier week."""
    return {
        link["id"]: link["continues"]
        for link in raw
        if link["id"] in known
        and link["continues"] in known
        and link["continues"].split("#")[0] < link["id"].split("#")[0]
    }


def main() -> int:
    root = Path(sys.argv[1])
    if spent() + RESERVE_USD > BUDGET_USD:
        print(f"Refusing: ${spent():.2f} already spent")
        return 1
    digests = {week: archive.load_digest(root, week) for week in archive.published_weeks(root)}
    stories = [
        {"id": f"{week}#{rank}", "title": story["title"], "summary": story["summary"]}
        for week in sorted(digests)
        for rank, story in enumerate(digests[week]["stories"], start=1)
    ]
    response, spend = ask(stories)
    if response.stop_reason != "end_turn":
        print(f"Stopped: {response.stop_reason}; nothing changed (${spend:.3f})")
        return 1

    titles = {story["id"]: story["title"] for story in stories}
    text = next(block.text for block in response.content if block.type == "text")
    links = valid_links(json.loads(text)["links"], titles)
    for week, digest in digests.items():
        for rank, story in enumerate(digest["stories"], start=1):
            story["continues"] = links.get(f"{week}#{rank}")
        archive.write_week(root, digest, archive.load_items(root, week))
    for later, earlier in sorted(links.items()):
        print(f"{later:11} {titles[later][:75]}\n   <- {earlier:8} {titles[earlier][:75]}")
    print(f"{len(links)} links, ${spend:.3f}; spent so far ${spent():.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
