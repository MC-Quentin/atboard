// Les chantiers : un objectif plus grand qu'une tâche. Leur liste, sous les tâches en cours ; leur fiche, la même que celle d'une tâche
// (contexte.js), et leurs tâches, vives et finies ; celui d'une tâche se choisit dans la saisie d'une neuve, ou dans ses « Détails ».
import { lienDe } from './adresse.js';
import { $, busy, esc, fail, num, toast } from './base.js';
import { branchByName, proprio, tacheNommee } from './branches.js';
import { D } from './etat.js';
import { closeSheet, F, openSheet, renderFiche } from './fiche.js';
import { aller } from './parcours.js';
import { api, post, schedule } from './reseau.js';
import { cap, plural, rel, titleOf } from './textes.js';
import { fiches, laissee, noter, ouvrirNeuf } from './brouillons.js';
import { render } from './cartes.js';
import { montrerFiche } from './contexte.js';
import { renderComposer } from './saisie.js';

const NEUF = '+'; // dans une liste de chantiers : en nommer un autre
const tous = () => (proprio() && D && D.chantiers) || [];
const vifs = () => tous().filter((c) => !c.range);
export const chantierDe = (nom) => tous().find((c) => c.taches.includes(nom));
const lire = (id) => api('chantiers/' + encodeURIComponent(id)).catch(() => null);
export function chantierPour(branche) { // d'une tâche préparée depuis l'explorateur : celui choisi dans la saisie laissée de côté, sinon celui de la branche regardée
  const b = branche && branchByName(branche), sien = b && b.tache && chantierDe(b.tache.nom);
  return (laissee() || {}).chantier || (sien && !sien.range ? sien.nom : '');
}
const ratee = (r) => (r && r.body.erreur) || 'service injoignable';
let vu = null; // celui qu'on regarde, tel que le service vient de le dire

// ── Dans la page ───────────────────────────────────────────────────────────────────────────────

const ligne = (c) => {
  const vives = c.taches.filter(tacheNommee).length, finies = c.taches.length - vives;
  const dit = [vives && `${vives} en cours`, finies && plural(finies, 'finie')].filter(Boolean).join(' · ') || 'Aucune tâche encore';
  return `<div class="finie-ici"><button class="grow" data-chantier="ouvrir" data-id="${esc(c.id)}"><b>${esc(cap(c.nom))}</b><small>${dit}</small></button></div>`;
};

export function chantiersHtml() { // rien tant qu'il n'y en a pas : une tâche sans chantier est le cas normal
  const ici = vifs(), ranges = tous().filter((c) => c.range);
  return (ici.length ? `<h2>Chantiers <small>${ici.length}</small></h2><div class="card finies-ici">${ici.map(ligne).join('')}</div>` : '') +
    (ranges.length ? `<details class="others" data-garde="ranges"><summary>Chantiers rangés (${ranges.length})</summary><div class="card finies-ici">${ranges.map(ligne).join('')}</div></details>` : '');
}

export function chantierDit(b) { // au bout de la ligne d'une carte : celui de sa tâche
  const c = b.tache && chantierDe(b.tache.nom);
  return c ? ` · <span class="du-chantier">${esc(cap(c.nom))}</span>` : '';
}

// ── Le choisir ─────────────────────────────────────────────────────────────────────────────────

function options(choisi) { // par son nom ; un chantier rangé ne se propose plus, sauf s'il est celui-là
  const noms = [...new Set([...vifs().map((c) => c.nom), ...(choisi ? [choisi] : [])])];
  return `<option value="">Sans chantier</option>${noms.map((n) => `<option value="${esc(n)}"${n === choisi ? ' selected' : ''}>${esc(cap(n))}</option>`).join('')}<option value="${NEUF}">Nouveau chantier…</option>`;
}
const nommer = (cible) => `<div class="nommer"><input data-chantier-nom="${esc(cible)}" maxlength="60" placeholder="Nom du chantier" aria-label="Nom du chantier" autocomplete="off" enterkeyhint="done"><button class="btn sec sm" data-chantier="sans-nom" data-nom="${esc(cible)}">Annuler</button></div>`;

export const choixNeuf = (nom) => `<select class="${fiches[nom].chantier ? 'mis' : ''}" data-chantier-de="${esc(nom)}" aria-label="Chantier">${options(fiches[nom].chantier)}</select>`; // d'une tâche pas encore lancée
export const nommerNeuf = (nom) => (fiches[nom].nomme ? nommer(nom) : '');

