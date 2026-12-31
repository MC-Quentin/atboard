// Changer la mémoire du projet depuis la page : retoucher une note, trancher ce que proposent les tâches, garder leurs décisions, épingler ;
// et d'où vient chaque passage (atboard/memoire/ ; les lire : memoire.js). Rien ne part sans que la différence ait été montrée, puis
// confirmée. Si la branche a bougé entre-temps, rien ne part, on le dit, et la différence se refait.
import { CACHES, franc } from './attente.js';
import { $, busy, esc, fail, num, toast } from './base.js';
import { branchByName } from './branches.js';
import { lu } from './brouillons.js';
import { D } from './etat.js';
import { openBranch } from './fiche.js';
import { md } from './markdown.js';
import { I, P, TROP, aller, arriver, charger, commitHtml, dehors, encore, lire, nomDeTache, noteDe, montrerNote, ouvrirVue, pied, raison, refaire, relierPar, retour, tourner, versNote, vue } from './memoire.js';
import { attendre } from './parametres.js';
import { BRANCHE, TOUJOURS_PR, cle } from './reglages.js';
import { post } from './reseau.js';
import { drafts } from './saisie.js';
import { cap, dayMonth, plural, rel } from './textes.js';

let E = null; // le texte qu'on écrit : { chemin (ou dossier et titre), texte, avant, tache }
let C = null; // ce qui se montre avant de se confirmer : la réponse du service, et sa `sorte` (SORTES)
let enDiff = true;

const attributs = (dit) => Object.entries(dit).map(([k, v]) => ` data-${k}="${esc(v)}"`).join('');
export const bouton = (geste, mot, dit = {}, classe = 'btn sec sm') => `<button class="${classe}" data-memoire="${geste}"${attributs(dit)}>${mot}</button>`;
const envoyer = async (route, dit) => (await post(`memoire/${route}`, dit).catch(() => null)) || { ok: false, status: 0, body: {} };
const rate = (r) => fail(cap(raison(r)));

// ── Ce qui est écrit et pas encore posé reste dans ce navigateur ───────────────

const TEXTES = cle('memoire-textes'), GARDES = 8;
const textes = () => lu(TEXTES) || {};
const cleDe = (x) => x.chemin || `+${x.tache}`;
export const commence = (chemin) => textes()[chemin];

function garder(x, oublie) {
  const autres = Object.entries(textes()).filter(([k]) => k !== cleDe(x)).slice(1 - GARDES);
  try { localStorage.setItem(TEXTES, JSON.stringify(Object.fromEntries(oublie ? autres : [...autres, [cleDe(x), x]]))); } catch { /* plus de place : le texte reste à l'écran */ }
}

// ── Écrire ────────────────────────────────────────────────────────────────────

function ecrire() {
  const neuve = !E.chemin, repris = !!commence(cleDe(E));
  ouvrirVue(`<div class="kicker">${neuve ? 'Nouvelle note' : esc(E.chemin)}</div><h3 id="sheet-title">${esc(neuve ? 'Décisions à garder' : noteDe(E.chemin).titre)}</h3>`,
    `${E.tache ? `<p class="note">Cette note ira dans le dépôt : tous ceux qui le lisent la liront.</p>` : ''}
    ${neuve ? `<div class="pas"><div class="champs"><label>Nom<input data-note="titre" maxlength="120" autocomplete="off" value="${esc(E.titre)}"></label><label>Dossier<select data-note="dossier">${((P && P.lieux) || [E.dossier]).map((d) =>
    `<option value="${esc(d)}"${d === E.dossier ? ' selected' : ''}>${esc(d || 'À la racine')}</option>`).join('')}</select></label></div></div>` : ''}
    <textarea class="mem-ecrire" data-note="texte" aria-label="Texte de la note" spellcheck="true"></textarea>${repris ? `<div class="actions">${bouton('abandonner', 'Abandonner ce texte')}</div>` : ''}`);
  $('.mem-ecrire').value = E.texte;
  pied(bouton('voir', 'Voir la différence', {}, 'btn'));
}

