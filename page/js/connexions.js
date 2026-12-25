// Le volet « Comptes » des réglages : ceux que l'outil fait travailler, rangés par connecteur (Claude, ChatGPT, Mistral, Gemini, et
// ceux que l'installation déclare), et GitHub. En ajouter, les nommer, dire ce qu'une tâche y prend sans choix, s'y connecter. Le programme officiel de chacun fait la
// connexion ; la page montre le lien et le code qu'il donne, et lui passe celui qu'il demande de recoller. Mistral et un connecteur déclaré
// se connectent dans un terminal : la page dit la commande. Puis, pour qui en a un, le serveur des sessions ouvertes depuis l'app de l'éditeur.
import { $, busy, esc, fail, num, toast } from './base.js';
import { marque } from './conso.js';
import { ICON } from './icones.js';
import { court, modelesDe } from './modele.js';
import { recharger, refaire } from './parametres.js';
import { CONNECTEURS, EFFORTS, reflechit } from './reglages.js';
import { api, post } from './reseau.js';
import { cap, dayMonth, plural, taille } from './textes.js';

const GITHUB = 'github', chez = (x) => (x.genre === GITHUB ? 'GitHub' : (CONNECTEURS[x.genre] || {}).nom || x.genre);
const SUIVI = 2000, BIENTOT = 7 * 86400; // ms entre deux regards sur une connexion en cours ; s avant une fin qui se dit

let lus = null, demande = '', suivi = null; // les comptes ; celui dont on demande confirmation ; le prochain regard
let aFermer = ''; // celui dont on demande s'il faut vraiment fermer les sessions de l'app
let fiche = ''; // celui qu'on nomme : son identifiant, « + » et son connecteur pour un de plus, « - » et lui quand on demande s'il part vraiment
const ouverts = () => $('#connexions');
const compte = (id) => (lus || []).find((x) => x.id === id);
const enCours = (x) => x.en_cours && ['depart', 'attente', 'verifie'].includes(x.en_cours.etat);

function etatDe(x) { // [le point, le mot]
  if (x.absent) return ['gris', 'Programme absent de la machine'];
  if (x.inconnu) return ['gris', x.commande ? 'Se connecte dans un terminal' : 'État inconnu'];
  if (!x.connecte) return ['ko', x.commande ? 'Pas connecté : à faire dans un terminal' : 'Pas connecté'];
  const fin = x.fin && x.fin - Date.now() / 1000 < BIENTOT ? `expire le ${dayMonth(x.fin)}` : '';
  return ['', [x.genre === 'claude' ? `Claude ${cap(x.offre || '')}`.trim() : x.offre === 'clé d\'API' ? 'Connecté par une clé d\'API' : x.qui ? '' : 'Connecté', x.qui, fin].filter(Boolean).join(' · ')];
}

const lien = (c, x, cls = '') => `<a class="btn ${cls}" href="${esc(c.lien)}" target="_blank" rel="noopener noreferrer">Ouvrir ${esc(chez(x))} ${ICON.ext}</a>`;
const annuler = (x) => `<button class="btn sec" data-abandonner="${esc(x.id)}">Annuler</button>`;
const attend = (mot) => `<div class="suivi" role="status"><span class="tourne"></span>${mot}</div>`;

