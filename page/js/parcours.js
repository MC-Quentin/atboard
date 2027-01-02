// Le chemin parcouru dans la page : une étape de l'historique du navigateur par vue et par fenêtre. « Retour », son bouton ou son geste,
// ramène à l'étape d'avant, à la hauteur où on l'avait laissée.
//
// Ouvrir une fenêtre : `aller(montrer, adresse)`. `montrer` la dessine, et la redessine au retour, avec ce qui est vrai à ce moment-là ; il
// rend `false` s'il n'y a plus rien à montrer, et l'étape se saute. L'adresse (adresse.js) est celle qui se partage ; sans elle, celle de la vue.
import { relireAdresse } from './adresse.js';
import { $ } from './base.js';
import { baisser } from './fiche.js';
import { montrerVue, vue } from './vues.js';

const etapes = []; // par rang : { vue, hauts, fond, montrer, fermer, adresse, haut, plis, attend }
let ici = 0; // le rang de l'étape à l'écran
let enRoute = null, montree = false; // l'étape qui se dessine : ce qui s'ouvre pendant ce temps prend sa place ; sa fenêtre s'est montrée
export const seMontre = () => { montree = true; };
let sortie = 0, enVol = false, suite = null; // une fenêtre fermée : le navigateur va revenir à sa vue ; il y va ; ce qui s'est ouvert entre-temps

const adresseDe = (nom) => (nom === 'accueil' ? '' : `#${nom}`);
const inscrire = (geste) => {
  const x = etapes[ici];
  const adresse = typeof x.adresse === 'function' ? x.adresse() : x.adresse; // une tâche prend son nom après s'être ouverte
  history[geste]({ rang: ici, vue: x.vue, fond: x.fond, fenetre: !!x.montrer || !!x.attend }, '', location.pathname + location.search + (adresse || adresseDe(x.vue)));
};

// ── Où l'on en était ──────────────────────────────────────────────────────────

const defilants = () => document.querySelectorAll('#grille .boite, #grille .defile'); // sur un ordinateur, une longue liste défile dans sa case
const hauteurs = () => [window.scrollY, ...[...defilants()].map((x) => x.scrollTop)];
function remonter([page = 0, ...cases]) {
  window.scrollTo({ top: page, behavior: 'instant' });
  defilants().forEach((x, i) => { x.scrollTop = cases[i] || 0; });
}

const plis = () => [...$('#sheet-body').querySelectorAll('details')].map((d) => [d, d.firstElementChild ? d.firstElementChild.textContent : '']);
function noter() {
  const x = etapes[ici];
  if (!x.montrer) x.hauts = hauteurs(); // sous une fenêtre, la page n'a pas bougé
  else if (!$('#sheet-root').hidden) Object.assign(x, { haut: $('#sheet-body').scrollTop, plis: plis().map(([d, dit]) => [dit, d.open]) });
}
function reposer(x) {
  plis().forEach(([d, dit], i) => { const [avant, ouvert] = (x.plis || [])[i] || []; if (avant === dit) d.open = ouvert; });
  $('#sheet-body').scrollTop = x.haut || 0;
}

// Le bouton « Retour » de la fenêtre : seulement si une autre la précède ; sinon, la fermer y suffit.
function direRetour() {
  const b = $('#sheet-retour'), cache = ici - etapes[ici].fond < 2;
  if (cache && document.activeElement === b) $('.sheet').focus({ preventScroll: true });
  b.hidden = cache;
}

// ── Aller ─────────────────────────────────────────────────────────────────────

function poser(x) { // une étape de plus ; ou celle d'ici, si elle attendait sa fenêtre
  const avant = etapes[ici], neuve = !avant.attend;
  if (enVol) { suite = x; return; }
  if (neuve) { etapes.length = ici + 1; ici += 1; }
  etapes[ici] = x;
  x.fond = !x.montrer ? ici : avant.montrer || avant.attend ? avant.fond : ici - 1;
  inscrire(neuve ? 'pushState' : 'replaceState');
}

function dessiner(x) { // `false` : rien ne s'est ouvert
  enRoute = x;
  montree = false;
  try { const r = x.montrer(); return montree || x.fermer ? r : false; } finally { enRoute = null; }
}

// `fermer` : ce qui s'ouvre par-dessus la fenêtre (une image en plein écran) se ferme ainsi, et la fenêtre dessous reste telle quelle.
export function aller(montrer, adresse = '', fermer = null) {
  if (enRoute) { Object.assign(enRoute, { montrer, adresse }); return montrer(); }
  noter();
  clearTimeout(sortie);
  const x = { vue, hauts: etapes[ici].hauts, montrer, adresse, fermer }, r = dessiner(x);
  if (r === false) return r;
  poser(x);
  direRetour();
  return r;
}

export function remplacer(montrer, adresse = '') { // la même étape, autrement : un autre volet, une autre branche
  if (enRoute || !etapes[ici].montrer) return aller(montrer, adresse);
  const x = etapes[ici], avant = [x.montrer, x.adresse], r = dessiner(Object.assign(x, { montrer, adresse }));
  if (r === false) [x.montrer, x.adresse] = avant; else inscrire('replaceState');
  return r;
}

