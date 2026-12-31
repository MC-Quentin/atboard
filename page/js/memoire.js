// La mémoire du projet : ses notes, telles qu'elles sont sur la branche principale (atboard/memoire/). Ici, les lire ; ce qui les change est
// dans notes.js. Le texte d'une note ne vaut rien de plus que du texte : tout passe par `esc` ou par `md`, et un lien ne mène qu'où le
// service l'a résolu.
import { $, busy, esc, fail, num, toast } from './base.js';
import { branchByName, proprio } from './branches.js';
import { D } from './etat.js';
import { ouvrirFichier } from './explorateur.js';
import { openSheet } from './fiche.js';
import { ICON } from './icones.js';
import { md } from './markdown.js';
import { ECRITS, bouton, commence, decisionsHtml, epingleHtml, epingleesHtml } from './notes.js';
import { attendre, ouvrirReglages } from './parametres.js';
import { BRANCHE, PROJET, TOUJOURS_PR } from './reglages.js';
import { api, post } from './reseau.js';
import { dayMonth, fullDate, parseSubj, plural, rel, titleOf } from './textes.js';

const ETATS = { actif: ['Actives', 'active'], termine: ['Terminées', 'terminée'], caduc: ['Caduques', 'caduque'] };
const GESTE = { ajoute: ['ok', 'nouvelle'], change: ['acc', 'changée'], retire: ['wait', 'retirée'] };
const DEPLIEES = 40; // au-delà, les dossiers s'ouvrent au toucher
const PAUSE = 250; // ms après la dernière lettre avant de chercher
export let I = null, P = null; // les notes ; ce que proposent les tâches
let onglet = 'notes', filtre = '', demande = '', trouve = null, frappe = null;
let ici = null, pile = [], haut = 0, tour = 0; // la vue ouverte, celles d'avant ; où en était la liste ; la dernière chose demandée
const plis = new Map(); // les dossiers ouverts ou fermés à la main

export const vue = () => ($('#sheet-root').hidden ? null : $('#memoire-vue'));
export const tourner = () => ++tour; // ce qui a été demandé avant n'a plus à s'afficher
export const encore = (n) => n === tour && !!vue();
export const lire = async (route) => (await api(`memoire/${route}`).catch(() => null)) || { ok: false, body: {} };
export const raison = (r) => r.body.erreur || 'service injoignable';
export const noteDe = (chemin) => (I && I.notes.find((n) => n.chemin === chemin)) || { chemin, titre: chemin };
const dossierDe = (chemin) => chemin.split('/').slice(0, -1).join(' / ');
const github = (chemin, commit) => (D && D.depot ? `${D.depot}/blob/${commit}/${chemin.split('/').map(encodeURIComponent).join('/')}` : '');
export const dehors = (href, libelle, classe = '') => `<a${classe ? ` class="${classe}"` : ''} href="${esc(href)}" target="_blank" rel="noopener">${libelle}</a>`;
export const versNote = (chemin, libelle, classe = '', geste = 'ouvrir') => `<a${classe ? ` class="${classe}"` : ''} href="#" data-memoire="${geste}" data-chemin="${esc(chemin)}">${libelle}</a>`;

// ── À vérifier ────────────────────────────────────────────────────────────────

// Le service relève ce que les notes disent des PR ; la page sait lesquelles sont fusionnées.
const aVerifier = () => (I ? [...I.avis, ...I.prs.filter((x) => D && D.fusions && D.fusions[x.numero]).map((x) => ({ ...x, genre: 'pr' }))] : []);
const DITS = {
  chemin: (x) => `<code>${esc(x.quoi)}</code> est cité, et n'est plus dans ${esc(BRANCHE)}`,
  note: (x) => `<code>${esc(x.quoi)}</code> mène à une note absente`,
  fichier: (x) => `<code>${esc(x.quoi)}</code> mène à un fichier absent`,
  pr: (x) => `La PR #${num(x.numero)} y est dite ${x.dit === 'brouillon' ? 'en brouillon' : 'ouverte'} ; GitHub la donne fusionnée<small>« ${esc(x.phrase)} »</small>${x.sur && !TOUJOURS_PR ? bouton('corriger', 'Voir la correction', { chemin: x.chemin }) : ''}`,
  refus: (x) => `La version que tu avais refusée, proposée par « ${esc(x.quoi)} », est arrivée dans ${esc(BRANCHE)}${bouton('garderQuandMeme', 'La garder', { chemin: x.chemin, apres: x.apres })}`
};
const avisHtml = (liste) => `<ul class="mem-avis">${liste.map((x) => `<li>${DITS[x.genre](x)}</li>`).join('')}</ul>`;

