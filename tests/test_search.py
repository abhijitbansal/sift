"""The search index, the script that reads it, and data embedded in scripts."""

import json

from site_fixtures import build, read, seed_week, story
from test_web_js import WEB, needs_node, run_js

from sift import chrome, search

HOSTILE = "Break </script><script>alert(1)</script> & out"


def test_the_index_has_one_entry_per_story_newest_week_first(tmp_path):
    seed_week(tmp_path, "2026-26", stories=[story("Old")])
    root = seed_week(
        tmp_path,
        "2026-27",
        stories=[
            story(
                "New",
                summary="About chips",
                links=[
                    {"url": "https://a.example/1", "source": "Alpha"},
                    {"url": "https://a.example/2", "source": "Alpha"},
                    {"url": "https://b.example/1", "source": "Beta"},
                ],
            ),
            story("Second"),
        ],
    )

    index = search.build_index(root)

    assert [(e["week"], e["rank"]) for e in index] == [("2026-27", 1), ("2026-27", 2), ("2026-26", 1)]
    assert index[0] == {
        "week": "2026-27", "rank": 1, "title": "New", "summary": "About chips",
        "source": "Alpha, Beta", "category": "tooling",
    }


def test_the_index_is_published_and_the_archive_page_loads_it(tmp_path):
    seed_week(tmp_path, stories=[story(HOSTILE)])

    out = build(tmp_path)

    assert json.loads(read(out, "assets/search.json"))[0]["title"] == HOSTILE
    page = read(out, "digests/index.html")
    assert 'data-index="../assets/search.json"' in page
    assert 'src="../assets/search.js" defer' in page
    assert (out / "assets" / "search.js").exists()


def test_a_hostile_headline_is_escaped_on_every_page(tmp_path):
    seed_week(tmp_path, "2026-26", stories=[story(HOSTILE, summary=HOSTILE)])
    seed_week(
        tmp_path,
        "2026-27",
        stories=[story(HOSTILE, continues="2026-26#1", category=f'x">{HOSTILE}')],
    )

    out = build(tmp_path)

    pages = sorted(out.rglob("*.html"))
    assert len(pages) > 6
    for page in pages:
        assert "<script>alert(1)" not in page.read_text(encoding="utf-8"), page.name


def test_script_json_cannot_close_its_script_element():
    data = {"title": HOSTILE, "line": "a\u2028b"}

    encoded = chrome.script_json(data)

    assert "<" not in encoded and ">" not in encoded and "&" not in encoded
    assert "\u2028" not in encoded
    assert json.loads(encoded) == data


def test_search_js_builds_nodes_and_never_parses_markup():
    source = (WEB / "search.js").read_text(encoding="utf-8")

    for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write"):
        assert sink not in source


ENTRY = {
    "week": "2026-27", "rank": 3, "title": "Chips ban", "summary": "Export rules tighten",
    "source": "SemiAnalysis", "category": "policy",
}


def matches(query):
    return run_js("search.js", f"m.matches({json.dumps(ENTRY)}, {json.dumps(query)})")


@needs_node
def test_search_matches_title_summary_and_source():
    assert [matches(q) for q in ("chips", "EXPORT", "semianal", "chips tighten")] == [True] * 4


@needs_node
def test_search_needs_every_word_and_an_empty_query_matches_nothing():
    assert [matches(q) for q in ("chips robots", "   ", "")] == [False] * 3


@needs_node
def test_search_results_link_to_the_story_on_its_issue_page():
    hrefs = run_js(
        "search.js",
        f"[m.storyHref({json.dumps(ENTRY)}), m.storyHref({{week: 'javascript:x', rank: 1}})]",
    )

    assert hrefs == ["2026-27.html#story-3", ""]
