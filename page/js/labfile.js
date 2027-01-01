// Les mesures que des agents demandent sur leur version (docs/lab.md) : les montrer, mener cet appareil à la bonne, et le tenir « prêt à
// mesurer ». Chargé par lab.js, donc seulement si le Lab est allumé.
//
// Changer de version se fait d'ici et de nulle part ailleurs : cette page a sa propre origine, l'app et ses aperçus n'y ont aucun droit.
// Ils y ramènent un appareil prêt par l'adresse `#lab=suite` ; elle n'ouvre alors qu'une demande de la file, et tant que l'accord tient.
import { $, busy, esc, fail, go, num, toast } from './base.js';
import { proprio } from './branches.js';
import { D } from './etat.js';
import { etapeDe } from './labsession.js';
import { BRANCHE, STEPS } from './reglages.js';
import { api, post } from './reseau.js';
import { cap, hhmm, plural, titleOf } from './textes.js';

const RYTHME = 15000, SUITE = 5000, PREPARE = 2000; // ms : la file, page ouverte ; un appareil prêt qui attend ; un aperçu qui se prépare
let F = { demandes: [], pret: null, autre: false, minutes: 60 }; // ce que dit le service
let menee = '', etape = '', ennui = ''; // la demande que cet appareil va ouvrir, où en est son aperçu, et ce qui l'en a empêché
let suite = false, tour = null, veille = null, change = () => {}; // suite : cet appareil enchaîne ; change : la fenêtre du Lab se redessine

export const surChange = (f) => { change = f; };
export const enFile = () => F.demandes;
export function poserFile(x) {
  if (!x || !x.demandes) return;
  F = { demandes: x.demandes, pret: x.pret, autre: x.autre, minutes: x.minutes };
  if (menee && !F.demandes.some((d) => d.id === menee)) menee = etape = '';
  avertir();
}

// ── Ce qui attend ─────────────────────────────────────────────────────────────

const tacheDe = (nom) => D && D.branches.find((b) => b.tache && b.tache.nom === nom);
const titreTache = (nom) => { const b = tacheDe(nom); return b ? titleOf(b) : nom; };
const minutes = (d) => `${Math.max(1, Math.round(num(d.secondes) / 60))} min environ`;
const combien = (d) => (d.session ? (d.session.consignes.length ? `${plural(d.session.consignes.length, 'étape')} à suivre dans l'app` : 'usage libre de l\'app') : d.suite ? `${plural(d.etapes.length, 'scénario')}, ${minutes(d)}` : minutes(d)); // une session n'a pas de durée prévue
const version = (d) => (!d.vise ? 'la version ouverte sur l\'appareil' : d.vise.vue === 'main' ? BRANCHE : `sa version, ${d.vise.commit.slice(0, 7)}`);
const qui = (d) => (d.vise && d.vise.taches.length ? d.vise.taches.map(titreTache).join(' et ') : 'Demandée d\'un terminal');

function etatDe(d) {
  if (d.etat === 'en_cours' && d.session) return etapeDe(d);
  if (d.etat === 'en_cours') return d.passage ? `Passage ${num(d.passage)} sur ${num(d.protocole.passages)}` : 'Démarre';
  if (d.id === menee) return `Se prépare${etape ? ` : ${etape.toLowerCase()}` : ''}. Elle s'ouvrira seule`;
  return { preparation: 'Son aperçu se prépare', pret: 'Prête à s\'ouvrir', echec: 'Son aperçu n\'a pas pu se préparer' }[d.apercu] || '';
}

function carte(d, k) {
  const n = d.session ? Math.max(1, d.session.consignes.length) : d.etapes.length, faites = d.etat !== 'en_cours' ? 0 : d.session ? num(d.session.etape) : num(d.etape), occupe = F.demandes.some((x) => x.etat === 'en_cours');
  const details = [version(d), combien(d), d.avec ? `sur le même appareil que l'autre version : ${d.avec}` : '', etatDe(d)].filter(Boolean);
  return `<li class="attendue"><b>${num(d.rang)}. ${esc(qui(d))}</b><small>${esc(cap(details.join(' · ')))}</small>
    ${d.etat === 'en_cours' ? `<progress max="${n}" value="${faites + Math.min(0.9, num(d.passage) / (num(d.protocole.passages) + 1))}" aria-label="Avancement"></progress>` : ''}
    <div class="actions">${occupe || d.id === menee ? '' : `<button class="btn${k ? ' sec' : ''}" data-lab="viser" data-id="${esc(d.id)}">Ouvrir</button>`}<button class="btn sec" data-lab="retirer" data-id="${esc(d.id)}">${d.etat !== 'en_cours' ? 'Retirer' : d.session ? 'Terminer' : 'Arrêter'}</button></div></li>`;
}