function parNote(liste) {
  const notes = new Map();
  for (const x of liste) notes.set(x.chemin, [...(notes.get(x.chemin) || []), x]);
  return notes;
}

function verifierHtml() {
  const notes = [...parNote(aVerifier())];
  return `<p class="note">Ce qui a peut-être vieilli. À toi de juger : une note peut citer exprès ce qui n'existe plus.${I.avis_coupes ? ' Seuls les premiers sont montrés.' : ''}</p>${notes.map(([chemin, liste]) =>
    `<section class="bloc"><h4>${versNote(chemin, esc(noteDe(chemin).titre))}</h4>${avisHtml(liste)}</section>`).join('') || '<p class="empty">Rien à vérifier</p>'}`;
}

// ── Les notes ─────────────────────────────────────────────────────────────────

function noteHtml(n, avis, extrait) {
  const statut = n.statut !== 'actif' ? `<span class="chip">${ETATS[n.statut][1]}</span>` : '', doute = avis.has(n.chemin) ? '<span class="chip wait">à vérifier</span>' : '';
  return `<li><button data-memoire="ouvrir" data-chemin="${esc(n.chemin)}"><b>${esc(n.titre)}</b>${extrait || n.description ? `<span>${esc(extrait || n.description)}</span>` : ''}
    <small>${esc([extrait === undefined ? '' : dossierDe(n.chemin), n.genre, n.date ? rel(n.date) : ''].filter(Boolean).join(' · '))}</small>${statut || doute ? `<span class="chips">${statut}${doute}</span>` : ''}</button></li>`;
}

const listeHtml = (notes, avis) => (notes.length ? `<ul class="mem-notes">${[...notes].sort((a, b) => num(b.date) - num(a.date)).map((n) => noteHtml(n, avis)).join('')}</ul>` : '');

function ranger(notes) { // { dossiers: Map, notes }, un étage par dossier
  const racine = { dossiers: new Map(), notes: [] };
  for (const n of notes) {
    let ou = racine;
    for (const nom of n.chemin.split('/').slice(0, -1)) {
      if (!ou.dossiers.has(nom)) ou.dossiers.set(nom, { dossiers: new Map(), notes: [] });
      ou = ou.dossiers.get(nom);
    }
    ou.notes.push(n);
  }
  return racine;
}
const compter = (d) => [...d.dossiers.values()].reduce((somme, x) => somme + compter(x), d.notes.length);

function dossierHtml(d, avis, ou = '') {
  return [...d.dossiers].map(([nom, x]) => {
    const chemin = ou ? `${ou}/${nom}` : nom, ouvert = plis.get(chemin) ?? I.notes.length <= DEPLIEES;
    return `<details class="mem-dossier" data-dossier="${esc(chemin)}"${ouvert ? ' open' : ''}><summary><b>${esc(nom)}</b><small>${compter(x)}</small></summary><div>${dossierHtml(x, avis, chemin)}</div></details>`;
  }).join('') + listeHtml(d.notes, avis);
}

function trouveesHtml(avis) {
  if (!trouve) return attendre('Recherche');
  const gardees = trouve.resultats.map((x) => [noteDe(x.chemin), x.extrait]).filter(([n]) => n.statut && (!filtre || n.statut === filtre));
  const reste = trouve.total - trouve.resultats.length;
  return gardees.length ? `<ul class="mem-notes">${gardees.map(([n, extrait]) => noteHtml(n, avis, extrait)).join('')}</ul>${reste > 0 ? `<p class="note">${plural(reste, 'autre')} : précise ta recherche.</p>` : ''}`
    : '<p class="empty">Aucune note</p>';
}

