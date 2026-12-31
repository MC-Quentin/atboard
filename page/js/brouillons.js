// Les brouillons de nouvelles tâches. Chacun est une branche provisoire (« +1 », « +2 »…) : son texte est dans `drafts`, ses
// fichiers dans `jointesDe`, son réglage dans `choix`, comme pour une conversation. Ici, sa fiche, son enregistrement, la liste.
//
// Le service les garde, pour les retrouver sur un autre appareil. Ce qu'il n'a pas encore confirmé reste aussi dans ce
// navigateur : réseau coupé, page rechargée ou fermée en pleine phrase, rien ne se perd.
import { $, esc, num, toast } from './base.js';
import { canWrite, provisoires } from './branches.js';
import { renderConv } from './conversation.js';
import { D } from './etat.js';
import { F, openBranch } from './fiche.js';
import { dejaRange, jointesDe } from './jointes.js';
import { choix, modelesDe } from './modele.js';
import { COMPTE_DEFAUT, EFFORTS, cle, estClaude, PRETS } from './reglages.js';
import { sansDepart } from './reponses.js';
import { api, post } from './reseau.js';
import { drafts, ecrireDans, renderComposer } from './saisie.js';
import { sujetProche } from './sujets.js';
import { dejaPartie, enDepart } from './taches.js';
import { accountName, plural, rel, titleOf } from './textes.js';

const GARDES = cle('versions-brouillons'), COMPTE = cle('versions-compte');
const APRES = 1200, REESSAI = 15000; // ms sans frappe avant d'enregistrer ; avant de réessayer
export const fiches = {}; // { nom: { id, version, maj, titre, reglages, cle, sale, ecartes } } ; sale : pas encore confirmé par le service
let dernier = 0;

export const lu = (cle) => { try { return JSON.parse(localStorage.getItem(cle)); } catch { return null; } };
const hasard = () => [...crypto.getRandomValues(new Uint8Array(8))].map((x) => x.toString(16).padStart(2, '0')).join('');
const compteDuBrouillon = (nom) => provisoires[nom].tache.compte;
const rangees = (nom) => jointesDe(nom).filter((x) => x.nom).map(({ nom: n, origine, taille }) => ({ nom: n, origine, taille }));
const contenu = (nom) => ({ texte: drafts[nom] || '', titre: fiches[nom].titre, compte: compteDuBrouillon(nom), reglages: fiches[nom].reglages, fichiers: rangees(nom), ...enPlus(fiches[nom]) });
export const enPlus = ({ discuter, chantier, points }) => ({ ...(discuter ? { discuter } : {}), ...(chantier ? { chantier } : {}), ...(points && points.length ? { points } : {}) }); // ce que peu de tâches portent
const vide = (nom) => !sansDepart(drafts[nom]) && !jointesDe(nom).length && !fiches[nom].titre.trim() && !fiches[nom].points.length;
const nomDe = (id) => Object.keys(fiches).find((n) => fiches[n].id === id);

function regler(nom) { // le réglage choisi pour ce compte dans ce brouillon, sinon son habitude (DEFAUTS)
  const c = compteDuBrouillon(nom), x = fiches[nom].reglages[c];
  const libre = !estClaude(c); // hors de Claude, rien de choisi est un choix : le programme prend le sien
  if (x && (!D || libre && !x.modele || modelesDe(c).includes(x.modele)) && (EFFORTS[x.effort] || libre && !x.effort)) choix[nom] = x; else delete choix[nom];
}

function creer(x) { // depuis le service, ce navigateur, un envoi manqué, ou rien : { id, version, maj, texte, titre, compte, reglages, fichiers, cle, discuter, chantier, points }
  const nom = `+${++dernier}`, c = x.compte || localStorage.getItem(COMPTE);
  provisoires[nom] = { nom, neuve: true, type: 'active', tete: '', date: Date.now() / 1000, pr: null, tache: { nom: '', compte: PRETS.includes(c) ? c : COMPTE_DEFAUT, session: false } }; // un compte que l'installation n'a plus : celui par défaut
  fiches[nom] = { id: x.id || hasard(), version: num(x.version), maj: x.maj || Date.now() / 1000, titre: x.titre || '', reglages: x.reglages || {}, cle: x.cle || '', sale: false, ecartes: [], discuter: !!x.discuter, chantier: x.chantier || '', points: [...(x.points || [])] };
  drafts[nom] = x.texte || '';
  jointesDe(nom).push(...(x.fichiers || []).map((i) => dejaRange('~', i)));
  regler(nom);
  return nom;
}

