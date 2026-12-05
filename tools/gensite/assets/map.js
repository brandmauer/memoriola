/* Карта мест. Собственная реализация на растровых тайлах, без библиотек.
   Данные: data/mapcfg.js (GS_MAPCFG: слои, ключи, light/dark: общие для всех карт), data/map.js (GS_MAP: места), data/offline.js (GS_OFFLINE, читается только в режиме «Офлайн»). Список слоёв и ключи API задаются в project/config.ini
   (разделы [maps] и [keys]). Слой по умолчанию зависит от темы: map_light / map_dark. */
(function () {
  'use strict';
  var D = window.GS_MAP, box = document.getElementById('mapbox');
  if (!D || !box) return;
  if (window.GS_MAPCFG) for (var ck in window.GS_MAPCFG) if (ck !== 'places') D[ck] = window.GS_MAPCFG[ck];   // слои, ключи и слой по умолчанию: одни на все карты (data/mapcfg.js)
  var EMB = box.classList.contains('emb'), BASE = box.getAttribute('data-base') || '';   // EMB: мини-карта на странице человека, без кнопок и панелей
  var KEYS = D.keys || {}, DARK = { graphite: 1 };
  var TL = {};
  (D.layers || []).forEach(function (l) { TL[l[0]] = [l[1], l[2], l[3], l[4], l[5]]; });   // id: [название, URL, макс. масштаб, авторство, имя ключа]
  var TIDS = Object.keys(TL);
  if (!TIDS.length) return;
  var CATS = D.cats, PL = D.places, ST = { tile: '', off: false, hide: {}, open: {}, colors: {} };
  try { var sv = JSON.parse(localStorage.getItem('gensite.map2') || '{}'); for (var k in sv) ST[k] = sv[k]; } catch (e) {}
  var VM = window.GS_VIEW && window.GS_VIEW.getMap();   // слой карты, общий для всех страниц сайта (едет вместе с темой)
  if (VM && VM.th) { ST.tile = VM.tile || ''; ST.off = !!VM.off; ST.th = VM.th; }
  if (ST.v !== 3) { ST.v = 3; ST.hide = {}; ST.open = {}; }   // первый заход (или старый формат): все категории включены и свёрнуты
  var PM = window.GS_PM || {}, FG = window.GS_FGEO || {};
  if (EMB) {   // только места этого человека; слой и цвета те же, что на странице «Места»
    var only = {}; (PM.p || []).forEach(function (x) { only[x] = 1; });
    PL = PL.filter(function (p) { return only[p.id]; }); ST.hide = {};
  }
  function themeTile() {   // слой по умолчанию: для тёмной темы один, для светлых другой
    var t = document.body.getAttribute('data-theme'), id = DARK[t] ? D.dark : D.light;
    return TL[id] ? id : TIDS[0];
  }
  function zCap(z) { return Math.min(z, ST.off ? OZ : TL[curTile()][2]); }   // не выше предела выбранной подложки
  function isAuto(p) { return /^OpenStreetMap/.test(p.src || ''); }   // координаты найдены автоматически
  function curTile() { return ST.tile && TL[ST.tile] ? ST.tile : themeTile(); }
  function noKey(T) { return !!(T[4] && !KEYS[T[4]]); }
  function tileUrl(T) {
    var u = T[1];
    if (T[4] && KEYS[T[4]]) return u.replace('{key}', encodeURIComponent(KEYS[T[4]]));
    return u.replace(/[?&][a-z_]+=\{key\}/, '');
  }
  function mode() { return DARK[document.body.getAttribute('data-theme')] ? 'd' : 'l'; }   // светлая или тёмная тема: между светлыми темами слой не сбрасывается
  function keep() {   // выбор слоя общий для всех карт сайта: пишется в хранилище и со страницы человека
    try { var o = JSON.parse(localStorage.getItem('gensite.map2') || '{}') || {}; o.v = 3; o.th = ST.th; o.tile = ST.tile; o.off = ST.off; localStorage.setItem('gensite.map2', JSON.stringify(o)); } catch (e) {}
    if (window.GS_VIEW) window.GS_VIEW.setMap({ tile: ST.tile, off: ST.off, th: ST.th });
  }
  var TH0 = mode();
  if (ST.th !== TH0) { ST.tile = ''; ST.off = false; ST.th = TH0; keep(); }   // светлая/тёмная тема сменилась: слой снова выбирается по config.ini
  for (var c in ST.colors) if (CATS[c]) CATS[c][1] = ST.colors[c];
  function save() { if (EMB) { keep(); return; } keep(); try { localStorage.setItem('gensite.map2', JSON.stringify(ST)); } catch (e) {} }
  function esc(s) { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'); }

  var mp = document.getElementById('mp'), attr = document.getElementById('attr');
  var KP = [], KN = '', V = { z: 6, lat: 55, lon: 40, sel: null, ks: null, grp: null }, note = '', fails = 0, loads = 0, TC = { k: '', m: {} };
  if (EMB) (PM.g || []).forEach(function (g, gi) {   // точки и треки файлов, привязанных к семье
    var f = FG[g]; if (!f) return; var ft = f.t || f.n; KN = KN ? KN + ', ' + ft : ft;
    f.p.forEach(function (r) { KP.push({ name: r[0], lat: r[1], lon: r[2], folder: r[3], desc: r[4], line: r[5] || null, file: ft, fi: gi }); });
  });

  var GF = [];   // страница «Места»: все загруженные файлы KML/KMZ/GPX как папки со своими точками
  if (!EMB && window.GS_GEOFILES) window.GS_GEOFILES.forEach(function (f, fi) {
    GF.push({ n: f.t || f.n, open: window.GS_GEOFILES.length === 1, hide: false });
    f.p.forEach(function (r) { KP.push({ name: r[0], lat: r[1], lon: r[2], folder: r[3], desc: r[4], line: r[5] || null, file: f.t || f.n, fi: fi }); });
  });
  function kv(k) { return !(k.fi != null && GF[k.fi] && GF[k.fi].hide); }
  var FOLDER = '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"/></svg>';
  function wp(lat, lon, z) { var n = 256 * Math.pow(2, z), s = Math.sin(lat * Math.PI / 180); return [(lon + 180) / 360 * n, (0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)) * n]; }
  function iw(x, y, z) { var n = 256 * Math.pow(2, z); return [Math.atan(Math.sinh(Math.PI * (1 - 2 * y / n))) * 180 / Math.PI, x / n * 360 - 180]; }
  /* значок метки: location_pin.svg (viewBox 0 0 176 224), обрезан по контуру; остриё внизу по центру */
  var PD = 'M90 26C58.5 26 33 51.5 33 83c0 14.7 6.1 27.2 14.5 42.1l38 64.3c2 3.4 4.9 3.4 7 0l38-64.3C138.9 110.2 147 97.7 147 83c0-31.5-25.5-57-57-57Zm0 30.5A27 27 0 1 1 90 110.5a27 27 0 0 1 0-54Z';
  var PW = 14;
  function pin(col, w) {
    w = w || PW;   // один размер везде: на карте, в списке мест и в «Категории и цвет меток»
    return '<svg viewBox="29 22 122 171" width="' + w + '" height="' + Math.round(w * 171 / 122) + '" style="overflow:visible;display:block"><path d="' + PD + '" fill-rule="evenodd" fill="' + col + '"/></svg>';
  }
  function icon(n) { return '<svg class="ic" viewBox="0 0 24 24"><use href="#i-' + n + '"/></svg>'; }

  /* Офлайн-карта: пакет слоёв GS_OFFLINE (версия 2) рисуется на canvas. Вершины имеют уровень видимости v:
     вершина рисуется, если v <= 8 * масштаб, поэтому на любом масштабе контур упрощён ровно настолько, насколько нужно. */
  function makeOff(P) {
    if (!P || P.v !== 2) return null;
    var Qd = P.q || 10000, A = P.arcs || [], AC = [], FC = {}, FF = '';
    function fr(lon, lat) {
      lat = Math.max(-85.0511, Math.min(85.0511, lat));
      var s = Math.sin(lat * Math.PI / 180);
      return [(lon + 180) / 360, 0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)];
    }
    function arc(i) {
      var a = AC[i]; if (a) return a;
      var f = A[i], n = (f.length - 2) / 3 + 1, x = new Float64Array(n), y = new Float64Array(n), v = new Uint8Array(n);
      var qx = f[0], qy = f[1], p = fr(qx / Qd, qy / Qd), b = [p[0], p[1], p[0], p[1]], k;
      x[0] = p[0]; y[0] = p[1];
      for (k = 1; k < n; k++) {
        qx += f[3 * k - 1]; qy += f[3 * k]; v[k] = f[3 * k + 1];
        p = fr(qx / Qd, qy / Qd); x[k] = p[0]; y[k] = p[1];
        if (p[0] < b[0]) b[0] = p[0]; if (p[1] < b[1]) b[1] = p[1];
        if (p[0] > b[2]) b[2] = p[0]; if (p[1] > b[3]) b[3] = p[1];
      }
      return (AC[i] = { x: x, y: y, v: v, n: n, b: b });
    }
    function feats(layer) {
      if (FC[layer]) return FC[layer];
      var out = [];
      (P.L && P.L[layer] || []).forEach(function (f) {
        var b = null;
        f[2].forEach(function (r) {
          r.forEach(function (id) {
            var q = arc(id < 0 ? ~id : id).b;
            if (!b) b = q.slice(); else { b[0] = Math.min(b[0], q[0]); b[1] = Math.min(b[1], q[1]); b[2] = Math.max(b[2], q[2]); b[3] = Math.max(b[3], q[3]); }
          });
        });
        if (b) out.push({ name: f[0], c: f[1], rings: f[2], b: b, lp: f.length > 4 ? fr(f[3] / Qd, f[4] / Qd) : null });
      });
      return (FC[layer] = out);
    }
    function pline(ctx, a, rev, g, cont) {
      var first = !cont, k, i, px, py;
      for (k = 0; k < a.n; k++) {
        i = rev ? a.n - 1 - k : k;
        if (a.v[i] > g.n8) continue;
        px = a.x[i] * g.n - g.x0; py = a.y[i] * g.n - g.y0;
        if (first) { ctx.moveTo(px, py); first = false; } else ctx.lineTo(px, py);
      }
    }
    function fillFeats(ctx, list, g, color) {
      list.forEach(function (f) {
        if (!g.vis(f.b)) return;
        ctx.beginPath();
        f.rings.forEach(function (r) {
          var cont = false;
          r.forEach(function (id) { pline(ctx, arc(id < 0 ? ~id : id), id < 0, g, cont); cont = true; });
          ctx.closePath();
        });
        ctx.fillStyle = typeof color === 'function' ? color(f) : color;
        ctx.fill('evenodd');
      });
    }
    function strokeFeats(ctx, list, g) {
      var seen = {};
      ctx.beginPath();
      list.forEach(function (f) {
        if (!g.vis(f.b)) return;
        f.rings.forEach(function (r) { r.forEach(function (id) { var k = id < 0 ? ~id : id; if (seen[k]) return; seen[k] = 1; pline(ctx, arc(k), false, g, false); }); });
      });
      ctx.stroke();
    }
    function palette(dark) {
      return dark ? {
        sea: '#16222d', land: '#26303b', reg: ['#2b3440', '#2f3a38', '#363236', '#2a3744', '#33303f', '#2e3a34'], forest: '#244033', res: '#463f45',
        water: '#1f3a52', river: '#4b7fa6', bd: '#59636e', br: '#8a96a3', tx: '#d5dbe2', halo: 'rgba(18,24,30,.88)', ar: 'rgba(213,219,226,.62)'
      } : {
        sea: '#cfe3f1', land: '#f4f1e8', reg: ['#efe9d6', '#e6eed9', '#f1e4d8', '#e3ebf0', '#efe1e6', '#e9e5f0'], forest: '#c9e0bb', res: '#e0d3c9',
        water: '#a9d0ea', river: '#74abd0', bd: '#b3a78f', br: '#8a7b60', tx: '#2f2f2b', halo: 'rgba(255,255,255,.88)', ar: 'rgba(70,62,48,.62)'
      };
    }
    function draw(W, H, z, x0, y0) {
      var cv = document.createElement('canvas'), dpr = window.devicePixelRatio || 1, ctx = cv.getContext('2d'), dark = !!DARK[document.body.getAttribute('data-theme')];
      var C = palette(dark), n = 256 * Math.pow(2, z), occ = [], occA = [];
      cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
      cv.style.cssText = 'position:absolute;left:0;top:0;width:' + W + 'px;height:' + H + 'px';
      ctx.scale(dpr, dpr);
      if (!FF) FF = (window.getComputedStyle ? getComputedStyle(document.body).fontFamily : '') || 'sans-serif';
      var vx0 = x0 / n, vy0 = y0 / n, vx1 = (x0 + W) / n, vy1 = (y0 + H) / n, pd = 6 / n;
      var g = { n: n, n8: 8 * z, x0: x0, y0: y0, vis: function (b) { return b[2] >= vx0 - pd && b[0] <= vx1 + pd && b[3] >= vy0 - pd && b[1] <= vy1 + pd; } };
      function big(b, px) { return (b[2] - b[0]) * n >= px || (b[3] - b[1]) * n >= px; }
      function sx(fx) { return fx * n - x0; }
      function sy(fy) { return fy * n - y0; }
      function hit(list, r) { for (var i = 0; i < list.length; i++) { var q = list[i]; if (r[0] < q[2] && r[2] > q[0] && r[1] < q[3] && r[3] > q[1]) return true; } return false; }
      ctx.fillStyle = P.sea ? C.sea : C.land; ctx.fillRect(0, 0, W, H);   // вокруг загруженного участка суша, море только у демонстрационного контура
      ctx.lineJoin = 'round'; ctx.lineCap = 'round';
      var reg = feats('reg'), dist = feats('dist'), useD = dist.length && (z >= 6 || !reg.length);
      fillFeats(ctx, useD ? dist : reg, g, function (f) { return C.reg[f.c % 6]; });
      if (z >= 5) fillFeats(ctx, feats('for').filter(function (f) { return big(f.b, 3); }), g, C.forest);
      if (z >= 7) fillFeats(ctx, feats('res').filter(function (f) { return big(f.b, 2); }), g, C.res);
      fillFeats(ctx, feats('wat').filter(function (f) { return big(f.b, 2); }), g, C.water);
      var rv = (P.riv || []).filter(function (r) { return z >= (r[1] <= 1 ? 3 : r[1] === 2 ? 8 : 10); }), cand = {};
      [1, 2, 3].forEach(function (rk) {
        var any = false;
        ctx.beginPath();
        rv.forEach(function (r) {
          if (Math.min(r[1], 3) !== rk) return;
          var a = arc(r[2]); if (!g.vis(a.b)) return;
          pline(ctx, a, false, g, false); any = true;
        });
        if (!any) return;
        ctx.strokeStyle = C.river; ctx.lineWidth = rk === 1 ? 1.1 + Math.max(0, z - 6) * 0.4 : rk === 2 ? 0.8 + Math.max(0, z - 8) * 0.3 : 0.7;
        ctx.stroke();
      });
      if (useD) { ctx.strokeStyle = C.bd; ctx.lineWidth = 0.8; strokeFeats(ctx, dist, g); }
      if (reg.length) { ctx.strokeStyle = C.br; ctx.lineWidth = useD ? 1.6 : 1.2; strokeFeats(ctx, reg, g); }
      /* подписи */
      ctx.textBaseline = 'middle'; ctx.textAlign = 'center';
      function label(list, txt, cx, cy, px, bold, color, taken, halo) {
        ctx.font = (bold ? '600 ' : '400 ') + px + 'px ' + FF;
        var w = ctx.measureText(txt).width, r = [cx - w / 2 - 2, cy - px / 2 - 1, cx + w / 2 + 2, cy + px / 2 + 1];
        if (r[2] < 0 || r[0] > W || r[3] < 0 || r[1] > H || hit(taken, r)) return false;
        taken.push(r);
        if (halo) { ctx.lineWidth = 3; ctx.strokeStyle = C.halo; ctx.strokeText(txt, cx, cy); }
        ctx.fillStyle = color; ctx.fillText(txt, cx, cy);
        return true;
      }
      function areaLabels(list, px, bold) {
        list.forEach(function (f) {
          if (!f.name || !f.lp || !g.vis(f.b)) return;
          ctx.font = (bold ? '600 ' : '400 ') + px + 'px ' + FF;
          if (ctx.measureText(f.name).width > Math.max((f.b[2] - f.b[0]) * n, (f.b[3] - f.b[1]) * n) * 0.9) return;
          label(null, f.name, sx(f.lp[0]), sy(f.lp[1]), px, bold, C.ar, occA, false);
        });
      }
      if (reg.length && z <= (useD ? 9 : 12)) areaLabels(reg, Math.min(22, 11 + z), true);
      if (useD && z >= 7) areaLabels(dist, Math.min(15, 9 + z / 2), false);
      /* населённые пункты: по рангу; мелкие появляются при приближении */
      var RZ = [3, 4, 6, 8, 9, 11], RR = [4, 3.6, 3.2, 2.8, 2.3, 2], RP = [14, 13, 12, 12, 11, 10];
      (P.pl || []).forEach(function (q) {
        var rk = Math.min(5, q[1]); if (z < RZ[rk]) return;
        var f = fr(q[2] / Qd, q[3] / Qd), cx = sx(f[0]), cy = sy(f[1]);
        if (cx < -40 || cx > W + 40 || cy < -20 || cy > H + 20) return;
        var r0 = [cx - RR[rk] - 1, cy - RR[rk] - 1, cx + RR[rk] + 1, cy + RR[rk] + 1];
        if (hit(occ, r0)) return;
        ctx.font = (rk <= 1 ? '600 ' : '400 ') + RP[rk] + 'px ' + FF; ctx.textAlign = 'left';
        var w = ctx.measureText(q[0]).width, rt = [cx + RR[rk] + 2, cy - RP[rk] / 2 - 1, cx + RR[rk] + 4 + w, cy + RP[rk] / 2 + 1];
        ctx.textAlign = 'center';
        if (hit(occ, rt)) return;
        occ.push(r0, rt);
        ctx.beginPath(); ctx.arc(cx, cy, RR[rk], 0, 6.2832); ctx.fillStyle = C.tx; ctx.fill(); ctx.lineWidth = 1.5; ctx.strokeStyle = C.halo; ctx.stroke();
        ctx.textAlign = 'left'; ctx.lineWidth = 3; ctx.strokeStyle = C.halo; ctx.strokeText(q[0], cx + RR[rk] + 3, cy); ctx.fillStyle = C.tx; ctx.fillText(q[0], cx + RR[rk] + 3, cy);
        ctx.textAlign = 'center';
      });
      /* реки: подпись вдоль линии, одна на название */
      rv.forEach(function (r) {
        if (!r[0] || z < (r[1] <= 1 ? 6 : r[1] === 2 ? 9 : 11)) return;
        var a = arc(r[2]); if (!g.vis(a.b)) return;
        var pts = [], cum = [0], k, len = 0;
        for (k = 0; k < a.n; k++) if (a.v[k] <= g.n8) pts.push([sx(a.x[k]), sy(a.y[k])]);
        for (k = 1; k < pts.length; k++) { len += Math.hypot(pts[k][0] - pts[k - 1][0], pts[k][1] - pts[k - 1][1]); cum.push(len); }
        if (!cand[r[0]] || cand[r[0]].len < len) cand[r[0]] = { name: r[0], pts: pts, cum: cum, len: len };
      });
      function at(c, s) {
        var k = 1; while (k < c.cum.length - 1 && c.cum[k] < s) k++;
        var t = (s - c.cum[k - 1]) / Math.max(1e-6, c.cum[k] - c.cum[k - 1]), p = c.pts[k - 1], q = c.pts[k];
        return [p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t];
      }
      Object.keys(cand).forEach(function (nm) {
        var c = cand[nm], px = 11;
        ctx.font = 'italic 400 ' + px + 'px ' + FF;
        var w = ctx.measureText(nm).width;
        if (c.len < w * 1.5 || c.pts.length < 2) return;
        var p1 = at(c, c.len / 2 - w / 2), p2 = at(c, c.len / 2 + w / 2), mx = (p1[0] + p2[0]) / 2, my = (p1[1] + p2[1]) / 2, ang = Math.atan2(p2[1] - p1[1], p2[0] - p1[0]);
        if (ang > Math.PI / 2) ang -= Math.PI; else if (ang < -Math.PI / 2) ang += Math.PI;
        var rc = [Math.min(p1[0], p2[0]) - px / 2, Math.min(p1[1], p2[1]) - px / 2, Math.max(p1[0], p2[0]) + px / 2, Math.max(p1[1], p2[1]) + px / 2];
        if (mx < 0 || mx > W || my < 0 || my > H || hit(occ, rc)) return;
        occ.push(rc);
        ctx.save(); ctx.translate(mx, my); ctx.rotate(ang);
        ctx.lineWidth = 3; ctx.strokeStyle = C.halo; ctx.strokeText(nm, 0, 0);
        ctx.fillStyle = C.river; ctx.fillText(nm, 0, 0); ctx.restore();
      });
      return cv;
    }
    return { draw: draw, attr: P.attr || '' };
  }
  var NOOFF = !!D.nooff;   // map_offline = no: офлайн-режим отсутствует совсем
  if (NOOFF) ST.off = false;
  var OFF = NOOFF ? null : makeOff(window.GS_OFFLINE), offState = (OFF || NOOFF) ? 2 : 0;
  function needOff() {   // офлайн-пакет (data/offline.js) читается только когда выбран режим «Офлайн»
    if (offState) return;
    offState = 1;
    var s = document.createElement('script'); s.src = BASE + 'data/offline.js';
    s.onload = function () { OFF = makeOff(window.GS_OFFLINE); offState = 2; render(); };
    s.onerror = function () { offState = 2; note = 'Не удалось загрузить офлайн-карту. '; render(); };
    document.head.appendChild(s);
  }
  var OZ = D.offz || 7;   // максимальный масштаб офлайн-режима: у настоящей карты 12, у демонстрационного контура 7

  var CL = [];   // кластеры текущей отрисовки: {m: [индексы PL], lat, lon, cat}
  /* Описание точки: простой текст как есть, HTML (в KML часто в CDATA) очищается по белому списку тегов. Скрипты, стили, события и чужие атрибуты удаляются. */
  var OKT = { A: 1, B: 1, STRONG: 1, I: 1, EM: 1, U: 1, S: 1, BR: 1, P: 1, DIV: 1, SPAN: 1, UL: 1, OL: 1, LI: 1, H1: 1, H2: 1, H3: 1, H4: 1, H5: 1, H6: 1, TABLE: 1, TBODY: 1, THEAD: 1, TR: 1, TD: 1, TH: 1, IMG: 1, HR: 1, SMALL: 1, SUP: 1, SUB: 1, BLOCKQUOTE: 1, PRE: 1, CODE: 1, FONT: 1, CENTER: 1 };
  var DROP = { SCRIPT: 1, STYLE: 1, IFRAME: 1, OBJECT: 1, EMBED: 1, LINK: 1, META: 1, FORM: 1, INPUT: 1, BUTTON: 1, TEXTAREA: 1, SELECT: 1, SVG: 1, MATH: 1, TITLE: 1, HEAD: 1 };
  function safeUrl(u, img) { u = String(u || '').trim(); return /^(https?:\/\/|mailto:)/i.test(u) || (img && /^data:image\/(png|jpe?g|gif|webp);/i.test(u)) ? u : ''; }
  function cleanNode(n) {
    if (n.nodeType === 3) return esc(n.nodeValue);
    if (n.nodeType !== 1) return '';
    var t = n.tagName, inner = '', i;
    if (DROP[t]) return '';
    for (i = 0; i < n.childNodes.length; i++) inner += cleanNode(n.childNodes[i]);
    if (!OKT[t]) return inner;   // неизвестный тег: убираем, содержимое оставляем
    t = t.toLowerCase();
    if (t === 'br' || t === 'hr') return '<' + t + '>';
    if (t === 'img') return '';   // картинки в описаниях не показываются (внешние заглушки, значки предупреждений)
    if (t === 'a') { var h = safeUrl(n.getAttribute('href')); return h ? '<a href="' + esc(h) + '" target="_blank" rel="noopener noreferrer" style="color:var(--ac)">' + inner + '</a>' : inner; }
    if (t === 'td' || t === 'th') { var cs = parseInt(n.getAttribute('colspan'), 10); return '<' + t + (cs > 1 && cs < 20 ? ' colspan="' + cs + '"' : '') + '>' + inner + '</' + t + '>'; }
    if (t === 'center') return '<div style="text-align:center">' + inner + '</div>';
    if (t === 'font') return inner;
    return '<' + t + '>' + inner + '</' + t + '>';
  }
  function descHtml(d) {
    d = String(d || '');
    if (!/<\/?[a-z][^>]*>/i.test(d)) return '<div class="sm" style="white-space:pre-wrap">' + esc(d) + '</div>';
    var doc; try { doc = new DOMParser().parseFromString(d, 'text/html'); } catch (e) { return '<div class="sm" style="white-space:pre-wrap">' + esc(d) + '</div>'; }
    var out = '', i; for (i = 0; i < doc.body.childNodes.length; i++) out += cleanNode(doc.body.childNodes[i]);
    return '<div class="sm kd">' + out + '</div>';
  }
  function ecat(p) {   // цвет и категория места: преобладающая среди включённых; нет включённых категорий: место скрыто (категории независимы)
    var best = null, bn = 0;
    Object.keys(CATS).forEach(function (k) { if (!ST.hide[k] && p.n[k] > bn) { best = k; bn = p.n[k]; } });
    return best;
  }
  function hsl(hex) {
    var m = /^#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec((hex || '').trim()); if (!m) return [30, 45, 40];
    var r = parseInt(m[1], 16) / 255, g = parseInt(m[2], 16) / 255, b = parseInt(m[3], 16) / 255, mx = Math.max(r, g, b), mn = Math.min(r, g, b), d = mx - mn, h = 0, l = (mx + mn) / 2;
    if (d) h = mx === r ? ((g - b) / d + (g < b ? 6 : 0)) : mx === g ? (b - r) / d + 2 : (r - g) / d + 4;
    return [h * 60, d ? d / (1 - Math.abs(2 * l - 1)) * 100 : 0, l * 100];
  }
  /* цвет файла KML/GPX: от акцентного цвета темы сайта, у каждого файла свой оттенок */
  function fcol(k) {
    var i = (k && k.fi) || 0, a = hsl(getComputedStyle(document.body).getPropertyValue('--ac')), dark = !!DARK[document.body.getAttribute('data-theme')];
    return 'hsl(' + Math.round((a[0] + i * 52) % 360) + ',' + Math.round(Math.max(32, Math.min(52, a[1]))) + '%,' + (dark ? 64 : Math.max(34, Math.min(42, a[2]))) + '%)';
  }
  function visible() { var r = []; PL.forEach(function (p, i) { if (ecat(p)) r.push(i); }); return r; }
  /* Метка занимает около 14 x 20 пикселей. Места, чьи метки при этом масштабе перекрылись бы, объединяются в одну метку с числом.
     Одинаковые координаты (например, «Москва» и «Москва, Россия») не разделяются на любом масштабе: это одна метка со списком мест. */
  function clusterize(idx, z) {
    var out = [], grid = {}, W = 14, H = 20;
    idx.forEach(function (i) {
      var p = PL[i], ec = ecat(p), q = wp(p.lat, p.lon, z), gx = Math.floor(q[0] / H), gy = Math.floor(q[1] / H), hit = null, a, b, list, k;
      for (a = gx - 1; a <= gx + 1 && !hit; a++) for (b = gy - 1; b <= gy + 1 && !hit; b++) {
        list = grid[a + ':' + b]; if (!list) continue;
        for (k = 0; k < list.length; k++) if (Math.abs(list[k].x - q[0]) < W && Math.abs(list[k].y - q[1]) < H) { hit = list[k]; break; }
      }
      if (hit) { hit.m.push(i); hit.sl += p.lat; hit.so += p.lon; hit.u[ec] = (hit.u[ec] || 0) + p.uses; return; }
      var c = { m: [i], x: q[0], y: q[1], sl: p.lat, so: p.lon, u: {} }; c.u[ec] = p.uses; out.push(c);
      (grid[gx + ':' + gy] = grid[gx + ':' + gy] || []).push(c);
    });
    out.forEach(function (c) {
      c.lat = c.sl / c.m.length; c.lon = c.so / c.m.length;
      c.cat = Object.keys(c.u).sort(function (a, b) { return c.u[b] - c.u[a]; })[0];
    });
    return out;
  }
  function openCluster(c) {   // клик по метке с числом: приблизить до разделения; если места совпадают точка в точку, показать список
    var mx = ST.off ? OZ : TL[curTile()][2], la = [], lo = [], z, n;
    c.m.forEach(function (i) { la.push(PL[i].lat); lo.push(PL[i].lon); });
    for (z = V.z + 1; z <= mx; z++) { n = clusterize(c.m, z).length; if (n > 1) break; }
    V.sel = null;
    if (z > mx) { V.grp = c.m.slice(); V.lat = c.lat; V.lon = c.lon; V.z = Math.max(V.z, Math.min(mx, 14)); return; }
    V.grp = null; V.lat = (Math.min.apply(0, la) + Math.max.apply(0, la)) / 2; V.lon = (Math.min.apply(0, lo) + Math.max.apply(0, lo)) / 2; V.z = z;
  }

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
            im.onerror = function () { fails++; if (fails >= 4 && !loads && !ST.off && !NOOFF) { ST.off = true; note = 'Нет доступа к онлайн-карте, показан офлайн-режим. '; fails = 0; ui(); render(); } };
            im.src = url.replace('{z}', z).replace('{x}', X).replace('{y}', ty);
          }
          im.style.left = Math.round(tx * 256 - x0) + 'px'; im.style.top = Math.round(ty * 256 - y0) + 'px';
          frag.appendChild(im);
        }
      }
      attr.textContent = note + T[3];
    } else {
      if (OFF) frag.appendChild(OFF.draw(W, H, z, x0, y0)); else needOff();
      attr.textContent = note + (D.placeholder ? 'Офлайн-режим: демонстрационный контур. Положите данные карты в project/mapdata или project/offline_map.pack.json' : 'Офлайн-карта' + (OFF && OFF.attr ? ' · ' + OFF.attr : ''));
    }
    mp.appendChild(frag);
    var m = '';
    var ln = '';   // линии треков, маршрутов и контуров из KML/GPX
    KP.forEach(function (k) {
      if (!kv(k) || !k.line || k.line.length < 2) return;
      ln += '<path stroke="' + fcol(k) + '" d="M' + k.line.map(function (r) { var q = wp(r[0], r[1], z); return Math.round(q[0] - x0) + ' ' + Math.round(q[1] - y0); }).join('L') + '"/>';
    });
    if (ln) m += '<svg class="kl" width="' + W + '" height="' + H + '">' + ln + '</svg>';
    CL = clusterize(visible(), z);   // метки, которые на этом масштабе накладывались бы друг на друга, сливаются в одну с числом
    var TK = [];   // занятые места на экране: метки файлов не рисуются поверх меток мест и друг поверх друга (тени дают тёмные «двойные» значки)
    function free(q) { for (var j = 0; j < TK.length; j++) if (Math.abs(TK[j][0] - q[0]) < 14 && Math.abs(TK[j][1] - q[1]) < 20) return false; TK.push(q); return true; }
    CL.forEach(function (c, gi) {
      var q = wp(c.lat, c.lon, z); TK.push(q); var l = (q[0] - x0) + 'px', t = (q[1] - y0) + 'px';
      if (c.m.length === 1) {
        var i = c.m[0];
        m += '<div class="mk' + (V.sel === i ? ' sel' : '') + '" data-i="' + i + '" style="left:' + l + ';top:' + t + '">' + pin(CATS[ecat(PL[i])][1]) + '</div>';
      } else {   // близкие места при этом масштабе: одна обычная метка, клик приближает или открывает список
        m += '<div class="mk' + (V.grp && V.grp.indexOf(c.m[0]) >= 0 ? ' sel' : '') + '" data-g="' + gi + '" title="Мест: ' + c.m.length + '" style="left:' + l + ';top:' + t + '">' + pin(CATS[c.cat][1]) + '</div>';
      }
    });
    KP.forEach(function (k, i) {
      if (!kv(k)) return;
      var q = wp(k.lat, k.lon, z);
      if (!free(q) && V.ks !== i) return;
      m += '<div class="mk kp' + (V.ks === i ? ' sel' : '') + '" data-k="' + i + '" title="' + esc(k.name) + '" style="left:' + (q[0] - x0) + 'px;top:' + (q[1] - y0) + 'px">' + pin(fcol(k)) + '</div>';
    });
    if (V.ks != null && KP[V.ks]) {
      var kk = KP[V.ks], kq = wp(kk.lat, kk.lon, z);
      m += '<div class="pop" style="left:' + (kq[0] - x0) + 'px;top:' + (kq[1] - y0) + 'px"><b>' + esc(kk.name || 'Без названия') + '</b><div class="sm mu" style="margin:4px 0">' + esc((kk.folder ? kk.folder + ' · ' : '') + kk.lat + ', ' + kk.lon) + '</div>' +
           (kk.desc ? descHtml(kk.desc) : '') + '<div class="sm mu" style="margin-top:4px">Файл: ' + esc(kk.file || KN) + '</div></div>';
    }
    var grp = V.grp ? V.grp.filter(function (i) { return PL[i] && ecat(PL[i]); }) : null;
    if (!grp && V.sel != null) {   // выбранное место попало в кластер: показываем всех его участников
      CL.forEach(function (c) { if (c.m.length > 1 && c.m.indexOf(V.sel) >= 0) grp = c.m.slice(); });
      if (grp) grp.sort(function (a, b) { return (a === V.sel ? 0 : 1) - (b === V.sel ? 0 : 1); });
    }
    if (grp && grp.length > 1) {
      var gl = 0, go = 0; grp.forEach(function (i) { gl += PL[i].lat; go += PL[i].lon; });
      var gq = wp(gl / grp.length, go / grp.length, z), gh = '<b>Места здесь: ' + grp.length + '</b><div style="max-height:240px;overflow:auto;margin-top:6px">';
      grp.slice(0, 30).forEach(function (i) {
        var p = PL[i], pp = p.people.slice(0, 3).map(function (x) { return '<a href="' + BASE + 'people/' + esc(x[0]) + '.html">' + esc(x[1]) + '</a>'; }).join(', ');
        gh += '<div style="margin:0 0 8px"><a href="' + BASE + 'places/' + esc(p.id) + '.html" style="color:var(--ac);font-weight:500">' + esc(p.name) + '</a>' +
          '<div class="sm mu">' + p.uses + ' упом.' + (p.ap ? ' · координаты приблизительные' : '') + '</div>' + (pp ? '<div class="sm">' + pp + '</div>' : '') + '</div>';
      });
      if (grp.length > 30) gh += '<div class="sm mu">и ещё ' + (grp.length - 30) + '</div>';
      m += '<div class="pop" style="left:' + (gq[0] - x0) + 'px;top:' + (gq[1] - y0) + 'px">' + gh + '</div></div>';
    } else if (V.sel != null) {
      var p = PL[V.sel], q = wp(p.lat, p.lon, z), lines = '';
      Object.keys(CATS).forEach(function (k) { if (p.n[k]) lines += '<span style="display:inline-flex;align-items:center;gap:4px;margin-right:10px"><i style="width:9px;height:9px;border-radius:2px;background:' + CATS[k][1] + '"></i>' + esc(CATS[k][0]) + ' ' + p.n[k] + '</span>'; });
      var ppl = p.people.slice(0, 8).map(function (x) { return '<a href="' + BASE + 'people/' + esc(x[0]) + '.html" style="display:block">' + esc(x[1]) + ' <span class="mu sm">' + esc(x[2]) + '</span></a>'; }).join('');
      m += '<div class="pop" style="left:' + (q[0] - x0) + 'px;top:' + (q[1] - y0) + 'px"><b>' + esc(p.name) + '</b><div class="sm" style="margin:4px 0">' + lines + '</div>' + (p.ap ? '<div class="sm mu" style="margin-bottom:4px">Координаты приблизительные (найден более крупный пункт)</div>' : '') + ppl +
           (EMB ? '<a class="sm" href="' + BASE + 'places.html#' + esc(p.id) + '" style="color:var(--ac)">Открыть место</a>' : '<a class="sm" href="#' + esc(p.id) + '" data-zp="' + V.sel + '" style="color:var(--ac)">Открыть место</a> <a class="sm mu" href="' + BASE + 'places/' + esc(p.id) + '.html" style="margin-left:10px">Страница места</a>') + '</div>';
    }
    mp.insertAdjacentHTML('beforeend', m);
  }
  function fit(onlyK, fi, one) {   // fi: показать только точки и линии файла с этим номером; one: приблизить только эту метку (и её линию)
    var P = PL.filter(ecat); if (!P.length) P = PL;
    var KV = KP.filter(function (k) { return kv(k) && (fi == null || k.fi === fi); }), KL = []; KV.forEach(function (k) { (k.line || []).forEach(function (r) { KL.push({ lat: r[0], lon: r[1] }); }); });
    P = onlyK === true ? KV.concat(KL) : P.concat(KV, KL);
    if (one) { P = [one]; (one.line || []).forEach(function (r) { P.push({ lat: r[0], lon: r[1] }); }); }
    if (!P.length) return;
    var la = P.map(function (p) { return p.lat; }), lo = P.map(function (p) { return p.lon; });
    var a = Math.min.apply(0, la), b = Math.max.apply(0, la), c = Math.min.apply(0, lo), d = Math.max.apply(0, lo);
    V.lat = (a + b) / 2; V.lon = (c + d) / 2;
    var mpn = document.getElementById('mpanel'), pw = !EMB && mpn && box.clientWidth > 900 && !mpn.classList.contains('off') ? 340 : 0, W = (box.clientWidth - pw) * 0.8, H = box.clientHeight * 0.75, mx = ST.off ? OZ : TL[curTile()][2];
    for (var z = Math.min(mx, one && P.length === 1 ? 17 : 12); z > 2; z--) { var p1 = wp(b, c, z), p2 = wp(a, d, z); if (Math.abs(p2[0] - p1[0]) <= W && Math.abs(p2[1] - p1[1]) <= H) break; }
    V.z = Math.max(ST.off ? 2 : 3, z);
    if (EMB && P.length === 1) V.z = Math.min(V.z, 10);
    if (pw) { var cc = wp(V.lat, V.lon, V.z), sh = iw(cc[0] + pw / 2, cc[1], V.z); V.lon = sh[1]; }   // сдвиг: метки остаются слева от панели
  }
  function zoom(d, cx, cy) {   // cx, cy: точка в окне карты (позиция курсора): она остаётся на месте при изменении масштаба
    if (d === 'fit') { fit(); } else {
      var mx = ST.off ? OZ : TL[curTile()][2], mn = ST.off ? 2 : 3, nz = Math.max(mn, Math.min(mx, V.z + d));
      if (nz !== V.z && cx != null) {
        var W = box.clientWidth, H = box.clientHeight, c = wp(V.lat, V.lon, V.z), ll = iw(c[0] - W / 2 + cx, c[1] - H / 2 + cy, V.z), q = wp(ll[0], ll[1], nz), nc = iw(q[0] - (cx - W / 2), q[1] - (cy - H / 2), nz);
        V.lat = nc[0]; V.lon = nc[1];
      }
      V.z = nz;
    }
    render();
  }
  function short(n) {   // на телефоне подписи слоёв короче, чтобы три кнопки помещались в строке
    if (!mob()) return n;
    n = String(n).replace(/\s*\([^)]*\)/g, '').replace(/^CARTO/i, 'Carto').trim();
    if (n.length <= 11) return n;
    var w = n.split(/\s+/); return w.length > 1 ? w[0] + ' ' + w.slice(1).join(' ').slice(0, 5) + '.' : n.slice(0, 10) + '.';
  }
  function ui() {
    if (EMB) return;
    var l = document.getElementById('lyr');
    l.innerHTML = TIDS.map(function (k) { return '<button class="ch' + (!ST.off && curTile() === k ? ' on' : '') + '" data-l="' + k + '" title="' + esc(TL[k][0]) + '">' + esc(short(TL[k][0])) + '</button>'; }).join('') +
      (NOOFF ? '' : '<button class="ch' + (ST.off ? ' on' : '') + '" data-l="off">Офлайн</button>') +
      ((!ST.off && noKey(TL[curTile()])) ? '<div class="sm mu nt">Для этого слоя нужен ключ API: впишите «' + esc(TL[curTile()][4]) + '» в раздел [keys] файла project/config.ini.</div>' : '');
    var lg = document.getElementById('lg'); if (lg) lg.innerHTML = Object.keys(CATS).map(function (k) {
      var n = PL.filter(function (p) { return p.n[k]; }).length;
      return '<div class="lgr' + (ST.hide[k] ? ' off' : '') + '"><label class="sw" title="Выбрать цвет">' + pin(CATS[k][1]) + '<input type="color" data-cc="' + k + '" value="' + CATS[k][1] + '" aria-label="Цвет: ' + esc(CATS[k][0]) + '"></label>' +
        '<span class="nm">' + esc(CATS[k][0]) + '</span><span class="ct">' + n + '</span><button class="ib" data-hc="' + k + '" aria-label="Показать или скрыть" style="margin:0;width:30px;height:30px">' + icon(ST.hide[k] ? 'eyeoff' : 'eye') + '</button></div>';
    }).join('');
    list();
  }
  function list() {
    if (EMB) return;   // места сгруппированы по категориям; заголовок категории скрывает или показывает её места и метки
    var h = '';
    if (KP.length && GF.length) {
      GF.forEach(function (g, fi) {
        var pts = []; KP.forEach(function (k, i) { if (k.fi === fi) pts.push(i); });
        h += '<div class="pgh kh' + (g.hide ? ' off' : '') + '" data-f="' + fi + '">' + FOLDER.replace('<svg', '<svg style="color:' + fcol({ fi: fi }) + '"') + '<span class="nm">' + esc(g.n) + '</span><span class="ct">' + pts.length + '</span>' +
          '<button class="ib" data-fh="' + fi + '" aria-label="Показать или скрыть файл" title="' + (g.hide ? 'Показать' : 'Скрыть') + '">' + icon(g.hide ? 'eyeoff' : 'eye') + '</button></div>';
        if (g.open && !g.hide) pts.forEach(function (i) {
          var k = KP[i];
          h += '<div class="ls' + (V.ks === i ? ' on' : '') + '" data-kp="' + i + '" style="padding-left:18px">' + pin(fcol(k)) + '<div style="flex:1"><div style="font-weight:500">' + esc(k.name || 'Без названия') + '</div><div class="mu sm">' + esc(k.folder || (k.lat + ', ' + k.lon)) + '</div></div></div>';
        });
      });
    } else if (KP.length) {
      h += '<div class="pgh kh"><svg class="ic" viewBox="0 0 24 24"><use href="#i-doc"/></svg><span class="nm">' + esc(KN) + '</span><span class="ct">' + KP.length + '</span><a class="ib" href="places.html" title="Закрыть файл" aria-label="Закрыть файл" style="display:inline-flex;align-items:center;justify-content:center;font-size:18px">\u00d7</a></div>';
      KP.forEach(function (k, i) {
        h += '<div class="ls' + (V.ks === i ? ' on' : '') + '" data-kp="' + i + '">' + pin(fcol(k)) + '<div style="flex:1"><div style="font-weight:500">' + esc(k.name || 'Без названия') + '</div><div class="mu sm">' + esc(k.folder || (k.lat + ', ' + k.lon)) + '</div></div></div>';
      });
    }
    Object.keys(CATS).forEach(function (k) {
      var items = [];
      PL.forEach(function (p, i) { if (p.n[k]) items.push([p, i]); });
      if (!items.length) return;
      h += '<div class="pgh' + (ST.hide[k] ? ' off' : '') + '" data-oc="' + k + '" style="cursor:pointer">' + FOLDER.replace('<svg', '<svg style="color:' + CATS[k][1] + '"') + '<span class="nm">' + esc(CATS[k][0]) + '</span><span class="ct">' + items.length + '</span>' +
        '<button class="ib" data-hc="' + k + '" aria-label="Показать или скрыть категорию" title="' + (ST.hide[k] ? 'Показать' : 'Скрыть') + '">' + icon(ST.hide[k] ? 'eyeoff' : 'eye') + '</button></div>';
      if (ST.open[k]) items.forEach(function (x) {
        var p = x[0], i = x[1];
        h += '<div class="ls' + (V.sel === i ? ' on' : '') + '" data-p="' + i + '">' + pin(CATS[k][1]) + '<div style="flex:1"><div style="font-weight:500">' + esc(p.name) + '</div><div class="mu sm">' + p.uses + ' упом.</div></div></div>';
      });
    });
    document.getElementById('pc').innerHTML = h;
  }
  var d0 = null, wt = 0, PT = {}, pz = null;
  function np() { return Object.keys(PT).length; }
  function zlim() { return [ST.off ? 2 : 3, ST.off ? OZ : TL[curTile()][2]]; }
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
      V.sel = m && m.hasAttribute('data-i') ? +m.getAttribute('data-i') : null; V.ks = m && m.hasAttribute('data-k') ? +m.getAttribute('data-k') : null; V.grp = null;
      if (m && m.hasAttribute('data-g') && CL[+m.getAttribute('data-g')]) openCluster(CL[+m.getAttribute('data-g')]);
    }
    render();
  }
  window.addEventListener('pointerup', pend); window.addEventListener('pointercancel', pend);
  box.addEventListener('wheel', function (e) { if (e.target.closest('.tpanel,.pop')) return; e.preventDefault(); var t = Date.now(); if (t - wt < 220) return; wt = t; var br = box.getBoundingClientRect(); zoom(e.deltaY < 0 ? 1 : -1, e.clientX - br.left, e.clientY - br.top); }, { passive: false });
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
    var z = e.target.closest('[data-z]'), l = e.target.closest('[data-l]'), c = e.target.closest('[data-hc]'), oc = e.target.closest('[data-oc]'), p = e.target.closest('[data-p]'), kp = e.target.closest('[data-kp]');
    var fh = e.target.closest('[data-fh]'), fo = e.target.closest('[data-f]');
    if (fh) { var g1 = GF[+fh.getAttribute('data-fh')]; g1.hide = !g1.hide; if (g1.hide && V.ks != null && KP[V.ks] && KP[V.ks].fi === +fh.getAttribute('data-fh')) V.ks = null; list(); render(); return; }
    if (fo) { var fn = +fo.getAttribute('data-f'), g2 = GF[fn]; g2.open = !g2.open; V.ks = null; V.sel = null; V.grp = null; if (g2.open && !g2.hide) fit(true, fn); list(); render(); return; }
    if ((kp || p) && mob()) pane('mpanel', false);
    if (kp) { V.ks = +kp.getAttribute('data-kp'); V.sel = null; var kq = KP[V.ks]; V.lat = kq.lat; V.lon = kq.lon; V.z = zCap(17); list(); render(); }
    if (z) { var v = z.getAttribute('data-z'); zoom(v === 'fit' ? 'fit' : +v); }
    if (l) {
      var v2 = l.getAttribute('data-l'); note = ''; fails = 0; loads = 0;
      if (v2 === 'off' && NOOFF) return;
      if (v2 === 'off') { ST.off = true; V.z = Math.min(V.z, OZ); } else { ST.off = false; ST.tile = v2; V.z = Math.min(V.z, TL[v2][2]); }
      ST.th = mode();
      save(); ui(); render(); pane('lyr', false);
    }
    if (c) { var k = c.getAttribute('data-hc'); ST.hide[k] = !ST.hide[k]; save(); ui(); render(); }
    else if (oc) { var k2 = oc.getAttribute('data-oc'); ST.open[k2] = !ST.open[k2]; save(); list(); }
    if (p) { V.ks = null; V.grp = null; V.sel = +p.getAttribute('data-p'); var q = PL[V.sel]; V.lat = q.lat; V.lon = q.lon; V.z = isAuto(q) ? zCap(12) : Math.max(V.z, 9); list(); render(); }
  });
  document.addEventListener('click', function (e) {   // «Открыть место»: карта приближается к точке, список и страница не открываются
    var z = e.target.closest ? e.target.closest('[data-zp]') : null; if (!z || EMB) return;
    e.preventDefault(); var q = PL[+z.getAttribute('data-zp')]; if (!q) return;
    V.ks = null; V.grp = null; V.sel = +z.getAttribute('data-zp'); V.lat = q.lat; V.lon = q.lon; V.z = isAuto(q) ? zCap(12) : zCap(15); render();
  });
  document.addEventListener('input', function (e) {
    var t = e.target, k = t.getAttribute && t.getAttribute('data-cc');
    if (k) { CATS[k][1] = t.value; ST.colors[k] = t.value; save(); t.closest('.sw').querySelector('svg').outerHTML = pin(t.value); render(); list(); }
  });
  window.addEventListener('resize', render);
  if (window.MutationObserver) new MutationObserver(function () {
    var t = mode(); if (t === ST.th) { render(); return; }
    ST.th = t; ST.tile = ''; ST.off = false; note = ''; fails = 0; loads = 0; save(); keep();
    V.z = Math.min(V.z, TL[curTile()][2]); ui(); render();
  }).observe(document.body, { attributes: true, attributeFilter: ['data-theme'] });
  window.addEventListener('storage', function (e) {   // другая вкладка или карта сменила слой: эта карта следует за ней
    if (e.key !== 'gensite.map2' || !e.newValue) return;
    try {
      var o = JSON.parse(e.newValue) || {}; if (o.th !== mode()) return;
      var nt = o.tile && TL[o.tile] ? o.tile : '', no = !!o.off && !NOOFF;
      if (nt === ST.tile && no === ST.off) return;
      ST.tile = nt; ST.off = no; ST.th = o.th; note = ''; fails = 0; loads = 0;
      V.z = Math.min(V.z, no ? OZ : TL[curTile()][2]); ui(); render();
    } catch (x) {}
  });
  ui(); fit();
  (function () {   // ?kml=путь: метки из KML/KMZ-файла источников поверх карты
    var m = /[?&]kml=([^&]+)/.exec(location.search || ''); if (!m || EMB) return;
    var path = ''; try { path = decodeURIComponent(m[1]); } catch (e) { return; }
    function use() {
      var d = (window.GS_PREVIEW || {})[path]; KN = path.split('/').pop();
      if (!d || d.k !== 'kml') { note = 'Не удалось прочитать ' + KN + '. '; render(); return; }
      GF = []; KP = d.p.map(function (r) { return { name: r[0], lat: r[1], lon: r[2], folder: r[3], desc: r[4], line: r[5] || null }; });
      var mk = /[?&]k=(\d+)/.exec(location.search || ''); V.ks = mk && KP[+mk[1]] ? +mk[1] : null;   // ?k=N: открыта точка N, видны все точки файла
      ui(); fit(true, null, V.ks != null ? KP[V.ks] : null); render();   // выбрана точка: карта приближена только к ней
    }
    if (window.GS_PREVIEW) return use();
    var s = document.createElement('script'); s.src = 'data/previews.js'; s.onload = use; s.onerror = function () { window.GS_PREVIEW = {}; use(); }; document.head.appendChild(s);
  })();
  (function () {   // ?pt=широта,долгота&n=название&f=файл: одна точка (например, GPS из фото) на встроенной карте
    var m = /[?&]pt=(-?[\d.]+),(-?[\d.]+)/.exec(location.search || ''); if (!m || EMB) return;
    var nm = /[?&]n=([^&]*)/.exec(location.search || ''), fl = /[?&]f=([^&]*)/.exec(location.search || ''), dec = function (x) { try { return decodeURIComponent(x[1]); } catch (e) { return ''; } };
    var la = +m[1], lo = +m[2]; if (!isFinite(la) || !isFinite(lo) || Math.abs(la) > 90 || Math.abs(lo) > 180) return;
    KN = fl ? dec(fl).split('/').pop() : 'Координаты';
    GF = []; KP = [{ name: nm ? dec(nm) : 'Точка', lat: la, lon: lo, folder: 'GPS', desc: '', line: null }];
    V.ks = 0; ui(); fit(true); V.z = zCap(17); V.lat = la; V.lon = lo; render();
  })();
  var h = EMB ? '' : (location.hash || '').slice(1);
  PL.forEach(function (p, i) { if (p.id === h) { V.sel = i; V.lat = p.lat; V.lon = p.lon; V.z = isAuto(p) ? zCap(12) : zCap(14); } });
  render();
})();
