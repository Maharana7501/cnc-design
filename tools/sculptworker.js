// CNC Edist sculpt worker: runs the AI on the visitor's own graphics card and builds the relief.
// Nothing is uploaded: the photo stays on this device. Module worker, used by depth.html.
import * as ort from 'https://cdn.jsdelivr.net/npm/onnxruntime-web@1.31.1/dist/ort.webgpu.bundle.min.mjs';
import './sculptcore.js?v=202612272200';
import './depthcore.js?v=202612272200';
const S = globalThis.SculptCore, DC = globalThis.DepthCore, CACHE = 'cncedist-ai-1';
ort.env.wasm.wasmPaths = 'https://cdn.jsdelivr.net/npm/onnxruntime-web@1.31.1/dist/'; ort.env.wasm.numThreads = 1; ort.env.logLevel = 'error';

let base = '', man = null, f16 = false, gpu = false, keep = false, sess = {}, busy = false; // groups of files: lite (subject + depth) and sculpt (the large surface model)
const say = (stage, p, text) => postMessage({ type: 'progress', stage, p, text });

// ---------- files: downloaded once, then read from the browser's own storage ----------
async function store() { try { return await caches.open(CACHE) } catch (e) { return null } }
async function fetchPart(f, onBytes) { // f: {f: name, n: bytes, h: sha-256}
  const url = base + f.f, c = await store(), hit = c && await c.match(url);
  if (hit) { const b = await hit.arrayBuffer(); if (b.byteLength === f.n) { onBytes(f.n); return b } await c.delete(url) }
  for (let t = 0; ; t++) {
    let got = 0;
    try {
      const r = await fetch(url); if (!r.ok) throw new Error('HTTP ' + r.status);
      const u = new Uint8Array(f.n), rd = r.body.getReader(); for (; ;) { const { done, value } = await rd.read(); if (done) break; if (got + value.length > f.n) throw new Error('size'); u.set(value, got); got += value.length; onBytes(value.length) }
      if (got !== f.n) throw new Error('size'); if (f.h && crypto.subtle) { const d = new Uint8Array(await crypto.subtle.digest('SHA-256', u)); if ([...d].map(x => x.toString(16).padStart(2, '0')).join('') !== f.h) throw new Error('checksum') }
      if (c) try { await c.put(url, new Response(u, { headers: { 'content-type': 'application/octet-stream' } })) } catch (e) { /* storage full: keep going, it just downloads again next time */ }
      return u.buffer;
    } catch (e) { onBytes(-got); if (t >= 3) throw new Error('The AI file could not be downloaded (' + e.message + '). Check your internet and try again.'); await new Promise(r => setTimeout(r, 1500 * (t + 1))) }
  }
}
async function manifest() {
  if (man) return man; const c = await store(), url = base + 'model.json';
  try { const r = await fetch(url, { cache: 'no-cache' }); if (!r.ok) throw 0; const j = await r.clone().json(); if (c) await c.put(url, r); man = j } catch (e) { const h = c && await c.match(url); if (!h) throw new Error('The AI could not be reached. Check your internet and try again.'); man = await h.json() }
  if (c) { const ok = new Set([url, ...Object.values(man.groups).flatMap(g => g.files).map(f => base + f.f)]); for (const k of await c.keys()) if (k.url.startsWith(base) && !ok.has(k.url)) await c.delete(k) } // drop parts of older versions
  return man;
}
async function status() { // how much of each group is still to download
  await manifest(); const c = await store(), r = {}; for (const g in man.groups) { let have = 0, total = 0; for (const f of man.groups[g].files) { total += f.n; if (c && await c.match(base + f.f)) have += f.n } r[g] = { have, total } } return r;
}
async function download(groups) { // fetch every part that is missing, four at a time
  await manifest(); const c = await store(), miss = []; let total = 0, got = 0; for (const f of groups.flatMap(g => man.groups[g].files)) if (!(c && await c.match(base + f.f))) { miss.push(f); total += f.n }
  if (!miss.length) return; const t0 = performance.now(), mb = v => (v / 1048576).toFixed(0), tick = n => { got += n; const s = got / ((performance.now() - t0) / 1000), left = s > 0 ? (total - got) / s : 0; say('download', got / total, `Downloading the AI, first time only: ${mb(got)} of ${mb(total)} MB` + (got > 4e6 ? left > 90 ? ` · about ${Math.round(left / 60)} min left` : ` · about ${Math.max(5, Math.round(left / 5) * 5)} s left` : '')) };
  tick(0); let k = 0; await Promise.all(Array.from({ length: 4 }, async () => { while (k < miss.length) await fetchPart(miss[k++], tick) }));
}
const bytes = new Map(); // parts held in memory while a stage is being built
async function slice(g, o, n) { // read n bytes at offset o of a group's packed stream
  const out = new Uint8Array(n); let d = 0; for (const f of man.groups[g].files) { if (f.o + f.n <= o || f.o >= o + n) continue; if (!bytes.has(f.f)) bytes.set(f.f, new Uint8Array(await fetchPart(f, () => { }))); const b = bytes.get(f.f), a = Math.max(o, f.o), e = Math.min(o + n, f.o + f.n); out.set(b.subarray(a - f.o, e - f.o), a - o); d += e - a }
  if (d !== n) throw new Error('The AI file is damaged. Please try again.'); return out;
}

