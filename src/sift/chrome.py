"""The page shell every site page shares: head, header, footer, theme controls."""

from __future__ import annotations

import json
from html import escape

from sift import iso, theme
from sift.config import Config
from sift.meta import abs_url, og_tags

TAGLINE = "A weekly dispatch of AI signal — curated for one reader"

# The palette every generated surface reads from. Swapping this one name
# restyles the site, the digests, the cover cards and the favicon together.
PALETTE = theme.palette()

NAV = [
    ("index.html", "This week", "index"),
    ("digests/index.html", "Archive", "digests"),
    ("about.html", "About", "about"),
]

# Applied before first paint so a stored choice never flashes the wrong theme.
# Wrapped in try/catch because storage throws outright in some privacy modes.
THEME_BOOTSTRAP = """<script>
(function () {
  try {
    var t = localStorage.getItem('sift-theme');
    if (t === 'light' || t === 'dark') document.documentElement.dataset.theme = t;
  } catch (e) {}
})();
</script>"""

_THEME_ICONS = {
    "system": (
        '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.5" '
        'aria-hidden="true"><rect x="2.5" y="4" width="15" height="10" rx="1.6"></rect>'
        '<path d="M7 17h6" stroke-linecap="round"></path></svg>'
    ),
    "light": (
        '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.5" '
        'aria-hidden="true"><circle cx="10" cy="10" r="3.6"></circle>'
        '<path d="M10 2v2M10 16v2M2 10h2M16 10h2M4.6 4.6l1.4 1.4M14 14l1.4 1.4'
        'M15.4 4.6L14 6M6 14l-1.4 1.4" stroke-linecap="round"></path></svg>'
    ),
    "dark": (
        '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.5" '
        'aria-hidden="true"><path d="M16 11.7A6.5 6.5 0 1 1 8.3 4a5.2 5.2 0 0 0 7.7 7.7z" '
        'stroke-linejoin="round"></path></svg>'
    ),
}

THEME_TOGGLE = (
    '<div class="theme-toggle" role="group" aria-label="Color theme">'
    + "".join(
        f'<button type="button" data-theme-choice="{choice}" '
        f'title="{label}" aria-label="{label}">{_THEME_ICONS[choice]}</button>'
        for choice, label in (
            ("system", "Match system theme"),
            ("light", "Light theme"),
            ("dark", "Dark theme"),
        )
    )
    + "</div>"
)

THEME_JS = """<script>
(function () {
  var root = document.documentElement;
  var buttons = [].slice.call(document.querySelectorAll('[data-theme-choice]'));
  if (!buttons.length) return;
  function current() {
    try { return localStorage.getItem('sift-theme') || 'system'; } catch (e) { return 'system'; }
  }
  function paint() {
    var choice = current();
    buttons.forEach(function (b) {
      var on = b.getAttribute('data-theme-choice') === choice;
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }
  buttons.forEach(function (b) {
    b.addEventListener('click', function () {
      var choice = b.getAttribute('data-theme-choice');
      try {
        if (choice === 'system') localStorage.removeItem('sift-theme');
        else localStorage.setItem('sift-theme', choice);
      } catch (e) {}
      if (choice === 'system') delete root.dataset.theme;
      else root.dataset.theme = choice;
      paint();
    });
  });
  paint();
})();
</script>"""


ARROW_SVG = (
    '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="M3 8h10M9 4l4 4-4 4"></path></svg>'
)


def script_json(data) -> str:
    """JSON safe to place inside a <script> element: with <, > and & escaped, no
    string in it can close the element or open a comment."""
    encoded = json.dumps(data, separators=(",", ":"))
    return encoded.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def wrap(
    title: str, body_html: str, *, prefix: str, active: str, cfg: Config, rel: str,
    latest_week: str | None = None,
) -> str:
    nav_links = "".join(
        f'<a href="{prefix}{href}"'
        + (' class="active"' if slug == active else "")
        + f">{escape(label)}</a>"
        for href, label, slug in NAV
    )
    footer_links = "".join(
        f'<a href="{prefix}{href}">{escape(label)}</a>'
        for href, label, _ in NAV
    )
    cta = (
        f'<a class="btn btn-primary" href="{prefix}digests/{escape(latest_week)}.html">'
        f"Read Week {escape(latest_week)}{ARROW_SVG}</a>"
        if latest_week
        else ""
    )
    og = og_tags(
        title=title,
        description=TAGLINE,
        url=abs_url(cfg.site_url, rel),
        image=abs_url(cfg.site_url, "assets/og.png"),
        image_alt="Sift — a weekly dispatch of AI signal",
    )
    return _PAGE.format(
        title=escape(title),
        og=og,
        css=f"{prefix}assets/sift.css",
        favicon=f"{prefix}assets/favicon.svg",
        ico=f"{prefix}assets/favicon.ico",
        apple=f"{prefix}assets/apple-touch-icon.png",
        manifest=f"{prefix}site.webmanifest",
        theme_color=PALETTE.accent,
        feed=f"{prefix}feed.xml",
        theme_bootstrap=THEME_BOOTSTRAP,
        theme_toggle=THEME_TOGGLE,
        theme_js=THEME_JS,
        fresh_js=f"{prefix}assets/fresh.js",
        fonts=theme.GOOGLE_FONTS_HREF,
        brand=f"{prefix}index.html",
        mark=iso.mark(PALETTE, size=32),
        nav=nav_links,
        footer_nav=footer_links,
        cta=cta,
        body=body_html,
    )


_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="A weekly dispatch of AI signal — curated for one reader.">
<link rel="icon" href="{favicon}" type="image/svg+xml">
<link rel="icon" href="{ico}" sizes="32x32" type="image/x-icon">
<link rel="apple-touch-icon" href="{apple}">
<link rel="manifest" href="{manifest}">
<link rel="alternate" type="application/rss+xml" title="Sift" href="{feed}">
<meta name="theme-color" content="{theme_color}">
{og}
{theme_bootstrap}
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="{fonts}" rel="stylesheet">
<link rel="stylesheet" href="{css}">
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<div class="page-glow" aria-hidden="true"></div>
<header class="masthead">
<div class="masthead-inner">
<a class="brand" href="{brand}">{mark}<span>Sift<b>.</b></span></a>
<nav aria-label="Primary">{nav}</nav>
<div class="masthead-actions">{theme_toggle}{cta}</div>
</div>
</header>
<main id="main">
{body}
</main>
<footer class="site-footer">
<div class="footer-inner">
<p>Sift &mdash; a weekly AI-news curation pipeline for one reader. One Claude call
per week; everything else local and free.</p>
<div class="footer-links">{footer_nav}</div>
</div>
</footer>
{theme_js}
<script src="{fresh_js}" defer></script>
</body>
</html>
"""


def favicon_svg() -> str:
    return iso.favicon(PALETTE)


def webmanifest() -> str:
    return json.dumps(
        {
            "name": "Sift",
            "short_name": "Sift",
            "description": "A weekly AI-news digest, curated for one reader.",
            "theme_color": PALETTE.accent,
            "background_color": PALETTE.bg,
            "display": "minimal-ui",
            "icons": [
                {"src": "assets/favicon.svg", "type": "image/svg+xml", "sizes": "any"},
                {"src": "assets/favicon-32.png", "type": "image/png", "sizes": "32x32"},
                {"src": "assets/favicon-16.png", "type": "image/png", "sizes": "16x16"},
                {"src": "assets/apple-touch-icon.png", "type": "image/png", "sizes": "180x180"},
            ],
        },
        indent=2,
    ) + "\n"
