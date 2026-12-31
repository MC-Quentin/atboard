// La fiche de contexte d'une tâche : la lire, la corriger ; ce que son agent a reçu, ce que recevrait un autre ; ce qui reste d'une tâche finie.
import { $, busy, esc, fail, num, toast, unfail } from './base.js';
import { branchByName, finie as estFinie, proprio } from './branches.js';
import { messageHtml, plusAncien } from './conversation.js';
import { D } from './etat.js';
import { F, openBranch, openSheet } from './fiche.js';
import { ICON } from './icones.js';
import { choix } from './modele.js';
import { notesDeTache } from './notes.js';
import { NOMS } from './reglages.js';
import { api, post } from './reseau.js';
import { renderComposer } from './saisie.js';
import { cap, plural, rel, titleOf } from './textes.js';
import { chantierHtml } from './chantiers.js'; // en dernier : les modules s'importent en rond
import { versTache } from './discussions.js';
import { devenir } from './arrivee.js';
import { rouverte } from './taches.js';

const lues = {}; // { tâche: sa fiche, telle que le service vient de la dire }
let ouvert = null; // le point qu'on récrit, ou « neuf » : { tache, ref, genre, texte }
let finie = null; // la tâche finie qu'on relit : { nom, titre, volet, messages, tronque, rouvrable, mot : ce qui s'écrit pour la rouvrir }

const lire = (quoi) => api('contexte/' + quoi).catch(() => null);
const ratee = (r) => (r && r.body.erreur) || 'service injoignable';
const qui = (c) => (c === 'proprietaire' ? 'toi' : NOMS[c] || 'un agent');

// ── La fiche, au bas de « Détails » ────────────────────────────────────────────────────────────

const sesNotes = (nom) => `<section class="bloc" id="mem-tache" data-nom="${esc(nom)}"></section>`; // ce qu'une tâche finie a changé dans la mémoire (notes.js)
export const contexteHtml = (b) => (proprio() && b.tache && !b.neuve ? `<section class="bloc contexte" data-tache="${esc(b.tache.nom)}"></section>${estFinie(b) ? sesNotes(b.tache.nom) : ''}${chantierHtml(b)}` : '');

export async function montrerContexte() {
  const el = $('#sheet-body .contexte');
  if (!el) return;
  const nom = el.dataset.tache, branche = F.nom;
  dessiner(nom);
  if ($('#mem-tache')) notesDeTache(nom, () => (branchByName(branche) ? openBranch(branche, 'details') : relire(nom, 'fiche'))); // sous « Finies », son worktree encore là
  const r = await lire('fiche/' + encodeURIComponent(nom));
  if (r && r.ok && r.body.points) { lues[nom] = r.body; dessiner(nom); }
}

function dessiner(nom) {
  const el = $('#sheet-body .contexte');
  if (el && el.dataset.tache === nom && lues[nom]) el.innerHTML = `<h4>${duChantier(nom) ? 'Fiche<small>donnée à chacune de ses tâches</small>' : "Contexte<small>ce qu'un autre agent saura</small>"}</h4>${pointsHtml(lues[nom], true)}`;
}

const duChantier = (nom) => (nom.startsWith('chantier:') ? nom.slice(9) : ''); // la même fiche, à une autre adresse (chantiers.js)
export function montrerFiche(nom, fiche) {
  lues[nom] = { constats: [], ...fiche, tache: nom };
  dessiner(nom);
}