// ---------- unpacking: palette index per weight, one scale per channel, rare large weights stored exactly ----------
const fb = new Float32Array(1), ib = new Uint32Array(fb.buffer);
function half(v) { fb[0] = v; const x = ib[0], s = (x >>> 16) & 0x8000, e = (x >>> 23) & 255; let m = x & 0x7fffff; if (e < 103) return s; if (e < 113) { m |= 0x800000; const t = 126 - e; return s | ((m >> t) + ((m >> (t - 1)) & 1)) } if (e > 142) return s | 0x7bff; return (s | ((e - 112) << 10) | (m >> 13)) + ((m >> 12) & 1) }
function full(h) { const s = h & 0x8000 ? -1 : 1, e = (h >> 10) & 31, m = h & 1023; return e ? s * 2 ** (e - 15) * (1 + m / 1024) : s * 2 ** -24 * m }
export function unpack(p, t, out) { // p: packed bytes of tensor t, out: Uint16Array (half) or Float32Array view
  const F = out instanceof Float32Array, put = F ? v => v : half, dv = new DataView(p.buffer, p.byteOffset, p.byteLength); let q = 0;
  if (!t.b) { for (let i = 0; i < out.length; i++, q += 2) { const h = dv.getUint16(q, true); out[i] = F ? full(h) : h } return }
  const K = 1 << t.b, C = t.c, R = t.r, pal = new Float32Array(K), tab = F ? new Float32Array(K) : new Uint16Array(K); for (let i = 0; i < K; i++, q += 2) pal[i] = full(dv.getUint16(q, true));
  const sc = new Float32Array(C); for (let i = 0; i < C; i++, q += 2) sc[i] = full(dv.getUint16(q, true)) * t.s;
  const oi = q; q += t.x * 4; const ov = q; q += t.x * 2; const mask = K - 1, B = t.b; let acc = 0, nb = 0; // out index: channel-first unless the channel is the last axis
  for (let c = 0; c < C; c++) {
    for (let i = 0; i < K; i++) tab[i] = put(pal[i] * sc[c]); let o = t.l ? c : c * R; const d = t.l ? C : 1;
    if (B === 8) for (let i = 0; i < R; i++, o += d) out[o] = tab[p[q++]];
    else if (B === 4 && !nb) { let i = 0; for (; i + 1 < R; i += 2) { const v = p[q++]; out[o] = tab[v & 15]; o += d; out[o] = tab[v >> 4]; o += d } if (i < R) { acc = p[q++]; nb = 8; out[o] = tab[acc & 15]; acc >>= 4; nb -= 4 } }
    else for (let i = 0; i < R; i++, o += d) { while (nb < B) { acc |= p[q++] << nb; nb += 8 } out[o] = tab[acc & mask]; acc >>>= B; nb -= B }
  }
  for (let i = 0; i < t.x; i++) { const k = dv.getUint32(oi + i * 4, true), h = dv.getUint16(ov + i * 2, true), c = Math.floor(k / R), r = k - c * R; out[t.l ? r * C + c : k] = F ? full(h) : h }
}
async function session(name) {
  if (sess[name]) return sess[name]; const g = man.graphs[name], H = f16 && !!g.f16, w = H ? 2 : 4, data = new Uint8Array(g.count * w);
  for (const t of g.tensors) unpack(await slice(g.g, t.o, t.n), t, H ? new Uint16Array(data.buffer, t.d * 2, t.k) : new Float32Array(data.buffer, t.d * 4, t.k));
  bytes.clear(); const gf = H ? g.f16 : g.f32, graph = await slice(g.g, gf.o, gf.n); bytes.clear();
  const s = await ort.InferenceSession.create(graph, { executionProviders: [gpu ? 'webgpu' : 'wasm'], graphOptimizationLevel: 'all', externalData: data.length ? [{ path: 'w.bin', data }] : [], enableMemPattern: false }); sess[name] = s; return s;
}
async function run(name, feeds, last) { const s = await session(name), r = await s.run(feeds); const o = {}; for (const k of s.outputNames) o[k] = r[k]; if (!keep || last) { await s.release(); delete sess[name] } return o }