document.addEventListener('input', (e) => {
  const champ = E && e.target.dataset && e.target.dataset.note;
  if (!champ) return;
  E[champ] = e.target.value;
  garder(E);
});

async function modifier(btn) {
  const { chemin } = btn.dataset, deja = commence(chemin);
  if (!deja) {
    const r = await busy(btn, '', () => lire(`brute?chemin=${encodeURIComponent(chemin)}`));
    if (!r.ok) return rate(r);
    E = { chemin, texte: r.body.texte, avant: r.body.avant };
  } else E = deja;
  return aller(ecrire);
}

function abandonner() {
  garder(E, true);
  E = null;
  toast('Texte abandonné');
  return retour();
}

const cible = () => (E.chemin ? { chemin: E.chemin, texte: E.texte } : { dossier: E.dossier, titre: E.titre, texte: E.texte });

async function comparer(btn) { // vrai : C est à montrer
  const r = await busy(btn, 'Un instant', () => envoyer('comparer', cible()));
  if (!r.ok) return rate(r);
  C = { ...r.body, sorte: 'texte', depasse: E.avant !== r.body.avant };
  enDiff = true;
  return true;
}

// ── Avant de confirmer : ce qui changerait ────────────────────────────────────

const SORTES = { texte: ['poser', `Poser sur ${BRANCHE}`], correction: ['corriger', `Poser sur ${BRANCHE}`], tache: ['accepter', 'Accepter'] };
const VERT = 'en vert, ce qui s\'ajoute ; en rouge, ce qui s\'en va';

function ligneHtml([signe, texte]) {
  if (signe === '@') return '<hr>';
  const balise = { '+': 'ins', '-': 'del' }[signe] || 'span';
  return `<${balise}>${franc(texte) || ' '}</${balise}>`;
}

function motsDe(x) {
  const dit = x.geste === 'ajoute' ? `Cette note n'est pas encore dans ${BRANCHE}.` : x.geste === 'retire' ? 'La tâche retire cette note. La voici telle qu\'elle est aujourd\'hui.'
    : x.empeche ? `Ce que la tâche y change : ${VERT}.` : `La note d'aujourd'hui, une fois changée : ${VERT}.`;
  return `${dit}${x.empeche || !x.lignes.length ? '' : ` Rien n'est encore écrit : confirmer fait un commit sur ${BRANCHE}, où seul ce fichier change.`}`;
}

function doutesDe(x) {
  return [x.empeche && `Ne s'accepte pas d'ici : ${x.empeche}.`, x.coupe && !x.empeche && 'Trop de lignes changent pour être toutes montrées : rien ne peut partir d\'ici.',
    x.depasse && `${BRANCHE} a changé cette note depuis que tu as commencé : vérifie qu'aucune ligne en rouge n'est un ajout que tu n'avais pas.`,
    x.sorte === 'tache' && x.main_aussi && !x.empeche && `${BRANCHE} a changé cette note depuis : les deux changements sont réunis ici.`,
    x.refusee && 'Tu as refusé cette version. La branche de la tâche la porte encore : la fusionner l\'amènerait.',
    x.lue !== false && !enDiff && `${x.entete}${x.texte}`.search(CACHES) >= 0 && 'Ce texte contient des caractères qui ne se voient pas : « Changements » les montre.'].filter(Boolean);
}