function pasDe(x) { // ce qu'il reste à faire pour ce compte
  const c = x.en_cours;
  if (demande === x.id) return `<div class="pas"><p>La connexion actuelle à ${esc(chez(x))} s'efface dès le départ.</p><div class="actions"><button class="btn" data-confirmer="${esc(x.id)}">Continuer</button>${annuler(x)}</div></div>`;
  if (!c) return x.commande && !x.connecte && !x.absent ? `<div class="pas"><p>Sur la machine, dans un terminal :</p><div class="court"><code>${esc(x.commande)}</code><button class="btn sec sm" data-copier="${esc(x.commande)}">Copier</button></div></div>` : '';
  if (c.etat === 'ratee') return `<div class="pas refus" role="alert">${esc(c.erreur)}</div>`;
  if (c.etat === 'depart') return `<div class="pas">${attend('Demande du lien')}<div class="actions">${annuler(x)}</div></div>`;
  if (c.etat === 'verifie') return `<div class="pas">${attend('Vérification')}</div>`;
  if (c.etat !== 'attente') return '';
  if (c.a_recoller) return `<div class="pas"><p>Le compte ouvert dans ton navigateur sera connecté. ${esc(chez(x))} te donne ensuite un code à coller ici.</p>${lien(c, x)}
    <input id="recolle" aria-label="Code donné par ${esc(chez(x))}" placeholder="Code" autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false" enterkeyhint="done">
    <div class="actions"><button class="btn" data-recoller="${esc(x.id)}">Valider</button>${annuler(x)}</div></div>`;
  return `<div class="pas"><p>Copie ce code, puis donne-le à ${esc(chez(x))}.</p><div class="court"><b>${esc(c.code)}</b><button class="btn sec sm" data-copier="${esc(c.code)}">Copier</button></div>
    ${lien(c, x)}${attend('En attente de ta confirmation')}<div class="actions">${annuler(x)}</div></div>`;
}

// Ce qu'une tâche y prend sans choix. Hors de Claude, le programme sait aussi choisir seul ; sans liste de modèles, il le fait toujours.
const defautDit = ({ modele, effort }) => [modele && court(modele), EFFORTS[effort] && `réflexion ${EFFORTS[effort].toLowerCase()}`].filter(Boolean).join(', ');

function defautHtml(x) {
  const { modele, effort } = x.defaut, seul = x.genre === 'claude' ? [] : [['', `${CONNECTEURS[x.genre].agent} choisit`]], offre = modelesDe(x.id);
  const liste = (nom, cle, choix, pris) => `<label>${nom} par défaut<select id="r-${cle}-${esc(x.id)}">${[...seul, ...choix].map(([v, dit]) =>
    `<option value="${esc(v)}"${v === pris ? ' selected' : ''}>${esc(dit)}</option>`).join('')}</select></label>`;
  const modeles = [...new Set([...offre, modele])].filter(Boolean).map((m) => [m, court(m)]); // un nom complet écrit dans le fichier n'est pas dans l'offre
  return `<div class="champs">${offre.length ? liste('Modèle', 'modele', modeles, modele) : ''}${reflechit(x.genre) ? liste('Réflexion', 'effort', Object.entries(EFFORTS), effort) : ''}</div>`;
}

// Régler un compte : son nom, le sigle qui le montre partout, et ce qu'une tâche y prend. Un compte de plus se connecte ensuite, comme les autres.
function ficheHtml(cle, x) {
  if (fiche === `-${cle}`) return `<div class="pas"><p>${esc(x.nom)} quitte la page, avec ses conversations. Son dossier reste sur la machine, connecté comme il l'est.</p><div class="actions"><button class="btn ko" data-regler="compte-retirer" data-id="${esc(cle)}">Retirer</button><button class="btn sec" data-regler="compte-fermer">Annuler</button></div></div>`;
  if (fiche !== cle) return '';
  return `<div class="pas"><div class="champs"><label>Nom<input id="r-nom-${esc(cle)}" maxlength="40" value="${esc(x.nom || '')}" autocomplete="off" enterkeyhint="next"></label>
      <label class="bref">Sigle<input id="r-sigle-${esc(cle)}" maxlength="3" value="${esc(x.sigle || '')}" autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false" enterkeyhint="done"></label></div>${x.defaut ? defautHtml(x) : ''}
    <div class="actions"><button class="btn" data-regler="compte-garder" data-id="${esc(cle)}">${x.nom ? 'Enregistrer' : 'Ajouter'}</button><button class="btn sec" data-regler="compte-fermer">Annuler</button></div>
    ${x.retirable ? `<button class="retirer" data-regler="compte-ouvrir" data-id="-${esc(cle)}">Retirer ce compte</button>` : ''}</div>`;
}

