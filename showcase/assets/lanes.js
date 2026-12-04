/* How it works: turns the numbered daily-run list into a swimlane diagram (script, agents, checkers, you). The list stays in the page as the text. */
(function () {
  var ol = document.querySelector('ol.flow[data-lanes]'); if (!ol) return;
  var lanes = [['script', 'Scripts'], ['agent', 'Agents'], ['check', 'Checkers'], ['you', 'You']];
  var items = [].slice.call(ol.children), n = items.length;
  var box = document.createElement('div'); box.className = 'lanes'; box.setAttribute('role', 'group'); box.setAttribute('aria-label', 'The daily run as a diagram');
  box.style.setProperty('--n', n);
  lanes.forEach(function (l, r) {
    var nm = document.createElement('div'); nm.className = 'lane-name'; nm.textContent = l[1]; nm.style.gridRow = r + 1; box.appendChild(nm);
    var bg = document.createElement('div'); bg.className = 'lane-bg'; bg.style.gridRow = r + 1; if (r === 0) bg.style.borderTop = '0'; box.appendChild(bg);
  });
  var nodes = items.map(function (li, i) {
    var lane = li.getAttribute('data-lane'), r = lanes.map(function (l) { return l[0]; }).indexOf(lane);
    var b = document.createElement('button'); b.type = 'button'; b.className = 'node ' + lane;
    b.style.gridColumn = i + 2; b.style.gridRow = r + 1; b.setAttribute('aria-pressed', 'false');
    b.innerHTML = '<span class="k">' + (i + 1) + '</span>' + li.querySelector('h3').textContent;
    b.addEventListener('click', function () { stop(); pick(i); });
    box.appendChild(b); return b;
  });
  var svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); svg.setAttribute('class', 'wires'); svg.setAttribute('aria-hidden', 'true'); box.appendChild(svg);
  var detail = document.createElement('div'); detail.className = 'lane-detail'; detail.setAttribute('aria-live', 'polite');
  var tools = document.createElement('div'); tools.className = 'lane-tools';
  var play = document.createElement('button'); play.type = 'button'; play.textContent = '▶ Play the run';
  var note = document.createElement('span'); note.className = 'muted'; note.style.fontSize = '.88rem'; note.textContent = 'Or click any step.';
  tools.appendChild(play); tools.appendChild(note);
  ol.parentNode.insertBefore(box, ol); ol.parentNode.insertBefore(detail, ol); ol.parentNode.insertBefore(tools, ol);
  ol.hidden = true;
  function wires() {
    var bb = box.getBoundingClientRect(), d = '';
    while (svg.firstChild) svg.removeChild(svg.firstChild);
    svg.setAttribute('viewBox', '0 0 ' + bb.width + ' ' + bb.height);
    for (var i = 0; i < n - 1; i++) {
      var a = nodes[i].getBoundingClientRect(), c = nodes[i + 1].getBoundingClientRect();
      var x1 = a.right - bb.left, y1 = a.top + a.height / 2 - bb.top, x2 = c.left - bb.left, y2 = c.top + c.height / 2 - bb.top, mx = (x1 + x2) / 2;
      var p = document.createElementNS('http://www.w3.org/2000/svg', 'path');
      p.setAttribute('d', 'M' + x1 + ' ' + y1 + ' C' + mx + ' ' + y1 + ' ' + mx + ' ' + y2 + ' ' + x2 + ' ' + y2); svg.appendChild(p);
    }
  }
  function pick(i) {
    nodes.forEach(function (b, k) { b.setAttribute('aria-pressed', k === i ? 'true' : 'false'); b.classList.toggle('lit', k < i); });
    [].forEach.call(svg.children, function (p, k) { p.classList.toggle('lit', k < i); });
    var li = items[i];
    detail.innerHTML = '<span class="who ' + (li.getAttribute('data-lane') === 'check' ? 'agent' : li.getAttribute('data-lane')) + '">' + li.querySelector('.who').textContent + '</span><div><h3>' + (i + 1) + '. ' + li.querySelector('h3').innerHTML + '</h3><p>' + li.querySelector('p').innerHTML + '</p></div>';
  }
  var timer = null;
  function stop() { if (timer) { clearInterval(timer); timer = null; play.textContent = '▶ Play the run'; } }
  play.addEventListener('click', function () {
    if (timer) return stop();
    var i = 0; pick(0); play.textContent = '■ Stop';
    timer = setInterval(function () { i++; if (i >= n) return stop(); pick(i); }, 1800);
  });
  window.addEventListener('resize', wires); wires(); pick(0);
})();
