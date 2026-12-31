// Écrire à l'agent : le message, ses fichiers, son réglage, l'envoi. La même saisie pour une tâche pas encore lancée (brouillons.js).
import { renderDemande } from './attente.js';
import { $, busy, esc, fail, num, toast, unfail } from './base.js';
import { branchByName, canWrite, convOf, pointsOf, sessionLive, urlOf } from './branches.js';
import { confie, noter, sujetHtml } from './brouillons.js';
import { citations, citationsHtml } from './citer.js';
import { conseilHtml } from './conseil.js';
import { loadConv } from './conversation.js';
import { F, place, renderFiche } from './fiche.js';
import { ICON } from './icones.js';
import { enPieces, jointesDe, jointesHtml } from './jointes.js';
import {
  anneau, aRegler, choisiHtml, choix, compteDe, court, coutDe, dite, doutes, modelesDe, montre, nomModele, optionsCompte, optionsEffort,
  optionsModele, poser, reglageDe
} from './modele.js';
import { connecteurDe, DEFAUTS, EFFORTS, estClaude, NOMS, PRETS, reflechit, SIGLES } from './reglages.js';
import { quickHtml, quoteMessage } from './reponses.js';
import { post, schedule } from './reseau.js';
import { accordHtml } from './seuils.js';
import { lancerTache, renvoyee } from './taches.js';
import { titleOf } from './textes.js';
import { enPlusHtml, refusDe } from './discussions.js'; // en dernier : les modules s'importent en rond

export const drafts = {}; // ce qui est écrit et pas envoyé, par branche

export function renderComposer(b, force) {
  if (!F || F.onglet !== 'conversation') return; // une réponse du service arrivée après un changement d'onglet
  const foot = $('#sheet-foot'), url = urlOf(b);
  if (!canWrite(b)) { // session ouverte depuis l'app : la machine ne peut pas lui écrire
    // Ce qu'il attend, si on le sait, porte déjà ce bouton.
    if ($('#c-app')?.dataset.url !== (url || '')) foot.innerHTML = `<div id="c-demande"></div><div class="actions" id="c-app" data-url="${esc(url || '')}">${url ? `<a class="btn" href="${esc(url)}" target="_blank" rel="noopener">${ICON.chat}Répondre dans l'app Claude</a>` : ''}</div>`;
    renderDemande(b);
    return;
  }
  // La saisie reste la même d'un rafraîchissement à l'autre : la refaire fermerait le clavier et perdrait la frappe en cours.
  if (!$('#c-msg')) {
    // #c-demande : au-dessus de tout, ce que Claude Code attend du propriétaire, question à choix ou autorisation (attente.js).
    foot.innerHTML = `<div id="c-demande"></div><div id="c-haut"></div><div class="write"><textarea id="c-msg" rows="1" placeholder="Message" aria-label="Message à l'agent"></textarea>
      <div class="bas"><label class="joint" aria-label="Joindre un fichier"><input type="file" id="c-fichier" multiple>${ICON.plus}</label><span class="choix" id="c-choix"></span><span class="vide"></span>
      <button class="ctx" id="c-ctx" hidden></button><button class="send" id="c-send" aria-label="Envoyer">${ICON.send}</button></div></div>`;
    renderComposer.haut = '';
    place.observe($('#c-msg')); // raccourcie par une erreur affichée, elle montre encore ce qu'on écrit
  }
  const cites = pointsOf(b).filter((x) => F.cites.has(x.id)), t = $('#c-msg'), draft = drafts[b.nom] || '';
  // « / » seul ou suivi d'un début de nom : ce qui se lance dans la session, à la place des réponses rapides
  const mot = /^\/([\w:.-]*)$/.exec(draft), tous = mot ? (F.cmds || []).filter((x) => x.nom !== mot[1] && x.nom.includes(mot[1])) : [];
  const cmds = [...tous.filter((x) => x.nom.startsWith(mot && mot[1])), ...tous.filter((x) => !x.nom.startsWith(mot && mot[1]))];
  const cite = cmds.length ? null : arobase(draft);
  const garde = cotes[b.nom] ? `<button class="garde" data-reprend><b>Message gardé</b><span>${esc(cotes[b.nom].replace(/\s+/g, ' ').trim().slice(0, 120))}</span></button>` : '';
  const haut = accordHtml(b) + conseilHtml(b, draft) + garde + (cmds.length ? `<div class="cmds">${cmds.map((x) => `<button data-cmd="${esc(x.nom)}"><b>/${esc(x.nom)}</b><span>${esc(x.description)}</span></button>`).join('')}</div>` : cite ? citationsHtml(cite, rang) : '') + coutDe(b) +
    (b.neuve ? sujetHtml(b.nom) : '') + enPlusHtml(b) + jointesHtml(b.nom) +
    (cites.length ? `<div class="cites">${cites.map((c) => `<div><span><b>${esc(c.titre)}</b> ${esc(c.ou)}</span><button data-decite="${esc(c.id)}" aria-label="Retirer">×</button></div>`).join('')}</div>` : '') + (cmds.length || cite ? '' : quickHtml(b));
  if (haut !== renderComposer.haut) $('#c-haut').innerHTML = renderComposer.haut = haut;
  renderDemande(b);
  renderReglage(b, force);
  renderEnvoi(b);
  if (t.value !== draft) t.value = draft;
  grow();
}

