// CNC Edist sculpt engine: turns AI surface normals + a depth map into a carve-ready relief.
// Pure math, no DOM. Used by depth.html (browser worker) and by tests (node).
// All grids are Float32Array, row-major. Heights are 0..1, white = high.
(function (root) {
  const clamp = (v, a, b) => v < a ? a : v > b ? b : v;

  // ---------- filters ----------
  // running-sum box blur, radius r, edges repeated
  function box(a, w, h, r) {
    if (r < 1) return a; const t = new Float32Array(a.length), o = new Float32Array(a.length), n = 1 / (2 * r + 1);
    for (let y = 0; y < h; y++) {
      const q = y * w; let s = a[q] * (r + 1); for (let x = 1; x <= r; x++) s += a[q + Math.min(w - 1, x)];
      for (let x = 0; x < w; x++) { t[q + x] = s * n; s += a[q + Math.min(w - 1, x + r + 1)] - a[q + Math.max(0, x - r)] }
    }
    const s = new Float64Array(w); for (let x = 0; x < w; x++) s[x] = t[x] * (r + 1);
    for (let y = 1; y <= r; y++) { const q = Math.min(h - 1, y) * w; for (let x = 0; x < w; x++) s[x] += t[q + x] }
    for (let y = 0; y < h; y++) {
      const q = y * w, p = Math.min(h - 1, y + r + 1) * w, m = Math.max(0, y - r) * w;
      for (let x = 0; x < w; x++) { o[q + x] = s[x] * n; s[x] += t[p + x] - t[m + x] }
    }
    return o;
  }
  const gauss = (a, w, h, s) => { const r = Math.max(1, Math.round(s * 0.98)); return box(box(box(a, w, h, r), w, h, r), w, h, r) };
  // blur that ignores everything outside the mask, so outlines never bleed into the subject
  function maskBlur(a, m, w, h, s, gm) {
    const n = a.length, t = new Float32Array(n); for (let i = 0; i < n; i++) t[i] = a[i] * m[i];
    const b = gauss(t, w, h, s); gm = gm || gauss(m, w, h, s); for (let i = 0; i < n; i++) b[i] /= Math.max(gm[i], 1e-4); return b;
  }
  // guided filter: smooth p, but follow the edges of the guide I
  function guided(I, p, w, h, r, eps) {
    const n = p.length, a = new Float32Array(n), b = new Float32Array(n), mI = box(I, w, h, r), mp = box(p, w, h, r);
    for (let i = 0; i < n; i++) { a[i] = I[i] * p[i]; b[i] = I[i] * I[i] }
    const c = box(a, w, h, r), v = box(b, w, h, r);
    for (let i = 0; i < n; i++) { const k = (c[i] - mI[i] * mp[i]) / (v[i] - mI[i] * mI[i] + eps); a[i] = k; b[i] = mp[i] - k * mI[i] }
    const ma = box(a, w, h, r), mb = box(b, w, h, r); for (let i = 0; i < n; i++) ma[i] = ma[i] * I[i] + mb[i]; return ma;
  }
  // value below which a share p (0..1) of the samples lies (samples where sel is non-zero)
  function percentiles(a, ps, sel) {
    let lo = Infinity, hi = -Infinity, n = 0; for (let i = 0; i < a.length; i++) if (!sel || sel[i]) { const v = a[i]; if (v < lo) lo = v; if (v > hi) hi = v; n++ }
    if (!n) return ps.map(() => 0); if (hi <= lo) return ps.map(() => lo);
    const B = 8192, H = new Float64Array(B), k = (B - 1) / (hi - lo); for (let i = 0; i < a.length; i++) if (!sel || sel[i]) H[Math.floor((a[i] - lo) * k)]++;
    return ps.map(p => { let c = 0; const t = p * n; for (let i = 0; i < B; i++) { c += H[i]; if (c >= t) return lo + (i + 0.5) / k } return hi });
  }

  // ---------- resampling ----------
  const cub = t => { t = Math.abs(t); return t < 1 ? (1.5 * t - 2.5) * t * t + 1 : t < 2 ? ((-0.5 * t + 2.5) * t - 4) * t + 2 : 0 };
  // separable resize: bicubic up, area-aware down. ch = interleaved channels
  function resize(a, sw, sh, dw, dh, ch = 1) {
    if (sw === dw && sh === dh) return Float32Array.from(a);
    const plan = (s, d) => {
      const k = s / d, f = Math.max(1, k), idx = [], wt = []; for (let i = 0; i < d; i++) {
        const c = (i + 0.5) * k - 0.5, l = Math.ceil(c - 2 * f), r = Math.floor(c + 2 * f), ii = [], ww = []; let t = 0;
        for (let j = l; j <= r; j++) { const v = cub((j - c) / f); if (v) { ii.push(clamp(j, 0, s - 1)); ww.push(v); t += v } } idx.push(ii); wt.push(ww.map(v => v / t))
      } return [idx, wt]
    };
    const [xi, xw] = plan(sw, dw), [yi, yw] = plan(sh, dh), t = new Float32Array(dw * sh * ch), o = new Float32Array(dw * dh * ch);
    for (let x = 0; x < dw; x++) { const ii = xi[x], ww = xw[x]; for (let y = 0; y < sh; y++) for (let c = 0; c < ch; c++) { let s = 0; for (let j = 0; j < ii.length; j++) s += a[(y * sw + ii[j]) * ch + c] * ww[j]; t[(y * dw + x) * ch + c] = s } }
    for (let y = 0; y < dh; y++) { const ii = yi[y], ww = yw[y], q = y * dw * ch; for (let j = 0; j < ii.length; j++) { const p = ii[j] * dw * ch, v = ww[j]; for (let x = 0; x < dw * ch; x++) o[q + x] += t[p + x] * v } }
    return o;
  }

  // ---------- weighted least squares: find z whose slopes match (gx, gy) ----------
  // minimises  sum wx (z[x+1]-z[x]-gx)^2 + sum wy (z[y+1]-z[y]-gy)^2 + sum c (z-d)^2
  // multigrid-preconditioned conjugate gradients; a few passes are enough at any size
  function solve(gx, gy, wx, wy, c, d, w, h, iters = 14, tol = 2e-4) {
    const n = w * h, b = new Float32Array(n);
    for (let y = 0, i = 0; y < h; y++) for (let x = 0; x < w; x++, i++) {
      if (x === w - 1) wx[i] = 0; if (y === h - 1) wy[i] = 0; b[i] += c[i] * d[i];
      if (wx[i]) { const f = wx[i] * gx[i]; b[i] -= f; b[i + 1] += f } if (wy[i]) { const f = wy[i] * gy[i]; b[i] -= f; b[i + w] += f }
    }
    const L = [{ w, h, wx, wy, c }];
    for (let l = L[0]; Math.min(l.w, l.h) > 6; l = L[L.length - 1]) {
      const W = (l.w + 1) >> 1, H = (l.h + 1) >> 1, X = new Float32Array(W * H), Y = new Float32Array(W * H), C = new Float32Array(W * H);
      for (let y = 0, i = 0; y < l.h; y++) for (let x = 0; x < l.w; x++, i++) { const k = (y >> 1) * W + (x >> 1); C[k] += l.c[i]; if (x & 1) X[k] += l.wx[i] * 0.5; if (y & 1) Y[k] += l.wy[i] * 0.5 }
      for (let y = 0; y < H; y++) X[y * W + W - 1] = 0; for (let x = 0; x < W; x++) Y[(H - 1) * W + x] = 0;
      L.push({ w: W, h: H, wx: X, wy: Y, c: C });
    }
    for (const l of L) {
      l.i = new Float32Array(l.w * l.h); for (let y = 0, i = 0; y < l.h; y++) for (let x = 0; x < l.w; x++, i++) { let s = l.c[i] + l.wx[i] + l.wy[i]; if (x) s += l.wx[i - 1]; if (y) s += l.wy[i - l.w]; l.i[i] = 1 / Math.max(s, 1e-12) }
      l.z = new Float32Array(l.w * l.h); l.b = new Float32Array(l.w * l.h);
    }
    const nb = (l, z, i, x, y) => (x ? l.wx[i - 1] * z[i - 1] : 0) + (x < l.w - 1 ? l.wx[i] * z[i + 1] : 0) + (y ? l.wy[i - l.w] * z[i - l.w] : 0) + (y < l.h - 1 ? l.wy[i] * z[i + l.w] : 0);
    const sweep = (l, z, b, col) => {
      const { w, h, wx, wy, i: D } = l;
      for (let y = 0; y < h; y++) {
        const inner = y > 0 && y < h - 1; for (let x = (y + col) & 1; x < w; x += 2) {
          const i = y * w + x; z[i] = (b[i] + (inner && x > 0 && x < w - 1 ? wx[i - 1] * z[i - 1] + wx[i] * z[i + 1] + wy[i - w] * z[i - w] + wy[i] * z[i + w] : nb(l, z, i, x, y))) * D[i];
        }
      }
    };
    const apply = (l, z, o) => { for (let y = 0, i = 0; y < l.h; y++) for (let x = 0; x < l.w; x++, i++) o[i] = z[i] / l.i[i] - nb(l, z, i, x, y) };
    const cycle = k => {
      const l = L[k], z = l.z, b = l.b; z.fill(0);
      if (k === L.length - 1) { for (let t = 0; t < 40; t++) { sweep(l, z, b, 0); sweep(l, z, b, 1) } for (let t = 0; t < 40; t++) { sweep(l, z, b, 1); sweep(l, z, b, 0) } return }
      sweep(l, z, b, 0); sweep(l, z, b, 1); sweep(l, z, b, 0); sweep(l, z, b, 1);
      const m = L[k + 1]; m.b.fill(0);
      for (let y = 0, i = 0; y < l.h; y++) for (let x = 0; x < l.w; x++, i++) m.b[(y >> 1) * m.w + (x >> 1)] += b[i] - z[i] / l.i[i] + nb(l, z, i, x, y);
      cycle(k + 1); for (let y = 0, i = 0; y < l.h; y++) for (let x = 0; x < l.w; x++, i++) z[i] += m.z[(y >> 1) * m.w + (x >> 1)];
      sweep(l, z, b, 1); sweep(l, z, b, 0); sweep(l, z, b, 1); sweep(l, z, b, 0);
    };
    const dot = (a, b) => { let s = 0; for (let i = 0; i < n; i++) s += a[i] * b[i]; return s };
    const z = new Float32Array(n), r = b, p = new Float32Array(n), q = new Float32Array(n), r0 = Math.sqrt(dot(b, b)) || 1; let rz0 = 0, it = 0;
    for (; it < iters; it++) {
      L[0].b.set(r); cycle(0); const s = L[0].z, rz = dot(r, s), be = it ? rz / rz0 : 0; for (let i = 0; i < n; i++) p[i] = s[i] + be * p[i]; rz0 = rz;
      apply(L[0], p, q); const al = rz / (dot(p, q) || 1e-30); for (let i = 0; i < n; i++) { z[i] += al * p[i]; r[i] -= al * q[i] }
      if (Math.sqrt(dot(r, r)) < tol * r0) { it++; break }
    }
    z.info = { iters: it, res: Math.sqrt(dot(r, r)) / r0 }; return z;
  }

  // ---------- the relief ----------
  // N: unit normals, 3 values per point (x right, y down, z to the viewer), size w x h
  // D: depth 0..1 at w x h (white = near). M: subject mask 0..1 at w x h, or null for the whole picture.
  // o: detail (fine cuts), body (big shape), step (edges where parts overlap), wall (height of the outline),
  //    lim (steepest slope), tex + photo (surface texture from the photo's gray, 0 = none)
  function relief(N, D, M, w, h, o = {}) {
    const { detail = 1, body = 0.6, step = 0.6, wall = 0.16, lim = 2, tex = 0, photo = null } = o, n = w * h, Lg = Math.max(w, h), F = () => new Float32Array(n);
    let m = F(); const hard = F(); let area = 0; for (let i = 0; i < n; i++) { m[i] = M ? clamp((M[i] - 0.3) / 0.4, 0, 1) : 1; hard[i] = m[i] > 0.5 ? 1 : 0; area += hard[i] } area /= n;
    if (M) { m = box(box(m, w, h, 1), w, h, Math.max(1, Math.round(Lg / 800))); for (let i = 0; i < n; i++) { const t = clamp((m[i] - 0.12) / 0.76, 0, 1); m[i] = t * t * (3 - 2 * t) } } // a smooth, slightly sloped outline: no pixel stairs, and a V or ball bit can follow it
    if (area < 0.002) return relief(N, D, null, w, h, o);
    const nx = F(), ny = F(), nz = F(); for (let i = 0; i < n; i++) { nx[i] = N[i * 3]; ny[i] = N[i * 3 + 1]; nz[i] = N[i * 3 + 2] }
    // depth map: stretch on the subject, then line its edges up with the normals
    let [lo, hi] = percentiles(D, [0.01, 0.99], hard), d = F(); for (let i = 0; i < n; i++) d[i] = clamp((D[i] - lo) / (hi - lo + 1e-9), -0.2, 1.2);
    const e1 = guided(nz, guided(nx, d, w, h, 3, 1e-3), w, h, 2, 1e-3); for (let i = 0; i < n; i++) d[i] = (d[i] + e1[i]) / 2;
    // slopes from the normals; very steep parts are eased, not cut
    const px = F(), py = F(), gx = F(), gy = F();
    for (let i = 0; i < n; i++) { const z = clamp(nz[i], 0.08, 1), a = -nx[i] / z, b = -ny[i] / z, k = 1 / (1 + Math.hypot(a, b) / lim); px[i] = a * k; py[i] = b * k }
    for (let y = 0, i = 0; y < h; y++) for (let x = 0; x < w; x++, i++) { gx[i] = x < w - 1 ? (px[i] + px[i + 1]) / 2 : px[i]; gy[i] = y < h - 1 ? (py[i] + py[i + w]) / 2 : py[i] }
    // how many points of height the full range of the depth map is worth
    const s0 = Lg / 90, g0 = gauss(hard, w, h, s0), bx = maskBlur(gx, hard, w, h, s0, g0), by = maskBlur(gy, hard, w, h, s0, g0), ds = maskBlur(d, hard, w, h, s0, g0), mag = F();
    const DX = i => ds[i + 1] - ds[i], DY = i => ds[i + w] - ds[i]; for (let y = 0; y < h - 1; y++) for (let x = 0; x < w - 1; x++) { const i = y * w + x; mag[i] = Math.hypot(DX(i), DY(i)) }
    const [cut] = percentiles(mag, [0.8], hard); let u = 0, v = 1e-12; for (let y = 0; y < h - 1; y++) for (let x = 0; x < w - 1; x++) { const i = y * w + x; if (hard[i] && mag[i] < cut) { const a = DX(i), b = DY(i); u += bx[i] * a + by[i] * b; v += a * a + b * b } }
    const k = clamp(u / v, 0.12 * Lg, 0.9 * Lg);
    // where the depth jumps but the surface shows no slope, one part lies over another: add a short step
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const i = y * w + x, a = x < w - 1 ? (d[i + 1] - d[i]) * k : 0, b = y < h - 1 ? (d[i + w] - d[i]) * k : 0, e = Math.hypot(a, b), t = clamp((e - Math.hypot(gx[i], gy[i]) - 0.8) / 1.5, 0, 1);
      if (t) { const f = step * t * lim * (1 - Math.exp(-e / lim)) / (e + 1e-6); gx[i] += a * f; gy[i] += b * f }
    }
    // build the surface inside the subject; the background barely pulls on it
    const wx = F(), wy = F(), c = F(), dk = F(), ce = (2 * Math.PI / (Lg * 1.2)) ** 2 * 0.25;
    for (let y = 0, i = 0; y < h; y++) for (let x = 0; x < w; x++, i++) { wx[i] = x < w - 1 && hard[i] && hard[i + 1] ? 1 : 0.002; wy[i] = y < h - 1 && hard[i] && hard[i + w] ? 1 : 0.002; if (!hard[i]) gx[i] = gy[i] = 0; c[i] = hard[i] * ce + 1e-9; dk[i] = d[i] * k }
    const z = solve(gx, gy, wx, wy, c, dk, w, h), info = z.info;
    // the big shape comes from the depth map, everything smaller from the normals
    const sb = Lg * 0.16 * Math.sqrt(Math.min(1, area / 0.4)), gb = gauss(hard, w, h, sb), zb = maskBlur(z, hard, w, h, sb, gb), db = maskBlur(d, hard, w, h, sb, gb); for (let i = 0; i < n; i++) z[i] += 0.75 * (k * db[i] - zb[i]);
    // squeeze like a carver: large forms a lot, fine cuts a little
    const a0 = 0.17 * body, a1 = 0.6 * detail, O = 5, T = t => t * t * (3 - 2 * t), out = F(); for (let i = 0; i < n; i++) out[i] = a1 * z[i];
    for (let q = 0; q < O; q++) { const s = Lg * 0.16 / 2 ** q, ak = (T((q + 1) / O) - T(q / O)) * (a1 - a0), b = maskBlur(z, hard, w, h, s); for (let i = 0; i < n; i++) out[i] -= ak * b[i] }
    if (photo && tex) { const g = guided(photo, photo, w, h, 2, 4e-4), r = Math.max(1, Lg / 1000), a = gauss(g, w, h, r * 0.6), b = gauss(g, w, h, r * 4), t = tex * Lg * 0.02; for (let i = 0; i < n; i++) out[i] += t * (a[i] - b[i]) }
    // full range with soft ends, then the outline wall
    const [p0, p1] = percentiles(out, [0.006, 0.994], hard), rg = p1 - p0 || 1;
    for (let i = 0; i < n; i++) { let q = 0.06 + 0.86 * (out[i] - p0) / rg; if (q > 0.88) q = 0.88 + 0.12 * Math.tanh((q - 0.88) / 0.12); else if (q < 0.08) q = 0.08 * Math.exp((q - 0.08) / 0.08); out[i] = M ? m[i] * (wall + (1 - wall) * q) : q }
    out.info = { ...info, scale: k / Lg, range: rg / Lg, area }; return out;
  }

  // normals straight from a depth map, for devices that cannot run the large model
  function normalsFromDepth(d, w, h, k) {
    const N = new Float32Array(w * h * 3); for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const i = y * w + x, a = (d[y * w + Math.min(w - 1, x + 1)] - d[y * w + Math.max(0, x - 1)]) * k / 2, b = (d[Math.min(h - 1, y + 1) * w + x] - d[Math.max(0, y - 1) * w + x]) * k / 2, l = 1 / Math.hypot(a, b, 1); N[i * 3] = -a * l; N[i * 3 + 1] = -b * l; N[i * 3 + 2] = l } return N;
  }

  root.SculptCore = { box, gauss, maskBlur, guided, percentiles, resize, solve, relief, normalsFromDepth };
})(typeof globalThis !== 'undefined' ? globalThis : self);
