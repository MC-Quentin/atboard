// La grille de la page : ses widgets, la vue où chacun se trouve, sa taille et sa place sur cet écran, et les ranger soi-même.
//
// Ajouter un widget : sa <section class="widget"> dans index.html et sa ligne dans WIDGETS. Il écrit dans son `.corps` ; vide, sa
// case disparaît. Il s'adapte à la largeur de SA case (`@container widget`), jamais à celle de l'écran.
import { $, esc, toast } from './base.js';
import { cle } from './reglages.js';

// Une taille est un nombre de colonnes. La hauteur suit le contenu, arrondie aux lignes de la grille.
const TAILLES = { g: [4, 'G', 'Grand'], x: [8, 'XL', 'Très grand'], t: [12, 'XXL', 'Toute la largeur'] };
const ECRANS = { telephone: 4, tablette: 8, ordinateur: 12 }; // leurs colonnes, par blocs de quatre
const BLOC = 4;

// Dans l'ordre d'origine : son nom, les tailles où il se lit, celle qu'il prend d'abord sur chacun des trois écrans, et sa vue (vues.js).
const WIDGETS = {
  accueil: ['Livraison', 'gxt', 'gxt', 'travaux'],
  apercu: ['Aperçu', 'gxt', 'gxt', 'travaux'],
  encours: ['En cours', 'gxt', 'gxt', 'travaux'],
  portes: ['Projet', 'gxt', 'gxt', 'projet'], // l'explorateur et la mémoire : js/vues.js
  main: ['main', 'gxt', 'gxt', 'versions'],
  historique: ['Historique', 'gxt', 'gxt', 'versions'], // avec l'arbre à sa gauche
  bandeau: ['Visualisations', 'gxt', 'gxt', 'plus'], // les comptes, la machine, leurs graphiques : js/bandeau.js
  menu: ['Outils', 'gxt', 'gxx', 'plus'],
  outil: ['Atboard', 'gxt', 'gxg', 'plus']
};
const LONG = 'historique'; // une liste sans fin, qui défile dans sa case quand l'écran est grand
const LIGNE = 36, ECART = 12, MINI = 8, BANDE = 2; // celles de grille.css, en pixels ; sous MINI lignes, une liste ne se lit plus ; ce que prend la bande
const MARGE = 20; // sous la dernière case, quand la page tient dans l'écran

const ecran = () => (window.innerWidth >= 1024 ? 'ordinateur' : window.innerWidth >= 640 ? 'tablette' : 'telephone');
const caseDe = (id) => $(`[data-widget="${id}"]`);
const montree = (w) => !!$('.corps', w).firstChild;
let vue = 'travaux';
const dedans = (id) => WIDGETS[id][3] === vue;
export const habitees = () => new Set(Object.keys(WIDGETS).filter((id) => montree(caseDe(id))).map((id) => WIDGETS[id][3])); // les vues qui ont quelque chose à montrer
export const emplacement = () => Math.floor((($('#grille').clientWidth + ECART) * BLOC) / ECRANS[ici]) - ECART; // la largeur d'un bloc, en pixels
const taillesDe = (id, e) => [...WIDGETS[id][1]].filter((t) => TAILLES[t][0] <= ECRANS[e]); // celles qui tiennent sur cet écran

// ── Le rangement : [[widget, taille], …] dans l'ordre, un par écran, gardé dans ce navigateur ─────────────────────────────────
const GARDE = cle('rangement'); // `widgets`, d'avant les vues, mêlait tout dans une seule page : il ne se lit plus
const gardes = () => { try { return JSON.parse(localStorage.getItem(GARDE)) || {}; } catch { return {}; } };

