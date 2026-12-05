/* Интерактивное древо. Центральная карточка (человек и супруг(а)), предки справа, потомки слева.
   Данные: data/tree.js (GS_TREE). Клик по человеку: сведения справа; двойной клик: страница человека; Shift+Enter или кнопка: сделать центром.
   Колесо мыши и жесты: масштаб; перетаскивание: сдвиг; ссылка вида tree.html#I12 открывает древо от человека. */
(function () {
  'use strict';
  var D = window.GS_TREE, box = document.getElementById('treebox');
  if (!D || !box) return;
  var P = D.p, F = D.f, CW = 252, RH = 34, GAP = 54, VG = 14;
  var ST = { mode: 'both', gens: D.gens || 4, panel: true };
  try { var sv = JSON.parse(localStorage.getItem('gensite.tree') || '{}'); if (sv.mode) ST.mode = sv.mode; if (sv.gens) ST.gens = sv.gens; if (sv.panel === false) ST.panel = false; } catch (e) {}
  function save() { try { localStorage.setItem('gensite.tree', JSON.stringify(ST)); } catch (e) {} }
  var stat = document.getElementById('tstatic'); if (stat && stat.parentNode) stat.parentNode.removeChild(stat);
  box.hidden = false;
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  function norm(s) { return String(s || '').toLowerCase().replace(/ё/g, 'е'); }
  function years(a) { return (a[2] || '…') + '–' + (a[3] || '…'); }
  function av(a, cls) {       // фото, лицо с фото (метка XMP) или силуэт
    if (!a[4] && a[9]) {
      var d = el('div', 'sil pf fc ' + cls); d.style.backgroundImage = 'url(' + a[9][0] + ')'; d.style.backgroundSize = a[9][1] + '% auto'; d.style.backgroundPosition = a[9][2] + '% ' + a[9][3] + '%'; return d;
    }
    var im = el('img', 'sil pf ' + cls); im.src = sil(a); im.alt = ''; return im;
  }
  function sil(a) { return a[4] || 'assets/silhouette_' + (a[1] === 'm' ? 'male' : a[1] === 'f' ? 'female' : 'man') + '.svg'; }

  box.textContent = '';
  var bar = el('div', 'tbar'), tview = el('div', 'tview'), canvas = el('div', 'tcanvas'), panel = el('aside', 'tpanel');
  var lines = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); lines.setAttribute('class', 'tlines'); lines.style.cssText = 'position:absolute;left:0;top:0;width:100%;height:100%;overflow:hidden;pointer-events:none';
  var olay = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); olay.setAttribute('class', 'tolines'); olay.style.cssText = lines.style.cssText;
  var oBox = document.createElementNS('http://www.w3.org/2000/svg', 'path'), oRing = document.createElementNS('http://www.w3.org/2000/svg', 'path'); oRing.setAttribute('class', 'orn'); olay.appendChild(oBox); olay.appendChild(oRing);
  var rings = el('div', 'tring'); canvas.appendChild(rings);
  var fills = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); fills.setAttribute('class', 'tfills');   // заливка блоков: те же координаты, что у обводки
  var fM = document.createElementNS('http://www.w3.org/2000/svg', 'path'), fF = document.createElementNS('http://www.w3.org/2000/svg', 'path'), fU = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  fM.setAttribute('class', 'fm'); fF.setAttribute('class', 'ff2'); fU.setAttribute('class', 'fu'); fills.appendChild(fU); fills.appendChild(fM); fills.appendChild(fF);
  tview.appendChild(lines); tview.appendChild(fills); tview.appendChild(canvas); tview.appendChild(olay); box.appendChild(tview); box.appendChild(bar); box.appendChild(panel);

  var root = null, sel = null, hov = null, view = { x: 0, y: 0, k: 1 }, moved = false, cards = [], menuOpen = false, wasMob = null, lastW = 0, pendFit = false, pendT = 0;
  var MQ = window.matchMedia ? window.matchMedia('(max-width:900px)') : null;
  function mob() { return !!(MQ && MQ.matches); }

  /* ---------- данные дерева ---------- */
  function chosenFam(id) {
    var a = P[id], best = '', n = -1; if (!a) return '';
    (a[6] || []).forEach(function (f) { var c = F[f] ? F[f][2].length : 0; if (c > n) { n = c; best = f; } });
    return best;
  }
  function cardFor(id, fid) {
    var f = fid && F[fid]; if (!f) return { m: [id], fam: '', who: id };
    var m = [f[0], f[1]].filter(Boolean);
    return m.indexOf(id) < 0 ? { m: [id], fam: '', who: id } : { m: m, fam: fid, who: id };
  }
  function kidsOf(c) {      // дети человека от всех его браков: сначала показанный брак, затем остальные, без повторов
    var out = [], seen = {}, fl = c.fam ? [c.fam] : [];
    ((P[c.who] && P[c.who][6]) || []).forEach(function (f) { if (fl.indexOf(f) < 0) fl.push(f); });
    fl.forEach(function (fid) { (F[fid] ? F[fid][2] : []).forEach(function (cid) { if (P[cid] && !seen[cid]) { seen[cid] = 1; out.push(cid); } }); });
    return out;
  }
  function parentsCard(id) {
    var a = P[id], f = a && a[5] && F[a[5]];
    return f && (f[0] || f[1]) ? { m: [f[0], f[1]].filter(Boolean), fam: a[5] } : null;
  }
  function buildAnc(c, d) {
    var n = { c: c, kids: [], d: d, dir: 1 };
    if (d < ST.gens) c.m.forEach(function (id, i) { var pc = parentsCard(id); if (pc) { var k = buildAnc(pc, d + 1); k.from = i; n.kids.push(k); } });
    return n;
  }
  function buildDesc(c, d) {
    var n = { c: c, kids: [], d: d, dir: -1 };
    if (d < ST.gens) kidsOf(c).forEach(function (cid) { n.kids.push(buildDesc(cardFor(cid, chosenFam(cid)), d + 1)); });
    return n;
  }
  function ch(n) { return n.c.m.length * RH; }
  function shift(n) {   // предки: единственная линия идёт от строки человека, поэтому родитель сдвигается на столько же, чтобы линия была прямой
    return n.dir === 1 && n.kids.length === 1 && n.c.m.length > 1 ? ((n.kids[0].from || 0) - (n.c.m.length - 1) / 2) * RH : 0;
  }
  function measure(n) { var h = ch(n) + VG, s = 0; n.kids.forEach(function (k) { s += measure(k); }); s += 2 * Math.abs(shift(n)); n.sh = Math.max(h, s); return n.sh; }
  function place(n, top) {
    var s = 0, y; n.kids.forEach(function (k) { s += k.sh; }); n.cy = top + n.sh / 2;
    if (n.kids.length === 1) { place(n.kids[0], n.cy + shift(n) - n.kids[0].sh / 2); return; }
    y = top + (n.sh - s) / 2; n.kids.forEach(function (k) { place(k, y); y += k.sh; });
  }
  function flat(n, dy, out) { n.px = n.dir * n.d * (CW + GAP); n.pcy = n.cy + dy; n.py = n.pcy - ch(n) / 2; out.push(n); n.kids.forEach(function (k) { flat(k, dy, out); }); }
  /* потомки: слот родителя = сумма слотов детей, карточка стоит напротив середины между первым и последним ребёнком, одиночная связь всегда прямая */
  function measureD(n) {
    var tot = 0, y, f, l; n.kids.forEach(function (k) { tot += measureD(k); });
    n.sh = Math.max(ch(n) + VG, tot); y = (n.sh - tot) / 2;
    n.kids.forEach(function (k) { k.top = y; y += k.sh; });
    f = n.kids[0]; l = n.kids[n.kids.length - 1];
    n.cc = f ? (f.top + f.cc + l.top + l.cc) / 2 : n.sh / 2; return n.sh;
  }
  function placeD(n, top) { n.cy = top + n.cc; n.kids.forEach(function (k) { placeD(k, top + k.top); }); }
  function layout(r) { if (r.dir === -1) { measureD(r); placeD(r, 0); } else { measure(r); place(r, 0); } var out = []; flat(r, -r.cy, out); return out; }

  /* ---------- отрисовка ---------- */
  var ct = 0;
  function rowEl(id) {
    var a = P[id], r = el('div', 'tr ' + (a[1] === 'm' ? 'm' : a[1] === 'f' ? 'f' : 'u')), im = av(a, ''), nm = el('span', 'nm', a[0]), yr = el('span', 'mu yr', years(a));
    r.setAttribute('data-id', id); r.tabIndex = 0; r.setAttribute('role', 'button'); r.title = a[0] + ' · ' + years(a);
    r.appendChild(im); r.appendChild(nm); r.appendChild(yr);
    r.addEventListener('click', function (e) { if (moved) return; clearTimeout(ct); if (e.detail > 1) return; ct = setTimeout(function () { go(id); }, 260); });   // одинарный клик ждёт: двойной его отменяет
    r.addEventListener('dblclick', function (e) {
      clearTimeout(ct); e.preventDefault();
      var a = document.createElement('a'); a.href = 'people/' + id + '.html'; a.style.display = 'none'; document.body.appendChild(a);
      a.click();   // обычный переход по ссылке: site.js дописывает к адресу текущую тему и шрифт
    });
    r.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); if (e.shiftKey) recenter(id); else go(id); } });
    r.addEventListener('mouseover', function () { canvas.classList.add('ho'); mark(id, true); });
    r.addEventListener('mouseout', function () { canvas.classList.remove('ho'); mark(id, false); });
    return r;
  }
  function mark(id, on) { Array.prototype.forEach.call(canvas.querySelectorAll('.tr[data-id="' + id + '"]'), function (r) { r.classList.toggle('hl', on); }); hov = on ? id : null; drawRings(); }
  /* обводка карточек и выделение рисуются отдельным слоем вне масштаба: линия всегда 1 px (выделение 2 px) и точно по краю блока */
  var RG = [], CARDS = [];
  function rr(x, y, w, h, r) {
    return 'M' + (x + r) + ' ' + y + 'H' + (x + w - r) + 'A' + r + ' ' + r + ' 0 0 1 ' + (x + w) + ' ' + (y + r) + 'V' + (y + h - r) + 'A' + r + ' ' + r + ' 0 0 1 ' + (x + w - r) + ' ' + (y + h) +
           'H' + (x + r) + 'A' + r + ' ' + r + ' 0 0 1 ' + x + ' ' + (y + h - r) + 'V' + (y + r) + 'A' + r + ' ' + r + ' 0 0 1 ' + (x + r) + ' ' + y + 'Z';
  }
  function rrs(x, y, w, h, t, b) {      // прямоугольник со скруглением только сверху (t) и снизу (b)
    return 'M' + (x + t) + ' ' + y + 'H' + (x + w - t) + (t ? 'A' + t + ' ' + t + ' 0 0 1 ' + (x + w) + ' ' + (y + t) : '') + 'V' + (y + h - b) +
           (b ? 'A' + b + ' ' + b + ' 0 0 1 ' + (x + w - b) + ' ' + (y + h) : '') + 'H' + (x + b) + (b ? 'A' + b + ' ' + b + ' 0 0 1 ' + x + ' ' + (y + h - b) : '') +
           'V' + (y + t) + (t ? 'A' + t + ' ' + t + ' 0 0 1 ' + (x + t) + ' ' + y : '') + 'Z';
  }
  function drawOutlines(s) {
    var q = Math.round, d = '', g = '', fm = '', ff = '', fu = '';
    CARDS.forEach(function (c) {
      var x = q(c.x * s.k + s.x) + 0.5, y = q(c.y * s.k + s.y) + 0.5, w = q(c.w * s.k), h = q(c.h * s.k), r = Math.max(0, Math.min(6 * s.k, w / 2, h / 2));
      d += rr(x, y, w, h, r);
      for (var i = 1; i < c.n; i++) { var yy = q((c.y + i * RH) * s.k + s.y) + 0.5; d += 'M' + x + ' ' + yy + 'H' + (x + w); }
      for (var j = 0; j < c.n; j++) {      // заливка строк по тем же пиксельным границам, что и обводка
        var y0 = j ? q((c.y + j * RH) * s.k + s.y) + 0.5 : y, y1 = j < c.n - 1 ? q((c.y + (j + 1) * RH) * s.k + s.y) + 0.5 : y + h;
        var pth = rrs(x, y0, w, y1 - y0, j ? 0 : Math.min(r, (y1 - y0) / 2), j < c.n - 1 ? 0 : Math.min(r, (y1 - y0) / 2));
        if (c.s[j] === 'm') fm += pth; else if (c.s[j] === 'f') ff += pth; else fu += pth;
      }
    });
    fM.setAttribute('d', fm); fF.setAttribute('d', ff); fU.setAttribute('d', fu);
    RG.forEach(function (c) {
      var x = q(c.x * s.k + s.x) + 1, y = q(c.y * s.k + s.y) + 1, w = q(c.w * s.k) - 2, h = q(c.h * s.k) - 2;
      g += rr(x, y, w, h, Math.max(0, Math.min(6 * s.k, w / 2, h / 2)));
    });
    oBox.setAttribute('d', d); oRing.setAttribute('d', g);
  }
  function drawRings() {
    var id = hov && hov !== sel ? hov : sel; RG = [];
    if (id) Array.prototype.forEach.call(canvas.querySelectorAll('.tr[data-id="' + id + '"]'), function (r) {
      var c = r.parentNode; RG.push({ x: parseFloat(c.style.left) + r.offsetLeft, y: parseFloat(c.style.top) + r.offsetTop, w: r.offsetWidth, h: r.offsetHeight });
    });
    drawOutlines(shown);
  }
  var SEG = [];
  function path(x1, y1, x2, y2, f) { SEG.push([x1, y1, x2, y2, f]); }
  /* линии рисуются вне масштабируемого слоя: координаты пересчитываются вручную, поэтому толщина всегда ровно 1 px */
  var pathEls = [];
  function drawLines(s) {
    while (pathEls.length < SEG.length) { var p = document.createElementNS('http://www.w3.org/2000/svg', 'path'); lines.appendChild(p); pathEls.push(p); }
    while (pathEls.length > SEG.length) lines.removeChild(pathEls.pop());
    var q = function (v) { return Math.round(v) + 0.5; };
    SEG.forEach(function (g, i) {
      var X1 = q(g[0] * s.k + s.x), Y1 = q(g[1] * s.k + s.y), X2 = q(g[2] * s.k + s.x), Y2 = q(g[3] * s.k + s.y), XM = q(X1 + (X2 - X1) * (g[4] == null ? 0.5 : g[4]));
      pathEls[i].setAttribute('d', Y1 === Y2 ? 'M' + X1 + ' ' + Y1 + 'H' + X2 : 'M' + X1 + ' ' + Y1 + 'H' + XM + 'V' + Y2 + 'H' + X2);   // прямая линия, если изгиб не нужен
    });
  }
  function build() {
    Array.prototype.slice.call(canvas.querySelectorAll('.tc')).forEach(function (c) { canvas.removeChild(c); });
    SEG = []; cards = []; CARDS = [];
    var rc = cardFor(root, chosenFam(root)), anc = ST.mode !== 'desc' ? buildAnc(rc, 0) : null, desc = ST.mode !== 'anc' ? buildDesc(rc, 0) : null;
    var all = [], seen = {};
    if (anc) { layout(anc).forEach(function (n) { all.push(n); }); }
    if (desc) { layout(desc).forEach(function (n) { n.noCard = !!anc && n.d === 0; all.push(n); }); }   // корень потомков совпадает с корнем предков
    all.forEach(function (n) { if (n.dir === 1 && n.d > 0) n.c.m.forEach(function (id) { seen[id] = (seen[id] || 0) + 1; }); });
    all.forEach(function (n) {
      if (!n.noCard) {
      var d = el('div', 'tc'); d.style.left = n.px + 'px'; d.style.top = n.py + 'px'; d.style.width = CW + 'px'; d.style.height = ch(n) + 'px';
      n.c.m.forEach(function (id) { var r = rowEl(id); if (n.dir === 1 && n.d > 0 && seen[id] > 1) r.classList.add('dup'); if (id === sel) r.classList.add('sel'); d.appendChild(r); });
      canvas.appendChild(d); cards.push(d); CARDS.push({ x: n.px, y: n.py, w: CW, h: ch(n), n: n.c.m.length, s: n.c.m.map(function (id) { return P[id] ? P[id][1] : ''; }) });
      }
      n.kids.forEach(function (k) {
        if (n.dir === 1) path(n.px + CW, n.py + (k.from || 0) * RH + RH / 2, k.px, k.pcy, 0.5);   // вертикальные участки всех линий ряда лежат на одной x
        else path(n.px, n.pcy, k.px + CW, k.pcy);
      });
    });
    drawLines(shown); drawRings();
  }
  var shown = { x: 0, y: 0, k: 1 }, raf = 0;
  function paint() { canvas.style.transform = 'translate(' + shown.x + 'px,' + shown.y + 'px) scale(' + shown.k + ')'; drawLines(shown); drawOutlines(shown); }
  function apply(anim) {      // анимация перехода своя: линии и карточки двигаются синхронно
    cancelAnimationFrame(raf);
    if (!anim) { shown = { x: view.x, y: view.y, k: view.k }; paint(); return; }
    var from = { x: shown.x, y: shown.y, k: shown.k }, to = { x: view.x, y: view.y, k: view.k }, t0 = 0;
    (function step(ts) {
      if (!t0) t0 = ts; var u = Math.min(1, (ts - t0) / 280), e = u * (2 - u);
      shown = { x: from.x + (to.x - from.x) * e, y: from.y + (to.y - from.y) * e, k: from.k + (to.k - from.k) * e }; paint();
      if (u < 1) raf = requestAnimationFrame(step);
    })(performance.now());
  }
  function fit() {
    var W = tview.clientWidth, H = tview.clientHeight, x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9;
    Array.prototype.forEach.call(canvas.querySelectorAll('.tc'), function (c) {
      var x = parseFloat(c.style.left), y = parseFloat(c.style.top), h = parseFloat(c.style.height);
      x0 = Math.min(x0, x); x1 = Math.max(x1, x + CW); y0 = Math.min(y0, y); y1 = Math.max(y1, y + h);
    });
    if (x0 > x1) return;
    var padL = 40, padR = ST.panel && W > 900 ? 380 : 40, k = Math.min((W - padL - padR) / (x1 - x0), (H - 110) / (y1 - y0), 1);
    k = Math.max(k, 0.2); view.k = k;
    view.x = padL + (W - padL - padR - (x1 - x0) * k) / 2 - x0 * k; view.y = 70 + (H - 70 - (y1 - y0) * k) / 2 - y0 * k;
    apply(true);
  }
  function reveal(id) {
    var row = canvas.querySelector('.tr[data-id="' + id + '"]'); if (!row) return false;
    var c = row.parentNode, cx = parseFloat(c.style.left) + CW / 2, cy = parseFloat(c.style.top) + parseFloat(c.style.height) / 2;
    var W = tview.clientWidth, H = tview.clientHeight, padR = ST.panel && W > 900 ? 360 : 0;
    view.x = (W - padR) / 2 - cx * view.k; view.y = H / 2 - cy * view.k; apply(true); return true;
  }
  function zoomAt(px, py, k) {
    k = Math.max(0.15, Math.min(2.5, k)); view.x = px - (px - view.x) * k / view.k; view.y = py - (py - view.y) * k / view.k; view.k = k; apply(false);
  }

  /* ---------- выбор человека и панель ---------- */
  function select(id, open) {
    sel = id;
    Array.prototype.forEach.call(canvas.querySelectorAll('.tr'), function (r) { r.classList.toggle('sel', r.getAttribute('data-id') === id); });
    drawRings(); showPanel(id);
    if (mob()) panel.classList.toggle('on', !!open);
  }
  function go(id) { select(id, true); if (!reveal(id)) recenter(id); }
  function recenter(id) { if (!P[id]) return; if (location.hash.slice(1) === id) { root = id; build(); select(id); fit(); } else location.hash = id; }
  function link(id, sub) {
    var a = P[id]; if (!a) return null;
    var l = el('a', 'ls'), im = av(a, 's32'), g = el('div', 'gr');
    g.appendChild(el('div', 'nm', a[0])); if (sub) g.appendChild(el('div', 'mu sm', sub));
    l.appendChild(im); l.appendChild(g); l.href = 'people/' + id + '.html';
    l.addEventListener('click', function (e) { e.preventDefault(); go(id); }); return l;
  }
  function showPanel(id) {
    var a = P[id]; panel.textContent = ''; if (!a) return;
    var xb = el('button', 'x', '\u00d7'); xb.type = 'button'; xb.setAttribute('aria-label', 'Закрыть'); xb.onclick = function () { panel.classList.remove('on'); }; panel.appendChild(xb);
    var top = el('div', 'row'), im = av(a, 's96'), tt = el('div'), href = 'people/' + id + '.html', pa = el('a', 'tp-a'), nh = el('h2', 'tp-n'), na = el('a', null, a[0]);
    pa.href = href; pa.title = 'Открыть страницу: ' + a[0]; pa.appendChild(im); im = pa;
    na.href = href; na.title = 'Открыть страницу'; nh.appendChild(na);
    tt.appendChild(nh); tt.appendChild(el('div', 'mu sm', years(a)));
    if (a[7]) tt.appendChild(el('div', 'mu sm', 'Родился: ' + a[7])); if (a[8]) tt.appendChild(el('div', 'mu sm', 'Умер: ' + a[8]));
    top.appendChild(im); top.appendChild(tt); panel.appendChild(top);
    var pf = a[5] && F[a[5]];
    if (pf && (pf[0] || pf[1])) { panel.appendChild(el('div', 'k tp-k', 'Родители')); [pf[0], pf[1]].forEach(function (x) { var l = x && link(x, years(P[x])); if (l) panel.appendChild(l); }); }
    (a[6] || []).forEach(function (fid) {
      var f = F[fid]; if (!f) return; var sp = f[0] === id ? f[1] : f[0];
      panel.appendChild(el('div', 'k tp-k', sp ? 'Супруг(а) и дети' : 'Дети'));
      if (sp) { var l = link(sp, years(P[sp])); if (l) panel.appendChild(l); }
      f[2].forEach(function (c) { var l2 = link(c, years(P[c])); if (l2) { l2.style.marginLeft = '16px'; panel.appendChild(l2); } });
    });
    var bar2 = el('div', 'tp-bar'), b1 = el('button', 'bt o', 'Сделать центром'), b2 = el('a', 'bt', 'Открыть страницу');
    b1.onclick = function () { panel.classList.remove('on'); recenter(id); }; b2.href = 'people/' + id + '.html'; bar2.appendChild(b1); bar2.appendChild(b2); panel.appendChild(bar2);
  }

  /* ---------- панель инструментов ---------- */
  function buildBar() {
    bar.textContent = '';
    function btn(label, on, fn, title) { var b = el('button', 'ch' + (on ? ' on' : ''), label); if (title) b.title = title; b.onclick = fn; return b; }
    var g1 = el('div', 'tg1');
    [['anc', 'Предки'], ['desc', 'Потомки'], ['both', 'Оба']].forEach(function (m) {
      g1.appendChild(btn(m[1], ST.mode === m[0], function () { ST.mode = m[0]; save(); buildBar(); build(); select(sel || root); fit(); }));
    });
    var g2 = el('div', 'tg1'); g2.appendChild(el('span', 'mu sm', 'Поколений'));
    g2.appendChild(btn('−', false, function () { if (ST.gens > 1) { ST.gens--; save(); buildBar(); build(); select(sel || root); fit(); } }));
    g2.appendChild(el('b', 'gn', String(ST.gens)));
    g2.appendChild(btn('+', false, function () { if (ST.gens < 9) { ST.gens++; save(); buildBar(); build(); select(sel || root); fit(); } }));
    var g3 = el('div', 'tg1');
    g3.appendChild(btn('Вписать', false, fit, 'Показать всё древо (клавиша 0)'));
    g3.appendChild(btn('На весь экран', false, toggleFs));
    g3.appendChild(btn('Сведения', ST.panel, function () { ST.panel = !ST.panel; save(); box.classList.toggle('nop', !ST.panel); buildBar(); }));
    var g4 = el('div', 'tg1 tsw'), q = el('input', 'in'), res = el('div', 'tsr'); q.type = 'search'; q.placeholder = 'Найти человека'; q.autocomplete = 'off'; q.setAttribute('aria-label', 'Найти человека в древе');
    q.addEventListener('input', function () {
      var v = norm(q.value.trim()); res.textContent = ''; if (v.length < 2) return;
      Object.keys(P).filter(function (id) { return norm(P[id][0]).indexOf(v) > -1; }).slice(0, 8).forEach(function (id) {
        var l = link(id, years(P[id])); l.addEventListener('click', function () { res.textContent = ''; q.value = ''; recenter(id); }); res.appendChild(l);
      });
    });
    g4.appendChild(q); g4.appendChild(res);
    if (mob()) {
      g3.removeChild(g3.lastChild);   // кнопка «Сведения» не нужна: окно открывается тапом по человеку
      var tg = el('button', 'ch tmt' + (menuOpen ? ' on' : ''), '\u2630'); tg.type = 'button'; tg.setAttribute('aria-label', 'Управление'); tg.title = 'Управление'; tg.setAttribute('aria-expanded', menuOpen ? 'true' : 'false');
      tg.onclick = function () { menuOpen = !menuOpen; buildBar(); };
      var mn = el('div', 'tmenu'); mn.hidden = !menuOpen;
      mn.appendChild(g1); mn.appendChild(g2); mn.appendChild(g3); if (!por()) mn.appendChild(g4);   // в портретном режиме поиск людей: верхняя кнопка «Поиск»
      var w = el('div', 'tg1 tw'); w.appendChild(tg); bar.appendChild(w); bar.appendChild(mn);
    } else { bar.appendChild(g1); bar.appendChild(g2); bar.appendChild(g3); bar.appendChild(g4); }
  }
  function por() { return !!(window.matchMedia && window.matchMedia('(max-width:900px) and (orientation:portrait)').matches); }
  function toggleFs() {
    var on = document.fullscreenElement === box || box.classList.contains('fs');
    if (on) { if (document.fullscreenElement && document.exitFullscreen) document.exitFullscreen(); box.classList.remove('fs'); }
    else if (box.requestFullscreen) { box.requestFullscreen().catch(function () { box.classList.add('fs'); }); }
    else box.classList.add('fs');
    refit();
  }
  /* после входа в полноэкранный режим и выхода из него размер области меняется не сразу: ждём реального изменения размера */
  function refit() {
    pendFit = true; clearTimeout(pendT);
    pendT = setTimeout(function () { if (pendFit) { pendFit = false; fit(); } }, 700);
  }
  function sized() { lastW = tview.clientWidth; }
  if (window.ResizeObserver) new ResizeObserver(function () {
    if (!pendFit) return;
    clearTimeout(pendT); pendT = setTimeout(function () { pendFit = false; fit(); sized(); }, 120);
  }).observe(tview);
  document.addEventListener('fullscreenchange', refit);
  document.addEventListener('webkitfullscreenchange', refit);

  /* ---------- перетаскивание, масштаб, клавиши ---------- */
  var ptrs = {}, drag = null, pinch = null;
  function dist() { var k = Object.keys(ptrs), a = ptrs[k[0]], b = ptrs[k[1]]; return Math.hypot(a.x - b.x, a.y - b.y); }
  tview.addEventListener('pointerdown', function (e) {
    ptrs[e.pointerId] = { x: e.clientX, y: e.clientY };
    if (Object.keys(ptrs).length === 1) { drag = { x: e.clientX, y: e.clientY, vx: view.x, vy: view.y }; moved = false; }
    else { pinch = { d: dist(), k: view.k }; drag = null; }
  });
  window.addEventListener('pointermove', function (e) {
    if (!ptrs[e.pointerId]) return; ptrs[e.pointerId] = { x: e.clientX, y: e.clientY };
    if (pinch && Object.keys(ptrs).length >= 2) {
      var r = tview.getBoundingClientRect(), k = Object.keys(ptrs), a = ptrs[k[0]], b = ptrs[k[1]];
      zoomAt((a.x + b.x) / 2 - r.left, (a.y + b.y) / 2 - r.top, pinch.k * dist() / pinch.d); moved = true;
    } else if (drag) {
      var dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      if (Math.abs(dx) + Math.abs(dy) > 5) moved = true;
      if (moved) { view.x = drag.vx + dx; view.y = drag.vy + dy; apply(false); }
    }
  });
  window.addEventListener('pointerup', function (e) {
    delete ptrs[e.pointerId]; pinch = null; if (!Object.keys(ptrs).length) { drag = null; setTimeout(function () { moved = false; }, 0); }
  });
  tview.addEventListener('wheel', function (e) {
    e.preventDefault(); var r = tview.getBoundingClientRect(); zoomAt(e.clientX - r.left, e.clientY - r.top, view.k * Math.exp(-e.deltaY * 0.0015));
  }, { passive: false });
  document.addEventListener('keydown', function (e) {
    if (/input|textarea/i.test(document.activeElement.tagName)) return;
    if (e.key === 'Escape' && box.classList.contains('fs')) { box.classList.remove('fs'); refit(); }
    var W = tview.clientWidth, H = tview.clientHeight;
    if (e.key === '+' || e.key === '=') zoomAt(W / 2, H / 2, view.k * 1.2);
    else if (e.key === '-') zoomAt(W / 2, H / 2, view.k / 1.2);
    else if (e.key === '0') fit();
    else if (e.key === 'ArrowLeft') { view.x += 80; apply(true); } else if (e.key === 'ArrowRight') { view.x -= 80; apply(true); }
    else if (e.key === 'ArrowUp') { view.y += 80; apply(true); } else if (e.key === 'ArrowDown') { view.y -= 80; apply(true); }
  });
  /* высота меняется при скрытии адресной строки: масштаб сбрасываем только при смене ширины (поворот, окно) */
  window.addEventListener('resize', function () {
    var m = mob(); if (m !== wasMob) { wasMob = m; menuOpen = false; panel.classList.remove('on'); buildBar(); }
    if (tview.clientWidth !== lastW) { sized(); fit(); }
  });

  function init() {
    var h = decodeURIComponent((location.hash || '').slice(1));
    root = P[h] ? h : (P[D.start] ? D.start : Object.keys(P)[0]);
    box.classList.toggle('nop', !ST.panel);
    build(); select(root); fit(); sized();
  }
  window.addEventListener('hashchange', function () { init(); });
  wasMob = mob(); buildBar(); init();
})();
