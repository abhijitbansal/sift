"""The site stylesheet. Every colour is a variable defined from the palette."""

from __future__ import annotations

from sift import scene, theme

_FONT_VARIABLES = f"""  --display: {theme.FONT_DISPLAY};
  --body: {theme.FONT_BODY};
  --mono: {theme.FONT_MONO};
  --line: rgba(var(--glass-rgb), .10);
  --line-2: rgba(var(--glass-rgb), .18);
  --surface: rgba(var(--glass-rgb), .045);
  --surface-2: rgba(var(--glass-rgb), .08);
  --glow: .30;
  --page-glow: .16;"""

_SHELL_CSS = """/* A coloured halo that reads as depth on a dark ground reads as a smudge on a
   pale one, so both glows are dialled back in the light theme. */
@media (prefers-color-scheme: light) {
  :root { --glow: .16; --page-glow: .10; }
}
* { box-sizing: border-box; }
/* "hidden" would make the page its own scroll box, and nothing inside could stick. */
html { scroll-behavior: smooth; overflow-x: clip; }
body { margin: 0; background: var(--bg); color: var(--text);
  font: 17px/1.55 var(--body); -webkit-font-smoothing: antialiased;
  text-rendering: optimizeLegibility; overflow-x: clip; }
a { color: var(--accent); text-decoration: none; }
a:hover { color: var(--accent-hi); }
::selection { background: var(--accent); color: var(--accent-ink); }
:focus-visible { outline: 2px solid var(--accent); outline-offset: 3px; border-radius: 4px; }
h1, h2, h3, h4 { font-family: var(--display); font-optical-sizing: auto;
  text-wrap: balance; margin: 0; }
p { margin: 0; text-wrap: pretty; }
img, svg { max-width: 100%; }

.skip { position: absolute; left: -9999px; top: 0; z-index: 90; background: var(--accent);
  color: var(--accent-ink); font-family: var(--mono); font-size: .75rem; font-weight: 500;
  padding: .7rem 1.1rem; border-radius: 0 0 10px 0; min-height: 44px;
  display: inline-flex; align-items: center; }
.skip:focus { left: 0; }

/* A single soft light source behind the top of every page. */
.page-glow { position: absolute; top: -300px; right: 0; width: min(56rem, 100%);
  height: 900px; border-radius: 50%; pointer-events: none; z-index: 0;
  background: radial-gradient(closest-side, rgba(var(--accent-rgb), var(--page-glow)),
    rgba(var(--accent-rgb), 0) 100%); }

.masthead, main, .site-footer { position: relative; z-index: 1; }
.masthead-inner, main, .footer-inner { width: 100%; max-width: 72rem; margin: 0 auto;
  padding-left: 2rem; padding-right: 2rem; }
.masthead-inner { display: flex; align-items: center; justify-content: space-between;
  gap: 1.5rem; min-height: 5rem; flex-wrap: wrap; }
.brand { display: inline-flex; align-items: center; gap: .55rem; min-height: 44px;
  font-family: var(--display); font-weight: 800; font-size: 1.7rem; letter-spacing: -.03em;
  color: var(--text); font-variation-settings: "opsz" 96; }
.brand b { color: var(--accent); }
.brand svg { width: 2rem; height: 2rem; }
.masthead nav { display: flex; flex-wrap: wrap; gap: 1.6rem; }
.masthead nav a { font-family: var(--mono); font-size: .72rem; font-weight: 500;
  letter-spacing: .12em; text-transform: uppercase; color: var(--muted); min-height: 44px;
  display: inline-flex; align-items: center; border-bottom: 1px solid transparent;
  transition: color .15s, border-color .15s; }
.masthead nav a:hover { color: var(--text); }
.masthead nav a.active { color: var(--text); border-bottom-color: var(--accent); }

.masthead-actions { display: flex; align-items: center; gap: .8rem; }
.theme-toggle { display: inline-flex; align-items: center; gap: 2px; padding: 3px;
  border-radius: 12px; background: var(--surface); border: 1px solid var(--line); }
.theme-toggle button { display: inline-flex; align-items: center; justify-content: center;
  width: 44px; height: 44px; padding: 0; border: 0; border-radius: 9px; cursor: pointer;
  background: transparent; color: var(--muted); transition: background .15s, color .15s; }
.theme-toggle button svg { width: 17px; height: 17px; }
.theme-toggle button:hover { color: var(--text); }
.theme-toggle button[aria-pressed="true"] { background: var(--surface-2); color: var(--accent-hi); }
.theme-toggle button:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }

.btn { display: inline-flex; align-items: center; justify-content: center; gap: .6rem;
  min-height: 44px; padding: 0 1.15rem; border-radius: 12px; font-family: var(--body);
  font-weight: 600; font-size: .92rem; white-space: nowrap; }
.btn svg { width: 1rem; height: 1rem; }
.btn-primary { background: var(--accent); color: var(--accent-ink);
  box-shadow: 0 10px 30px rgba(var(--accent-rgb), var(--glow)),
    inset 0 1px 0 rgba(255,255,255,.25); }
.btn-primary:hover { background: var(--accent-hi); color: var(--accent-ink); }
.btn-ghost { background: var(--surface); color: var(--text); border: 1px solid var(--line-2); }
.btn-ghost:hover { border-color: var(--accent); color: var(--text); }

main { padding-top: 2rem; padding-bottom: 1rem; }

"""

