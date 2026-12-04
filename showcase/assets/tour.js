/* Clickable walkthrough: one scene and one caption per step; Back, Next, the step rail, arrow keys and hotspots move between them. */
(function () {
  var scenes = [].slice.call(document.querySelectorAll('.scene'));
  var texts = [].slice.call(document.querySelectorAll('.narr-txt'));
  if (!scenes.length) return;
  var names = ['Morning run', 'Digest', 'Board', 'Evidence', 'Draft', 'Checkers', 'You'];
  var rail = document.getElementById('rail'), addr = document.getElementById('addr');
  var back = document.getElementById('back'), next = document.getElementById('next');
  var cur = 0, seen = {};
  names.forEach(function (n, i) {
    var li = document.createElement('li'), b = document.createElement('button');
    b.type = 'button'; b.innerHTML = '<span class="n">' + (i + 1) + '</span>' + n;
    b.addEventListener('click', function () { go(i); });
    li.appendChild(b); rail.appendChild(li);
  });
  function go(i) {
    if (i < 0 || i >= scenes.length) return;
    seen[cur] = true; cur = i;
    scenes.forEach(function (s, k) { s.classList.toggle('on', k === i); });
    texts.forEach(function (t, k) { t.classList.toggle('on', k === i); });
    [].forEach.call(rail.querySelectorAll('button'), function (b, k) {
      if (k === i) b.setAttribute('aria-current', 'step'); else b.removeAttribute('aria-current');
      b.classList.toggle('done', !!seen[k] && k !== i);
    });
    addr.textContent = scenes[i].getAttribute('data-addr') || '';
    back.disabled = i === 0;
    next.textContent = i === scenes.length - 1 ? 'Start again' : 'Next';
    if (history.replaceState) history.replaceState(null, '', '#step-' + (i + 1));
  }
  back.addEventListener('click', function () { go(cur - 1); });
  next.addEventListener('click', function () { go(cur === scenes.length - 1 ? 0 : cur + 1); });
  document.addEventListener('keydown', function (e) {
    if (/INPUT|TEXTAREA|SELECT/.test(e.target.tagName)) return;
    if (e.key === 'ArrowRight') go(cur + 1); else if (e.key === 'ArrowLeft') go(cur - 1);
  });
  [].forEach.call(document.querySelectorAll('[data-go]'), function (b) {
    b.addEventListener('click', function () { go(+b.getAttribute('data-go')); });
  });
  var pick2 = document.getElementById('pick2');
  pick2.addEventListener('click', function () {
    if (pick2.getAttribute('aria-expanded') === 'true') go(2);
    else pick2.setAttribute('aria-expanded', 'true');
  });
  document.getElementById('pickRow').addEventListener('click', function () { go(3); });
  var fact = document.getElementById('fact'), why = document.getElementById('factWhy');
  function showFact() { why.style.display = 'block'; }
  fact.addEventListener('click', showFact); fact.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); showFact(); } });
  [].forEach.call(document.querySelectorAll('[data-res]'), function (b) {
    b.addEventListener('click', function () {
      var r = b.getAttribute('data-res');
      [].forEach.call(document.querySelectorAll('.result'), function (d) { d.classList.toggle('on', d.getAttribute('data-for') === r); });
    });
  });
  var m = /#step-(\d+)/.exec(location.hash);
  go(m ? Math.min(scenes.length, Math.max(1, +m[1])) - 1 : 0);
})();
