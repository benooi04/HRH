/* HRH landing page choreography (ported from landing_prototype/index.html).
   Loaded into the Streamlit page by the zero-height loader in landing.py, after gsap, ScrollTrigger and Lenis.
   Streamlit scrolls inside [data-testid="stMain"], not the window, so Lenis and every ScrollTrigger use that element.
   HRHL.init() is safe to call repeatedly: it starts once per landing render and cleans up when the page goes away. */
(function () {
  if (window.HRHL) return;
  let live = null;

  function start(root) {
    const $ = s => root.querySelector(s), $$ = s => [...root.querySelectorAll(s)];
    const scroller = document.querySelector('[data-testid="stMain"]');
    const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
    const mobile = () => innerWidth <= 820;
    const VW = () => scroller.clientWidth, VH = () => scroller.clientHeight;
    const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
    const seg = (p, a, b) => clamp((p - a) / (b - a));
    const ease = t => t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
    const offs = [];
    const on = (el, ev, fn) => { el.addEventListener(ev, fn); offs.push(() => el.removeEventListener(ev, fn)); };
    const IMG = 'app/static/img/landing/ooi_cut.webp';

    const mb = $('#menuBtn'), menu = $('#menu');
    on(mb, 'click', () => { const o = menu.classList.toggle('open'); mb.setAttribute('aria-expanded', o); });
    on(document, 'click', e => { if (!menu.contains(e.target) && !mb.contains(e.target)) { menu.classList.remove('open'); mb.setAttribute('aria-expanded', false); } });

    const screenEl = $('#screen'), app = $('#app');
    const fit = () => { if (!app) return; const r = screenEl.clientWidth / 960; if (!r) return; app.style.transform = `scale(${r})`; app.style.height = screenEl.clientHeight / r + 'px'; };

    /* ---------- ring of HRH cards (demo data) ---------- */
    const T = [
      `<div class="k">Lim Jia Hui · Python Dev</div><div class="r" style="margin-top:4px"><span class="v">87%</span><span class="tag t-strong">Strong match</span></div><div class="k" style="margin-top:4px">Tech 90 · Pers 78</div>`,
      `<div class="k">Applicants by band</div><div class="spark"><i class="h" style="height:45%"></i><i class="h" style="height:80%"></i><i style="height:100%"></i><i style="height:60%"></i><i style="height:35%"></i><i class="h" style="height:70%"></i><i style="height:50%"></i></div>`,
      `<div class="k">Skills from resume</div><div class="chips"><span>Python</span><span>Django</span><span>Docker</span><span class="n">Kubernetes</span></div>`,
      `<div class="k">Big Five vs role</div><div class="tb">O<b style="--w:72%"></b></div><div class="tb">C<b style="--w:81%"></b></div><div class="tb">E<b style="--w:44%"></b></div><div class="tb">A<b style="--w:63%"></b></div>`,
      `<div class="k">Arjun Nair · Python Dev</div><div class="r" style="margin-top:4px"><span class="v">79%</span><span class="tag t-good">Good match</span></div><div class="k" style="margin-top:4px">Tech 82 · Pers 70</div>`,
      `<div class="k">Why this score</div><div class="r" style="margin-top:5px"><span>Python stack</span><span style="color:var(--good)">+0.21</span></div><div class="r"><span>Field fit</span><span style="color:var(--good)">+0.14</span></div><div class="r"><span>No Kubernetes</span><span style="color:var(--low)">−0.05</span></div>`,
      `<div class="k">Questionnaire</div><div class="r" style="margin-top:4px"><span>Statement</span><span class="v">32/50</span></div><div class="tb" style="grid-template-columns:1fr;margin-top:6px"><b style="--w:64%"></b></div>`,
      `<div class="k">Weighting</div><div class="r" style="margin-top:4px"><span>w technical</span><span class="v">0.75</span></div><div class="k" style="margin-top:4px">Personality ≤ 40 %</div>`
    ];
    const ring = $('#ring'), world = $('#world'), portrait = $('#portrait');
    const N = 8, cards = [];
    ring.innerHTML = '';
    for (let i = 0; i < N; i++) {
      const d = document.createElement('div'); d.className = 'rc'; d.innerHTML = T[i % T.length];
      d._a = i / N * Math.PI * 2 + .2; d._y = [-.06, .05, -.02, .07][i % 4]; d._r = 1 + (i % 2) * .08;
      ring.appendChild(d); cards.push(d);
    }
    let head = { x: 0, y: 0, R: 300, s: 1 };
    function layoutRing() {
      const r = portrait.getBoundingClientRect();
      head = { x: r.left + r.width * .5, y: r.top + r.height * .33, R: r.width * (mobile() ? .5 : .4), s: r.height / 900 };
      ring.style.left = head.x + 'px'; ring.style.top = head.y + 'px';
      $('#space').style.perspectiveOrigin = `${head.x}px ${head.y}px`;
    }

    /* ---------- halftone renderer (same-origin image, so getImageData is allowed) ---------- */
    const fx = $('#fx'), ctx = fx.getContext('2d');
    let DPR = 1, W = 0, H = 0;
    function sizeFx() { DPR = Math.min(devicePixelRatio || 1, 1.5); W = fx.clientWidth; H = fx.clientHeight; fx.width = W * DPR; fx.height = H * DPR; }
    const src = new Image(); src.src = IMG;
    const sc = document.createElement('canvas'); let SP = null, SW = 0, SH = 0;
    src.onload = () => {
      SW = 360; SH = Math.round(SW * src.naturalHeight / src.naturalWidth); sc.width = SW; sc.height = SH;
      const c = sc.getContext('2d', { willReadFrequently: true }); c.drawImage(src, 0, 0, SW, SH);
      try { SP = c.getImageData(0, 0, SW, SH).data; } catch (e) { SP = null; }
    };

    function halftone(rect, flip, mode, prog, opts = {}) {
      if (!SP) return;
      const cell = opts.cell || (mobile() ? 9 : 13), band = opts.band || .25, k = .45;
      const span = rect.w + k * rect.h, f = (x, y) => ((x - rect.x) + k * (y - rect.y)) / span;
      const F = prog * (1 + band);
      const edge = mode === 'out' ? F : F - band;
      const lineX = (c, y) => rect.x + c * span - k * (y - rect.y);
      ctx.save(); ctx.beginPath();
      if (mode === 'out') { ctx.moveTo(lineX(edge, 0), 0); ctx.lineTo(W + 10, 0); ctx.lineTo(W + 10, H); ctx.lineTo(lineX(edge, H), H); }
      else { ctx.moveTo(-10, 0); ctx.lineTo(lineX(edge, 0), 0); ctx.lineTo(lineX(edge, H), H); ctx.lineTo(-10, H); }
      ctx.closePath(); ctx.clip();
      if (flip) { ctx.translate(rect.x + rect.w, rect.y); ctx.scale(-1, 1); ctx.drawImage(src, 0, 0, rect.w, rect.h); }
      else ctx.drawImage(src, rect.x, rect.y, rect.w, rect.h);
      ctx.restore();
      const x0 = Math.max(0, rect.x), x1 = Math.min(W, rect.x + rect.w), y0 = Math.max(0, rect.y), y1 = Math.min(H, rect.y + rect.h);
      for (let y = Math.floor(y0 / cell) * cell; y < y1; y += cell) for (let x = Math.floor(x0 / cell) * cell; x < x1; x += cell) {
        const ph = (F - f(x + cell / 2, y + cell / 2)) / band;
        if (ph <= 0 || ph >= 1) continue;
        let u = (x + cell / 2 - rect.x) / rect.w; if (flip) u = 1 - u; const v = (y + cell / 2 - rect.y) / rect.h;
        const px = Math.floor(u * SW), py = Math.floor(v * SH); if (px < 0 || py < 0 || px >= SW || py >= SH) continue;
        const i = (py * SW + px) * 4, a = SP[i + 3] / 255; if (a < .25) continue;
        let r = SP[i], g = SP[i + 1], b = SP[i + 2];
        const L = (r * .3 + g * .59 + b * .11) / 255, w = .5;
        r = Math.min(255, r * (1 - w) + 196 * w * (.3 + L)); g = Math.min(255, g * (1 - w) + 182 * w * (.3 + L)); b = Math.min(255, b * (1 - w) + 255 * w * (.3 + L));
        const t = mode === 'out' ? Math.sin(Math.min(1, ph * 1.1) * Math.PI) * (.9 + L * .5) : (.2 + ph * .9) * (.75 + L * .4);
        const rad = cell * .5 * Math.min(1.5, t * 1.3) * a;
        if (rad < .5) continue;
        ctx.fillStyle = `rgb(${r | 0},${g | 0},${b | 0})`;
        ctx.beginPath(); ctx.arc(x + cell / 2, y + cell / 2, rad, 0, 6.2832); ctx.fill();
      }
    }
    const rectOf = el => { const r = el.getBoundingClientRect(), o = fx.getBoundingClientRect(); return { x: r.left - o.left, y: r.top - o.top, w: r.width, h: r.height }; };

    /* ---------- steps ---------- */
    const titles = ['Create a job posting', 'Upload candidate resumes', 'Analyse candidate information', 'Complete personality assessment', 'Review rankings and explanations'];
    const popData = [
      [['Role template', 'Python Developer'], ['Minimum experience', '1 year']],
      [['Nur_Aina_CV.pdf', 'Extracted ✓'], ['Skills detected', '12']],
      [['Technical score', '98%'], ['Missing skill', 'CI/CD']],
      [['Personality fit', '100%'], ['Conscientiousness', '96th pct']],
      [['Mei Lin Tan', '99% · Strong'], ['Decision', 'Shortlisted by HR']]
    ];
    const popsEl = $('#pops');
    popsEl.innerHTML = '';
    popData.forEach((pair, s) => pair.forEach((d, j) => {
      const e = document.createElement('div'); e.className = 'pop'; e.dataset.s = s + 1; e.dataset.j = j;
      e.innerHTML = `<div class="k">${d[0]}</div><div class="v">${d[1]}</div>`; popsEl.appendChild(e);
    }));
    function placePops() {
      const W0 = VW(), H0 = VH(), gap = 8;
      const cw = Math.max(112, Math.min(150, (W0 * .46) / 5 - gap)), ch = 56;
      const x0 = W0 - 52 - 5 * (cw + gap), y0 = H0 - 34 - 2 * (ch + gap);
      $$('.pop').forEach(e => { const j = +e.dataset.j, s = +e.dataset.s - 1;
        e.style.width = cw + 'px';
        e.style.left = (x0 + s * (cw + gap)) + 'px';
        e.style.top = (y0 + j * (ch + gap)) + 'px'; });
    }
    let cur = 0;
    function setStep(n) {
      if (n === cur) return; cur = n;
      const m = Math.max(1, n);
      $$('.view, .sv').forEach(v => v.classList.toggle('on', +v.dataset.v === m));
      $$('.st').forEach(v => v.classList.toggle('on', +v.dataset.s === m));
      $$('.side .it[data-nav]').forEach(v => v.classList.toggle('on', +v.dataset.nav === m));
      $$('#idx span').forEach((v, i) => { v.classList.toggle('on', i === m - 1); v.textContent = (i === m - 1 ? 'Step ' : '') + '0' + (i + 1); });
      if ($('#vt')) $('#vt').textContent = titles[m - 1];
    }

    function layout() { fit(); sizeFx(); layoutRing(); placePops(); }
    on(window, 'resize', () => { layout(); render(lastP); });

    /* ---------- timeline (p = 0..1 over the pinned film) ---------- */
    const K = { heroOut: [.03, .12], dissolve: [.10, .27], fly: [.20, .33], reveal: [.30, .42], steps: [.43, .84], nothing: [.84, .9], push: [.88, 1] };
    let lastP = 0, spin = 0, ringFly = 0;
    const p2 = $('#p2'), lw = $('#lw'), laptop = $('#laptop'), pimg = $('#pimg');

    function render(p) {
      lastP = p;
      ctx.setTransform(DPR, 0, 0, DPR, 0, 0); ctx.clearRect(0, 0, W, H);

      const ho = ease(seg(p, ...K.heroOut));
      $('#heroCopy').style.opacity = 1 - ho; $('#heroCopy').style.transform = `translateY(${-40 * ho}px)`;
      $('#mark').style.opacity = 1 - ho; $('#mark').style.transform = `translateY(${30 * ho}px)`;
      $('#heroCopy').style.pointerEvents = $('#mark').style.pointerEvents = ho > .5 ? 'none' : '';

      const d = seg(p, ...K.dissolve);
      if (d > 0 && d < 1) { pimg.style.opacity = 0; halftone(rectOf(portrait), false, 'out', d, { band: .32 }); }
      else pimg.style.opacity = d >= 1 ? 0 : 1;
      ringFly = ease(seg(p, ...K.fly));
      world.style.transform = `translateZ(${ringFly * 900}px)`;
      world.style.filter = ringFly > 0 ? `blur(${ringFly * ringFly * 9}px)` : 'none';
      $('#space').style.opacity = 1 - seg(p, .32, .35);

      const rv = seg(p, ...K.reveal);
      $('#s2').style.visibility = p >= K.reveal[0] ? 'visible' : 'hidden';
      if (rv > 0 && rv < 1) { p2.style.opacity = 0; halftone(rectOf(p2), true, 'in', rv, { band: .3, cell: mobile() ? 10 : 15 }); }
      else p2.style.opacity = rv >= 1 ? 1 : 0;
      const lin = ease(seg(p, K.reveal[0] + .05, K.reveal[1] + .02));
      $('#shade').style.opacity = lin; $('#slight').style.opacity = lin;

      const sp = seg(p, ...K.steps);
      const stepN = p < K.steps[0] ? 0 : Math.min(5, 1 + Math.floor(sp * 5));
      setStep(p < K.reveal[1] ? 1 : stepN);
      const stIn = ease(seg(p, K.reveal[1] - .02, K.steps[0] + .01)), stOut = seg(p, K.steps[1] - .01, K.steps[1] + .02);
      $('#steps').style.opacity = stIn * (1 - stOut);
      $('#steps').style.transform = `translateY(${(1 - stIn) * 30}px)`;

      const nIn = seg(p, K.nothing[0], K.nothing[0] + .02), nOut = seg(p, K.nothing[1] - .015, K.nothing[1] + .01);
      $('#nothing').style.opacity = nIn * (1 - nOut); $('#dim').style.opacity = nIn * (1 - nOut);

      const push = ease(seg(p, ...K.push));
      const turn = seg(p, ...K.steps);
      const ry = (mobile() ? -10 : -24) + turn * 8, rx = 5 - turn * 2;
      laptop.style.transform = `rotateY(${ry * (1 - push)}deg) rotateX(${rx * (1 - push)}deg)`;
      const r0 = lw.offsetWidth, lidH = lw.querySelector('.lid').offsetHeight, lidOff = (lw.offsetHeight - lidH) / 2;
      const target = Math.min(VW() / (r0 * .956), VH() / (lidH * .956));
      const s = 1 + (target - 1) * push;
      const cx = (mobile() ? .5 : .64) * VW(), cy = (mobile() ? .52 : .47) * VH();
      const tx = (VW() / 2 - cx) * push, ty = (VH() / 2 - cy + lidOff * s) * push;
      lw.style.transform = `translate(-50%,-50%) translate(${tx}px,${ty + (1 - lin) * 80}px) scale(${s})`;
      lw.style.opacity = lin;
      const zs = $('#zoomShot'), zo = seg(push, .45, .8);
      if (zo > 0) {
        const cur = $('.sv.on');
        if (cur && zs.getAttribute('src') !== cur.getAttribute('src')) zs.setAttribute('src', cur.getAttribute('src'));
        const q = rectOf(screenEl);
        Object.assign(zs.style, { left: q.x + 'px', top: q.y + 'px', width: q.w + 'px', height: q.h + 'px', opacity: zo });
      } else if (zs.style.opacity !== '0') zs.style.opacity = 0;
      p2.style.filter = push > 0 ? `blur(${push * 8}px)` : 'none';
      p2.style.transform = `scale(${1 + push * .3})`;
      if (rv >= 1) p2.style.opacity = 1 - push;
      $('#shade').style.opacity = lin * (1 - push);
      const shown = (p < K.steps[0] || push > 0) ? 0 : stepN;
      if (shown) placePops();
      $$('.pop').forEach(v => { v.classList.toggle('on', +v.dataset.s <= shown); v.classList.toggle('past', +v.dataset.s < shown); });

      const ti = Math.min(6, Math.floor(p * 7));
      $$('#ticks i').forEach((t, i) => t.classList.toggle('on', i === ti));
    }

    let lastScrollP = 0, vel = 0;
    function tickRing(time) {
      vel += ((lastP - lastScrollP) * 40 - vel) * .1; lastScrollP = lastP;
      spin += .0035 + vel * .05;
      const R = head.R * (1 + ringFly * .6);
      for (const c of cards) {
        let a = c._a + spin; a = Math.atan2(Math.sin(a), Math.cos(a));
        const x = Math.sin(a) * R * c._r, z = Math.cos(a) * R * c._r, y = c._y * head.R * 2.4 + Math.sin(time * .8 + c._a * 3) * 5;
        c.style.transform = `translate3d(${x}px,${y}px,${z}px) rotateY(${a * 180 / Math.PI * .78}deg) rotateX(${-c._y * 40}deg) scale(${head.s * (mobile() ? .62 : .82)})`;
        const front = Math.max(0, Math.cos(a));
        c.style.opacity = (z < 0 ? .45 + .3 * (1 + Math.cos(a)) : 1 - front * front * .85) * (1 - seg(lastP, .3, .345));
      }
    }

    /* =================== REST OF THE PAGE =================== */
    const fitShots = () => $$('.shot .frame').forEach(f => { const a = f.querySelector('.app'); if (!a) return; const r = f.clientWidth / 960; a.style.transform = `scale(${r})`; a.style.height = f.clientHeight / r + 'px'; });
    fitShots(); on(window, 'resize', fitShots);

    const pt = $('#philoText'); const words = pt.textContent.trim().split(/\s+/);
    pt.innerHTML = words.map(w => `<span class="${/explanation|potential/.test(w) ? 'h' : ''}">${w}</span>`).join(' ');
    const pw = [...pt.querySelectorAll('span')];

    const SK = ['Python', 'Django', 'Flask', 'FastAPI', 'JavaScript', 'TypeScript', 'React', 'Vue.js', 'Node.js', 'HTML', 'CSS', 'Selenium', 'Cypress', 'Pytest', 'Docker', 'Kubernetes', 'Terraform', 'AWS', 'Azure', 'Jenkins', 'CI/CD', 'Linux', 'PostgreSQL', 'MySQL', 'MongoDB', 'Redis', 'pandas', 'NumPy', 'scikit-learn', 'TensorFlow', 'PyTorch', 'SQL', 'Git'];
    const half = Math.ceil(SK.length / 2), mk = arr => [...arr, ...arr, ...arr].map((t, i) => `<span class="${i % 3 === 1 ? 'alt' : ''}">${t}</span>`).join('');
    $('#sr1').innerHTML = mk(SK.slice(0, half)); $('#sr2').innerHTML = mk(SK.slice(half));

    const fd = $('#footDots'), fctx = fd.getContext('2d');
    function drawFoot(t) {
      if (!SP) return; const d = Math.min(devicePixelRatio || 1, 1.5), w = fd.clientWidth, h = fd.clientHeight;
      if (fd.width !== Math.round(w * d)) { fd.width = w * d; fd.height = h * d; }
      fctx.setTransform(d, 0, 0, d, 0, 0); fctx.clearRect(0, 0, w, h);
      const ph = h * 1.05, pw2 = ph * SW / SH, x0 = w / 2 - pw2 / 2, y0 = h - ph, cell = mobile() ? 8 : 12;
      for (let y = Math.max(0, y0); y < h; y += cell) for (let x = Math.max(0, x0); x < x0 + pw2; x += cell) {
        const px = Math.floor((x - x0) / pw2 * SW), py = Math.floor((y - y0) / ph * SH); if (px < 0 || py < 0 || px >= SW || py >= SH) continue;
        const i = (py * SW + px) * 4, a = SP[i + 3] / 255; if (a < .3) continue;
        const L = (SP[i] * .3 + SP[i + 1] * .59 + SP[i + 2] * .11) / 255, wave = .75 + .25 * Math.sin(t * 1.2 + x * .012 + y * .008);
        const r = cell * .5 * (.2 + L * 1.1) * wave; if (r < .5) continue;
        fctx.fillStyle = `rgba(${150 + L * 95 | 0},${135 + L * 105 | 0},${225 + L * 30 | 0},${.3 + L * .5})`;
        fctx.beginPath(); fctx.arc(x + cell / 2, y + cell / 2, r, 0, 6.2832); fctx.fill();
      }
    }
    let footVisible = false;
    const io = new IntersectionObserver(e => { footVisible = e[0].isIntersecting; }, { root: scroller });
    io.observe(fd); offs.push(() => io.disconnect());

    function restStatic() {
      pw.forEach(s => s.classList.add('lit')); $$('.rv').forEach(e => { e.style.opacity = 1; e.style.transform = 'none'; });
      const t0 = setInterval(() => { if (SP) { drawFoot(0); clearInterval(t0); } }, 200); offs.push(() => clearInterval(t0));
    }

    layout(); setStep(1);
    if (reduce || typeof gsap === 'undefined' || typeof ScrollTrigger === 'undefined') {
      render(0); $('#steps').style.opacity = 1; tickRing(0); restStatic();
      $$('a[href^="#"]').forEach(a => on(a, 'click', e => { const t = $(a.getAttribute('href')); if (t) { e.preventDefault(); menu.classList.remove('open'); t.scrollIntoView(); } }));
      return { kill() { offs.forEach(f => f()); } };
    }

    gsap.registerPlugin(ScrollTrigger);
    ScrollTrigger.defaults({ scroller });
    const lenis = typeof Lenis !== 'undefined' ? new Lenis({ wrapper: scroller, content: scroller.firstElementChild, lerp: .085, smoothWheel: true }) : null;
    if (lenis) lenis.on('scroll', ScrollTrigger.update);
    const tick = t => { if (lenis) lenis.raf(t * 1000); tickRing(t); if (footVisible) drawFoot(t); };
    gsap.ticker.add(tick); offs.push(() => gsap.ticker.remove(tick));
    gsap.ticker.lagSmoothing(0);
    $$('a[href^="#"]').forEach(a => on(a, 'click', e => {
      const t = $(a.getAttribute('href')); if (!t) return;
      e.preventDefault(); menu.classList.remove('open'); mb.setAttribute('aria-expanded', false);
      if (lenis) lenis.scrollTo(t); else t.scrollIntoView({ behavior: 'smooth' });
    }));

    const sr1 = $('#sr1'), sr2 = $('#sr2'); let sx = 0;
    const strip = () => { const v = lenis ? (lenis.velocity || 0) : 0; sx += 0.6 + Math.abs(v) * .35;
      const w1 = sr1.scrollWidth / 3, w2 = sr2.scrollWidth / 3; if (!w1 || !w2) return;
      sr1.style.transform = `translateX(${-(sx % w1)}px)`; sr2.style.transform = `translateX(${(sx % w2) - w2}px)`; };
    gsap.ticker.add(strip); offs.push(() => gsap.ticker.remove(strip));

    const gctx = gsap.context(() => {
      ScrollTrigger.create({ trigger: '#film', start: 'top top', end: 'bottom bottom', onUpdate: s => render(s.progress), onRefresh: s => { layout(); render(s.progress); } });
      ScrollTrigger.create({ trigger: '#philo', start: 'top 70%', end: 'bottom bottom', onUpdate: s => { const n = Math.round(s.progress * pw.length * 1.15); pw.forEach((w, i) => w.classList.toggle('lit', i < n)); } });
      $$('.rv').forEach(el => gsap.to(el, { opacity: 1, y: 0, duration: 1, ease: 'power3.out', scrollTrigger: { trigger: el, start: 'top 88%' } }));
      $$('.stat .n').forEach(el => { const to = +el.dataset.count, suf = el.dataset.suffix || '', o = { v: 0 };
        el.textContent = '0' + suf;
        gsap.to(o, { v: to, duration: 1.8, ease: 'power2.out', scrollTrigger: { trigger: el, start: 'top 90%' }, onUpdate: () => el.textContent = Math.round(o.v).toLocaleString('en-US') + suf }); });
      gsap.from($$('.pcard .mock, .pcard .pimg'), { y: 60, rotate: i => [-4, 3, -2][i], duration: 1.2, ease: 'power3.out', stagger: .12, scrollTrigger: { trigger: $('.pgrid'), start: 'top 80%' } });
      const mm = gsap.matchMedia();
      mm.add('(min-width: 901px)', () => {
        const track = $('#track');
        gsap.to(track, { x: () => -(track.scrollWidth - VW() + 40), ease: 'none', scrollTrigger: { trigger: '#platform', start: 'top top', end: 'bottom bottom', scrub: .6, invalidateOnRefresh: true } });
      });
      offs.push(() => mm.revert());

      gsap.from($('#mark h2'), { yPercent: 60, opacity: 0, duration: 1.4, ease: 'expo.out', delay: .2 });
      gsap.from($$('#heroCopy > *'), { y: 24, opacity: 0, duration: 1, ease: 'power3.out', stagger: .08, delay: .35 });
      gsap.from(pimg, { opacity: 0, scale: 1.05, duration: 1.6, ease: 'power2.out' });
      gsap.from(cards, { opacity: 0, duration: 1.2, stagger: .04, delay: .5 });
    }, root);
    render(0);
    const rf = () => ScrollTrigger.refresh();
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(rf);
    pimg.complete ? setTimeout(rf, 300) : on(pimg, 'load', rf);

    return { kill() { offs.forEach(f => f()); gctx.revert(); if (lenis) lenis.destroy(); ScrollTrigger.defaults({ scroller: undefined }); } };
  }

  let watch = 0;
  function init() {
    clearInterval(watch);
    let n = 0, seen = false;
    watch = setInterval(() => {
      n++;
      const root = document.querySelector('.hl');
      if (live && (!root || live.root !== root || !live.root.isConnected)) { try { live.api.kill(); } catch (e) {} live = null; }
      if (!live && root && root.querySelector('#film') && document.querySelector('[data-testid="stMain"]')) {
        seen = true; live = { root, api: start(root) };
      }
      if (!root && (seen || n > 80)) clearInterval(watch);
    }, 250);
  }
  window.HRHL = { init };
})();
