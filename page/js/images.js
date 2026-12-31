// Les captures avant/après : vignettes de la conversation, onglet Images, plein écran (images : /__versions/image/<tâche>/<fichier>).
import { $, esc } from './base.js';
import { branchByName } from './branches.js';
import { aller, dessusFerme } from './parcours.js';
import { CAPTURES, vers } from './reglages.js';
import { dayKey, hhmm, rel } from './textes.js';

// Une vue : son avant, puis un état par échange avec l'agent. Les plus récentes d'abord. Une installation sans captures n'en
// montre aucune : ni onglet Images, ni planche dans la conversation.
export const capturesOf = (b) => ((CAPTURES && b && b.tache && b.tache.captures) || []).filter((v) => v.etats.length).map((v, i) => ({ ...v, i })).sort((x, y) => y.serie - x.serie || x.i - y.i);
// Une vue se désigne par son nom (unique parmi les captures des agents, unique parmi les images prises depuis l'app du projet :
// `carte`), un état par sa série : leurs rangs changent dès qu'une série arrive, une vignette déjà dessinée ouvrirait une autre image.
const cleVue = (v) => `${v.carte ? 'carte' : 'agent'}:${v.nom}`;
const imageUrl = (b, fichier) => vers(`/__versions/image/${encodeURIComponent(b.tache.nom)}/${encodeURIComponent(fichier)}`);
const APPAREIL = { telephone: 'Téléphone', tablette: 'Tablette', ordinateur: 'Ordinateur' };
const vueDit = (v) => [APPAREIL[v.appareil], v.theme === 'sombre' ? 'Sombre' : ''].filter(Boolean).join(' · ');
const enLargeur = (x) => x.l > x.h;

function clicheHtml(b, v, x, mode, nom, etat) {
  return `<button class="cliche ${enLargeur(x) ? 'large' : ''}" data-capture="${esc(cleVue(v))}" data-nom="${esc(b.nom)}" data-mode="${mode}" ${etat == null ? '' : `data-etat="${etat}"`} aria-label="${esc(nom)}"><img src="${esc(imageUrl(b, x.mini))}" alt="" loading="lazy" decoding="async"></button>`;
}

// Dans la conversation, chaque série à son heure ; les photos que le propriétaire prend lui-même depuis l'app du projet (`moi`),
// de son côté.
export function lotsOf(b) {
  const lots = new Map();
  capturesOf(b).forEach((v) => v.etats.forEach((x) => {
    const cle = `${x.serie}:${v.moi ? 'moi' : ''}`, lot = lots.get(cle) || { t: 0, moi: v.moi, html: '' };
    lot.t = Math.max(lot.t, x.t);
    lot.html += clicheHtml(b, v, x, v.avant ? 'comparer' : 'apres', v.nom, x.serie);
    lots.set(cle, lot);
  }));
  return [...lots.values()].sort((x, y) => x.t - y.t);
}
const etatHtml = (x, n, attrs, on) => `<button ${attrs} aria-pressed="${on}"><b>${n}</b>${esc(dayKey(x.t) === new Date().toDateString() ? hhmm(x.t) : rel(x.t).replace('il y a ', ''))}</button>`;

export function renderCaptures(b) {
  $('#sheet-body').innerHTML = capturesOf(b).map((v) => {
    const fin = v.etats.at(-1), cote = (titre, x, mode) => `<figure><figcaption>${titre}</figcaption>${clicheHtml(b, v, x, mode, `${v.nom}, ${titre.toLowerCase()}`)}</figure>`;
    return `<section class="capture"><h4>${esc(v.nom)}</h4><div class="kicker">${[vueDit(v), fin.note, rel(fin.t)].filter(Boolean).map(esc).join(' · ')}</div>
      <div class="paire ${enLargeur(fin) ? 'large' : ''}">${v.avant ? cote('Avant', v.avant, 'avant') : ''}${cote(v.avant ? 'Après' : 'Nouveau', fin, 'apres')}</div>
      ${v.etats.length > 1 ? `<div class="frise" role="group" aria-label="Progression">${v.etats.map((x, n) => etatHtml(x, n + 1, `data-capture="${esc(cleVue(v))}" data-nom="${esc(b.nom)}" data-mode="apres" data-etat="${x.serie}" title="${esc(x.note || '')}"`, n === v.etats.length - 1)).join('')}</div>` : ''}</section>`;
  }).join('');
  $('#sheet-foot').innerHTML = '';
}

