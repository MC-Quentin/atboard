// Le service : demander, relire au bon rythme, dire quand il ne répond pas.
import { suivreAdresse } from './adresse.js';
import { checkPending, renderApercu } from './apercu.js';
import { renderAgents } from './bandeau.js';
import { $, esc } from './base.js';
import { apercus, enPreparation, plusieurs } from './branches.js';
import { render } from './cartes.js';
import { AP, asked, askedMin, D, poserAP, poserAsked, poserAskedMin, poserD } from './etat.js';
import { closeSheet } from './fiche.js';
import { loger } from './grille.js';
import { refreshTraitements } from './machine.js';
import { enInstallation } from './outil.js';
import { ACCES, APP, BRANCHE, cle, vers } from './reglages.js';
import { tenirVeille } from './veille.js';
import { renderVues } from './vues.js';

let loading = false;
let timer = null, guet = null, lues = 0; // timer : les données ; guet : l'aperçu qui se prépare ; lues : la dernière réponse entière
export let lastSeen = Number(localStorage.getItem(cle('versions-vu'))) || 0;

export async function api(path, opts) {
  const r = await fetch(vers('/__versions/' + path), { cache: 'no-store', credentials: 'same-origin', ...opts });
  let body = null;
  try { body = await r.json(); } catch { /* vide */ }
  return { status: r.status, ok: r.ok, body: body || {} };
}
let geste = 0; // le dernier : le service répond d'abord ce qu'il avait calculé avant lui, et recalcule
export const post = (path, data, opts) => (geste = Date.now()) && api(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data || {}), ...opts });

// Deux réponses se croisent : seule la plus récemment demandée dit où en est l'aperçu.
const retenirAP = (n, x) => { if (n < askedMin) return false; poserAskedMin(n); poserAP(x); return true; };

async function refreshData() {
  loading = true;
  $('#refresh').classList.add('spin');
  const n = poserAsked(asked + 1);
  try {
    const r = await api('donnees');
    if (!r.ok) return coupure() || showState(r.status);
    poserD(r.body);
    tenirVeille();
    lues = Date.now();
    retenirAP(n, D.apercu || { etat: 'aucun' });
    if (!lastSeen && D.commits.length) { lastSeen = D.commits[0].t; localStorage.setItem(cle('versions-vu'), String(lastSeen)); }
    $('#state').innerHTML = '';
    $('#content').hidden = false;
    $('#new-task').hidden = !(D.moi && D.moi.proprietaire);
    $('#reglages').hidden = $('#conso').hidden = !(D.moi && D.moi.proprietaire);
    loger();
    render();
    checkPending();
    suivreAdresse();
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
  if (!r || !r.ok) return;
  const etats = () => JSON.stringify([apercus().map((x) => [x.sha, x.etat]), AP && AP.construits]), avant = etats();
  if (!retenirAP(n, r.body)) return;
  if (plusieurs() && D && etats() !== avant) render(); // chaque « Voir » dit où en est sa version
  else renderApercu();
  checkPending();
}

export function schedule(ms) {
  clearTimeout(timer);
  timer = setTimeout(tick, ms);
  guetter();
}

// L'aperçu qui se prépare se relit toutes les 2 s, à côté : les PR, la CI et les agents gardent leur rythme. Prêt, ou manqué : tout se relit.
function guetter() {
  if (guet || !enPreparation()) return;
  guet = setTimeout(async () => {
    if (!document.hidden) await refreshEtat();
    guet = null;
    if (enPreparation()) guetter(); else schedule(0);
  }, 2000);
}

export async function tick() {
  if (document.hidden) return schedule(30000);
  if (loading) return schedule(1000);
  const mien = timer;
  await refreshData();
  if (timer !== mien) return; // un geste a demandé une relecture pendant celle-ci : la sienne tient
  // Redemandées vite : des données de plus d'une minute (le service les recalcule en arrière-plan) ou d'avant le dernier geste, et des PR
  // dont GitHub calcule encore si elles se fusionnent.
  const vite = D && (D.a_relire || Date.now() / 1000 - D.genere > 60 || geste / 1000 > D.genere && Date.now() - geste < 60000);
  schedule(enInstallation() ? 3000 : vite ? 4000 : 30000);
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
const versMain = (cls = '') => (APP ? `<a class="btn ${cls}" href="${esc(APP)}/__vue/main">Ouvrir ${BRANCHE}</a>` : ''); // sans app servie : rien à ouvrir

export function showState(status) {
  if (status === 401 || status === 403) closeSheet();
  $('#content').hidden = true;
  $('#new-task').hidden = true;
  loger();
  renderVues();
  renderAgents();
  $('#avant').hidden = status === 401 || status === 403;
  const retry = `<button class="btn" data-act="recharger">Réessayer</button> ${versMain('sec')}`;
  const s = { 401: ['Session expirée', porte()], 403: ['Accès réservé au propriétaire', versMain()], 503: [ACCES.mode === 'delegue' ? 'API injoignable' : 'Service indisponible', retry] }[status] || ['Page indisponible', retry];
  $('#state').innerHTML = `<div class="state"><h1>${s[0]}</h1>${s[1]}</div>`;
}
