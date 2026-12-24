/* Search across every story. Everything from the index is written with
   textContent: the text comes from remote feeds. */
(function () {
  'use strict';

  var LIMIT = 50;

  function words(query) {
    return String(query).toLowerCase().split(/\s+/).filter(Boolean);
  }

  /* Every word must appear in the headline, summary or source. */
  function matches(entry, query) {
    var wanted = words(query);
    var text = [entry.title, entry.summary, entry.source].join(' ').toLowerCase();
    return wanted.length > 0 && wanted.every(function (word) {
      return text.indexOf(word) !== -1;
    });
  }

  /* Relative to the archive page. Blank for a week id that is not one. */
  function storyHref(entry) {
    if (!/^\d{4}-\d{2}$/.test(entry.week)) return '';
    return entry.week + '.html#story-' + Math.floor(Number(entry.rank) || 0);
  }

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = { matches: matches, storyHref: storyHref };
  }
  if (typeof document === 'undefined') return;

  var input = document.getElementById('search-input');
  var status = document.getElementById('search-status');
  var list = document.getElementById('search-results');
  if (!input || !status || !list) return;
  var loading = null;

  function load() {
    if (!loading) {
      loading = fetch(input.getAttribute('data-index')).then(function (response) {
        if (!response.ok) throw new Error('search index: HTTP ' + response.status);
        return response.json();
      });
    }
    return loading;
  }

  function element(tag, text) {
    var node = document.createElement(tag);
    node.textContent = text;
    return node;
  }

  function row(entry) {
    var item = document.createElement('li');
    var link = element('a', entry.title);
    link.href = storyHref(entry);
    item.appendChild(link);
    item.appendChild(element('span', 'Week ' + entry.week + ' · ' + entry.source));
    item.appendChild(element('p', entry.summary));
    return item;
  }

  function show(found) {
    list.textContent = '';
    found.slice(0, LIMIT).forEach(function (entry) {
      list.appendChild(row(entry));
    });
    var count = found.length === 1 ? '1 story' : found.length + ' stories';
    if (!found.length) count = 'No stories match.';
    else if (found.length > LIMIT) count += ', showing the newest ' + LIMIT;
    status.textContent = count;
  }

  input.addEventListener('input', function () {
    var query = input.value.trim();
    if (!query) {
      list.textContent = '';
      status.textContent = '';
      return;
    }
    load().then(function (index) {
      if (query !== input.value.trim()) return;
      show(index.filter(function (entry) { return matches(entry, query); }));
    }).catch(function (error) {
      loading = null;
      console.error(error);
      status.textContent = 'Search could not load. Every issue is listed below.';
    });
  });
})();