const champs = (x, genres) => `<div class="recrire">${x.ref ? '' : `<select data-champ="genre" aria-label="Genre">${genres.map(([k, titre]) => `<option value="${esc(k)}"${k === x.genre ? ' selected' : ''}>${esc(titre)}</option>`).join('')}</select>`}
  <textarea data-champ="texte" rows="3" maxlength="400" aria-label="Le point, en une phrase" placeholder="En une phrase">${esc(x.texte)}</textarea>
  <div class="actions"><button class="btn sm" data-contexte="garder">Enregistrer</button>${x.ref && ['verifie', 'reste'].includes(x.genre) ? `<button class="btn sec sm" data-contexte="verifier">${ICON.check}Je l'ai vérifié</button>` : ''}
  ${x.ref ? '<button class="btn sec sm" data-contexte="retirer">Retirer</button>' : ''}<button class="btn sec sm" data-contexte="fermer">Annuler</button></div></div>`;

function pointsHtml(fiche, corrigeable) {
  const vifs = fiche.points.filter((p) => !p.regle), regles = fiche.points.filter((p) => p.regle), mien = corrigeable && ouvert && ouvert.tache === fiche.tache ? ouvert : null;
  const sceau = (p) => (p.genre !== 'verifie' ? '' : p.preuve ? `<span class="chip ${p.rate ? 'ko' : 'ok'}">${esc(cap(p.preuve))}</span>` : '<span class="chip">Déclaré, pas vérifié</span>');
  const un = (p) => (mien && mien.ref === p.id ? `<li>${champs(mien, fiche.genres)}</li>`
    : `<li>${corrigeable && !p.regle ? `<button data-contexte="ouvrir" data-ref="${esc(p.id)}">${esc(p.texte)}</button>` : `<div>${esc(p.texte)}</div>`}<small>${sceau(p)}${esc(p.id)} · noté par ${esc(qui(p.par))} · ${rel(p.t)}</small></li>`);
  const constats = fiche.constats.map((c) => `<li><div>${esc(cap(c.dit))}</div><small><span class="chip ${c.ok ? 'ok' : 'wait'}">Constaté par Atboard</span></small></li>`).join('');
  const blocs = fiche.genres.map(([k, titre]) => {
    const dits = (k === 'verifie' ? constats : '') + vifs.filter((p) => p.genre === k).map(un).join('');
    return dits ? `<h5>${esc(titre)}</h5><ul>${dits}</ul>` : '';
  }).join('');
  return (blocs || `<p class="note">${!corrigeable ? 'Rien n\'y a été noté.' : duChantier(fiche.tache) ? 'Rien encore. Écris l\'objectif, ce qui est décidé, ce qu\'il ne faut pas toucher.' : 'Rien encore. L\'agent y note ses décisions au fil du travail ; tu peux en ajouter.'}</p>`) +
    (regles.length ? `<details class="others"><summary>Plus d'actualité (${regles.length})</summary><ul>${regles.map(un).join('')}</ul></details>` : '') +
    (!corrigeable ? '' : mien && !mien.ref ? champs(mien, fiche.genres) : '<div class="actions"><button class="btn sec" data-contexte="neuf">Ajouter</button>' + (duChantier(fiche.tache) ? '' : '<button class="btn sec" data-contexte="sait">Ce que cet agent sait</button>') + '</div>');
}

document.addEventListener('input', (e) => { // un rafraîchissement redessine « Détails » : ce qui s'écrit y reste
  const champ = ouvert && e.target.closest && e.target.closest('.recrire [data-champ]');
  if (champ) ouvert[champ.dataset.champ] = champ.value;
});

function ouvrir(ref) {
  const nom = $('#sheet-body .contexte').dataset.tache, p = ref && lues[nom].points.find((x) => x.id === ref);
  ouvert = { tache: nom, ref: ref || '', genre: p ? p.genre : duChantier(nom) && !lues[nom].points.some((x) => x.genre === 'objectif' && !x.regle) ? 'objectif' : 'decision', texte: p ? p.texte : '' };
  dessiner(nom);
  $('.recrire textarea').focus();
}

function fermer() {
  const nom = ouvert && ouvert.tache;
  ouvert = null;
  unfail();
  dessiner(nom);
}

async function changer(btn, geste, mot) {
  const x = ouvert;
  if (!x) return;
  const id = duChantier(x.tache), dit = { ref: x.ref, genre: x.genre, texte: x.texte };
  const r = await busy(btn, '', () => (id ? post('chantiers/' + geste, { id, ...dit }) : post('contexte/fiche', { tache: x.tache, geste, ...dit })).catch(() => null));
  if (!r || !r.ok) return fail(`Pas enregistré : ${ratee(r)}`);
  lues[x.tache] = { constats: [], ...r.body, tache: x.tache };
  fermer();
  dessiner(x.tache);
  toast(mot);
}