// ---------- photo in, normals / depth / subject out ----------
const tensor = (d, dims) => new ort.Tensor('float32', d, dims);
function pixels(img, w, h) { const c = new OffscreenCanvas(w, h), x = c.getContext('2d', { willReadFrequently: true }); x.imageSmoothingQuality = 'high'; x.drawImage(img, 0, 0, w, h); return x.getImageData(0, 0, w, h).data }
function planar(d, w, h, mean, std) { const n = w * h, o = new Float32Array(n * 3); for (let i = 0; i < n; i++) for (let c = 0; c < 3; c++) o[c * n + i] = (d[i * 4 + c] / 255 - mean[c]) / std[c]; return o }
const cpu = async t => t.location === 'cpu' ? t.data : await t.getData();

async function normals(img, W, H, side, note) {
  const k = side / Math.max(W, H), w = Math.max(64, Math.round(W * k / 64) * 64), h = Math.max(64, Math.round(H * k / 64) * 64);
  let live = { image: tensor(planar(pixels(img, w, h), w, h, [0, 0, 0], [1, 1, 1]), [1, 3, h, w]) }; const st = man.sculpt;
  for (let i = 0; i < st.length; i++) {
    note(i / st.length, i < 1 ? 'Reading the photo…' : `Sculpting the surface… ${i} of ${st.length - 1}`); const g = man.graphs[st[i]], f = {}; for (const n of g.in) f[n] = live[n];
    const o = await run(st[i], f); for (const n in o) live[n] = o[n]; for (const n of Object.keys(live)) if (!st.slice(i + 1).some(s => man.graphs[s].in.includes(n)) && n !== man.out) { live[n].dispose?.(); delete live[n] }
  }
  const d = await cpu(live[man.out]), n = w * h, N = new Float32Array(n * 3); for (let i = 0; i < n; i++) { const a = -(d[i] * 2 - 1), b = -(d[n + i] * 2 - 1), c = d[2 * n + i] * 2 - 1, l = 1 / Math.max(1e-6, Math.hypot(a, b, c)); N[i * 3] = a * l; N[i * 3 + 1] = b * l; N[i * 3 + 2] = c * l }
  return { N, w, h };
}
async function one(name, img, w, h, mean, std) { const g = man.graphs[name], o = await run(name, { [g.in[0]]: tensor(planar(pixels(img, w, h), w, h, mean, std), [1, 3, h, w]) }); return Float32Array.from(await cpu(o[g.out[0]])) }
const norm01 = a => { let lo = Infinity, hi = -Infinity; for (const v of a) { if (v < lo) lo = v; if (v > hi) hi = v } const k = 1 / (hi - lo || 1); for (let i = 0; i < a.length; i++) a[i] = (a[i] - lo) * k; return a };

async function sculpt({ img, side, cut }) {
  const W = img.width, H = img.height; await manifest(); await download(['lite', 'sculpt']);
  say('run', 0.02, 'Finding the subject…'); let M = null; if (cut) { M = norm01(await one('mask', img, 1024, 1024, [0.5, 0.5, 0.5], [1, 1, 1])) }
  say('run', 0.1, 'Working out the depth…'); const k = 518 / Math.min(W, H), dw = Math.max(14, Math.round(W * k / 14) * 14), dh = Math.max(14, Math.round(H * k / 14) * 14), D = norm01(await one('depth', img, dw, dh, [0.485, 0.456, 0.406], [0.229, 0.224, 0.225]));
  const { N, w, h } = await normals(img, W, H, side, (p, t) => say('run', 0.18 + 0.7 * p, t));
  say('run', 0.9, 'Carving the relief…'); const px = pixels(img, w, h), g = new Float32Array(w * h); for (let i = 0; i < g.length; i++) g[i] = (0.299 * px[i * 4] + 0.587 * px[i * 4 + 1] + 0.114 * px[i * 4 + 2]) / 255;
  return { N, D: S.resize(D, dw, dh, w, h), M: M && S.resize(M, 1024, 1024, w, h), g, w, h };
}