// « @ » : ce qui peut se citer là où on écrit (citer.js). Les flèches choisissent, Entrée ou Tab posent, Échap laisse le « @ » tel quel.
let rang = 0, laisse = '';

function arobase(texte) {
  const t = $('#c-msg'), x = texte.includes('@') && citations(texte, t.value === texte ? t.selectionStart : texte.length);
  if (!x || laisse && texte.startsWith(laisse)) return null;
  rang = Math.min(rang, x.trouves.length - 1);
  return x;
}

export function citerElement(k) {
  const b = F && branchByName(F.nom), texte = (b && drafts[b.nom]) || '', x = b && arobase(texte);
  if (!x || !x.trouves[k]) return;
  const avant = texte.slice(0, x.debut) + x.trouves[k].texte, apres = texte.slice(x.debut + 1 + x.mots.length);
  rang = 0;
  ecrireDans(`${avant}${/^[\s,.;:!?)]/.test(apres) ? '' : ' '}${apres}`, avant.length + (/^[,.;:!?)]/.test(apres) ? 0 : 1));
  noter(b.nom);
}

function toucheArobase(e) { // vrai : la touche était pour la liste
  const b = F && branchByName(F.nom), x = b && ['ArrowDown', 'ArrowUp', 'Enter', 'Tab', 'Escape'].includes(e.key) && !e.isComposing && !e.shiftKey && !e.metaKey && !e.ctrlKey && arobase(drafts[b.nom] || '');
  if (!x || $('[data-cite]') === null) return false;
  e.preventDefault();
  if (e.key === 'Enter' || e.key === 'Tab') { citerElement(rang); return true; }
  if (e.key === 'Escape') laisse = drafts[b.nom].slice(0, x.debut + 1);
  else rang = (rang + (e.key === 'ArrowDown' ? 1 : x.trouves.length - 1)) % x.trouves.length;
  renderComposer(b);
  $('[data-cite][aria-selected="true"]')?.scrollIntoView({ block: 'nearest' });
  return true;
}

// Rien d'écrit et l'agent travaille : à la place d'Envoyer, de quoi l'arrêter.
let arretDepuis = 0;

function renderEnvoi(b) {
  const btn = $('#c-send'), c = (F && F.conv) || convOf(b) || {};
  if (!btn || btn.querySelector('.tourne')) return; // il attend le service
  const vide = !(drafts[b.nom] || '').trim() && !jointesDe(b.nom).length && !F.cites.size && !aRegler(reglageDe(b));
  const arret = vide && !F.envoi && !b.neuve && c.etat === 'travaille' && !!c.joignable; // la conversation relue sait avant la carte qu'une session vient de reprendre
  btn.disabled = !!F.envoi;
  if (btn.classList.contains('arret') === arret) return;
  if (arret) arretDepuis = Date.now();
  btn.classList.toggle('arret', arret);
  btn.innerHTML = arret ? ICON.arret : ICON.send;
  btn.setAttribute('aria-label', arret ? 'Arrêter' : 'Envoyer');
}

export function toucherEnvoi(btn) {
  if (!btn.classList.contains('arret')) return sendDraft();
  if (Date.now() - arretDepuis > 800) arreterAgent(btn); // sinon, « Envoyer » venait de laisser sa place : un second toucher ne coupe rien
}

const serre = (t) => String(t || '').replace(/\s+/g, '');
const partis = {}; // par branche : ce qui vient de partir, à rendre s'il est arrêté avant d'avoir été lu
const ARRETES = { agent: 'Arrêté', sous_agents: 'Sous-agents arrêtés', message: 'Arrêté, ton message est revenu' };