function planDe(e) {
  const plan = [], lu = gardes()[e], noms = Object.keys(WIDGETS);
  for (const x of Array.isArray(lu) ? lu : []) { // un widget retiré depuis, une taille qu'il n'a plus : écartés
    if (Array.isArray(x) && Object.hasOwn(WIDGETS, x[0]) && taillesDe(x[0], e).includes(x[1]) && !plan.some(([id]) => id === x[0])) plan.push([x[0], x[1]]);
  }
  noms.forEach((id, i) => { // un widget plus récent que ce rangement : après celui qui le précède d'origine
    if (!plan.some((x) => x[0] === id)) plan.splice(i ? plan.findIndex((x) => x[0] === noms[i - 1]) + 1 : 0, 0, [id, WIDGETS[id][2][Object.keys(ECRANS).indexOf(e)]]);
  });
  return plan;
}

let ici = ecran(), plan = planDe(ici);

function garder() {
  localStorage.setItem(GARDE, JSON.stringify({ ...gardes(), [ici]: plan }));
}

function poser() { // l'ordre du document est celui qu'on voit : le clavier et un lecteur d'écran le suivent
  if ($('#content').hidden) return; // `loger` s'en charge à l'arrivée des données
  const grille = $('#grille'), la = [...grille.children].filter((x) => x.dataset.widget);
  if (plan.some(([id], i) => la[i] !== caseDe(id))) grille.append(...plan.map(([id]) => caseDe(id)));
  grille.dataset.ecran = ici;
  grille.dataset.vue = vue;
  grille.style.setProperty('--cols', ECRANS[ici]);
  for (const [id, taille] of plan) { const w = caseDe(id); w.dataset.taille = taille; w.style.order = ''; w.hidden = !dedans(id); }
  $('#deroule').hidden = !dedans('bandeau');
  caler();
}

export function poserVue(nom) { // les cases d'une vue, et elles seules ; à chaque lecture aussi, `caler` ne coûte rien si rien n'a bougé
  if (vue === nom && $('#grille').dataset.vue === nom) return;
  vue = nom;
  poser();
  if (organise) regler();
}

// Sans les données, la bande se montre seule au-dessus, avec la machine et ce qu'elle déroule ; dès qu'elles arrivent, elle prend sa case.
export function loger() {
  const seule = $('#content').hidden;
  if (seule) { caseDe('bandeau').hidden = $('#deroule').hidden = false; $('#avant').append(caseDe('bandeau'), $('#deroule')); }
  else if ($('#avant').firstChild) { $('#grille').append(...$('#avant').children); poser(); }
  $('#avant').hidden = !seule;
}

// ── Caler : chaque case prend un nombre entier de lignes ──────────────────────────────────────────────────────────────────────
const lignes = (px) => Math.ceil((px + ECART) / (LIGNE + ECART)); // ce qu'il en faut pour contenir
const entieres = (px) => Math.floor((px + ECART) / (LIGNE + ECART)); // ce qui en tient dedans
const noter = (w, nom, n) => { if (w.style.getPropertyValue(nom) !== String(n)) w.style.setProperty(nom, n); };

// Le côté de chaque case, à la première place libre. Compté sur des hauteurs de principe : ce qui s'allonge pousse vers le bas ce
// qui est dessous, et rien ne change de côté. Rend, de chaque case, sa rangée de principe.
function placer(vues) {
  let sol = 0; // sous tout ce qui n'est pas cette liste : sur un ordinateur, elle ne se glisse pas dans un trou
  const n = ECRANS[ici], pris = new Set();
  return vues.map((w) => {
    const longue = w.dataset.widget === LONG, l = $('.card.outil', w) ? n : TAILLES[w.dataset.taille][0], h = longue ? 12 : 2; // l'outil à installer en dit plus que sa taille
    const cases = () => Array.from({ length: l * h }, (_, k) => `${y + Math.floor(k / l)}:${x + (k % l)}`);
    let x = 0, y = longue && ici === 'ordinateur' ? sol : 0;
    while (cases().some((c) => pris.has(c))) if (x + BLOC + l <= n) x += BLOC; else { x = 0; y++; }
    cases().forEach((c) => pris.add(c));
    if (!longue) sol = Math.max(sol, y + h);
    noter(w, '--col', x + 1);
    noter(w, '--large', l);
    return { w, y };
  });
}

