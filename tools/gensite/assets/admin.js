/* Администрирование: экспорт в GEDCOM. Данные: data/gedcom.js (GS_GED: f имя файла, t текст, m ненайденные файлы, p люди). */
(function () {
  'use strict';
  var D = window.GS_GED, bAll = document.getElementById('gx-all'), bMiss = document.getElementById('gx-miss'), inp = document.getElementById('gx-p'), lst = document.getElementById('gx-l'),
      st = document.getElementById('gx-s'), cnt = document.getElementById('gx-n');
  if (!D || !bAll) return;
  var LINE = /^(\d+)\s+(?:(@[^@\s]+@)\s+)?([A-Za-z0-9_]+)(?:[ \t](.*))?$/, PTR = /^@[^@\s]+@$/;
  var miss = {}; D.m.forEach(function (f) { miss[f.trim()] = 1; });
  if (cnt) cnt.textContent = D.m.length ? '(' + D.m.length + ')' : '(нет)';

  /* ---------- разбор: записи уровня 0 -> строки {l, x, t, v} ---------- */
  var recs = [], byX = {}, head = null;
  (function () {
    var cur = null;
    D.t.split('\n').forEach(function (raw) {
      raw = raw.replace(/\r$/, ''); if (!raw.trim()) return;
      var m = LINE.exec(raw), ln;
      if (!m) { if (cur) cur.lines.push({ l: cur.lines[cur.lines.length - 1].l, raw: raw, t: '', v: '', x: '' }); return; }
      ln = { l: +m[1], x: m[2] || '', t: m[3].toUpperCase(), v: (m[4] || '').replace(/\s+$/, ''), raw: raw };
      if (ln.l === 0) { if (ln.t === 'TRLR') { cur = null; return; } cur = { x: ln.x, t: ln.t, lines: [ln] }; recs.push(cur); if (ln.x) byX[ln.x] = cur; if (ln.t === 'HEAD') head = cur; }
      else if (cur) cur.lines.push(ln);
    });
  })();
  function kids(r, tag) { return r.lines.filter(function (l) { return l.l === 1 && l.t === tag; }).map(function (l) { return l.v; }); }
  function fileOf(lines, i) {      // значение FILE среди вложенных строк узла i
    var lv = lines[i].l;
    for (var j = i + 1; j < lines.length && lines[j].l > lv; j++) if (lines[j].t === 'FILE') return lines[j].v.trim();
    return '';
  }
  function dropSub(lines, pred) {  // убирает строки, для которых pred(lines, i) истинно, вместе со вложенными
    var out = [], skip = -1;
    for (var i = 0; i < lines.length; i++) {
      var l = lines[i];
      if (skip >= 0) { if (l.l > skip) continue; skip = -1; }
      if (i > 0 && pred(lines, i)) { skip = l.l; continue; }
      out.push(l);
    }
    return out;
  }

  function kf(r) { return r.x || ('#' + recs.indexOf(r)); }

  /* ---------- сборка файла ---------- */
  function build(keep, noMiss) {      // keep: множество xref людей и семей или null (всё)
    var rm = {};
    if (noMiss) recs.forEach(function (r) { if (r.t === 'OBJE' && r.x) { var f = fileOf(r.lines, 0); if (f && miss[f]) rm[r.x] = 1; } });
    var inc = {};
    recs.forEach(function (r) {
      if (r.t === 'HEAD' || r.t === 'SUBM') inc[kf(r)] = r;
      else if (!keep && !(r.x && rm[r.x])) inc[kf(r)] = r;
      else if (keep && keep[r.x]) inc[kf(r)] = r;
    });
    function clean(r) {
      return dropSub(r.lines, function (ls, i) {
        var l = ls[i];
        if (PTR.test(l.v)) {
          var t = byX[l.v];
          if (rm[l.v]) return true;
          if (keep && t && (t.t === 'INDI' || t.t === 'FAM') && !keep[l.v]) return true;
        }
        if (noMiss && l.t === 'OBJE' && !l.v && (function () { var f = fileOf(ls, i); return f && miss[f]; })()) return true;
        return false;
      });
    }
    var out = {};
    function take(r) {
      var k = kf(r); if (out[k]) return; out[k] = clean(r);
      out[k].forEach(function (l) { if (PTR.test(l.v) && byX[l.v] && !out[l.v] && ['INDI', 'FAM'].indexOf(byX[l.v].t) < 0) { inc[kf(byX[l.v])] = byX[l.v]; take(byX[l.v]); } });
    }
    Object.keys(inc).forEach(function (k) { take(inc[k]); });
    var lines = [], hasChar = false;
    recs.forEach(function (r) {
      var ls = out[kf(r)];
      if (!ls) return;
      ls.forEach(function (l) {
        if (r.t === 'HEAD' && l.l === 1 && l.t === 'CHAR') { lines.push('1 CHAR UTF-8'); hasChar = true; return; }
        lines.push(l.raw);
      });
      if (r.t === 'HEAD' && !hasChar) { lines.push('1 CHAR UTF-8'); hasChar = true; }
    });
    if (!head) lines.unshift('0 HEAD', '1 CHAR UTF-8');
    lines.push('0 TRLR');
    return lines.join('\r\n') + '\r\n';
  }
  function save(text, name) {
    var b = new Blob(['\ufeff' + text], { type: 'text/plain;charset=utf-8' }), a = document.createElement('a');
    a.href = URL.createObjectURL(b); a.download = name; a.style.display = 'none'; document.body.appendChild(a); a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); document.body.removeChild(a); }, 1000);
  }

  /* ---------- выбор персоны: предки, потомки, супруги ---------- */
  function subtree(id) {
    var keep = {}, r = byX[id]; if (!r) return null;
    function addP(x) { if (byX[x] && byX[x].t === 'INDI') keep[x] = 1; }
    function up(x) {
      if (!byX[x]) return; keep[x] = 1;
      kids(byX[x], 'FAMC').forEach(function (f) {
        var fr = byX[f]; if (!fr) return; keep[f] = 1;
        ['HUSB', 'WIFE'].forEach(function (t) { kids(fr, t).forEach(function (p) { if (byX[p] && !keep[p]) up(p); }); });
        kids(fr, 'CHIL').forEach(addP);      // все братья и сёстры (самого человека и каждого предка)
      });
      kids(byX[x], 'FAMS').forEach(function (f) {      // супруги предков, в том числе от других браков
        var fr = byX[f]; if (!fr) return; keep[f] = 1;
        ['HUSB', 'WIFE'].forEach(function (t) { kids(fr, t).forEach(addP); });
      });
    }
    function down(x) {
      if (!byX[x]) return; keep[x] = 1;
      kids(byX[x], 'FAMS').forEach(function (f) {
        var fr = byX[f]; if (!fr) return; keep[f] = 1;
        ['HUSB', 'WIFE'].forEach(function (t) { kids(fr, t).forEach(addP); });
        kids(fr, 'CHIL').forEach(function (c) { if (byX[c] && !keep[c]) down(c); });
      });
    }
    up(id); down(id);
    return keep;
  }

  /* ---------- интерфейс ---------- */
  var label = {};
  lst.innerHTML = '';
  D.p.forEach(function (p) {
    var v = p[1] + (p[2] ? ' ' + p[2] : '') + ' [' + p[0].replace(/@/g, '') + ']'; label[v] = p[0];
    var o = document.createElement('option'); o.value = v; lst.appendChild(o);
  });
  function msg(t) { if (st) st.textContent = t; }
  function safe(s) { return String(s).replace(/[\\\/:*?"<>|\s]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 60) || 'gedcom'; }
  var noMiss = false;
  bMiss.addEventListener('click', function () {
    noMiss = !noMiss; bMiss.classList.toggle('on', noMiss); bMiss.setAttribute('aria-pressed', noMiss ? 'true' : 'false');
    msg(noMiss ? 'Ссылки на ненайденные файлы будут убраны из файла.' : 'Ссылки на ненайденные файлы сохраняются.');
  });
  var one = document.getElementById('gx-one'), go = document.getElementById('gx-go'), mode = 'all';
  function setMode(m) {
    mode = m; bAll.classList.toggle('on', m === 'all'); one.classList.toggle('on', m === 'one'); inp.disabled = m !== 'one';
    msg(m === 'all' ? 'Будет сохранена вся родословная. Нажмите «Экспортировать».' : 'Выберите персону из списка и нажмите «Экспортировать».');
    if (m === 'one') inp.focus();
  }
  bAll.addEventListener('click', function () { setMode('all'); });
  one.addEventListener('click', function () { setMode('one'); });
  function personKey() {
    var v = inp.value.trim(), x = label[v];
    if (!x) { var f = D.p.filter(function (p) { return (p[1] + ' [' + p[0].replace(/@/g, '') + ']').toLowerCase().indexOf(v.toLowerCase()) >= 0; }); if (v && f.length === 1) x = f[0][0]; }
    return x || '';
  }
  go.addEventListener('click', function () {      // файл сохраняется только по этой кнопке
    if (mode === 'all') { save(build(null, noMiss), safe(D.f) + '.ged'); msg('Сохранён файл: вся родословная' + (noMiss ? ', без ненайденных файлов' : '') + '.'); return; }
    var x = personKey();
    if (!x) { msg(inp.value.trim() ? 'Персона не найдена или неоднозначна: выберите из списка.' : 'Введите имя персоны.'); return; }
    var k = subtree(x), n = Object.keys(k).filter(function (y) { return byX[y].t === 'INDI'; }).length;
    save(build(k, noMiss), safe(D.f) + '_' + safe(x.replace(/@/g, '')) + '.ged'); msg('Сохранён файл: ' + n + ' чел.' + (noMiss ? ', без ненайденных файлов' : '') + '.');
  });
  inp.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); go.click(); } });
})();