export function chantierHtml(b) { // au bas de « Détails »
  if (!proprio() || !b.tache || b.neuve) return '';
  const c = chantierDe(b.tache.nom);
  return `<section class="bloc" id="ch-choix"><h4>Chantier<small>un objectif plus grand que cette tâche</small></h4><div class="choisir"><select data-chantier-de="${esc(b.nom)}" aria-label="Chantier">${options(c && c.nom)}</select></div>
    ${c ? `<div class="actions"><button class="btn sec" data-chantier="ouvrir" data-id="${esc(c.id)}">Ouvrir le chantier</button></div>` : ''}</section>`;
}

function poserNeuf(nom, chantier) { // dans un brouillon : rien n'est créé avant l'envoi
  Object.assign(fiches[nom], { chantier, nomme: false });
  noter(nom);
  if (F && F.nom === nom) renderFiche(true);
}

async function rattacher(tache, nom) { // une tâche déjà partie : tout de suite
  let id = '';
  if (nom) {
    const r = await post('chantiers/creer', { nom }).catch(() => null); // celui de ce nom, s'il existe
    if (!r || !r.ok) return fail(`Pas rattachée : ${ratee(r)}`);
    ({ id } = r.body);
    if (!tous().some((c) => c.id === id)) D.chantiers = [{ id, nom: r.body.nom, range: null, taches: [] }, ...tous()];
  }
  const r = await post('chantiers/rattacher', { id, tache }).catch(() => null);
  if (!r || !r.ok) return fail(`Pas rattachée : ${ratee(r)}`);
  for (const c of D.chantiers) c.taches = [...c.taches.filter((t) => t !== tache), ...(c.id === id ? [tache] : [])];
  toast(nom ? `Dans « ${cap(r.body.nom)} »` : 'Sans chantier');
  render();
  if (F && F.tache === tache) renderFiche(true);
  schedule(4000);
}

function choisi(cible, nom) {
  if (fiches[cible]) return poserNeuf(cible, nom);
  const b = F && F.nom === cible && F.tache;
  if (b) rattacher(b, nom);
}

document.addEventListener('change', (e) => {
  const { chantierDe: cible, chantierNom } = e.target.dataset || {};
  if (cible !== undefined) {
    if (e.target.value !== NEUF) return choisi(cible, e.target.value);
    if (fiches[cible]) { fiches[cible].nomme = true; renderComposer(branchByName(cible)); } else $('#ch-choix .choisir').innerHTML = nommer(cible);
    $('[data-chantier-nom]')?.focus();
  } else if (chantierNom !== undefined) {
    const nom = e.target.value.replace(/\s+/g, ' ').trim();
    if (nom.length < 3) return toast('Un nom de chantier a de 3 à 60 caractères');
    choisi(chantierNom, nom);
  }
});
document.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.isComposing && (e.target.dataset || {}).chantierNom !== undefined) { e.preventDefault(); e.target.blur(); } });

// ── Sa fiche ───────────────────────────────────────────────────────────────────────────────────

export function ouvrirChantier(id) { return aller(() => charger(id), lienDe('chantier', id)); }

async function charger(id) {
  const connu = tous().find((c) => c.id === id);
  openSheet(`<div class="kicker">Chantier</div><h3 id="sheet-title">${esc(cap((connu || {}).nom || ''))}</h3>`, `<div id="chantier" data-id="${esc(id)}"><p class="note">Chargement…</p></div>`);
  const r = await lire(id), el = $('#chantier');
  if (!el || el.dataset.id !== id) return; // une autre fiche a été ouverte entre-temps
  if (!r || !r.ok) { el.innerHTML = `<p class="note">Pas lisible : ${esc(ratee(r))}</p>`; return; }
  montrer(r.body);
}

function tacheHtml(x) { // vive, elle mène à sa conversation ; finie, à ses échanges gardés
  const b = x.finie ? null : tacheNommee(x.nom), pr = x.finie ? x.pr : b && b.pr && b.pr.numero;
  const dit = [x.discussion ? 'Discussion' : '', x.finie ? `Finie ${rel(x.t)}` : 'En cours', pr ? `PR #${num(pr)}` : x.commit ? 'Posée sans PR' : ''].filter(Boolean).join(' · ');
  const vers = x.finie ? `data-contexte="finie" data-nom="${esc(x.nom)}"` : b ? `data-onglet="conversation" data-nom="${esc(b.nom)}"` : 'disabled';
  return `<button class="finie" ${vers}><b>${esc(b ? titleOf(b) : cap(x.titre))}</b><small>${dit}</small></button>`;
}

