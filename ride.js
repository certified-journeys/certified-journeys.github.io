/* Ride: the floating track shared by the homepage and every course page. */
(function () {
  const LINES = [
    { name: 'Build with LLMs', ids: 'prompt-engineering claude-api llama llama4 huggingface-nlp llm-engineering vectordb llamaindex ai-video ai-video-free' },
    { name: 'AI agents', ids: 'ai-agents langgraph crewai hf-agents hf-mcp openai-agents' },
    { name: 'Data pipelines', ids: 'dlt duckdb polars hamilton prefect kestra' },
    { name: 'Data quality and reporting', short: 'Data quality', ids: 'pydantic pandera great-expectations sodacore altair powerbi' },
    { name: 'Machine learning operations', short: 'ML operations', ids: 'mlflow metaflow ray aws-ml statistical-learning' },
    { name: 'Ship and deliver', ids: 'typer-cli fastapi github-actions terraform pspo' }
  ].map(l => ({ name: l.name, short: l.short || l.name, ids: l.ids.split(' ').map(i => i + '-certified') }));
  const COLOR = ['#e8401f', '#7a44e6', '#0f6fe0', '#008f5d', '#d98200', '#d92f86'];
  const LIGHT = ['#ffc3b3', '#d3c5ff', '#b4dcff', '#a9ebcb', '#ffdf8a', '#ffc4df'];
  const DARK = ['#3a1812', '#251a45', '#0e2747', '#0b2e23', '#372608', '#3b1428'];
  const calm = matchMedia('(prefers-reduced-motion:reduce)').matches;
  const isDark = () => { const t = document.documentElement.getAttribute('data-theme'); return t ? t === 'dark' : matchMedia('(prefers-color-scheme:dark)').matches; };
  const hex = (a, i) => parseInt(a.substr(i, 2), 16);
  const mix = (a, b, k) => '#' + [1, 3, 5].map(i => Math.round(hex(a, i) * (1 - k) + hex(b, i) * k).toString(16).padStart(2, '0')).join('');
  const curve = t => .8 * Math.sin(t * .62) + .45 * Math.sin(t * .29 + 1), hill = t => Math.sin(t * .8) * .7 + Math.sin(t * .37);
  const PEBBLES = Array.from({ length: 46 }, (_, i) => ({ x: Math.sin(i * 12.9) * 3.4, y: Math.cos(i * 7.7) * 1.6 - .3, t: (i * .83) % 8, r: 4 + i % 5 * 3 }));

  /* stage(canvas, o)
     o.stops()  -> [{t, line, label, done, part}]   part = 0..1 of a stop in progress
     o.segs()   -> [{a, b, line}]
     o.target() -> position to travel to
     o.view(w, h) -> {x, top, ground, sway, width}
     o.onframe(position) */
  function stage(cv, o) {
    const X = cv.getContext('2d'); let W = 0, H = 0, s = o.start || 0, last = 0, ground = 0, sky = '', env = 0, until = 0, on = false, still = true;
    const size = () => { const d = Math.min(2, devicePixelRatio || 1); W = cv.clientWidth; H = cv.clientHeight; cv.width = W * d; cv.height = H * d; X.setTransform(d, 0, 0, d, 0, 0); ground = 0; wake(); };
    /* Drawing stops once the track is at rest, and starts again on scroll, resize, theme or content changes. */
    function wake() { until = performance.now() + (calm ? 400 : 4000); if (!on) { on = true; last = performance.now(); requestAnimationFrame(loop); } }
    function skyAt(t, segs) {
      const S = isDark() ? DARK : LIGHT;
      for (let i = 0; i < segs.length; i++) { const n = segs[i + 1]; if (t <= segs[i].b || !n) return S[segs[i].line]; if (t < n.a) return mix(S[segs[i].line], S[n.line], (t - segs[i].b) / (n.a - segs[i].b)); }
      return S[0];
    }
    function frame(ti) {
      if (!W || !H) return;
      const segs = o.segs(), stops = o.stops(), v = o.view(W, H), dark = isDark();
      still = !ground || Math.abs(v.ground - ground) < .5; ground += (v.ground - ground) * (ground && !calm ? .12 : 1);
      const ink = dark ? '#08070a' : '#17130f', top = dark ? '#fbf4e6' : '#fff', signBg = dark ? '#fbf4e6' : '#17130f', signFg = dark ? '#17130f' : '#fff';
      const hy = v.top + (ground - v.top) * .3, wd = v.width;
      const P = u => { const k = 1 / (1 + u * .95); return { k, x: v.x + (curve(s + u) - curve(s)) * v.sway * Math.pow(k, .55) - (1 - k) * (v.lean || 0), y: hy + (ground - hy) * k + (hill(s + u) - hill(s)) * H * .05 * k + Math.sin(ti / 1300 + (s + u) * 1.3) * 4 * k * env }; };
      const fade = u => Math.max(0, Math.min(1, (7.2 - u) / 2.2));
      const bg = sky; X.globalAlpha = 1; X.fillStyle = bg; X.fillRect(0, 0, W, H);
      X.fillStyle = dark ? 'rgba(255,255,255,.16)' : 'rgba(255,255,255,.55)';
      for (const p of PEBBLES) { const u = ((p.t - s * .9) % 8 + 8) % 8, k = 1 / (.5 + u); X.beginPath(); X.arc(v.x - W * .1 + p.x * W * .3 * k, H * .35 + p.y * H * .3 * k, p.r * k * 1.6, 0, 7); X.fill(); }
      const d = .06;
      for (let u = 7.2; u > -.72; u -= d) {
        const t = s + u + d / 2, g = segs.find(g => t > g.a && t < g.b); if (!g) continue;
        const a = P(u), b = P(u + d), wa = wd * a.k, wb = wd * b.k, h = Math.min(26, H * .05), c = COLOR[g.line];
        X.globalAlpha = fade(u); X.fillStyle = mix(c, '#17130f', .45);
        for (const q of [-1, 1]) { X.beginPath(); X.moveTo(a.x + q * wa, a.y - 1); X.lineTo(b.x + q * wb, b.y - 1); X.lineTo(b.x + q * wb, b.y + h * b.k); X.lineTo(a.x + q * wa, a.y + h * a.k); X.fill(); }
        if (t - d < g.a) X.fillRect(a.x - wa, a.y, wa * 2, h * a.k);
        X.fillStyle = X.strokeStyle = c; X.lineWidth = 1; X.beginPath(); X.moveTo(a.x - wa, a.y); X.lineTo(b.x - wb, b.y); X.lineTo(b.x + wb, b.y); X.lineTo(a.x + wa, a.y); X.closePath(); X.fill(); X.stroke();
      }
      const near = stops.filter(p => p.t - s > -.6 && p.t - s < 6.8).sort((a, b) => b.t - a.t);
      for (const p of near) {
        const u = p.t - s, q = P(u), r = wd * .66 * q.k, lift = 8 * q.k * Math.min(1, wd / 120);
        X.globalAlpha = Math.max(0, Math.min(1, fade(u), (u + .6) * 4)); X.lineWidth = Math.max(1.5, 9 * q.k * Math.min(1, wd / 130)); X.strokeStyle = X.fillStyle = ink;
        X.beginPath(); X.ellipse(q.x, q.y + lift, r, r * .36, 0, 0, 7); X.fill();
        X.fillStyle = p.done ? mix(COLOR[p.line], '#ffffff', .25) : top; X.beginPath(); X.ellipse(q.x, q.y - lift, r, r * .36, 0, 0, 7); X.fill(); X.stroke();
        if (p.done) { X.lineWidth = Math.max(1.5, 13 * q.k * Math.min(1, wd / 130)); X.beginPath(); X.moveTo(q.x - r * .34, q.y - lift + r * .01); X.lineTo(q.x - r * .08, q.y - lift + r * .13); X.lineTo(q.x + r * .38, q.y - lift - r * .13); X.stroke(); }
        else if (p.part) { X.fillStyle = ink; X.beginPath(); X.moveTo(q.x, q.y - lift); X.ellipse(q.x, q.y - lift, r * .8, r * .29, 0, -1.57, -1.57 + 6.283 * p.part); X.fill(); }
      }
      const boxes = [], signs = [], from = o.signHere ? -.3 : .4;
      stops.filter(p => p.t - s > from && p.t - s < 5.6).forEach(p => {
        const u = p.t - s, q = P(u), fs = Math.max(13, Math.min(40, v.sign || W * .045) * Math.pow(q.k, .75)); X.font = `800 ${fs}px Anybody, sans-serif`;
        let label = p.label, max = Math.min(W - 24, v.signMax || 1e4); while (label.length > 4 && X.measureText(label).width + fs * 1.1 > max) label = label.slice(0, -2).trimEnd() + '…';
        const w = X.measureText(label).width + fs * 1.1, h = fs * 1.7, x = Math.max((v.left || 0) + w / 2 + 8, Math.min(W - w / 2 - 8, q.x)), y = q.y - wd * .55 * q.k - 8 - h, b = [x - w / 2, y, x + w / 2, y + h];
        if (y < v.top - 34 || boxes.some(z => b[0] < z[2] + 4 && b[2] > z[0] - 4 && b[1] < z[3] + 4 && b[3] > z[1] - 4)) return; boxes.push(b);
        signs.push(() => { X.font = `800 ${fs}px Anybody, sans-serif`; X.globalAlpha = Math.max(0, Math.min(1, (u - from) * 4)) * fade(u + 1); X.fillStyle = X.strokeStyle = signBg; X.lineWidth = Math.max(2, 6 * q.k); X.beginPath(); X.moveTo(q.x, q.y - 6 * q.k); X.lineTo(q.x, y + h); X.stroke(); X.fillRect(x - w / 2, y, w, h); X.fillStyle = signFg; X.textAlign = 'center'; X.textBaseline = 'middle'; X.fillText(label, x, y + h * .54); });
      });
      signs.reverse().forEach(f => f()); X.globalAlpha = 1;
    }
    function loop(ti) {
      if (!document.hidden) { const t = o.target(ti), dt = Math.min(200, ti - last); last = ti; s = calm ? t : s + (t - s) * (1 - Math.pow(.915, dt / 16.7)); if (Math.abs(t - s) < .001) s = t; env += ((!calm && ti < until ? 1 : 0) - env) * .05; const now = skyAt(s, o.segs()); if (now !== sky) { sky = now; document.documentElement.style.setProperty('--sky', now); } // also while the track is hidden
        if (o.onframe) o.onframe(s); if (!o.hidden || !o.hidden()) frame(calm ? 0 : ti);
        if (s === t && ti > until && still && env < .01) { on = false; return; } }
      else { on = false; return; }
      requestAnimationFrame(loop);
    }
    new ResizeObserver(size).observe(cv); size();
    addEventListener('scroll', wake, { passive: true }); document.addEventListener('visibilitychange', wake); addEventListener('pageshow', wake);
    new MutationObserver(wake).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] }); matchMedia('(prefers-color-scheme:dark)').addEventListener('change', wake); if (document.fonts) document.fonts.ready.then(wake);
    return { wake, jump: t => { s = t; wake(); }, at: () => s };
  }
  window.Ride = { LINES, COLOR, stage, calm, isDark, lineOf: id => { const i = LINES.findIndex(l => l.ids.includes(id)); return i < 0 ? LINES.length - 1 : i; } /* an unlisted course joins the last line */ };

  const root = document.querySelector('.app') ? '../../' : '';
  const logo = words => `<a class="ride-logo" href="${root}index.html" aria-label="Certified Journeys, home"><svg viewBox="0 0 64 64" aria-hidden="true"><path d="M45.3 21.1A20 20 0 1 0 43.4 48.9" fill="none" stroke="var(--ink)" stroke-width="16"/><path d="M45.3 21.1A20 20 0 1 0 43.4 48.9" fill="none" stroke="var(--line)" stroke-width="8.5"/><circle cx="43.4" cy="48.9" r="6.2" fill="var(--paper)" stroke="var(--ink)" stroke-width="4"/><circle cx="46" cy="18" r="13" fill="var(--paper)" stroke="var(--ink)" stroke-width="4"/><path d="M39.8 18.4l4.4 4.4 8-9" fill="none" stroke="var(--ink)" stroke-width="4.5"/></svg>${words ? '<span>Certified<br>Journeys</span>' : ''}</a>`;
  document.querySelectorAll('[data-logo]').forEach(e => { e.innerHTML = logo(e.dataset.logo !== 'mark'); });
  const foot = document.querySelector('.app .page-footer'); if (foot) foot.insertAdjacentHTML('afterbegin', logo(true));
  if (document.body.classList.contains('ride-cert')) { // colour the certificate like its course
    const id = (new URLSearchParams(location.search).get('c') || '').toLowerCase();
    if (LINES.some(l => l.ids.includes(id))) document.documentElement.dataset.line = Ride.lineOf(id);
  }

  /* ---- Course pages ---- */
  const app = document.querySelector('.app'); if (!app || !document.getElementById('panel-schedule')) return;
  const line = Ride.lineOf(typeof COURSE_ID === 'string' ? COURSE_ID : ''), $ = q => document.querySelector(q), $$ = (q, r) => [...(r || document).querySelectorAll(q)];
  document.documentElement.style.setProperty('--line', COLOR[line]);
  $$('.tab').forEach(t => { t.textContent = t.textContent.replace(/^[^A-Za-z]+/, ''); });
  const hero = $('.course-hero'), wrap = document.createElement('div'); wrap.className = 'ride-stage'; wrap.setAttribute('aria-hidden', 'true'); wrap.innerHTML = '<canvas></canvas>'; document.body.prepend(wrap);
  const kicker = document.createElement('p'); kicker.className = 'ride-line'; kicker.textContent = LINES[line].name; $('.course-title-block').prepend(kicker);
  const go = document.createElement('button'); go.className = 'ride-go'; go.type = 'button'; hero.append(go);
  const bar = document.createElement('div'); bar.className = 'ride-bar'; bar.innerHTML = '<button type="button" data-n="-1" aria-label="Previous stop">←</button><div class="ride-mini"></div><select aria-label="Jump to a stop"></select><button type="button" data-n="1" aria-label="Next stop">→</button>'; document.body.append(bar);
  const reset = $('.reset-btn'); if (reset) $('.page-footer').append(reset);
  if (!$('nav')) { // a page without the shared top bar still gets one
    try { const t = localStorage.getItem('cj-theme'); if (t) document.documentElement.setAttribute('data-theme', t); } catch (e) {}
    const n = document.createElement('nav'); n.innerHTML = '<div class="nav-inner"><a class="nav-brand" href="../../index.html">certified-journeys</a><button type="button" class="theme-btn" aria-label="Switch between light and dark">◐</button></div>'; document.body.prepend(n);
    n.querySelector('button').onclick = () => { const t = isDark() ? 'light' : 'dark'; document.documentElement.setAttribute('data-theme', t); try { localStorage.setItem('cj-theme', t); } catch (e) {} };
  }
  const KIND = { schedule: '.day-card', topics: '.topic-card', ai: '.ai-card', resources: '.res-link-item', exam: '.exam-card,.info-box' };
  let ride = null, items = [], cur = 0, name = '', hold = 0, built = '', dirty = true, held = null;
  const text = (e, q) => (e.querySelector(q)?.textContent || '').trim().replace(/^[^\p{L}\p{N}]+/u, '');
  function label(e, k, i) {
    if (k === 'schedule') return 'Day ' + (i + 1);
    if (k === 'topics') return text(e, 'h4'); if (k === 'ai') return text(e, '.ai-card-title').replace(/^NotebookLM\s*[—-]\s*(AI )?/, '').replace(/^Claude\s*[—-]\s*/, 'Claude: ');
    if (k === 'resources') return text(e, 'a'); return (text(e, '.exam-card-label') || text(e, 'strong') || 'Good to know').replace(/:$/, '');
  }
  function collect() {
    dirty = false; Ride.reads = (Ride.reads || 0) + 1; const p = $('.panel.active'); if (!p) return; const k = p.id.slice(6), fresh = k !== name; name = k;
    items = $$(KIND[k] || '.none', p).map((el, i) => { const done = k === 'schedule' && el.classList.contains('completed'), tot = $$('.task', el).length, pct = parseFloat(el.querySelector('.t-bar-fill')?.style.width) || 0;
      return { el, t: i, line, label: label(el, k, i), full: k === 'schedule' ? text(el, '.day-title') : label(el, k, i), done: done || pct >= 100, part: k === 'schedule' ? (tot ? $$('.task-done', el).length / tot : 0) : pct / 100 }; });
    if (k === 'schedule') { // plain day numbers, and names for controls that have none
      $$('.day-num', p).forEach(e => { if (/^\s*Day\s/i.test(e.textContent)) e.textContent = e.textContent.replace(/^\s*Day\s*/i, ''); });
      $$('.task', p).forEach(e => { const b = e.querySelector('.task-tick'), t = e.querySelector(':scope > span'); if (b && t) { b.setAttribute('aria-label', t.textContent.trim()); b.setAttribute('aria-pressed', e.classList.contains('task-done')); } });
      $$('.hours-row input, .score-row input', p).forEach(e => { if (!e.labels.length && !e.getAttribute('aria-label')) e.setAttribute('aria-label', e.closest('.hours-row') ? 'Hours spent today' : 'Score'); });
    }
    const n = items.length; const html = items.map((x, i) => `<button type="button" data-i="${i}" class="${x.done ? 'done' : x.part ? 'part' : ''}">${k === 'schedule' ? i + 1 : ''}</button>`).join('') + items.map(x => x.full).join('|');
    if (html !== built) { built = html; bar.querySelector('.ride-mini').innerHTML = html.slice(0, html.lastIndexOf('</button>') + 9);
    $$('.ride-mini button', bar).forEach((b, i) => { b.setAttribute('aria-label', items[i].full); b.title = items[i].full; });
    const sel = bar.querySelector('select'); sel.replaceChildren(...items.map((x, i) => new Option(x.full, i))); bar.classList.toggle('many', n > 24); }
    if (fresh) { cur = k === 'schedule' ? next() : 0; held = cur; ride && ride.jump(Math.max(0, cur - 2.5)); }
    cur = Math.min(cur, Math.max(0, n - 1)); mark(); hint();
  }
  const next = () => { const i = items.findIndex(x => !x.done); return i < 0 ? 0 : i; };
  function hint() { if (name !== 'schedule') return; const i = next(), all = items.length && items.every(x => x.done), any = items.some(x => x.done || x.part); const say = all ? 'Get your certificate' : (any ? 'Continue with day ' : 'Start day ') + (i + 1); if (go.textContent !== say) go.textContent = say; go.dataset.i = i; go.dataset.all = all ? 1 : ''; }
  function mark() { if (ride) ride.wake(); $$('.ride-mini button', bar).forEach((b, i) => i === cur ? b.setAttribute('aria-current', 'true') : b.removeAttribute('aria-current')); const sel = bar.querySelector('select'); if (document.activeElement !== sel || sel.value !== String(cur)) sel.value = cur; const [p, n] = $$('[data-n]', bar); p.disabled = cur <= 0; n.disabled = cur >= items.length - 1; }
  function to(i, smooth) { if (!items[i]) return; cur = held = i; hold = performance.now() + 900; mark(); const off = parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop) || 0; scrollTo({ top: items[i].el.getBoundingClientRect().top + scrollY - off, behavior: smooth === false || calm ? 'auto' : 'smooth' }); }
  function open(i) { if (name !== 'schedule') showPanel('schedule', $('.tab')); collect(); const c = items[i]; if (c && !c.el.classList.contains('open')) toggleDay(i); collect(); to(i); items[i].el.querySelector('.day-header').focus({ preventScroll: true }); }
  go.onclick = () => { if (go.dataset.all) { location.href = '../../certificate.html?c=' + encodeURIComponent(COURSE_ID) + '&t=' + encodeURIComponent($('h1').textContent.trim()); return; } open(+go.dataset.i); };
  bar.addEventListener('click', e => { const b = e.target.closest('button'); if (!b) return; to(b.dataset.n ? cur + +b.dataset.n : +b.dataset.i); });
  bar.querySelector('select').addEventListener('change', e => to(+e.target.value));
  addEventListener('scroll', () => {
    if (performance.now() < hold || !items.length) return; held = null;
    const max = document.documentElement.scrollHeight - innerHeight, start = $('.panel.active').getBoundingClientRect().top + scrollY - 100, room = max - start;
    if (scrollY < start || room < 160) { cur = name === 'schedule' ? next() : scrollY < start ? 0 : cur; mark(); return; }
    const y = innerHeight * (.28 + .5 * (scrollY - start) / room);
    let best = 0; items.forEach((x, i) => { if (x.el.getBoundingClientRect().top <= y) best = i; }); if (best !== cur) { cur = best; mark(); }
  }, { passive: true });
  new MutationObserver(() => { dirty = true; if (ride) ride.wake(); }).observe(app, { subtree: true, childList: true, attributes: true, attributeFilter: ['class'] });
  const toggle = window.toggleDay; if (toggle) window.toggleDay = function (i) { toggle(i); cur = held = i; hold = performance.now() + 300; collect(); };
  const cv = wrap.firstChild, wide = () => innerWidth >= 1100;
  collect();
  ride = stage(cv, {
    start: Math.max(0, cur - 3), stops: () => items, segs: () => [{ a: -.6, b: Math.max(.5, items.length - .4), line }], target: () => { if (dirty) collect(); return cur; }, signHere: true,
    hidden: () => !wide() && wrap.getBoundingClientRect().bottom < 0,
    view: (w, h) => wide() ? { x: w * .77, top: 150, ground: h * .7, sway: w * .16, lean: 0, width: Math.min(w * .1, 150), left: w * .56, sign: Math.min(30, w * .021), signMax: w * .36 }
      : { x: w * .5, top: 84, ground: h * .8, sway: w * .42, width: Math.min(w * .19, 120, h * .3), sign: Math.min(26, w * .05), signMax: w * .62 }
  });
})();