(function () {   /* кнопки «Копировать» в блоке «Публикация» */
  'use strict';
  function copy(text, done) {
    function old() {
      var t = document.createElement('textarea'); t.value = text; t.style.position = 'fixed'; t.style.opacity = '0'; document.body.appendChild(t); t.select();
      try { document.execCommand('copy'); } catch (e) {} document.body.removeChild(t); done();
    }
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done, old); else old();
  }
  document.addEventListener('click', function (e) {
    var b = e.target.closest ? e.target.closest('[data-copy]') : null; if (!b) return;
    var pre = b.parentNode, old = b.textContent;
    copy(pre.getAttribute('data-t') || '', function () { b.textContent = 'Скопировано'; setTimeout(function () { b.textContent = old; }, 1200); });
  });
})();

(function () {   /* проверка данных: фильтр по видам замечаний */
  'use strict';
  var bs = document.querySelectorAll('[data-ck]'), lis = document.querySelectorAll('#ck-l [data-c]'), none = document.getElementById('ck-e');
  if (!bs.length) return;
  function paint() {
    var on = {}, n = 0;
    Array.prototype.forEach.call(bs, function (b) { if (b.classList.contains('on')) on[b.getAttribute('data-ck')] = 1; });
    Array.prototype.forEach.call(lis, function (l) { var v = !!on[l.getAttribute('data-c')]; l.hidden = !v; if (v) n++; });
    if (none) none.hidden = n > 0;
  }
  Array.prototype.forEach.call(bs, function (b) { b.addEventListener('click', function () { b.classList.toggle('on'); paint(); }); });
  paint();
})();
