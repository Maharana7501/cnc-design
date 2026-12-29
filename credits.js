// CNC Edist credits (Firebase Firestore). Started by auth.js after sign-in loads.
// Prices: change them here AND in firestore.rules, then publish the rules in the Firebase console.
import { getFirestore, doc, collection, runTransaction, onSnapshot, getDoc, getDocs, query, orderBy, limit, serverTimestamp } from 'https://www.gstatic.com/firebasejs/10.12.2/firebase-firestore.js';

export const CONFIG = {
  on: true,        // false = every tool is free again, nothing is charged
  free: 200,       // gift for every Google account, once, on first sign-in
  generate: 5,     // make one relief / depth map
  unlock: 15       // 3D view + STL + OBJ + height map PNG (up to full 4K size) for one relief, once
};
const GUIDE = new URL('./my-credits.html', import.meta.url).href;

let db = null, uid = null, bal = null, unsub = null, ready, setReady;
const unlocked = new Set();
function resetReady() { ready = new Promise(r => { setReady = r }) }
resetReady();

const css = `
.cnc-cr{display:inline-flex;align-items:center;gap:6px;font:600 13px/1 Inter,system-ui,sans-serif;color:#221818;background:#fff0e5;border-radius:999px;padding:7px 12px;text-decoration:none;white-space:nowrap}
.cnc-cr b{color:#e22428}
#cnc-pay{position:fixed;inset:0;z-index:100;display:grid;place-items:center;padding:16px;background:rgba(30,16,14,.55);font-family:Inter,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
#cnc-pay .box{background:#fff;color:#221818;border-radius:24px;padding:26px 24px 20px;width:min(400px,100%);text-align:center;box-shadow:0 30px 60px rgba(0,0,0,.3)}
#cnc-pay h3{margin:0 0 8px;font-size:20px;font-weight:900;letter-spacing:-.01em}
#cnc-pay p{margin:0 0 18px;color:#70605e;font-size:14.5px;line-height:1.5}
#cnc-pay .row{display:flex;gap:10px}
#cnc-pay button{flex:1;font:inherit;font-weight:700;font-size:15px;border-radius:999px;padding:12px;cursor:pointer;border:2px solid #221818;background:#fff;color:#221818}
#cnc-pay button.ok{background:#e22428;border-color:#e22428;color:#fff}
#cnc-pay a{display:block;margin-top:14px;color:#e22428;font-size:13px}`;
const st = document.createElement('style'); st.textContent = css; document.head.append(st);

function emit() { document.dispatchEvent(new CustomEvent('cnc-credits', { detail: bal })); paintChips() }
function paintChips() {
  for (const el of document.querySelectorAll('[data-credits]')) el.textContent = bal == null ? '…' : String(bal);
  const host = document.querySelector('.cnc-user');
  if (host && uid && !host.querySelector('.cnc-cr')) { const a = document.createElement('a'); a.className = 'cnc-cr'; a.href = GUIDE; a.title = 'Your credits'; a.innerHTML = '<b data-credits>…</b> credits'; host.prepend(a) }
  for (const el of document.querySelectorAll('.cnc-cr [data-credits]')) el.textContent = bal == null ? '…' : String(bal);
}

// first sign-in: create the account with the free credits (only works once per Google account)
async function ensure(user) {
  const ref = doc(db, 'users', user.uid);
  await runTransaction(db, async tx => {
    const s = await tx.get(ref);
    if (!s.exists()) tx.set(ref, { credits: CONFIG.free, granted: CONFIG.free, spent: 0, email: user.email, createdAt: serverTimestamp() });
  });
}

export function start(app, auth) {
  db = getFirestore(app);
  document.addEventListener('cnc-auth', async e => {
    const user = e.detail; if (unsub) { unsub(); unsub = null }
    unlocked.clear(); bal = null;
    if (!user) { uid = null; resetReady(); emit(); return }
    uid = user.uid; emit();
    try {
      await ensure(user);
      unsub = onSnapshot(doc(db, 'users', uid), s => { bal = s.exists() ? s.data().credits : 0; emit(); setReady(true) }, () => setReady(false));
    } catch (err) { console.warn('credits', err); setReady(false) }
  });
  if (window.cncUser) document.dispatchEvent(new CustomEvent('cnc-auth', { detail: window.cncUser }));
}

