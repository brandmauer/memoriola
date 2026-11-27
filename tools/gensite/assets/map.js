/* Карта мест. Собственная реализация на растровых тайлах, без библиотек.
   Данные: data/map.js (GS_MAP: слои, ключи, места; GS_OFFLINE). Список слоёв и ключи API задаются в project/config.ini
   (разделы [maps] и [keys]). Слой по умолчанию зависит от темы: map_light / map_dark. */
(function () {
  'use strict';
  var D = window.GS_MAP, box = document.getElementById('mapbox');
  if (!D || !box) return;
  var KEYS = D.keys || {}, DARK = { graphite: 1 };
  var TL = {};
  (D.layers || []).forEach(function (l) { TL[l[0]] = [l[1], l[2], l[3], l[4], l[5]]; });   // id: [название, URL, макс. масштаб, авторство, имя ключа]
  var TIDS = Object.keys(TL);
  if (!TIDS.length) return;
  var CATS = D.cats, PL = D.places, ST = { tile: '', off: false, hide: {}, colors: {} };
  try { var sv = JSON.parse(localStorage.getItem('gensite.map2') || '{}'); for (var k in sv) ST[k] = sv[k]; } catch (e) {}
  function themeTile() {   // слой по умолчанию: для тёмной темы один, для светлых другой
    var t = document.body.getAttribute('data-theme'), id = DARK[t] ? D.dark : D.light;
    return TL[id] ? id : TIDS[0];
  }
  function curTile() { return ST.tile && TL[ST.tile] ? ST.tile : themeTile(); }
  function noKey(T) { return !!(T[4] && !KEYS[T[4]]); }
  function tileUrl(T) {
    var u = T[1];
    if (T[4] && KEYS[T[4]]) return u.replace('{key}', encodeURIComponent(KEYS[T[4]]));
    return u.replace(/[?&][a-z_]+=\{key\}/, '');
  }
  var TH0 = document.body.getAttribute('data-theme');
  if (ST.th !== TH0) { ST.tile = ''; ST.off = false; ST.th = TH0; }   // тема сменилась: слой карты снова выбирается по теме
  for (var c in ST.colors) if (CATS[c]) CATS[c][1] = ST.colors[c];
  function save() { try { localStorage.setItem('gensite.map2', JSON.stringify(ST)); } catch (e) {} }
  function esc(s) { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'); }

  var mp = document.getElementById('mp'), attr = document.getElementById('attr');
  var KP = [], KN = '', KC = '#7C3AED', V = { z: 6, lat: 55, lon: 40, sel: null, ks: null }, note = '', fails = 0, loads = 0, TC = { k: '', m: {} };

  function wp(lat, lon, z) { var n = 256 * Math.pow(2, z), s = Math.sin(lat * Math.PI / 180); return [(lon + 180) / 360 * n, (0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)) * n]; }
  function iw(x, y, z) { var n = 256 * Math.pow(2, z); return [Math.atan(Math.sinh(Math.PI * (1 - 2 * y / n))) * 180 / Math.PI, x / n * 360 - 180]; }
  /* значок метки: location_pin.svg (viewBox 0 0 176 224), обрезан по контуру; остриё внизу по центру */
  var PD = 'M90 26C58.5 26 33 51.5 33 83c0 14.7 6.1 27.2 14.5 42.1l38 64.3c2 3.4 4.9 3.4 7 0l38-64.3C138.9 110.2 147 97.7 147 83c0-31.5-25.5-57-57-57Zm0 30.5A27 27 0 1 1 90 110.5a27 27 0 0 1 0-54Z';
  function pin(col, w) {
    w = w || 16;   // один размер везде: на карте, в списке мест и в «Категории и цвет меток»
    return '<svg viewBox="29 22 122 171" width="' + w + '" height="' + Math.round(w * 171 / 122) + '" style="overflow:visible;display:block"><path d="' + PD + '" fill-rule="evenodd" fill="' + col + '"/></svg>';
  }
  function icon(n) { return '<svg class="ic" viewBox="0 0 24 24"><use href="#i-' + n + '"/></svg>'; }

  /* контур офлайн-карты в мировых пикселях масштаба 3 */
  var LAND = '';
  (window.GS_OFFLINE && window.GS_OFFLINE.rings || []).forEach(function (ring) {
    LAND += 'M' + ring.map(function (p) { var q = wp(p[1], p[0], 3); return Math.round(q[0]) + ' ' + Math.round(q[1]); }).join('L') + 'Z';
  });

  function render() {
    var W = box.clientWidth, H = box.clientHeight; if (!W) return;
    var z = V.z, c = wp(V.lat, V.lon, z), x0 = c[0] - W / 2, y0 = c[1] - H / 2, h = '';
    mp.textContent = ''; mp.style.transform = '';
    var frag = document.createDocumentFragment();
    if (!ST.off) {
      var T = TL[curTile()], n = Math.pow(2, z), url = tileUrl(T), ck = curTile() + '/' + z;
      if (TC.k !== ck || Object.keys(TC.m).length > 600) TC = { k: ck, m: {} };
      for (var tx = Math.floor(x0 / 256); tx <= Math.floor((x0 + W) / 256); tx++) {
        for (var ty = Math.floor(y0 / 256); ty <= Math.floor((y0 + H) / 256); ty++) {
          if (ty < 0 || ty >= n) continue;
          var X = ((tx % n) + n) % n, tk = tx + '/' + ty, im = TC.m[tk];
          if (!im) {
            im = TC.m[tk] = new Image();
            im.draggable = false; im.alt = '';
            im.onload = function () { loads++; };
            im.onerror = function () { fails++; if (fails >= 4 && !loads && !ST.off) { ST.off = true; note = 'Нет доступа к онлайн-карте, показан офлайн-режим. '; fails = 0; ui(); render(); } };
            im.src = url.replace('{z}', z).replace('{x}', X).replace('{y}', ty);
          }
          im.style.left = Math.round(tx * 256 - x0) + 'px'; im.style.top = Math.round(ty * 256 - y0) + 'px';
          frag.appendChild(im);
        }
      }
      attr.textContent = note + T[3];
    } else {
      var k = Math.pow(2, z - 3), s = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      s.setAttribute('class', 'land'); s.setAttribute('viewBox', '0 0 2048 2048');
      s.style.cssText = 'position:absolute;left:' + (-x0) + 'px;top:' + (-y0) + 'px;width:' + (2048 * k) + 'px;height:' + (2048 * k) + 'px';
      var pa = document.createElementNS('http://www.w3.org/2000/svg', 'path'); pa.setAttribute('d', LAND); pa.setAttribute('fill-rule', 'evenodd'); s.appendChild(pa);
      frag.appendChild(s);
      attr.textContent = note + (D.placeholder ? 'Офлайн-режим: демонстрационный контур. Положите свою карту в project/offline_map.geojson' : 'Офлайн-карта');
    }
    mp.appendChild(frag);
    var m = '';
    var ln = '';   // линии треков, маршрутов и контуров из KML/GPX
    KP.forEach(function (k) {
      if (!k.line || k.line.length < 2) return;
      ln += '<path d="M' + k.line.map(function (r) { var q = wp(r[0], r[1], z); return Math.round(q[0] - x0) + ' ' + Math.round(q[1] - y0); }).join('L') + '"/>';
    });
    if (ln) m += '<svg class="kl" width="' + W + '" height="' + H + '" style="stroke:' + KC + '">' + ln + '</svg>';
    PL.forEach(function (p, i) {
      if (ST.hide[p.cat]) return;
      var q = wp(p.lat, p.lon, z);
      m += '<div class="mk' + (V.sel === i ? ' sel' : '') + '" data-i="' + i + '" style="left:' + (q[0] - x0) + 'px;top:' + (q[1] - y0) + 'px">' + pin(CATS[p.cat][1]) + '</div>';
    });
    KP.forEach(function (k, i) {
      var q = wp(k.lat, k.lon, z);
      m += '<div class="mk kp' + (V.ks === i ? ' sel' : '') + '" data-k="' + i + '" title="' + esc(k.name) + '" style="left:' + (q[0] - x0) + 'px;top:' + (q[1] - y0) + 'px">' + pin(KC) + '</div>';
    });
    if (V.ks != null && KP[V.ks]) {
      var kk = KP[V.ks], kq = wp(kk.lat, kk.lon, z);
      m += '<div class="pop" style="left:' + (kq[0] - x0) + 'px;top:' + (kq[1] - y0) + 'px"><b>' + esc(kk.name || 'Без названия') + '</b><div class="sm mu" style="margin:4px 0">' + esc((kk.folder ? kk.folder + ' · ' : '') + kk.lat + ', ' + kk.lon) + '</div>' +
           (kk.desc ? '<div class="sm" style="white-space:pre-wrap">' + esc(kk.desc) + '</div>' : '') + '<div class="sm mu" style="margin-top:4px">Файл: ' + esc(KN) + '</div></div>';
    }
    if (V.sel != null) {
      var p = PL[V.sel], q = wp(p.lat, p.lon, z), lines = '';
      Object.keys(CATS).forEach(function (k) { if (p.n[k]) lines += '<span style="display:inline-flex;align-items:center;gap:4px;margin-right:10px"><i style="width:9px;height:9px;border-radius:2px;background:' + CATS[k][1] + '"></i>' + esc(CATS[k][0]) + ' ' + p.n[k] + '</span>'; });
      var ppl = p.people.slice(0, 8).map(function (x) { return '<a href="people/' + esc(x[0]) + '.html" style="display:block">' + esc(x[1]) + ' <span class="mu sm">' + esc(x[2]) + '</span></a>'; }).join('');
      m += '<div class="pop" style="left:' + (q[0] - x0) + 'px;top:' + (q[1] - y0) + 'px"><b>' + esc(p.name) + '</b><div class="sm" style="margin:4px 0">' + lines + '</div>' + ppl +
           '<a class="sm" href="places/' + esc(p.id) + '.html" style="color:var(--ac)">Открыть место →</a></div>';
    }
    mp.insertAdjacentHTML('beforeend', m);
  }
  function fit(onlyK) {
    var P = PL.filter(function (p) { return !ST.hide[p.cat]; }); if (!P.length) P = PL;
    var KL = []; KP.forEach(function (k) { (k.line || []).forEach(function (r) { KL.push({ lat: r[0], lon: r[1] }); }); });
    P = onlyK === true ? KP.concat(KL) : P.concat(KP, KL); if (!P.length) return;
    var la = P.map(function (p) { return p.lat; }), lo = P.map(function (p) { return p.lon; });
    var a = Math.min.apply(0, la), b = Math.max.apply(0, la), c = Math.min.apply(0, lo), d = Math.max.apply(0, lo);
    V.lat = (a + b) / 2; V.lon = (c + d) / 2;
    var pw = box.clientWidth > 900 && !document.getElementById('mpanel').classList.contains('off') ? 340 : 0, W = (box.clientWidth - pw) * 0.8, H = box.clientHeight * 0.75, mx = ST.off ? 7 : TL[curTile()][2];
    for (var z = Math.min(mx, 12); z > 2; z--) { var p1 = wp(b, c, z), p2 = wp(a, d, z); if (Math.abs(p2[0] - p1[0]) <= W && Math.abs(p2[1] - p1[1]) <= H) break; }
    V.z = Math.max(ST.off ? 2 : 3, z);
    if (pw) { var cc = wp(V.lat, V.lon, V.z), sh = iw(cc[0] + pw / 2, cc[1], V.z); V.lon = sh[1]; }   // сдвиг: метки остаются слева от панели
  }
  function zoom(d) {
    if (d === 'fit') { fit(); } else { var mx = ST.off ? 7 : TL[curTile()][2], mn = ST.off ? 2 : 3; V.z = Math.max(mn, Math.min(mx, V.z + d)); }
    render();
  }
  function short(n) {   // на телефоне подписи слоёв короче, чтобы три кнопки помещались в строке
    if (!mob()) return n;
    n = String(n).replace(/\s*\([^)]*\)/g, '').replace(/^CARTO/i, 'Carto').trim();
    if (n.length <= 11) return n;
    var w = n.split(/\s+/); return w.length > 1 ? w[0] + ' ' + w.slice(1).join(' ').slice(0, 5) + '.' : n.slice(0, 10) + '.';
  }
  function ui() {
    var l = document.getElementById('lyr');
    l.innerHTML = TIDS.map(function (k) { return '<button class="ch' + (!ST.off && curTile() === k ? ' on' : '') + '" data-l="' + k + '" title="' + esc(TL[k][0]) + '">' + esc(short(TL[k][0])) + '</button>'; }).join('') +
      '<button class="ch' + (ST.off ? ' on' : '') + '" data-l="off">Офлайн</button>' +
      ((!ST.off && noKey(TL[curTile()])) ? '<div class="sm mu nt">Для этого слоя нужен ключ API: впишите «' + esc(TL[curTile()][4]) + '» в раздел [keys] файла project/config.ini.</div>' : '');
    document.getElementById('lg').innerHTML = Object.keys(CATS).map(function (k) {
      var n = PL.filter(function (p) { return p.cat === k; }).length;
      return '<div class="lgr' + (ST.hide[k] ? ' off' : '') + '"><label class="sw" title="Выбрать цвет">' + pin(CATS[k][1], 16) + '<input type="color" data-cc="' + k + '" value="' + CATS[k][1] + '" aria-label="Цвет: ' + esc(CATS[k][0]) + '"></label>' +
        '<span class="nm" data-c="' + k + '">' + esc(CATS[k][0]) + '</span><span class="ct">' + n + '</span><button class="ib" data-c="' + k + '" aria-label="Показать или скрыть" style="margin:0;width:30px;height:30px">' + icon(ST.hide[k] ? 'eyeoff' : 'eye') + '</button></div>';
    }).join('');
    list();
  }
  function list() {   // места сгруппированы по категориям; заголовок категории скрывает или показывает её места и метки
    var h = '';
    if (KP.length) {
      h += '<div class="pgh kh"><svg class="ic" viewBox="0 0 24 24"><use href="#i-doc"/></svg><span class="nm">' + esc(KN) + '</span><span class="ct">' + KP.length + '</span><a class="ib" href="places.html" title="Закрыть файл" aria-label="Закрыть файл" style="display:inline-flex;align-items:center;justify-content:center;font-size:18px">\u00d7</a></div>';
      KP.forEach(function (k, i) {
        h += '<div class="ls' + (V.ks === i ? ' on' : '') + '" data-kp="' + i + '">' + pin(KC, 16) + '<div style="flex:1"><div style="font-weight:500">' + esc(k.name || 'Без названия') + '</div><div class="mu sm">' + esc(k.folder || (k.lat + ', ' + k.lon)) + '</div></div></div>';
      });
    }
    Object.keys(CATS).forEach(function (k) {
      var items = [];
      PL.forEach(function (p, i) { if (p.cat === k) items.push([p, i]); });
      if (!items.length) return;
      h += '<div class="pgh' + (ST.hide[k] ? ' off' : '') + '" data-c="' + k + '"><span class="nm">' + esc(CATS[k][0]) + '</span><span class="ct">' + items.length + '</span>' +
        '<button class="ib" aria-label="Показать или скрыть категорию" title="' + (ST.hide[k] ? 'Показать' : 'Скрыть') + '">' + icon(ST.hide[k] ? 'eyeoff' : 'eye') + '</button></div>';
      if (!ST.hide[k]) items.forEach(function (x) {
        var p = x[0], i = x[1];
        h += '<div class="ls' + (V.sel === i ? ' on' : '') + '" data-p="' + i + '">' + pin(CATS[p.cat][1], 16) + '<div style="flex:1"><div style="font-weight:500">' + esc(p.name) + '</div><div class="mu sm">' + p.uses + ' упом.</div></div></div>';
      });
    });
    document.getElementById('pc').innerHTML = h;
  }
  var d0 = null, wt = 0, PT = {}, pz = null;
  function np() { return Object.keys(PT).length; }
  function zlim() { return [ST.off ? 2 : 3, ST.off ? 7 : TL[curTile()][2]]; }
  function two() { var k = Object.keys(PT), a = PT[k[0]], b = PT[k[1]]; return { d: Math.max(1, Math.hypot(a.x - b.x, a.y - b.y)), x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }; }
  function commitPan() {
    if (d0 && d0.m) { var dx = d0.lx - d0.x, dy = d0.ly - d0.y, c = wp(V.lat, V.lon, V.z), r = iw(c[0] - dx, c[1] - dy, V.z); V.lat = r[0]; V.lon = r[1]; }
    d0 = null; mp.style.transform = '';
  }
  function finishPinch() {   // щипок двумя пальцами: масштаб по целым уровням, точка под пальцами остаётся под ними
    var p = pz; pz = null; mp.style.transform = ''; mp.style.transformOrigin = '';
    var l = Math.log(p.s) / Math.LN2, dz = Math.abs(l) < 0.25 ? 0 : (Math.round(l) || (l > 0 ? 1 : -1)), zl = zlim();
    var nz = Math.max(zl[0], Math.min(zl[1], V.z + dz)), rc = box.getBoundingClientRect(), W = box.clientWidth, H = box.clientHeight;
    var c = wp(V.lat, V.lon, V.z), ll = iw(c[0] + (p.x0 - rc.left) - W / 2, c[1] + (p.y0 - rc.top) - H / 2, V.z);
    var w2 = wp(ll[0], ll[1], nz), cn = iw(w2[0] - ((p.cx - rc.left) - W / 2), w2[1] - ((p.cy - rc.top) - H / 2), nz);
    V.lat = cn[0]; V.lon = cn[1]; V.z = nz; render();
  }
  box.addEventListener('pointerdown', function (e) {
    if (e.target.closest('.ib,.pop,.tpanel')) return;
    PT[e.pointerId] = { x: e.clientX, y: e.clientY };
    if (np() === 2) {
      commitPan(); render();
      var t = two(), rc = box.getBoundingClientRect();
      pz = { d: t.d, x0: t.x, y0: t.y, cx: t.x, cy: t.y, s: 1 };
      mp.style.transformOrigin = (t.x - rc.left) + 'px ' + (t.y - rc.top) + 'px';
    } else if (np() === 1) d0 = { x: e.clientX, y: e.clientY, lx: e.clientX, ly: e.clientY, m: false };
  });
  window.addEventListener('pointermove', function (e) {
    if (PT[e.pointerId]) { PT[e.pointerId].x = e.clientX; PT[e.pointerId].y = e.clientY; }
    if (pz) {
      if (np() < 2) return;
      var t = two(); pz.s = Math.max(0.4, Math.min(4, t.d / pz.d)); pz.cx = t.x; pz.cy = t.y;
      mp.style.transform = 'translate(' + (t.x - pz.x0) + 'px,' + (t.y - pz.y0) + 'px) scale(' + pz.s + ')'; return;
    }
    if (!d0 || np() !== 1) return; var dx = e.clientX - d0.x, dy = e.clientY - d0.y; d0.lx = e.clientX; d0.ly = e.clientY;
    if (Math.abs(dx) + Math.abs(dy) > 4) d0.m = true; if (d0.m) mp.style.transform = 'translate(' + dx + 'px,' + dy + 'px)';
  });
  function pend(e) {
    var had = e.pointerId in PT; delete PT[e.pointerId];
    if (pz) { if (np() < 2) finishPinch(); return; }
    if (!d0 || !had) return; var dx = e.clientX - d0.x, dy = e.clientY - d0.y, mv = d0.m; d0 = null;
    if (e.type === 'pointercancel') { mp.style.transform = ''; return; }
    if (mv) { var c = wp(V.lat, V.lon, V.z), r = iw(c[0] - dx, c[1] - dy, V.z); V.lat = r[0]; V.lon = r[1]; }
    else {
      var m = e.target.closest && e.target.closest('.mk');
      V.sel = m && m.hasAttribute('data-i') ? +m.getAttribute('data-i') : null; V.ks = m && m.hasAttribute('data-k') ? +m.getAttribute('data-k') : null;
    }
    render();
  }
  window.addEventListener('pointerup', pend); window.addEventListener('pointercancel', pend);
  box.addEventListener('wheel', function (e) { if (e.target.closest('.tpanel')) return; e.preventDefault(); var t = Date.now(); if (t - wt < 220) return; wt = t; zoom(e.deltaY < 0 ? 1 : -1); }, { passive: false });
  var MQ = window.matchMedia ? window.matchMedia('(max-width:900px)') : null;
  function mob() { return !!(MQ && MQ.matches); }
  function pane(id, on) { var n = document.getElementById(id); if (n) n.classList.toggle('on', on); }
  document.addEventListener('click', function (e) {
    var t0 = e.target;
    if (t0.closest('[data-mt]')) { var mb = t0.closest('.mapb'); mb.classList.toggle('open'); pane('lyr', false); return; }
    if (t0.closest('[data-lb]')) { var lo = document.getElementById('lyr').classList.contains('on'); pane('lyr', !lo); pane('mpanel', false); return; }
    if (t0.closest('[data-pb]')) { if (mob()) { pane('mpanel', true); pane('lyr', false); } else document.getElementById('mpanel').classList.remove('off'); return; }
    if (t0.closest('[data-px]')) { if (mob()) pane('mpanel', false); else document.getElementById('mpanel').classList.add('off'); return; }
    if (!t0.closest('#lyr')) pane('lyr', false);
    var z = e.target.closest('[data-z]'), l = e.target.closest('[data-l]'), c = e.target.closest('[data-c]'), p = e.target.closest('[data-p]'), kp = e.target.closest('[data-kp]');
    if ((kp || p) && mob()) pane('mpanel', false);
    if (kp) { V.ks = +kp.getAttribute('data-kp'); V.sel = null; var kq = KP[V.ks]; V.lat = kq.lat; V.lon = kq.lon; V.z = Math.max(V.z, 9); list(); render(); }
    if (z) { var v = z.getAttribute('data-z'); zoom(v === 'fit' ? 'fit' : +v); }
    if (l) {
      var v2 = l.getAttribute('data-l'); note = ''; fails = 0; loads = 0;
      if (v2 === 'off') { ST.off = true; V.z = Math.min(V.z, 7); } else { ST.off = false; ST.tile = v2; V.z = Math.min(V.z, TL[v2][2]); }
      ST.th = document.body.getAttribute('data-theme');
      save(); ui(); render(); pane('lyr', false);
    }
    if (c) { var k = c.getAttribute('data-c'); ST.hide[k] = !ST.hide[k]; save(); ui(); render(); }
    if (p) { V.ks = null; V.sel = +p.getAttribute('data-p'); var q = PL[V.sel]; V.lat = q.lat; V.lon = q.lon; V.z = Math.max(V.z, 9); list(); render(); }
  });
  document.addEventListener('input', function (e) {
    var t = e.target, k = t.getAttribute && t.getAttribute('data-cc');
    if (k) { CATS[k][1] = t.value; ST.colors[k] = t.value; save(); t.closest('.sw').querySelector('svg').outerHTML = pin(t.value, 16); render(); list(); }
  });
  window.addEventListener('resize', render);
  if (window.MutationObserver) new MutationObserver(function () {
    var t = document.body.getAttribute('data-theme'); if (t === ST.th) return;
    ST.th = t; ST.tile = ''; ST.off = false; note = ''; fails = 0; loads = 0; save();
    V.z = Math.min(V.z, TL[curTile()][2]); ui(); render();
  }).observe(document.body, { attributes: true, attributeFilter: ['data-theme'] });
  ui(); fit();
  (function () {   // ?kml=путь: метки из KML/KMZ-файла источников поверх карты
    var m = /[?&]kml=([^&]+)/.exec(location.search || ''); if (!m) return;
    var path = ''; try { path = decodeURIComponent(m[1]); } catch (e) { return; }
    function use() {
      var d = (window.GS_PREVIEW || {})[path]; KN = path.split('/').pop();
      if (!d || d.k !== 'kml') { note = 'Не удалось прочитать ' + KN + '. '; render(); return; }
      KP = d.p.map(function (r) { return { name: r[0], lat: r[1], lon: r[2], folder: r[3], desc: r[4], line: r[5] || null }; });
      var mk = /[?&]k=(\d+)/.exec(location.search || ''); V.ks = mk && KP[+mk[1]] ? +mk[1] : null;   // ?k=N: открыта точка N, видны все точки файла
      ui(); fit(true); render();
    }
    if (window.GS_PREVIEW) return use();
    var s = document.createElement('script'); s.src = 'data/previews.js'; s.onload = use; s.onerror = function () { window.GS_PREVIEW = {}; use(); }; document.head.appendChild(s);
  })();
  (function () {   // ?pt=широта,долгота&n=название&f=файл: одна точка (например, GPS из фото) на встроенной карте
    var m = /[?&]pt=(-?[\d.]+),(-?[\d.]+)/.exec(location.search || ''); if (!m) return;
    var nm = /[?&]n=([^&]*)/.exec(location.search || ''), fl = /[?&]f=([^&]*)/.exec(location.search || ''), dec = function (x) { try { return decodeURIComponent(x[1]); } catch (e) { return ''; } };
    var la = +m[1], lo = +m[2]; if (!isFinite(la) || !isFinite(lo) || Math.abs(la) > 90 || Math.abs(lo) > 180) return;
    KN = fl ? dec(fl).split('/').pop() : 'Координаты';
    KP = [{ name: nm ? dec(nm) : 'Точка', lat: la, lon: lo, folder: 'GPS', desc: '', line: null }];
    V.ks = 0; ui(); fit(true); V.z = Math.max(V.z, Math.min(14, ST.off ? 7 : TL[curTile()][2])); V.lat = la; V.lon = lo; render();
  })();
  var h = (location.hash || '').slice(1);
  PL.forEach(function (p, i) { if (p.id === h) { V.sel = i; V.lat = p.lat; V.lon = p.lon; V.z = Math.max(V.z, 9); } });
  render();
})();
