"""The archive index page."""

from __future__ import annotations

from html import escape

from sift.issues import Issue
from sift.pages import next_week_id
from sift.weeks import week_end, week_range


def _meta_line(issue: Issue) -> str:
    bits = [f"{len(issue.stories)} stories"]
    if issue.cost_usd:
        bits.append(f"${issue.cost_usd:.2f}")
    return " &middot; ".join(bits)


def _issue_row(issue: Issue) -> str:
    label = f"{issue.week} {week_range(issue.week)}".lower()
    return (
        f'<li data-label="{escape(label)}">'
        f'<a href="{escape(issue.week)}.html">'
        f'<span><span class="wk">{escape(issue.week)}</span>'
        f'<span class="rng">{escape(week_range(issue.week))}</span></span>'
        f'<span class="lead">{escape(issue.lead)}</span>'
        f'<span class="meta">{_meta_line(issue)}</span></a></li>'
    )


def _next_slot(latest: Issue) -> str:
    return (
        '<div class="next-issue">'
        f'<span class="wk">{escape(next_week_id(latest.week))}</span>'
        '<span class="pulse"><i></i><span data-next-issue '
        f'data-week-end="{week_end(latest.week)}">The next issue is due on a Sunday</span>'
        "</span></div>\n"
    )


def archive_body(issues: list[Issue]) -> str:
    if not issues:
        return "<h1>Archive</h1>\n<p>No digests yet. The first one appears here when it is published.</p>"
    options = "\n".join(
        f'<option value="{escape(i.week)}.html">Week {escape(i.week)} &middot; '
        f"{escape(week_range(i.week))}</option>"
        for i in issues
    )
    rows = "\n".join(_issue_row(issue) for issue in issues)
    return (
        "<h1>Archive</h1>\n"
        "<p>Each issue is a self-contained page with a JSON twin.</p>\n"
        '<div class="archive-controls">\n'
        '<input id="archive-filter" type="search" placeholder="Filter issues…" '
        'aria-label="Filter issues">\n'
        '<select id="archive-jump" aria-label="Jump to an issue">\n'
        '<option value="">Jump to an issue…</option>\n'
        f"{options}\n</select>\n</div>\n"
        f'<ul class="archive" id="archive-list">\n{rows}\n</ul>\n'
        '<p class="archive-empty" id="archive-empty" hidden>No issues match that filter.</p>\n'
        f"{_next_slot(issues[0])}"
        f"{_ARCHIVE_JS}"
    )


_ARCHIVE_JS = """<script>
(function () {
  var jump = document.getElementById('archive-jump');
  if (jump) jump.addEventListener('change', function () {
    if (this.value) window.location.href = this.value;
  });
  var filter = document.getElementById('archive-filter');
  var items = [].slice.call(document.querySelectorAll('#archive-list > li'));
  var empty = document.getElementById('archive-empty');
  if (filter) filter.addEventListener('input', function () {
    var q = this.value.trim().toLowerCase();
    var shown = 0;
    items.forEach(function (li) {
      var match = li.getAttribute('data-label').indexOf(q) !== -1;
      li.hidden = !match;
      if (match) shown++;
    });
    if (empty) empty.hidden = shown !== 0;
  });
})();
</script>
"""