// ── Ce que sait un agent ───────────────────────────────────────────────────────────────────────
// Une seule vue, deux entrées : depuis « Détails », ce que l'agent en place a reçu d'abord ; avant de changer d'agent, ce que recevra l'autre.

let cites = []; // les points qu'il citait dans son message : la fiche rouverte les a oubliés

const volets = { // chacun mot pour mot, replié : { titre, note, corps }
  transmis: (r, compte) => ({ titre: compte ? `Ce que recevra ${NOMS[compte]}` : 'Ce que recevrait un autre agent',
    note: 'Avant ton message, dans une conversation neuve. Pour y changer quelque chose, corrige la fiche.', corps: `<div class="msg transmis">${esc(r.texte)}</div>` }),
  recu: (r) => (r.recu ? { titre: `Déjà transmis à ${NOMS[r.recu.compte] || 'l\'agent en place'}`, note: `Le premier message de sa conversation${r.recu.t ? `, ${rel(r.recu.t)}` : ''}, avec ce qu'Atboard y a ajouté. La suite se lit dans la conversation.`,
    corps: `<div class="msg transmis">${esc(r.recu.texte)}</div>` } : { titre: 'Déjà transmis', note: 'Rien : sa conversation n\'a pas commencé, ou son journal n\'est plus là.', corps: '' }),
  regles: (r) => ({ titre: 'Règles du projet', note: r.regles.length ? 'Telles que cet agent les a sous les yeux. Claude Code lit les siennes de lui-même ; aux autres agents, Atboard demande de les lire toutes.' : 'Ce dépôt n\'en a pas à sa racine.',
    corps: r.regles.map((x) => `<h5>${esc(x.fichier)}</h5>${x.lien ? `<p class="note">Un lien vers ${esc(x.lien)}</p>` : `<div class="msg transmis">${esc(x.texte)}</div>`}`).join('') })
};

async function montrerSu(b, compte) {
  openSheet(`<div class="kicker">${esc(titleOf(b))}</div><h3 id="sheet-title">${compte ? `Ce que recevra ${esc(NOMS[compte])}` : 'Ce que cet agent sait'}</h3>`, `<div id="transmis" class="contexte" data-nom="${esc(b.nom)}"><p class="note">Chargement…</p></div>`);
  const r = await lire(`transmis/${encodeURIComponent(b.tache.nom)}${compte ? `/${encodeURIComponent(compte)}` : ''}`), el = $('#transmis');
  if (!el || el.dataset.nom !== b.nom) return; // une autre fiche a été ouverte entre-temps
  const details = `<button class="btn sec" data-onglet="details" data-nom="${esc(b.nom)}">${compte ? 'Corriger la fiche' : `${ICON.retour}Retour`}</button>`;
  el.innerHTML = `<div class="actions">${compte ? `<button class="btn" data-contexte="revenir" data-nom="${esc(b.nom)}">${ICON.retour}Mon message</button>` : ''}${details}</div>` +
    (!r || !r.ok ? `<p class="note">Pas lisible : ${esc(ratee(r))}</p>` : (compte ? ['transmis', 'regles', 'recu'] : ['recu', 'regles', 'transmis']).map((k, rang) => {
      const v = volets[k](r.body, compte);
      return `<details class="others"${rang ? '' : ' open'}><summary>${esc(v.titre)}</summary><p class="note">${esc(v.note)}</p>${v.corps}</details>`;
    }).join(''));
}

function transmis() { // avant de changer d'agent
  const b = F && branchByName(F.nom), compte = b && (choix[b.nom] || {}).compte;
  if (!compte) return;
  cites = [...F.cites];
  montrerSu(b, compte);
}

