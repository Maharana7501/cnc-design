// Shared helpers for the CNC Edits free tools. No server: everything runs in the visitor's browser.
const CNC = (() => {
  const $ = s => document.querySelector(s);
  let tt;
  function toast(m) { let t = $('#toast'); if (!t) { t = document.createElement('div'); t.id = 'toast'; document.body.append(t) } t.textContent = m; t.hidden = false; clearTimeout(tt); tt = setTimeout(() => t.hidden = true, 2800) }

  function nav(active) {
    const links = [['../index.html', 'Home'], ['../designs.html', 'Designs'], ['index.html', 'Free tools'], ['depth.html', 'Depth map'], ['relief.html', 'Relief / STL'], ['vector.html', 'Photo to DXF'], ['upscale.html', 'HD upscale'], ['correct.html', 'Photo correction']];
    const el = document.createElement('header'); el.className = 'top';
    el.innerHTML = `<div class="wrap"><a class="brand" href="../index.html"><svg viewBox="0 0 32 32" aria-hidden="true"><path d="M5 27L14 5" stroke="#ef4444" stroke-width="4.2" stroke-linecap="round"/><path d="M12 27L21 5" stroke="#2563eb" stroke-width="4.2" stroke-linecap="round"/><path d="M19 27L28 5" stroke="#f5b301" stroke-width="4.2" stroke-linecap="round"/></svg><span>CNC <b>Edist</b></span></a><nav class="nav">${links.map(([h, t]) => `<a href="${h}"${h === active ? ' aria-current="page"' : ''}>${t}</a>`).join('')}</nav></div>`;
    document.body.prepend(el);
  }

  // file picking: a drop zone element + hidden input
  function picker(zone, onFile, accept = 'image/*') {
    const inp = document.createElement('input'); inp.type = 'file'; inp.accept = accept; inp.hidden = true; zone.after(inp);
    zone.onclick = () => inp.click();
    inp.onchange = () => { if (inp.files[0]) onFile(inp.files[0]); inp.value = '' };
    zone.ondragover = e => { e.preventDefault(); zone.classList.add('over') };
    zone.ondragleave = () => zone.classList.remove('over');
    zone.ondrop = e => { e.preventDefault(); zone.classList.remove('over'); const f = e.dataTransfer.files[0]; if (f) onFile(f) };
  }
  function loadImage(file) {
    return new Promise((ok, no) => { const url = URL.createObjectURL(file), im = new Image(); im.onload = () => ok(im); im.onerror = () => no(new Error('Could not read that image')); im.src = url });
  }
  // draw image to canvas, longest side limited
  function toCanvas(img, max = 4096) {
    const s = Math.min(1, max / Math.max(img.naturalWidth || img.width, img.naturalHeight || img.height));
    const c = document.createElement('canvas'); c.width = Math.round((img.naturalWidth || img.width) * s); c.height = Math.round((img.naturalHeight || img.height) * s);
    const x = c.getContext('2d'); x.fillStyle = '#fff'; x.fillRect(0, 0, c.width, c.height); x.drawImage(img, 0, 0, c.width, c.height); return c;
  }
  function gray(canvas) {
    const d = canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height).data, g = new Float32Array(canvas.width * canvas.height);
    for (let i = 0; i < g.length; i++) g[i] = (0.299 * d[i * 4] + 0.587 * d[i * 4 + 1] + 0.114 * d[i * 4 + 2]) / 255;
    return g;
  }
  function boxBlur(a, w, h, r) {
    if (r < 1) return a; const t = new Float32Array(a.length), o = new Float32Array(a.length);
    for (let y = 0; y < h; y++) { let s = 0; const row = y * w; for (let x = -r; x <= r; x++) s += a[row + Math.min(w - 1, Math.max(0, x))]; for (let x = 0; x < w; x++) { t[row + x] = s / (2 * r + 1); s += a[row + Math.min(w - 1, x + r + 1)] - a[row + Math.max(0, x - r)] } }
    for (let x = 0; x < w; x++) { let s = 0; for (let y = -r; y <= r; y++) s += t[Math.min(h - 1, Math.max(0, y)) * w + x]; for (let y = 0; y < h; y++) { o[y * w + x] = s / (2 * r + 1); s += t[Math.min(h - 1, y + r + 1) * w + x] - t[Math.max(0, y - r) * w + x] } }
    return o;
  }

  async function save(name, blob) {
    try { const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 5000); toast('Saved ' + name) }
    catch (e) { toast('Could not save the file') }
  }

  // 16-bit grayscale PNG from values 0..1
  const CRC = (() => { const t = new Uint32Array(256); for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0 } return t })();
  const crc = b => { let c = 0xffffffff; for (let i = 0; i < b.length; i++) c = CRC[(c ^ b[i]) & 255] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0 };
  function chunk(type, data) { const o = new Uint8Array(12 + data.length), dv = new DataView(o.buffer); dv.setUint32(0, data.length); for (let i = 0; i < 4; i++) o[4 + i] = type.charCodeAt(i); o.set(data, 8); dv.setUint32(8 + data.length, crc(o.subarray(4, 8 + data.length))); return o }
  async function png16(vals, w, h) {
    const raw = new Uint8Array((w * 2 + 1) * h); let o = 0;
    for (let y = 0; y < h; y++) { raw[o++] = 0; for (let x = 0; x < w; x++) { const v = Math.round(Math.min(1, Math.max(0, vals[y * w + x])) * 65535); raw[o++] = v >> 8; raw[o++] = v & 255 } }
    const z = new Uint8Array(await new Response(new Blob([raw]).stream().pipeThrough(new CompressionStream('deflate'))).arrayBuffer());
    const ih = new Uint8Array(13), dv = new DataView(ih.buffer); dv.setUint32(0, w); dv.setUint32(4, h); ih[8] = 16;
    return new Blob([new Uint8Array([137, 80, 78, 71, 13, 10, 26, 10]), chunk('IHDR', ih), chunk('IDAT', z), chunk('IEND', new Uint8Array(0))], { type: 'image/png' });
  }

  // closed binary STL from a height grid (values 0..1), sizes in mm
  function stl(vals, w, h, Wmm, Hmm, Dmm, Bmm, maxN = 600) {
    const s = Math.min(1, maxN / Math.max(w, h)), nx = Math.max(2, Math.round(w * s)) - 1, ny = Math.max(2, Math.round(h * s)) - 1;
    const g = new Float32Array((nx + 1) * (ny + 1));
    for (let r = 0; r <= ny; r++) for (let i = 0; i <= nx; i++) { const x = Math.round(i / nx * (w - 1)), y = Math.round(r / ny * (h - 1)); g[r * (nx + 1) + i] = vals[y * w + x] }
    const dx = Wmm / nx, dy = Hmm / ny, n = 2 * nx * ny + 2 + 4 * (nx + ny), buf = new ArrayBuffer(84 + 50 * n), dv = new DataView(buf); dv.setUint32(80, n, true); let o = 84;
    const P = (i, r, top) => [-Wmm / 2 + i * dx, Hmm / 2 - r * dy, top ? Bmm + g[r * (nx + 1) + i] * Dmm : 0];
    const T = (a, b, c) => { const ux = b[0] - a[0], uy = b[1] - a[1], uz = b[2] - a[2], vx = c[0] - a[0], vy = c[1] - a[1], vz = c[2] - a[2]; let X = uy * vz - uz * vy, Y = uz * vx - ux * vz, Z = ux * vy - uy * vx; const L = Math.hypot(X, Y, Z) || 1; for (const v of [X / L, Y / L, Z / L, ...a, ...b, ...c]) { dv.setFloat32(o, v, true); o += 4 } o += 2 };
    for (let r = 0; r < ny; r++) for (let i = 0; i < nx; i++) { const a = P(i, r, 1), b = P(i + 1, r, 1), c = P(i, r + 1, 1), d = P(i + 1, r + 1, 1); T(a, c, b); T(b, c, d) }
    const BL = [-Wmm / 2, -Hmm / 2, 0], BR = [Wmm / 2, -Hmm / 2, 0], TR = [Wmm / 2, Hmm / 2, 0], TL = [-Wmm / 2, Hmm / 2, 0]; T(BL, TL, TR); T(BL, TR, BR);
    const wall = (i1, r1, i2, r2) => { const p0 = P(i1, r1, 0), q0 = P(i2, r2, 0), p1 = P(i1, r1, 1), q1 = P(i2, r2, 1); T(p0, q0, q1); T(p0, q1, p1) };
    for (let i = 0; i < nx; i++) wall(i, ny, i + 1, ny); for (let r = ny; r > 0; r--) wall(nx, r, nx, r - 1); for (let i = nx; i > 0; i--) wall(i, 0, i - 1, 0); for (let r = 0; r < ny; r++) wall(0, r, 0, r + 1);
    return new Blob([buf], { type: 'model/stl' });
  }

  // tiny IndexedDB store to hand a depth map from one tool to another
  function idb() { return new Promise((ok, no) => { const r = indexedDB.open('cncedits', 1); r.onupgradeneeded = () => r.result.createObjectStore('kv'); r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error) }) }
  async function put(k, v) { const db = await idb(); return new Promise((ok, no) => { const t = db.transaction('kv', 'readwrite'); t.objectStore('kv').put(v, k); t.oncomplete = ok; t.onerror = () => no(t.error) }) }
  async function take(k) { const db = await idb(); return new Promise((ok, no) => { const t = db.transaction('kv', 'readwrite'), s = t.objectStore('kv'), g = s.get(k); g.onsuccess = () => { s.delete(k); ok(g.result) }; t.onerror = () => no(t.error) }) }

  const TRANSFORMERS = 'https://cdn.jsdelivr.net/npm/@huggingface/transformers@3.0.2';
  return { $, toast, nav, picker, loadImage, toCanvas, gray, boxBlur, save, png16, stl, put, take, TRANSFORMERS };
})();