function dessinerChange() {
  const x = C, diff = x.lue !== false && x.lignes.length > 0, brut = diff && enDiff, branche = x.branche && branchByName(x.branche);
  $('#sheet-tabs').innerHTML = diff ? `<div class="seg" role="group" aria-label="Affichage"><button aria-pressed="${enDiff}" data-memoire="affichage" data-diff="1">Changements</button><button aria-pressed="${!enDiff}" data-memoire="affichage" data-diff="">Note entière</button></div>` : '';
  vue().innerHTML = `<p class="note">${esc(motsDe(x))}</p>${doutesDe(x).map((d) => `<p class="mem-doute">${esc(d)}</p>`).join('')}${x.refusee && branche ? `<div class="actions">${bouton('dire', 'Le dire à l\'agent')}</div>` : ''}
    ${x.lue === false ? TROP : brut ? `<div class="mem-diff">${x.lignes.map(ligneHtml).join('')}</div>`
    : `${!diff && x.sorte !== 'tache' ? '<p class="empty">Rien ne change</p>' : ''}${x.entete.trim() ? `<pre class="mem-entete">${franc(x.entete.trim())}</pre>` : ''}<div class="md mem-texte">${md(x.texte, relierPar(x.liens, x.commit))}</div>`}<div class="fullsha">${esc(x.chemin)}</div>`;
  const part = !x.empeche && !x.coupe && diff && !TOUJOURS_PR;
  pied(x.sorte === 'tache' ? bouton('refuser', x.refusee ? 'Ne plus refuser' : 'Refuser', {}, 'btn sec') : '', part ? bouton('confirmer', esc(SORTES[x.sorte][1]), {}, 'btn') : '');
}

function montrerChange() { // déjà comparé
  ouvrirVue(`<div class="kicker">${C.geste === 'ajoute' ? 'Nouvelle note' : 'Ce qui changerait'}</div><h3 id="sheet-title">${esc(C.titre)}</h3>`, '');
  dessinerChange();
}

async function chercherChange(route, sorte, surtitre, chemin, plus = {}) { // demandé au service, puis montré
  const n = tourner(), tete = (titre) => `<div class="kicker">${esc(surtitre)}</div><h3 id="sheet-title">${esc(titre)}</h3>`;
  ouvrirVue(tete(noteDe(chemin).titre), attendre('Comparaison'));
  pied();
  const r = await lire(route);
  if (!encore(n)) return;
  if (!r.ok) { vue().innerHTML = '<p class="empty">Rien à comparer</p>'; fail(r.status === 404 ? 'Il n\'y a plus rien à changer ici' : cap(raison(r))); return; }
  C = { ...r.body, sorte, ...plus };
  enDiff = C.geste === 'change';
  $('#sheet-head').innerHTML = tete(C.titre);
  dessinerChange();
}

function montrerProposition(tache, chemin) {
  const x = P && P.taches.find((t) => t.tache === tache);
  return chercherChange(`proposition?tache=${encodeURIComponent(tache)}&chemin=${encodeURIComponent(chemin)}`, 'tache', x ? nomDeTache(x) : tache, chemin, { branche: x && x.branche });
}
const montrerCorrection = (chemin) => chercherChange(`correction?chemin=${encodeURIComponent(chemin)}`, 'correction', 'Correction proposée', chemin);

async function confirmer(btn) {
  const x = C, { commit, avant, chemin, tache, apres, prs } = x;
  const dit = { texte: () => ({ ...cible(), avant, tache: E.tache }), correction: () => ({ chemin, avant, prs }), tache: () => ({ tache, chemin, apres }) }[x.sorte]();
  const r = await busy(btn, 'Un instant', async () => {
    const lue = await envoyer(SORTES[x.sorte][0], { commit, ...dit });
    if (lue.ok) await charger(); // la suite se lit dans la mémoire d'après
    return lue;
  });
  if (C !== x || !vue()) return r.ok ? toast(`Posé sur ${BRANCHE}`) : undefined;
  if (r.status === 409) {
    if (x.sorte !== 'texte') await refaire();
    else if (await comparer(btn)) dessinerChange();
    return fail(`${cap(raison(r))}. Relis la différence avant de confirmer`);
  }
  if (!r.ok) return r.status ? rate(r) : fail('Pas de réponse : regarde la note avant de recommencer');
  toast(x.geste === 'retire' ? `Retirée de ${BRANCHE}` : `Posé sur ${BRANCHE}`);
  if (x.sorte !== 'texte') return retour();
  garder(E, true);
  E = null;
  return arriver(() => montrerNote(chemin));
}