function dessinerListe() {
  if (!$('#mem-liste')) return;
  const avis = parNote(aVerifier()), notes = I.notes.filter((n) => !filtre || n.statut === filtre);
  $('#mem-liste').innerHTML = demande.trim() ? trouveesHtml(avis) : dossierHtml(ranger(notes), avis) || '<p class="empty">Aucune note</p>';
}

function notesHtml() {
  if (!I.notes.length) return `<p class="note">Aucune note Markdown ${I.dossiers.length ? `dans ${esc(I.dossiers.join(', '))}` : 'dans un dossier habituel (memory, docs, notes…)'}, sur ${esc(BRANCHE)}.</p>
    <div class="actions"><button class="btn" data-memoire="regler">Choisir les dossiers</button></div>`;
  const n = (etat) => I.notes.filter((x) => x.statut === etat).length;
  return `${epingleesHtml()}<div class="search"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>
      <input id="mem-q" type="search" placeholder="Titre, description, contenu" autocomplete="off" enterkeyhint="search" aria-label="Rechercher dans les notes" value="${esc(demande)}"></div>
    <div class="seg" role="group" aria-label="État des notes"><button aria-pressed="${!filtre}" data-memoire="filtre" data-etat="">Toutes</button>${Object.entries(ETATS).map(([etat, [nom]]) =>
    `<button aria-pressed="${filtre === etat}" data-memoire="filtre" data-etat="${etat}"${n(etat) ? '' : ' disabled'}>${nom}<small>${n(etat)}</small></button>`).join('')}</div>
    ${I.coupe ? `<p class="note">Seules les ${I.notes.length} premières sont montrées : choisis des dossiers plus précis dans les réglages.</p>` : ''}<div id="mem-liste"></div>`;
}

// ── Ce que proposent les tâches ───────────────────────────────────────────────

export const nomDeTache = (x) => { const b = branchByName(x.branche); return b ? titleOf(b) : x.tache; };
const proposition = (tache, n, titre) => `<li><button data-memoire="comparer" data-tache="${esc(tache)}" data-chemin="${esc(n.chemin)}"><b>${esc(titre)}</b><small>${esc(n.chemin)}</small>
  <span class="chips"><span class="chip ${GESTE[n.geste][0]}">${GESTE[n.geste][1]}</span>${n.refusee ? '<span class="chip">refusée</span>' : ''}${n.main_aussi ? `<span class="chip wait">changée aussi sur ${esc(BRANCHE)}</span>` : ''}</span></button></li>`;

function tachesHtml() {
  if (!P) return attendre('Lecture des branches');
  return `<p class="note">Ce que la branche de chaque tâche ajoute ou change, une fois enregistré dans un commit. ${TOUJOURS_PR ? 'Ce projet passe toujours par une PR : c\'est elle qui l\'amène.' : 'Accepte ou refuse, note par note.'}</p>${P.taches.map((x) =>
    `<section class="bloc"><h4>${esc(nomDeTache(x))}</h4><ul class="mem-notes">${x.notes.map((n) => proposition(x.tache, n, n.titre)).join('')}</ul></section>`).join('') || '<p class="empty">Aucune tâche ne change la mémoire</p>'}${decisionsHtml()}`;
}

// ── L'accueil ─────────────────────────────────────────────────────────────────

const ONGLETS = { notes: ['Notes', notesHtml], verifier: ['À vérifier', verifierHtml], taches: ['Tâches', tachesHtml] };

function dessinerOnglets() {
  if (!vue() || ici !== accueil) return;
  const n = { verifier: I && aVerifier().length, taches: P && P.taches.filter((x) => x.notes.some((y) => !y.refusee)).length + P.finies.length };
  $('#sheet-tabs').innerHTML = I ? `<div class="seg" role="group" aria-label="Mémoire">${Object.entries(ONGLETS).map(([k, [nom]]) =>
    `<button aria-pressed="${k === onglet}" data-memoire="onglet" data-onglet-memoire="${k}">${nom}${n[k] ? `<small>${n[k]}</small>` : ''}</button>`).join('')}</div>` : '';
}

function dessiner() {
  if (!vue() || ici !== accueil) return;
  dessinerOnglets();
  vue().innerHTML = I ? ONGLETS[onglet][1]() : attendre('Lecture des notes');
  dessinerListe();
}