function oublier(nom) { // d'ici seulement
  if (!fiches[nom]) return;
  clearTimeout(fiches[nom].minuterie);
  garder(fiches[nom].id, null);
  delete fiches[nom];
  delete provisoires[nom];
  delete drafts[nom];
  delete choix[nom];
  jointesDe(nom).length = 0;
}

function garder(id, x) { // ce que le service n'a pas encore ; relu à chaque fois : un autre onglet y écrit aussi
  const tous = lu(GARDES) || {};
  if (x) tous[id] = x; else if (tous[id]) delete tous[id]; else return;
  localStorage.setItem(GARDES, JSON.stringify(tous));
}

// ── Enregistrer ───────────────────────────────────────────────────────────────────────────────

export function noter(nom) { // ce brouillon vient de changer
  const f = fiches[nom];
  if (!f) return;
  if (choix[nom]) f.reglages[compteDuBrouillon(nom)] = choix[nom];
  f.cle = ''; // la clé d'un envoi (taches.js) ne vaut que pour ce contenu-là
  salir(nom);
}

function salir(nom) {
  const f = fiches[nom];
  f.sale = true;
  f.maj = Date.now() / 1000;
  f.retouches = num(f.retouches) + 1;
  garder(f.id, vide(nom) ? null : { ...contenu(nom), id: f.id, version: f.version, maj: f.maj, cle: f.cle });
  planifier(nom, APRES);
}

function planifier(nom, ms) {
  clearTimeout(fiches[nom].minuterie);
  fiches[nom].minuterie = setTimeout(() => enregistrer(nom), ms);
}

async function enregistrer(nom) {
  const f = fiches[nom];
  if (!f || !f.sale || f.route) return;
  clearTimeout(f.minuterie);
  const { retouches, cle } = f, rien = vide(nom), x = contenu(nom);
  if (rien && !f.version) { f.sale = false; return; }
  // keepalive : la page peut se fermer aussitôt.
  f.route = (rien ? post('brouillon-retirer', { id: f.id, version: f.version }, { keepalive: true })
    : post('brouillon', { id: f.id, version: f.version, ...x, fichiers: x.fichiers.map((i) => i.nom), cle }, { keepalive: true })).catch(() => null);
  const r = await f.route;
  f.route = null;
  if (fiches[nom] !== f) return; // lancé ou supprimé entre-temps
  if (r && r.status === 409 && r.body.brouillon) { // retouché aussi sur un autre appareil : le sien d'un côté, le nôtre de l'autre
    garder(f.id, null);
    Object.assign(f, { id: hasard(), version: 0 });
    creer(r.body.brouillon);
    toast('Modifié sur un autre appareil : les deux textes sont gardés');
    salir(nom);
    return redessiner();
  }
  if (r && r.status === 400) return toast(`Brouillon gardé sur cet appareil seulement : ${r.body.erreur}`);
  if (!r || !r.ok) return planifier(nom, REESSAI);
  if (r.body.partie && f.retouches === retouches) return dejaPartie(nom, r); // son envoi était arrivé, sans que sa réponse revienne
  Object.assign(f, { version: rien ? 0 : r.body.version || f.version, confirme: Date.now() });
  if (f.retouches !== retouches) return salir(nom); // écrit pendant l'envoi
  f.sale = false;
  garder(f.id, null);
}

const enregistrerTout = () => { for (const nom of Object.keys(fiches)) enregistrer(nom); };
document.addEventListener('visibilitychange', () => { if (document.hidden) enregistrerTout(); });
window.addEventListener('pagehide', enregistrerTout);

