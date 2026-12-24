// Le service : demander, relire au bon rythme, dire quand il ne répond pas.
import { checkPending, renderApercu } from './apercu.js';
import { $, esc } from './base.js';
import { apercus, enPreparation, plusieurs } from './branches.js';
import { render, renderAgents } from './cartes.js';
import { AP, asked, askedMin, D, poserAP, poserAsked, poserD } from './etat.js';
import { closeSheet } from './fiche.js';
import { loger } from './grille.js';
import { renderLivraison } from './livraison.js';
import { refreshTraitements } from './machine.js';
import { renderMenu } from './menu.js';
import { enInstallation } from './outil.js';
import { ACCES, APP, cle, vers } from './reglages.js';

let loading = false;
let timer = null, lues = 0; // lues : la dernière réponse entière
export let lastSeen = Number(localStorage.getItem(cle('versions-vu'))) || 0;

export async function api(path, opts) {
  const r = await fetch(vers('/__versions/' + path), { cache: 'no-store', credentials: 'same-origin', ...opts });
  let body = null;
  try { body = await r.json(); } catch { /* vide */ }
  return { status: r.status, ok: r.ok, body: body || {} };
}
export const post = (path, data, opts) => api(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data || {}), ...opts });

async function refreshData() {
  if (loading) return;
  loading = true;
  $('#refresh').classList.add('spin');
  const n = poserAsked(asked + 1);
  try {
    const r = await api('donnees');
    if (!r.ok) return coupure() || showState(r.status);
    poserD(r.body);
    lues = Date.now();
    if (n >= askedMin) poserAP(D.apercu || { etat: 'aucun' });
    if (!lastSeen && D.commits.length) { lastSeen = D.commits[0].t; localStorage.setItem(cle('versions-vu'), String(lastSeen)); }
    $('#state').innerHTML = '';
    $('#content').hidden = false;
    $('#new-task').hidden = false;
    $('#reglages').hidden = !(D.moi && D.moi.proprietaire);
    loger();
    render();
    renderMenu();
    renderLivraison();
    checkPending();
  } catch {
    coupure() || showState(0);
  } finally {
    loading = false;
    $('#refresh').classList.remove('spin');
  }
}

// L'installation redémarre le service : son silence est attendu, la page reste ce qu'elle est. Pas plus de 90 s.
const coupure = () => enInstallation() && Date.now() - lues < 90000;

async function refreshEtat() {
  const n = poserAsked(asked + 1);
  const r = await api('etat').catch(() => null);
  if (r && (r.status === 401 || r.status === 403)) { poserAP({ etat: 'aucun' }); return showState(r.status); }
  if (!r || !r.ok || n < askedMin) return;
  const etats = () => JSON.stringify([apercus().map((x) => [x.sha, x.etat]), AP && AP.construits]), avant = etats();
  poserAP(r.body);
  if (plusieurs() && D && etats() !== avant) render(); // chaque « Voir » dit où en est sa version
  else renderApercu();
  checkPending();
}

export function schedule(ms) {
  clearTimeout(timer);
  timer = setTimeout(tick, ms);
}

export async function tick() {
  if (document.hidden) return schedule(30000);
  if (enPreparation()) {
    await refreshEtat();
    if (!enPreparation()) refreshData();
    return schedule(enPreparation() ? 2000 : 30000);
  }
  await refreshData();
  // Données de plus d'une minute (le service les recalcule en arrière-plan) : redemandées tout de suite.
  const stale = D && Date.now() / 1000 - D.genere > 60;
  schedule(enPreparation() ? 2000 : enInstallation() ? 3000 : stale ? 4000 : 30000);
}

function markSeen() {
  if (D && D.commits.length) localStorage.setItem(cle('versions-vu'), String(D.commits[0].t));
}

document.addEventListener('visibilitychange', () => { if (document.hidden) markSeen(); else { schedule(50); refreshTraitements(); } });
window.addEventListener('pagehide', markSeen);
window.addEventListener('pageshow', (e) => { if (e.persisted) schedule(50); }); // revenu par « Précédent » (connexion faite ailleurs) : relire
$('#refresh').addEventListener('click', () => { schedule(0); refreshTraitements(); });

// Qui n'entre pas : où se connecter dépend de l'installation (ACCES). « proprietaire » : la page a sa propre porte, sur SON
// origine ; « delegue » : celle du projet si elle est réglée, sinon un mot seulement. Une adresse qui n'en est pas une ne fait
// pas de lien.
function porte() {
  const ou = ACCES.mode === 'proprietaire' ? '/__vue/connexion' : ACCES.mode === 'delegue' && /^(https?:\/\/|\/(?!\/))/.test(ACCES.connexion || '') ? ACCES.connexion : '';
  return ou ? `<a class="btn" href="${esc(ou)}">Se connecter</a>` : '<p class="empty">Connecte-toi au projet, puis reviens ici.</p>';
}
const versMain = (cls = '') => (APP ? `<a class="btn ${cls}" href="${esc(APP)}/__vue/main">Ouvrir main</a>` : ''); // sans app servie : rien à ouvrir

export function showState(status) {
  if (status === 401 || status === 403) { closeSheet(); renderMenu(false); }
  $('#content').hidden = true;
  $('#new-task').hidden = $('#reglages').hidden = true;
  loger();
  renderAgents();
  $('#avant').hidden = status === 401 || status === 403;
  const retry = `<button class="btn" data-act="recharger">Réessayer</button> ${versMain('sec')}`;
  const s = { 401: ['Session expirée', porte()], 403: ['Accès réservé au propriétaire', versMain()], 410: ['Ce projet a maintenant sa propre adresse', '<button class="btn" data-act="neuve">Y aller</button>'], 503: [ACCES.mode === 'delegue' ? 'API injoignable' : 'Service indisponible', retry] }[status] || ['Page indisponible', retry];
  $('#state').innerHTML = `<div class="state"><h1>${s[0]}</h1>${s[1]}</div>`;
}