function redessiner() { // ce qui arrive du service ne déplace ni la page, ni ce qui s'écrit
  const saisie = !!$('#mem-q') && document.activeElement === $('#mem-q'), place = $('#sheet-body').scrollTop;
  dessiner();
  $('#sheet-body').scrollTop = place;
  if (!saisie || !$('#mem-q')) return;
  $('#mem-q').focus({ preventScroll: true });
  $('#mem-q').setSelectionRange(demande.length, demande.length);
}

async function chercher() {
  const n = demande.trim();
  if (!n) return dessinerListe();
  const r = await lire(`chercher?q=${encodeURIComponent(n)}`);
  if (n !== demande.trim()) return undefined; // une autre recherche est partie depuis
  trouve = r.ok ? r.body : { total: 0, resultats: [] };
  if (!r.ok) fail(`Recherche impossible : ${raison(r)}`);
  return dessinerListe();
}

export async function charger() { // à chaque ouverture : la branche principale a pu avancer. Ce qu'on savait reste montré en attendant
  const avant = I, r = await lire('index');
  if (r.ok) I = r.body;
  else if (vue() && ici === accueil) {
    if (I) return fail(`Pas à jour : ${raison(r)}`);
    vue().innerHTML = `<p class="empty">La mémoire ne se lit pas : ${esc(raison(r))}</p><div class="actions"><button class="btn sec" data-memoire="accueil">Réessayer</button></div>`;
  }
  if (!r.ok) return undefined;
  if (avant && JSON.stringify(avant) === JSON.stringify(I)) dessinerOnglets(); else redessiner();
  const p = await lire('propositions');
  if (p.ok) P = p.body;
  else P ||= { taches: [], finies: [], lieux: [] };
  return onglet === 'taches' ? redessiner() : dessinerOnglets();
}

export function ouvrirVue(tete, corps) {
  openSheet(tete, `<div id="memoire-vue">${corps}</div>`);
  $('.sheet').classList.add('large'); // la même hauteur d'une note à l'autre
}

function accueil() {
  ouvrirVue(`<div class="kicker">${esc(PROJET)} · ${esc(BRANCHE)}</div><h3 id="sheet-title">Mémoire</h3>`, '');
  dessiner();
  $('#sheet-body').scrollTop = haut;
}

// ── Une note ──────────────────────────────────────────────────────────────────