_HOME_CSS = """/* This week: lead, stories, what fell through */
.kicker { font-family: var(--mono); font-size: .75rem; font-weight: 500; letter-spacing: .16em;
  text-transform: uppercase; color: var(--muted); }
.kicker .dot { color: var(--accent); }
.hero-cta { display: flex; flex-wrap: wrap; gap: .85rem; margin: 1.4rem 0; }
.hero-art { display: flex; justify-content: center; margin: 1.4rem 0; }
.hero-art svg { width: min(100%, 30rem); height: auto;
  filter: drop-shadow(0 30px 60px rgba(0,0,0,.45)); }

.week-lead { padding: 1.5rem 0 .5rem; }
main .week-lead h1 { font-size: clamp(2.3rem, 6.5vw, 4.8rem); line-height: 1; max-width: 22ch;
  overflow-wrap: break-word; }
.week-lead h1 a { display: inline-block; min-height: 44px; color: var(--text); }
.week-lead h1 a:hover { color: var(--accent-hi); }
.week-lead .deck { font-size: 1.2rem; line-height: 1.5; }
.week-stats { display: flex; flex-wrap: wrap; gap: .5rem 1.6rem; font-family: var(--mono);
  font-size: .85rem; color: var(--muted); }
.week-stats b { color: var(--accent-hi); font-size: 1.3rem; font-weight: 500; }
.next-due { font-family: var(--mono); font-size: 1rem; }
.stale { border: 1px solid var(--accent); border-radius: 12px; padding: .8rem 1rem; }
.stale[hidden] { display: none; }
#stories { scroll-margin-top: 1rem; }

main ol.stories { list-style: none; padding: 0; margin: 0; max-width: none; counter-reset: story; }
.story { position: relative; counter-increment: story; min-width: 0;
  padding: 1.6rem 0 1.4rem 4rem; border-top: 1px solid var(--line); scroll-margin-top: 1rem; }
.story::before { content: counter(story); position: absolute; left: 0; top: 1.6rem;
  width: 2.75rem; height: 2.75rem; border-radius: 12px; display: flex; align-items: center;
  justify-content: center; font-family: var(--display); font-weight: 700; font-size: 1.25rem;
  color: var(--accent-ink); background: var(--c, var(--accent)); }
.story-meta { display: flex; flex-wrap: wrap; align-items: center; gap: .3rem .9rem;
  font-family: var(--mono); font-size: .75rem; text-transform: uppercase; letter-spacing: .1em; }
main .story-meta { margin: 0; }
.story-meta svg { width: 1.8rem; height: 1.8rem; }
main .story h3 { font-size: clamp(1.3rem, 2.6vw, 1.7rem); line-height: 1.2; margin: .4rem 0;
  overflow-wrap: break-word; }
.story h3 a { display: inline-block; min-height: 44px; color: var(--text); }
.story h3 a:hover { color: var(--accent-hi); }
.story .why { font-size: 1rem; color: var(--muted); }
.story .flag { display: inline-block; font-family: var(--mono); font-size: .75rem;
  text-transform: uppercase; letter-spacing: .08em; color: var(--accent-hi);
  border: 1px solid var(--accent); border-radius: 6px; padding: .2rem .5rem; margin: 0; }
.sources { display: flex; flex-wrap: wrap; gap: .5rem; margin: .8rem 0 0; }
.sources .chip { display: inline-flex; align-items: center; gap: .5rem; min-height: 44px;
  max-width: 100%; padding: 0 1rem 0 .5rem; border-radius: 999px; background: var(--surface);
  border: 1px solid var(--line); color: var(--text-2); font-size: 1rem; overflow-wrap: anywhere; }
.sources .chip:hover { border-color: var(--accent); color: var(--accent-hi); }
.sources .chip i { width: 1.5rem; height: 1.5rem; flex: 0 0 1.5rem; border-radius: 50%;
  display: flex; align-items: center; justify-content: center; color: #fff;
  font: 700 .75rem/1 var(--mono); }
.sources .chip .n { color: var(--muted); }
.more-link { display: inline-flex; align-items: center; gap: .5rem; min-height: 44px; }
.more-link svg { width: 1rem; height: 1rem; flex: 0 0 1rem; }

.fell summary { display: flex; align-items: center; min-height: 44px; cursor: pointer;
  color: var(--accent); }
main ul.fell-list { list-style: none; padding: 0; max-width: none; columns: 2 22rem;
  column-gap: 2rem; }
.fell-list li { break-inside: avoid; border-bottom: 1px solid var(--line); padding: .2rem 0; }
main .fell-list li { margin: 0; }
.fell-list a { display: flex; align-items: center; min-height: 44px; color: var(--text-2);
  overflow-wrap: anywhere; }
.fell-list a:hover { color: var(--accent-hi); }
.fell-list span { display: block; font-family: var(--mono); font-size: .75rem;
  color: var(--muted); }

/* Every week, sideways. The reversed row makes the box open at its newest end
   without a script, while the list inside stays in reading order. */
.timeline { min-width: 0; }
.timeline-scroll { display: flex; flex-direction: row-reverse; overflow-x: auto;
  overscroll-behavior-x: contain; padding: .4rem; }
main .timeline ol { list-style: none; display: flex; flex: 0 0 auto; gap: .7rem;
  max-width: none; padding: 0; margin: 0 auto 0 0; }
main .timeline li { display: flex; flex: 0 0 13rem; margin: 0; }
.timeline a, .timeline li > div { display: flex; flex-direction: column; gap: .3rem;
  width: 100%; min-height: 44px; padding: .9rem 1rem; border-radius: 14px;
  background: var(--surface); border: 1px solid var(--line); color: var(--text-2); }
.timeline a:hover { border-color: var(--accent); color: var(--text); }
.timeline li.gap > div { background: transparent; border: 1px dashed var(--line-2);
  color: var(--muted); }
.timeline .wk { font-family: var(--display); font-weight: 600; font-size: 1.15rem;
  color: var(--text); }
.timeline .rng { font-family: var(--mono); font-size: .72rem; color: var(--muted); }
.timeline .lead { font-size: 1rem; line-height: 1.35; display: -webkit-box; overflow: hidden;
  -webkit-box-orient: vertical; -webkit-line-clamp: 4; }

/* Prose */
main h1 { font-size: clamp(2.4rem, 5vw, 3.6rem); line-height: 1; letter-spacing: -.04em;
  font-weight: 700; margin: 1rem 0 1.2rem; font-variation-settings: "opsz" 96; }
main h2 { font-size: clamp(1.6rem, 3vw, 2.1rem); line-height: 1.1; letter-spacing: -.03em;
  font-weight: 600; margin: 3rem 0 1rem; }
main h3 { font-size: 1.2rem; font-weight: 600; letter-spacing: -.015em; margin: 2rem 0 .5rem; }
main p { margin: .9rem 0; color: var(--text-2); max-width: 46rem; }
main strong { color: var(--text); font-weight: 600; }
main ul, main ol { color: var(--text-2); max-width: 46rem; padding-left: 1.3rem; }
main li { margin: .5rem 0; }
main li::marker { color: var(--accent); }
code { font-family: var(--mono); font-size: .86em; color: var(--accent-hi);
  background: var(--surface-2); padding: .1rem .4rem; border-radius: 5px; }
pre { background: var(--surface); border: 1px solid var(--line); border-radius: 12px;
  padding: 1.1rem 1.3rem; overflow-x: auto; max-width: 46rem; }
pre code { background: none; padding: 0; color: var(--text-2); }
blockquote { border-left: 2px solid var(--accent); margin: 1.4rem 0; padding: .2rem 1.2rem;
  color: var(--muted); }
table { border-collapse: collapse; width: 100%; max-width: 52rem; margin: 1.4rem 0;
  font-size: 1rem; display: block; overflow-x: auto; }
th, td { border-bottom: 1px solid var(--line); padding: .7rem .8rem; text-align: left;
  vertical-align: top; color: var(--text-2); }
th { font-family: var(--mono); font-weight: 500; font-size: .72rem; letter-spacing: .1em;
  text-transform: uppercase; color: var(--muted); }
td code { white-space: nowrap; }

/* Generated pipeline */
.pipeline { display: grid; grid-template-columns: repeat(auto-fit, minmax(11rem, 1fr));
  gap: 1rem; margin: 2rem 0 1rem; }
.pipeline .stage { display: flex; flex-direction: column; align-items: center; gap: .35rem;
  text-align: center; padding: 1rem .6rem; border-radius: 14px; border: 1px solid transparent; }
.pipeline .stage.paid { border-color: rgba(var(--accent-rgb), .35); background: rgba(var(--accent-rgb), .07); }
.pipeline .stage svg { width: 100%; max-width: 11rem; height: auto; }
.pipeline .stage .n { font-family: var(--mono); font-size: .68rem; letter-spacing: .16em;
  color: var(--muted); }
.pipeline .stage h4 { font-size: 1.15rem; font-weight: 600; letter-spacing: -.02em; }
.pipeline .stage.paid h4 { color: var(--accent-hi); }
.pipeline .stage p { font-size: 1rem; line-height: 1.45; color: var(--text-2); margin: 0; }
.pipeline .stage .mod { font-family: var(--mono); font-size: .7rem; color: var(--muted); }
.pipeline-note { display: flex; align-items: center; gap: .9rem; font-family: var(--mono);
  font-size: .8rem; letter-spacing: .04em; color: var(--muted); margin: 1rem 0 0; }
.pipeline-note i { width: 1.6rem; height: 1px; background: var(--accent); flex: 0 0 1.6rem; }

"""

