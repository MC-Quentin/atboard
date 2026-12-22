// La grille de la page : ses widgets, la taille et la place de chacun sur cet écran, et les ranger soi-même.
//
// Ajouter un widget : sa <section class="widget"> dans index.html et sa ligne dans WIDGETS. Il écrit dans son `.corps` ; vide, sa
// case disparaît. Il s'adapte à la largeur de SA case (`@container widget`), jamais à celle de l'écran.
import { $, toast } from './base.js';
import { cle, OUTIL } from './reglages.js';

// Une taille est un nombre de colonnes : petit 1, moyen 2, grand 4. La hauteur suit le contenu, arrondie aux lignes de la grille.
const TAILLES = { p: [1, 'Petit'], m: [2, 'Moyen'], g: [4, 'Grand'] };
const ECRANS = { telephone: 2, tablette: 4, ordinateur: 6 }; // leurs colonnes
// Dans l'ordre d'origine : son nom, les tailles où il se lit, et celle qu'il prend d'abord sur chacun des trois écrans.
const WIDGETS = {
  comptes: ['Comptes', 'pmg', 'mgm'],
  main: ['main', 'pmg', OUTIL ? 'pmp' : 'mgm'], // l'outil partage sa ligne ; sans lui, main la prend
  outil: ['Atboard', 'pmg', 'pmp'],
  apercu: ['Aperçu', 'mg', 'mgg'],
  encours: ['En cours', 'mg', 'mgg'],
  historique: ['Historique', 'mg', 'mgm']
};
const LONGS = ['encours', 'historique']; // des listes, qui défilent dans leur case quand l'écran est grand
const LIGNE = 36, ECART = 12, MINI = 8; // celles de grille.css, en pixels ; sous MINI lignes, une liste ne se lit plus
const MARGE = 20; // sous la dernière case, quand la page tient dans l'écran

const ecran = () => (window.innerWidth >= 1024 ? 'ordinateur' : window.innerWidth >= 640 ? 'tablette' : 'telephone');
const caseDe = (id) => $(`[data-widget="${id}"]`);
const montree = (w) => !!$('.corps', w).firstChild;
// Les tailles qui se distinguent sur cet écran : sur deux colonnes, un grand serait un moyen.
const taillesDe = (id, e) => [...WIDGETS[id][1]].filter((t) => TAILLES[t][0] <= ECRANS[e]);

// ── Le rangement : [[widget, taille], …] dans l'ordre, un par écran, gardé dans ce navigateur ─────────────────────────────────
const gardes = () => { try { return JSON.parse(localStorage.getItem(cle('widgets'))) || {}; } catch { return {}; } };

function planDe(e) {
  const plan = [], garde = gardes()[e], noms = Object.keys(WIDGETS);
  for (const x of Array.isArray(garde) ? garde : []) { // un widget retiré depuis, une taille qu'il n'a plus : écartés
    if (Array.isArray(x) && Object.hasOwn(WIDGETS, x[0]) && taillesDe(x[0], e).includes(x[1]) && !plan.some(([id]) => id === x[0])) plan.push([x[0], x[1]]);
  }
  noms.forEach((id, i) => { // un widget plus récent que ce rangement : après celui qui le précède d'origine
    if (!plan.some((x) => x[0] === id)) plan.splice(i ? plan.findIndex((x) => x[0] === noms[i - 1]) + 1 : 0, 0, [id, WIDGETS[id][2][Object.keys(ECRANS).indexOf(e)]]);
  });
  return plan;
}

let ici = ecran(), plan = planDe(ici);

function garder() {
  localStorage.setItem(cle('widgets'), JSON.stringify({ ...gardes(), [ici]: plan }));
}

function poser() { // l'ordre du document est celui qu'on voit : le clavier et un lecteur d'écran le suivent
  const grille = $('#grille');
  if (plan.some(([id], i) => grille.children[i] !== caseDe(id))) grille.append(...plan.map(([id]) => caseDe(id)));
  grille.dataset.ecran = ici;
  grille.style.setProperty('--cols', ECRANS[ici]);
  for (const [id, taille] of plan) { caseDe(id).dataset.taille = taille; caseDe(id).style.order = ''; }
  caler();
}

// ── Caler : chaque case prend un nombre entier de lignes ──────────────────────────────────────────────────────────────────────
const lignes = (px) => Math.ceil((px + ECART) / (LIGNE + ECART)); // ce qu'il en faut pour contenir
const entieres = (px) => Math.floor((px + ECART) / (LIGNE + ECART)); // ce qui en tient dedans
const noter = (w, nom, n) => { if (w.style.getPropertyValue(nom) !== String(n)) w.style.setProperty(nom, n); };
// Un petit qui a plus à montrer : un compte déroulé, l'outil à installer.
const deborde = (w) => !!$('.agent[aria-expanded="true"],.card.outil', w);

