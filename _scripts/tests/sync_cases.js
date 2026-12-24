// Run by test_sync.py. Drives github-sync.js against a stand-in for GitHub.
const fs = require('fs'), assert = require('assert');
const src = fs.readFileSync(process.argv[2], 'utf8'), FILE = 'certified-journeys-progress.json';
const old = '2026-01-01T00:00:00Z', recent = Date.parse('2026-02-01');

function world(gist, local = {}) {
  const store = {}, net = { gist, fail: null, writes: 0, created: 0 };
  for (const id in local) store[`cj_${id}_v1`] = JSON.stringify(local[id]);
  const localStorage = {
    getItem: k => k in store ? store[k] : null, setItem: (k, v) => { store[k] = String(v); },
    removeItem: k => { delete store[k]; }, key: i => Object.keys(store)[i], get length() { return Object.keys(store).length; },
  };
  const reply = (status, body) => ({ ok: status < 300, status, json: async () => body });
  const fetch = async (url, o = {}) => {
    const what = url.endsWith('/user') ? 'user' : o.method === 'PATCH' ? 'write' : o.method === 'POST' ? 'create' : url.includes('?') ? 'search' : 'read';
    if (net.fail === what) return reply(500, {});
    if (what === 'user') return o.headers.Authorization === 'Bearer good' ? reply(200, { login: 'sam' }) : reply(401, {});
    if (what === 'search') return reply(200, net.gist ? [{ id: 'g1', files: { [FILE]: {} } }] : []);
    if (what === 'create') { net.gist = {}; net.created++; return reply(201, { id: 'g1' }); }
    if (!url.endsWith('/g1')) return reply(404, {});
    if (what === 'write') { net.gist = JSON.parse(JSON.parse(o.body).files[FILE].content); net.writes++; return reply(200, {}); }
    return reply(200, { files: { [FILE]: { content: JSON.stringify(net.gist) } } });
  };
  const open = () => new Function('localStorage', 'fetch', 'window', 'console', src + ';return GHSync')(localStorage, fetch, { dispatchEvent() {} }, { warn() {} });
  return { net, store, open, local: id => JSON.parse(store[`cj_${id}_v1`] || 'null') };
}
const S = (completed, lastActivity, more) => ({ completed, tasksDone: {}, scores: {}, hours: {}, completedAt: {}, status: 'in_progress', lastActivity, ...more });
const creds = JSON.stringify({ pat: 'good', gistId: 'g1' });
const wait = ms => new Promise(r => setTimeout(r, ms));

const cases = {
  'first connection saves local progress and survives a reload': async () => {
    const w = world(null, { a: S([0], old) });
    assert((await w.open().connect(' good ')).ok);
    assert.deepEqual(w.net.gist.a.completed, [0]);
    assert(w.open().isConnected());
  },
  'connecting keeps what either copy finished': async () => {
    const w = world({ a: S([0, 1], old, { tasksDone: { 2: [0] }, scores: { 0: 90 } }), b: S([4], old) }, { a: S([1, 3], recent, { tasksDone: { 2: [1] } }), c: S([5], old) });
    w.store.cj_summary_b = 'stale';
    assert((await w.open().connect('good')).ok);
    for (const s of [w.local('a'), w.net.gist.a]) {
      assert.deepEqual(s.completed.sort(), [0, 1, 3]); assert.deepEqual(s.tasksDone[2].sort(), [0, 1]); assert.equal(s.scores[0], 90);
    }
    assert.deepEqual(w.local('b').completed, [4]); assert.deepEqual(w.net.gist.c.completed, [5]);
    assert(!('cj_summary_b' in w.store));
  },
  'a failed connection changes nothing': async () => {
    for (const [input, fail] of [['bad'], ['good', 'user'], ['good', 'search'], ['good', 'read'], ['good', 'write'], [Buffer.from('{"pat":"good","gistId":"gone"}').toString('base64')], ['']]) {
      const w = world({ a: S([0], old) }, { a: S([1], recent) });
      w.store.cj_gist_creds = creds; w.net.fail = fail;
      const before = JSON.stringify([w.store, w.net.gist]), r = await w.open().connect(input);
      assert(!r.ok && r.msg, input + fail); assert.equal(JSON.stringify([w.store, w.net.gist]), before); assert.equal(w.net.created, 0);
    }
  },
  'a transfer code connects another device': async () => {
    const one = world({ a: S([0], old) }); one.store.cj_gist_creds = creds;
    const two = world(one.net.gist), G = two.open();
    assert((await G.connect(one.open().exportConfig())).ok); assert(G.isConnected()); assert.deepEqual(two.local('a').completed, [0]);
  },
  'an unread gist is never overwritten': async () => {
    const w = world({ a: S([0], old), b: S([1], old) }, { a: S([0], old) }); w.store.cj_gist_creds = creds; w.net.fail = 'read';
    const G = w.open(); assert.equal(await G.fetchState('a'), null);
    assert.equal(await G.pushState('a', S([0, 1], recent)), false); assert.equal(w.net.writes, 0);
    w.net.fail = null; assert(await G.pushState('a', S([0, 1], recent)));
    assert.deepEqual(w.net.gist.b.completed, [1]);
  },
  'saving keeps newer progress from another device': async () => {
    const w = world({ a: S([0], old), b: S([], old) }); w.store.cj_gist_creds = creds;
    const G = w.open(); await G.fetchState('a');
    w.net.gist.b = S([7], recent);
    assert(await G.pushState('a', S([0, 1], recent)));
    assert.deepEqual(w.net.gist.b.completed, [7]); assert.deepEqual(w.net.gist.a.completed, [0, 1]);
  },
  'a change made just before leaving is kept and sent': async () => {
    const w = world({ a: S([0], old) }, { a: S([0, 1], recent) }); w.store.cj_gist_creds = creds;
    assert.deepEqual((await w.open().fetchState('a')).completed, [0, 1]);
    await wait(30); assert.deepEqual(w.net.gist.a.completed, [0, 1]);
  },
  'newer progress from another device is used, and a new course is not an error': async () => {
    const w = world({ a: S([0, 1], recent) }, { a: S([0], old) }); w.store.cj_gist_creds = creds;
    const G = w.open(); assert.deepEqual((await G.fetchState('a')).completed, [0, 1]); assert.deepEqual(await G.fetchState('new'), {});
  },
  'undoing a day is saved': async () => {
    const w = world({ a: S([0, 1], old) }); w.store.cj_gist_creds = creds;
    const G = w.open(); await G.fetchState('a'); assert(await G.pushState('a', S([0], recent))); assert.deepEqual(w.net.gist.a.completed, [0]);
  },
};
(async () => {
  let bad = 0;
  for (const name in cases) try { await cases[name](); console.log('ok   ' + name); } catch (e) { bad++; console.log('FAIL ' + name + '\n' + e.stack); }
  console.log(`done ${Object.keys(cases).length} cases, ${bad} failed`); process.exit(bad ? 1 : 0);
})();
