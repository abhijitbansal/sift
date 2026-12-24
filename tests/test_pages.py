"""The home page body and the archive's timeline."""

import re

from site_fixtures import build, item, make_cfg, read, seed_week, story

from sift import chrome, pages, styles

TEN = [story(f"Story number {n}", links=[{"url": f"https://e.example/{n}", "source": "E"}]) for n in range(1, 11)]


def home(tmp_path):
    return pages.render_home(tmp_path / "archive", make_cfg())


def test_home_leads_with_the_headline_then_stories_cuts_and_timeline(tmp_path):
    seed_week(tmp_path, stories=TEN, items=[item(), item("Cut one", in_story=None)])

    body = home(tmp_path)

    assert "<html" not in body
    marks = ['class="week-lead"', 'id="stories"', 'class="fell"', 'class="timeline"']
    assert [body.index(m) for m in marks] == sorted(body.index(m) for m in marks)
    assert body.index("<h1") < body.index('id="stories"')
    for n in range(1, 11):
        assert f'id="story-{n}"' in body and f"Story number {n}" in body


def test_home_is_the_index_page(tmp_path):
    seed_week(tmp_path, stories=TEN)

    out = build(tmp_path)

    assert home(tmp_path) in read(out, "index.html")


def test_stories_show_summary_reason_category_sources_and_flag(tmp_path):
    seed_week(tmp_path, stories=[story(needs_verification=True, category="policy", score=9)])

    body = home(tmp_path)

    for text in ("what happened", "why it matters", "Policy", "9/10", "needs verification", "example.com"):
        assert text in body


def test_counts_are_the_weeks_own_and_unrecorded_ones_are_omitted(tmp_path):
    seed_week(tmp_path, items=[item(), item("B", in_story=None), item("C", in_story=None)])

    body = home(tmp_path)

    assert "<b>3</b> new items" in body and "<b>1</b> story" in body
    for label in ("fetched", "already seen", "too old"):
        assert label not in body


def test_recorded_counts_are_shown(tmp_path):
    seed_week(tmp_path, counts={"fetched": 900, "seen": 700, "stale": 99})

    body = home(tmp_path)

    for text in ("<b>900</b> fetched", "<b>700</b> already seen", "<b>99</b> too old"):
        assert text in body


def test_what_fell_through_lists_only_dropped_items(tmp_path):
    seed_week(tmp_path, items=[item("Made it"), item("Dropped <b>", source="Src", in_story=None)])

    body = home(tmp_path)

    fell = body[body.index('class="fell"') : body.index('class="timeline"')]
    assert "Dropped &lt;b&gt;" in fell and "Src" in fell and "Made it" not in fell
    assert "1 of the 2" in fell


def test_no_fell_through_section_when_nothing_fell_or_items_are_unreadable(tmp_path):
    root = seed_week(tmp_path)
    assert 'class="fell"' not in home(tmp_path)

    (root / "digests" / "items" / "2026-26.json").write_text("{", encoding="utf-8")

    body = home(tmp_path)
    assert 'class="fell"' not in body and "new items" not in body and "what happened" in body


def test_hostile_urls_never_become_links(tmp_path):
    bad = "javascript:alert(1)"
    seed_week(
        tmp_path,
        stories=[story(links=[{"url": bad, "source": "Evil"}])],
        items=[item(url=bad, in_story=None)],
    )

    out = build(tmp_path)

    for page in sorted(out.rglob("*.html")):
        assert 'href="javascript:' not in page.read_text(encoding="utf-8"), page.name


def test_timeline_labels_missed_weeks_in_order(tmp_path):
    seed_week(tmp_path, "2026-30")
    seed_week(tmp_path, "2026-33")

    out = build(tmp_path)

    for name, prefix in (("index.html", ""), ("digests/index.html", "../")):
        page = read(out, name)
        strip = page[page.index('class="timeline"') :]
        strip = strip[: strip.index("</section>")]
        assert strip.count('class="gap"') == 2
        assert f'href="{prefix}digests/2026-30.html"' in strip
        order = [strip.index(w) for w in ("2026-30", "Week 31", "Week 32", "2026-33")]
        assert order == sorted(order)
        assert 'tabindex="0"' in strip and 'aria-label="' in strip