function raccordHtml(x) {
  const [point, mot] = etatDe(x), libre = !x.absent && !x.commande && !enCours(x) && demande !== x.id && ![x.id, `-${x.id}`].includes(fiche);
  return `<div class="raccord"><div class="rang"><span class="dot ${point}"></span>${marque(x.id)}<span class="grow"><b>${esc(x.nom)}</b><small class="${point === 'ko' ? 'ko' : ''}">${esc(mot)}</small>${x.defaut && defautDit(x.defaut) ? `<small>Par défaut : ${esc(defautDit(x.defaut))}</small>` : ''}</span>
      ${x.genre === GITHUB ? '' : `<button class="icon-btn" data-regler="compte-ouvrir" data-id="${esc(x.id)}" aria-label="Régler ${esc(x.nom)}">${ICON.crayon}</button>`}
      ${libre ? `<button class="btn ${x.connecte ? 'sec ' : ''}sm" data-connecter="${esc(x.id)}">${x.connecte ? 'Reconnecter' : 'Connecter'}</button>` : ''}</div>${ficheHtml(x.id, x)}${fiche === x.id ? '' : pasDe(x)}</div>`;
}

function connecteurHtml([genre, c]) { // un connecteur, ses comptes, et de quoi en relier un de plus
  const absent = `${esc(c.agent)} n'est pas sur la machine`;
  const plus = c.pret === false ? (c.installer ? `<a class="relier" href="${esc(c.installer)}" target="_blank" rel="noopener noreferrer">${absent} ${ICON.ext}</a>` : `<span class="relier">${absent}</span>`)
    : fiche === `+${genre}` ? ficheHtml(fiche, {}) : `<button class="relier" data-regler="compte-ouvrir" data-id="+${esc(genre)}">${ICON.plus}Ajouter un compte</button>`;
  return `<section class="bloc"><h4>${esc(c.nom)}<small>${esc(c.agent)}</small></h4>${lus.filter((x) => x.genre === genre).map(raccordHtml).join('')}${plus}</section>`;
}

// Ouvrir une session depuis l'app de l'éditeur demande un serveur allumé, un par compte : le garder ou non se choisit, pour ce projet.
const ouvertes = (n) => `${plural(n, 'session')} ouverte${n > 1 ? 's' : ''}`;

function serveurDit(x) {
  const s = x.serveur;
  if (!s.voulu) return s.tourne ? 'S\'éteint' : 'Éteint';
  if (!s.tourne) return x.connecte ? 'Arrêté : « Oui » le relance' : 'Arrêté : connecte d\'abord ce compte';
  return ['Allumé', s.memoire && `${taille(s.memoire / 1048576)} en ce moment`, s.sessions && ouvertes(s.sessions)].filter(Boolean).join(' · ');
}

function serveurHtml(x) {
  const s = x.serveur, app = `l'app ${esc(chez(x))}`, geste = (voulu) => `data-regler="serveur" data-id="${esc(x.id)}" data-voulu="${voulu ? 1 : ''}"`;
  const choix = (dit, voulu) => `<button id="app-${voulu ? 'oui' : 'non'}-${esc(x.id)}" ${geste(voulu)} aria-pressed="${s.voulu === voulu}">${dit}</button>`;
  const les = s.sessions > 1 ? `les ${num(s.sessions)} sessions ouvertes` : 'la session ouverte';
  return `<div class="raccord"><div class="rang serveur">${marque(x.id)}<span class="grow"><b>${esc(x.nom)}</b><small class="${s.voulu && !s.tourne ? 'ko' : ''}">${esc(serveurDit(x))}</small></span>
      <div class="seg" role="group" aria-label="Sessions depuis ${app}, ${esc(x.nom)}">${choix('Oui', true)}${choix('Non', false)}</div></div>
    ${aFermer === x.id ? `<div class="pas" role="alert"><p>L'éteindre ferme ${les} depuis ${app}. Leur travail reste sur la machine : écris à leur tâche, sur cette page, pour les reprendre.</p>
      <div class="actions"><button class="btn ko" ${geste(false)} data-vues="${num(s.sessions)}">Éteindre</button><button class="btn sec" data-regler="serveur-garder">Annuler</button></div></div>` : ''}</div>`;
}

