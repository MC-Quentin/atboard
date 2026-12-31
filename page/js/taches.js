// Une nouvelle tâche : préparée dans la même fiche et la même saisie qu'une conversation (brouillons.js), lancée, suivie
// jusqu'à son premier message.
import { $, esc, fail, num, toast, unfail } from './base.js';
import { changerCompte, enPlus, fiches, lu, ouvrirNeuf, partir, revenir } from './brouillons.js';
import { proprio, provisoires } from './branches.js';
import { niveau, VIEUX } from './comptes.js';
import { marque } from './conso.js';
import { D } from './etat.js';
import { F, openBranch, renderFiche } from './fiche.js';
import { dejaRange, enPieces, jointesDe } from './jointes.js';
import { modelesDe, poser, reglageDe } from './modele.js';
import { remplacer } from './parcours.js';
import { cle, estClaude, PRETS } from './reglages.js';
import { avecDepart, sansDepart } from './reponses.js';
import { api, post, schedule } from './reseau.js';
import { drafts, passerA } from './saisie.js';
import { accountName, plural } from './textes.js';
import { refusDe } from './discussions.js'; // en dernier : les modules s'importent en rond
import { relire } from './contexte.js';

export const openNewTask = () => (proprio() ? ouvrirNeuf() : toast('Réservé au compte du propriétaire'));

// ── La tête de la fiche ───────────────────────────────────────────────────────────────────────

// Ce qui reste au compte : la plus serrée de ses deux limites, la semaine ou les 5 h (nommée quand c'est elle). Inconnues : rien.
function resteHtml(q) {
  const [semaine, fenetre] = [q && q.semaine, q && q.fenetre].map((x) => (x == null ? -1 : Math.round(num(x)))), n = Math.max(semaine, fenetre);
  if (n < 0) return '';
  return `<small class="${niveau(n)}${Date.now() / 1000 - q.releve > VIEUX ? ' vieux' : ''}">reste ${Math.max(0, 100 - n)}\u202f%${fenetre > semaine ? ' · 5 h' : ''}</small>`;
}

// Le titre, facultatif (l'agent le précisera), là où une conversation a le sien ; les comptes de l'installation à la place des
// onglets. Un seul compte : aucun choix à montrer.
export function teteNeuve(b) {
  if (!$('#t-titre')) $('#sheet-head').innerHTML = `<h3 id="sheet-title" aria-label="Nouvelle tâche"><input id="t-titre" maxlength="90" placeholder="Nouvelle tâche" aria-label="Titre" autocomplete="off" enterkeyhint="next" value="${esc(fiches[b.nom] ? fiches[b.nom].titre : '')}"></h3>`;
  $('#t-titre').placeholder = fiches[b.nom] && fiches[b.nom].discuter ? 'Nouvelle discussion' : 'Nouvelle tâche';
  const quotas = (D.agents && D.agents.quotas) || {};
  $('#sheet-tabs').innerHTML = PRETS.length < 2 ? '' : `<div class="seg comptes${PRETS.length > 3 ? ' rangees' : ''}" role="group" aria-label="Compte">${PRETS.map((c) =>
    `<button aria-pressed="${c === b.tache.compte}" data-account="${esc(c)}">${PRETS.length > 3 ? marque(c) : esc(accountName(c))}${resteHtml(quotas[c])}</button>`).join('')}</div>`;
}

export function choisirCompte(c) {
  if (!F || !PRETS.includes(c)) return;
  if (!fiches[F.nom]) return passerA(c); // une tâche en cours : il prendra la suite
  changerCompte(F.nom, c);
  teteNeuve(provisoires[F.nom]);
}

export function occupation() { // au-delà de quatre sessions de code, la machine peine
  const n = Object.values((D.agents && D.agents.comptes) || {}).reduce((s, x) => s + num(x.sessions), 0);
  return n >= 4 ? `<span class="chip wait">${plural(n, 'session')} de code en cours</span>` : '';
}

document.addEventListener('keydown', (e) => { if (e.target.id === 't-titre' && e.key === 'Enter' && !e.isComposing) { e.preventDefault(); $('#c-msg').focus(); } });

// ── Le départ ─────────────────────────────────────────────────────────────────────────────────
// Du toucher d'Envoyer au premier message de la conversation : le brouillon parti (brouillons.js, `partir`), son nom de tâche dès
// que le service l'a retenu. Gardé dans ce navigateur : la page rechargée retrouve un départ, ou un échec. `arretee` : sa session
// s'est fermée avant de lire la consigne, qui attend d'être renvoyée dans la conversation de la tâche ; gardée jusque-là.
const DEPARTS = cle('versions-departs');
const departs = []; // [{ …le brouillon, nom, tache, dit, t, envoi, arretee }] ; dit : son titre, tapé ou déduit
const garderDeparts = () => localStorage.setItem(DEPARTS, JSON.stringify(departs.map((d) => ({ ...d, envoi: undefined, route: undefined }))));
const oublierDepart = (d) => { departs.splice(departs.indexOf(d), 1); garderDeparts(); };
export const enDepart = (id) => departs.some((d) => d.id === id && !d.arretee);
const brancheDe = (d) => `${d.discuter ? 'discussion' : 'tache'}/${d.tache}`;
export const departDe = (b) => (b && b.tache ? departs.find((d) => !d.arretee && (b.neuve ? !d.tache && d.nom === b.nom : d.tache && d.tache === b.tache.nom)) : undefined);
export const envoiDe = (b) => { // le message en route, tel que la conversation le montre
  const d = departDe(b);
  return d ? (d.envoi = d.envoi || { texte: d.texte, ...enPieces(d.fichiers.map((x) => dejaRange(d.tache || '~', x))), t: d.t * 1000, avant: new Set() }) : null;
};