async function refuser(btn) {
  const x = C, r = await busy(btn, 'Un instant', () => envoyer('refuser', { tache: x.tache, chemin: x.chemin, apres: x.apres, annuler: x.refusee }));
  if (C !== x || !vue()) return undefined;
  if (r.status === 409) { await refaire(); return rate(r); }
  if (!r.ok) return rate(r);
  x.refusee = !x.refusee;
  const siennes = (P && P.taches.find((t) => t.tache === x.tache)) || { notes: [] };
  for (const n of siennes.notes) if (n.chemin === x.chemin) n.refusee = x.refusee;
  return dessinerChange();
}

function dire() { // prêt dans la saisie, rien ne part : c'est au propriétaire de l'envoyer
  const { nom } = branchByName(C.branche), mot = `Je ne garde pas ce que tu changes dans la note ${C.chemin} : retire-le de ta branche.`;
  if (!(drafts[nom] || '').includes(mot)) drafts[nom] = [drafts[nom], mot].filter(Boolean).join('\n');
  return openBranch(nom, 'conversation');
}

async function garderQuandMeme(btn) { // une version refusée, arrivée avec sa branche
  const r = await busy(btn, '', () => envoyer('refuser', { chemin: btn.dataset.chemin, apres: btn.dataset.apres, annuler: true }));
  if (!r.ok) return rate(r);
  await charger();
  return refaire();
}

// ── Les décisions des tâches finies ───────────────────────────────────────────

const OFFERTES = 200; // les notes où les ajouter, les plus récentes

export function decisionsHtml() {
  if (!P.finies.length || !I) return '';
  const ou = [...I.notes].filter((n) => n.lue && n.statut !== 'caduc').sort((a, b) => num(b.date) - num(a.date)).slice(0, OFFERTES);
  return `<h4 class="mem-titre">Décisions de tâches finies</h4><p class="note">Ce que leur fiche a retenu. Coche ce qui mérite de durer : la page prépare la note, tu la relis avant qu'elle parte.</p>${P.finies.map((x) =>
    `<section class="bloc" data-finie="${esc(x.tache)}"><h4>${esc(cap(x.titre))}<small>${esc([x.pr ? `PR #${num(x.pr)}` : '', rel(x.t)].filter(Boolean).join(' · '))}</small></h4>
      <div class="mem-choix">${x.decisions.map((d) => `<label><input type="checkbox" value="${esc(d.id)}" checked><span>${esc(d.texte)}</span></label>`).join('')}</div>
      <div class="pas"><div class="champs"><label>Où<select><option value="">Une nouvelle note</option>${ou.map((n) => `<option value="${esc(n.chemin)}">${esc(n.titre)}</option>`).join('')}</select></label></div></div>
      <div class="actions">${bouton('preparer', 'Préparer la note', { tache: x.tache }, 'btn')}${bouton('ecarter', 'Ne rien garder', { tache: x.tache }, 'btn sec')}</div></section>`).join('')}`;
}

async function preparer(btn) {
  const { tache } = btn.dataset, box = btn.closest('[data-finie]'), chemin = $('select', box).value, deja = commence(chemin || `+${tache}`);
  if (deja && deja.tache !== tache) return fail('Tu as déjà un texte commencé sur cette note : pose-le, ou abandonne-le');
  if (deja) { E = deja; return aller(ecrire); }
  const points = [...box.querySelectorAll('input')].filter((x) => x.checked).map((x) => x.value);
  const r = await busy(btn, 'Un instant', () => envoyer('preparer', { tache, points, chemin }));
  if (!r.ok) return rate(r);
  const { titre, dossier, texte, avant } = r.body;
  E = chemin ? { chemin, texte, avant, tache } : { chemin: '', dossier, titre, texte, avant, tache };
  return aller(ecrire);
}

