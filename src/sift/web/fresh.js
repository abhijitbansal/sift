/* "Next issue" and "this is old" depend on the reader's date, so they are worked
   out here and never written into a page. */
(function () {
  'use strict';

  var DAY = 86400000;
  var STALE_AFTER_DAYS = 9;
  var WEEKDAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
  var MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

  function utc(iso) {
    var parts = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || '');
    return parts ? Date.UTC(+parts[1], +parts[2] - 1, +parts[3]) : NaN;
  }

  /* The Sunday after the latest issue's week, rolled forward past missed ones. */
  function nextIssueLabel(weekEnd, today) {
    var next = utc(weekEnd) + 7 * DAY;
    var now = utc(today);
    if (isNaN(next) || isNaN(now)) return '';
    while (next < now) next += 7 * DAY;
    var date = new Date(next);
    return WEEKDAYS[date.getUTCDay()] + ', ' + MONTHS[date.getUTCMonth()] + ' ' +
      date.getUTCDate() + ', ' + date.getUTCFullYear();
  }

  function isStale(weekEnd, today) {
    return utc(today) - utc(weekEnd) > STALE_AFTER_DAYS * DAY;
  }

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = { nextIssueLabel: nextIssueLabel, isStale: isStale };
  }
  if (typeof document === 'undefined') return;

  var today = new Date().toISOString().slice(0, 10);
  Array.prototype.forEach.call(document.querySelectorAll('[data-next-issue]'), function (el) {
    var label = nextIssueLabel(el.getAttribute('data-week-end'), today);
    if (label) el.textContent = 'Next issue due ' + label;
  });
  Array.prototype.forEach.call(document.querySelectorAll('[data-stale]'), function (el) {
    el.hidden = !isStale(el.getAttribute('data-week-end'), today);
  });
})();