export function rendre(b, f) { // l'agent n'en a rien lu : texte, fichiers et points cités reviennent, devant ce qui a pu s'écrire depuis
  const dernier = ((f.conv && f.conv.messages) || []).filter((m) => m.qui === 'moi').pop(), p = partis[b.nom];
  const mien = p && (!dernier || serre(p.message) === serre(dernier.texte)); // sinon, parti d'un autre appareil : ses mots, tels que le journal les garde
  const cites = mien && F === f; // la fiche fermée a oublié ses points : ils reviennent alors dans le texte
  drafts[b.nom] = [cites ? p.texte : mien ? p.message : dernier ? dernier.texte : '', drafts[b.nom]].filter((x) => (x || '').trim()).join('\n');
  if (cites) p.cites.forEach((id) => f.cites.add(id));
  if (mien) jointesDe(b.nom).push(...p.jointes);
}

async function arreterAgent(btn) {
  const b = F && branchByName(F.nom), f = F;
  if (!b) return;
  unfail();
  const r = await busy(btn, '', () => post('interrompre', { tache: b.tache.nom }).catch(() => null));
  if (!r || !r.ok) fail(`Pas arrêté${r && r.body.erreur ? ` : ${r.body.erreur}` : ''}`);
  else {
    toast(ARRETES[r.body.etat]);
    if (r.body.etat === 'message') rendre(b, f);
  }
  if (F !== f) return;
  if (r && r.ok && f.conv) f.conv.etat = 'attend';
  renderComposer(b);
  loadConv();
  schedule(5000);
}

// Les listes (le compte, le modèle, la réflexion) et l'anneau. Une liste ouverte ne se refait pas sous le doigt : seul un choix (force) la met à jour.
function renderReglage(b, force) {
  const box = $('#c-choix'), ici = compteDe(b), x = reglageDe(b), compte = x.compte || ici, c = x.compte ? {} : dite(b), offre = modelesDe(compte);
  const offerts = b.discussion ? PRETS.filter((a) => !refusDe(a)) : PRETS; // une discussion ne passe qu'à qui on sait tenir en lecture seule
  const libre = !estClaude(compte), passe = !b.neuve && offerts.some((a) => a !== ici); // passe : un autre compte peut prendre la suite
  const pense = (offre.length || libre) && reflechit(connecteurDe(compte));
  const reel = x.compte ? DEFAUTS[compte] || {} : montre(b) || {}; // mis en avant : ce qu'aucune réponse ne montre encore, demandé ou déjà posé
  const chaud = !!(c.modele && c.chaud_jusqua > Date.now() / 1000), dedans = box.contains(document.activeElement);
  const sig = JSON.stringify([compte, passe && offerts, offre, x.modele, x.effort, c.modele, c.effort, chaud && Math.round(num(c.contexte) / 1e4)]);
  box.hidden = !offre.length && !pense && !passe;
  if (!box.hidden && sig !== box.dataset.sig && (force || !dedans)) {
    const actif = dedans ? document.activeElement.id : '';
    box.dataset.sig = sig;
    box.innerHTML = (passe ? choisiHtml('c-compte', 'compte', SIGLES[compte] || compte, '', optionsCompte(compte, ici, offerts), !!x.compte) : '') +
      (offre.length ? choisiHtml('c-modele', 'modele', x.modele === reel.modele && c.modele ? nomModele(c.modele) : court(x.modele), x.modele ? court(x.modele) : 'Défaut', optionsModele(offre, x, c, chaud, libre && !(DEFAUTS[compte] || {}).modele), x.modele !== reel.modele) : '') +
      (pense ? choisiHtml('c-effort', 'effort', EFFORTS[x.effort] || 'Réflexion', '', optionsEffort(x), x.effort !== reel.effort) : '');
    if (actif && matchMedia('(pointer:fine)').matches) $('#' + actif).focus({ preventScroll: true });
  }
  const a = anneau(c), ctx = $('#c-ctx');
  ctx.hidden = !a;
  if (a && ctx.dataset.dit !== a.detail) {
    ctx.dataset.dit = a.detail;
    ctx.className = `ctx${a.p >= 0.9 ? ' ko' : a.p >= 0.7 ? ' wait' : ''}`;
    ctx.setAttribute('aria-label', a.dit);
    ctx.innerHTML = a.html;
  }
}

export const cotes = {}; // par branche : le message en préparation, mis de côté le temps d'une commande (elle part seule)

function rendreCote(nom) { // la commande est partie, ou effacée : le message revient
  if (!cotes[nom] || (drafts[nom] || '').trim()) return false;
  drafts[nom] = cotes[nom];
  delete cotes[nom];
  return true;
}

