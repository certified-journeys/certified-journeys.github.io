'use strict';
const GHSync = (() => {
  const CREDS_KEY       = 'cj_gist_creds';
  const LAST_SYNCED_KEY = 'cj_last_synced';
  const FILENAME        = 'certified-journeys-progress.json';

  let creds       = null; // { pat, gistId }
  let allProgress = {};   // in-memory cache of every course
  let saveTimer   = null;
  const dirty     = new Set(); // courses changed here and not yet saved to the gist

  // ── init ─────────────────────────────────────────────────

  function loadCreds() {
    try { const s = localStorage.getItem(CREDS_KEY); if (s) creds = JSON.parse(s); } catch(e) {}
    // migrate old repo-based creds — they don't have gistId so discard them
    if (creds && !creds.gistId) { creds = null; localStorage.removeItem(CREDS_KEY); }
  }

  // Pre-populate allProgress from any course state already in localStorage so a
  // push from one course never overwrites another course's locally-saved data.
  function seedFromLocalStorage() {
    for (let i = 0; i < localStorage.length; i++) {
      const key = localStorage.key(i);
      if (!key || !/^cj_.+_v1$/.test(key)) continue;
      try {
        const id = key.slice(3, -3);
        const s  = localStorage.getItem(key);
        if (s) allProgress[id] = JSON.parse(s);
      } catch(e) {}
    }
  }

  // ── credentials ───────────────────────────────────────────

  function saveCreds(c) {
    creds = c;
    if (!c) clearTimeout(saveTimer);
    try {
      if (c) localStorage.setItem(CREDS_KEY, JSON.stringify(c));
      else   localStorage.removeItem(CREDS_KEY);
    } catch(e) {}
  }

  function getCreds()    { return creds; }
  function isConnected() { return !!(creds && creds.pat && creds.gistId); }

  // ── this browser's copy of a course ───────────────────────

  function readLocal(id) {
    try { return JSON.parse(localStorage.getItem('cj_' + id + '_v1')) || null; } catch(e) { return null; }
  }

  // lastActivity is a number on some course pages and an ISO date on others
  function activity(s) { return (s && new Date(s.lastActivity || 0).getTime()) || 0; }

  // Used when connecting: keeps everything finished in either copy.
  function merge(a, b) {
    if (!a || !b) return a || b;
    const [old, recent] = activity(a) > activity(b) ? [b, a] : [a, b];
    const both = (x, y) => [...new Set([...(x || []), ...(y || [])])];
    const out  = { ...old, ...recent };
    for (const k of ['scores', 'hours', 'completedAt', 'tasksDone']) out[k] = { ...old[k], ...recent[k] };
    for (const d in out.tasksDone) out.tasksDone[d] = both((old.tasksDone || {})[d], (recent.tasksDone || {})[d]);
    out.completed = both(old.completed, recent.completed);
    out.startDate = old.startDate || recent.startDate || null;
    const finished = [recent, old].find(s => /^complete/.test(s.status));
    out.status = finished ? finished.status
      : out.completed.length ? 'in_progress' : recent.status || 'not_started';
    return out;
  }

  // ── GitHub Gist API ───────────────────────────────────────

  function hdrs(pat) {
    return {
      'Authorization':        `Bearer ${pat || creds.pat}`,
      'Accept':               'application/vnd.github+json',
      'X-GitHub-Api-Version': '2022-11-28',
      'Content-Type':         'application/json',
    };
  }

  // ── last-synced timestamp ─────────────────────────────────

  function getLastSynced() { return localStorage.getItem(LAST_SYNCED_KEY); }

  function markSynced() {
    const ts = new Date().toISOString();
    localStorage.setItem(LAST_SYNCED_KEY, ts);
    try { window.dispatchEvent(new CustomEvent('cj-synced', { detail: ts })); } catch(e) {}
  }

  // ── read and write the gist ───────────────────────────────

  // data is null unless the file was really read, so a failed read
  // can never be mistaken for "no progress saved yet".
  async function readGist(c) {
    try {
      // no-store: GitHub lets browsers reuse a gist for a minute, which would hide another device's save
      const res = await fetch(`https://api.github.com/gists/${c.gistId}`, { headers: hdrs(c.pat), cache: 'no-store' });
      if (!res.ok) return { status: res.status, data: null };
      const file = (await res.json()).files[FILENAME];
      if (!file) return { status: 200, data: {} };
      // file.content may be truncated for large gists — fall back to raw_url
      const text = file.truncated ? await (await fetch(file.raw_url, { cache: 'no-store' })).text() : file.content;
      const data = JSON.parse(text);
      return { status: 200, data: data && typeof data === 'object' && !Array.isArray(data) ? data : null };
    } catch(e) { console.warn('GHSync.readGist:', e); return { status: 0, data: null }; }
  }

  async function writeGist(c, all) {
    try {
      const res = await fetch(`https://api.github.com/gists/${c.gistId}`, {
        method:  'PATCH',
        headers: hdrs(c.pat),
        body: JSON.stringify({ files: { [FILENAME]: { content: JSON.stringify(all, null, 2) } } }),
      });
      return res.ok;
    } catch(e) { console.warn('GHSync.writeGist:', e); return false; }
  }

  async function findOrCreateGist(pat) {
    const h = hdrs(pat);
    // Search the user's gists for one containing our progress file
    for (let page = 1; page <= 5; page++) {
      const res = await fetch(
        `https://api.github.com/gists?per_page=100&page=${page}`,
        { headers: h, cache: 'no-store' }
      );
      if (!res.ok) return null; // don't create a second gist because the search failed
      const list = await res.json();
      const hit  = list.find(g => g.files && g.files[FILENAME]);
      if (hit) return hit.id;
      if (list.length < 100) break; // last page
    }
    // None found — create a new secret gist
    const res = await fetch('https://api.github.com/gists', {
      method:  'POST',
      headers: h,
      body: JSON.stringify({
        description: 'certified-journeys — course progress',
        public:      false,
        files:       { [FILENAME]: { content: JSON.stringify({}, null, 2) } },
      }),
    });
    if (!res.ok) return null;
    const data = await res.json();
    return data.id;
  }

  // ── public: connect (homepage and course pages) ───────────
  // Takes a token (the gist is found or created) or a transfer code from
  // another device. Progress here and in the gist is combined. Nothing is
  // changed in this browser, not even an older connection, unless it all works.

  async function connect(input) {
    input = (input || '').trim();
    if (!input) return { ok: false, msg: 'Paste a GitHub token or a transfer code.' };
    const code = importConfig(input);
    const pat  = code ? code.pat : input;
    try {
      const userRes = await fetch('https://api.github.com/user', { headers: hdrs(pat) });
      if (userRes.status === 401) return { ok: false, msg: 'GitHub did not accept that token. Check it, or create a new one.' };
      if (!userRes.ok) return { ok: false, msg: `GitHub error ${userRes.status}.` };
      const user = await userRes.json();

      const gistId = code ? code.gistId : await findOrCreateGist(pat);
      if (!gistId) return { ok: false, msg: 'Could not open your gists. Make sure the token has the "gist" scope.' };

      const c = { pat, gistId }, saved = await readGist(c);
      if (saved.status === 404) return { ok: false, msg: 'The saved progress was not found. Connect with a token instead.' };
      if (!saved.data) return { ok: false, msg: 'Could not read your saved progress. Nothing was changed; try again.' };

      allProgress = {};
      seedFromLocalStorage();
      const all = { ...saved.data };
      for (const id in allProgress) all[id] = merge(allProgress[id], saved.data[id]);
      if (!await writeGist(c, all)) return { ok: false, msg: 'Could not save to your gist. Make sure the token has the "gist" scope.' };

      for (const id in all) {
        if (!/^[\w-]+$/.test(id) || !all[id] || typeof all[id] !== 'object') continue;
        try {
          localStorage.setItem('cj_' + id + '_v1', JSON.stringify(all[id]));
          localStorage.removeItem('cj_summary_' + id); // out of date now; pages fall back to the full copy
        } catch(e) {}
      }
      allProgress = all;
      dirty.clear();
      saveCreds(c);
      markSynced();
      return { ok: true, msg: `Connected as ${user.login}`, gistId };
    } catch(e) {
      return { ok: false, msg: 'Network error — check your connection.' };
    }
  }

  // ── save changed courses ──────────────────────────────────
  // Reads the gist first and replaces only the courses changed here, so
  // other courses saved from another device are kept.

  async function pushAll(onDone) {
    const finish = ok => {
      if (ok) markSynced();
      else try { window.dispatchEvent(new CustomEvent('cj-sync-failed')); } catch(e) {}
      if (onDone) onDone(ok);
      return ok;
    };
    if (!isConnected()) { if (onDone) onDone(false); return false; }
    try { window.dispatchEvent(new CustomEvent('cj-syncing')); } catch(e) {}
    const c = creds, { data } = await readGist(c);
    if (!data) return finish(false);
    const ids = [...dirty], all = { ...allProgress, ...data };
    ids.forEach(id => { all[id] = allProgress[id]; dirty.delete(id); });
    if (!await writeGist(c, all)) { ids.forEach(id => dirty.add(id)); return finish(false); }
    return finish(true);
  }

  // ── course-page API (backward-compatible) ─────────────────

  // The newer copy wins. Returns null only when the gist could not be read.
  async function fetchState(courseId) {
    if (!isConnected()) return null;
    const { data } = await readGist(creds);
    if (!data) return null;
    const local = readLocal(courseId);
    allProgress = { ...allProgress, ...data };
    if (local && (!data[courseId] || activity(local) > activity(data[courseId]))) {
      // e.g. the page was closed before its last change reached GitHub
      saveDebounced(courseId, local, 0);
      return local;
    }
    return data[courseId] || {};
  }

  function saveDebounced(courseId, courseState, delay, onStart, onDone) {
    allProgress[courseId] = courseState;
    dirty.add(courseId);
    clearTimeout(saveTimer);
    if (onStart) onStart();
    saveTimer = setTimeout(() => pushAll(onDone), delay ?? 2500);
  }

  async function pushState(courseId, courseState, onDone) {
    allProgress[courseId] = courseState;
    dirty.add(courseId);
    return pushAll(onDone);
  }

  async function testConnection() {
    if (!isConnected()) return { ok: false, msg: 'Not connected.' };
    try {
      const res = await fetch(
        `https://api.github.com/gists/${creds.gistId}`,
        { headers: hdrs() }
      );
      if (res.status === 401) return { ok: false, msg: 'Invalid token.' };
      if (res.status === 404) return { ok: false, msg: 'Gist not found.' };
      if (!res.ok)            return { ok: false, msg: `Error ${res.status}.` };
      return { ok: true };
    } catch(e) { return { ok: false, msg: 'Network error.' }; }
  }

  // Transfer code — base64 of { pat, gistId }
  function exportConfig() {
    if (!creds) return '';
    return btoa(JSON.stringify({ pat: creds.pat, gistId: creds.gistId }));
  }

  function importConfig(str) {
    try {
      const c = JSON.parse(atob(str.trim()));
      if (!c || !c.pat || !c.gistId) return null;
      return c;
    } catch { return null; }
  }

  loadCreds();
  seedFromLocalStorage();

  return {
    isConnected, saveCreds, getCreds, connect,
    fetchState, pushState, saveDebounced,
    testConnection, exportConfig, importConfig, getLastSynced,
  };
})();

