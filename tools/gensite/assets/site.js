/* Поиск, окно просмотра файлов и настройки оформления. Без этого файла сайт полностью работает:
   файлы открываются по ссылкам, страницы читаются, нет только поиска и переключения тем. */
(function () {
  'use strict';
  var me = document.querySelector('script[src$="assets/site.js"]');
  var base = me ? me.getAttribute('src').replace('assets/site.js', '') : '';
  var KEY = 'gensite.view', S = {};
  function load() {   // localStorage + window.name: тема не теряется при переходах и в браузерах, где file:// не делит хранилище
    var s = {}, w = {};
    try { s = JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch (e) {}
    try { if ((window.name || '').indexOf('gensite:') === 0) w = JSON.parse(window.name.slice(8)) || {}; } catch (e) {}
    var u = {}, mm = /[?&]gv=([^&#]*)/.exec(location.search);
    if (mm) { try { var p = decodeURIComponent(mm[1]).split(','); u = { theme: p[0] || undefined, font: p[1] || undefined, t: +p[2] || 0 }; if (p[5]) u.map = { tile: p[3] || '', off: p[4] === '1', th: p[5] }; } catch (e) {} }
    if ((w.t || 0) > (s.t || 0)) s = w;
    return (u.t || 0) > (s.t || 0) ? u : s;
  }
  function gv() { var m = S.map || {}; return encodeURIComponent((S.theme || '') + ',' + (S.font || '') + ',' + (S.t || 0) + ',' + (m.tile || '') + ',' + (m.off ? 1 : 0) + ',' + (m.th || '')); }
  function decorate(a) {   // настройка едет в адресе страницы: не теряется, даже если браузер не делит хранилище между файлами
    if (!S.t) return;
    var h = a.getAttribute('href'); if (!h || h.charAt(0) === '#' || /^[a-z][a-z0-9+.-]*:/i.test(h) || a.hasAttribute('download') || a.hasAttribute('data-m') || a.target === '_blank') return;
    var i = h.indexOf('#'), hash = i > -1 ? h.slice(i) : '', p = i > -1 ? h.slice(0, i) : h, q = p.indexOf('?'), qs = q > -1 ? p.slice(q + 1) : '';
    p = q > -1 ? p.slice(0, q) : p;
    qs = qs.split('&').filter(function (x) { return x && x.indexOf('gv=') !== 0; }).concat('gv=' + gv()).join('&');
    a.setAttribute('href', p + '?' + qs + hash);
  }
  function mark() { try { history.replaceState(null, '', location.pathname + '?' + (location.search.replace(/^\?/, '').split('&').filter(function (x) { return x && x.indexOf('gv=') !== 0; }).concat('gv=' + gv()).join('&')) + location.hash); } catch (e) {} }
  ['click', 'auxclick', 'contextmenu', 'touchstart', 'keydown'].forEach(function (n) {
    document.addEventListener(n, function (e) { var a = e.target.closest ? e.target.closest('a[href]') : null; if (a) decorate(a); }, true);
  });
  function save() {
    S.t = Date.now(); var j = JSON.stringify(S);
    try { localStorage.setItem(KEY, j); } catch (e) {}
    try { if (!window.name || window.name.indexOf('gensite:') === 0) window.name = 'gensite:' + j; } catch (e) {}
  }
  S = load();
  function apply() {
    if (S.theme) { document.body.setAttribute('data-theme', S.theme); document.documentElement.setAttribute('data-theme', S.theme); }
    if (S.font) document.body.setAttribute('data-font', S.font);
  }
  apply();
  window.GS_VIEW = { getMap: function () { return S.map || null; }, setMap: function (m) { S.map = m; save(); mark(); } };   // слой карты едет вместе с темой: хранилище, window.name и адрес страницы
  try { if ((S.theme || S.font) && (!window.name || window.name.indexOf('gensite:') === 0)) window.name = 'gensite:' + JSON.stringify(S); } catch (e) {}
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  function icon(n) { return '<svg class="ic" viewBox="0 0 24 24"><use href="#i-' + n + '"/></svg>'; }
  function norm(s) { return String(s || '').toLowerCase().replace(/ё/g, 'е'); }
  var hd = document.querySelector('.hd'); if (!hd) return;

  /* ---------- модальное окно ---------- */
  var ov = el('div', 'ov'), dl = el('div', 'dl'), onClose = null;
  ov.appendChild(dl); document.body.appendChild(ov);
  function hostEl() { return document.fullscreenElement || document.querySelector('.treebox.fs') || document.body; }
  function closeModal() { ov.classList.remove('on'); dl.textContent = ''; document.body.classList.remove('noscroll'); if (onClose) { var f = onClose; onClose = null; f(); } }
  function openModal(node, cls, cb) {
    var h = hostEl(); if (ov.parentNode !== h) h.appendChild(ov);
    dl.className = 'dl ' + (cls || ''); dl.textContent = '';
    var x = el('button', 'x', '×'); x.setAttribute('aria-label', 'Закрыть'); x.onclick = closeModal;
    var db = el('div', 'db'); db.appendChild(node);
    if (/\bsearch\b/.test(cls || '')) { var sh0 = el('div', 'dh'); sh0.appendChild(el('div', 'ttl', /\bfolders\b/.test(cls) ? 'Папки медиа' : 'Поиск')); sh0.appendChild(x); dl.appendChild(sh0); }
    else if (/\bdoc\b/.test(cls || '')) { var dh = el('div', 'dh'); dh.appendChild(x); dl.appendChild(dh); } else dl.appendChild(x);
    dl.appendChild(db); ov.classList.add('on'); document.body.classList.add('noscroll'); onClose = cb || null;
  }
  var tst = null, tt = 0;
  function toast(msg) {
    if (!tst) { tst = el('div', 'toast'); tst.setAttribute('role', 'status'); document.body.appendChild(tst); }
    tst.textContent = msg; void tst.offsetWidth; tst.classList.add('on'); clearTimeout(tt); tt = setTimeout(function () { tst.classList.remove('on'); }, 4200);
  }
  window.GS_TOAST = toast;
  ov.addEventListener('mousedown', function (e) { if (e.target === ov) closeModal(); });
  window.GS_MODAL = { open: openModal, close: closeModal, isOpen: function () { return ov.classList.contains('on'); } };

  /* ---------- просмотр файлов (фото, видео, аудио, PDF) ---------- */
  var IMG = ['jpg', 'jpeg', 'png', 'gif', 'webp', 'bmp', 'svg', 'avif'], FRAME = ['pdf', 'htm', 'html'], PVX = ['txt', 'log', 'csv', 'tsv', 'json', 'xml', 'md', 'markdown', 'kml', 'kmz', 'gpx', 'doc', 'docx', 'rtf'];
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
        node.className = 'pv pk';
        var tot = d.n || d.p.length;
        node.appendChild(el('div', 'k', 'Объектов · ' + tot + (d.l ? ' (линий и треков: ' + d.l + ')' : '')));
        if (tot > d.p.length) node.appendChild(el('div', 'mu sm', 'Показаны первые ' + d.p.length + '. Все объекты видны на карте «Места».'));
        if (d.e) node.appendChild(el('div', 'mu sm', d.e));
        if (!d.p.length) {
          node.appendChild(el('div', 'mu', 'В файле не найдено точек, треков и маршрутов.'));
          if (d.t) node.appendChild(el('pre', 'raw', d.t));
        }
        d.p.forEach(function (p, i) {   // каждая точка ведёт на карту «Места»: видны все точки файла, выбранная открыта
          var b = el('a', 'pm pml'); b.href = base + 'places.html?kml=' + encodeURIComponent(path) + '&k=' + i;
          b.appendChild(el('div', 'nm', p[0] || 'Без названия'));
          b.appendChild(el('div', 'mu sm', (p[3] ? p[3] + ' · ' : '') + p[1] + ', ' + p[2] + (p[5] && p[5].length > 1 ? ' · линия, точек: ' + p[5].length : '')));
          if (p[4]) b.appendChild(el('div', 'pd2', p[4]));
          node.appendChild(b);
        });
      } else node.textContent = d.t;
    });
  }
  /* ---------- PDF: свой просмотр на PDF.js (assets/pdfjs, скачивает get_assets.py): без боковой панели, правки и печати ---------- */
  var PDFJS = null, pdfWait = [];
  var CDN = 'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/';
  function loadPdfJs(cb) {
    if (PDFJS !== null) return cb(PDFJS || null);
    pdfWait.push(cb); if (pdfWait.length > 1) return;
    function done(l) { PDFJS = l || false; var w = pdfWait; pdfWait = []; w.forEach(function (f) { f(l || null); }); }
    function get(dir, ok, fail) {
      var s = document.createElement('script'); s.src = dir + 'pdf.min.js';
      s.onload = function () { var l = window.pdfjsLib; if (l) { l.GlobalWorkerOptions.workerSrc = dir + 'pdf.worker.min.js'; ok(l); } else fail(); };
      s.onerror = function () { if (s.parentNode) s.parentNode.removeChild(s); fail(); }; document.head.appendChild(s);
    }
    get(base + 'assets/pdfjs/', done, function () { get(CDN, done, function () { done(null); }); });   // сначала своя копия, затем интернет
  }
  function pdfBytes(it, cb) {   // PDF в виде данных: при открытии с диска (file://) браузер не даёт читать файл напрямую, тогда берём копию из data/pdf
    if (!it.pdfd) return cb(null);
    var s = document.createElement('script'); s.src = base + it.pdfd;
    s.onload = function () {
      var t = (window.GS_PDFD || {})[it.path || it.name], r = null;
      try { var bin = atob(t), u = new Uint8Array(bin.length); for (var i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i); r = u; } catch (e) {}
      delete (window.GS_PDFD || {})[it.path || it.name]; cb(r);
    };
    s.onerror = function () { cb(null); }; document.head.appendChild(s);
  }
  function pdfView(it) {
    var box = el('div', 'pdf'), bar = el('div', 'pbar'), pgs = el('div', 'pgs');
    var pn = el('input', 'in yr'), tot = el('span', 'mu sm', ''), q = el('input', 'in yr q'), qc = el('span', 'mu sm', '');
    var qp = el('button', 'ib', '‹'), qn = el('button', 'ib', '›');
    pn.inputMode = 'numeric'; pn.setAttribute('aria-label', 'Номер страницы'); pn.title = 'Номер страницы'; pn.value = '1';
    q.type = 'search'; q.placeholder = 'Поиск в документе'; q.autocomplete = 'off'; q.setAttribute('aria-label', 'Поиск в документе');
    qp.setAttribute('aria-label', 'Предыдущее совпадение'); qn.setAttribute('aria-label', 'Следующее совпадение');
    bar.appendChild(pn); bar.appendChild(tot);
    var sp = el('span', 'gr'); bar.appendChild(sp); bar.appendChild(q); bar.appendChild(qp); bar.appendChild(qn); bar.appendChild(qc);
    box.appendChild(bar); box.appendChild(pgs);
    var lib = null, doc = null, P = [], T = null, hits = [], cur = -1, io = null;
    function native() {
      box.textContent = '';   // запасной вариант: родной просмотр браузера без панели, боковой панели и правки (его цвета тема сайта изменить не может)
      box.appendChild(el('div', 'pbar mu sm', 'Свой просмотр с поиском недоступен. Поиск по документу: Ctrl+F'));
      var f = el('iframe'); f.src = it.url + '#toolbar=0&navpanes=0&pagemode=none&view=FitH'; f.title = it.name;
      f.style.colorScheme = getComputedStyle(document.body).colorScheme; box.appendChild(f);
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
    function fitScale(b) {   // страница целиком по высоте окна (без полосы прокрутки у одностраничного документа), но не шире окна
      return Math.max(0.2, Math.min((pgs.clientWidth - 32) / b.width, Math.floor(pgs.clientHeight - 26) / b.height));
    }
    function draw(n) {
      var pg = P[n]; if (pg.done) return; pg.done = true;
      doc.getPage(n + 1).then(function (page) {
        var b = page.getViewport({ scale: 1 }), vp = page.getViewport({ scale: fitScale(b) }), r = window.devicePixelRatio || 1, c = pg.canvas;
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
    function open(d) {
      doc = d; tot.textContent = '/ ' + d.numPages;
      return d.getPage(1).then(function (p1) {
        var b = p1.getViewport({ scale: 1 }), sc = fitScale(b), w = b.width * sc, h = b.height * sc;
        io = window.IntersectionObserver ? new IntersectionObserver(function (es) { es.forEach(function (e) { if (e.isIntersecting) draw(+e.target.getAttribute('data-n')); }); }, { root: pgs, rootMargin: '700px 0px' }) : null;
        for (var n = 0; n < d.numPages; n++) {
          var div = el('div', 'pgw'), c = el('canvas'); div.style.width = w + 'px'; div.style.height = h + 'px'; div.setAttribute('data-n', n); div.appendChild(c); pgs.appendChild(div);
          P.push({ div: div, canvas: c, done: false, vp: null }); if (io) io.observe(div);
        }
        if (!io) draw(0);
      });
    }
    loadPdfJs(function (l) {
      if (!l) return native(); lib = l;
      l.getDocument(it.url).promise.then(open).catch(function () {
        pdfBytes(it, function (u) {
          if (!u) return native();
          l.getDocument({ data: u }).promise.then(open).catch(native);
        });
      });
    });
    return box;
  }
  function openViewer(list, i) {
    viewer = { list: list, i: i };
    var it = list[i], wrap = el('div', 'mv'), view = el('div', 'mv-view'), side = el('div', 'mv-side');
    var ext = (it.url.split('?')[0].split('#')[0].split('.').pop() || '').toLowerCase(), node;
    var faces = it.faces || [], fw = null;
    var okf = it.type === 'video' || it.type === 'audio' || (it.type === 'photo' && IMG.indexOf(ext) > -1) || ext === 'pdf' || FRAME.indexOf(ext) > -1 || (PVX.indexOf(ext) > -1 && it.path);
    if (!okf && !ov.classList.contains('on')) { viewer = null; toast('Формат .' + (ext || '?') + ' браузер не показывает. Скачайте файл и откройте его программой на устройстве.'); return; }
    if (it.type === 'photo' && IMG.indexOf(ext) > -1) {
      node = el('img'); node.src = it.url; node.alt = it.name;
      fw = el('div', 'fw'); fw.appendChild(node);
      faces.forEach(function (f) {        // рамки лиц из меток XMP: подтверждённые сплошные, предположения пунктиром
        var b = el(f[5] ? 'a' : 'div', 'ff' + (f[6] === 'подтверждено' ? '' : ' sug')), lb = el('span', 'fl', f[0]);
        b.style.left = (f[1] * 100) + '%'; b.style.top = (f[2] * 100) + '%'; b.style.width = (f[3] * 100) + '%'; b.style.height = (f[4] * 100) + '%';
        if (f[5]) b.href = base + f[5];
        b.appendChild(lb); fw.appendChild(b);
      });
      node = fw;
    }
    else if (it.type === 'video') { node = el('video'); node.src = it.url; node.controls = true; node.autoplay = true; }
    else if (it.type === 'audio') { node = el('audio'); node.src = it.url; node.controls = true; node.autoplay = true; }
    else if (PVX.indexOf(ext) > -1 && it.path) { view.classList.add('tx'); node = el('div', 'pv'); fillPV(node, it.path); }
    else if (ext === 'pdf') { view.classList.add('pdfm'); node = pdfView(it); }
    else if (FRAME.indexOf(ext) > -1) { view.classList.add('frm'); node = el('iframe'); node.src = it.url; node.title = it.name; }
    else { node = el('div', 'mu nf', 'Этот формат браузер не показывает. Откройте файл программой на компьютере.'); }
    view.appendChild(node);
    side.appendChild(el('div', 'k', 'Файл'));
    side.appendChild(el('h2', 'mv-t', it.name));
    side.appendChild(el('div', 'mu sm', [it.size, it.group].filter(Boolean).join(' · ')));
    if (it.gps) {
      var gp = el('a', 'ls'), gx = it.gps.split(',');
      gp.href = base + 'places.html?pt=' + gx[0] + ',' + gx[1] + '&n=' + encodeURIComponent(it.name) + '&f=' + encodeURIComponent(it.path || it.name);   // карта внутри сайта, не внешний сайт
      gp.appendChild(el('div', 'gr', 'GPS: ' + gx[0] + ', ' + gx[1] + ' · показать на карте')); side.appendChild(gp);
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
    var bar = el('div', 'mv-bar');
    if (list.length > 1) {
      var go = function (d) { return function () { openViewer(list, (i + list.length + d) % list.length); }; };
      var mk = function (cls, txt, lab, d) { var b = el('button', cls, txt); b.setAttribute('aria-label', lab); b.onclick = go(d); return b; };
      bar.appendChild(mk('ib', '‹', 'Назад', -1)); bar.appendChild(open); bar.appendChild(mk('ib', '›', 'Вперёд', 1));
      bar.appendChild(el('span', 'mu sm mv-cnt', (i + 1) + ' из ' + list.length));
      if ((it.type === 'photo' && IMG.indexOf(ext) > -1) || it.type === 'video') { view.appendChild(mk('mv-nav l', '‹', 'Назад', -1)); view.appendChild(mk('mv-nav r', '›', 'Вперёд', 1)); }   // у фото и видео стрелки ещё и поверх изображения
      bar.classList.add('three');
    } else bar.appendChild(open);
    side.appendChild(bar); wrap.appendChild(view); wrap.appendChild(side);
    var isDoc = !((it.type === 'photo' && IMG.indexOf(ext) > -1) || it.type === 'video' || it.type === 'audio');
    openModal(wrap, 'wide' + (isDoc ? ' doc' : ''), function () { viewer = null; });
  }
  document.addEventListener('click', function (e) {
    var a = e.target.closest ? e.target.closest('a[data-m]') : null;
    if (!a || e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey) return;
    e.preventDefault();
    var g = a.getAttribute('data-g'), all = document.querySelectorAll('a[data-m][data-g="' + g + '"]'), list = [], idx = 0;
    if (a.hasAttribute('data-nm')) {      // имя файла под миниатюрой: открывает ту же карточку, что и миниатюра
      Array.prototype.some.call(all, function (n) { if (!n.hasAttribute('data-nm') && n.getAttribute('data-p') === a.getAttribute('data-p')) { a = n; return true; } return false; });
    }
    Array.prototype.forEach.call(all, function (n) {
      if (n !== a && (n.offsetParent === null || n.hasAttribute('data-nm'))) return;
      if (n === a) idx = list.length;
      var p = []; try { p = JSON.parse(n.getAttribute('data-people') || '[]'); } catch (x) {}
      var fc = []; try { fc = JSON.parse(n.getAttribute('data-faces') || '[]'); } catch (x) {}
      list.push({ pdfd: n.getAttribute('data-pdf') || '', url: n.href, name: n.getAttribute('data-n'), type: n.getAttribute('data-t'), size: n.getAttribute('data-s'), gps: n.getAttribute('data-gps') || '', path: n.getAttribute('data-p') || '', map: n.getAttribute('data-map') || '', ext: n.getAttribute('data-ext') || '', people: p, faces: fc });
    });
    openViewer(list, idx);
  });


  /* ---------- персоналии и родство в текстах документов: окно при наведении ---------- */
  (function () {
    var pop = null, cur = null, tmo = 0, swt = 0;
    var TT = { x: 'Точное совпадение с родословной', g: 'Предположение', a: 'Неоднозначно: возможные люди', k: 'По родословной (предположение)' };
    function hide() { clearTimeout(tmo); clearTimeout(swt); if (pop && pop.parentNode) pop.parentNode.removeChild(pop); pop = null; cur = null; }
    function later() { clearTimeout(tmo); tmo = setTimeout(function () { if (pop && pop.contains(document.activeElement) && /input|button/i.test(document.activeElement.tagName)) return; hide(); }, 300); }
    function row(m) {
      var a = el('a', 'ls'); a.href = base + 'people/' + m[0] + '.html';
      if (m[5]) {      // одна найденная персона: её фото того же размера, что в разделе «Люди на фото»
        var f = el('span', 'fth fc mpv'), u = 'url("' + base + m[5][1] + '")';
        f.style.backgroundImage = u;
        if (m[5][0] === 'c') { f.style.backgroundSize = m[5][2] + '% auto'; f.style.backgroundPosition = m[5][3] + '% ' + m[5][4] + '%'; }
        else { f.style.backgroundSize = 'cover'; f.style.backgroundPosition = 'center 22%'; }
        a.appendChild(f);
      }
      var g = el('div', 'gr'); g.appendChild(el('div', 'nm', m[1])); if (m[2]) g.appendChild(el('div', 'mu sm', m[2])); a.appendChild(g); return a;
    }
    function docPath() { return viewer && viewer.list && viewer.list[viewer.i] ? viewer.list[viewer.i].path : ''; }
    function unwrap(t) { var p = t.parentNode; if (!p) return; p.replaceChild(document.createTextNode(t.textContent), t); p.normalize(); }
    function refreshSpans() {   // страница «Люди в документах»: у удалённых сопоставлений нет подчёркивания
      var path = docPath(); if (!window.GS_DQ || !path) return;
      Array.prototype.forEach.call(document.querySelectorAll('.pnm,.pkn'), function (t) {
        if (!t._m0) { try { t._m0 = JSON.parse(t.getAttribute('data-m') || '[]'); } catch (e) { t._m0 = []; } }
        var k = t._m0.filter(function (x) { return window.GS_DQ.get(path, x[0]) !== 'rm'; });
        if (k.length !== (JSON.parse(t.getAttribute('data-m') || '[]')).length) t.setAttribute('data-m', JSON.stringify(k));
        t.classList.toggle('pno', !k.length);
        if (!k.length && cur === t) hide();
      });
    }
    if (window.MutationObserver) { var rq = 0; new MutationObserver(function () { clearTimeout(rq); rq = setTimeout(refreshSpans, 0); }).observe(document.body, { childList: true, subtree: true }); }
    function acts(x) {   // кнопки «Да» и «Удалить» и поле «Другой человек» для сопоставленной персоны
      var path = docPath(), w = el('div', 'mpa2'), lb = x[1] + (x[2] ? ' ' + x[2] : ''), bs = [];
      function paint() { bs.forEach(function (b) { b[1].classList.toggle('on', window.GS_DQ.get(path, x[0]) === b[0]); }); }
      [['ok', 'Да'], ['rm', 'Удалить']].forEach(function (z) {
        var b = el('button', 'ch', z[1]); b.type = 'button'; bs.push([z[0], b]);
        b.addEventListener('click', function (e) {
          e.preventDefault(); e.stopPropagation();
          var now = window.GS_DQ.get(path, x[0]); window.GS_DQ.set(path, x[0], now === z[0] ? '' : z[0], lb); paint();
          if (z[0] === 'rm' || now === 'rm') { var t0 = cur; refreshSpans(); if (t0 && !t0.classList.contains('pno')) { hide(); show(t0, null); } }
        });
        w.appendChild(b);
      });
      var inp = el('input', 'in'); inp.setAttribute('list', 'dq-l'); inp.placeholder = 'Другой человек'; inp.setAttribute('autocomplete', 'off'); inp.setAttribute('aria-label', 'Другой человек');
      function go() { if (window.GS_DQ.other(path, x[0], inp.value)) { inp.value = ''; paint(); } }
      inp.addEventListener('change', go); inp.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); go(); } });
      w.appendChild(inp); paint(); return w;
    }
    function rectFor(t, ev) {   // строка, на которой стоит указатель (метка может занимать несколько строк)
      var rs = t.getClientRects(), i, q;
      if (ev && ev.clientX != null && rs.length > 1) for (i = 0; i < rs.length; i++) { q = rs[i]; if (ev.clientX >= q.left && ev.clientX <= q.right && ev.clientY >= q.top && ev.clientY <= q.bottom) return q; }
      return t.getBoundingClientRect();
    }
    function want(t, ev) {   // пока окно открыто, соседняя метка на пути к окну его не перехватывает: переключение с задержкой
      clearTimeout(tmo); clearTimeout(swt);
      if (cur === t) return;
      if (pop && cur) { swt = setTimeout(function () { swt = 0; if (t.matches && !t.matches(':hover') && document.activeElement !== t) return; show(t, ev); }, 380); return; }
      show(t, ev);
    }
    function show(t, ev) {
      if (t.classList.contains('pno')) return;
      if (cur === t) { clearTimeout(tmo); return; }
      hide(); var m = []; try { m = JSON.parse(t.getAttribute('data-m') || '[]'); } catch (e) {}
      var kin = t.hasAttribute('data-k'), st = kin ? 'k' : (t.className.match(/\bp(x|g|a)\b/) || [0, 'a'])[1];
      pop = el('div', 'mpop'); cur = t;
      if (kin || !(window.GS_DQ && docPath())) pop.appendChild(el('div', 'k', kin ? 'Родство: ' + t.getAttribute('data-k') : TT[st]));
      if (kin) {
        if (!m.length) pop.appendChild(el('div', 'mu sm', t.getAttribute('data-a') ? 'В родословной не определено (от: ' + t.getAttribute('data-a') + ')' : 'К документу не привязан человек, от которого можно определить родство.'));
        else {
          var last = null; m.forEach(function (x) { if (x[4] !== last) { last = x[4]; pop.appendChild(el('div', 'mu sm mpa', 'у ' + x[4] + ':')); } pop.appendChild(row(x)); if (window.GS_DQ && docPath()) pop.appendChild(acts(x)); });
          pop.appendChild(el('div', 'mu sm mpn', TT.k));
        }
      } else {
        m.forEach(function (x) { pop.appendChild(row(x)); if (window.GS_DQ && docPath()) pop.appendChild(acts(x)); });
        if (!m.length) pop.appendChild(el('div', 'mu sm', 'Человек не найден.'));
        if (st === 'a' && !t.textContent.match(/\s/) && !(window.GS_DQ && docPath())) pop.appendChild(el('div', 'mu sm mpn', 'В тексте названа только фамилия.'));
      }
      pop.addEventListener('mouseenter', function () { clearTimeout(tmo); clearTimeout(swt); }); pop.addEventListener('mouseleave', later);
      document.body.appendChild(pop);
      var r = rectFor(t, ev), w = pop.offsetWidth, h = pop.offsetHeight;
      var x = Math.max(8, Math.min(window.innerWidth - w - 8, r.left)), y = r.bottom + 2;
      if (y + h > window.innerHeight - 8) y = Math.max(8, r.top - h - 2);
      pop.style.left = x + 'px'; pop.style.top = y + 'px';
    }
    function tgt(e) { return e.target && e.target.closest ? e.target.closest('.pnm,.pkn') : null; }
    document.addEventListener('mouseover', function (e) { var t = tgt(e); if (t) want(t, e); });
    document.addEventListener('mouseout', function (e) { if (tgt(e)) { clearTimeout(swt); later(); } });
    document.addEventListener('focusin', function (e) { var t = tgt(e); if (t) { clearTimeout(swt); hide(); show(t, null); } });
    document.addEventListener('focusout', function (e) { if (tgt(e)) later(); });
    document.addEventListener('click', function (e) { var t = tgt(e); if (t) { if (cur === t && e.pointerType === 'mouse') return; clearTimeout(swt); hide(); show(t, e); } else if (pop && !pop.contains(e.target)) hide(); });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') hide(); });
  })();

  /* ---------- поиск: окно с фильтрами ---------- */
  var qb = document.getElementById('qb');
  function openSearch() {
    var D = window.SEARCH; if (!D) return false;
    var f = { q: '', scope: 'all', sex: '', from: '', to: '', photo: false, mt: '', link: '', col: '', yf: '', yt: '', sort: '', lim: 40 };
    var box = el('div', 'sbox'), inp = el('input', 'in sq'), scopes = el('div', 'chips'), flt = el('div', 'flt'), res = el('div', 'sres');
    inp.type = 'search'; inp.placeholder = 'Имя, фамилия, место, файл'; inp.autocomplete = 'off'; inp.setAttribute('aria-label', 'Поиск');
    box.appendChild(inp); box.appendChild(scopes); box.appendChild(flt); box.appendChild(res);
    var SC = [['all', 'Всё'], ['people', 'Люди'], ['places', 'Места'], ['sources', 'Источники'], ['media', 'Файлы']];
    function chip(parent, label, on, fn) { var c = el('button', 'ch' + (on ? ' on' : ''), label); c.onclick = fn; parent.appendChild(c); return c; }
    function grp(title, cls) { if (title) flt.appendChild(el('div', 'k fh', title)); var g = el('div', 'fg ' + (cls || '')); flt.appendChild(g); return g; }
    function filters() {
      scopes.textContent = ''; flt.textContent = ''; scopes.className = 'chips fg';
      SC.forEach(function (s) { chip(scopes, s[0] === 'all' ? s[1] : s[1] + ' ' + ((D[s[0]] || []).length), f.scope === s[0], function () { f.scope = s[0]; filters(); run(); }); });
      if (f.scope === 'all' || f.scope === 'people') {
        var g = grp('Пол', 'g3');
        [['', 'любой'], ['m', 'мужской'], ['f', 'женский']].forEach(function (s) { chip(g, s[1], f.sex === s[0], function () { f.sex = s[0]; filters(); run(); }); });
        var y = grp('Рождение', 'g2 yrs');
        var a = el('input', 'in yr'), b = el('input', 'in yr'); a.placeholder = 'от'; b.placeholder = 'до'; a.value = f.from; b.value = f.to; a.inputMode = b.inputMode = 'numeric';
        a.setAttribute('aria-label', 'Год рождения от'); b.setAttribute('aria-label', 'Год рождения до');
        a.oninput = function () { f.from = a.value; run(); }; b.oninput = function () { f.to = b.value; run(); };
        y.appendChild(a); y.appendChild(b);
        var ph = grp('Фото', 'g2');
        [[false, 'любые'], [true, 'только с фото']].forEach(function (s) { chip(ph, s[1], f.photo === s[0], function () { f.photo = s[0]; filters(); run(); }); });
      }
      if (f.scope === 'media') {
        var h = grp('Тип', 'g3');
        [['', 'все'], ['photo', 'фото'], ['video', 'видео'], ['audio', 'аудио'], ['doc', 'документы']].forEach(function (s) { chip(h, s[1], f.mt === s[0], function () { f.mt = s[0]; f.lim = 40; filters(); run(); }); });
        var lk = grp('Привязка к людям', 'g2');
        [['', 'любые'], ['yes', 'привязаны'], ['no', 'без привязки'], ['faces', 'неопознанные лица']].forEach(function (s) { chip(lk, s[1], f.link === s[0], function () { f.link = s[0]; f.lim = 40; filters(); run(); }); });
        var cols = {}, yrs = false; D.media.forEach(function (x) { cols[x[3] || '\u0001'] = 1; if (x[9]) yrs = true; });
        var cn = Object.keys(cols).sort(function (a, b) { return a.toLowerCase() < b.toLowerCase() ? -1 : 1; });
        if (cn.length > 1) {
          flt.appendChild(el('div', 'k fh', 'Коллекция'));
          var sl = el('select', 'in sl'); sl.setAttribute('aria-label', 'Коллекция');
          [['', 'все коллекции']].concat(cn.map(function (c) { return [c, c === '\u0001' ? '(корень папки media)' : c]; })).forEach(function (o) { var op = el('option', '', o[1]); op.value = o[0]; if (f.col === o[0]) op.selected = true; sl.appendChild(op); });
          sl.onchange = function () { f.col = sl.value; f.lim = 40; run(); }; flt.appendChild(sl);
        }
        if (yrs) {
          var yy = grp('Год съёмки', 'g2 yrs'), ya = el('input', 'in yr'), yb = el('input', 'in yr'); ya.placeholder = 'от'; yb.placeholder = 'до'; ya.value = f.yf; yb.value = f.yt; ya.inputMode = yb.inputMode = 'numeric';
          ya.setAttribute('aria-label', 'Год съёмки от'); yb.setAttribute('aria-label', 'Год съёмки до');
          ya.oninput = function () { f.yf = ya.value; f.lim = 40; run(); }; yb.oninput = function () { f.yt = yb.value; f.lim = 40; run(); }; yy.appendChild(ya); yy.appendChild(yb);
        }
        var so = grp('Порядок', 'g3');
        [['', 'по названию'], ['year', 'по году'], ['size', 'по размеру']].forEach(function (s) { chip(so, s[1], f.sort === s[0], function () { f.sort = s[0]; filters(); run(); }); });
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
      var any = f.q.trim() || f.sex || f.from || f.to || f.photo || f.mt || (f.scope === 'media' && (f.link || f.col || f.yf || f.yt));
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
        var Mx = D.media.filter(function (x) {
          if (f.q.trim() && !match(x[0] + ' ' + x[3] + ' ' + (x[4] || '') + ' ' + (x[7] || ''))) return false;
          if (f.mt && x[2] !== f.mt) return false;
          if (f.scope === 'media') {
            if (f.link === 'yes' && !x[11]) return false;
            if (f.link === 'no' && x[11]) return false;
            if (f.link === 'faces' && !x[8]) return false;
            if (f.col && (x[3] || '\u0001') !== f.col) return false;
            if (f.yf && !(x[9] >= +f.yf)) return false;
            if (f.yt && !(x[9] && x[9] <= +f.yt)) return false;
          }
          return true;
        });
        if (f.sort === 'year') Mx.sort(function (a, b) { return (b[9] || 0) - (a[9] || 0); });
        else if (f.sort === 'size') Mx.sort(function (a, b) { return (b[10] || 0) - (a[10] || 0); });
        var lim = f.scope === 'media' ? f.lim : LIM;
        if (Mx.length) {
          head('Файлы · ' + Mx.length);
          Mx.slice(0, lim).forEach(function (x) {
            var it = [{ url: new URL(base + x[1], location.href).href, name: x[0], type: x[2], size: '', group: x[3], people: [], path: x[5] || '', pdfd: x[6] || '' }];
            res.appendChild(row(base + x[1], null, x[0], [x[3], x[7]].filter(Boolean).join(' · '), x[2], function () { openViewer(it, 0); })); shown++;
          });
          if (Mx.length > lim) { var mb = el('button', 'ch more', 'Показать ещё ' + Math.min(40, Mx.length - lim)); mb.onclick = function () { f.lim += 40; run(); }; res.appendChild(mb); }
        }
      }
      if (!shown) res.appendChild(el('div', 'mu sm pad', 'Ничего не найдено.'));
    }
    inp.addEventListener('input', function () { f.q = inp.value; f.lim = 40; run(); });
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
  function place() {   // верх панели на уровне основного блока, правый край по его правому краю
    var mw = document.querySelector('.wrap'), fc = mw && mw.firstElementChild, mr = (fc || mw || hd).getBoundingClientRect(), hr = hd.getBoundingClientRect();
    var t = Math.max(8, mr.top); if (/sticky|fixed/.test(getComputedStyle(hd).position)) t = Math.max(t, hr.bottom + 8);
    st.style.top = t + 'px'; st.style.maxHeight = 'calc(100dvh - ' + (t + 16) + 'px)';
    st.style.right = window.innerWidth > 900 ? Math.max(8, window.innerWidth - mr.right) + 'px' : '';
  }
  sb.addEventListener('click', function () { var v = !st.classList.contains('on'); if (v) place(); st.classList.toggle('on', v); sb.classList.toggle('on', v); });
  st.addEventListener('click', function (e) {
    var b = e.target.closest('[data-k]'); if (!b) return;
    var kk = b.getAttribute('data-k'), vv = b.getAttribute('data-v');
    if (kk === 'theme' && (vv === 'graphite') !== (curTheme() === 'graphite')) S.map = { tile: '', off: false, th: vv === 'graphite' ? 'd' : 'l' };   // светлая <-> тёмная: слой карты снова по config.ini
    S[kk] = vv; save(); apply(); render(); mark();
  });
  function resync() { var n = load(); if (n.theme !== S.theme || n.font !== S.font || JSON.stringify(n.map || {}) !== JSON.stringify(S.map || {})) { S = n; apply(); render(); } }
  window.addEventListener('storage', function (e) { if (e.key === KEY) resync(); });
  window.addEventListener('pageshow', resync); window.addEventListener('focus', resync);
  document.addEventListener('visibilitychange', function () { if (!document.hidden) resync(); });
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
  var jp = document.querySelector('.jp'), hs = Array.prototype.filter.call(document.querySelectorAll('h2.gh'), function (h) { var g = h.nextElementSibling; return g && g.classList.contains('mg'); });
  if (!jp || !hs.length || hs.length !== document.querySelectorAll('h2.gh').length) return;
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
(function () {   // видео и аудио, которые браузер не смог воспроизвести: пояснение тостом
  document.addEventListener('error', function (e) {
    var t = e.target; if (!t || (t.tagName !== 'VIDEO' && t.tagName !== 'AUDIO')) return;
    if (window.GS_TOAST) window.GS_TOAST('Браузер не может воспроизвести этот файл. Скачайте его и откройте программой на устройстве.');
  }, true);
})();

(function () {   // «Отображать фото персон»: по умолчанию выключено, портреты людей скрыты, счётчики пересчитываются
  'use strict';
  var b = document.getElementById('ppt'), pn = document.getElementById('mpn'); if (!b || !pn) return;
  function upd() {
    var on = pn.classList.contains('pp-on'), k = on ? 'data-c1' : 'data-c0';
    Array.prototype.forEach.call(pn.querySelectorAll('[data-c0]'), function (e) {
      if (e.classList.contains('cg')) e.style.display = +e.getAttribute(k) ? '' : 'none'; else e.textContent = e.getAttribute(k);
    });
    Array.prototype.forEach.call(pn.querySelectorAll('h2.gh[data-g]'), function (h) {
      var v = h.querySelector('[data-c0]'); h.style.display = v && !+v.getAttribute(k) ? 'none' : '';
    });
    Array.prototype.forEach.call(pn.querySelectorAll('.jp a[data-g]'), function (a) {
      var v = a.querySelector('[data-c0]'); a.style.display = v && !+v.getAttribute(k) ? 'none' : '';
    });
    b.classList.toggle('on', on); b.setAttribute('aria-pressed', on ? 'true' : 'false');
  }
  b.addEventListener('click', function () { pn.classList.toggle('pp-on'); upd(); });
  upd();
})();

(function () {   // аудио в карточках: единая панель управления (кнопка, полоса, время) вместо родного плеера браузера, у которого на телефонах свой вид и высота
  'use strict';
  var P = '<svg viewBox="0 0 24 24" width="22" height="22" fill="currentColor"><path d="M8 5v14l11-7z"/></svg>', Z = '<svg viewBox="0 0 24 24" width="22" height="22" fill="currentColor"><path d="M7 5h4v14H7zM13 5h4v14h-4z"/></svg>';
  function fmt(t) { if (!isFinite(t) || t < 0) t = 0; var m = Math.floor(t / 60), s = Math.floor(t % 60); return m + ':' + (s < 10 ? '0' : '') + s; }
  function build(a) {
    if (a.getAttribute('data-ap')) return; a.setAttribute('data-ap', '1');
    var box = document.createElement('div'), b = document.createElement('button'), r = document.createElement('input'), t = document.createElement('span'), seek = false;
    box.className = 'ap'; b.type = 'button'; b.className = 'apb'; b.innerHTML = P; b.setAttribute('aria-label', 'Воспроизвести');
    r.type = 'range'; r.className = 'apr'; r.min = 0; r.max = 1000; r.value = 0; r.step = 1; r.setAttribute('aria-label', 'Позиция');
    t.className = 'apt mu sm'; t.textContent = '0:00';
    box.appendChild(b); box.appendChild(r); box.appendChild(t);
    a.removeAttribute('controls'); a.style.display = 'none'; a.parentNode.insertBefore(box, a);
    function paint() { var d = a.duration; r.value = d > 0 ? Math.round(a.currentTime / d * 1000) : 0; r.style.setProperty('--p', (r.value / 10) + '%'); t.textContent = fmt(a.currentTime) + (d > 0 ? ' / ' + fmt(d) : ''); }
    function state() { var p = !a.paused; b.innerHTML = p ? Z : P; b.setAttribute('aria-label', p ? 'Пауза' : 'Воспроизвести'); }
    b.addEventListener('click', function () {
      if (a.paused) {
        Array.prototype.forEach.call(document.querySelectorAll('audio,video'), function (x) { if (x !== a && !x.paused) x.pause(); });
        var pr = a.play(); if (pr && pr.catch) pr.catch(function () {});
      } else a.pause();
    });
    r.addEventListener('input', function () { seek = true; if (a.duration > 0) { a.currentTime = r.value / 1000 * a.duration; } r.style.setProperty('--p', (r.value / 10) + '%'); });
    r.addEventListener('change', function () { seek = false; });
    ['timeupdate', 'durationchange', 'loadedmetadata', 'ended'].forEach(function (n) { a.addEventListener(n, function () { if (!seek) paint(); }); });
    ['play', 'pause', 'ended'].forEach(function (n) { a.addEventListener(n, state); });
    a.addEventListener('error', function () { box.classList.add('bad'); });
    paint();
  }
  Array.prototype.forEach.call(document.querySelectorAll('.vc.au audio'), build);
})();

(function () {   // главная: блок «Случайные» показывает 8 случайных людей из заранее отобранных (с наибольшим числом фото и источников)
  'use strict';
  var box = document.getElementById('rnd'); if (!box) return;
  var rows = Array.prototype.slice.call(box.querySelectorAll('a.sp')); if (rows.length <= 8) return;
  for (var i = rows.length - 1; i > 0; i--) { var j = Math.floor(Math.random() * (i + 1)), t = rows[i]; rows[i] = rows[j]; rows[j] = t; }
  rows.forEach(function (r, k) { r.hidden = k >= 8; box.appendChild(r); });
})();

(function () {   // «Медиа»: папки сворачиваются по щелчку на названии, список папок с переходом и видимостью
  'use strict';
  var pn = document.getElementById('mpn'); if (!pn) return;
  var KEY = 'gensite.fold', hid = {};
  try { (JSON.parse(localStorage.getItem(KEY) || '[]') || []).forEach(function (n) { hid[n] = 1; }); } catch (e) {}
  function save() { try { localStorage.setItem(KEY, JSON.stringify(Object.keys(hid))); } catch (e) {} }
  function all() { return Array.prototype.slice.call(pn.querySelectorAll('.cg[data-col]')); }
  function shut(g, v) { g.classList.toggle('shut', v); var h = g.querySelector('.cgh'); if (h) h.setAttribute('aria-expanded', v ? 'false' : 'true'); }
  function paint() { all().forEach(function (g) { g.classList.toggle('hid', !!hid[g.getAttribute('data-col')]); }); }
  pn.addEventListener('click', function (e) { var h = e.target.closest ? e.target.closest('.cgh') : null; if (h) shut(h.parentNode, !h.parentNode.classList.contains('shut')); });
  pn.addEventListener('keydown', function (e) { if ((e.key === 'Enter' || e.key === ' ') && e.target.classList && e.target.classList.contains('cgh')) { e.preventDefault(); e.target.click(); } });
  paint();
  var fb = pn.querySelector('[data-fb]'); if (!fb || !window.GS_MODAL) return;
  fb.addEventListener('click', function () {
    var box = document.createElement('div'), names = [], cnt = {};
    all().forEach(function (g) {
      var n = g.getAttribute('data-col'), c = parseInt((g.querySelector('.cgh [data-c0]') || {}).textContent, 10) || 0;
      if (!(n in cnt)) { cnt[n] = 0; names.push(n); } cnt[n] += c;
    });
    names.sort(function (a, b) { return a.toLowerCase() < b.toLowerCase() ? -1 : 1; });
    var top = document.createElement('div'); top.className = 'fg g2';
    [['Развернуть все', false], ['Свернуть все', true]].forEach(function (s) { var b = document.createElement('button'); b.type = 'button'; b.className = 'ch'; b.textContent = s[0]; b.onclick = function () { all().forEach(function (g) { shut(g, s[1]); }); }; top.appendChild(b); });
    box.appendChild(top);
    names.forEach(function (n) {
      var row = document.createElement('div'), eye = document.createElement('button'), a = document.createElement('a'), c = document.createElement('span');
      row.className = 'ls frow'; eye.type = 'button'; eye.className = 'ib'; eye.setAttribute('aria-label', 'Показать или скрыть папку');
      function icon() { eye.innerHTML = hid[n] ? '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><path d="M3 3l18 18M10.6 6.2A9.7 9.7 0 0 1 12 6c5 0 8.5 4.2 9.5 6-.4.8-1.3 2.1-2.7 3.3M6.6 7.6C4.6 9 3.4 10.9 2.5 12c1 1.800 4.500 6 9.500 6 1.500 0 2.800-.4 4-.9"/></svg>' : '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><path d="M2.500 12C3.500 10.200 7 6 12 6s8.500 4.200 9.500 6c-1 1.800-4.500 6-9.500 6S3.500 13.800 2.500 12Z"/><circle cx="12" cy="12" r="3"/></svg>'; row.classList.toggle('off', !!hid[n]); }
      icon(); eye.onclick = function () { if (hid[n]) delete hid[n]; else hid[n] = 1; save(); paint(); icon(); };
      a.href = '#'; a.className = 'gr nm'; a.textContent = n;
      a.onclick = function (ev) {
        ev.preventDefault(); delete hid[n]; save(); paint(); window.GS_MODAL.close();
        var g = all().filter(function (x) { return x.getAttribute('data-col') === n; })[0]; if (g) { shut(g, false); g.scrollIntoView({ block: 'start' }); }
      };
      c.className = 'mu sm'; c.textContent = cnt[n];
      row.appendChild(eye); row.appendChild(a); row.appendChild(c); box.appendChild(row);
    });
    window.GS_MODAL.open(box, 'search folders');
  });
})();

(function () {   // «Предки и потомки»: на узком экране прокрутить так, чтобы был виден сам человек
  document.querySelectorAll('.pw3').forEach(function (w) {
    var b = w.querySelector('.rt0'); if (b && w.scrollWidth > w.clientWidth) w.scrollLeft += b.getBoundingClientRect().left - w.getBoundingClientRect().left - 12;
  });
})();

(function () {   // документы: фильтр по расширению файла
  'use strict';
  var bs = document.querySelectorAll('.dxf [data-dx]'), g = document.getElementById('dmg'); if (!bs.length || !g) return;
  Array.prototype.forEach.call(bs, function (b) {
    b.addEventListener('click', function () {
      var v = b.getAttribute('data-dx');
      Array.prototype.forEach.call(bs, function (x) { x.classList.toggle('on', x === b); });
      Array.prototype.forEach.call(g.querySelectorAll('.dc'), function (c) { c.hidden = !!v && c.getAttribute('data-dx') !== v; });
    });
  });
})();

(function () {   /* хронология: блок уходит в колонку, где по факту меньше содержимого */
  'use strict';
  var tlb = document.querySelector('.cols > div > .tlb'), cols = tlb && tlb.parentNode.parentNode, raf = 0;
  if (!tlb || !cols) return;
  function h(c, skip) {
    var v = c.getBoundingClientRect().height;
    if (skip && skip.parentNode === c) { var cs = getComputedStyle(skip); v -= skip.getBoundingClientRect().height + (parseFloat(cs.marginTop) || 0) + (parseFloat(cs.marginBottom) || 0); }
    return v;
  }
  function place() {
    raf = 0;
    if (getComputedStyle(cols).display !== 'grid' || getComputedStyle(tlb).display === 'none') return;
    var a = cols.children[0], b = cols.children[1]; if (!a || !b) return;
    var to = h(a, tlb) < h(b, tlb) ? a : b;
    if (tlb.parentNode !== to) to.appendChild(tlb);
  }
  function plan() { if (!raf) raf = window.requestAnimationFrame ? requestAnimationFrame(place) : setTimeout(place, 0); }
  plan(); window.addEventListener('load', plan); window.addEventListener('resize', plan);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(plan);
  if (window.ResizeObserver) { var ro = new ResizeObserver(plan); Array.prototype.forEach.call(cols.children, function (c) { ro.observe(c); }); }
})();

(function () {   /* хронология: переключатели «История и эпоха» и «Близкие» */
  'use strict';
  Array.prototype.forEach.call(document.querySelectorAll('.tlb'), function (b) {
    var tl = b.querySelector('.tl');
    Array.prototype.forEach.call(b.querySelectorAll('[data-tl]'), function (x) {
      x.addEventListener('click', function () { x.classList.toggle('on'); tl.classList.toggle('hide-' + x.getAttribute('data-tl'), !x.classList.contains('on')); });
    });
  });
})();