export function reprendreCote() { // toucher « Message gardé » : il revient, la commande en préparation s'en va
  const b = F && branchByName(F.nom);
  if (!b || !cotes[b.nom]) return;
  drafts[b.nom] = '';
  rendreCote(b.nom);
  ecrireDans(drafts[b.nom]);
}

export function ecrireDans(texte, curseur = texte.length) { // remplit la saisie et y place le curseur
  const b = F && branchByName(F.nom);
  if (!b) return;
  const avant = drafts[b.nom] || '';
  if (texte.startsWith('/') && avant.trim() && !avant.startsWith('/')) cotes[b.nom] = cotes[b.nom] ? `${cotes[b.nom]}\n${avant}` : avant;
  drafts[b.nom] = texte;
  renderComposer(b);
  const t = $('#c-msg');
  t.focus();
  t.setSelectionRange(curseur, curseur);
}

export function renommer(avant, apres) { // la branche a changé de nom : ce qui s'y préparait la suit
  if (drafts[avant] && !drafts[apres]) drafts[apres] = drafts[avant];
  jointesDe(apres).push(...jointesDe(avant).splice(0));
  delete drafts[avant];
}

function grow() {
  const t = $('#c-msg');
  if (!t) return;
  const y = t.scrollTop, fin = t.selectionStart === t.value.length;
  t.style.height = 'auto';
  t.style.height = `${t.scrollHeight}px`;
  t.scrollTop = fin ? t.scrollHeight : y;
}

function choisir(cle, valeur) { // pour le prochain message
  const b = F && branchByName(F.nom);
  if (!b) return;
  const { modele, effort, compte } = reglageDe(b);
  if (cle !== 'compte') choix[b.nom] = { modele, effort, ...(compte ? { compte } : {}), [cle]: valeur === 'defaut' ? '' : valeur };
  else if (valeur === compteDe(b)) delete choix[b.nom];
  else choix[b.nom] = { modele: '', effort: '', ...DEFAUTS[valeur], compte: valeur };
  if (b.neuve) noter(b.nom);
  renderComposer(b, true);
}

// Suivre le conseil (conseil.js) : ce compte prendra la suite. Un message est proposé s'il n'a rien écrit ; il le relit, et c'est lui qui l'envoie.
export function passerA(compte) {
  const b = F && branchByName(F.nom);
  if (!b || b.neuve) return;
  if (compte !== compteDe(b) && !(drafts[b.nom] || '').trim()) drafts[b.nom] = `Reprends là où l'agent d'avant s'est arrêté${b.discussion ? '' : ', et finis ce qui était en cours'}.`;
  choisir('compte', compte);
}

document.addEventListener('change', (e) => {
  const t = e.target;
  if (t.dataset && t.dataset.choix && t.value) choisir(t.dataset.choix, t.value);
});

let relit = null;

document.addEventListener('input', (e) => {
  if (e.target.id !== 'c-msg' || !F) return;
  const avant = drafts[F.nom] || '';
  drafts[F.nom] = e.target.value;
  noter(F.nom);
  renderEnvoi(branchByName(F.nom));
  const rendu = rendreCote(F.nom); // la commande effacée, le message mis de côté revient
  grow();
  clearTimeout(relit);
  relit = setTimeout(() => { const b = F && branchByName(F.nom); if (b && b.neuve) renderComposer(b); }, 400); // un sujet proche, un départ effacé à la main
  if (avant.includes('@') || e.target.value.includes('@')) { rang = 0; if (!e.target.value.startsWith(laisse)) laisse = ''; }
  if (rendu || [avant, e.target.value].some((x) => x.startsWith('/') || x.includes('@'))) renderComposer(branchByName(F.nom)); // la liste suit la frappe
});

document.addEventListener('keydown', (e) => { // au clavier d'un ordinateur : Entrée envoie, Maj+Entrée va à la ligne
  if (e.target.id !== 'c-msg' || toucheArobase(e) || e.key !== 'Enter' || e.isComposing) return;
  if (e.metaKey || e.ctrlKey || (!e.shiftKey && matchMedia('(pointer:fine)').matches)) { e.preventDefault(); sendDraft(); }
});

let refus = null; // le dernier envoi refusé { nom, message, draft, saisie } ; saisie : il est revenu dans la saisie, on l'y voit