function appHtml([genre, c]) {
  const siens = lus.filter((x) => x.genre === genre && x.serveur);
  return !siens.length ? '' : `<section class="bloc"><h4>Sessions depuis l'app ${esc(c.nom)}</h4>${siens.map(serveurHtml).join('')}
    <p class="note">Oui : tu peux aussi ouvrir une session depuis l'app ${esc(c.nom)}, un secours si cette page ne répond plus. Un serveur reste allumé pour cela, et garde de la mémoire en permanence. Les tâches lancées d'ici n'en ont pas besoin. Ce choix ne vaut que pour ce projet.</p></section>`;
}

export async function reglerServeur(btn) {
  const x = compte(btn.dataset.id), voulu = !!btn.dataset.voulu, vues = num(btn.dataset.vues);
  if (!voulu && x.serveur.sessions > vues) { aFermer = x.id; return rendre(); } // ce qui serait coupé se dit d'abord
  const r = await busy(btn, voulu ? 'Oui' : 'Non', () => post('serveur', { compte: x.id, voulu, sessions: vues }).catch(() => null));
  aFermer = r && r.status === 409 && r.body.sessions ? x.id : ''; // une session ouverte entre-temps : la question revient, avec le bon nombre
  if (r && r.ok) x.serveur = r.body.serveur;
  else if (aFermer) x.serveur.sessions = r.body.sessions;
  else { fail(cap((r && r.body.erreur) || 'Service injoignable')); return lire(); }
  rendre();
}

export function garderServeur() {
  aFermer = '';
  rendre();
}

function rendre() {
  if (!ouverts()) return;
  const github = (lus || []).filter((x) => x.genre === GITHUB);
  const h = !lus ? attend('Lecture des comptes')
    : Object.entries(CONNECTEURS).map(connecteurHtml).join('') + Object.entries(CONNECTEURS).map(appHtml).join('') + (github.length ? `<section class="bloc"><h4>GitHub<small>les dépôts et leurs PR</small></h4>${github.map(raccordHtml).join('')}</section>` : '');
  if (h !== rendre.html) refaire(ouverts(), rendre.html = h); // le code qu'on est en train de coller n'est pas effacé
}

async function lire() {
  const r = await api('connexions').catch(() => null);
  if (!ouverts()) return;
  if (!r || !r.ok) return fail((r && r.body.erreur) || 'Service injoignable');
  lus = r.body.comptes;
  rendre();
  regarder();
}

export function montrerComptes(corps) { // le volet s'ouvre (parametres.js)
  demande = fiche = aFermer = rendre.html = '';
  corps.innerHTML = `<div id="connexions"></div>
    <section class="bloc"><h4>Affichage</h4><div class="rang"><span class="grow"><b>Organiser la page</b><small>Taille et place des blocs, sur cet écran</small></span><button class="btn sec sm" data-act="organiser">Organiser</button></div></section>`;
  rendre();
  lire();
}

export function ouvrirCompte(btn) {
  fiche = btn.dataset.id;
  rendre();
  $(`[id="r-nom-${CSS.escape(fiche)}"]`)?.focus({ preventScroll: true });
}

export function fermerCompte() {
  fiche = '';
  rendre();
}

