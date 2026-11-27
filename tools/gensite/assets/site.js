/* Поиск, окно просмотра файлов и настройки оформления. Без этого файла сайт полностью работает:
   файлы открываются по ссылкам, страницы читаются, нет только поиска и переключения тем. */
(function () {
  'use strict';
  var me = document.querySelector('script[src$="assets/site.js"]');
  var base = me ? me.getAttribute('src').replace('assets/site.js', '') : '';
  var KEY = 'gensite.view', S = {};
  try { S = JSON.parse(localStorage.getItem(KEY) || '{}'); } catch (e) {}
  function apply() {
    if (S.theme) document.body.setAttribute('data-theme', S.theme);
    if (S.font) document.body.setAttribute('data-font', S.font);
    try { localStorage.setItem(KEY, JSON.stringify(S)); } catch (e) {}
  }
  apply();
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  function icon(n) { return '<svg class="ic" viewBox="0 0 24 24"><use href="#i-' + n + '"/></svg>'; }
  function norm(s) { return String(s || '').toLowerCase().replace(/ё/g, 'е'); }
  var hd = document.querySelector('.hd'); if (!hd) return;

  /* ---------- модальное окно ---------- */
  var ov = el('div', 'ov'), dl = el('div', 'dl'), onClose = null;
  ov.appendChild(dl); document.body.appendChild(ov);
  function closeModal() { ov.classList.remove('on'); dl.textContent = ''; document.body.classList.remove('noscroll'); if (onClose) { var f = onClose; onClose = null; f(); } }
  function openModal(node, cls, cb) {
    dl.className = 'dl ' + (cls || ''); dl.textContent = '';
    var x = el('button', 'x', '×'); x.setAttribute('aria-label', 'Закрыть'); x.onclick = closeModal;
    dl.appendChild(x); dl.appendChild(node); ov.classList.add('on'); document.body.classList.add('noscroll'); onClose = cb || null;
  }
  ov.addEventListener('mousedown', function (e) { if (e.target === ov) closeModal(); });

  /* ---------- просмотр файлов (фото, видео, аудио, PDF) ---------- */
  var IMG = ['jpg', 'jpeg', 'png', 'gif', 'webp', 'bmp', 'svg', 'avif'], FRAME = ['pdf', 'htm', 'html'], PVX = ['txt', 'log', 'csv', 'tsv', 'json', 'xml', 'md', 'markdown', 'kml', 'kmz'];
  var viewer = null;
  function loadPV(cb) {
    if (window.GS_PREVIEW) return cb();
    var s = document.createElement('script'); s.src = base + 'data/previews.js';
    s.onload = cb; s.onerror = function () { window.GS_PREVIEW = {}; cb(); };
    document.head.appendChild(s);
  }
  function fillPV(node, path) {
    loadPV(function () {
      var d = (window.GS_PREVIEW || {})[path]; node.textContent = '';
      if (!d) { node.className = 'pv mu'; node.textContent = 'Предпросмотр недоступен. Откройте файл кнопкой справа.'; return; }
      if (d.k === 'md') { node.className = 'pv rt'; node.innerHTML = d.h; }
      else if (d.k === 'kml') {
        node.className = 'pv'; node.appendChild(el('div', 'k', 'Точки · ' + d.p.length));
        d.p.forEach(function (p) {
          var b = el('div', 'pm'); b.appendChild(el('div', 'nm', p[0] || 'Без названия'));
          b.appendChild(el('div', 'mu sm', (p[3] ? p[3] + ' · ' : '') + p[1] + ', ' + p[2]));
          if (p[4]) b.appendChild(el('div', 'pd2', p[4]));
          node.appendChild(b);
        });
      } else node.textContent = d.t;
    });
  }
  /* ---------- PDF: свой просмотр на PDF.js (assets/pdfjs, скачивает get_assets.py): без боковой панели, правки и печати ---------- */
  var PDFJS = null, pdfWait = [];
  function loadPdfJs(cb) {
    if (PDFJS !== null) return cb(PDFJS || null);
    pdfWait.push(cb); if (pdfWait.length > 1) return;
    function done(l) { PDFJS = l || false; var w = pdfWait; pdfWait = []; w.forEach(function (f) { f(l || null); }); }
    var s = document.createElement('script'); s.src = base + 'assets/pdfjs/pdf.min.js';
    s.onload = function () { var l = window.pdfjsLib; if (l) l.GlobalWorkerOptions.workerSrc = base + 'assets/pdfjs/pdf.worker.min.js'; done(l); };
    s.onerror = function () { done(null); }; document.head.appendChild(s);
  }
  function pdfView(it) {
    var box = el('div', 'pdf'), bar = el('div', 'pbar'), pgs = el('div', 'pgs');
    var pn = el('input', 'in yr'), tot = el('span', 'mu sm', ''), q = el('input', 'in yr q'), qc = el('span', 'mu sm', '');
    var qp = el('button', 'ib', '‹'), qn = el('button', 'ib', '›');
    pn.inputMode = 'numeric'; pn.setAttribute('aria-label', 'Номер страницы'); pn.value = '1';
    q.type = 'search'; q.placeholder = 'Поиск в документе'; q.autocomplete = 'off'; q.setAttribute('aria-label', 'Поиск в документе');
    qp.setAttribute('aria-label', 'Предыдущее совпадение'); qn.setAttribute('aria-label', 'Следующее совпадение');
    bar.appendChild(el('span', 'mu sm', 'Страница')); bar.appendChild(pn); bar.appendChild(tot);
    var sp = el('span', 'gr'); bar.appendChild(sp); bar.appendChild(q); bar.appendChild(qp); bar.appendChild(qn); bar.appendChild(qc);
    box.appendChild(bar); box.appendChild(pgs);
    var lib = null, doc = null, P = [], T = null, hits = [], cur = -1, io = null;
    function native() {
      box.textContent = ''; var f = el('iframe'); f.src = it.url + '#toolbar=0&navpanes=0&view=FitH'; f.title = it.name; box.appendChild(f);
    }
    function paint(n) {
      var pg = P[n]; if (!pg || !pg.vp) return;
      Array.prototype.slice.call(pg.div.querySelectorAll('.hl')).forEach(function (x) { pg.div.removeChild(x); });
      hits.forEach(function (h, k) {
        if (h.p !== n) return;
        var m = T[n][h.i], t = lib.Util.transform(pg.vp.transform, m.transform), fh = Math.hypot(t[2], t[3]), d = el('div', 'hl' + (k === cur ? ' cur' : ''));
        d.style.left = t[4] + 'px'; d.style.top = (t[5] - fh) + 'px'; d.style.width = (m.width * pg.vp.scale) + 'px'; d.style.height = (fh * 1.15) + 'px'; pg.div.appendChild(d);
      });
    }
    function draw(n) {
      var pg = P[n]; if (pg.done) return; pg.done = true;
      doc.getPage(n + 1).then(function (page) {
        var b = page.getViewport({ scale: 1 }), vp = page.getViewport({ scale: Math.max(0.3, (pgs.clientWidth - 32) / b.width) }), r = window.devicePixelRatio || 1, c = pg.canvas;
        c.width = Math.round(vp.width * r); c.height = Math.round(vp.height * r); c.style.width = vp.width + 'px'; c.style.height = vp.height + 'px';
        pg.div.style.width = vp.width + 'px'; pg.div.style.height = vp.height + 'px'; pg.vp = vp;
        page.render({ canvasContext: c.getContext('2d'), viewport: vp, transform: r !== 1 ? [r, 0, 0, r, 0, 0] : null });
        paint(n);
      });
    }
    function texts(cb) {
      if (T) return cb(); T = []; var n = 0;
      (function next() {
        if (n >= doc.numPages) return cb();
        doc.getPage(n + 1).then(function (p) { return p.getTextContent(); }).then(function (tc) { T[n] = tc.items.filter(function (x) { return x.str; }); n++; next(); }, function () { T[n] = []; n++; next(); });
      })();
    }
    function show() {
      qc.textContent = hits.length ? (cur + 1) + ' из ' + hits.length : (q.value.trim() ? 'Не найдено' : '');
      P.forEach(function (pg, n) { paint(n); });
      if (cur < 0 || !hits[cur]) return;
      var h = hits[cur], pg = P[h.p]; draw(h.p);
      var y = pg.div.offsetTop - 8; if (pg.vp) { var t = lib.Util.transform(pg.vp.transform, T[h.p][h.i].transform); y += t[5] - 90; }
      pgs.scrollTop = Math.max(0, y);
    }
    function find() {
      var v = norm(q.value.trim()); hits = []; cur = -1; if (!v) return show();
      texts(function () {
        T.forEach(function (items, n) { items.forEach(function (m, i) { if (norm(m.str).indexOf(v) > -1) hits.push({ p: n, i: i }); }); });
        cur = hits.length ? 0 : -1; show();
      });
    }
    function step(d) { if (!hits.length) return; cur = (cur + d + hits.length) % hits.length; show(); }
    var tm = 0; q.addEventListener('input', function () { clearTimeout(tm); tm = setTimeout(function () { tm = 0; find(); }, 250); });
    q.addEventListener('keydown', function (e) {
      if (e.key !== 'Enter') return; e.preventDefault();
      if (tm) { clearTimeout(tm); tm = 0; find(); } else step(e.shiftKey ? -1 : 1);
    });
    qp.onclick = function () { step(-1); }; qn.onclick = function () { step(1); };
    pn.addEventListener('keydown', function (e) { if (e.key === 'Enter' && P.length) { var n = Math.max(1, Math.min(P.length, parseInt(pn.value, 10) || 1)); pn.value = n; pgs.scrollTop = P[n - 1].div.offsetTop - 8; } });
    pgs.addEventListener('scroll', function () {
      var y = pgs.scrollTop + pgs.clientHeight / 3, k = 0; P.forEach(function (pg, n) { if (pg.div.offsetTop <= y) k = n; });
      if (document.activeElement !== pn) pn.value = k + 1;
    });
    loadPdfJs(function (l) {
      if (!l) return native(); lib = l;
      var url = it.url; l.getDocument(url).promise.then(function (d) {
        doc = d; tot.textContent = '/ ' + d.numPages;
        return d.getPage(1).then(function (p1) {
          var b = p1.getViewport({ scale: 1 }), sc = Math.max(0.3, (pgs.clientWidth - 32) / b.width), w = b.width * sc, h = b.height * sc;
          io = window.IntersectionObserver ? new IntersectionObserver(function (es) { es.forEach(function (e) { if (e.isIntersecting) draw(+e.target.getAttribute('data-n')); }); }, { root: pgs, rootMargin: '700px 0px' }) : null;
          for (var n = 0; n < d.numPages; n++) {
            var div = el('div', 'pgw'), c = el('canvas'); div.style.width = w + 'px'; div.style.height = h + 'px'; div.setAttribute('data-n', n); div.appendChild(c); pgs.appendChild(div);
            P.push({ div: div, canvas: c, done: false, vp: null }); if (io) io.observe(div);
          }
          if (!io) draw(0);
        });
      }).catch(function () { native(); });
    });
    return box;
  }
  function openViewer(list, i) {
    viewer = { list: list, i: i };
    var it = list[i], wrap = el('div', 'mv'), view = el('div', 'mv-view'), side = el('div', 'mv-side');
    var ext = (it.url.split('?')[0].split('#')[0].split('.').pop() || '').toLowerCase(), node;
    var faces = it.faces || [], fw = null;
    if (it.type === 'photo' && IMG.indexOf(ext) > -1) {
      node = el('img'); node.src = it.url; node.alt = it.name;
      fw = el('div', 'fw'); fw.appendChild(node);
      faces.forEach(function (f) {        // рамки лиц из меток XMP: подтверждённые сплошные, предположения пунктиром
        var b = el(f[5] ? 'a' : 'div', 'ff' + (f[6] === 'подтверждено' ? '' : ' sug')), lb = el('span', 'fl', f[0]);
        b.style.left = (f[1] * 100) + '%'; b.style.top = (f[2] * 100) + '%'; b.style.width = (f[3] * 100) + '%'; b.style.height = (f[4] * 100) + '%';
        if (f[5]) b.href = base + f[5]; b.title = f[0] + (f[6] && f[6] !== 'подтверждено' ? ' (' + f[6] + ')' : '');
        b.appendChild(lb); fw.appendChild(b);
      });
      node = fw;
    }
    else if (it.type === 'video') { node = el('video'); node.src = it.url; node.controls = true; node.autoplay = true; }
    else if (it.type === 'audio') { node = el('audio'); node.src = it.url; node.controls = true; node.autoplay = true; }
    else if (PVX.indexOf(ext) > -1 && it.path) { view.classList.add('tx'); node = el('div', 'pv'); fillPV(node, it.path); }
    else if (ext === 'pdf') { view.classList.add('pdfm'); node = pdfView(it); }
    else if (FRAME.indexOf(ext) > -1) { node = el('iframe'); node.src = it.url; node.title = it.name; }
    else { node = el('div', 'mu', 'Этот формат браузер не показывает. Откройте файл программой на компьютере.'); }
    view.appendChild(node);
    side.appendChild(el('div', 'k', 'Файл'));
    side.appendChild(el('h2', 'mv-t', it.name));
    side.appendChild(el('div', 'mu sm', [it.size, it.group].filter(Boolean).join(' · ')));
    if (it.gps) {
      var gp = el('a', 'ls'), gx = it.gps.split(',');
      gp.href = 'https://www.openstreetmap.org/?mlat=' + gx[0] + '&mlon=' + gx[1] + '#map=16/' + gx[0] + '/' + gx[1]; gp.target = '_blank'; gp.rel = 'noopener';
      gp.appendChild(el('div', 'gr', 'GPS: ' + gx[0] + ', ' + gx[1])); side.appendChild(gp);
    }
    if (faces.length) {
      side.appendChild(el('div', 'k mv-k', 'Лица на фото'));
      faces.forEach(function (f) {
        var a = el(f[5] ? 'a' : 'div', 'ls'); if (f[5]) a.href = base + f[5];
        a.appendChild(el('div', 'gr', f[0] + (f[6] && f[6] !== 'подтверждено' ? ' · ' + f[6] : '')));
        side.appendChild(a);
      });
    }
    if (it.people && it.people.length) {
      side.appendChild(el('div', 'k mv-k', 'На странице людей'));
      it.people.forEach(function (p) { var a = el('a', 'ls', p[0]); a.href = base + p[1]; side.appendChild(a); });
    }
    if (fw && faces.length) { var tg = el('button', 'ch on', 'Рамки лиц'); tg.onclick = function () { var off = fw.classList.toggle('nof'); tg.classList.toggle('on', !off); }; side.appendChild(tg); }
    var open;
    if (it.map) { open = el('a', 'bt', 'Открыть на карте'); open.href = base + 'places.html?kml=' + encodeURIComponent(it.path); }
    else { open = el('a', 'bt', 'Открыть файл'); open.href = it.url; open.target = '_blank'; open.rel = 'noopener'; }
    var bar = el('div', 'mv-bar'); bar.appendChild(open);
    if (list.length > 1) {
      var pv = el('button', 'ib', '‹'), nx = el('button', 'ib', '›'), c = el('span', 'mu sm', (i + 1) + ' из ' + list.length);
      pv.setAttribute('aria-label', 'Назад'); nx.setAttribute('aria-label', 'Вперёд');
      pv.onclick = function () { openViewer(list, (i + list.length - 1) % list.length); };
      nx.onclick = function () { openViewer(list, (i + 1) % list.length); };
      bar.appendChild(pv); bar.appendChild(c); bar.appendChild(nx);
    }
    side.appendChild(bar); wrap.appendChild(view); wrap.appendChild(side);
    openModal(wrap, 'wide', function () { viewer = null; });
  }
  document.addEventListener('click', function (e) {
    var a = e.target.closest ? e.target.closest('a[data-m]') : null;
    if (!a || e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey) return;
    e.preventDefault();
    var g = a.getAttribute('data-g'), all = document.querySelectorAll('a[data-m][data-g="' + g + '"]'), list = [], idx = 0;
    Array.prototype.forEach.call(all, function (n, k) {
      if (n === a) idx = k;
      var p = []; try { p = JSON.parse(n.getAttribute('data-people') || '[]'); } catch (x) {}
      var fc = []; try { fc = JSON.parse(n.getAttribute('data-faces') || '[]'); } catch (x) {}
      list.push({ url: n.href, name: n.getAttribute('data-n'), type: n.getAttribute('data-t'), size: n.getAttribute('data-s'), gps: n.getAttribute('data-gps') || '', path: n.getAttribute('data-p') || '', map: n.getAttribute('data-map') || '', ext: n.getAttribute('data-ext') || '', people: p, faces: fc });
    });
    openViewer(list, idx);
  });

  /* ---------- поиск: окно с фильтрами ---------- */
  var qb = document.getElementById('qb');
  function openSearch() {
    var D = window.SEARCH; if (!D) return false;
    var f = { q: '', scope: 'all', sex: '', from: '', to: '', photo: false, mt: '' };
    var box = el('div', 'sbox'), inp = el('input', 'in'), scopes = el('div', 'chips'), flt = el('div', 'flt'), res = el('div', 'sres');
    inp.type = 'search'; inp.placeholder = 'Имя, фамилия, место, название файла'; inp.autocomplete = 'off'; inp.setAttribute('aria-label', 'Поиск');
    box.appendChild(inp); box.appendChild(scopes); box.appendChild(flt); box.appendChild(res);
    var SC = [['all', 'Всё'], ['people', 'Люди'], ['places', 'Места'], ['sources', 'Источники'], ['media', 'Файлы']];
    function chip(parent, label, on, fn) { var c = el('button', 'ch' + (on ? ' on' : ''), label); c.onclick = fn; parent.appendChild(c); return c; }
    function filters() {
      scopes.textContent = ''; flt.textContent = '';
      SC.forEach(function (s) { chip(scopes, s[0] === 'all' ? s[1] : s[1] + ' ' + ((D[s[0]] || []).length), f.scope === s[0], function () { f.scope = s[0]; filters(); run(); }); });
      if (f.scope === 'all' || f.scope === 'people') {
        var g = el('div', 'fg'); g.appendChild(el('span', 'mu sm', 'Пол'));
        [['', 'любой'], ['m', 'мужской'], ['f', 'женский']].forEach(function (s) { chip(g, s[1], f.sex === s[0], function () { f.sex = s[0]; filters(); run(); }); });
        g.appendChild(el('span', 'mu sm', 'Рождение'));
        var a = el('input', 'in yr'), b = el('input', 'in yr'); a.placeholder = 'от'; b.placeholder = 'до'; a.value = f.from; b.value = f.to; a.inputMode = b.inputMode = 'numeric';
        a.oninput = function () { f.from = a.value; run(); }; b.oninput = function () { f.to = b.value; run(); };
        g.appendChild(a); g.appendChild(b);
        chip(g, 'только с фото', f.photo, function () { f.photo = !f.photo; filters(); run(); });
        flt.appendChild(g);
      }
      if (f.scope === 'media') {
        var h = el('div', 'fg'); h.appendChild(el('span', 'mu sm', 'Тип'));
        [['', 'все'], ['photo', 'фото'], ['video', 'видео'], ['audio', 'аудио'], ['doc', 'документы']].forEach(function (s) { chip(h, s[1], f.mt === s[0], function () { f.mt = s[0]; filters(); run(); }); });
        flt.appendChild(h);
      }
    }
    function match(hay) { var t = norm(f.q).split(/\s+/).filter(Boolean); hay = norm(hay); return t.every(function (w) { return hay.indexOf(w) > -1; }); }
    function row(href, left, title, sub, right, click) {
      var a = el('a', 'ls'); a.href = href; if (left) a.appendChild(left);
      var g = el('div', 'gr'); g.appendChild(el('div', 'nm', title)); if (sub) g.appendChild(el('div', 'mu sm', sub)); a.appendChild(g);
      if (right) a.appendChild(el('div', 'mu sm', right)); if (click) a.addEventListener('click', function (ev) { ev.preventDefault(); click(); }); return a;
    }
    function head(t) { res.appendChild(el('div', 'k sh', t)); }
    function run() {
      res.textContent = '';
      var any = f.q.trim() || f.sex || f.from || f.to || f.photo || f.mt;
      if (!any) { res.appendChild(el('div', 'mu sm pad', 'Начните вводить или выберите фильтры.')); return; }
      var shown = 0, LIM = 40;
      if (f.scope === 'all' || f.scope === 'people') {
        var P = D.people.filter(function (p) {
          if (f.q.trim() && !match(p[1] + ' ' + p[7])) return false;
          if (f.sex && p[4] !== f.sex) return false;
          if (f.from && !(p[5] >= +f.from)) return false;
          if (f.to && !(p[5] != null && p[5] <= +f.to)) return false;
          if (f.photo && !p[8]) return false;
          return true;
        });
        if (P.length) { head('Люди · ' + P.length); P.slice(0, LIM).forEach(function (p) {
          var im;
          if (!p[8] && p[9]) { im = el('div', 'sil s32 pf fc'); im.style.backgroundImage = 'url(' + base + p[9][0] + ')'; im.style.backgroundSize = p[9][1] + '% auto'; im.style.backgroundPosition = p[9][2] + '% ' + p[9][3] + '%'; }
          else { im = el('img', 'sil s32 pf'); im.src = p[8] ? base + p[8] : base + 'assets/silhouette_' + (p[4] === 'm' ? 'male' : p[4] === 'f' ? 'female' : 'man') + '.svg'; im.alt = ''; }
          res.appendChild(row(base + p[3], im, p[1], p[7], p[2])); shown++; }); }
      }
      if ((f.scope === 'all' || f.scope === 'places') && !f.sex && !f.from && !f.to && !f.photo) {
        var L = D.places.filter(function (x) { return !f.q.trim() || match(x[1]); });
        if (L.length) { head('Места · ' + L.length); L.slice(0, LIM).forEach(function (x) { res.appendChild(row(base + x[2], null, x[1], '', x[3] + ' упом.')); shown++; }); }
      }
      if ((f.scope === 'all' || f.scope === 'sources') && !f.sex && !f.from && !f.to && !f.photo) {
        var Sx = D.sources.filter(function (x) { return !f.q.trim() || match(x[1]); });
        if (Sx.length) { head('Источники · ' + Sx.length); Sx.slice(0, LIM).forEach(function (x) { res.appendChild(row(base + x[2], null, x[1], '', x[3] + ' упом.')); shown++; }); }
      }
      if ((f.scope === 'all' || f.scope === 'media') && !f.sex && !f.from && !f.to && !f.photo) {
        var Mx = D.media.filter(function (x) { return (!f.q.trim() || match(x[0] + ' ' + x[3] + ' ' + (x[4] || ''))) && (!f.mt || x[2] === f.mt); });
        if (Mx.length) { head('Файлы · ' + Mx.length); Mx.slice(0, LIM).forEach(function (x) {
          var it = [{ url: new URL(base + x[1], location.href).href, name: x[0], type: x[2], size: '', group: x[3], people: [] }];
          res.appendChild(row(base + x[1], null, x[0], x[3], x[2], function () { openViewer(it, 0); })); shown++; }); }
      }
      if (!shown) res.appendChild(el('div', 'mu sm pad', 'Ничего не найдено.'));
    }
    inp.addEventListener('input', function () { f.q = inp.value; run(); });
    filters(); run(); openModal(box, 'search'); inp.focus();
    return true;
  }
  if (qb) qb.addEventListener('click', function (e) { if (window.SEARCH) { e.preventDefault(); closeSettings(); openSearch(); } });

  /* ---------- настройки оформления и «Администрирование» внизу ---------- */
  var FONTS = [['literata', 'Literata', 'Literata'], ['inter', 'Inter', 'Inter'],
               ['manrope', 'Manrope', 'Manrope'], ['ptsans', 'PT Sans', '"PT Sans"']];
  var THEMES = [['ivory', 'Слоновая кость', '#FAF8F5', '#7A5F2F'], ['graphite', 'Графит', '#17171A', '#D4B57A'], ['forest', 'Лес', '#F2F5F0', '#3F6B4F'],
                ['sepia', 'Сепия', '#F4ECDD', '#8B4A2B'], ['ocean', 'Океан', '#F2F5F9', '#2F5D8C']];
  var sb = el('button', 'ib'), st = el('div', 'st');
  sb.setAttribute('aria-label', 'Оформление'); sb.title = 'Оформление'; sb.innerHTML = icon('sliders'); hd.appendChild(sb); document.body.appendChild(st);
  function curFont() { return S.font || document.body.getAttribute('data-font'); }
  function curTheme() { return S.theme || document.body.getAttribute('data-theme'); }
  function closeSettings() { st.classList.remove('on'); sb.classList.remove('on'); }
  function render() {
    st.innerHTML = '<div class="k" style="margin-bottom:8px">Шрифт</div>' + FONTS.map(function (f) {
      return '<button class="op ' + (curFont() === f[0] ? 'on' : '') + '" data-k="font" data-v="' + f[0] + '" style="font-family:' + f[2] + ',serif"><span style="flex:1"><b style="all:unset;display:block;font-weight:600">' + f[1] +
             '</b></span><span>Аа Яя 1812</span></button>';
    }).join('') + '<div class="k" style="margin:14px 0 8px">Тема</div>' + THEMES.map(function (x) {
      return '<button class="op ' + (curTheme() === x[0] ? 'on' : '') + '" data-k="theme" data-v="' + x[0] + '"><b style="background:linear-gradient(135deg,' + x[2] + ' 50%,' + x[3] + ' 50%)"></b>' + x[1] + '</button>';
    }).join('') + '<a class="bt o" href="' + base + 'admin.html" style="display:flex;justify-content:center;align-items:center;gap:8px;margin:14px 0 0">' + icon('shield') + ' Администрирование</a>';
  }
  render();
  sb.addEventListener('click', function () { var v = !st.classList.contains('on'); st.classList.toggle('on', v); sb.classList.toggle('on', v); });
  st.addEventListener('click', function (e) {
    var b = e.target.closest('[data-k]'); if (!b) return;
    S[b.getAttribute('data-k')] = b.getAttribute('data-v'); apply(); render();
  });
  document.addEventListener('click', function (e) {
    var p = e.composedPath ? e.composedPath() : [];
    if (p.indexOf(st) < 0 && p.indexOf(sb) < 0) closeSettings();
  });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') { closeSettings(); closeModal(); }
    else if (e.key === '/' && !/input|textarea/i.test(document.activeElement.tagName) && !ov.classList.contains('on')) { e.preventDefault(); closeSettings(); openSearch(); }
    else if (viewer && (e.key === 'ArrowRight' || e.key === 'ArrowLeft')) {
      var n = viewer.list.length, d = e.key === 'ArrowRight' ? 1 : n - 1; openViewer(viewer.list, (viewer.i + d) % n);
    }
  });
})();
(function () {
  'use strict';
  var jp = document.querySelector('.jp'), hs = document.querySelectorAll('h2.gh'); if (!jp || !hs.length) return;
  var G = [], links = jp.querySelectorAll('a'), last = 0;
  Array.prototype.forEach.call(hs, function (h) { var g = h.nextElementSibling; G.push({ k: h.textContent, h: h, g: g, kids: Array.prototype.slice.call(g.children) }); });
  function run() {
    var cols = getComputedStyle(G[0].g).gridTemplateColumns.split(' ').length;
    G.forEach(function (x, i) { x.kids.forEach(function (c) { x.g.appendChild(c); }); x.h.textContent = x.k; x.h.style.display = x.g.style.display = ''; if (links[i]) links[i].setAttribute('href', '#' + x.h.id); });
    cols = getComputedStyle(G[0].g).gridTemplateColumns.split(' ').length; last = cols;
    var i = 0;
    while (i < G.length) {
      var j = i, n = G[i].kids.length;
      while (j + 1 < G.length && n + G[j + 1].kids.length <= cols) { j++; n += G[j].kids.length; }
      for (var t = i + 1; t <= j; t++) {
        G[t].kids.forEach(function (c) { G[i].g.appendChild(c); });
        G[t].h.style.display = G[t].g.style.display = 'none';
        if (links[t]) links[t].setAttribute('href', '#' + G[i].h.id);
      }
      if (j > i) G[i].h.textContent = G[i].k + '\u2013' + G[j].k;
      i = j + 1;
    }
  }
  var tm; window.addEventListener('resize', function () { clearTimeout(tm); tm = setTimeout(function () { if (getComputedStyle(G[0].g).gridTemplateColumns.split(' ').length !== last) run(); }, 150); });
  run();
})();
