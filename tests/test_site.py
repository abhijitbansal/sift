"""Unit tests for the site build: what gets written, from which archive."""

import inspect
import json
import logging
import os
import subprocess
import sys

from site_fixtures import (
    REPO,
    build,
    item,
    make_cfg,
    read,
    seed_content,
    seed_week,
    story,
    tree,
)

from sift import archive_pages, chrome, issues, pages, site, styles, theme

SITE_MODULES = (site, pages, archive_pages, chrome, styles, issues)


def test_build_site_writes_every_page_and_returns_the_count(tmp_path):
    seed_week(tmp_path)
    content = seed_content(tmp_path)

    count = site.build_site(tmp_path / "archive", tmp_path / "out", make_cfg(), content)

    out = tmp_path / "out"
    written = sorted(str(p.relative_to(out)) for p in out.rglob("*.html"))
    assert count == len(written) - 1  # the return value does not count issue pages
    assert {"index.html", "about.html", "digests/index.html"} <= set(written)
    assert (out / "assets" / "sift.css").exists()


def test_every_public_url_exists(tmp_path):
    seed_week(tmp_path, "2026-26")
    seed_week(tmp_path, "2026-27")

    out = build(tmp_path)

    for name in (
        "digests/2026-26.html", "digests/2026-26.json", "digests/2026-26.png",
        "digests/2026-27.html", "digests/2026-27.json", "digests/2026-27.png",
        "digests/index.html", "digests/index.json", "digests/latest.json",
        "llms.txt", "site.webmanifest", "assets/og.png", "assets/favicon.svg",
        "assets/favicon.ico", "assets/favicon-16.png", "assets/favicon-32.png",
        "assets/apple-touch-icon.png",
    ):
        assert (out / name).exists(), name


def test_raster_favicons_are_the_published_ones(tmp_path):
    out = build(tmp_path)

    for name in ("favicon.ico", "favicon-16.png", "favicon-32.png", "apple-touch-icon.png"):
        assert (out / "assets" / name).read_bytes() == (REPO / "docs" / "assets" / name).read_bytes()


def test_digest_json_is_published_byte_for_byte(tmp_path):
    root = seed_week(tmp_path, run={"cost_usd": 0.2, "model": "m"}, extra_field=1)

    out = build(tmp_path)

    original = (root / "digests" / "2026-26.json").read_bytes()
    assert (out / "digests" / "2026-26.json").read_bytes() == original
    assert (out / "digests" / "latest.json").read_bytes() == original


def test_manifest_keeps_its_fields_and_lists_newest_first(tmp_path):
    seed_week(tmp_path, "2026-26", stories=[story(), story()])
    seed_week(tmp_path, "2026-27", run={"cost_usd": 0.217655})

    out = build(tmp_path)

    manifest = json.loads(read(out, "digests/index.json"))
    assert {"title", "tagline", "feeds_scanned", "latest", "digests"} <= set(manifest)
    assert manifest["latest"] == "2026-27"
    assert [d["week"] for d in manifest["digests"]] == ["2026-27", "2026-26"]
    newest = manifest["digests"][0]
    assert {"week", "range", "stories", "cost_usd", "html", "json"} <= set(newest)
    assert (newest["stories"], newest["json"], newest["cost_usd"]) == (1, "2026-27.json", 0.2177)
    llms = read(out, "llms.txt")
    assert "index.json" in llms and "latest.json" in llms


def test_cost_comes_from_cost_usd_when_there_is_no_run_block(tmp_path):
    seed_week(tmp_path, cost_usd=0.2177)

    out = build(tmp_path)

    assert json.loads(read(out, "digests/index.json"))["digests"][0]["cost_usd"] == 0.2177
    assert "$0.22" in read(out, "digests/index.html")


def test_an_unknown_cost_is_null_not_zero(tmp_path):
    seed_week(tmp_path, run={"cost_usd": None, "model": "mystery"})

    out = build(tmp_path)

    assert json.loads(read(out, "digests/index.json"))["digests"][0]["cost_usd"] is None
    assert "$0" not in read(out, "digests/index.html")


def test_reserved_json_names_are_not_digests(tmp_path):
    root = seed_week(tmp_path, "2026-27")
    for name in ("index", "latest"):
        (root / "digests" / f"{name}.json").write_text('{"stories": []}', encoding="utf-8")

    out = build(tmp_path)

    manifest = json.loads(read(out, "digests/index.json"))
    assert [d["week"] for d in manifest["digests"]] == ["2026-27"]


