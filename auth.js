// CNC Edist sign-in: Google accounts only (Firebase Authentication).
// Pages that set <html data-gate> stay hidden behind a sign-in screen until the visitor signs in.
import { initializeApp } from 'https://www.gstatic.com/firebasejs/10.12.2/firebase-app.js';
import { getAuth, onAuthStateChanged, GoogleAuthProvider, signInWithPopup, signInWithRedirect, getRedirectResult, signOut } from 'https://www.gstatic.com/firebasejs/10.12.2/firebase-auth.js';

const app = initializeApp({
  apiKey: 'AIzaSyB6x3haOBokaYYZ4ndQWxHZAyfWFPXPAvM',
  authDomain: 'cncedist.firebaseapp.com',
  projectId: 'cncedist',
  storageBucket: 'cncedist.firebasestorage.app',
  messagingSenderId: '1084603141613',
  appId: '1:1084603141613:web:b7be55f2cbc34e0fc9ebe4'
});
const auth = getAuth(app);
export { app, auth };
const provider = new GoogleAuthProvider();
provider.setCustomParameters({ prompt: 'select_account' });
const ROOT = new URL('.', import.meta.url).href;
const html = document.documentElement, gated = html.hasAttribute('data-gate');

const css = `
#cnc-gate{position:fixed;inset:0;z-index:99;display:grid;place-items:center;padding:16px;background:radial-gradient(circle at 50% 45%,#fff6ee 0,#fde4d3 55%,#f9caa9 100%);font-family:Inter,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
#cnc-gate .box{background:#fff;color:#221818;border-radius:28px;padding:34px 28px 26px;width:min(420px,100%);text-align:center;box-shadow:0 30px 60px rgba(150,70,50,.28)}
#cnc-gate .lg{display:flex;align-items:center;justify-content:center;gap:7px;font-weight:900;font-size:22px;letter-spacing:-.02em;text-transform:uppercase;line-height:1;margin-bottom:16px}
#cnc-gate .lg b{background:#e22428;color:#fff;border-radius:8px;padding:5px 8px 4px}#cnc-gate .lg svg{display:none}
#cnc-gate h2{display:block;text-align:center;font-size:24px;font-weight:900;letter-spacing:-.02em;margin:0 0 6px;line-height:1.2}
#cnc-gate p{color:#70605e;font-size:14.5px;margin:0 0 22px}
#cnc-gate button{display:flex;align-items:center;justify-content:center;gap:10px;width:100%;font:inherit;font-weight:600;font-size:15.5px;color:#222;background:#fff;border:2px solid #221818;border-radius:999px;padding:12px;cursor:pointer}
#cnc-gate button:hover{border-color:#e22428}
#cnc-gate button[disabled]{opacity:.6;cursor:default}
#cnc-gate small{display:block;color:#8a7671;font-size:12.5px;margin-top:16px}
#cnc-gate small a{color:#e22428}
#cnc-gate .err{color:#c0321a;font-size:13.5px;margin-top:12px;min-height:1em}
.cnc-user{display:inline-flex;align-items:center;gap:8px;font-size:13.5px;font-weight:600;color:#221818;margin-left:8px}
.cnc-user img{width:28px;height:28px;border-radius:50%}
.cnc-user button{font:inherit;font-size:12.5px;color:#e22428;background:#fff0e5;border:0;border-radius:999px;padding:5px 10px;cursor:pointer}`;
const st = document.createElement('style'); st.textContent = css; document.head.append(st);
const G = '<svg width="20" height="20" viewBox="0 0 48 48"><path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3 0 5.8 1.1 7.9 3l5.7-5.7C34.1 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.4-.4-3.5z"/><path fill="#FF3D00" d="M6.3 14.7l6.6 4.8C14.7 15.1 19 12 24 12c3 0 5.8 1.1 7.9 3l5.7-5.7C34.1 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z"/><path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-8l-6.5 5C9.5 39.6 16.2 44 24 44z"/><path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z"/></svg>';

let gate = null;
function showGate() {
  if (gate) return;
  gate = document.createElement('div'); gate.id = 'cnc-gate';
  gate.innerHTML = `<div class="box"><div class="lg"><svg viewBox="0 0 32 32" aria-hidden="true"><path d="M5 27L14 5" stroke="#ef4444" stroke-width="4.2" stroke-linecap="round"/><path d="M12 27L21 5" stroke="#2563eb" stroke-width="4.2" stroke-linecap="round"/><path d="M19 27L28 5" stroke="#f5b301" stroke-width="4.2" stroke-linecap="round"/></svg><span>CNC <b>Edist</b></span></div><h2>${gated ? 'Sign in to continue' : 'Sign in to download'}</h2>
  <p>${gated ? 'Free designs and tools are for signed-in members.' : 'Browsing is open to everyone. Downloads are free for signed-in members.'} One tap with your Google account.</p>
  <button id="cnc-gbtn">${G}Continue with Google</button><div class="err" id="cnc-err"></div>
  ${gated ? '' : '<small><a href="#" id="cnc-later">Not now</a></small>'}<small>Only Google (Gmail) accounts are accepted. We keep your name and email to run your account. <a href="${ROOT}privacy.html">Privacy</a> · <a href="${ROOT}">Home</a></small></div>`;
  document.body.append(gate);
  gate.querySelector('#cnc-gbtn').onclick = () => signIn();
  const later = gate.querySelector('#cnc-later'); if (later) later.onclick = e => { e.preventDefault(); hideGate() };
}
window.cncAskSignIn = showGate;
function hideGate() { if (gate) { gate.remove(); gate = null } }

export async function signIn() {
  const btn = document.getElementById('cnc-gbtn'), err = document.getElementById('cnc-err');
  if (btn) btn.disabled = true; if (err) err.textContent = '';
  try { await signInWithPopup(auth, provider); return true }
  catch (e) {
    if (['auth/popup-blocked', 'auth/operation-not-supported-in-this-environment'].includes(e.code)) { await signInWithRedirect(auth, provider); return false }
    if (!['auth/popup-closed-by-user', 'auth/cancelled-popup-request'].includes(e.code) && err) err.textContent = 'Could not sign in. Please try again.';
    return false;
  } finally { if (btn) btn.disabled = false }
}
window.cncSignIn = signIn;
window.cncSignOut = () => signOut(auth);
getRedirectResult(auth).catch(() => {});
// credits: 200 free on first sign-in, balance, spending (see credits.js and firestore.rules)
import('./credits.js?v=202612292330').then(m => m.start(app, auth)).catch(e => console.warn('credits', e));

if (gated && document.body) showGate(); else if (gated) addEventListener('DOMContentLoaded', showGate);

onAuthStateChanged(auth, user => {
  window.cncUser = user || null;
  if (user) { html.setAttribute('data-authed', ''); hideGate() }
  else { html.removeAttribute('data-authed'); if (gated) showGate() }
  // tools pages: a small user chip in the orange header
  const nav = document.querySelector('.top .wrap');
  let chip = document.querySelector('.cnc-user');
  if (nav && user && !chip) { chip = document.createElement('span'); chip.className = 'cnc-user'; nav.append(chip) }
  if (chip) { chip.replaceChildren(); if (user) { if (user.photoURL) { const im = document.createElement('img'); im.src = user.photoURL; im.alt = ''; im.referrerPolicy = 'no-referrer'; chip.append(im) } const b = document.createElement('button'); b.type = 'button'; b.textContent = 'Sign out'; b.onclick = () => signOut(auth); chip.append(b) } }
  document.dispatchEvent(new CustomEvent('cnc-auth', { detail: user || null }));
});