_ARCHIVE_CSS = """/* Archive, search and storylines */
.search label { display: block; color: var(--text-2); margin-bottom: .5rem; }
.search input { width: 100%; max-width: 46rem; min-height: 44px; font: inherit;
  color: var(--text); background: var(--surface); border: 1px solid var(--line-2);
  border-radius: 12px; padding: .7rem .9rem; }
main ul.search-results, main ul.threads { list-style: none; padding: 0; }
.search-results li, .threads li { border-bottom: 1px solid var(--line); padding: .5rem 0;
  overflow-wrap: break-word; }
.search-results a, .threads a { display: flex; align-items: center; min-height: 44px;
  font-family: var(--display); font-weight: 600; font-size: 1.15rem; color: var(--text); }
.search-results a:hover, .threads a:hover { color: var(--accent-hi); }
.search-results span, .threads span { font-family: var(--mono); font-size: .78rem;
  color: var(--muted); }
main ol.steps { padding-left: 1.3rem; }
.steps h2 a { display: inline-block; min-height: 44px; color: var(--text); }
main .steps h2 { font-size: 1.4rem; margin: .3rem 0; }
ul.archive { list-style: none; padding: 0; margin: 0; max-width: none; }
ul.archive li { display: grid; grid-template-columns: 9rem minmax(0, 1fr) auto;
  gap: 1.6rem; align-items: center; padding: 1.3rem 1.1rem;
  border-top: 1px solid var(--line); border-radius: 12px; }
ul.archive li:last-of-type { border-bottom: 1px solid var(--line); }
ul.archive li:hover { background: var(--surface); }
ul.archive a { display: contents; color: var(--text); }
ul.archive .wk { font-family: var(--display); font-size: 1.4rem; font-weight: 600;
  letter-spacing: -.02em; }
ul.archive .rng { display: block; font-family: var(--mono); font-size: .76rem;
  letter-spacing: .04em; color: var(--muted); margin-top: .2rem; }
ul.archive .lead { font-size: 1.02rem; line-height: 1.4; color: var(--text-2); }
ul.archive li.gap { color: var(--muted); border-style: dashed; }
ul.archive li.gap:hover { background: transparent; }
ul.archive .meta { font-family: var(--mono); font-size: .78rem; color: var(--muted);
  white-space: nowrap; text-align: right; }
.next-issue { display: grid; grid-template-columns: 9rem minmax(0, 1fr); gap: 1.6rem;
  align-items: center; padding: 1.3rem 1.1rem; margin-top: .4rem;
  border: 1px dashed var(--line-2); border-radius: 12px; color: var(--muted); }
.next-issue .wk { font-family: var(--display); font-size: 1.3rem; font-weight: 600;
  letter-spacing: -.02em; }
.next-issue b { color: var(--accent-hi); font-weight: 600; }
.next-issue .pulse { display: inline-flex; align-items: center; gap: .6rem; }
.next-issue .pulse i { width: .5rem; height: .5rem; border-radius: 50%; background: var(--accent);
  animation: emberPulse 1.6s ease-in-out infinite alternate; }
@keyframes emberPulse { from { opacity: .55; } to { opacity: 1; } }

/* Sources */
ul.feeds { list-style: none; padding: 0; margin: 1.4rem 0; max-width: none; }
ul.feeds li { display: flex; flex-wrap: wrap; align-items: baseline; gap: .6rem;
  padding: .85rem .2rem; border-bottom: 1px solid var(--line); }
ul.feeds li a { display: inline-flex; align-items: center; min-height: 44px; font-family: var(--display); font-weight: 600; font-size: 1.05rem;
  color: var(--text); }
ul.feeds li a:hover { color: var(--accent); }
.feed-meta { font-family: var(--mono); font-size: .72rem; letter-spacing: .06em;
  color: var(--muted); }

/* Category glyph legend, shared with the digest */
.glyph-row { display: flex; flex-wrap: wrap; gap: 1.4rem; margin: 1.4rem 0; }
.glyph-row span { display: inline-flex; align-items: center; gap: .5rem; font-size: 1rem;
  color: var(--text-2); }
.glyph-row svg { width: 1.8rem; height: 1.8rem; }

.site-footer { margin-top: 5rem; padding: 2.2rem 0 3rem; border-top: 1px solid var(--line); }
.footer-inner { display: flex; flex-wrap: wrap; justify-content: space-between;
  align-items: center; gap: 2rem; }
.site-footer p { color: var(--muted); font-size: 1rem; max-width: 34rem; margin: 0; }
.footer-links { display: flex; flex-wrap: wrap; gap: 1.6rem; }
.footer-links a { font-family: var(--mono); font-size: .72rem; letter-spacing: .1em;
  text-transform: uppercase; color: var(--muted); min-height: 44px;
  display: inline-flex; align-items: center; }
.footer-links a:hover { color: var(--text); }

@media (max-width: 60rem) {
  ul.archive li, .next-issue { grid-template-columns: 1fr; gap: .6rem; }
  ul.archive .meta { text-align: left; }
}
@media (max-width: 40rem) {
  .masthead-inner, main, .footer-inner { padding-left: 1.25rem; padding-right: 1.25rem; }
  .masthead-actions .btn { display: none; } /* "This week" in the nav goes there too */
  .masthead nav { order: 3; width: 100%; }
  .story { padding-left: 0; padding-top: 5rem; }
}
@media (prefers-reduced-motion: reduce) {
  * { animation: none !important; transition: none !important; }
  html { scroll-behavior: auto; }
}
"""


def site_css(pal: theme.Palette) -> str:
    """The whole stylesheet for one palette, both themes."""
    return "\n".join(
        (
            theme.theme_blocks(pal, extra=_FONT_VARIABLES),
            theme.category_selectors(pal),
            _SHELL_CSS,
            _HOME_CSS,
            scene.CSS,
            _ARCHIVE_CSS,
        )
    )