async function relireBrouillons() { // ceux du service ; ce qui n'est pas encore confirmé ici, ou ouvert, ne bouge pas
  const debut = Date.now(), r = await api('brouillons').catch(() => null);
  if (!r || !r.ok || !r.body.brouillons) return;
  const la = new Set(r.body.brouillons.map((x) => x.id)), ouvert = (nom) => !!F && F.nom === nom;
  for (const x of r.body.brouillons) {
    const nom = nomDe(x.id), f = fiches[nom];
    if (enDepart(x.id) || f && (f.sale || f.route || f.version >= x.version || ouvert(nom))) continue;
    if (f) oublier(nom);
    creer(x);
  }
  for (const nom of Object.keys(fiches)) {
    const f = fiches[nom];
    if (f.version && !la.has(f.id) && !f.sale && !f.route && !(f.confirme > debut) && !ouvert(nom)) oublier(nom); // lancé ou supprimé ailleurs
  }
  redessiner();
}

export function reprendreBrouillons() { // à l'ouverture de la page : ce que le service n'a pas reçu
  for (const x of Object.values(lu(GARDES) || {})) {
    const nom = creer(x);
    fiches[nom].sale = true;
    enregistrer(nom);
  }
}

// ── Ouvrir, supprimer, montrer ────────────────────────────────────────────────────────────────

const redessiner = () => { if (F && fiches[F.nom]) renderConv(); };

let montree = ''; // la dernière saisie d'une tâche neuve qu'il a eue sous les yeux
export const laissee = () => fiches[montree]; // partie ou retirée : rien
function aller(nom) {
  montree = nom;
  openBranch(nom, 'conversation');
  setTimeout(() => {
    const t = $('#c-msg'), a = document.activeElement;
    if (!F || F.nom !== nom || !t || (a && a.matches('textarea,input'))) return;
    t.focus({ preventScroll: true });
    t.setSelectionRange(t.value.length, t.value.length);
  }, 320);
}

export function ouvrirNeuf(texte = '', plus = {}) { // sur l'habitude du compte. Ce qui était commencé est dans la liste, et la réponse le dit
  for (const nom of Object.keys(fiches)) if (vide(nom) && !fiches[nom].sale) oublier(nom);
  const commences = Object.keys(fiches).length > 0;
  aller(creer({ texte, ...plus })); // `texte` : celui d'une adresse (adresse.js). Montré, il ne s'enregistre qu'une fois touché
  relireBrouillons();
  return commences;
}

export const reprendre = (nom) => { if (fiches[nom]) aller(nom); };

let jete = null; // le dernier supprimé, le temps d'« Annuler »

export function supprimer(nom, muet) {
  const f = fiches[nom];
  if (!f) return;
  const x = { ...contenu(nom), id: f.id, maj: f.maj, cle: f.cle }, route = f.route || Promise.resolve(); // un enregistrement en route le ferait renaître
  oublier(nom);
  const fini = route.then((r) => post('brouillon-retirer', { id: x.id, version: num(r && r.ok && r.body.version) || f.version })).then((r) => {
    if (r.status === 409 && r.body.brouillon) { creer(r.body.brouillon); redessiner(); } // retouché sur un autre appareil : celui-là reste
  }).catch(() => null);
  if (muet) return;
  jete = { x, fini };
  toast('Brouillon supprimé', ['annuler-brouillon', 'Annuler']);
  redessiner();
}

export async function annulerSuppression() {
  if (!jete) return;
  const { x, fini } = jete;
  jete = null;
  toast('Brouillon rétabli');
  await fini;
  const nom = creer({ ...x, id: '', version: 0 });
  salir(nom);
  redessiner();
}

const premiereLigne = (texte) => sansDepart(texte).split('\n')[0].slice(0, 160);