// Plein écran : un rideau à tirer entre avant et après, ou l'un puis l'autre en touchant l'image.
let V = null; // { b, vues, vue, etat, mode, choix, x, pleine } : les vues telles qu'à l'ouverture, une série qui arrive ne change rien sous le doigt
const FLECHE = { g: '<path d="m15 18-6-6 6-6"/>', d: '<path d="m9 18 6-6-6-6"/>', x: '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>', plus: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/><path d="M11 8v6"/><path d="M8 11h6"/>', moins: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/><path d="M8 11h6"/>', rideau: '<path d="m9 7-5 5 5 5"/><path d="m15 7 5 5-5 5"/>' };
const trait = (k) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${FLECHE[k]}</svg>`;

// Une étape par-dessus la fiche (parcours.js) : « Retour » ferme l'image, et la fiche est restée dessous.
export const ouvrirCapture = (nom, cle, mode, serie) => aller(() => montrerCapture(nom, cle, mode, serie), '', () => $('#visio').close());

function montrerCapture(nom, cle, mode, serie) {
  const b = branchByName(nom), vues = capturesOf(b), vue = vues.findIndex((v) => cleVue(v) === cle), v = vues[vue];
  if (!v) return false;
  const etat = serie == null ? -1 : v.etats.findIndex((x) => x.serie === +serie);
  V = { b, vues, vue, etat: etat < 0 ? v.etats.length - 1 : etat, mode, choix: mode, x: 0.5, pleine: false };
  renderVisio();
  if (!$('#visio').open) $('#visio').showModal();
  mesurer();
  $('#visio').focus({ preventScroll: true });
  return undefined;
}

function renderVisio() {
  const { b, vues } = V, v = vues[V.vue], x = v.etats[V.etat];
  V.mode = v.avant ? V.choix : 'apres'; // une vue nouvelle n'a rien à comparer ; la suivante retrouve le choix
  const bouton = (attrs, dit, ic, vide) => `<button class="icon-btn" ${attrs} aria-label="${dit}" ${vide ? 'disabled style="opacity:.3"' : ''}>${trait(ic)}</button>`;
  const dit = [vueDit(v), x.note, rel(x.t)].filter(Boolean).join(' · ');
  $('#visio').innerHTML = `<div class="visio-haut">${bouton('data-visio="fermer"', 'Fermer', 'x')}<div class="grow"><b id="visio-titre">${esc(v.nom)}</b><span>${esc(dit)}</span></div>${bouton('data-visio="zoom"', 'Agrandir', 'plus')}</div>
    <div class="scene"><div class="toile" data-mode="${V.mode}" style="--x:${V.x * 100}%">${v.avant ? `<img class="avant" src="${esc(imageUrl(b, v.avant.image))}" alt="Avant">` : ''}<img class="apres" src="${esc(imageUrl(b, x.image))}" alt="Après">
      ${V.mode === 'comparer' ? `<div class="rideau" role="slider" tabindex="0" aria-label="Avant et après" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${Math.round(V.x * 100)}"><i>${trait('rideau')}</i></div>` : ''}</div></div>
    <div class="visio-bas">${v.etats.length > 1 ? `<div class="frise" role="group" aria-label="Progression">${v.etats.map((e, n) => etatHtml(e, n + 1, `data-visio="etat" data-n="${n}"`, n === V.etat)).join('')}</div>` : ''}
      <div>${vues.length > 1 ? bouton('data-visio="vue" data-n="-1"', 'Vue précédente', 'g', V.vue === 0) : ''}${v.avant ? `<div class="seg" role="group" aria-label="Affichage">${[['avant', 'Avant'], ['comparer', 'Comparer'], ['apres', 'Après']].map(([m, n]) => `<button data-visio="mode" data-n="${m}" aria-pressed="${V.mode === m}">${n}</button>`).join('')}</div>` : '<div class="grow" style="flex:1"></div>'}${vues.length > 1 ? bouton('data-visio="vue" data-n="1"', 'Vue suivante', 'd', V.vue === vues.length - 1) : ''}</div></div>`;
  $('#visio .frise [aria-pressed="true"]')?.scrollIntoView({ block: 'nearest', inline: 'center' });
  if ($('#visio').open) mesurer();
}

function mesurer() { // l'écran entier d'abord ; agrandie, l'image est à sa taille
  const v = V.vues[V.vue], scene = $('#visio .scene'), toile = $('#visio .toile'), x = v.etats[V.etat], h = Math.max(x.h, v.avant ? v.avant.h : 0), large = scene.clientWidth - 20, haut = scene.clientHeight;
  const longue = h > 2.6 * x.l, ajuste = Math.min(large, x.l, longue ? large : (haut * x.l) / h), pleine = Math.max(x.l, ajuste);
  const zoom = $('#visio [data-visio="zoom"]');
  toile.style.width = `${V.pleine ? pleine : ajuste}px`;
  zoom.style.visibility = pleine > ajuste * 1.05 ? '' : 'hidden';
  zoom.innerHTML = trait(V.pleine ? 'moins' : 'plus');
  zoom.setAttribute('aria-label', V.pleine ? 'Réduire' : 'Agrandir');
}

function tirer(x) {
  V.x = Math.min(1, Math.max(0, x));
  $('#visio .toile').style.setProperty('--x', `${V.x * 100}%`);
  $('#visio .rideau').setAttribute('aria-valuenow', Math.round(V.x * 100));
}

function changerVue(pas) {
  const v = V.vues[V.vue + pas];
  if (!v) return;
  Object.assign(V, { vue: V.vue + pas, etat: v.etats.length - 1, pleine: false });
  renderVisio();
}

$('#visio').addEventListener('click', (e) => {
  const el = e.target.closest('[data-visio]'), n = el && el.dataset.n;
  if (!el) {
    if (!e.target.closest('.toile') || e.target.closest('.rideau')) return;
    const r = $('#visio .toile').getBoundingClientRect();
    if (V.mode === 'comparer') return tirer((e.clientX - r.left) / r.width);
    if (!$('#visio img.avant')) return;
    V.choix = V.mode === 'avant' ? 'apres' : 'avant';
  } else if (el.dataset.visio === 'fermer') return $('#visio').close();
  else if (el.dataset.visio === 'zoom') { V.pleine = !V.pleine; return mesurer(); }
  else if (el.dataset.visio === 'vue') return changerVue(+n);
  else if (el.dataset.visio === 'etat') V.etat = +n;
  else V.choix = n;
  const { scrollLeft, scrollTop } = $('#visio .scene');
  renderVisio(); // l'image reste où on la regardait : c'est ce qui change qui se voit
  Object.assign($('#visio .scene'), { scrollLeft, scrollTop });
  if (n != null) $(`#visio [data-visio="${el.dataset.visio}"][data-n="${n}"]`)?.focus({ preventScroll: true });
});

$('#visio').addEventListener('pointerdown', (e) => {
  const poignee = e.target.closest('.rideau');
  if (!poignee) return;
  e.preventDefault();
  poignee.focus({ preventScroll: true });
  poignee.setPointerCapture(e.pointerId);
  const r = poignee.parentElement.getBoundingClientRect(), ecart = e.clientX - (r.left + V.x * r.width);
  poignee.onpointermove = (m) => { const t = poignee.parentElement.getBoundingClientRect(); tirer((m.clientX - ecart - t.left) / t.width); };
  poignee.onpointerup = poignee.onpointercancel = () => { poignee.onpointermove = null; };
});

$('#visio').addEventListener('keydown', (e) => {
  e.stopPropagation(); // Échap ferme l'image, pas la fiche derrière
  const pas = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
  if (!pas) return;
  e.preventDefault();
  if (e.target.closest('.rideau')) tirer(V.x + pas * 0.05); else changerVue(pas);
});

$('#visio').addEventListener('close', () => { V = null; $('#visio').innerHTML = ''; dessusFerme(); });
window.addEventListener('resize', () => { if (V) mesurer(); });
