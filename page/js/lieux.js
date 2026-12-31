// Où passent les tests d'une PR, et ce que GitHub en a refusé (atboard/pr/refus.py).
import { esc } from './base.js';

export const refusDit = (p) => (p && p.refus ? `GitHub n'a pas lancé les tests : ${p.refus.raison}` : '');

// Sur la carte d'une PR : GitHub la dit en échec, alors que rien n'a tourné. Personne n'a rien à y corriger.
export function refusHtml(b) {
  const p = b.pr;
  if (!p || p.etat !== 'OPEN' || p.ci !== 'refusee') return '';
  return `<div class="ask"><b>GitHub n'a pas lancé les tests</b>${esc(p.refus.raison)}. Le code n'y est pour rien.</div>`;
}