export function brouillonsHtml() { // les autres, le dernier touché d'abord
  const noms = Object.keys(fiches).filter((n) => n !== F.nom && !vide(n)).sort((a, b) => fiches[b].maj - fiches[a].maj);
  if (!noms.length) return '';
  return `<section class="brouillons"><h4>Brouillons</h4>${noms.map((nom) => {
    const f = fiches[nom], n = jointesDe(nom).length, titre = f.titre.trim() || premiereLigne(drafts[nom]) || jointesDe(nom)[0].origine || 'Image';
    return `<div class="brouillon"><button data-brouillon="${nom}"><b>${esc(titre)}</b><span>${esc([f.discuter && 'Discussion', rel(f.maj), PRETS.length > 1 && accountName(compteDuBrouillon(nom)), n ? plural(n, 'fichier') : ''].filter(Boolean).join(' · '))}</span></button><button data-jeter="${nom}" aria-label="Supprimer le brouillon">×</button></div>`;
  }).join('')}</section>`;
}

export function changerCompte(nom, c) {
  provisoires[nom].tache.compte = c;
  localStorage.setItem(COMPTE, c);
  regler(nom);
  noter(nom);
  renderComposer(provisoires[nom], true);
}

document.addEventListener('input', (e) => { if (e.target.id === 't-titre' && F && fiches[F.nom]) { fiches[F.nom].titre = e.target.value; noter(F.nom); } });

// ── Partir ────────────────────────────────────────────────────────────────────────────────────

export function partir(nom) { // tout ce qu'il faut pour le lancer, et pour le rendre s'il ne part pas ; la saisie se vide
  const f = fiches[nom], x = { ...contenu(nom), id: f.id, version: f.version, cle: f.cle || hasard(), route: f.route }; // route : un enregistrement pas encore confirmé
  clearTimeout(f.minuterie);
  garder(f.id, null);
  delete fiches[nom]; // sa branche reste, le temps que la fiche ouverte devienne celle de la tâche
  drafts[nom] = '';
  jointesDe(nom).length = 0;
  return x;
}

export function revenir(x) { // pas lancé : il reprend sa place, sous le même identifiant ; rend son nom
  const nom = creer(x); // avec sa clé : le même envoi, refait tel quel, ne lancera pas une seconde tâche
  salir(nom);
  enregistrer(nom);
  return nom;
}

// ── Confier à une tâche déjà en cours ─────────────────────────────────────────────────────────

export function sujetHtml(nom) { // une ligne, seulement si ça ressemble vraiment ; Envoyer reste libre
  const f = fiches[nom], b = f && sujetProche(sansDepart(drafts[nom]), f.ecartes);
  if (!b) return '';
  const numero = b.pr ? `#${num(b.pr.numero)}` : '', ecrire = canWrite(b);
  return `<div class="sujet"><button data-${ecrire ? 'confier' : 'branch'}="${esc(b.nom)}"><b>${ecrire ? (numero ? `Écrire dans ${numero}` : 'Écrire à la tâche') : `Voir ${numero || 'la tâche'}`}</b><span>${esc(titleOf(b))}</span></button><button data-ecarter="${esc(b.nom)}" aria-label="Écarter">×</button></div>`;
}

export function ecarter(cible) {
  fiches[F.nom].ecartes.push(cible);
  renderComposer(provisoires[F.nom]);
}

const confies = {}; // { branche: { nom du brouillon, son texte, son état } } : il reste dans la liste tant que le message n'est pas parti
const etatDe = (nom) => JSON.stringify(contenu(nom));

export function confierBrouillon(cible) {
  const nom = F.nom, texte = (drafts[nom] || '').trim(), pieces = jointesDe(nom);
  if (!fiches[nom]) return;
  if (pieces.some((x) => !x.nom)) return toast('Fichier en cours d’envoi');
  const deja = (drafts[cible] || '').trim(), siennes = jointesDe(cible);
  siennes.push(...pieces.filter((x) => !siennes.some((y) => y.nom === x.nom)));
  confies[cible] = { nom, texte, etat: etatDe(nom) };
  openBranch(cible, 'conversation');
  ecrireDans(deja && deja !== texte ? `${deja}\n\n${texte}` : texte);
}

export function confie(cible, message) { // ce message est parti : le brouillon qu'il portait n'a plus lieu d'être, sauf retouché depuis
  const x = confies[cible];
  if (!x || !message.includes(x.texte)) return;
  delete confies[cible];
  if (fiches[x.nom] && etatDe(x.nom) === x.etat) supprimer(x.nom, true);
}
