/* Очередь подтверждения имён: решения хранятся в браузере, итог скачивается как name_aliases.csv.
   Данные: GS_AL (имеющиеся строки name_aliases.csv: [имя, ID, коллекция, статус, ключ]), GS_GED.p (люди: [xref, имя, годы]). */
(function () {
  'use strict';
  var rows = Array.prototype.slice.call(document.querySelectorAll('.nq'));
  var KEY = 'gensite.names', dec = {}, AL = window.GS_AL || [], D = window.GS_GED, flt = 'all', label = {};
  var st = document.getElementById('nq-s');
  if (!rows.length) return;
  try { dec = JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch (e) { dec = {}; }
  function save() { try { localStorage.setItem(KEY, JSON.stringify(dec)); } catch (e) {} }
  function msg(t) { if (st) st.textContent = t; }
  function $(id) { return document.getElementById(id); }

  var lst = $('nq-l');
  if (D && D.p && lst) D.p.forEach(function (p) {
    var v = p[1] + (p[2] ? ' ' + p[2] : '') + ' [' + p[0].replace(/@/g, '') + ']'; label[v] = p;
    var o = document.createElement('option'); o.value = v; lst.appendChild(o);
  });

  function paint(r) {
    var k = r.getAttribute('data-k'), d = dec[k], dc = r.querySelector('.dc');
    Array.prototype.forEach.call(r.querySelectorAll('button[data-x]'), function (b) { b.classList.toggle('on', !!d && d.st === 'ok' && d.x === b.getAttribute('data-x')); });
    var out = r.querySelector('[data-out]'); if (out) out.classList.toggle('on', !!d && d.st === 'out');
    r.classList.toggle('done', !!d);
    var chip = r.querySelector('.stc');
    if (chip) { if (!chip.hasAttribute('data-o')) chip.setAttribute('data-o', chip.textContent); chip.textContent = d && d.st === 'out' ? 'вне родословной' : chip.getAttribute('data-o'); }
    dc.textContent = !d || d.st === 'out' ? '' : '→ ' + (d.l || d.x);
    r.hidden = flt === 'todo' ? !!d : flt === 'done' ? !d : false;
  }
  function counts() {
    var all = rows.length, done = rows.filter(function (r) { return dec[r.getAttribute('data-k')]; }).length;
    $('nq-a').textContent = all; $('nq-t').textContent = all - done; $('nq-d').textContent = done;
  }
  function paintAll() { rows.forEach(paint); counts(); }
  function set(r, d) { var k = r.getAttribute('data-k'); if (d) dec[k] = d; else delete dec[k]; save(); paint(r); counts(); }

  rows.forEach(function (r) {
    r.addEventListener('click', function (e) {
      var t = e.target.closest ? e.target.closest('button') : null; if (!t || !r.contains(t)) return;
      if (t.hasAttribute('data-x')) set(r, { st: 'ok', x: t.getAttribute('data-x'), l: t.getAttribute('data-l') });
      else if (t.hasAttribute('data-out')) set(r, { st: 'out', x: '' });
      else if (t.hasAttribute('data-clr')) set(r, null);
    });
    var inp = r.querySelector('[data-o]');
    function pick() { var p = label[inp.value.trim()]; if (!p) return; set(r, { st: 'ok', x: p[0].replace(/@/g, ''), l: p[1] + (p[2] ? ' ' + p[2] : '') }); inp.value = ''; }
    inp.addEventListener('change', pick);
    inp.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); pick(); } });
  });

  Array.prototype.forEach.call(document.querySelectorAll('[data-f]'), function (b) {
    b.addEventListener('click', function () {
      flt = b.getAttribute('data-f');
      Array.prototype.forEach.call(document.querySelectorAll('[data-f]'), function (x) { x.classList.toggle('on', x === b); });
      paintAll();
    });
  });
  $('nq-acc').addEventListener('click', function () {
    var n = 0;
    rows.forEach(function (r) {
      var k = r.getAttribute('data-k'), pre = r.getAttribute('data-pre');
      if (dec[k] || r.getAttribute('data-s') !== 'предположение' || !pre) return;
      var b = r.querySelector('button[data-x="' + pre + '"]');
      dec[k] = { st: 'ok', x: pre, l: b ? b.getAttribute('data-l') : pre }; n++;
    });
    save(); paintAll(); msg(n ? 'Принято предположений: ' + n : 'Предположений без решения нет.');
  });
  $('nq-rs').addEventListener('click', function () {
    if (!Object.keys(dec).length) return;
    if (window.confirm && !window.confirm('Сбросить все решения в этом браузере?')) return;
    dec = {}; save(); paintAll(); msg('Решения сброшены.');
  });

  function q(s) { s = String(s == null ? '' : s); return /[;"\r\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; }
  $('nq-dl').addEventListener('click', function () {
    var out = ['Имя в метке;ID;Коллекция;Статус'], n = 0;
    AL.forEach(function (a) {                     // имеющиеся строки остаются, если для имени нет нового решения (строки с коллекцией не трогаем)
      if (!a[2] && dec[a[4]]) return;
      out.push([a[0], a[1], a[2], a[3]].map(q).join(';')); n++;
    });
    rows.forEach(function (r) {
      var d = dec[r.getAttribute('data-k')]; if (!d) return;
      out.push([r.getAttribute('data-name'), d.st === 'ok' ? d.x : '', '', d.st === 'ok' ? 'подтверждено' : 'отклонено'].map(q).join(';')); n++;
    });
    var blob = new Blob(['\ufeff' + out.join('\r\n') + '\r\n'], { type: 'text/csv;charset=utf-8' }), a = document.createElement('a');
    a.href = URL.createObjectURL(blob); a.download = 'name_aliases.csv'; a.style.display = 'none'; document.body.appendChild(a); a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); document.body.removeChild(a); }, 1000);
    msg('Скачан name_aliases.csv, строк: ' + n + '. Положите его в project/name_aliases.csv и пересоберите сайт.');
  });
  paintAll();
})();