export function envoyerSansChanger() { // seul le réglage a échoué : CET envoi part avec celui de la session, jamais ce qui est ouvert ou écrit depuis
  const r = refus, b = r && F && F.nom === r.nom && !F.envoi && branchByName(r.nom);
  if (!b) return;
  delete choix[b.nom];
  renderComposer(b, true);
  if (r.saisie) sendDraft(); // tel qu'on le voit, retouché ou non
  else envoyer(b, r.message, r.draft && { ...r.draft, aCote: true });
}

function sendDraft() {
  const b = F && branchByName(F.nom), t = $('#c-msg');
  if (!b || !t || F.envoi) return;
  if (b.neuve) return lancerTache(b);
  const cites = pointsOf(b).filter((x) => F.cites.has(x.id)), text = t.value.trim(), jointes = jointesDe(b.nom).slice();
  if (jointes.some((i) => !i.nom)) return toast('Fichier en cours d’envoi');
  const passe = reglageDe(b).compte;
  if (!text && !cites.length && !jointes.length) return passe ? toast(`Dis à ${NOMS[passe]} quoi faire`) : aRegler(reglageDe(b)) && sessionLive(b) ? regler(b) : toast('Message vide');
  envoyer(b, quoteMessage(cites, text), { texte: t.value, cites: new Set(F.cites), jointes });
}

async function regler(b) { // le modèle ou la réflexion seuls, sans message : une session qui tourne
  const x = reglageDe(b), r = await busy($('#c-send'), '', () => post('ecrire', { tache: b.tache.nom, message: '', ...x.demande }).catch(() => null));
  if (!r || !r.ok) { doutes.add(b.nom); return fail(`Pas réglé${r && r.body.erreur ? ` : ${r.body.erreur}` : ''}`); }
  poser(b, x, r);
  toast('Réglé');
  if (F && F.nom === b.nom) renderComposer(b);
}

export async function envoyer(b, message, draft) { // `draft` : ce qui vient de la saisie ; `aCote` : elle tient autre chose, qui reste
  if (F.envoi) return;
  if (message.length > 12000) return fail('Message trop long');
  unfail();
  const f = F;
  const jointes = (draft && draft.jointes) || [];
  if (draft && !draft.aCote) { drafts[b.nom] = ''; f.cites.clear(); jointesDe(b.nom).length = 0; }
  f.sel.clear();
  // `avant` : les messages déjà là. Le journal ne rend que les derniers : compter les textes égaux ne dirait rien quand un
  // ancien sort de la fenêtre à l'arrivée du nouveau (deux images seules ont le même texte, vide).
  f.envoi = { texte: message, ...enPieces(jointes), t: Date.now(), avant: new Set(f.conv ? f.conv.messages.map((m) => m.id) : []) };
  f.onglet = 'conversation';
  renderFiche();
  const x = reglageDe(b), r = await post('ecrire', { tache: b.tache.nom, message, ...x.demande, ...(jointes.length ? { fichiers: jointes.map((i) => i.nom) } : {}) }).catch(() => null);
  if (!r || !r.ok) {
    f.envoi = null;
    const ici = F && F.nom === b.nom; // sinon, la fiche a été fermée ou changée pendant l'essai
    refus = { nom: b.nom, message, draft, saisie: !drafts[b.nom] && !(jointes.length && jointesDe(b.nom).length) };
    if (aRegler(x)) doutes.add(b.nom); // le réglage passe avant le message : il a pu être pris
    if (jointes.length && !jointesDe(b.nom).length) jointesDe(b.nom).push(...jointes);
    if (draft && !drafts[b.nom]) { drafts[b.nom] = draft.texte; draft.cites.forEach((id) => (ici ? F : f).cites.add(id)); }
    else if (!draft && !drafts[b.nom]) drafts[b.nom] = message; // rien ne se perd : il reste à renvoyer
    if (ici) renderFiche();
    return fail(`Message pas envoyé${ici ? '' : ` à « ${titleOf(b)} »`}${r && r.body.erreur ? ` : ${r.body.erreur}` : ''}`,
      ici && r && r.body.sans_reglage && ['sans-reglage', 'Envoyer sans changer']);
  }
  poser(b, x, r);
  confie(b.nom, message);
  partis[b.nom] = { message, texte: draft ? draft.texte : message, jointes, cites: (draft && draft.cites) || new Set() };
  if (draft && !draft.aCote) renvoyee(b, message, jointes, r);
  rendreCote(b.nom);
  toast(r.body.etat === 'reprise' ? 'Session reprise' : 'Envoyé');
  if (F === f) { f.vu = ''; renderComposer(b); loadConv(); }
  schedule(5000);
}