function annoncer(d) { // sa branche, tant que le projet ne la montre pas
  provisoires[brancheDe(d)] = { nom: brancheDe(d), ...(d.discuter ? { discussion: true } : {}), type: 'active', compte: d.compte, tete: '', date: d.t, pr: null,
    tache: { nom: d.tache, titre: d.dit, compte: d.compte, session: false, cree: d.t } };
}

export async function lancerTache(b) {
  const liste = jointesDe(b.nom).slice(), texte = avecDepart($('#c-msg').value);
  if (!fiches[b.nom]) return;
  if (liste.some((x) => !x.nom)) return toast('Fichier en cours d’envoi');
  if (sansDepart(texte).length < 10) return fail(sansDepart(texte) ? 'Consigne trop courte' : 'Consigne vide');
  if (fiches[b.nom].discuter && refusDe(b.tache.compte)) return fail(refusDe(b.tache.compte));
  if (texte.length > 12000) return fail('Consigne trop longue : 12 000 caractères au plus');
  unfail();
  const { modele, effort } = reglageDe(b), regle = estClaude(b.tache.compte) ? (modelesDe(b.tache.compte).length ? { modele, effort } : {})
    : { ...(modele ? { modele } : {}), ...(effort ? { effort } : {}) }; // rien de choisi : le programme prend le sien
  const envoi = { texte, ...enPieces(liste), t: Date.now(), avant: new Set() }, d = { ...partir(b.nom), texte, nom: b.nom, tache: '', t: Date.now() / 1000, envoi };
  d.titre = d.titre.trim();
  d.dit = d.titre;
  departs.push(d);
  garderDeparts();
  F.envoi = envoi;
  renderFiche();
  // Seule la version que CE lancement emporte sort de la liste : retouché entre-temps sur un autre appareil, le brouillon y reste.
  const garde = await d.route;
  if (garde && garde.ok) d.version = num(garde.body.version) || d.version;
  const r = await post('tache', { consigne: texte, compte: d.compte, titre: d.titre, ...regle, fichiers: d.fichiers.map((x) => x.nom), cle: d.cle, brouillon: `${d.id}:${d.version}`, ...enPlus(d) }).catch(() => null);
  const ici = F && F.envoi === envoi;
  if (!r || !r.ok || !r.body.tache) return manque(d, (r && r.body.erreur) || 'service injoignable', ici);
  suivre(d, r.body.tache, r, regle, ici);
}

export function dejaPartie(nom, r) { // un brouillon dont le premier envoi était bien arrivé : sa tâche, au lieu d'une seconde
  const ici = !!F && F.nom === nom, d = { ...partir(nom), nom, tache: '', t: Date.now() / 1000, dit: '' };
  departs.push(d);
  if (ici) { unfail(); F.envoi = envoiDe(provisoires[nom]); }
  suivre(d, r.body.partie, r, {}, ici);
}

function suivre(d, tache, r, regle, ici) { // le service a retenu son nom
  d.tache = tache;
  d.dit = r.body.titre || d.dit;
  annoncer(d);
  garderDeparts();
  if (regle.modele || regle.effort) poser(provisoires[brancheDe(d)], { ...regle, demande: regle }, r);
  drafts[brancheDe(d)] = drafts[d.nom]; // la suite, déjà commencée pendant l'envoi
  if (ici) { // la même fiche, sans la quitter : elle devient la conversation de la tâche
    Object.assign(F, { nom: brancheDe(d), tache: d.tache, conv: { messages: [], etat: 'demarre', etape: 'worktree', t: d.t, tache: d.tache } });
    renderFiche();
  } else toast(d.discuter ? 'Discussion ouverte' : 'Tâche lancée');
  delete provisoires[d.nom];
  veiller();
}

// Une tâche archivée, qu'un message vient de rouvrir : son départ se suit comme un autre. Manqué, elle est encore archivée, et le message l'attend.
export function rouverte({ nom, titre, compte, discussion }, texte, ici) { // `ici` : on la regarde encore
  const d = { id: '', nom: '', texte, fichiers: [], tache: nom, titre, dit: titre, compte, t: Date.now() / 1000, discuter: discussion, rouverte: true };
  departs.push(d);
  annoncer(d);
  garderDeparts();
  if (ici) openBranch(brancheDe(d), 'conversation', remplacer); else toast('Tâche rouverte'); // à la place de l'archive : « Retour » mène à la liste
  schedule(0); // elle n'est plus parmi les finies
  veiller();
}