def test_an_empty_archive_still_builds(tmp_path):
    out = build(tmp_path)

    manifest = json.loads(read(out, "digests/index.json"))
    assert manifest["latest"] is None and manifest["digests"] == []
    assert not (out / "digests" / "latest.json").exists()
    assert (out / "llms.txt").exists()
    assert "No digests yet" in read(out, "digests/index.html")


def test_a_malformed_digest_is_logged_and_left_out_everywhere(tmp_path, caplog):
    root = seed_week(tmp_path, "2026-26")
    (root / "digests" / "2026-27.json").write_text("{not json", encoding="utf-8")
    (root / "digests" / "2026-28.json").write_text('{"stories": [{}]}', encoding="utf-8")
    (root / "digests" / "2026-99.json").write_text('{"stories": []}', encoding="utf-8")

    with caplog.at_level(logging.WARNING):
        out = build(tmp_path)

    for week in ("2026-27", "2026-28", "2026-99"):
        assert week in caplog.text
        assert not (out / "digests" / f"{week}.html").exists()
        assert not (out / "digests" / f"{week}.json").exists()
    manifest = json.loads(read(out, "digests/index.json"))
    assert [d["week"] for d in manifest["digests"]] == ["2026-26"]
    assert manifest["latest"] == "2026-26"


def test_the_week_is_the_file_name_and_missing_fields_get_defaults(tmp_path):
    root = seed_week(tmp_path)
    (root / "digests" / "2026-27.json").write_text(
        json.dumps({"week": "1999-01", "stories": [{"title": "Bare"}]}), encoding="utf-8"
    )

    out = build(tmp_path)

    assert "Week 2026-27" in read(out, "digests/2026-27.html")


def test_issue_pages_point_their_share_image_at_the_cover_card(tmp_path):
    seed_week(tmp_path)

    out = build(tmp_path)

    assert 'content="https://x.test/sift/digests/2026-26.png"' in read(out, "digests/2026-26.html")


def test_a_week_without_stories_shares_the_static_card(tmp_path):
    seed_week(tmp_path, stories=[], items=[])

    out = build(tmp_path)

    assert not (out / "digests" / "2026-26.png").exists()
    assert 'content="https://x.test/sift/assets/og.png"' in read(out, "digests/2026-26.html")


def test_pages_have_a_static_share_image_and_a_skip_link(tmp_path):
    out = build(tmp_path)

    index = read(out, "index.html")
    assert 'property="og:image"' in index and "assets/og.png" in index
    assert 'name="twitter:card" content="summary_large_image"' in index
    assert 'property="og:url" content="https://x.test/sift/' in index
    assert "Skip to content" in index


def test_markdown_is_rendered(tmp_path):
    out = build(tmp_path)

    about = read(out, "about.html")
    assert "About</h1>" in about and "World paragraph." in about


def test_a_missing_content_file_does_not_crash(tmp_path):
    (tmp_path / "content").mkdir()

    out = build(tmp_path)

    assert "missing" in read(out, "about.html").lower()


def test_an_unknown_marker_is_left_alone(tmp_path):
    seed_content(tmp_path, about="# About\n\n<!--sift:teleporter-->\n")

    out = build(tmp_path)

    assert "sift:teleporter" in read(out, "about.html")


def test_every_page_links_the_newest_issue_from_the_header(tmp_path):
    seed_week(tmp_path)

    out = build(tmp_path)

    for name in ("index.html", "about.html"):
        assert "Read Week 2026-26" in read(out, name)


def test_archive_rows_show_the_issue_lead_headline_newest_first(tmp_path):
    seed_week(tmp_path, "2026-26", stories=[story("GLM beats Claude")])
    seed_week(tmp_path, "2026-27")

    out = build(tmp_path)

    body = read(out, "digests/index.html")
    body = body[body.index('<ul class="archive"') :]
    assert "GLM beats Claude" in body
    assert body.index("2026-27") < body.index("2026-26")


def test_archive_advertises_the_next_issue_slot(tmp_path):
    seed_week(tmp_path, "2026-26")

    out = build(tmp_path)

    page = read(out, "digests/index.html")
    assert 'class="next-issue"' in page and "2026-27" in page
    assert 'data-next-issue data-week-end="2026-06-28"' in page
    assert 'src="../assets/fresh.js" defer' in page
    assert (out / "assets" / "fresh.js").exists()


