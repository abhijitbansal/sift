"""The About page, the old URLs that now point at it, and copy that must be true.

These build from the repository's own content/ so that the real words are what
gets checked.
"""

import re

import pytest
from site_fixtures import REPO, make_cfg, read, seed_week, story

from sift import card, pages, site
from sift.config import Feed

OLD_PAGES = {
    "how-it-works": "about.html#how-it-works",
    "features": "about.html#how-it-works",
    "sources": "about.html#sources",
    "guide": "about.html#run-your-own",
    "roadmap": "about.html",
}

# Things that stopped being true, or were never true of the new pipeline.
UNTRUE = re.compile(
    r"sqlite|sift\.db|launchd|nitter|add-x|\bx\.com|twitter\.com|\bon X\b|X handle|"
    r"one reader|local and free|local &amp; free|local & free|few cents|cents per|"
    r"\$\d+(\.\d+)? (a|per) (run|week)",
    re.IGNORECASE,
)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("about")
    seed_week(root, "2026-26", stories=[story()])
    cfg = make_cfg(
        Feed("Alpha <Feed>", "https://alpha.example/rss", "tooling", 1.0),
        Feed("Beta", "https://beta.example/rss", None, 0.5),
    )
    site.build_site(root / "archive", root / "out", cfg, REPO / "content")
    return root / "out"


def test_the_navigation_is_this_week_archive_about(built):
    page = read(built, "about.html")

    nav = page[page.index('<nav aria-label="Primary">') : page.index("</nav>")]
    assert re.findall(r">([^<>]+)</a>", nav) == ["This week", "Archive", "About"]


@pytest.mark.parametrize("slug,target", sorted(OLD_PAGES.items()))
def test_every_old_url_redirects_to_about(built, slug, target):
    page = read(built, f"{slug}.html")

    assert f'<meta http-equiv="refresh" content="0; url={target}">' in page
    assert f'href="{target}"' in page
    assert 'rel="canonical" href="https://x.test/sift/about.html' in page
    if "#" in target:
        assert f'id="{target.split("#")[1]}"' in read(built, "about.html")


def test_about_lists_the_configured_sources(built):
    page = read(built, "about.html")

    assert "Alpha &lt;Feed&gt;" in page and "weight 0.5" in page
    assert 'href="https://beta.example/rss"' in page


def test_about_describes_the_pipeline_that_actually_runs(built):
    text = read(built, "about.html")

    for phrase in (
        "GitHub Actions", "Sunday", "<code>archive</code> branch", "one Claude call",
        "fallback model", "21 days", "re-rendered", "content is not",
        "ANTHROPIC_API_KEY", "SIFT_PUBLISH", "uv run sift site",
        "digests/index.json", "digests/latest.json", "llms.txt", "feed.xml",
    ):
        assert phrase in text, phrase


def test_about_keeps_the_isometric_graphics(built):
    page = read(built, "about.html")

    assert "ONE CLAUDE CALL" in page  # the sieve's own label
    assert 'class="pipeline"' in page and 'class="glyph-row"' in page
    assert page.count("<svg") >= len(pages.PIPELINE_STEPS) + 6
    assert "Weight &amp; cut" in page
    for label in ("Models &amp; Research", "Tooling", "Infra", "Policy", "Business"):
        assert label in page
    assert "<!--sift:" not in page


def test_every_iso_variable_used_is_defined_in_the_css(built):
    css = read(built, "assets/sift.css")
    used = set(re.findall(r"var\((--iso-[a-z0-9-]+)", read(built, "about.html")))

    assert used
    for name in sorted(used):
        assert f"{name}:" in css, f"{name} is referenced but never defined"


def test_no_published_page_says_anything_untrue(built):
    for path in sorted(built.rglob("*")):
        if path.name == "fall.bundle.js":  # three.js, not our words
            continue
        if path.suffix in {".html", ".txt", ".xml", ".json", ".css", ".js", ".webmanifest"}:
            found = UNTRUE.search(path.read_text(encoding="utf-8"))
            assert found is None, f"{path.relative_to(built)}: {found.group(0)!r}"


def test_the_readme_and_card_say_nothing_untrue():
    for path in (REPO / "README.md", REPO / "content" / "about.md", card.__file__):
        found = UNTRUE.search(open(path, encoding="utf-8").read())
        assert found is None, f"{path}: {found.group(0)!r}"


def test_about_is_the_only_content_page():
    assert sorted(p.name for p in (REPO / "content").iterdir()) == ["about.md"]


def test_llms_txt_documents_the_additions(built):
    guide = read(built, "llms.txt")

    for phrase in ("feed.xml", "assets/search.json", "continues", "run", "null"):
        assert phrase in guide, phrase


def test_issue_pages_link_back_to_this_week_and_about(built):
    page = read(built, "digests/2026-26.html")

    assert 'href="index.html"' in page and 'href="../about.html"' in page


def test_the_share_card_survives_a_card_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(card, "render_static_card", lambda path: False)

    site.build_site(tmp_path / "archive", tmp_path / "out", make_cfg(), REPO / "content")

    assert (tmp_path / "out" / "assets" / "og.png").read_bytes().startswith(b"\x89PNG")