// light models: the page brings the depth map, the surface is taken from it
async function light({ img, cut, D, dw, dh }) {
  const W = img.width, H = img.height, q = 1100 / Math.max(W, H), w = Math.round(W * q), h = Math.round(H * q); let M = null;
  const a = S.resize(D, dw, dh, w, h), d = norm01(S.gauss(S.guided(a, a, w, h, 4, 2e-4), w, h, 1.2)); // the model leaves a faint grid: smooth it, keep the edges
  if (cut && man) try { await download(['lite']); say('run', 0.5, 'Finding the subject…'); M = S.resize(norm01(await one('mask', img, 1024, 1024, [0.5, 0.5, 0.5], [1, 1, 1])), 1024, 1024, w, h) } catch (e) { M = null }
  if (cut && !M) M = S.gauss(DC.subjectMask(d, w, h), w, h, 1.2); // no subject model at hand: cut by height
  say('run', 0.85, 'Carving the relief…'); const px = pixels(img, w, h), g = new Float32Array(w * h); for (let i = 0; i < g.length; i++) g[i] = (0.299 * px[i * 4] + 0.587 * px[i * 4 + 1] + 0.114 * px[i * 4 + 2]) / 255;
  return { N: S.normalsFromDepth(d, w, h, 0.55 * Math.max(w, h)), D: d, M, g, w, h };
}

let last = null; // kept so the sliders can re-carve without running the AI again
function carve(o) { const r = last, z = S.relief(r.N, r.D, r.M, r.w, r.h, { ...o, photo: r.g }), k = o.out / Math.max(r.w, r.h); let w = r.w, h = r.h, a = z; if (k > 1.02) { w = Math.round(r.W * o.out / Math.max(r.W, r.H)); h = Math.round(r.H * o.out / Math.max(r.W, r.H)); a = S.resize(z, r.w, r.h, w, h); for (let i = 0; i < a.length; i++) a[i] = a[i] < 0 ? 0 : a[i] > 1 ? 1 : a[i] } return { z: a, w, h, info: z.info } }

if (typeof WorkerGlobalScope !== 'undefined') onmessage = async e => {
  const m = e.data;
  try {
    if (m.type === 'init') { base = m.base; const a = navigator.gpu && await navigator.gpu.requestAdapter({ powerPreference: 'high-performance' }).catch(() => null); gpu = !!a; f16 = gpu && a.features.has('shader-f16') && !m.f32; keep = !!m.keep; const i = a && a.info || {}, buf = a ? a.limits.maxStorageBufferBindingSize : 0; postMessage({ type: 'ready', gpu, f16, name: [i.vendor, i.architecture, i.description].filter(Boolean).join(' '), sculpt: gpu && buf >= 2 ** 28, groups: await status().catch(() => null) }) }
    else if (m.type === 'run') { if (busy) return; busy = true; const t = performance.now(), W = m.img.width, H = m.img.height; last = null; last = { ...(await (m.mode === 'sculpt' ? sculpt : light)(m)), W, H }; const r = carve({ ...m.opt, out: m.out }); postMessage({ type: 'done', ...r, ms: performance.now() - t }, [r.z.buffer]) }
    else if (m.type === 'carve') { if (!last) return; const r = carve({ ...m.opt, out: m.out }); postMessage({ type: 'done', again: true, ...r }, [r.z.buffer]) }
    else if (m.type === 'clear') { await caches.delete(CACHE); postMessage({ type: 'cleared' }) }
  } catch (err) { for (const k in sess) { try { await sess[k].release() } catch (x) { } delete sess[k] } bytes.clear(); postMessage({ type: 'error', message: String(err && err.message || err) }) }
  finally { if (m.type === 'run') busy = false }
};
