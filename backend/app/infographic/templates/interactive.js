/* Infographic interaction layer. Dependency-free, offline, inlined into the HTML output.
   Reads the plan data from <script id="plan-data"> and enhances the server-rendered markup.
   If this script fails, the page is still the complete static infographic. */
(function () {
  'use strict';
  var root = document.getElementById('infographic');
  var dataEl = document.getElementById('plan-data');
  if (!root || !dataEl) return;
  var D;
  try { D = JSON.parse(dataEl.textContent); } catch (e) { return; }

  var ui = D.ui || {};
  var sources = {};
  (D.sources || []).forEach(function (s) { sources[s.n] = s; });
  var doc = document.documentElement;
  var reduce = !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  if (!reduce) doc.classList.add('anim');

  function $(sel, ctx) { return (ctx || root).querySelector(sel); }
  function $$(sel, ctx) { return Array.prototype.slice.call((ctx || root).querySelectorAll(sel)); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function fmt(tpl, vars) { return String(tpl || '').replace(/\{(\w+)\}/g, function (_, k) { return vars[k] != null ? vars[k] : ''; }); }
  function clip(s, n) { s = String(s || '').replace(/\s+/g, ' ').trim(); return s.length > n ? s.slice(0, n - 1) + '…' : s; }
  function raf(fn) { return window.requestAnimationFrame ? window.requestAnimationFrame(fn) : setTimeout(fn, 16); }

  /* ---------- accessibility: make interactive surfaces keyboard-reachable ---------- */
  $$('.bar-row, .m-head, .kpi-card, .tile, .key-card, .p-card, .t-card, .refs, .j-seg').forEach(function (el) {
    el.setAttribute('tabindex', '0');
    el.setAttribute('role', 'button');
  });
  root.addEventListener('keydown', function (e) {
    if ((e.key === 'Enter' || e.key === ' ') && e.target.getAttribute && e.target.getAttribute('role') === 'button') {
      e.preventDefault(); e.target.click();
    }
  });

  /* ---------- reading progress ---------- */
  var bar = document.getElementById('read-progress');
  var ticking = false;
  function onScroll() {
    if (ticking) return; ticking = true;
    raf(function () {
      ticking = false;
      var h = doc.scrollHeight - window.innerHeight;
      if (bar) bar.style.width = (h > 0 ? Math.min(100, window.scrollY / h * 100) : 0) + '%';
      updateTimeline();
    });
  }
  window.addEventListener('scroll', onScroll, { passive: true });
  window.addEventListener('resize', onScroll);

  /* ---------- reveal on scroll, bar growth, count-up ---------- */
  var REVEAL = '.kpi-card, .highlight-item, .chart, .tile, .key-card, .sum-stat, .sum-tldr, .sum-h, .sum-bottom, .p-card, .t-card, .m-head, .chapter, .takeaway, .ruler, .journey, .summary';
  $$(REVEAL).forEach(function (el) { el.classList.add('reveal'); });
  var NUM = /^([^\d]*)(\d[\d,]*(?:\.\d+)?)([^\d]*)$/;

  function countUp(el) {
    if (reduce || el.__counting) return;
    var final = el.getAttribute('data-final') || el.textContent;
    el.setAttribute('data-final', final);
    var m = NUM.exec(final);
    if (!m) return;
    var target = parseFloat(m[2].replace(/,/g, ''));
    if (!m[1] && !m[3].trim() && target >= 1000 && target <= 2100 && m[2].indexOf(',') < 0) return;   // a year, not a quantity
    if (!isFinite(target) || target === 0) return;
    var dec = (m[2].split('.')[1] || '').length, commas = m[2].indexOf(',') > -1;
    var t0 = null, dur = 900;
    el.__counting = true;
    function step(ts) {
      if (t0 === null) t0 = ts;
      var p = Math.min(1, (ts - t0) / dur), e = 1 - Math.pow(1 - p, 3);
      var v = (target * e).toFixed(dec);
      if (commas) { var parts = v.split('.'); parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ','); v = parts.join('.'); }
      el.textContent = p >= 1 ? final : m[1] + v + m[3];
      if (p < 1) raf(step); else el.__counting = false;
    }
    raf(step);
  }

  var io = null;
  function enter(el) {
    el.classList.add('in');
    $$('.kpi-value, .highlight-value, .bar-value, .stat-value', el).forEach(countUp);
    if (el.matches('.kpi-value, .highlight-value, .bar-value, .stat-value')) countUp(el);
  }
  function observeAll() {
    var targets = $$(REVEAL + ', .bar-row');
    if (!('IntersectionObserver' in window)) { targets.forEach(enter); return; }
    if (io) io.disconnect();
    io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) { if (en.isIntersecting) { enter(en.target); io.unobserve(en.target); } });
    }, { threshold: 0.12 });
    targets.forEach(function (el) { io.observe(el); });
  }
  observeAll();

  /* ---------- tooltip ---------- */
  var tip = document.createElement('div');
  tip.id = 'tip'; tip.setAttribute('role', 'tooltip');
  document.body.appendChild(tip);
  var pinned = false;

  function placeTip(x, y) {
    var w = tip.offsetWidth, h = tip.offsetHeight, pad = 12;
    var left = x + 16, top = y + 18;
    if (left + w > window.innerWidth - pad) left = x - w - 16;
    if (left < pad) left = pad;
    if (top + h > window.innerHeight - pad) top = y - h - 14;
    if (top < pad) top = pad;
    tip.style.left = left + 'px'; tip.style.top = top + 'px';
  }
  function showTip(html, x, y, pin) {
    tip.innerHTML = html;
    tip.classList.toggle('pinned', !!pin);
    pinned = !!pin;
    tip.classList.add('show');
    placeTip(x, y);
  }
  function hideTip(force) {
    if (pinned && !force) return;
    pinned = false;
    tip.classList.remove('show', 'pinned');
    $$('.sources li.is-hit').forEach(function (li) { li.classList.remove('is-hit'); });
  }
  function srcLine(n) {
    var s = sources[n]; if (!s) return '';
    return '[' + n + '] ' + esc(s.label) + (s.page ? ' · ' + esc(fmt(ui.page, { p: s.page })) : '');
  }
  function barTip(row) {
    var d = row.dataset, v = parseFloat(d.value), rank = parseInt(d.rank, 10), count = d.count;
    var max = 0;
    $$('.bar-row', row.parentNode).forEach(function (r) { max = Math.max(max, parseFloat(r.dataset.value) || 0); });
    var rel = rank === 1 ? ui.top : fmt(ui.of_top, { p: max > 0 ? Math.round(v / max * 100) : 0 });
    var refs = (d.refs || '').split(',').filter(Boolean).slice(0, 2).map(srcLine).join('<br>');
    return '<b>' + esc(d.title) + '</b><span class="tip-big">' + esc(d.display) + '</span>' +
      '<div class="tip-meta">' + esc(fmt(ui.rank, { r: rank, n: count })) + ' · ' + esc(rel) + '</div>' +
      (refs ? '<div class="tip-src">' + refs + '</div>' : '');
  }

  root.addEventListener('mousemove', function (e) {
    if (pinned) return;
    var row = e.target.closest && e.target.closest('.bar-row');
    var mark = e.target.closest && e.target.closest('.r-mark');
    if (row) showTip(barTip(row), e.clientX, e.clientY);
    else if (mark) showTip('<b>' + esc(mark.dataset.title) + '</b><div class="tip-meta">' + esc(mark.dataset.date) + '</div>', e.clientX, e.clientY);
    else hideTip();
  });
  root.addEventListener('mouseleave', function () { hideTip(); });
  root.addEventListener('focusin', function (e) {
    if (pinned) return;
    var row = e.target.closest && e.target.closest('.bar-row');
    if (!row) return;
    var r = row.getBoundingClientRect();
    showTip(barTip(row), r.left + r.width / 2, r.top);
  });
  root.addEventListener('focusout', function () { hideTip(); });

  /* source references: "[1–3, 5]" -> numbers (mirrors formatting.format_refs) */
  function parseRefs(text) {
    var out = [];
    String(text).replace(/[\[\]]/g, '').split(',').forEach(function (part) {
      var m = /^\s*(\d+)\s*[–-]\s*(\d+)\s*$/.exec(part);
      if (m) { for (var i = +m[1]; i <= +m[2]; i++) out.push(i); }
      else if (/^\s*\d+\s*$/.test(part)) out.push(parseInt(part, 10));
    });
    return out;
  }
  function showRefs(el) {
    var nums = parseRefs(el.textContent);
    var html = '<b>' + esc(ui.sources) + '</b>';
    nums.forEach(function (n) {
      var s = sources[n]; if (!s) return;
      html += '<div class="tip-src">' + srcLine(n) + '<em>' + esc(clip(s.excerpt, 240)) + '</em></div>';
    });
    html += '<button type="button" data-close>' + esc(ui.close) + '</button>';
    var r = el.getBoundingClientRect();
    showTip(html, r.left, r.bottom, true);
    $$('.sources li').forEach(function (li) {
      var set = (li.getAttribute('data-nums') || '').split(',').map(Number);
      li.classList.toggle('is-hit', nums.some(function (n) { return set.indexOf(n) > -1; }));
    });
  }
  tip.addEventListener('click', function (e) { if (e.target.closest('[data-close]')) hideTip(true); });
  document.addEventListener('click', function (e) {
    if (pinned && !e.target.closest('#tip') && !e.target.closest('.refs')) hideTip(true);
  });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') hideTip(true); });

  /* ---------- spotlight (linked highlighting across every chart) ---------- */
  var focusId = null;
  function setFocus(id) {
    focusId = id || null;
    $$('[data-item]').forEach(function (el) { el.classList.toggle('dim', !!focusId && el.getAttribute('data-item') !== focusId); });
    $$('[data-focus]').forEach(function (b) { b.classList.toggle('is-on', (b.getAttribute('data-focus') || null) === focusId); });
  }

  /* ---------- sorting (FLIP-animated) ---------- */
  var ranked = true;
  function sortWithFlip() {
    var boxes = $$('.bars');
    var firsts = new Map();
    boxes.forEach(function (box) { $$('.bar-row', box).forEach(function (r) { firsts.set(r, r.getBoundingClientRect().top); }); });
    ranked = !ranked;
    boxes.forEach(function (box) {
      $$('.bar-row', box).sort(function (a, b) {
        var ka = ranked ? +a.dataset.rank : +a.dataset.orig, kb = ranked ? +b.dataset.rank : +b.dataset.orig;
        return ka - kb || a.dataset.orig - b.dataset.orig;
      }).forEach(function (r) { box.appendChild(r); });
    });
    if (reduce) return;
    firsts.forEach(function (top, r) {
      var dy = top - r.getBoundingClientRect().top;
      if (!dy) return;
      r.style.transition = 'none'; r.style.transform = 'translateY(' + dy + 'px)';
      raf(function () { raf(function () { r.style.transition = 'transform .45s ease'; r.style.transform = ''; }); });
    });
  }

  /* ---------- process stepper ---------- */
  var steps = $$('.p-card'), segs = $$('.j-seg'), idx = -1, timer = null;
  var counter = $('[data-step-counter]');
  function isRtl() { return D.rtl; }
  function activate(i, scroll) {
    idx = i;
    steps.forEach(function (c, k) {
      c.classList.toggle('is-active', k === i);
      c.classList.toggle('dim', i > -1 && k !== i);
    });
    segs.forEach(function (s, k) {
      s.classList.toggle('is-active', k === i);
      s.classList.toggle('is-done', i > -1 && k < i);
    });
    if (counter) counter.textContent = i > -1 ? fmt(ui.step, { i: i + 1, n: steps.length }) : '';
    if (scroll && i > -1) steps[i].scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'center' });
  }
  function stopPlay() {
    if (timer) { clearInterval(timer); timer = null; }
    var b = $('[data-action="play"]'); if (b) b.classList.remove('is-on');
  }
  function go(d) { stopPlay(); activate(Math.max(0, Math.min(steps.length - 1, (idx < 0 && d < 0 ? 0 : idx + d))), true); }
  function play() {
    var b = $('[data-action="play"]');
    if (timer) { stopPlay(); return; }
    if (idx >= steps.length - 1) activate(-1);
    if (b) b.classList.add('is-on');
    function tick() {
      if (idx >= steps.length - 1) { stopPlay(); return; }
      activate(idx + 1, true);
    }
    tick(); timer = setInterval(tick, 2200);
  }
  if (steps.length) {
    document.addEventListener('keydown', function (e) {
      if (e.target.matches && e.target.matches('input, textarea')) return;
      var fwd = isRtl() ? 'ArrowLeft' : 'ArrowRight', back = isRtl() ? 'ArrowRight' : 'ArrowLeft';
      if (e.key === fwd) { e.preventDefault(); go(1); }
      else if (e.key === back) { e.preventDefault(); go(-1); }
    });
  }

  /* ---------- timeline: reached state + ruler progress ---------- */
  var rows = $$('.t-row'), marks = $$('.r-mark'), rprog = $('.ruler-progress');
  function updateTimeline() {
    if (!rows.length) return;
    var line = window.innerHeight * 0.6, last = 0;
    rows.forEach(function (r, i) {
      var reached = r.getBoundingClientRect().top < line;
      r.classList.toggle('reached', reached);
      if (reached) last = i + 1;
    });
    marks.forEach(function (m) { m.classList.toggle('is-active', +m.dataset.n <= last); });
    if (rprog) {
      var cur = marks.filter(function (m) { return +m.dataset.n <= last; }).pop();
      rprog.style.width = (cur ? cur.dataset.pct : 0) + '%';
    }
  }

  /* ---------- toolbar actions ---------- */
  function setBtn(action, on) {
    var b = $('[data-action="' + action + '"]');
    if (b) { b.classList.toggle('is-on', on); b.setAttribute('aria-pressed', on ? 'true' : 'false'); }
  }
  function act(name, btn) {
    if (name === 'sort') { sortWithFlip(); setBtn('sort', !ranked); }
    else if (name === 'extremes') { var hidden = root.classList.toggle('hide-extremes'); setBtn('extremes', !hidden); }
    else if (name === 'expand') {
      var open = !btn.classList.contains('is-on');
      $$('.t-card, .tile, .key-card').forEach(function (c) { c.classList.toggle('is-open', open); });
      btn.classList.toggle('is-on', open);
    }
    else if (name === 'prev') go(-1);
    else if (name === 'next') go(1);
    else if (name === 'play') play();
    else if (name === 'replay') replay();
    else if (name === 'reset') reset();
  }
  function replay() {
    $$('.reveal.in, .bar-row.in').forEach(function (el) { el.classList.remove('in'); });
    $$('[data-final]').forEach(function (el) { el.textContent = el.getAttribute('data-final'); el.__counting = false; });
    void root.offsetWidth;
    window.scrollTo({ top: 0, behavior: reduce ? 'auto' : 'smooth' });
    setTimeout(observeAll, 60);
  }
  function reset() {
    stopPlay(); hideTip(true); setFocus(null); activate(-1);
    $$('.is-open').forEach(function (c) { c.classList.remove('is-open'); });
    var ex = $('[data-action="expand"]'); if (ex) ex.classList.remove('is-on');
    if (!ranked) { sortWithFlip(); setBtn('sort', false); }
    if (root.classList.contains('hide-extremes')) { root.classList.remove('hide-extremes'); setBtn('extremes', true); }
  }

  /* ---------- one delegated click handler ---------- */
  root.addEventListener('click', function (e) {
    var t = e.target;
    var ref = t.closest('.refs');
    if (ref) { e.stopPropagation(); if (pinned) hideTip(true); showRefs(ref); return; }
    var btn = t.closest('[data-action]');
    if (btn) { act(btn.getAttribute('data-action'), btn); return; }
    var fb = t.closest('[data-focus]');
    if (fb) { setFocus(fb.getAttribute('data-focus')); return; }
    if (t.closest('.r-mark')) return;               // native anchor scroll
    var seg = t.closest('.j-seg');
    if (seg) { stopPlay(); activate(+seg.dataset.step - 1, true); return; }
    var pc = t.closest('.p-card');
    if (pc) { stopPlay(); activate(steps.indexOf(pc) === idx ? -1 : steps.indexOf(pc), false); return; }
    var card = t.closest('.t-card, .tile, .key-card');
    if (card) { card.classList.toggle('is-open'); return; }
    var spot = t.closest('.bar-row, .m-head, .m-cell, .kpi-card');
    if (spot) { var id = spot.getAttribute('data-item'); setFocus(id === focusId ? null : id); }
  });

  onScroll();
  window.__infographic = { setFocus: setFocus, activate: activate, replay: replay, reset: reset };
})();