function dialog(title, text, okLabel) {
  return new Promise(done => {
    const d = document.createElement('div'); d.id = 'cnc-pay';
    d.innerHTML = `<div class="box" role="dialog" aria-modal="true"><h3></h3><p></p><div class="row">${okLabel ? '<button type="button" data-v="0">Cancel</button><button type="button" class="ok" data-v="1"></button>' : '<button type="button" class="ok" data-v="0">OK</button>'}</div><a href="${GUIDE}" target="_blank" rel="noopener">How credits work</a></div>`;
    d.querySelector('h3').textContent = title; d.querySelector('p').textContent = text;
    if (okLabel) d.querySelector('.ok').textContent = okLabel;
    d.onclick = e => { const b = e.target.closest('button'); if (b || e.target === d) { d.remove(); done(b && b.dataset.v === '1') } };
    document.body.append(d); d.querySelector('.ok').focus();
  });
}

async function charge(action, ref) {
  const cost = CONFIG[action], uref = doc(db, 'users', uid), sref = doc(collection(uref, 'spends')), lref = doc(uref, 'unlocks', ref);
  return runTransaction(db, async tx => {
    if (action === 'unlock' && (await tx.get(lref)).exists()) return 'had';
    const u = await tx.get(uref), c = u.exists() ? u.data().credits : 0;
    if (c < cost) return 'low';
    tx.update(uref, { credits: c - cost, spent: (u.data().spent || 0) + cost, lastSpend: sref.id });
    tx.set(sref, { action, cost, ref, at: serverTimestamp() });
    if (action === 'unlock') tx.set(lref, { spend: sref.id, at: serverTimestamp() });
    return 'paid';
  });
}

async function needSignIn() { if (uid) return true; if (window.cncAskSignIn) window.cncAskSignIn(); return false }
async function okToUse() {
  if (!await needSignIn()) return false;
  if (!await ready) { await dialog('Credits are not available', 'We could not load your credits just now. Check your internet and try again.'); return false }
  return true;
}

// window.cncCredits: used by the tools
window.cncCredits = {
  CONFIG, guide: GUIDE,
  get balance() { return bal },
  // before running the AI: is there enough for one generation?
  async canGenerate() {
    if (!CONFIG.on) return true; if (!await okToUse()) return false;
    if (bal >= CONFIG.generate) return true;
    await dialog('Not enough credits', `Making a relief needs ${CONFIG.generate} credits. You have ${bal}.`); return false;
  },
  // after the AI has finished: take the generation price
  async payGenerate(ref) {
    if (!CONFIG.on) return true; if (!await okToUse()) return false;
    try { const r = await charge('generate', ref); if (r === 'paid') return true; await dialog('Not enough credits', `Making a relief needs ${CONFIG.generate} credits. You have ${bal}.`); return false }
    catch (e) { console.warn(e); await dialog('Could not use credits', 'Something went wrong. Check your internet and try again.'); return false }
  },
  // 3D view and every download of one relief: one unlock, paid once
  async isUnlocked(ref) {
    if (!CONFIG.on || unlocked.has(ref)) return true; if (!uid) return false;
    try { const s = await getDoc(doc(db, 'users', uid, 'unlocks', ref)); if (s.exists()) unlocked.add(ref); return s.exists() } catch (e) { return false }
  },
  async unlock(ref) {
    if (!CONFIG.on || unlocked.has(ref)) return true; if (!await okToUse()) return false;
    if (await this.isUnlocked(ref)) return true;
    if (bal < CONFIG.unlock) { await dialog('Not enough credits', `3D view and downloads for this relief need ${CONFIG.unlock} credits. You have ${bal}.`); return false }
    if (!await dialog(`Unlock this relief for ${CONFIG.unlock} credits?`, `You get the 3D view and every download of this relief: STL, OBJ and the height map PNG up to full size. Download as often as you like. You have ${bal} credits.`, `Unlock · ${CONFIG.unlock} credits`)) return false;
    try { const r = await charge('unlock', ref); if (r === 'low') { await dialog('Not enough credits', `You need ${CONFIG.unlock} credits.`); return false } unlocked.add(ref); return true }
    catch (e) { console.warn(e); await dialog('Could not use credits', 'Something went wrong. Check your internet and try again.'); return false }
  },
  // latest spends, for the My credits page
  async history(n = 20) {
    if (!uid || !await ready) return [];
    const q = query(collection(db, 'users', uid, 'spends'), orderBy('at', 'desc'), limit(n));
    return (await getDocs(q)).docs.map(d => d.data());
  }
};
document.dispatchEvent(new CustomEvent('cnc-credits-ready'));
