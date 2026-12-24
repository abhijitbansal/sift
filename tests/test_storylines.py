"""Storylines: stories linked across weeks by ``continues``."""

from site_fixtures import build, read, seed_week, story

from sift import storylines


def refs(chain):
    return [s.ref for s in chain]


def test_links_across_weeks_form_one_chain_oldest_first(tmp_path):
    seed_week(tmp_path, "2026-26", stories=[story("Other"), story("Start")])
    seed_week(tmp_path, "2026-27", stories=[story("Middle", continues="2026-26#2")])
    root = seed_week(tmp_path, "2026-28", stories=[story("End", continues="2026-27#1")])

    chains = storylines.chains(root)

    assert [refs(c) for c in chains] == [["2026-26#2", "2026-27#1", "2026-28#1"]]
    assert storylines.chain_id(chains[0]) == "2026-26-2"


def test_two_followups_to_one_story_share_its_chain(tmp_path):
    seed_week(tmp_path, "2026-26", stories=[story("Start")])
    root = seed_week(
        tmp_path,
        "2026-27",
        stories=[story("A", continues="2026-26#1"), story("B", continues="2026-26#1")],
    )

    assert [refs(c) for c in storylines.chains(root)] == [["2026-26#1", "2026-27#1", "2026-27#2"]]


def test_chains_with_the_newest_story_come_first(tmp_path):
    seed_week(tmp_path, "2026-26", stories=[story("Old"), story("New")])
    seed_week(tmp_path, "2026-27", stories=[story(continues="2026-26#1")])
    root = seed_week(tmp_path, "2026-28", stories=[story(continues="2026-26#2")])

    assert [storylines.chain_id(c) for c in storylines.chains(root)] == ["2026-26-2", "2026-26-1"]


def test_cycles_dangling_ids_and_junk_do_not_loop_or_crash(tmp_path):
    seed_week(
        tmp_path,
        "2026-26",
        stories=[
            story("Self", continues="2026-26#1"),
            story("Forward", continues="2026-27#1"),
            story("Dangling", continues="2020-01#4"),
            story("Out of range", continues="2026-26#99"),
            story("Junk", continues=["2026-26#1"]),
            story("None", continues=None),
        ],
    )
    root = seed_week(tmp_path, "2026-27", stories=[story("Back", continues="2026-26#2")])

    assert [refs(c) for c in storylines.chains(root)] == [["2026-26#2", "2026-27#1"]]


def test_storyline_pages_link_each_story_to_its_issue(tmp_path):
    seed_week(tmp_path, "2026-26", stories=[story("Chip ban <proposed>")])
    seed_week(tmp_path, "2026-27", stories=[story("Chip ban passes", continues="2026-26#1")])

    out = build(tmp_path)

    index = read(out, "storylines/index.html")
    assert 'href="2026-26-1.html"' in index and "Chip ban passes" in index
    page = read(out, "storylines/2026-26-1.html").split('class="steps"')[1]
    assert page.index("Chip ban &lt;proposed&gt;") < page.index("Chip ban passes")
    assert 'href="../digests/2026-26.html#story-1"' in page
    assert 'href="../digests/2026-27.html#story-1"' in page
    assert 'href="../storylines/2026-26-1.html"' not in page


def test_storylines_have_an_empty_state(tmp_path):
    seed_week(tmp_path)

    out = build(tmp_path)

    assert "No storylines yet" in read(out, "storylines/index.html")
    assert "../storylines/index.html" in read(out, "digests/index.html")
