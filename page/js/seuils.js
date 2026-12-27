// Les seuils de dépense d'une tâche (atboard/seuils/) : leur réglage, ce qu'une carte et une fiche en disent, « Continuer ». Le service juge ;
// ici, `tache.seuil` : { alerte, limite, tranche, atteint, part, arret: { etat, raison, rendu } }, ou rien tant que rien n'est franchi.
import { poserAjustes } from './ajustes.js';
import { $, busy, esc, fail, num, toast } from './base.js';
import { canWrite, convOf, sessionLive } from './branches.js';
import { render } from './cartes.js';
import { coutTexte } from './conso.js';
import { loadConv } from './conversation.js';
import { D } from './etat.js';
import { F } from './fiche.js';
import { api, post, schedule } from './reseau.js';
import { dollars, plural } from './textes.js';

const de = (b) => (b && b.tache && b.tache.seuil) || {};
export const coupe = (b) => !!de(b).arret; // son tour n'est pas allé au bout
const reste = (x) => esc(dollars(num(x.tranche)));
const compte = (b) => `<strong>${esc(coutTexte(b.tache.jetons))}</strong> pour un arrêt à ${esc(dollars(num(de(b).limite)))}`;
// Arrêté pour de bon : un agent peut se réveiller ensuite, le temps que le relevé suivant le recoupe.
const arrete = (b) => de(b).arret.etat === 'arrete' && !(sessionLive(b) && (convOf(b) || {}).etat === 'travaille');
const titre = (b) => (arrete(b) ? 'Arrêté : seuil atteint' : 'Seuil atteint');
const RENDU = ' Ton dernier message n\'avait pas été lu : renvoie-le.';

// L'agent devant son seuil d'arrêt, comme `agentDe` (branches.js) ; null : c'est à l'état de sa conversation de le dire.
export function agentAuSeuil(b) {
  const x = de(b).arret;
  if (!x || x.etat === 'demande') return null;
  return arrete(b) ? ['wait', 'Arrêté', titre(b)] : ['wait', titre(b), 'Seuil atteint, arrêt à refaire', x.raison || 'Il s\'est remis au travail : le prochain relevé l\'arrête'];
}

function suiteDe(b) { // ce qui se passe maintenant
  const x = de(b).arret;
  if (x.etat === 'demande') return "Il attend ta réponse, et s'arrêtera ensuite.";
  if (arrete(b)) return '';
  return x.raison ? `L'arrêt n'a pas pris, il se retente au prochain relevé : ${esc(x.raison)}.` : "L'agent s'est remis au travail : l'arrêt se retente au prochain relevé.";
}

export const seuilChip = (b) => (de(b).alerte && !de(b).arret ? `<span class="chip wait">Alerte : ${esc(dollars(num(de(b).alerte)))} passés</span>` : '');
export const seuilBouton = (b, cls = '') => (de(b).arret && canWrite(b) ? `<button class="btn ${cls}" data-continuer="${esc(b.tache.nom)}">Continuer, ${reste(de(b))} de plus</button>` : '');

export function seuilCarte(b) {
  return de(b).arret ? `<div class="ask"><b>${titre(b)}</b>${compte(b)}. ${suiteDe(b)}</div>` : '';
}

export function seuilFiche(b) { // sous la consommation
  const x = de(b), dit = [];
  if (x.sans_prix) return '<p class="note">Seuils de dépense : sans effet ici, ce modèle n\'a pas de prix connu.</p>';
  if (x.alerte) dit.push(`Seuil d'alerte passé : ${esc(dollars(num(x.alerte)))}.`);
  if (x.atteint) dit.push(`Seuil d'arrêt atteint : ${compte(b)}. ${x.arret ? suiteDe(b) : ''}`);
  if (!dit.length) return '';
  if (x.part) dit.push(`Ses sous-agents : ${num(x.part)}\u202f% du coût.`);
  return `<section class="bloc"><h4>Seuils de dépense</h4>${dit.map((t) => `<p class="note">${t}</p>`).join('')}${x.arret ? `<div class="actions">${seuilBouton(b)}</div>` : ''}</section>`;
}

export function accordHtml(b) { // au-dessus de la saisie : ce qu'un message accorde, avant qu'il parte
  const x = de(b);
  if (!x.atteint) return '';
  const dit = !x.arret ? `Seuil d'arrêt atteint : ${compte(b)}.` : `${titre(b)}, ${compte(b)}. ${suiteDe(b)}${x.arret.rendu ? RENDU : ''}`;
  return `<div class="accord"><p>${dit} Lui écrire accorde ${reste(x)} de plus.</p>${seuilBouton(b)}</div>`;
}

export async function continuer(btn) {
  const b = D.branches.find((x) => x.tache && x.tache.nom === btn.dataset.continuer);
  if (!b) return;
  const r = await busy(btn, 'Envoi', () => post('continuer', { tache: b.tache.nom }).catch(() => null));
  if (!r || !r.ok) return fail(`Pas relancé : ${(r && r.body.erreur) || 'service injoignable'}`);
  toast(`${dollars(num(de(b).tranche))} de plus accordés`);
  Object.assign(b.tache.seuil, { arret: null, atteint: false });
  render();
  if (F && F.nom === b.nom) loadConv();
  schedule(1500);
}

// Leur réglage, en tête du volet « Utilisation ».
export async function montrerSeuils(el) {
  const r = await api('seuils').catch(() => null);
  if (!r || !r.ok || !r.body.ajustes || !el.isConnected) return;
  const { ajustes, recentes: n } = r.body;
  el.innerHTML = `<section class="bloc"><h4>Seuils de dépense, par tâche<small>équivalent API</small></h4>
    <p class="note">Alerte : tu es prévenu, l'agent continue. Arrêt : l'agent s'arrête et attend ta décision. Un champ vide est éteint.</p>
    <div data-ajustes="seuils"></div>
    ${n ? `<p class="note">Pour choisir, tes tâches des ${num(n.jours)} derniers jours : <b>${dollars(num(n.mediane))}</b> en médiane, <b>${dollars(num(n.max))}</b> pour la plus chère, sur ${plural(num(n.combien), 'tâche')}.</p>` : ''}
    <p class="note">C'est le prix de ces jetons par l'API, pas une facture. Les sous-agents comptent. Le relevé passe toutes les deux minutes : un arrêt peut venir un peu après le seuil. Un modèle sans prix connu ici n'a pas de coût, et les seuils ne s'y appliquent pas.</p></section>`;
  poserAjustes($('[data-ajustes]', el), ajustes);
}