export async function garderCompte(btn) {
  const { id } = btn.dataset, neuf = id.startsWith('+'), dits = {};
  for (const k of ['nom', 'sigle', 'modele', 'effort']) { const el = $(`[id="r-${k}-${CSS.escape(id)}"]`); if (el) dits[k] = el.value.trim(); } // pas de liste de modèles, ou un compte de plus : rien à en dire
  const r = await busy(btn, neuf ? 'Ajout' : 'Enregistrement', () => post('compte', { ...dits, ...(neuf ? { connecteur: id.slice(1) } : { id }) }).catch(() => null));
  if (!r || !r.ok) return fail((r && r.body.erreur) || 'Service injoignable');
  recharger('comptes'); // les comptes sont dans ce que la page a chargé : elle le relit
}

export async function retirerCompte(btn) {
  const r = await busy(btn, 'Retrait', () => post('compte', { retirer: btn.dataset.id }).catch(() => null));
  if (!r || !r.ok) return fail((r && r.body.erreur) || 'Service injoignable');
  recharger('comptes');
}

// Le sigle se propose d'après le nom, tant qu'on n'y a pas touché : « Compte perso 1 » → « Cp1 ».
const initiales = (nom) => { const mots = nom.match(/[\p{L}\p{N}]+/gu) || []; return (mots.length > 1 ? mots.map((m) => m[0]).join('') : mots[0] || '').slice(0, 3); };
document.addEventListener('input', (e) => {
  const cle = /^r-(nom|sigle)-(\+.+)$/.exec(e.target.id || '');
  if (!cle) return;
  const sigle = $(`[id="r-sigle-${CSS.escape(cle[2])}"]`);
  if (cle[1] === 'sigle') sigle.dataset.choisi = sigle.value ? '1' : '';
  else if (!sigle.dataset.choisi) sigle.value = initiales(e.target.value);
});

// Tant qu'une connexion attend, la page regarde où elle en est ; fiche fermée, elle s'arrête, et reprend à la prochaine ouverture.
function regarder() {
  clearTimeout(suivi);
  if (!(lus || []).some(enCours)) return;
  suivi = setTimeout(async () => {
    if (!ouverts()) return;
    for (const x of lus.filter(enCours)) {
      const r = await api(`connexions/${x.id}`).catch(() => null);
      if (r && r.ok && enCours(x)) poser(x, r.body.connexion);
    }
    regarder();
  }, SUIVI);
}

function poser(x, connexion) {
  x.en_cours = connexion;
  if (connexion && connexion.etat === 'faite') {
    toast(`${x.nom} : connecté`);
    x.en_cours = null;
    lire();
  }
  rendre();
}

async function envoyer(id, plus) {
  const x = compte(id), r = await post('connecter', { compte: id, ...plus }).catch(() => null);
  if (!r || !r.ok) { fail((r && r.body.erreur) || 'Service injoignable'); return false; }
  if (x) poser(x, r.body.connexion);
  regarder();
  return true;
}

export function seConnecter(id, btn) {
  const x = compte(id);
  if (!x) return;
  if (x.coupe && x.connecte) { demande = id; return rendre(); }
  return busy(btn, 'Départ', () => envoyer(id));
}

export function confirmer(id) {
  demande = '';
  return envoyer(id);
}

export function abandonner(id) {
  if (demande === id) { demande = ''; return rendre(); }
  return envoyer(id, { annuler: true });
}

export function recoller(id, btn) {
  const code = $('#recolle').value.trim();
  if (!code) return $('#recolle').focus();
  return busy(btn, 'Vérification', () => envoyer(id, { code }));
}

export async function copierCode(code) {
  try { await window.navigator.clipboard.writeText(code); toast('Code copié'); } catch { toast('Copie impossible : sélectionne le code'); }
}

document.addEventListener('keydown', (e) => {
  if (e.key !== 'Enter' || e.isComposing) return;
  const geste = e.target.id === 'recolle' ? '[data-recoller]' : /^r-(nom|sigle)-/.test(e.target.id || '') ? '[data-regler="compte-garder"]' : '';
  if (geste) { e.preventDefault(); $(geste)?.click(); }
});