function sait() {
  const b = F && branchByName(F.nom);
  if (b && b.tache) montrerSu(b, '');
}

function revenir(nom) {
  openBranch(nom, 'conversation');
  if (!F) return;
  cites.forEach((id) => F.cites.add(id));
  renderComposer(branchByName(nom));
}

// ── Les tâches finies ──────────────────────────────────────────────────────────────────────────

const finies = () => (proprio() && D && D.finies) || { nombre: 0, pr: {}, commits: {} };
export const finiesHtml = () => (finies().nombre ? `<button class="finies others" data-contexte="finies">Tâches finies (${num(finies().nombre)})${ICON.suite}</button>` : '');
export function finieButton(pr, commit) { // sur un commit de l'historique : ce qui s'est dit pour y arriver
  const nom = finies().pr[pr] || finies().commits[commit];
  return nom ? `<button class="btn sec" data-contexte="finie" data-nom="${esc(nom)}">${ICON.chat}Échanges</button>` : '';
}

async function lister() {
  openSheet('<h3 id="sheet-title">Tâches finies</h3>', '<div id="finies"><p class="note">Chargement…</p></div>');
  const r = await lire('finies'), el = $('#finies');
  if (!el) return;
  if (!r || !r.ok) { el.innerHTML = `<p class="note">Pas lisible : ${esc(ratee(r))}</p>`; return; }
  const liste = r.body.finies, reste = finies().nombre - liste.length;
  el.innerHTML = `<p class="note">Leur worktree est parti ; leurs échanges et leur fiche restent sur cette machine.</p>
    ${liste.map((x) => `<button class="finie" data-contexte="finie" data-nom="${esc(x.nom)}"><b>${esc(cap(x.titre))}</b><small>${[x.discussion ? 'Discussion' : '', x.pr ? `PR #${num(x.pr)}` : '', esc(devenir(x)), rel(x.t)].filter(Boolean).join(' · ')}</small></button>`).join('')}
    ${reste > 0 ? `<p class="note">Et ${plural(reste, 'autre')}, à ouvrir depuis l'historique.</p>` : ''}`;
}

export async function relire(nom, dabord = 'echanges', mot = '') {
  finie = { nom, volet: dabord, mot };
  openSheet('<h3 id="sheet-title">Chargement…</h3>', '');
  $('.sheet').classList.add('large');
  const la = finie, [f, e] = await Promise.all([lire('fiche/' + encodeURIComponent(nom)), lire('echanges/' + encodeURIComponent(nom))]);
  if (finie !== la || F || $('#sheet-title')?.textContent !== 'Chargement…') return;
  if (!f || !f.ok || !e || !e.ok) { $('#sheet-title').textContent = `Pas lisible : ${ratee(f && f.ok ? e : f)}`; return; }
  const fin = f.body.fin || {};
  lues[nom] = f.body;
  Object.assign(finie, { messages: e.body.messages, tronque: e.body.tronque, titre: fin.titre, discussion: !!fin.discussion, compte: fin.compte, rouvrable: !!fin.rouvrable });
  $('#sheet-head').innerHTML = `<div class="kicker">${[fin.discussion ? 'Discussion archivée' : 'Finie', fin.t ? rel(fin.t) : '', fin.pr ? `PR #${num(fin.pr)}` : '', esc(devenir(fin))].filter(Boolean).join(' · ')}</div><h3 id="sheet-title">${esc(cap(fin.titre || nom))}</h3>`;
  volet(dabord);
}