// Le détail qu'une tuile déroule, sous la rangée de la bande et de toute la largeur : ce qui suit descend d'un bloc.
function derouler(places) {
  const d = $('#deroule'), n = ECRANS[ici], p = places.find((x) => $('.agent[aria-expanded="true"]', x.w));
  if (!p) return;
  if (p.w.nextElementSibling !== d) p.w.after(d);
  noter(d, '--col', 1);
  noter(d, '--large', n);
  noter(d, '--lignes', lignes($('.corps', d).offsetHeight));
}

export function caler() {
  if ($('#content').hidden) return;
  const vues = plan.filter(([id]) => dedans(id)).map(([id]) => caseDe(id)).filter(montree), large = ici === 'ordinateur', range = !!organise, places = placer(vues);
  // Si les travaux occupent toute la largeur, laisser chaque ligne prendre sa hauteur exacte.
  $('#grille').classList.toggle('lineaire', vue === 'travaux' && !range && vues.every((w) => TAILLES[w.dataset.taille][0] === ECRANS[ici]));
  derouler(places);
  // L'historique a sa propre case, où il défile : sur ordinateur, jusqu'au bas de l'écran. Ailleurs c'est la page qui défile, sauf s'il
  // n'est pas le dernier : sans fin, on n'atteindrait jamais ce qui le suit.
  for (const w of vues) w.classList.toggle('boite', w.dataset.widget === LONG && (large || w !== vues.at(-1)));
  if (ici === 'telephone') return; // la hauteur de chaque rangée suffit
  const libres = places.filter((p) => !p.w.classList.contains('boite')), rangees = {};
  for (const p of libres) { // celles d'une même rangée ont la même hauteur : pas de trou sous l'une d'elles
    const haut = p.w.dataset.widget === 'bandeau' ? BANDE : lignes($('.corps', p.w).offsetHeight); // ses tuiles prennent la hauteur de leur rangée : la mesurer la figerait
    rangees[p.y] = Math.max(haut, rangees[p.y] || 2);
  }
  for (const p of libres) noter(p.w, '--lignes', range ? Math.min(4, Math.max(3, rangees[p.y])) : rangees[p.y]);
  const haut = $('#grille').getBoundingClientRect().top + window.scrollY, place = window.innerHeight - haut - MARGE;
  for (const w of vues.filter((x) => x.classList.contains('boite'))) { // dans l'ordre : la place d'une case dépend de celles d'avant
    const libre = entieres(place - w.offsetTop), n = libre >= MINI ? libre : Math.max(MINI, entieres(place));
    noter(w, '--lignes', range && !large ? 4 : n);
  }
}

// Ce qui change de hauteur : le détail d'un compte, une tâche de plus, l'historique qui s'allonge. #graph et non sa case, que `caler` règle.
const veille = new ResizeObserver(caler);
for (const w of document.querySelectorAll('.widget')) veille.observe(w.dataset.widget === 'historique' ? $('#graph') : $('.corps', w));
window.addEventListener('resize', () => {
  const e = ecran();
  if (e === ici) return caler();
  ici = e;
  plan = planDe(e);
  poser();
  if (organise) regler();
});

// ── Organiser : la taille au toucher, la place en tirant la poignée (ou aux flèches du clavier) ───────────────────────────────
let organise = false, tenu = null; // tenu : { w, sur } la case qu'on tire, et celle qui était sous le doigt au dernier regard