// Le côté de chaque case, à la première place libre. Compté sur des hauteurs de principe : ce qu'on déroule pousse vers le bas ce
// qui est dessous, et rien ne change de côté.
function colonnes(vues) {
  const n = ECRANS[ici], pris = new Set(), petits = [];
  vues.forEach((w, i) => {
    const petit = w.dataset.taille === 'p', suivant = vues[i + 1];
    // Débordé, il prend une case moyenne, et le petit qui le précède aussi : pas de trou à côté.
    const simple = petit && !deborde(w) && !(suivant && suivant.dataset.taille === 'p' && deborde(suivant)), l = petit && !simple ? 2 : Math.min(n, TAILLES[w.dataset.taille][0]);
    if (simple) petits.push(w);
    const h = LONGS.includes(w.dataset.widget) ? 12 : 2, cases = () => Array.from({ length: l * h }, (_, k) => `${y + Math.floor(k / l)}:${x + (k % l)}`);
    let x = 0, y = 0;
    while (cases().some((c) => pris.has(c))) if (x + l < n) x++; else { x = 0; y++; }
    cases().forEach((c) => pris.add(c));
    noter(w, '--col', x + 1);
    noter(w, '--large', l);
  });
  return petits;
}

function caler() {
  const vues = plan.map(([id]) => caseDe(id)).filter(montree), large = ici === 'ordinateur', range = !!organise, petits = colonnes(vues);
  // Une longue liste a sa propre case, où elle défile : sur ordinateur, jusqu'au bas de l'écran. Ailleurs c'est la page qui
  // défile ; l'historique, sans fin, garde sa case s'il n'est pas le dernier : on n'atteindrait jamais ce qui le suit.
  for (const w of vues) w.classList.toggle('boite', LONGS.includes(w.dataset.widget) && (large || (w.dataset.widget === 'historique' && w !== vues.at(-1))));
  if (ici === 'telephone') return; // une colonne ou deux moitiés : la hauteur de chaque rangée suffit
  const libres = vues.filter((w) => !w.classList.contains('boite')), hauts = libres.map((w) => lignes($('.corps', w).offsetHeight));
  for (let i = 1; i < libres.length; i++) { // deux petits qui se suivent font une paire, de la même hauteur : pas de trou sous l'un d'eux
    if (!petits.includes(libres[i - 1]) || !petits.includes(libres[i])) continue;
    hauts[i - 1] = hauts[i] = Math.max(hauts[i - 1], hauts[i]);
    i++;
  }
  libres.forEach((w, i) => noter(w, '--lignes', range ? Math.min(4, Math.max(3, hauts[i])) : Math.max(2, hauts[i])));
  const haut = $('#grille').getBoundingClientRect().top + window.scrollY, place = window.innerHeight - haut - MARGE;
  for (const w of vues.filter((x) => x.classList.contains('boite'))) { // dans l'ordre : la place d'une case dépend de celles d'avant
    const reste = entieres(place - w.offsetTop), n = reste >= MINI ? reste : Math.max(MINI, entieres(place));
    noter(w, '--lignes', range && !large ? 4 : w.dataset.widget === 'historique' ? n : Math.min(n, Math.max(2, lignes($('.corps', w).offsetHeight))));
  }
}

// Ce qui change de hauteur : un compte déroulé, une tâche de plus, l'arbre qui s'allonge. #graph et non sa case, que `caler` règle.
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
  for (const [id, taille] of plan) {
    const w = caseDe(id), offertes = taillesDe(id, ici), nom = WIDGETS[id][0];
    $('.reglage', w)?.remove();
    w.insertAdjacentHTML('beforeend', `<div class="reglage"><button class="prise" data-prise="${id}" aria-label="Déplacer ${nom}" title="Tirer, ou les flèches du clavier"><svg viewBox="0 0 24 24" aria-hidden="true" fill="currentColor"><circle cx="9" cy="6" r="1.6"/><circle cx="15" cy="6" r="1.6"/><circle cx="9" cy="12" r="1.6"/><circle cx="15" cy="12" r="1.6"/><circle cx="9" cy="18" r="1.6"/><circle cx="15" cy="18" r="1.6"/></svg><b>${nom}</b></button>` +
      (offertes.length < 2 ? '' : `<div class="seg" role="group" aria-label="Taille de ${nom}">${offertes.map((t) => `<button data-de="${id}" data-vers="${t}" aria-pressed="${t === taille}" aria-label="${TAILLES[t][1]}" title="${TAILLES[t][1]}">${t.toUpperCase()}</button>`).join('')}</div>`) + '</div>');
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
  localStorage.setItem(cle('widgets'), JSON.stringify(autres));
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
  const vues = plan.map((x) => x[0]).filter((x) => montree(caseDe(x))), cible = vues[vues.indexOf(id) + sens]; // par-dessus les cases vides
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

poser();