async function ecarter(btn) {
  const r = await busy(btn, 'Un instant', () => envoyer('ecarter', { tache: btn.dataset.tache }));
  if (!r.ok) return rate(r);
  P.finies = P.finies.filter((x) => x.tache !== btn.dataset.tache);
  toast('Elles restent dans la fiche de la tâche');
  return refaire();
}

// ── Les épingles ──────────────────────────────────────────────────────────────

const EPINGLE = { '': 'Ne plus épingler', 1: 'Épingler pour les agents' }; // ce que fera le bouton, par `voulu`
export function epingleHtml(chemin) {
  const voulu = I && I.epingles.includes(chemin) ? '' : '1';
  return bouton('epingler', EPINGLE[voulu], { chemin, voulu });
}

export function epingleesHtml() {
  const n = I.epingles.length;
  return n ? `<section class="bloc"><h4>Épinglées<small>${n}</small></h4><ul class="mem-citee">${I.epingles.map((c) => `<li>${versNote(c, esc(noteDe(c).titre))}</li>`).join('')}</ul>
    <div class="actions">${bouton('transmis', 'Ce que reçoivent les agents', {}, 'btn sec')}</div></section>` : '';
}

async function epingler(btn) {
  const { chemin, voulu } = btn.dataset, r = await busy(btn, '', () => envoyer('epingler', { chemin, voulu: !!voulu }));
  if (!r.ok) return rate(r);
  if (I) I.epingles = r.body.epingles;
  toast(voulu ? 'Épinglée : les prochains agents la recevront' : 'Plus épinglée');
  if ($('#mem-transmis')) return refaire();
  btn.dataset.voulu = voulu ? '' : '1';
  btn.textContent = EPINGLE[btn.dataset.voulu];
  return undefined;
}

const TRANSMISE = { entiere: 'entière', coupee: 'coupée : l\'agent sait où lire la suite', nommee: 'plus de place : son nom seulement', absente: `plus dans ${BRANCHE} : pas transmise` };

async function montrerTransmis() {
  const n = tourner();
  ouvrirVue('<div class="kicker">Notes épinglées</div><h3 id="sheet-title">Ce que reçoivent les agents</h3>', attendre('Lecture des notes'));
  pied();
  const r = await lire('transmis');
  if (!encore(n)) return;
  if (!r.ok) { vue().innerHTML = '<p class="empty">Pas lisible</p>'; rate(r); return; }
  const { texte, notes, place } = r.body;
  vue().innerHTML = `<p class="note">Avec leur premier message : un agent qui commence une tâche, et celui qui en prend la suite. Une conversation qui continue ne les reçoit pas de nouveau, ni une session ouverte depuis l'app Claude. En tout, ${num(place).toLocaleString('fr-FR')} caractères au plus.</p>
    <ul class="mem-avis" id="mem-transmis">${notes.map((x) => `<li><b>${versNote(x.chemin, esc(x.titre))}</b><small>${esc([TRANSMISE[x.etat], x.caracteres ? `${num(x.caracteres).toLocaleString('fr-FR')} caractères` : ''].filter(Boolean).join(' · '))}</small>${epingleHtml(x.chemin)}</li>`).join('') || '<li>Aucune note épinglée</li>'}</ul>
    ${texte ? `<p class="note">Mot pour mot :</p><div class="msg transmis">${franc(texte)}</div>` : ''}`;
}

// ── D'où ça vient ─────────────────────────────────────────────────────────────

