// CNC Edist depth engine: pure math, no DOM. Used by depth.html (browser) and tests (node).
// Depth values are Float32Array, row-major, 0..1, white = high.
(function (root) {
  const clamp01 = v => v < 0 ? 0 : v > 1 ? 1 : v;

  // bilinear resample of a (sw x sh) grid to (dw x dh)
  function resize(src, sw, sh, dw, dh) {
    const out = new Float32Array(dw * dh);
    for (let y = 0; y < dh; y++) {
      const v = dh > 1 ? y / (dh - 1) * (sh - 1) : 0, r = Math.min(sh - 2, Math.max(0, Math.floor(v))), fv = sh > 1 ? v - r : 0;
      for (let x = 0; x < dw; x++) {
        const u = dw > 1 ? x / (dw - 1) * (sw - 1) : 0, i = Math.min(sw - 2, Math.max(0, Math.floor(u))), fu = sw > 1 ? u - i : 0, k = r * sw + i;
        const a = src[k], b = src[k + (sw > 1 ? 1 : 0)], c = src[k + (sh > 1 ? sw : 0)], d = src[k + (sw > 1 ? 1 : 0) + (sh > 1 ? sw : 0)];
        out[y * dw + x] = (a * (1 - fu) + b * fu) * (1 - fv) + (c * (1 - fu) + d * fu) * fv;
      }
    }
    return out;
  }

  function normalize(a) {
    let mn = Infinity, mx = -Infinity; for (const v of a) { if (v < mn) mn = v; if (v > mx) mx = v }
    const o = new Float32Array(a.length), s = mx - mn || 1; for (let i = 0; i < a.length; i++) o[i] = (a[i] - mn) / s; return o;
  }

  // separable box blur, radius r (repeated 2x ~ gaussian)
  function box(a, w, h, r) {
    if (r < 1) return a; const t = new Float32Array(a.length), o = new Float32Array(a.length), n = 2 * r + 1;
    for (let y = 0; y < h; y++) { const row = y * w; let s = 0; for (let x = -r; x <= r; x++) s += a[row + Math.min(w - 1, Math.max(0, x))]; for (let x = 0; x < w; x++) { t[row + x] = s / n; s += a[row + Math.min(w - 1, x + r + 1)] - a[row + Math.max(0, x - r)] } }
    for (let x = 0; x < w; x++) { let s = 0; for (let y = -r; y <= r; y++) s += t[Math.min(h - 1, Math.max(0, y)) * w + x]; for (let y = 0; y < h; y++) { o[y * w + x] = s / n; s += t[Math.min(h - 1, y + r + 1) * w + x] - t[Math.max(0, y - r) * w + x] } }
    return o;
  }
  const blur = (a, w, h, r) => r < 1 ? a : box(box(a, w, h, Math.max(1, r >> 1)), w, h, Math.max(1, r - (r >> 1)));

  // overlapping tiles covering W x H, each about `size` px, overlap fraction ov
  function tiles(W, H, size, ov = 0.3) {
    const plan = (L) => { if (L <= size) return [[0, L]]; const step = size * (1 - ov), n = Math.ceil((L - size) / step) + 1, st = (L - size) / (n - 1), out = []; for (let i = 0; i < n; i++) { const s = Math.round(i * st); out.push([s, size]) } return out };
    const xs = plan(W), ys = plan(H), out = [];
    for (const [y, th] of ys) for (const [x, tw] of xs) out.push({ x, y, w: Math.min(tw, W - x), h: Math.min(th, H - y) });
    return out;
  }

  // least squares a,b so that a*t+b ~ g over the region
  function fit(t, g) {
    let n = t.length, st = 0, sg = 0, stt = 0, stg = 0;
    for (let i = 0; i < n; i++) { st += t[i]; sg += g[i]; stt += t[i] * t[i]; stg += t[i] * g[i] }
    const den = n * stt - st * st; if (Math.abs(den) < 1e-9) return [1, (sg - st) / n];
    const a = (n * stg - st * sg) / den; return [a, (sg - a * st) / n];
  }

  // merge tile depths onto the global depth G (W x H). parts: [{x,y,w,h,d}] with d already resized to w x h.
  // Low frequencies come from G (no seams, right overall shape); fine detail from the tiles.
  function merge(G, W, H, parts, R) {
    const acc = new Float32Array(W * H), wt = new Float32Array(W * H);
    for (const p of parts) {
      const gt = new Float32Array(p.w * p.h);
      for (let y = 0; y < p.h; y++) for (let x = 0; x < p.w; x++) gt[y * p.w + x] = G[(p.y + y) * W + p.x + x];
      const [a, b] = fit(p.d, gt);
      for (let y = 0; y < p.h; y++) {
        const wy = Math.min(1, (Math.min(y, p.h - 1 - y) + 1) / (p.h * 0.18));
        for (let x = 0; x < p.w; x++) {
          const wx = Math.min(1, (Math.min(x, p.w - 1 - x) + 1) / (p.w * 0.18)), w = wx * wy, k = (p.y + y) * W + p.x + x;
          acc[k] += w * (a * p.d[y * p.w + x] + b); wt[k] += w;
        }
      }
    }
    const M = new Float32Array(W * H); for (let i = 0; i < M.length; i++) M[i] = wt[i] > 0 ? acc[i] / wt[i] : G[i];
    const gl = blur(G, W, H, R), ml = blur(M, W, H, R), out = new Float32Array(W * H);
    for (let i = 0; i < out.length; i++) out[i] = gl[i] + (M[i] - ml[i]);
    return out;
  }

  function otsu(a) {
    const bins = 256, h = new Float64Array(bins); for (const v of a) h[Math.min(bins - 1, Math.max(0, Math.floor(v * bins)))]++;
    let total = a.length, sum = 0; for (let i = 0; i < bins; i++) sum += i * h[i];
    let wB = 0, sB = 0, best = 0, th = 0;
    const vs = new Float64Array(bins);
    for (let i = 0; i < bins; i++) { wB += h[i]; if (!wB) continue; const wF = total - wB; if (!wF) break; sB += i * h[i]; const mB = sB / wB, mF = (sum - sB) / wF, v = wB * wF * (mB - mF) ** 2; vs[i] = v; if (v > best) { best = v; th = i } }
    let e = th; while (e + 1 < bins && vs[e + 1] >= best * 0.999) e++; // flat top (empty gap): take its middle
    return ((th + e) / 2 + 0.5) / bins;
  }

  // flatten the background below an automatic threshold. The cut line is anti-aliased so the
  // wall around the subject is smooth, not a pixel staircase.
  function cleanBackground(a, w, h) {
    const t = otsu(a) * 0.85, o = new Float32Array(a.length), e = 0.04;
    for (let i = 0; i < a.length; i++) { const v = (a[i] - t) / (1 - t); o[i] = v <= 0 ? 0 : v < e ? v * v / (2 * e) : v - e / 2 }
    if (w && h) { // soften only a thin band along the outline
      const r = Math.max(1, Math.round(Math.max(w, h) / 600)), sm = blur(o, w, h, r), m = new Float32Array(o.length);
      for (let i = 0; i < o.length; i++) m[i] = o[i] > 0 ? 1 : 0; const mb = blur(m, w, h, r * 2);
      for (let i = 0; i < o.length; i++) if (mb[i] > 0.02 && mb[i] < 0.98) o[i] = sm[i];
    }
    return normalize(o);
  }

  // carving detail from the photo: denoise, then keep the middle band of sizes (engravings, beads,
  // grooves), not pixel noise and not big lighting. Returns roughly -0.5..0.5.
  function detailBand(gray, w, h) {
    const r1 = Math.max(1, Math.round(Math.max(w, h) / 1000)), g = guided(gray, w, h, 2 * r1, 0.001), a = blur(g, w, h, r1), b = blur(g, w, h, 6 * r1), o = new Float32Array(g.length);
    for (let i = 0; i < o.length; i++) o[i] = a[i] - b[i];
    return o;
  }
  // add the band to the depth on the subject only (soft mask), amount ~0.3..0.6
  function addBand(d, band, w, h, amt, onlySubject = true) {
    const o = new Float32Array(d.length); let mb = null;
    if (onlySubject) { const m = subjectMask(d, w, h); mb = blur(m, w, h, Math.max(2, Math.round(Math.max(w, h) / 250))) }
    for (let i = 0; i < o.length; i++) o[i] = clamp01(d[i] + amt * band[i] * (mb ? mb[i] : 1));
    return o;
  }

  // bounding box of content (values above eps), with a margin
  function trimBox(a, W, H, eps = 0.02, pad = 0.02) {
    let x0 = W, y0 = H, x1 = -1, y1 = -1;
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) if (a[y * W + x] > eps) { if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y }
    if (x1 < 0) return { x: 0, y: 0, w: W, h: H };
    const m = Math.round(Math.max(W, H) * pad); x0 = Math.max(0, x0 - m); y0 = Math.max(0, y0 - m); x1 = Math.min(W - 1, x1 + m); y1 = Math.min(H - 1, y1 + m);
    return { x: x0, y: y0, w: x1 - x0 + 1, h: y1 - y0 + 1 };
  }
  function crop(a, W, b) { const o = new Float32Array(b.w * b.h); for (let y = 0; y < b.h; y++) o.set(a.subarray((b.y + y) * W + b.x, (b.y + y) * W + b.x + b.w), y * b.w); return o }

  // add photo high-pass detail (carving texture) where there is relief
  function addDetail(d, gray, W, H, amt) {
    if (!amt) return d; const r = Math.max(2, Math.round(Math.max(W, H) / 260)), bl = blur(gray, W, H, r), o = new Float32Array(d.length);
    for (let i = 0; i < d.length; i++) { const v = d[i]; o[i] = clamp01(v + amt * (gray[i] - bl[i]) * Math.min(1, v * 5)) }
    return o;
  }

  // relief shaping used by the 3D preview and exports. s: {invert, contrast, highlights, shadows, intensity, cut}
  function shape(d, s) {
    const o = new Float32Array(d.length), c = s.contrast ?? 1, hl = (s.highlights || 0) / 100, sh = (s.shadows || 0) / 100, g = 1 + 1.5 * (s.intensity || 0) / 100, cut = s.cut || 0;
    const ss = (a, b, x) => { const t = clamp01((x - a) / (b - a)); return t * t * (3 - 2 * t) };
    for (let i = 0; i < d.length; i++) {
      let v = s.invert ? 1 - d[i] : d[i];
      if (cut) v = v <= cut ? 0 : (v - cut) / (1 - cut);
      v = 0.5 + (v - 0.5) * c;
      v += hl * 0.25 * ss(0.5, 1, v) + sh * 0.25 * (1 - ss(0, 0.5, v));
      v = Math.pow(clamp01(v), g);
      o[i] = clamp01(v);
    }
    return o;
  }

  // closed OBJ mesh text from a height grid (top surface + flat back + walls), sizes in mm
  function obj(vals, w, h, Wmm, Hmm, Dmm, Bmm, maxN = 500) {
    const s = Math.min(1, maxN / Math.max(w, h)), nx = Math.max(2, Math.round(w * s)), ny = Math.max(2, Math.round(h * s));
    const L = ['# CNC Edist relief ' + Wmm.toFixed(1) + ' x ' + Hmm.toFixed(1) + ' mm', 'o relief'];
    const f = n => n.toFixed(3);
    for (let r = 0; r < ny; r++) for (let i = 0; i < nx; i++) { const x = Math.round(i / (nx - 1) * (w - 1)), y = Math.round(r / (ny - 1) * (h - 1)); L.push(`v ${f(-Wmm / 2 + i / (nx - 1) * Wmm)} ${f(Hmm / 2 - r / (ny - 1) * Hmm)} ${f(Bmm + vals[y * w + x] * Dmm)}`) }
    const top = nx * ny; // bottom ring vertices follow
    const ring = []; for (let i = 0; i < nx; i++) ring.push([i, 0]); for (let r = 1; r < ny; r++) ring.push([nx - 1, r]); for (let i = nx - 2; i >= 0; i--) ring.push([i, ny - 1]); for (let r = ny - 2; r > 0; r--) ring.push([0, r]);
    for (const [i, r] of ring) L.push(`v ${f(-Wmm / 2 + i / (nx - 1) * Wmm)} ${f(Hmm / 2 - r / (ny - 1) * Hmm)} 0`);
    const V = (i, r) => r * nx + i + 1;
    for (let r = 0; r < ny - 1; r++) for (let i = 0; i < nx - 1; i++) { L.push(`f ${V(i, r)} ${V(i, r + 1)} ${V(i + 1, r)}`); L.push(`f ${V(i + 1, r)} ${V(i, r + 1)} ${V(i + 1, r + 1)}`) }
    const n = ring.length;
    for (let k = 0; k < n; k++) { const [i1, r1] = ring[k], [i2, r2] = ring[(k + 1) % n], b1 = top + k + 1, b2 = top + (k + 1) % n + 1; L.push(`f ${V(i1, r1)} ${V(i2, r2)} ${b2}`); L.push(`f ${V(i1, r1)} ${b2} ${b1}`) }
    L.push('f ' + Array.from({ length: n }, (_, k) => top + k + 1).join(' ')); // flat back, facing down
    return L.join('\n') + '\n';
  }


  // edge-preserving smoothing (self-guided filter): removes grain, keeps the edges of forms
  function guided(a, w, h, r, eps) {
    const aa = new Float32Array(a.length); for (let i = 0; i < a.length; i++) aa[i] = a[i] * a[i];
    const m = box(a, w, h, r), m2 = box(aa, w, h, r), A = new Float32Array(a.length), B = new Float32Array(a.length);
    for (let i = 0; i < a.length; i++) { const v = m2[i] - m[i] * m[i], k = v / (v + eps); A[i] = k; B[i] = m[i] - k * m[i] }
    const mA = box(A, w, h, r), mB = box(B, w, h, r), o = new Float32Array(a.length);
    for (let i = 0; i < a.length; i++) o[i] = mA[i] * a[i] + mB[i];
    return o;
  }

  // bas-relief: keep each form rounded but squeeze the big front-to-back distances,
  // like a carver does. mask (optional) = 1 on the subject, 0 on the background.
  function basRelief(d, w, h, amt = 0.6, mask = null) {
    const R = Math.max(4, Math.round(Math.max(w, h) / 7)), low = blur(d, w, h, R), o = new Float32Array(d.length);
    for (let i = 0; i < d.length; i++) o[i] = d[i] - amt * low[i];
    let mn = Infinity, mx = -Infinity; for (let i = 0; i < o.length; i++) { if (mask && !mask[i]) continue; if (o[i] < mn) mn = o[i]; if (o[i] > mx) mx = o[i] }
    const s = mx - mn || 1; for (let i = 0; i < o.length; i++) o[i] = mask && !mask[i] ? 0 : clamp01((o[i] - mn) / s * 0.92 + 0.08);
    return o;
  }

  // soft subject mask from a depth map: 1 = subject, 0 = background, smooth edge
  function subjectMask(d, w, h) {
    const t = otsu(d), m = new Float32Array(d.length); for (let i = 0; i < d.length; i++) m[i] = d[i] > t ? 1 : 0;
    const s = blur(m, w, h, Math.max(1, Math.round(Math.max(w, h) / 500))); for (let i = 0; i < s.length; i++) s[i] = s[i] > 0.5 ? 1 : 0; return s;
  }

  // lambert shading of a height map for quick previews; z = height scale in pixels
  function hillshade(d, w, h, z = 60) {
    const o = new Uint8ClampedArray(w * h), L = [-0.5, 0.6, 0.62], n = Math.hypot(...L);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const i = y * w + x, dx = (d[y * w + Math.min(w - 1, x + 1)] - d[y * w + Math.max(0, x - 1)]) * z / 2, dy = (d[Math.max(0, y - 1) * w + x] - d[Math.min(h - 1, y + 1) * w + x]) * z / 2;
      const nl = Math.hypot(dx, dy, 1), v = (-dx * L[0] - dy * L[1] + L[2]) / (nl * n); o[i] = 40 + 215 * Math.max(0, v);
    }
    return o;
  }

  root.DepthCore = { clamp01, resize, normalize, blur, tiles, fit, merge, otsu, cleanBackground, trimBox, crop, addDetail, shape, obj, guided, basRelief, subjectMask, hillshade, detailBand, addBand };
})(typeof window !== 'undefined' ? window : globalThis);