const GENRES = { decision: 'Décidé', reste: 'À vérifier' };
const remonteHtml = (c) => (c.remontent.length ? `<section class="bloc remontent"><h4>Laissé par ses tâches finies<small>à garder pour les suivantes ?</small></h4>${c.remontent.map((x) =>
  `<h5>${esc(cap(x.titre))}</h5><ul>${x.points.map((p) => `<li><div><span class="chip">${GENRES[p.genre]}</span> ${esc(p.texte)}</div><button class="btn sec sm" data-chantier="remonter" data-tache="${esc(x.tache)}" data-ref="${esc(p.id)}">Garder</button></li>`).join('')}</ul>`).join('')}</section>` : '');

function montrer(c) {
  const el = $('#chantier'), haut = $('#sheet-body').scrollTop;
  if (!el) return;
  vu = c;
  $('#sheet-head').innerHTML = `<div class="kicker">Chantier${c.range ? ' · rangé' : ''}</div><h3 id="sheet-title">${esc(cap(c.nom))}</h3>`;
  el.innerHTML = `${c.range ? '' : '<div class="actions"><button class="btn" data-chantier="tache">Nouvelle tâche</button><button class="btn sec" data-chantier="discuter">Discuter</button></div>'}
    <section class="bloc contexte" data-tache="chantier:${esc(c.id)}"></section>${remonteHtml(c)}
    <section class="bloc"><h4>Tâches${c.taches.length ? `<small>${c.taches.length}</small>` : ''}</h4>${c.taches.map(tacheHtml).join('') || '<p class="note">Aucune encore. Une tâche déjà lancée s\'y rattache depuis ses « Détails ».</p>'}</section>
    <div id="ch-gestes"><div class="actions"><button class="btn sec" data-chantier="renommer">Renommer</button><button class="btn sec" data-chantier="${c.range ? 'rouvrir' : 'ranger'}">${c.range ? 'Ressortir' : 'Ranger'}</button></div></div>`;
  montrerFiche(`chantier:${c.id}`, c);
  $('#sheet-body').scrollTop = haut;
}

async function faire(btn, geste, data, mot) {
  const la = vu, r = await busy(btn, '', () => post('chantiers/' + geste, { id: la.id, ...data }).catch(() => null));
  if (!r || !r.ok) return fail(`Pas enregistré : ${ratee(r)}`);
  schedule(500);
  toast(r.body.parti ? 'Chantier vide : retiré' : mot);
  if (r.body.parti) { D.chantiers = tous().filter((c) => c.id !== la.id); render(); return closeSheet(); }
  Object.assign(tous().find((c) => c.id === la.id) || {}, { nom: r.body.nom, range: r.body.range });
  render();
  montrer(r.body);
}

const lancer = (plus) => { const { nom } = vu; closeSheet(); ouvrirNeuf('', { chantier: nom, ...plus }); };
const GESTES = {
  ouvrir: (el) => ouvrirChantier(el.dataset.id), tache: () => lancer({}), discuter: () => lancer({ discuter: true }),
  remonter: (el) => faire(el, 'remonter', { tache: el.dataset.tache, ref: el.dataset.ref }, 'Gardé dans le chantier'),
  ranger: (el) => faire(el, 'ranger', {}, 'Rangé'), rouvrir: (el) => faire(el, 'rouvrir', {}, 'Ressorti'),
  renommer: () => {
    $('#ch-gestes').innerHTML = `<div class="recrire"><input id="ch-renom" maxlength="60" aria-label="Nom du chantier" autocomplete="off" value="${esc(vu.nom)}"><div class="actions"><button class="btn sm" data-chantier="nom">Enregistrer</button><button class="btn sec sm" data-chantier="annuler">Annuler</button></div></div>`;
    $('#ch-renom').focus();
  },
  nom: (el) => faire(el, 'renommer', { nom: $('#ch-renom').value }, 'Renommé'), annuler: () => montrer(vu),
  'sans-nom': (el) => { if (fiches[el.dataset.nom]) fiches[el.dataset.nom].nomme = false; if (F) renderFiche(true); }
};
export const gererChantier = (el) => GESTES[el.dataset.chantier](el);
