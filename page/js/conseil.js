// Quel compte vaudrait mieux que celui qui est choisi, et le quota d'une tâche qui arrive au bout. Le service juge et le dit en une phrase
// (atboard/moteurs/choix.py) ; ici elle se montre au moment du choix, avec le geste qui la suit. Rien ne change sans lui.
import { esc, num } from './base.js';
import { auTravail, proprio } from './branches.js';
import { D } from './etat.js';
import { compteDe, reglageDe } from './modele.js';
import { DEFAUTS, NOMS, PRETS } from './reglages.js';
import { genreDe } from './reponses.js';
import { dayLabel, hhmm } from './textes.js';
import { fiches } from './brouillons.js'; // en dernier : les modules s'importent en rond
import { refusDe } from './discussions.js';

const pct = (n) => `${Math.round(num(n))}\u202f%`;
const jour = (t) => { const j = dayLabel(t, true); return j[0].toLowerCase() + j.slice(1); };
const quotaDe = (b) => (proprio() && b && b.tache && !b.neuve && b.tache.quota) || null;

export const quotaChip = (b) => (quotaDe(b) && auTravail(b) ? `<span class="chip wait">Quota : ${pct(quotaDe(b).part)}</span>` : ''); // au repos, rien ne s'arrêtera

const encart = (texte, compte, mot) => `<div class="accord conseil"><p>${texte}</p>${compte && PRETS.includes(compte) ? `<button class="btn sec" data-account="${esc(compte)}">${mot} ${esc(NOMS[compte])}</button>` : ''}</div>`;

const discute = (b) => !!(b.discussion || (fiches[b.nom] || {}).discuter); // le service n'y propose qu'un compte qu'il sait tenir en lecture seule

function propose(compte, modele, genre) { // au choix d'un compte ; `limite` : la raison ne vaut que pour ce modèle-là
  const p = (((D.agents || {}).propositions || {})[genre] || {})[compte];
  if (!p || p.limite && !(modele || (DEFAUTS[compte] || {}).modele || '').toLowerCase().includes(p.limite.split(' ')[0].toLowerCase())) return '';
  return encart(esc(p.phrase), p.compte, 'Prendre');
}

export function conseilHtml(b, texte) { // au-dessus de la saisie
  if (!proprio() || !b.tache) return '';
  const x = reglageDe(b), q = quotaDe(b);
  if (b.neuve || x.compte) return discute(b) && refusDe(x.compte || compteDe(b)) ? '' : propose(x.compte || compteDe(b), x.modele, discute(b) ? 'discussion' : b.neuve ? genreDe(texte) : '');
  if (!q) return '';
  const fin = q.fin ? `, remise à zéro ${jour(q.fin)} à ${hhmm(q.fin)}` : '';
  return encart(`<strong>Quota ${q.part >= 100 ? 'épuisé' : 'bientôt épuisé'}</strong> : ${esc(NOMS[q.compte] || 'ce compte')} a utilisé ${pct(q.part)} ${esc(q.dite)}${fin}. ${q.autre ? esc(q.phrase) : 'Aucun autre compte n\'a de place connue.'}` +
    (q.autre && auTravail(b) ? ' L\'agent travaille encore : arrête-le d\'abord, ou attends qu\'il ait fini.' : ''), q.autre, 'Passer la main à');
}