def test_archive_list_shows_missed_weeks_as_gaps(tmp_path):
    seed_week(tmp_path, "2026-30")
    seed_week(tmp_path, "2026-32")

    page = read(build(tmp_path), "digests/index.html")

    rows = page[page.index('<ul class="archive"') : page.index('class="next-issue"')]
    assert rows.index("2026-32.html") < rows.index("No issue") < rows.index("2026-30.html")


def test_home_carries_the_stale_notice_for_the_browser_to_reveal(tmp_path):
    seed_week(tmp_path, "2026-26")

    body = home(tmp_path)

    assert 'data-stale data-week-end="2026-06-28" role="status" hidden' in body
    assert 'data-next-issue data-week-end="2026-06-28"' in body


def test_a_story_in_a_storyline_links_to_it(tmp_path):
    seed_week(tmp_path, "2026-26")
    seed_week(tmp_path, "2026-27", stories=[story(continues="2026-26#1")])

    assert 'href="storylines/2026-26-1.html"' in home(tmp_path)


def test_home_without_any_issue(tmp_path):
    body = home(tmp_path)

    assert "No issues yet" in body and "digests/" not in body


def test_issue_pages_anchor_each_story(tmp_path):
    seed_week(tmp_path, stories=TEN)

    page = read(build(tmp_path), "digests/2026-26.html")

    assert 'id="story-1"' in page and 'id="story-10"' in page


def test_new_links_and_controls_meet_the_44px_touch_target(tmp_path):
    css = read(build(tmp_path), "assets/sift.css")

    for selector in (
        ".sources .chip {", ".fell summary {", ".fell-list a {", ".timeline a,",
        ".search input {", ".search-results a,", ".story h3 a {", ".week-lead h1 a {",
        ".more-link {",
    ):
        start = css.index(selector)
        assert "44px" in css[start : css.index("}", start)], selector


def test_reading_text_is_at_least_16px(tmp_path):
    seed_week(tmp_path)
    out = build(tmp_path)
    css = read(out, "assets/sift.css")
    issue = read(out, "digests/2026-26.html")
    rules = [(css, s) for s in (
        ".pipeline .stage p {", ".site-footer p {", "table {", ".glyph-row span {",
        ".next-due {", ".story .why {", ".timeline .lead {", ".sources .chip {",
    )] + [(issue, ".rationale {"), (issue, "footer {")]

    for sheet, selector in rules:
        start = sheet.index("\n" + selector)
        rule = sheet[start : sheet.index("}", start)]
        size = re.search(r"font-size: ?([0-9.]*)rem", rule)
        assert size is None or float(size.group(1)) >= 1, f"{selector} {size.group(0)}"


def test_home_shows_the_scene_between_the_lead_and_the_stories(tmp_path):
    seed_week(tmp_path, items=[item(), item("Dropped", in_story=None)])
    html = home(tmp_path)
    marks = ['class="week-lead"', 'id="fall"', "fall.bundle.js", 'id="stories"']
    assert [html.index(mark) for mark in marks] == sorted(html.index(mark) for mark in marks)
    assert "1 fell through" in html


def test_a_week_without_recorded_items_has_no_scene_or_script(tmp_path):
    seed_week(tmp_path, items=[])
    html = home(tmp_path)
    assert 'id="fall"' not in html and "fall.bundle.js" not in html


def test_the_page_never_becomes_its_own_scroll_box():
    """overflow-x: hidden on html or body stops the scene from staying pinned."""
    css = styles.site_css(chrome.PALETTE)
    for selector in ("html", "body"):
        for rule in re.findall(rf"(?m)^{selector} {{[^}}]*}}", css):
            assert "overflow-x: hidden" not in rule
    assert ".fall-stage" in css
