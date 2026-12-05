/* Люди в документах: решения хранятся в браузере, итог скачивается как doc_links.csv.
   Данные: GS_DL (строки doc_links.csv: [файл, ID, статус, ключ пути]), GS_DP (люди: [ID, имя, годы]).
   window.GS_DQ: те же решения из окна просмотра документа (кнопки «Да» и «Удалить» и поле «Другой человек»). */
(function () {
  'use strict';
  var rows = Array.prototype.slice.call(document.querySelectorAll('.dq'));
  var KEY = 'gensite.doclinks', dec = {}, DL = window.GS_DL || [], DP = window.GS_DP || [], flt = 'all', label = {}, WORD = { ok: 'подтверждено', no: 'отклонено', rm: 'удалено' };
  var st = document.getElementById('dq-s');
  if (!rows.length) return;
  try { dec = JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch (e) { dec = {}; }
  function save() { try { localStorage.setItem(KEY, JSON.stringify(dec)); } catch (e) {} }
  function msg(t) { if (st) st.textContent = t; }
  function $(id) { return document.getElementById(id); }
  function pk(p) { return String(p || '').replace(/\\/g, '/').trim().replace(/^\/+|\/+$/g, '').toLowerCase(); }
  function dk(r, x) { return r.getAttribute('data-k') + '|' + x; }
  function rowOf(path) { var k = pk(path); return rows.filter(function (r) { return r.getAttribute('data-k') === k; })[0] || null; }
  function lab(p) { return p[1] + (p[2] ? ' ' + p[2] : ''); }

  var lst = $('dq-l');
  DP.forEach(function (p) {
    var v = lab(p) + ' [' + p[0] + ']'; label[v] = p;
    if (lst) { var o = document.createElement('option'); o.value = v; lst.appendChild(o); }
  });
  function pickOf(v) { v = String(v || '').trim(); return label[v] || null; }

  function addManual(r, x, l) {   // человек, добавленный вручную: отдельная строка
    var ex = r.querySelector('.dqc[data-x="' + x + '"]'); if (ex) return ex;
    var d = document.createElement('div'); d.className = 'dqc man'; d.setAttribute('data-x', x); d.setAttribute('data-l', l);
    var n = document.createElement('span'); n.className = 'dqn'; var a = document.createElement('a'); a.href = 'people/' + x + '.html'; a.textContent = l; n.appendChild(a); d.appendChild(n);
    var b = document.createElement('span'); b.className = 'dqb';
    [['data-ok', 'Да'], ['data-rm', 'Удалить']].forEach(function (z) { var e = document.createElement('button'); e.type = 'button'; e.className = 'ch'; e.setAttribute(z[0], ''); e.textContent = z[1]; b.appendChild(e); });
    d.appendChild(b); r.querySelector('.dqs').appendChild(d); return d;
  }
  rows.forEach(function (r) {   // вернуть добавленных вручную после перезагрузки
    Object.keys(dec).forEach(function (k) { var d = dec[k]; if (d.man && d.k === r.getAttribute('data-k')) addManual(r, d.x, d.l); });
  });

  function paint(r) {
    var cs = Array.prototype.slice.call(r.querySelectorAll('.dqc')), all = true, n = 0;
    cs.forEach(function (c) {
      var d = dec[dk(r, c.getAttribute('data-x'))], s = d ? d.st : '';
      ['ok', 'rm'].forEach(function (k) { var b = c.querySelector('[data-' + k + ']'); if (b) b.classList.toggle('on', s === k); });
      c.classList.toggle('rm', s === 'rm'); c.classList.toggle('rj', s === 'no');
      if (!d && !c.classList.contains('man')) all = false;
      if (s === 'ok') n++;
    });
    r.querySelector('.dc').textContent = n ? 'подтверждено: ' + n : '';
    r.classList.toggle('done', all);
    r.hidden = flt === 'todo' ? all : flt === 'done' ? !all : false;
  }
  function counts() {
    var done = rows.filter(function (r) { return r.classList.contains('done'); }).length;
    $('dq-a').textContent = rows.length; $('dq-t').textContent = rows.length - done; $('dq-d').textContent = done;
  }
  function paintAll() { rows.forEach(paint); counts(); }
  function set(r, c, s) {   // s: ok, no, rm или '' (снять решение)
    var x = c.getAttribute('data-x'), k = dk(r, x), man = c.classList.contains('man');
    if (man && !s) { delete dec[k]; if (c.parentNode) c.parentNode.removeChild(c); }
    else if (s) dec[k] = { st: s, x: x, k: r.getAttribute('data-k'), p: r.getAttribute('data-p'), l: c.getAttribute('data-l'), man: man ? 1 : 0 };
    else delete dec[k];
    save(); paint(r); counts();
  }
  function other(r, c, p) {   // «Другой человек»: этот кандидат не подходит, подходит выбранный
    set(r, c, 'no'); var m = addManual(r, p[0], lab(p)); set(r, m, 'ok');
  }

  rows.forEach(function (r) {
    r.addEventListener('click', function (e) {
      var t = e.target.closest ? e.target.closest('button') : null; if (!t || !r.contains(t)) return;
      var c = t.closest('.dqc'); if (!c) return;
      var want = t.hasAttribute('data-ok') ? 'ok' : t.hasAttribute('data-rm') ? 'rm' : '';
      if (!want) return;
      var cur = dec[dk(r, c.getAttribute('data-x'))];
      set(r, c, cur && cur.st === want ? '' : want);
    });
    r.addEventListener('change', function (e) {
      var inp = e.target.closest ? e.target.closest('[data-o]') : null; if (!inp) return;
      var p = pickOf(inp.value); if (!p) return;
      other(r, inp.closest('.dqc'), p); inp.value = '';
    });
    r.addEventListener('keydown', function (e) {
      var inp = e.target.closest ? e.target.closest('[data-o]') : null;
      if (inp && e.key === 'Enter') { e.preventDefault(); var p = pickOf(inp.value); if (p) { other(r, inp.closest('.dqc'), p); inp.value = ''; } }
    });
  });

  Array.prototype.forEach.call(document.querySelectorAll('[data-f]'), function (b) {
    b.addEventListener('click', function () {
      flt = b.getAttribute('data-f');
      Array.prototype.forEach.call(document.querySelectorAll('[data-f]'), function (x) { x.classList.toggle('on', x === b); });
      paintAll();
    });
  });
  $('dq-acc').addEventListener('click', function () {
    var n = 0;
    rows.forEach(function (r) {
      if (r.getAttribute('data-one') !== '1') return;
      var c = r.querySelector('.dqc[data-kind="doc"]'); if (!c || dec[dk(r, c.getAttribute('data-x'))]) return;
      set(r, c, 'ok'); n++;
    });
    paintAll(); msg(n ? 'Принято документов: ' + n : 'Однозначных документов без решения нет.');
  });
  $('dq-rs').addEventListener('click', function () {
    if (!Object.keys(dec).length) return;
    if (window.confirm && !window.confirm('Сбросить все решения в этом браузере?')) return;
    dec = {}; save(); Array.prototype.forEach.call(document.querySelectorAll('.dqc.man'), function (c) { c.parentNode.removeChild(c); });
    paintAll(); msg('Решения сброшены.');
  });

  function q(s) { s = String(s == null ? '' : s); return /[;"\r\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; }
  $('dq-dl').addEventListener('click', function () {
    var out = ['Файл;ID;Статус'], n = 0;
    DL.forEach(function (a) {                     // имеющиеся строки остаются, если для пары нет нового решения
      if (dec[a[3] + '|' + a[1]]) return;
      out.push([a[0], a[1], a[2]].map(q).join(';')); n++;
    });
    Object.keys(dec).forEach(function (k) { var d = dec[k]; out.push([d.p, d.x, WORD[d.st]].map(q).join(';')); n++; });
    var blob = new Blob(['\ufeff' + out.join('\r\n') + '\r\n'], { type: 'text/csv;charset=utf-8' }), a = document.createElement('a');
    a.href = URL.createObjectURL(blob); a.download = 'doc_links.csv'; a.style.display = 'none'; document.body.appendChild(a); a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); document.body.removeChild(a); }, 1000);
    msg('Скачан doc_links.csv, строк: ' + n + '. Положите его в project/doc_links.csv и пересоберите сайт.');
  });

  window.GS_DQ = {   // для окна просмотра документа
    get: function (path, id) { var d = dec[pk(path) + '|' + id]; return d ? d.st : ''; },
    set: function (path, id, s, l) {
      var r = rowOf(path); if (!r) return;
      var c = r.querySelector('.dqc[data-x="' + id + '"]') || addManual(r, id, l || id);
      set(r, c, s);
    },
    other: function (path, fromId, v) {
      var r = rowOf(path), p = pickOf(v); if (!r || !p) return false;
      var c = r.querySelector('.dqc[data-x="' + fromId + '"]');
      if (c) other(r, c, p); else { var m = addManual(r, p[0], lab(p)); set(r, m, 'ok'); }
      return p;
    },
    pick: pickOf
  };
  paintAll();
})();
