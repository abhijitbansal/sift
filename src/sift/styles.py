"""The site stylesheet. Every colour is a variable defined from the palette."""

from __future__ import annotations

from sift import theme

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
html { scroll-behavior: smooth; overflow-x: hidden; }
body { margin: 0; background: var(--bg); color: var(--text);
  font: 17px/1.55 var(--body); -webkit-font-smoothing: antialiased;
  text-rendering: optimizeLegibility; overflow-x: hidden; }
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

_HOME_CSS = """/* Home hero */
.hero { display: grid; grid-template-columns: minmax(0, 1.02fr) minmax(0, .98fr);
  gap: 2.5rem; align-items: center; padding: 2rem 0 1rem; }
.hero-copy { display: flex; flex-direction: column; gap: 1.6rem; max-width: 34rem; }
.hero h1 { font-size: clamp(3rem, 7.5vw, 6.5rem); line-height: .92; letter-spacing: -.045em;
  font-weight: 700; font-variation-settings: "opsz" 96; }
.hero h1 em { font-style: normal; color: var(--accent); }
.hero .deck { font-size: 1.2rem; line-height: 1.5; color: var(--text-2); }
.hero .deck strong { color: var(--text); font-weight: 600; }
.hero-cta { display: flex; flex-wrap: wrap; gap: .85rem; }
.hero-art { display: flex; justify-content: center; align-items: center; }
.hero-art svg { width: min(100%, 40rem); height: auto;
  filter: drop-shadow(0 30px 60px rgba(0,0,0,.45)); animation: floaty 7s ease-in-out infinite alternate; }
@keyframes floaty { from { transform: translateY(0); } to { transform: translateY(-12px); } }
.kicker { font-family: var(--mono); font-size: .75rem; font-weight: 500; letter-spacing: .16em;
  text-transform: uppercase; color: var(--muted); }
.kicker .dot { color: var(--accent); }

/* Latest-issue strip */
.latest { display: grid; grid-template-columns: 1.6fr repeat(3, 1fr) auto; align-items: center;
  gap: 0; padding: 1.25rem 1.6rem; margin: 1.5rem 0 0; background: var(--surface);
  border: 1px solid var(--line); border-radius: 16px;
  box-shadow: inset 0 1px 0 rgba(var(--glass-rgb), .08), 0 20px 50px rgba(0,0,0,.35); }
.latest .cell { display: flex; flex-direction: column; gap: .2rem; padding: 0 1.6rem;
  border-left: 1px solid var(--line); }
.latest .cell:first-child { padding-left: 0; border-left: 0; }
.latest .cell:last-child { padding-right: 0; }
.latest .lab { font-family: var(--mono); font-size: .68rem; letter-spacing: .14em;
  text-transform: uppercase; color: var(--muted); }
.latest .val { font-family: var(--display); font-size: 1.5rem; font-weight: 600;
  letter-spacing: -.02em; color: var(--text); line-height: 1.1; }
.latest .val small { font-family: var(--body); font-size: .92rem; font-weight: 400;
  color: var(--text-2); margin-left: .6rem; letter-spacing: 0; }
/* The week is a standalone navigational link, not prose, so it carries a full
   touch target rather than the line height it would otherwise inherit. */
.latest .val a { color: var(--text); min-height: 44px; display: inline-flex;
  align-items: center; flex-wrap: wrap; }
.latest .val a:hover { color: var(--accent); }
.latest .live { display: inline-flex; align-items: center; gap: .5rem; }
.latest .live i { width: .5rem; height: .5rem; border-radius: 50%; background: var(--live);
  box-shadow: 0 0 0 4px rgba(74,222,128,.15); }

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
  font-size: .95rem; display: block; overflow-x: auto; }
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
.pipeline .stage p { font-size: .9rem; line-height: 1.45; color: var(--text-2); margin: 0; }
.pipeline .stage .mod { font-family: var(--mono); font-size: .7rem; color: var(--muted); }
.pipeline-note { display: flex; align-items: center; gap: .9rem; font-family: var(--mono);
  font-size: .8rem; letter-spacing: .04em; color: var(--muted); margin: 1rem 0 0; }
.pipeline-note i { width: 1.6rem; height: 1px; background: var(--accent); flex: 0 0 1.6rem; }

"""

