/* HRH workspace behaviour, injected once into the Streamlit page (window.parent of a zero-height component).
 *  - guided tour: spotlight + explanation panel, 7 steps, Back / Next / Skip, auto-positioned, keyboard friendly;
 *    finishing or skipping clicks a hidden Streamlit button so the choice is saved for this HR user;
 *  - page transition when the workspace page changes;
 *  - a pixel loading bar while Streamlit is working;
 *  - count-up for KPI numbers (.px-count[data-to]).
 * Everything respects prefers-reduced-motion.
 */
(function (W) {
  'use strict';
  if (W.HRH_APP) return;
  const D = W.document;
  const reduced = () => W.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const main = () => D.querySelector('[data-testid="stMain"]');
  const visible = (el) => {
    if (!el) return false;
    const r = el.getBoundingClientRect();
    return r.width > 4 && r.height > 4 && getComputedStyle(el).visibility !== 'hidden';
  };

  /* ---------------------------------------------------------------- page transition */
  let lastPath = W.location.pathname;
  function pageEnter() {
    const box = D.querySelector('[data-testid="stMainBlockContainer"]');
    if (!box || reduced() || !box.animate) return;
    box.animate([{ opacity: 0, transform: 'translateY(18px)', filter: 'blur(6px)' },
                 { opacity: 1, transform: 'none', filter: 'blur(0)' }],
                { duration: 620, easing: 'cubic-bezier(.16,1,.3,1)' });
  }

  function splitTitle(h) {
    if (h.dataset.split || reduced()) return;
    h.dataset.split = '1';
    const target = h.querySelector('[data-heading-text]') || (h.children.length ? null : h);
    if (!target || !target.textContent.trim()) return;
    const esc = (w) => w.replace(/&/g, '&amp;').replace(/</g, '&lt;');
    target.innerHTML = target.textContent.split(/(\s+)/)
      .map((w, i) => (/\s+/.test(w) ? w : `<span class="hrh-w" style="--i:${i}">${esc(w)}</span>`)).join('');
  }

  function tagCard(el) {
    el.dataset.cardChecked = '1';
    const cs = getComputedStyle(el);
    if (cs.borderTopStyle === 'solid' && parseFloat(cs.borderTopWidth) > 0) el.classList.add('hrh-card');
  }

  D.addEventListener('pointermove', (e) => {
    const card = e.target.closest && e.target.closest('.hrh-card, .kpi');
    if (!card) return;
    const r = card.getBoundingClientRect();
    card.style.setProperty('--mx', `${e.clientX - r.left}px`);
    card.style.setProperty('--my', `${e.clientY - r.top}px`);
  }, { passive: true });

  /* ---------------------------------------------------------------- loading bar */
  const bar = D.createElement('div');
  bar.className = 'hrh-load';
  bar.setAttribute('aria-hidden', 'true');
  bar.innerHTML = Array.from({ length: 24 }, (_, i) => `<i style="--i:${i}"></i>`).join('');
  D.body.appendChild(bar);
  let loadTimer = null;
  function running() {
    const w = D.querySelector('[data-testid="stStatusWidget"]');
    return !!(w && w.textContent && /running|stop/i.test(w.textContent));
  }

  /* ---------------------------------------------------------------- count-up */
  function countUp(el) {
    if (el.dataset.done) return;
    el.dataset.done = '1';
    const to = parseFloat(el.dataset.to || '0'), suffix = el.dataset.suffix || '';
    if (reduced() || !isFinite(to) || to === 0) { el.textContent = to + suffix; return; }
    const t0 = performance.now(), dur = 900;
    const step = (t) => {
      const p = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - p, 3);
      el.textContent = Math.round(to * e) + suffix;
      if (p < 1) W.requestAnimationFrame(step);
    };
    W.requestAnimationFrame(step);
  }

  /* ---------------------------------------------------------------- loading orb: a turning sphere of dots */
  function orb(el) {
    el.dataset.on = '1';
    const S = 44, dpr = Math.min(W.devicePixelRatio || 1, 2), cv = D.createElement('canvas');
    cv.width = S * dpr; cv.height = S * dpr;
    el.appendChild(cv);
    const ctx = cv.getContext('2d'), N = 200, pts = [];
    for (let i = 0; i < N; i++) {
      const y = 1 - (i / (N - 1)) * 2, r = Math.sqrt(1 - y * y), a = i * 2.39996;
      pts.push([Math.cos(a) * r, y, Math.sin(a) * r]);
    }
    const t0 = performance.now();
    const frame = (t) => {
      if (!el.isConnected) return;
      const s = (t - t0) / 1000, ry = s * 1.1, rx = 0.45 + Math.sin(s * 0.7) * 0.25;
      const breathe = 1 + Math.sin(s * 2.2) * 0.06, R = S * 0.36 * breathe;
      const cy = Math.cos(ry), sy = Math.sin(ry), cx = Math.cos(rx), sx = Math.sin(rx);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, S, S);
      for (let i = 0; i < N; i++) {
        const [x0, y0, z0] = pts[i];
        const x1 = x0 * cy + z0 * sy, z1 = -x0 * sy + z0 * cy;
        const y2 = y0 * cx - z1 * sx, z2 = y0 * sx + z1 * cx;
        const depth = (z2 + 1) / 2;
        const p = 1.6 / (2.6 - z2);
        ctx.globalAlpha = 0.18 + depth * 0.82;
        ctx.fillStyle = depth > 0.72 ? '#F4F4F5' : '#A78BFA';
        const d = 0.7 + depth * 1.2;
        ctx.fillRect(S / 2 + x1 * R * p - d / 2, S / 2 + y2 * R * p - d / 2, d, d);
      }
      W.requestAnimationFrame(frame);
    };
    if (reduced()) { frame(t0 + 900); return; }
    W.requestAnimationFrame(frame);
  }

  let pending = false;
  new W.MutationObserver(() => {
    if (pending) return;
    pending = true;
    W.requestAnimationFrame(() => {
      pending = false;
      D.querySelectorAll('.px-count[data-to]:not([data-done])').forEach(countUp);
      D.querySelectorAll('.hrh-orb:not([data-on])').forEach(orb);
      D.querySelectorAll('[data-testid="stMain"] h1:not([data-split])').forEach(splitTitle);
      D.querySelectorAll('[data-testid="stMain"] [data-testid="stVerticalBlock"]:not([data-card-checked])').forEach(tagCard);
      if (W.location.pathname !== lastPath) { lastPath = W.location.pathname; pageEnter(); }
      const busy = running();
      clearTimeout(loadTimer);
      if (busy) loadTimer = setTimeout(() => bar.classList.add('on'), 250);
      else bar.classList.remove('on');
    });
  }).observe(D.body, { childList: true, subtree: true, characterData: true });

  /* ---------------------------------------------------------------- sidebar tooltips: one at a time, quick fade */
  const tip = D.createElement('div');
  tip.className = 'hrh-tip';
  tip.setAttribute('role', 'tooltip');
  D.body.appendChild(tip);
  let tipTimer = null, tipFor = null;
  function tipKey(el) {
    if (el.closest('.st-key-nav_guideline')) return 'guideline';
    const href = (el.getAttribute('href') || '').split('?')[0].replace(/\/$/, '');
    return href.slice(href.lastIndexOf('/') + 1);
  }
  function hideTip() {
    clearTimeout(tipTimer);
    tipFor = null;
    tip.classList.remove('on');
  }
  D.addEventListener('pointerover', (e) => {
    const el = e.target.closest && e.target.closest(
      '[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"], [data-testid="stSidebar"] .st-key-nav_guideline button');
    if (!el) { if (tipFor) hideTip(); return; }
    if (el === tipFor) return;
    const text = (W.HRH_TIPS || {})[tipKey(el)];
    if (!text) return;
    hideTip();
    tipFor = el;
    tipTimer = setTimeout(() => {
      if (tipFor !== el) return;
      const r = el.getBoundingClientRect();
      tip.textContent = text;
      tip.style.left = (r.right + 10) + 'px';
      tip.style.top = (r.top + r.height / 2) + 'px';
      tip.classList.add('on');
    }, 220);
  }, true);
  D.addEventListener('pointerdown', hideTip, true);
  D.addEventListener('scroll', hideTip, true);

  /* ---------------------------------------------------------------- guided tour */
  let tour = null;

  function sel(list) {
    for (const s of list || []) {
      const el = D.querySelector(s);
      if (visible(el)) return el;
    }
    return null;
  }

  function build() {
    const root = D.createElement('div');
    root.className = 'hrh-tour';
    root.innerHTML =
      '<div class="hrh-tour-shade"></div><div class="hrh-tour-spot"></div>' +
      '<div class="hrh-tour-tip" role="dialog" aria-modal="true" aria-labelledby="hrh-tour-title" aria-describedby="hrh-tour-body">' +
      '<div class="hrh-tour-top"><span class="hrh-tour-count" aria-live="polite"></span><span class="hrh-tour-pips"></span></div>' +
      '<h3 id="hrh-tour-title"></h3><div id="hrh-tour-body"></div>' +
      '<div class="hrh-tour-actions"><button type="button" class="hrh-tour-skip">Skip tutorial</button>' +
      '<span class="hrh-tour-nav"><button type="button" class="hrh-tour-back">Back</button>' +
      '<button type="button" class="hrh-tour-next">Next</button></span></div></div>';
    D.body.appendChild(root);
    return root;
  }

  function place() {
    if (!tour) return;
    const { root, steps, i } = tour, s = steps[i];
    const spot = root.querySelector('.hrh-tour-spot'), tip = root.querySelector('.hrh-tour-tip');
    const el = sel(s.target), vw = W.innerWidth, vh = W.innerHeight, pad = 8, gap = 16;
    const narrow = vw < 720;
    tip.classList.toggle('docked', narrow);
    if (!el) {
      root.classList.add('centred');
      spot.style.cssText = `left:${vw / 2}px;top:${vh / 2}px;width:0;height:0;`;
      tip.style.cssText = '';
      return;
    }
    root.classList.remove('centred');
    const r = el.getBoundingClientRect();
    const x = Math.max(4, r.left - pad), y = Math.max(4, r.top - pad);
    const w = Math.min(vw - x - 4, r.width + pad * 2), h = Math.min(vh - y - 4, r.height + pad * 2);
    spot.style.cssText = `left:${x}px;top:${y}px;width:${w}px;height:${h}px;`;
    if (narrow) { tip.style.cssText = ''; return; }
    const tw = tip.offsetWidth, th = tip.offsetHeight;
    const cy = Math.min(Math.max(8, y), vh - th - 8), cx = Math.min(Math.max(8, x), vw - tw - 8);
    const options = [
      [x + w + gap, cy], [cx, y + h + gap], [cx, y - th - gap], [x - tw - gap, cy],
    ];
    let best = options.find(([l, t]) => l >= 8 && t >= 8 && l + tw <= vw - 8 && t + th <= vh - 8);
    if (!best) best = [vw - tw - 16, vh - th - 16];
    const [l, t] = best;
    tip.style.cssText = `left:${Math.min(Math.max(8, l), vw - tw - 8)}px;top:${Math.min(Math.max(8, t), vh - th - 8)}px;`;
  }

  function show(i) {
    const { root, steps } = tour;
    tour.i = i;
    const s = steps[i], last = i === steps.length - 1;
    root.querySelector('.hrh-tour-count').textContent = `Step ${i + 1} of ${steps.length}`;
    root.querySelector('.hrh-tour-pips').innerHTML =
      steps.map((_, k) => `<i class="${k < i ? 'done' : k === i ? 'on' : ''}"></i>`).join('');
    root.querySelector('#hrh-tour-title').textContent = s.title;
    root.querySelector('#hrh-tour-body').innerHTML = s.body;
    const back = root.querySelector('.hrh-tour-back'), next = root.querySelector('.hrh-tour-next');
    back.disabled = i === 0;
    next.textContent = last ? 'Finish' : 'Next';
    root.querySelector('.hrh-tour-skip').style.visibility = last ? 'hidden' : 'visible';
    const tip = root.querySelector('.hrh-tour-tip');
    if (!reduced() && tip.animate) {
      tip.animate([{ opacity: 0, transform: 'translateY(8px)' }, { opacity: 1, transform: 'none' }],
                  { duration: 380, easing: 'cubic-bezier(.16,1,.3,1)' });
    }
    const el = sel(s.target);
    if (el && el.scrollIntoView) {
      const r = el.getBoundingClientRect();
      if (r.top < 70 || r.bottom > W.innerHeight - 40) el.scrollIntoView({ block: 'center', behavior: reduced() ? 'auto' : 'smooth' });
    }
    place();
    setTimeout(place, 420);
    next.focus({ preventScroll: true });
  }

  function end(result) {
    if (!tour) return;
    const { root, done, skip } = tour;
    W.removeEventListener('resize', tour.onMove);
    const m = main();
    if (m) m.removeEventListener('scroll', tour.onMove);
    D.removeEventListener('keydown', tour.onKey, true);
    root.classList.add('out');
    setTimeout(() => root.remove(), reduced() ? 0 : 320);
    tour = null;
    const btn = D.querySelector(result === 'completed' ? done : skip);
    if (btn) btn.click();
  }

  let lastId = null, starts = 0;
  function start(cfg) {
    if (cfg.id && cfg.id === lastId) return;
    lastId = cfg.id || null;
    starts += 1;
    if (tour) end(null);
    const root = build();
    let raf = 0;
    const onMove = () => { cancelAnimationFrame(raf); raf = W.requestAnimationFrame(place); };
    const onKey = (e) => {
      if (!tour) return;
      if (e.key === 'Escape') { e.preventDefault(); end('skipped'); }
      else if (e.key === 'ArrowRight') { e.preventDefault(); tour.i < tour.steps.length - 1 ? show(tour.i + 1) : end('completed'); }
      else if (e.key === 'ArrowLeft' && tour.i > 0) { e.preventDefault(); show(tour.i - 1); }
      else if (e.key === 'Tab') {
        const f = [...root.querySelectorAll('button:not([disabled])')];
        const k = f.indexOf(D.activeElement);
        e.preventDefault();
        f[(k + (e.shiftKey ? -1 : 1) + f.length) % f.length].focus();
      }
    };
    tour = { root, steps: cfg.steps, i: 0, done: cfg.done, skip: cfg.skip, onMove, onKey };
    root.querySelector('.hrh-tour-next').onclick = () => (tour.i < tour.steps.length - 1 ? show(tour.i + 1) : end('completed'));
    root.querySelector('.hrh-tour-back').onclick = () => tour.i > 0 && show(tour.i - 1);
    root.querySelector('.hrh-tour-skip').onclick = () => end('skipped');
    W.addEventListener('resize', onMove);
    const m = main();
    if (m) m.addEventListener('scroll', onMove, { passive: true });
    D.addEventListener('keydown', onKey, true);
    show(0);
    W.requestAnimationFrame(() => root.classList.add('in'));
    setTimeout(() => root.classList.add('in'), 60);
  }

  D.addEventListener('click', (e) => {
    const item = e.target.closest && e.target.closest('[data-testid="stPopoverBody"] button');
    if (!item) return;
    W.setTimeout(() => {
      if (!D.querySelector('[data-testid="stPopoverBody"]')) return;
      D.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', code: 'Escape', keyCode: 27, bubbles: true }));
      W.setTimeout(() => {
        const open = D.querySelector('[data-testid="stPopoverBody"]');
        const trigger = D.querySelector('[data-testid="stPopover"] button[aria-expanded="true"]');
        if (open && trigger) trigger.click();
      }, 120);
    }, 60);
  }, true);


  W.HRH_APP = { tour: start, endTour: end, pageEnter, starts: () => starts };
})(window.parent);