function manque(d, erreur, ici) { // pas partie : son brouillon revient, avec ce qui a pu s'écrire pendant l'envoi
  const suite = (drafts[d.tache ? brancheDe(d) : d.nom] || '').trim(), sur = !!(F && F.nom.startsWith('+') && !F.envoi);
  oublierDepart(d);
  if (d.tache) delete provisoires[brancheDe(d)]; else delete provisoires[d.nom];
  if (d.rouverte) { if (ici) relire(d.tache, d.texte, remplacer); return fail(`« ${d.dit} » pas rouverte : ${erreur}`); }
  delete drafts[brancheDe(d)];
  const nom = revenir({ ...d, texte: suite ? `${d.texte}\n\n${suite}` : d.texte, cle: suite ? '' : d.cle });
  if (ici) openBranch(nom, 'conversation'); else if (sur) renderFiche(); // sinon, il attend dans la liste
  fail(`${ici ? (d.discuter ? 'Discussion' : 'Tâche') : `« ${d.dit || 'Tâche'} »`} pas lancée : ${erreur}`);
}

function remettre(d) { // la consigne et ses fichiers, devant ce qui a pu s'écrire depuis
  const nom = brancheDe(d), suite = (drafts[nom] || '').trim(), liste = jointesDe(nom);
  if (!suite.includes(d.texte)) drafts[nom] = suite ? `${d.texte}\n\n${suite}` : d.texte;
  liste.unshift(...d.fichiers.filter((x) => !liste.some((y) => y.nom === x.nom)).map((x) => dejaRange(d.tache, x)));
}

// La consigne d'une tâche arrêtée au départ vient de lui être renvoyée, retouchée ou non. Une session vivante l'a prise ; une session
// rouverte peut se fermer encore avant de la lire : le départ recommence, et la consigne reste gardée jusqu'au premier message.
export function renvoyee(b, message, jointes, r) {
  const d = departs.find((x) => x.arretee && x.tache === b.tache.nom);
  if (!d) return;
  if (r.body.etat !== 'reprise') return oublierDepart(d);
  Object.assign(d, { arretee: false, texte: message, t: Date.now() / 1000, envoi: undefined,
    fichiers: jointes.map(({ nom, origine, taille }) => ({ nom, origine, taille })) });
  garderDeparts();
  veiller();
}

function arretee(d, erreur, ici) { // son worktree existe : le message revient dans SA saisie, l'envoyer rouvre une session
  d.arretee = true;
  garderDeparts();
  remettre(d);
  if (ici) { F.envoi = null; F.conv = { messages: [], etat: 'arretee' }; renderFiche(); }
  fail(`${ici ? 'Pas démarrée' : `« ${d.dit} » pas démarrée`} : ${erreur}`);
}

// Ce que dit le service d'un départ (taches/depart.py). Vrai s'il a manqué : la fiche ouverte vient de changer.
export function constater(d, r) {
  if (!r || d.arretee || !departs.includes(d) || !(r.ok || r.status === 404)) return false;
  const c = r.body, ici = !!(F && F.tache === d.tache);
  const perdu = r.status === 404 && Date.now() / 1000 - d.t > 120;
  if (perdu || c.etat === 'echec') { (c.worktree ? arretee : manque)(d, perdu ? 'lancement introuvable' : c.erreur, ici); return true; }
  if (r.status === 404) return false;
  if (c.etat === 'demarre') {
    if (c.etape !== 'worktree' && !d.la) {
      d.la = true;
      if (d.envoi) d.envoi.images = d.envoi.images.map((a) => a.replace('/jointe/~/', `/jointe/${d.tache}/`)); // ses fichiers ont quitté le brouillon
      schedule(0); // sa carte peut naître
    }
    return false;
  }
  if (!(c.messages || []).length) return false; // pas encore un mot : la consigne n'est pas arrivée, le départ n'est pas fini
  oublierDepart(d); // la conversation a commencé
  if (ici) F.envoi = null;
  schedule(500);
  return false;
}

let veille = null;

async function veiller() { // les départs que la fiche ouverte ne relit pas déjà
  clearTimeout(veille);
  if (!document.hidden) {
    for (const d of departs.filter((x) => x.tache && !x.arretee && !(F && F.tache === x.tache && F.onglet === 'conversation'))) {
      constater(d, await api('conversation/' + encodeURIComponent(d.tache)).catch(() => null));
    }
  }
  if (departs.some((x) => !x.arretee)) veille = setTimeout(veiller, 6000);
}

document.addEventListener('visibilitychange', () => { if (!document.hidden && departs.length) veiller(); }); // le téléphone rallumé : tout de suite

export function reprendreDeparts() { // à l'ouverture de la page
  for (const d of lu(DEPARTS) || []) {
    if (Date.now() / 1000 - d.t > (d.arretee ? 7 : 1) * 86400) continue;
    if (d.tache) { departs.push(d); annoncer(d); if (d.arretee) remettre(d); } else revenir(d); // rechargée pendant l'envoi : le renvoyer retrouve la même tâche
  }
  garderDeparts();
  veiller();
}