// `sauf` : la demande que la fenêtre montre déjà à sa façon.
export function fileHtml(sauf) {
  const l = F.demandes.filter((d) => d.id !== sauf), pret = F.pret
    ? `<div class="pret"><p><b>Cet appareil est prêt à mesurer jusqu'à ${hhmm(F.pret)}.</b> Laisse cette page ou l'app à l'écran : les demandes s'y enchaînent.</p><button class="btn sec" data-lab="fini">Arrêter</button></div>`
    : `<div class="pret"><p>Pendant ${num(F.minutes)} min, les demandes s'enchaînent sur cet appareil sans autre toucher, tant que l'app reste à l'écran.${F.autre ? ' Un autre appareil est prêt en ce moment : celui-ci le remplacerait.' : ''}</p><button class="btn sec" data-lab="pret">Cet appareil est prêt à mesurer</button></div>`;
  const dite = ennui ? `<p class="prudence"><b>Pas ouverte</b> : ${esc(ennui)}.</p>` : '';
  if (!l.length && !F.pret) return `${dite}<details class="repli" id="lab-agents"><summary><span>Mesurer pour les agents</span></summary>${pret}</details>`; // rien n'attend : elle ne prend pas de place
  return `${dite}${l.length ? `<section class="bloc"><h4>Demandé par les agents</h4><ul class="attendues">${l.map(carte).join('')}</ul></section>` : ''}${pret}`;
}

// Hors de la fenêtre : une ligne en tête de page, comme ce qui attend le propriétaire.
function avertir() {
  const place = $('#lab-avis');
  if (!place) return;
  const l = F.demandes.filter((d) => d.vise && d.etat === 'attend'), [d] = l;
  const h = !d || !proprio() || F.pret ? '' : `<div class="card attendue-avis"><button class="grow" data-lab="accueil"><b>${d.session ? 'Session' : 'Mesure'} demandée : ${esc(qui(d))}</b><small>${esc([version(d), d.session ? combien(d) : minutes(d), d.id === menee ? etatDe(d) : '', l.length > 1 ? `${plural(l.length - 1, 'autre')} en attente` : ''].filter(Boolean).join(' · '))}</small></button>
    ${d.id === menee ? '' : `<button class="btn sm" data-lab="viser" data-id="${esc(d.id)}">Ouvrir</button>`}</div>`;
  if (h !== avertir.html) place.innerHTML = avertir.html = h;
}

async function relireFile() {
  const r = await api('lab/demandes').catch(() => null);
  if (r && r.ok) { poserFile(r.body); change(); }
  return !!(r && r.ok);
}

// ── Mener cet appareil à une version ──────────────────────────────────────────

const pause = (ms) => new Promise((f) => { setTimeout(f, ms); });

// Vrai si l'app s'ouvre. Son aperçu se prépare s'il le faut, comme pour « Voir » ; `menee` change si l'on en veut une autre entre-temps.
async function mener(id) {
  menee = id;
  etape = ennui = '';
  while (menee === id) {
    const r = await post('lab/ouvrir', { id }).catch(() => null);
    if (menee !== id) return false;
    if (r && r.status === 200) { menee = ''; go(r.body.ouvrir); return true; } // revenue par « Précédent », la page propose encore
    if (!r || !r.ok) {
      menee = '';
      ennui = (r && r.body.erreur) || 'service injoignable';
      break;
    }
    etape = (STEPS.find(([nom]) => nom === r.body.etape) || ['', ''])[1];
    avertir();
    change();
    await pause(PREPARE);
  }
  avertir();
  change();
  return false;
}

export async function viser(btn) {
  if (!(await mener(btn.dataset.id)) && ennui) fail(`Pas ouverte : ${ennui}`);
}

export async function retirer(btn) {
  const { id } = btn.dataset, r = await busy(btn, 'Un instant', () => post('lab/arreter', { id }).catch(() => null));
  if (menee === id) menee = '';
  if (!r || !r.ok) toast((r && r.body.erreur) || 'Service injoignable');
  await relireFile();
}

// ── L'appareil prêt ───────────────────────────────────────────────────────────

export async function pret(btn) {
  const r = await busy(btn, 'Un instant', () => post('lab/pret').catch(() => null));
  if (!r || !r.ok) return fail(`Pas pris en compte : ${(r && r.body.erreur) || 'service injoignable'}`);
  return enchainer();
}

export async function fini(btn) {
  suite = false;
  menee = '';
  eveiller(false);
  await busy(btn, 'Un instant', () => post('lab/pret', { arreter: true }).catch(() => null));
  await relireFile();
}

async function eveiller(oui) { // éteint, l'appareil ne mesurerait plus
  if (!oui) { if (veille) veille.release().catch(() => {}); veille = null; }
  else if ((!veille || veille.released) && window.navigator.wakeLock) veille = await window.navigator.wakeLock.request('screen').catch(() => null);
}

// Un appareil prêt passe d'une demande à l'autre : la première qui attend s'ouvre, l'app y mesure, puis ramène ici s'il en reste ailleurs.
export async function enchainer() {
  suite = true;
  clearTimeout(tour);
  if (!document.hidden && (await relireFile())) {
    if (!F.pret) { suite = false; eveiller(false); return; }
    eveiller(true);
    const d = F.demandes.some((x) => x.etat === 'en_cours') ? null : F.demandes.find((x) => x.etat === 'attend' && !x.session); // une session veut quelqu'un devant l'app
    if (d && !menee && (await mener(d.id))) return;
  }
  if (suite) tour = setTimeout(enchainer, SUITE);
}

// ── Dans la page ──────────────────────────────────────────────────────────────

async function battre() {
  if (!document.hidden && proprio() && !suite) await relireFile();
  setTimeout(battre, RYTHME);
}

export function installer() {
  $('#avis').insertAdjacentHTML('afterend', '<div id="lab-avis" role="status"></div>');
  battre();
}
document.addEventListener('visibilitychange', () => { if (!document.hidden) (suite ? enchainer : relireFile)(); });