function volet(lequel) {
  finie.volet = lequel;
  $('#sheet-tabs').innerHTML = `<div class="seg" role="group" aria-label="Tâche finie">${[['echanges', 'Échanges'], ['fiche', 'Contexte']].map(([k, mot]) => `<button aria-pressed="${k === lequel}" data-contexte="volet" data-volet="${k}">${mot}</button>`).join('')}</div>`;
  const box = $('#sheet-body');
  box.innerHTML = lequel === 'fiche' ? `<section class="contexte">${pointsHtml(lues[finie.nom], false)}</section>${sesNotes(finie.nom)}` : echangesHtml();
  if (lequel === 'fiche') { const { nom } = finie; notesDeTache(nom, () => relire(nom, 'fiche')); }
  const boutons = (finie.rouvrable ? '<button class="btn" data-contexte="rouvrir">Rouvrir</button>' : '') + (finie.discussion && finie.messages.length ? '<button class="btn sec" data-discussion="transformer">Transformer en tâche</button>' : '');
  $('#sheet-foot').innerHTML = !boutons ? '' : `<div class="rouvrir recrire">${finie.rouvrable ? `<textarea id="r-mot" rows="2" maxlength="12000" aria-label="Ton message" placeholder="Un message la rouvre, là où elle en était">${esc(finie.mot)}</textarea>` : ''}<div class="actions">${boutons}</div></div>`;
  box.scrollTop = lequel === 'fiche' ? 0 : box.scrollHeight;
}
export const finieLue = () => finie;
document.addEventListener('input', (e) => { if (finie && e.target.id === 'r-mot') finie.mot = e.target.value; }); // changer d'onglet le garde

async function rouvrir(btn) { // elle reprend sa place dans « En cours », avec ce message
  const la = finie, mot = la.mot.trim();
  if (!mot) { $('#r-mot').focus(); return fail('Écris-lui quoi faire : ce message la rouvre'); }
  unfail();
  const r = await busy(btn, 'En cours', () => post('contexte/rouvrir', { tache: la.nom, message: mot }).catch(() => null));
  if (!r || !r.ok) return fail(`Pas rouverte : ${ratee(r)}`);
  rouverte(la, mot);
}

const echangesHtml = () => `<div class="conv">${avantHtml(finie.tronque)}${finie.messages.map((m, k) => messageHtml(m, finie.messages[k - 1], { apres: finie.discussion ? versTache(m) : '', tache: finie.rouvrable ? finie.nom : '' })).join('') || '<div class="note">Ses échanges ne sont plus gardés</div>'}</div>`;

// Ce qui précède ce que montre la conversation, vive ou finie : la copie qu'en garde Atboard, tous agents confondus.
export const avantHtml = (tronque) => (tronque ? '<button class="plus-ancien" data-contexte="avant">Plus ancien</button>' : '');

export async function remonter(btn, nom, messages) { // { messages, tronque }, ceux d'avant compris ; null : pas lus, c'est dit
  const r = await busy(btn, '', () => lire(`echanges/${encodeURIComponent(nom)}${messages.length ? `/${encodeURIComponent(messages[0].id)}` : ''}`));
  if (!r || !r.ok) { fail(`Pas lu : ${ratee(r)}`); return null; }
  const la = new Set(messages.map((m) => m.id));
  return { messages: [...r.body.messages.filter((m) => !la.has(m.id)), ...messages], tronque: r.body.tronque };
}

async function avant(btn) {
  if (F) return plusAncien(btn);
  const la = finie, lu = await remonter(btn, la.nom, la.messages), box = $('#sheet-body');
  if (!lu || finie !== la || la.volet !== 'echanges') return;
  const bas = box.scrollHeight - box.scrollTop;
  Object.assign(la, lu);
  box.innerHTML = echangesHtml();
  box.scrollTop = box.scrollHeight - bas;
}

const GESTES = {
  ouvrir: (el) => ouvrir(el.dataset.ref), neuf: () => ouvrir(''), fermer,
  garder: (el) => changer(el, ouvert && ouvert.ref ? 'corriger' : 'ajouter', 'Noté'), verifier: (el) => changer(el, 'verifier', 'Vérifié par toi'), retirer: (el) => changer(el, 'retirer', 'Retiré'),
  transmis, sait, revenir: (el) => revenir(el.dataset.nom),
  finies: lister, finie: (el) => relire(el.dataset.nom), volet: (el) => volet(el.dataset.volet), avant, rouvrir
};
export const contexte = (el) => GESTES[el.dataset.contexte](el);
