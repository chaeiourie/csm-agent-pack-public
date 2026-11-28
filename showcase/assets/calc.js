/* Front-page calculator. Runs in the browser only: no network call, no storage, no tracking. */
(function () {
  var $ = function (id) { return document.getElementById(id); };
  if (!$('calc')) return;
  function n(id) { var v = parseFloat($(id).value); return isFinite(v) && v >= 0 ? v : 0; }
  function money(x) { return Math.round(x).toLocaleString('en-US'); }
  function run() {
    var share = Math.min(n('c-share'), 100) / 100, pshare = Math.min(n('c-pshare'), 100) / 100, days = n('c-days');
    var triageHours = (n('c-triage') * share - n('c-review')) * days / 60;
    var hours = triageHours + n('c-prep') * pshare;
    var value = hours * n('c-rate');
    var calls = $('c-prof').value.split(',').map(Number);
    var lo = calls[0] * n('c-tlo') * 1000 * days * n('c-price') / 1e6;
    var hi = calls[1] * n('c-thi') * 1000 * days * n('c-price') / 1e6;
    $('o-hours').textContent = hours.toFixed(1);
    $('o-value').textContent = money(value);
    $('o-cost').textContent = money(lo) + ' to ' + money(hi);
    var net = $('o-net');
    if (value >= hi) net.textContent = 'On these numbers the time you hand over is worth more than the model use, even at the busy-day ceiling (' + money(value - hi) + ' to ' + money(value - lo) + ' a month ahead).';
    else if (value >= lo) net.textContent = 'On these numbers the time you hand over covers the model use at the low end of the range but not at the busy-day ceiling. Time alone is close to break-even.';
    else net.textContent = 'On these numbers the model use costs more than the time you hand over is worth. Time alone does not pay for it; lower the depth, or change your numbers if they are off.';
    var acv = n('c-acv'), yr = hi * 12;
    $('o-renew').textContent = acv > 0
      ? 'For scale: the yearly model use at the ceiling (' + money(yr) + ') is ' + (yr / acv * 100).toFixed(1) + '% of one renewal worth ' + money(acv) + '. That is a break-even figure, not a forecast. The pack does not claim it will save any renewal.'
      : '';
  }
  document.getElementById('calc').addEventListener('input', run);
  run();
})();
