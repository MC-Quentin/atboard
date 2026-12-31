// Fusionné n'est pas livré : ce qui est arrivé dans la branche principale tourne-t-il en production, composant par composant ? Le service dit, pour chacun,
// les commits de cette branche qu'il n'a pas (atboard/livraison/contenu.py). Un projet qui ne dit aucune livraison se compare à sa dernière version publiée.
import { D } from './etat.js';
import { esc } from './base.js';
import { cap } from './textes.js';

const LIVRE = { oui: 'en production', non: 'pas encore en production', inconnu: 'livraison inconnue', court: { oui: 'livrée', non: 'à livrer', partie: 'livrée en partie' } };
const PUBLIE = { oui: 'publié', non: 'pas encore publié', inconnu: 'publication inconnue', court: { oui: 'publiée', non: 'à publier' } };
const lieux = () => (D.livraison && D.livraison.contenu) || (D.publication && D.publication.contenu) || [];
const mots = () => (D.livraison && D.livraison.contenu ? LIVRE : PUBLIE);
export const signatureArrivee = () => lieux().map((x) => [x.composant, x.connu, x.manque.length, x.manque[0]].join()).join(';');

// { etat, dit, court } de ce commit de la branche principale ; null : pas de commit connu, ou un projet qui ne livre ni ne publie rien.
function arrivee(commit) {
  const l = lieux(), m = mots();
  if (!commit || !l.length) return null;
  const etats = l.map((x) => (!x.connu ? 'inconnu' : x.manque.includes(commit) ? 'non' : 'oui')), seul = etats.every((x) => x === etats[0]) && etats[0];
  if (seul) return { etat: seul, dit: m[seul], court: m.court[seul] || '' };
  const sur = (etat) => l.filter((_, k) => etats[k] === etat).map((x) => x.composant).join(', '), dits = [['oui', 'en production sur'], ['non', 'pas encore sur'], ['inconnu', 'inconnu sur']];
  return { etat: 'partie', dit: dits.filter(([e]) => sur(e)).map(([e, mot]) => `${mot} ${sur(e)}`).join(' ; '), court: etats.includes('oui') && etats.includes('non') ? m.court.partie : '' };
}

export const arriveeDePr = (n) => arrivee(((D.fusions || {})[n] || {}).commit);

export function arriveeDuCommit(sha) { // un commit de la branche principale même, pas celui d'une branche qu'elle a reçue
  const parents = new Map(D.commits.map((c) => [c.s, c.p[0]]));
  for (let s = D.main.tete; s && parents.has(s); s = parents.get(s)) if (s === sha) return arrivee(s);
  return null;
}

export const arriveeHtml = (a) => (a ? `<span class="chip ${a.etat === 'oui' ? 'ok' : ''}">${esc(cap(a.dit))}</span>` : '');

// Ce qu'est devenue une tâche finie : { pr, commit, t, discussion } de sa fiche.
export function devenir(x) {
  if (x.discussion) return '';
  if (!x.pr && !x.commit) return 'rien à livrer';
  if (!x.pr) return x.t < D.genere ? (arrivee(x.commit) || {}).dit || '' : ''; // posé depuis ces données : elles n'en savent rien
  if ((D.fusions || {})[x.pr]) return (arriveeDePr(x.pr) || {}).dit || '';
  if ((D.passees || []).some((q) => q.numero === x.pr && q.etat !== 'MERGED')) return 'fermée sans fusion';
  return lieux().length ? mots().inconnu : '';
}