_ARCHIVE_CSS = """/* Archive */
.archive-controls { display: flex; flex-wrap: wrap; gap: .8rem; margin: 1.4rem 0 1.6rem; }
.archive-controls input, .archive-controls select { font: inherit; font-size: .95rem;
  color: var(--text); background: var(--surface); border: 1px solid var(--line);
  border-radius: 12px; padding: .7rem .9rem; min-height: 48px; }
.archive-controls input { flex: 1 1 16rem; }
.archive-controls input::placeholder { color: var(--muted); }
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
ul.archive .meta { font-family: var(--mono); font-size: .78rem; color: var(--muted);
  white-space: nowrap; text-align: right; }
.archive-empty { color: var(--muted); font-style: italic; }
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
.home-sources { margin-top: 3rem; padding-top: 1.6rem; border-top: 1px solid var(--line); }
.chips { display: flex; flex-wrap: wrap; gap: .5rem; margin: 1.2rem 0; }
.chip { display: inline-flex; align-items: center; gap: .5rem; min-height: 34px;
  padding: 0 .85rem; border-radius: 999px; background: var(--surface);
  border: 1px solid var(--line); color: var(--text-2); font-size: .88rem; }
.chip i { width: .5rem; height: .5rem; border-radius: 2px; flex: 0 0 .5rem; }
ul.feeds { list-style: none; padding: 0; margin: 1.4rem 0; max-width: none; }
ul.feeds li { display: flex; flex-wrap: wrap; align-items: baseline; gap: .6rem;
  padding: .85rem .2rem; border-bottom: 1px solid var(--line); }
ul.feeds li a { font-family: var(--display); font-weight: 600; font-size: 1.05rem;
  color: var(--text); }
ul.feeds li a:hover { color: var(--accent); }
.feed-meta { font-family: var(--mono); font-size: .72rem; letter-spacing: .06em;
  color: var(--muted); }
.feed-names { color: var(--text-2); line-height: 1.9; }

/* Category glyph legend, shared with the digest */
.glyph-row { display: flex; flex-wrap: wrap; gap: 1.4rem; margin: 1.4rem 0; }
.glyph-row span { display: inline-flex; align-items: center; gap: .5rem; font-size: .95rem;
  color: var(--text-2); }
.glyph-row svg { width: 1.8rem; height: 1.8rem; }

.site-footer { margin-top: 5rem; padding: 2.2rem 0 3rem; border-top: 1px solid var(--line); }
.footer-inner { display: flex; flex-wrap: wrap; justify-content: space-between;
  align-items: center; gap: 2rem; }
.site-footer p { color: var(--muted); font-size: .9rem; max-width: 34rem; margin: 0; }
.footer-links { display: flex; flex-wrap: wrap; gap: 1.6rem; }
.footer-links a { font-family: var(--mono); font-size: .72rem; letter-spacing: .1em;
  text-transform: uppercase; color: var(--muted); min-height: 44px;
  display: inline-flex; align-items: center; }
.footer-links a:hover { color: var(--text); }

@media (max-width: 60rem) {
  .hero { grid-template-columns: 1fr; gap: 1rem; }
  .hero-art { order: -1; }
  .hero-art svg { width: min(100%, 26rem); }
  .latest { grid-template-columns: 1fr 1fr; row-gap: 1.1rem; }
  .latest .cell { padding: 0; border-left: 0; }
  .latest .cell:last-child { grid-column: 1 / -1; }
  ul.archive li, .next-issue { grid-template-columns: 1fr; gap: .6rem; }
  ul.archive .meta { text-align: left; }
}
@media (max-width: 40rem) {
  .masthead-inner, main, .footer-inner { padding-left: 1.25rem; padding-right: 1.25rem; }
  .masthead-actions { order: -1; }
  .latest { grid-template-columns: 1fr; }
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
            _ARCHIVE_CSS,
        )
    )