// Un lien d'une note : vers une autre note, un fichier ou un dossier du dépôt (dans l'explorateur, à la version que la note cite), un site. Ce qui n'a
// pas été résolu reste du texte.
export const relierPar = (liens, commit) => (cible, libelle) => {
  if (/^https?:\/\//i.test(cible)) return dehors(cible, libelle);
  const x = Object.hasOwn(liens, cible) ? liens[cible] : null;
  if (!x) return '';
  if (x.genre === 'note') return versNote(x.chemin, libelle);
  if (x.genre === 'fichier' && !x.chemin) return `<span>${libelle}</span>`; // la tâche qui propose cette note l'ajoute peut-être
  if (['fichier', 'dossier'].includes(x.genre)) return `<a href="#" data-memoire="explorer" data-genre="${x.genre}" data-chemin="${esc(x.chemin)}" data-commit="${esc(commit)}">${libelle}</a>`;
  return x.genre === 'dehors' ? '' : `<span class="mem-absent" title="À vérifier : absent de ${esc(BRANCHE)}">${libelle}</span>`;
};
export const TROP = '<p class="note">Cette note est trop longue pour s\'ouvrir ici.</p>';
export const pied = (...boutons) => { $('#sheet-foot').innerHTML = `<div class="actions"><button class="btn sec" data-memoire="retour">${ICON.retour}Retour</button>${boutons.join('')}</div>`; };

export function commitHtml(c, suite = '') {
  const texte = `<b>${esc(parseSubj(c.sujet).text)}</b><small>${esc([dayMonth(c.date), c.auteur, c.sha.slice(0, 7)].join(' · '))}</small>`;
  return `<li>${D && D.depot ? dehors(`${D.depot}/commit/${encodeURIComponent(c.sha)}`, texte) : texte}${suite}</li>`;
}

function noteOuverte(n) {
  const avis = aVerifier().filter((x) => x.chemin === n.chemin), taches = P ? P.taches.flatMap((x) => x.notes.filter((y) => y.chemin === n.chemin).map((y) => proposition(x.tache, y, nomDeTache(x)))) : [];
  const quand = [n.modifiee ? `Datée du ${dayMonth(n.modifiee)}` : '', n.date ? `dernier commit : ${fullDate(n.date)}` : ''].filter(Boolean).join(' · ');
  const chips = [n.genre ? `<span class="chip">${esc(n.genre)}</span>` : '', n.statut_dit ? `<span class="chip${n.statut === 'actif' ? ' ok' : ''}">${esc(n.statut_dit)}</span>` : ''].join('');
  return `${chips ? `<div class="chips">${chips}</div>` : ''}<p class="note">${esc(quand)}</p>
    <div class="actions mem-gestes">${epingleHtml(n.chemin)}${n.lue ? bouton('origine', 'Origine', { chemin: n.chemin }) : ''}</div>
    ${avis.length ? `<section class="mem-doute"><b>À vérifier</b>${avisHtml(avis)}</section>` : ''}
    ${n.lue ? `<div class="md mem-texte">${md(n.texte, relierPar(n.liens, n.commit)) || '<p class="empty">Note vide</p>'}</div>` : TROP}
    ${taches.length ? `<section class="bloc"><h4>Des tâches la changent</h4><ul class="mem-notes">${taches.join('')}</ul></section>` : ''}
    ${n.citee_par.length ? `<section class="bloc"><h4>Citée par<small>${n.citee_par.length}</small></h4><ul class="mem-citee">${n.citee_par.map((c) => `<li>${versNote(c, esc(noteDe(c).titre))}</li>`).join('')}</ul></section>` : ''}
    ${n.histoire.length ? `<section class="bloc"><h4>Historique</h4><ul class="mem-histoire">${n.histoire.map((c) => commitHtml(c)).join('')}</ul></section>` : ''}<div class="fullsha">${esc(n.chemin)}</div>`;
}

export async function montrerNote(chemin) {
  const n = tourner(), tete = (titre) => `<div class="kicker">${esc(dossierDe(chemin))}</div><h3 id="sheet-title">${esc(titre)}</h3>`;
  ouvrirVue(tete(noteDe(chemin).titre), attendre('Lecture de la note'));
  pied();
  const [r] = await Promise.all([lire(`note?chemin=${encodeURIComponent(chemin)}`), I ? null : charger()]); // sans la liste : ouverte depuis une tâche finie
  if (!encore(n)) return;
  if (!r.ok) { vue().innerHTML = '<p class="empty">Cette note ne se lit pas</p>'; fail(r.status === 404 ? `Cette note n'est plus dans ${BRANCHE}` : raison(r)); return; }
  $('#sheet-head').innerHTML = tete(r.body.titre);
  vue().innerHTML = noteOuverte(r.body);
  const lien = github(chemin, r.body.commit);
  pied(lien ? dehors(lien, `GitHub ${ICON.ext}`, 'btn sec') : '', r.body.lue && !TOUJOURS_PR ? `<button class="btn" data-memoire="modifier" data-chemin="${esc(chemin)}">${ICON.crayon}${commence(chemin) ? 'Reprendre ton texte' : 'Modifier'}</button>` : '');
}

// ── Les dossiers, dans « Réglages », « Projets » ──────────────────────────────

let ouSontElles = null;

export async function montrerDossiers(el) {
  const r = await lire('dossiers');
  if (!r.ok || !r.body.offerts || !el.isConnected) return;
  ouSontElles = r.body;
  const { dossiers, offerts, deduits, choisis } = r.body, connus = [...new Set([...offerts.map((x) => x.dossier), ...dossiers])];
  const n = (d) => (offerts.find((x) => x.dossier === d) || {}).notes;
  el.innerHTML = `<section class="bloc"><h4>Mémoire de ${esc(PROJET)}</h4>
    <p class="note">Les dossiers de ${esc(BRANCHE)} dont la page montre les notes Markdown, sous-dossiers compris. ${choisis ? 'Choisis ici.' : 'Sans choix, ceux qui portent un nom habituel.'}</p>
    <div class="mem-choix">${connus.map((d) => `<label><input type="checkbox" value="${esc(d)}"${dossiers.includes(d) ? ' checked' : ''}><span>${d === '.' ? 'Tout le dépôt' : esc(d)}</span>${n(d) ? `<small>${plural(n(d), 'note')}</small>` : ''}</label>`).join('')}</div>
    <div class="pas"><div class="champs"><label>Un autre dossier<input id="mem-autre" placeholder="outils/notes" autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false"></label></div>
    <div class="actions"><button class="btn" data-memoire="garder">Enregistrer</button>${choisis ? `<button class="btn sec" data-memoire="rendre">${deduits.length ? `Revenir à ${esc(deduits.join(', '))}` : 'Revenir aux noms habituels'}</button>` : ''}</div></div></section>`;
}

async function envoyerDossiers(btn, dossiers) {
  const r = await busy(btn, 'Un instant', () => post('memoire/dossiers', { dossiers }).catch(() => null));
  if (!r || !r.ok) return fail(`Pas enregistré : ${(r && r.body.erreur) || 'service injoignable'}`);
  I = P = null;
  toast('Enregistré');
  return montrerDossiers($('#memoire-regles'));
}

function garderDossiers(btn) {
  const autre = $('#mem-autre').value.trim(), voulus = [...document.querySelectorAll('.mem-choix input')].filter((x) => x.checked).map((x) => x.value).concat(autre || []);
  if (!voulus.length) return fail('Choisis au moins un dossier');
  if (ouSontElles && !ouSontElles.choisis && voulus.join('\n') === [...ouSontElles.dossiers].sort().join('\n')) return toast('Rien n\'a changé');
  return envoyerDossiers(btn, voulus);
}

// ── Les gestes ────────────────────────────────────────────────────────────────

export function aller(suivante, avant = accueil) { // « Retour » ramène d'où l'on vient, la liste là où elle était ; `avant` : quand on ne vient pas d'ici
  if (ici === accueil && vue()) haut = $('#sheet-body').scrollTop;
  if (ici && vue()) pile.push(ici); else pile = [avant];
  ici = suivante;
  return ici();
}

export const retour = () => { ici = pile.pop() || accueil; tour++; return ici(); };
export const refaire = () => (ici === accueil ? redessiner() : ici()); // la même vue, avec ce qui est vrai maintenant
export const arriver = (suivante) => { pile = []; ici = null; return aller(suivante); }; // « Retour » y mène à l'accueil

const GESTES = {
  accueil: () => {
    if (!proprio()) return undefined;
    [pile, haut, ici, onglet, filtre, demande, trouve] = [[], 0, accueil, 'notes', '', '', null];
    tour++;
    accueil();
    return charger();
  },
  retour,
  onglet: (el) => { onglet = el.dataset.ongletMemoire; dessiner(); $('#sheet-body').scrollTop = 0; $('#sheet-tabs [aria-pressed="true"]')?.focus(); },
  filtre: (el) => { filtre = el.dataset.etat; dessiner(); $(`[data-memoire="filtre"][data-etat="${filtre}"]`)?.focus({ preventScroll: true }); },
  ouvrir: (el) => { const { chemin } = el.dataset; return aller(() => montrerNote(chemin)); },
  explorer: ({ dataset: { chemin, commit, genre } }) => aller(() => ouvrirFichier({ branche: '', tete: commit, chemin, dossier: genre === 'dossier', avant: retour })),
  garder: garderDossiers, rendre: (btn) => envoyerDossiers(btn, null),
  regler: () => ouvrirReglages('projets')
};
export const gererMemoire = (el) => (GESTES[el.dataset.memoire] || ECRITS[el.dataset.memoire])(el);

document.addEventListener('input', (e) => {
  if (e.target.id !== 'mem-q') return;
  demande = e.target.value;
  trouve = null;
  clearTimeout(frappe);
  frappe = setTimeout(chercher, PAUSE);
  dessinerListe();
});
document.addEventListener('toggle', (e) => { const { dossier } = e.target.dataset || {}; if (dossier) plis.set(dossier, e.target.open); }, true);