// ── "Connect GitHub" window on course pages ─────────────────
// One shared window, so no course page carries its own copy. The page
// only needs <button id="sync-badge" onclick="openGHModal()">.

window.openGHModal = function () {
  let d = document.getElementById('gh-dialog');
  if (!d) {
    d = document.createElement('dialog');
    d.id = 'gh-dialog';
    d.className = 'gh-modal-box';
    d.setAttribute('aria-labelledby', 'gh-title');
    document.body.appendChild(d);
    d.addEventListener('click', e => { if (e.target === d) d.close(); });
  }
  const connected = GHSync.isConnected();
  d.innerHTML = '<h2 id="gh-title">GitHub Sync</h2>' + (connected ? `
    <p>Connected. Your progress in every course is saved to a secret gist on your GitHub account.</p>
    <p>To use another device, copy the transfer code and paste it there. It contains your token, so treat it like a password.</p>
    <div class="gh-row"><button type="button" id="gh-copy">Copy transfer code</button>
    <button type="button" id="gh-off">Disconnect</button><button type="button" id="gh-close">Done</button></div>` : `
    <form><p>Save your progress in every course to a secret gist on your GitHub account, and use it on your other devices.</p>
    <p><a href="https://github.com/settings/tokens/new?scopes=gist&amp;description=certified-journeys" target="_blank" rel="noopener">Create a classic token with only the gist scope</a>, then paste it here.</p>
    <label for="gh-pat">GitHub token, or transfer code from another device</label>
    <input id="gh-pat" type="password" autocomplete="off" spellcheck="false">
    <div class="gh-row"><button type="submit" class="gh-main">Connect</button><button type="button" id="gh-close">Cancel</button></div></form>`)
    + '<p id="gh-msg" role="status"></p>';
  const $ = id => d.querySelector('#' + id), say = m => { $('gh-msg').textContent = m; };
  $('gh-close').onclick = () => d.close();
  if (connected) {
    $('gh-copy').onclick = () => navigator.clipboard.writeText(GHSync.exportConfig())
      .then(() => say('Copied. Paste it on your other device.'), () => say('Your browser blocked copying.'));
    $('gh-off').onclick = () => { GHSync.saveCreds(null); updateSyncBadge('disconnected'); d.close(); };
  } else {
    d.querySelector('form').onsubmit = async e => {
      e.preventDefault();
      const b = d.querySelector('.gh-main');
      if (b.disabled) return;
      b.disabled = true; say('Connecting…');
      const r = await GHSync.connect($('gh-pat').value);
      if (r.ok) { await loadState(); renderAll(); if (d.open) openGHModal(); }
      else { b.disabled = false; say(r.msg); }
    };
  }
  if (!d.open) d.showModal();
};