function origineHtml(x) { // la tâche, sa conversation si elle s'ouvre ; la PR
  if (!x) return '';
  const t = x.tache, vive = t && !t.finie && t.branche && branchByName(t.branche), titre = t && esc(cap(t.titre));
  const tache = !t ? '' : t.finie && t.nom ? `<button class="btn sec sm" data-contexte="finie" data-nom="${esc(t.nom)}">${titre}</button>` : vive ? `<button class="btn sec sm" data-onglet="conversation" data-nom="${esc(t.branche)}">${titre}</button>` : `<span>${titre}</span>`;
  const pr = x.pr ? (D && D.depot ? dehors(`${D.depot}/pull/${num(x.pr.numero)}`, `PR #${num(x.pr.numero)}`, 'btn sec sm') : `<span>PR #${num(x.pr.numero)}</span>`) : '';
  return `<div class="mem-origine">${tache}${pr}</div>`;
}

async function montrerOrigine(chemin) {
  const n = tourner();
  ouvrirVue(`<div class="kicker">Origine</div><h3 id="sheet-title">${esc(noteDe(chemin).titre)}</h3>`, attendre('Lecture de l\'histoire'));
  pied();
  const r = await lire(`origine?chemin=${encodeURIComponent(chemin)}`);
  if (!encore(n)) return;
  if (!r.ok) { vue().innerHTML = '<p class="empty">L\'origine ne se lit pas</p>'; rate(r); return; }
  const { passages, coupe, histoire, commits } = r.body;
  vue().innerHTML = `<p class="note">Chaque passage de la note d'aujourd'hui, avec la tâche et la PR qui l'ont écrit, quand on les connaît.</p>
    <ol class="mem-passages">${passages.map((x) => `<li><div>${esc(x.texte)}</div><small>${esc(`${dayMonth(x.date)} · ${x.sujet}`)}</small>${origineHtml(commits[x.sha])}</li>`).join('')}</ol>
    ${coupe ? '<p class="note">Seuls les premiers passages sont montrés.</p>' : ''}
    ${histoire.length ? `<section class="bloc"><h4>Tous ses changements</h4><ul class="mem-histoire">${histoire.map((c) => commitHtml(c, origineHtml(commits[c.sha]))).join('')}</ul></section>` : ''}<div class="fullsha">${esc(chemin)}</div>`;
}

const FAIT = { ajoute: 'ajoutée', change: 'changée', retire: 'retirée' };

let saFiche; // rouvre la fiche de la tâche dont on lit les notes : « Retour » y ramène
export async function notesDeTache(nom, fiche) { // au bas de la fiche d'une tâche finie ; rien à dire : rien ne s'ajoute
  saFiche = fiche;
  const r = await lire(`tache?nom=${encodeURIComponent(nom)}`), el = $('#mem-tache');
  if (!r.ok || !(r.body.notes || []).length || !el || el.dataset.nom !== nom) return;
  el.innerHTML = `<h4>Mémoire<small>${plural(r.body.notes.length, 'note')}</small></h4><ul class="mem-avis">${r.body.notes.map((x) => `<li>${x.presente ? versNote(x.chemin, esc(x.titre), '', 'sienne') : esc(x.titre)}<small>${FAIT[x.geste]}</small></li>`).join('')}</ul>`;
}

export const ECRITS = {
  modifier, abandonner, voir: async (btn) => { if (await comparer(btn)) aller(montrerChange); },
  affichage: (el) => { enDiff = !!el.dataset.diff; dessinerChange(); $('#sheet-tabs [aria-pressed="true"]')?.focus(); },
  comparer: (el) => { const { tache, chemin } = el.dataset; return aller(() => montrerProposition(tache, chemin)); },
  corriger: (el) => { const { chemin } = el.dataset; return aller(() => montrerCorrection(chemin)); },
  origine: (el) => { const { chemin } = el.dataset; return aller(() => montrerOrigine(chemin)); },
  sienne: (el) => { const { chemin } = el.dataset; return aller(() => montrerNote(chemin), saFiche); },
  transmis: () => aller(montrerTransmis),
  confirmer, refuser, dire, garderQuandMeme, preparer, ecarter, epingler
};