export function refaire(haut = 0) { // ce qui est à l'écran, avec ce qui est vrai maintenant
  const x = etapes[ici];
  if (!x.montrer) return undefined;
  x.haut = haut;
  return suivre(x, dessiner(x));
}
export const garderPlace = () => refaire($('#sheet-body').scrollTop);
export const retour = () => history.back();

export function allerVue(nom) {
  if (nom === vue || nom === 'travaux' && vue === 'accueil') { baisser(); return refermee(); }
  noter();
  clearTimeout(sortie);
  baisser();
  montrerVue(nom);
  remonter([]);
  return poser({ vue: nom, hauts: [] });
}

// La fenêtre s'est fermée sans « Retour » (sa croix, Échap, un geste abouti) : le navigateur revient à la vue d'en dessous. Un instant après :
// ce qui la ferme pour en ouvrir une autre garde le chemin.
export function refermee() {
  const x = etapes[ici];
  if (enRoute || enVol || !x || x.fond >= ici) return;
  clearTimeout(sortie);
  sortie = setTimeout(() => { enVol = true; history.go(etapes[ici].fond - ici); }, 0);
}
export const dessusFerme = () => { if (etapes[ici].fermer) history.back(); }; // fermée d'elle-même, l'image rend la main à ce qu'elle couvrait

// ── Revenir ───────────────────────────────────────────────────────────────────

function suivre(x, r) { // ce qui se lit du service arrive après : la hauteur se rend à ce moment-là
  reposer(x);
  if (r && r.then) r.then(() => { if (etapes[ici] === x) reposer(x); });
  return r;
}

function remettre(x, sens) {
  const fenetre = x.montrer || x.attend;
  if (!fenetre || x.vue !== vue) baisser(); // avant de changer de vue : fermer rend à la page la hauteur d'alors
  if (x.vue !== vue) { montrerVue(x.vue); remonter(x.hauts || []); }
  if (!fenetre) return direRetour();
  const r = x.attend ? relireAdresse() : dessiner(x);
  if (r === false) return history.go(sens > 0 && ici === etapes.length - 1 ? -1 : sens); // plus rien ici : à la suivante
  if (x.attend) return r;
  inscrire('replaceState');
  direRetour();
  return suivre(x, r);
}

window.addEventListener('popstate', (e) => {
  const s = e.state;
  if (!s || s.rang === undefined) return undefined; // une adresse d'ailleurs : `hashchange` la lit (adresse.js)
  const avant = etapes[ici], pas = s.rang - ici;
  if (!enVol) noter();
  enVol = false;
  ici = s.rang;
  etapes[ici] ||= { vue: s.vue, fond: s.fond, attend: s.fenetre }; // d'avant un rechargement : son adresse dit ce qu'elle montrait
  if (suite) { const x = suite; suite = null; poser(x); return direRetour(); }
  if (avant && avant.fermer) { avant.fermer(); if (pas === -1) return direRetour(); }
  return remettre(etapes[ici], pas < 0 ? -1 : 1);
});

// ── Arriver ───────────────────────────────────────────────────────────────────

// La page s'ouvre, ou se recharge là où elle en était. `vu` : ce que demande l'adresse, { vue } ou { fenetre } ; la fenêtre attend les données.
export function commencer(vu = {}) {
  const s = history.state || {}, attend = !!(vu.fenetre && s.fenetre);
  history.scrollRestoration = 'manual';
  ici = s.rang || 0;
  etapes[ici] = { vue: vu.vue || s.vue || 'accueil', hauts: s.hauts || [], fond: attend ? s.fond : ici, attend, adresse: attend || !vu.fenetre && !vu.vue && !vu.texte ? location.hash : '' };
  montrerVue(etapes[ici].vue);
  inscrire('replaceState');
}

// Un lien touché, une adresse tapée, la page déjà ouverte : le navigateur a ajouté l'étape lui-même.
export function adopter(vu) {
  const avant = etapes[ici];
  noter();
  etapes.length = ici + 1;
  ici += 1;
  etapes[ici] = { vue: vu.vue || avant.vue, hauts: vu.vue ? [] : avant.hauts, fond: vu.fenetre && avant.montrer ? avant.fond : vu.fenetre ? ici - 1 : ici, attend: !!vu.fenetre, adresse: vu.vue || vu.fenetre ? '' : location.hash };
  inscrire('replaceState');
  if (vu.fenetre) return;
  baisser();
  if (etapes[ici].vue !== vue) { montrerVue(etapes[ici].vue); remonter([]); }
}

let arrivee = false;
export function arriver() { // les données sont là pour la première fois : la page rechargée retrouve sa hauteur
  if (arrivee) return;
  arrivee = true;
  remonter(etapes[ici].hauts || []);
}
window.addEventListener('pagehide', () => { if (arrivee) { noter(); history.replaceState({ ...history.state, hauts: etapes[ici].hauts }, ''); } });