function regler() { // sur chaque case, son nom et ses tailles ; ce qu'elle contient ne se touche plus
  for (const [id, taille] of plan.filter((x) => dedans(x[0]))) {
    const w = caseDe(id), offertes = taillesDe(id, ici), nom = esc(WIDGETS[id][0]);
    $('.reglage', w)?.remove();
    w.insertAdjacentHTML('beforeend', `<div class="reglage"><button class="prise" data-prise="${id}" aria-label="Déplacer ${nom}" title="Tirer, ou les flèches du clavier"><svg viewBox="0 0 24 24" aria-hidden="true" fill="currentColor"><circle cx="9" cy="6" r="1.6"/><circle cx="15" cy="6" r="1.6"/><circle cx="9" cy="12" r="1.6"/><circle cx="15" cy="12" r="1.6"/><circle cx="9" cy="18" r="1.6"/><circle cx="15" cy="18" r="1.6"/></svg><b>${nom}</b></button>` +
      (offertes.length < 2 ? '' : `<div class="seg" role="group" aria-label="Taille de ${nom}">${offertes.map((t) => `<button data-de="${id}" data-vers="${t}" aria-pressed="${t === taille}" aria-label="${TAILLES[t][2]}" title="${TAILLES[t][2]}">${TAILLES[t][1]}</button>`).join('')}</div>`) + '</div>');
    $('.corps', w).inert = true;
  }
}

export function organiser() {
  organise = true;
  $('#grille').classList.add('organise');
  $('#rangement').hidden = false;
  regler();
  caler();
  window.scrollTo({ top: 0 });
}

export function rangerFini() {
  organise = false;
  $('#grille').classList.remove('organise');
  $('#rangement').hidden = true;
  for (const w of document.querySelectorAll('.widget')) { $('.reglage', w)?.remove(); $('.corps', w).inert = false; }
  caler();
}

export function tailler(id, taille) {
  plan = plan.map((x) => (x[0] === id ? [id, taille] : x));
  garder();
  poser();
  document.querySelectorAll(`[data-de="${id}"]`).forEach((x) => x.setAttribute('aria-pressed', x.dataset.vers === taille));
}

export function reprendreOrigine() { // cet écran seulement
  const { [ici]: _, ...autres } = gardes();
  localStorage.setItem(GARDE, JSON.stringify(autres));
  plan = planDe(ici);
  poser();
  regler();
}

const rang = (id) => plan.findIndex((x) => x[0] === id);
const bouger = (id, vers) => { const x = plan.splice(rang(id), 1)[0]; plan.splice(vers, 0, x); };

document.addEventListener('keydown', (e) => {
  const id = organise && e.target.dataset && e.target.dataset.prise, sens = { ArrowLeft: -1, ArrowUp: -1, ArrowRight: 1, ArrowDown: 1 }[e.key];
  if (organise && e.key === 'Escape') return rangerFini();
  if (!id || !sens) return;
  e.preventDefault();
  const vues = plan.map((x) => x[0]).filter((x) => dedans(x) && montree(caseDe(x))), cible = vues[vues.indexOf(id) + sens]; // par-dessus les cases vides
  if (!cible) return;
  bouger(id, rang(cible));
  garder();
  poser();
  e.target.focus();
  toast(`${WIDGETS[id][0]} : ${vues.indexOf(cible) + 1} sur ${vues.length}`);
});

// Pendant qu'on tire, l'ordre n'est que dans le style : sortir du document la case tenue ferait perdre le doigt.
const dessous = (e) => { const x = document.elementFromPoint(e.clientX, e.clientY); return x && x.closest('.widget'); };

document.addEventListener('pointerdown', (e) => {
  const w = organise && e.target.closest('.widget');
  if (!w || e.target.closest('.seg') || (e.pointerType !== 'mouse' && !e.target.closest('.prise'))) return; // au doigt, hors de la poignée, la page défile
  tenu = { w, sur: w };
  w.classList.add('tenu');
});

document.addEventListener('pointermove', (e) => {
  const sous = tenu && dessous(e);
  if (!sous || sous === tenu.sur) return;
  tenu.sur = sous;
  if (sous === tenu.w) return;
  bouger(tenu.w.dataset.widget, rang(sous.dataset.widget));
  plan.forEach(([id], i) => { caseDe(id).style.order = i; });
  caler();
  tenu.sur = dessous(e); // une case venue sous un doigt immobile n'a pas été visée
});

function lacher() {
  if (!tenu) return;
  tenu.w.classList.remove('tenu');
  tenu = null;
  garder();
  poser();
}
for (const quoi of ['pointerup', 'pointercancel']) document.addEventListener(quoi, lacher);
