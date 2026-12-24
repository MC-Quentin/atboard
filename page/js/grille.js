// La grille de la page : ses widgets, la taille et la place de chacun sur cet écran, et les ranger soi-même.
//
// Ajouter un widget : sa <section class="widget"> dans index.html et sa ligne dans WIDGETS. Il écrit dans son `.corps` ; vide, sa
// case disparaît. Il s'adapte à la largeur de SA case (`@container widget`), jamais à celle de l'écran.
import { logerArbre } from './arbre.js';
import { $, esc, toast } from './base.js';
import { COMPTES, NOM_MACHINE, NOMS, OUTIL, cle } from './reglages.js';

// Une taille est un nombre de colonnes. La hauteur suit le contenu, arrondie aux lignes de la grille.
const TAILLES = { p: [1, 'P', 'Petit'], m: [2, 'M', 'Moyen'], g: [4, 'G', 'Grand'], x: [8, 'XL', 'Très grand'], t: [12, 'XXL', 'Toute la largeur'] };
const ECRANS = { telephone: 4, tablette: 8, ordinateur: 12 }; // leurs colonnes, par blocs de quatre
const BLOC = 4;

// Les carrés : un par compte de l'installation, puis la machine. D'origine ils remplissent leurs rangées ; ceux qui restent
// s'élargissent. Sur un téléphone et une tablette, quatre par rangée. Sur un ordinateur, le dernier bloc est pour main : ils se
// partagent 8 colonnes, ou 20 s'ils sont plus de quatre, et les trois listes commencent toutes à la même hauteur, sans trou.
const CARRES = [...COMPTES.map((c) => [`compte-${c}`, NOMS[c]]), ['machine', NOM_MACHINE]];
const reste = ['', 'ppmmm', 'mm', 'ppm'][CARRES.length % 4].slice(-CARRES.length);
const part = 8 + 12 * Math.max(0, Math.ceil((CARRES.length - 4) / 6)), moyens = 2 * CARRES.length - part / 2; // les autres sont grands
const carre = (i) => { const t = reste[i - CARRES.length + reste.length] || 'p'; return t + { p: 'm', m: 'g' }[t] + (i < moyens ? 'm' : 'g'); };

// Dans l'ordre d'origine : son nom, les tailles où il se lit, et celle qu'il prend d'abord sur chacun des trois écrans.
const WIDGETS = {
  ...Object.fromEntries(CARRES.map(([id, nom], i) => [id, [nom, 'pmg', carre(i)]])),
  main: ['main', 'mgx', OUTIL ? 'mgm' : 'gxg'], // l'outil partage sa ligne ; sans lui, main la prend
  outil: ['Atboard', 'mgx', 'mgm'],
  maj: ['Mise à jour', 'gx', 'gxg'], // celle du projet, quand main a du neuf
  apercu: ['Aperçu', 'gxt', 'gxt'],
  encours: ['En cours', 'gx', 'gxg'],
  arbre: ['Arbre', 'mgx', 'gxg'], // sur un ordinateur ; ailleurs il est dans l'historique, et sa case, vide, ne se voit pas
  historique: ['Historique', 'gx', 'gxg']
};
const LONGS = ['encours', 'arbre', 'historique']; // des listes, qui défilent dans leur case quand l'écran est grand
const AVANT = { apercu: 'x', encours: 'x' }; // leur taille d'origine sur un ordinateur quand l'arbre n'avait pas sa case
const LIGNE = 36, ECART = 12, MINI = 8; // celles de grille.css, en pixels ; sous MINI lignes, une liste ne se lit plus
const MARGE = 20; // sous la dernière case, quand la page tient dans l'écran

$('#grille').insertAdjacentHTML('afterbegin', COMPTES.map((c) => `<section class="widget plein" data-widget="compte-${esc(c)}" aria-label="${esc(NOMS[c])}"><div class="corps"></div></section>`).join(''));

const ecran = () => (window.innerWidth >= 1024 ? 'ordinateur' : window.innerWidth >= 640 ? 'tablette' : 'telephone');
const caseDe = (id) => $(`[data-widget="${id}"]`);
const montree = (w) => !!$('.corps', w).firstChild;
// Celles qui tiennent sur cet écran ; un carré s'arrête à la demi-rangée, il n'aurait rien à mettre de plus.
const taillesDe = (id, e) => [...WIDGETS[id][1]].filter((t) => TAILLES[t][0] <= ECRANS[e] / (CARRES.some((x) => x[0] === id) ? 2 : 1));