def test_next_week_id_rolls_over_the_year():
    assert pages.next_week_id("2026-26") == "2026-27"
    # 2026 is a 53-week ISO year; 2025 is a 52-week one.
    assert pages.next_week_id("2026-52") == "2026-53"
    assert pages.next_week_id("2026-53") == "2027-01"
    assert pages.next_week_id("2025-52") == "2026-01"
    assert pages.next_week_id("nonsense") == ""


def test_the_build_never_asks_for_the_time_or_the_database():
    for module in SITE_MODULES:
        source = inspect.getsource(module)
        assert ".today(" not in source and ".now(" not in source, module.__name__
        assert "sqlite" not in source.lower(), module.__name__
        assert "store" not in [name for name in vars(module)], module.__name__


def test_two_processes_build_identical_bytes(tmp_path):
    seed_week(tmp_path, "2026-26", stories=[story(), story("Two", category="infra")])
    seed_week(tmp_path, "2026-28", items=[item(in_story=None), item("B", source="Z")])
    seed_content(tmp_path)
    script = (
        "import sys; from pathlib import Path; sys.path.insert(0, sys.argv[2]);"
        "from site_fixtures import build; build(Path(sys.argv[1]), out=sys.argv[3])"
    )
    for seed, out in (("1", "a"), ("2", "b")):
        subprocess.run(
            [sys.executable, "-c", script, str(tmp_path), str(REPO / "tests"), out],
            check=True,
            env={**os.environ, "PYTHONHASHSEED": seed},
        )

    first, second = tree(tmp_path / "a"), tree(tmp_path / "b")
    assert first.keys() == second.keys()
    assert [name for name in first if first[name] != second[name]] == []


def test_stylesheet_and_favicon_follow_the_palette(tmp_path):
    out = build(tmp_path)

    accent = theme.palette().accent
    assert f"--accent: {accent};" in read(out, "assets/sift.css")
    assert accent in read(out, "assets/favicon.svg")
    assert accent in read(out, "site.webmanifest")
    assert f'name="theme-color" content="{accent}"' in read(out, "index.html")


def test_no_stale_terracotta_hexes_remain_in_generated_css(tmp_path):
    css = read(build(tmp_path), "assets/sift.css")

    assert "#b4542e" not in css and "#f7f3ea" not in css


def test_stylesheet_ships_both_themes(tmp_path):
    css = read(build(tmp_path), "assets/sift.css")

    pal = theme.palette()
    assert "@media (prefers-color-scheme: light)" in css
    assert f"--bg: {pal.bg};" in css and f"--bg: {theme.light_palette(pal).bg};" in css
    assert "color-scheme: dark" in css and "color-scheme: light" in css


def test_stylesheet_braces_are_balanced(tmp_path):
    css = read(build(tmp_path), "assets/sift.css")

    assert css.count("{") == css.count("}")


def _rule(css, selector):
    start = css.index(selector)
    return css[start : css.index("}", start)]


def test_page_glow_cannot_widen_the_document(tmp_path):
    rule = _rule(read(build(tmp_path), "assets/sift.css"), ".page-glow {")

    assert "right: 0" in rule and "width: min(" in rule
    assert "-" not in rule.split("right:")[1].split(";")[0]


def test_links_and_controls_meet_the_44px_touch_target(tmp_path):
    css = read(build(tmp_path), "assets/sift.css")

    for selector in (
        ".brand {", ".masthead nav a {", ".footer-links a {", ".btn {", ".skip {",
        ".theme-toggle button {",
    ):
        assert "44px" in _rule(css, selector), f"{selector} has no 44px touch target"


def test_pages_carry_a_theme_toggle_of_real_buttons(tmp_path):
    page = read(build(tmp_path), "index.html")

    for choice in ("system", "light", "dark"):
        assert f'data-theme-choice="{choice}"' in page
    assert '<button type="button" data-theme-choice="system"' in page
    assert 'aria-label="Color theme"' in page


def test_the_stored_theme_is_applied_before_first_paint_and_survives_failure(tmp_path):
    page = read(build(tmp_path), "index.html")

    assert page.index("sift-theme") < page.index("<body>")
    bootstrap = page[page.index("sift-theme") - 300 : page.index("<body>")]
    assert "try {" in bootstrap and "catch" in bootstrap
