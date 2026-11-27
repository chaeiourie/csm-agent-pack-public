/* Filters and search for the digest sample. Without JavaScript every card stays visible. */
(function () {
  var bars = document.querySelectorAll('.dg-filters');
  var q = document.getElementById('dg-q');
  var count = document.querySelector('.dg-count');
  var state = {};   // per list id: {attr, value}
  function items(id) { var el = document.getElementById(id); return el ? el.querySelectorAll('[data-filterable]') : []; }
  function apply() {
    var needle = q ? q.value.trim().toLowerCase() : '';
    var shown = 0, total = 0;
    bars.forEach(function (bar) {
      var id = bar.getAttribute('data-target'), f = state[id] || {}, any = 0, list = items(id);
      list.forEach(function (el) {
        var ok = (!f.attr || el.getAttribute('data-' + f.attr) === f.value) &&
                 (!needle || (el.getAttribute('data-account') || '').indexOf(needle) !== -1);
        el.hidden = !ok; if (ok) any++; total++; if (ok) shown++;
      });
      var empty = document.getElementById(id).parentNode.querySelector('.dg-empty');
      if (empty) empty.hidden = any !== 0;
    });
    if (count) count.textContent = (needle || Object.keys(state).some(function (k) { return state[k].attr; }))
      ? 'Showing ' + shown + ' of ' + total + ' cards' : '';
  }
  bars.forEach(function (bar) {
    bar.hidden = false;
    bar.addEventListener('click', function (e) {
      var b = e.target.closest('.dg-chip'); if (!b) return;
      bar.querySelectorAll('.dg-chip').forEach(function (c) { c.setAttribute('aria-pressed', c === b ? 'true' : 'false'); });
      state[bar.getAttribute('data-target')] = { attr: b.getAttribute('data-attr'), value: b.getAttribute('data-value') };
      apply();
    });
  });
  if (q) { q.hidden = false; q.addEventListener('input', apply); }
})();