// ── Le rangement : [[widget, taille], …] dans l'ordre, un par écran, gardé dans ce navigateur ─────────────────────────────────
const gardes = () => { try { return JSON.parse(localStorage.getItem(cle('widgets'))) || {}; } catch { return {}; } };

function planDe(e) {
  const plan = [], garde = gardes()[e], noms = Object.keys(WIDGETS);
  for (const x of Array.isArray(garde) ? garde : []) { // un widget retiré depuis, une taille qu'il n'a plus : écartés
    if (Array.isArray(x) && Object.hasOwn(WIDGETS, x[0]) && taillesDe(x[0], e).includes(x[1]) && !plan.some(([id]) => id === x[0])) plan.push([x[0], x[1]]);
  }
  // Un rangement d'avant la case de l'arbre : ce qui avait sa taille d'origine prend la nouvelle, sinon l'arbre irait sous les tâches.
  if (e === 'ordinateur' && plan.length && !plan.some(([id]) => id === 'arbre')) plan.forEach((x) => { if (AVANT[x[0]] === x[1]) x[1] = WIDGETS[x[0]][2][2]; });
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
  if ($('#content').hidden) return; // `loger` s'en charge à l'arrivée des données
  const grille = $('#grille'), la = [...grille.children].filter((x) => x.dataset.widget);
  if (plan.some(([id], i) => la[i] !== caseDe(id))) grille.append(...plan.map(([id]) => caseDe(id)));
  grille.dataset.ecran = ici;
  grille.style.setProperty('--cols', ECRANS[ici]);
  logerArbre(ici === 'ordinateur' && $('.corps', caseDe('arbre')));
  for (const [id, taille] of plan) { caseDe(id).dataset.taille = taille; caseDe(id).style.order = ''; }
  caler();
}

// Sans les données, la machine se montre seule au-dessus, avec ce qu'elle déroule ; dès qu'elles arrivent, elle prend sa case.
export function loger() {
  const seule = $('#content').hidden;
  if (seule) $('#avant').append(caseDe('machine'), $('#deroule'));
  else if ($('#avant').firstChild) { $('#grille').append(...$('#avant').children); poser(); }
  $('#avant').hidden = !seule;
}

// ── Caler : chaque case prend un nombre entier de lignes ──────────────────────────────────────────────────────────────────────
const lignes = (px) => Math.ceil((px + ECART) / (LIGNE + ECART)); // ce qu'il en faut pour contenir
const entieres = (px) => Math.floor((px + ECART) / (LIGNE + ECART)); // ce qui en tient dedans
const noter = (w, nom, n) => { if (w.style.getPropertyValue(nom) !== String(n)) w.style.setProperty(nom, n); };
const deborde = (w) => !!$('.card.outil', w); // plus à montrer que sa taille : l'outil à installer, la mise à jour du projet

// Le côté de chaque case, à la première place libre. Compté sur des hauteurs de principe : ce qui s'allonge pousse vers le bas ce
// qui est dessous, et rien ne change de côté. Rend, de chaque case, sa colonne, sa rangée de principe et sa largeur.
function placer(vues) {
  let sol = 0; // sous tout ce qui n'est pas une liste : sur un ordinateur, aucune liste ne se glisse dans un trou, loin des autres
  const n = ECRANS[ici], pris = new Set(), places = vues.map((w) => {
    const longue = LONGS.includes(w.dataset.widget), l = TAILLES[w.dataset.taille][0], h = longue ? 12 : 2, pas = Math.min(l, BLOC); // un grand commence un bloc
    const cases = () => Array.from({ length: l * h }, (_, k) => `${y + Math.floor(k / l)}:${x + (k % l)}`);
    let x = 0, y = longue && ici === 'ordinateur' ? sol : 0;
    while (cases().some((c) => pris.has(c))) if (x + pas + l <= n) x += pas; else { x = 0; y++; }
    cases().forEach((c) => pris.add(c));
    if (!longue) sol = Math.max(sol, y + h);
    return { w, x, y, l };
  });
  // Débordé, il prend tout son bloc, et ceux qui l'y touchent aussi : pas de trou à côté. Sur un ordinateur, il prend sa propre rangée.
  const bloc = (p) => `${p.y}:${Math.floor(p.x / BLOC)}`, pleins = places.filter((p) => p.l < BLOC && deborde(p.w)).map(bloc);
  for (const p of places) {
    if (pleins.includes(bloc(p))) { p.x -= p.x % BLOC; p.l = BLOC; }
    if (ici === 'ordinateur' && deborde(p.w)) { p.x = 0; p.l = n; }
    noter(p.w, '--col', p.x + 1);
    noter(p.w, '--large', p.l);
  }
  return places;
}

