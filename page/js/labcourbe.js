// L'évolution d'une mesure, d'un relevé au suivant. Un point se touche, se survole ou prend le focus : sa valeur s'écrit au-dessus.
import { esc } from './base.js';
import { dayMonth, hhmm } from './textes.js';

const HAUT = 72;

// `points` : [{ id, t, etiquette, commit, valeur, dit }], du plus ancien au plus récent ; `borne` : { valeur, dit }, ce qu'il ne faut pas passer.
export function courbeHtml(points, ici, borne) {
  if (points.length < 2) return '';
  const max = Math.max(...points.map((p) => p.valeur), borne ? borne.valeur : 0) * 1.1 || 1; // depuis zéro : un écart se voit à sa taille
  const x = (k) => 100 * k / (points.length - 1), y = (v) => HAUT - HAUT * v / max;
  const dit = (p) => `<b>${esc(p.dit)}</b> ${esc([`${dayMonth(p.t)} à ${hhmm(p.t)}`, p.etiquette, (p.commit || '').slice(0, 8)].filter(Boolean).join(' · '))}`;
  const vu = points.find((p) => p.id === ici) || points[points.length - 1];
  return `<figure class="evolution"><figcaption aria-live="polite">${dit(vu)}</figcaption>
    <div class="trace"><svg viewBox="0 0 100 ${HAUT}" preserveAspectRatio="none" aria-hidden="true">${borne ? `<line class="borne" x1="0" x2="100" y1="${y(borne.valeur)}" y2="${y(borne.valeur)}"/>` : ''}
      <polyline points="${points.map((p, k) => `${x(k)},${y(p.valeur)}`).join(' ')}"/></svg>
      ${points.map((p, k) => `<button data-lab="point"${p === vu ? ' class="vu"' : ''} style="left:${x(k)}%;top:${y(p.valeur)}px" data-dit="${esc(dit(p))}" aria-label="${esc(dit(p).replace(/<\/?b>/g, ''))}"></button>`).join('')}</div>
    <div class="axe"><span>${esc(dayMonth(points[0].t))}</span>${borne ? `<span>Trait : ${esc(borne.dit)}</span>` : ''}<span>${esc(dayMonth(points[points.length - 1].t))}</span></div></figure>`;
}

export function montrerPoint(bouton) {
  const figure = bouton.closest('figure');
  figure.querySelectorAll('.vu').forEach((x) => x.classList.remove('vu'));
  bouton.classList.add('vu');
  figure.querySelector('figcaption').innerHTML = bouton.dataset.dit; // écrit et échappé ici, plus haut
}