// Le détail d'un carré, sous sa rangée et de toute sa largeur : ce qui suit descend d'un bloc.
function derouler(places) {
  const d = $('#deroule'), n = ECRANS[ici], p = places.find((x) => $('.agent[aria-expanded="true"]', x.w));
  if (!p) return;
  if (p.w.nextElementSibling !== d) p.w.after(d);
  noter(d, '--col', 1);
  noter(d, '--large', n);
  noter(d, '--lignes', lignes($('.corps', d).offsetHeight));
}

// Les listes d'une même bande commencent à la même hauteur, quoi qu'il y ait au-dessus : l'arbre se lit en face de l'historique.
function aligner(listes) {
  for (const id of LONGS) caseDe(id).style.removeProperty('--rang');
  const hauts = listes.map((p) => p.w.offsetTop);
  for (const p of listes) {
    const bande = hauts.filter((_, i) => listes[i].y === p.y), plus = Math.max(...bande);
    if (bande.some((h) => h < plus)) noter(p.w, '--rang', entieres(plus) + 1);
  }
}

export function caler() {
  if ($('#content').hidden) return;
  const vues = plan.map(([id]) => caseDe(id)).filter(montree), large = ici === 'ordinateur', range = !!organise, places = placer(vues);
  derouler(places);
  // Une longue liste a sa propre case, où elle défile : sur ordinateur, jusqu'au bas de l'écran. Ailleurs c'est la page qui
  // défile ; l'historique, sans fin, garde sa case s'il n'est pas le dernier : on n'atteindrait jamais ce qui le suit.
  for (const w of vues) w.classList.toggle('boite', LONGS.includes(w.dataset.widget) && (large || (w.dataset.widget === 'historique' && w !== vues.at(-1))));
  if (ici === 'telephone') return; // la hauteur de chaque rangée suffit
  const libres = places.filter((p) => !p.w.classList.contains('boite')), rangees = {};
  for (const p of libres) { // celles d'une même rangée ont la même hauteur : pas de trou sous l'une d'elles
    p.haut = lignes($('.corps', p.w).offsetHeight);
    if (!deborde(p.w)) rangees[p.y] = Math.max(p.haut, rangees[p.y] || 2);
  }
  for (const p of libres) { const n = deborde(p.w) ? p.haut : rangees[p.y]; noter(p.w, '--lignes', range ? Math.min(4, Math.max(3, n)) : n); }
  aligner(large ? places.filter((p) => p.w.classList.contains('boite')) : []);
  const haut = $('#grille').getBoundingClientRect().top + window.scrollY, place = window.innerHeight - haut - MARGE;
  for (const w of vues.filter((x) => x.classList.contains('boite'))) { // dans l'ordre : la place d'une case dépend de celles d'avant
    const libre = entieres(place - w.offsetTop), n = libre >= MINI ? libre : Math.max(MINI, entieres(place));
    noter(w, '--lignes', range && !large ? 4 : w.dataset.widget === 'encours' ? Math.min(n, Math.max(2, lignes($('.corps', w).offsetHeight))) : n);
  }
}

// Ce qui change de hauteur : le détail d'un compte, une tâche de plus, l'historique qui s'allonge. #graph et non sa case, que `caler` règle ; celle de l'arbre fait comme elle.
const veille = new ResizeObserver(caler);
for (const w of document.querySelectorAll('.widget')) if (w.dataset.widget !== 'arbre') veille.observe(w.dataset.widget === 'historique' ? $('#graph') : $('.corps', w));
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
