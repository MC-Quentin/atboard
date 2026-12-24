// La charge de la machine sur 24 heures : sa tuile dans la bande, et le graphique que déroule la machine. Un point toutes les cinq
// minutes, notés par le service (atboard/machine/courbe.py) ; ce qu'il n'a pas vu reste un blanc, jamais une ligne tirée par-dessus.
import { renderAgents } from './bandeau.js';
import { $, num } from './base.js';
import { vers } from './reglages.js';
import { hhmm } from './textes.js';

const SERIES = [['processeur', 'Processeur'], ['memoire', 'Mémoire']], JOUR = 86400, GARDE = 60000;
let C = null, demandee = 0, vu = -1; // C : { points: [[heure, processeur, mémoire], …], fin } ; vu : le point dont on lit le détail

const pct = (v) => (v == null ? '–' : `${num(v)}\u202f%`);
const dernier = (n) => (C.points.at(-1)[n] ?? C.points.findLast((x) => x[n] != null)?.[n]);

export async function refreshCharge() { // appelée à chaque dessin : la page n'en demande une neuve qu'une fois par minute
  if (document.hidden || Date.now() - demandee < GARDE) return;
  demandee = Date.now();
  const r = await fetch(vers('/traitements.json?courbe=1'), { cache: 'no-store', signal: AbortSignal.timeout(8000) }).then((x) => (x.ok ? x.json() : null)).catch(() => null);
  const c = r && r.courbe;
  if (c) {
    const points = c.processeur.map((p, i) => [c.fin - (c.processeur.length - 1 - i) * c.pas, p, c.memoire[i]]);
    C = { points: [...points, [r.t, ...c.maintenant]], fin: r.t };
  } else if (C && Date.now() / 1000 - C.fin > 900) C = null; // une courbe arrêtée passerait pour celle de maintenant
  renderAgents();
}

const X = (t) => 100 - (100 * (C.fin - t)) / JOUR;
function trait(n) { // un morceau par suite de points sans trou
  let d = '', suit = false;
  for (const x of C.points) {
    if (X(x[0]) < 0) continue;
    if (x[n] != null) d += `${suit ? 'L' : 'M'}${X(x[0]).toFixed(2)} ${100 - num(x[n])}${suit ? '' : 'h0'}`;
    suit = x[n] != null;
  }
  return `<path class="s${n}" d="${d}"/>`;
}
const dessin = () => `<svg class="courbe" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">${SERIES.map((_, i) => trait(i + 1)).join('')}</svg>`;
const legende = () => `<span class="cles">${SERIES.map(([, nom], i) => `<span><i class="p${i + 1}"></i>${nom} <b>${pct(dernier(i + 1))}</b></span>`).join('')}</span>`;

export function chargeTile(ouvert) {
  if (!C) return `<button class="agent long" data-act="machine" aria-expanded="${ouvert}" aria-controls="machine"><span class="k">Charge · 24 h</span><span class="v">—</span><span class="s">Relevé en attente</span></button>`;
  return `<button class="agent long" data-act="machine" aria-expanded="${ouvert}" aria-controls="machine" aria-label="Charge sur 24 heures : ${SERIES.map(([, nom], i) => `${nom.toLowerCase()} ${pct(dernier(i + 1))}`).join(', ')}"><span class="k">Charge · 24 h</span>${legende()}${dessin()}</button>`;
}

function chiffres() { // heure par heure, la plus récente d'abord : la moyenne de ses points
  const heures = new Map();
  for (const x of C.points) { const h = Math.floor(x[0] / 3600); heures.set(h, [...(heures.get(h) || []), x]); }
  const moyenne = (l, n) => { const v = l.map((x) => x[n]).filter((x) => x != null); return v.length ? Math.round(v.reduce((s, x) => s + num(x), 0) / v.length) : null; };
  return [...heures].reverse().filter(([, l]) => l.some((x) => x[1] != null || x[2] != null)).map(([h, l]) => `<tr><th scope="row">${hhmm(h * 3600)}</th><td>${pct(moyenne(l, 1))}</td><td>${pct(moyenne(l, 2))}</td></tr>`).join('');
}

export function renderCharge(ouvert) { // le grand, au-dessus de ce qui tourne
  const el = $('#charge'), de = ouvert ? C : null;
  if (de === renderCharge.de) return;
  renderCharge.de = de;
  vu = -1;
  if (!de) { el.innerHTML = ''; return; }
  const heures = Array.from({ length: 5 }, (_, i) => C.fin - JOUR + (i * JOUR) / 4), deplie = $('details', el)?.open, actif = el.contains(document.activeElement);
  el.innerHTML = `<div class="tete-charge"><h4>Charge sur 24 heures</h4>${legende()}</div>
    <div class="plan" tabindex="0" role="img" aria-label="${SERIES.map(([, nom], i) => `${nom} : ${pct(dernier(i + 1))}`).join(', ')}. Le détail est dans « Chiffres ».">${[100, 50].map((v) => `<small style="top:${100 - v}%">${pct(v)}</small>`).join('')}${dessin()}<u hidden></u><div class="infobulle" role="status" hidden></div></div>
    <div class="bornes">${heures.map((t, i) => `<small>${i === 4 ? 'Maintenant' : hhmm(t)}</small>`).join('')}</div>
    <details><summary>Chiffres</summary><table class="conso-table"><thead><tr><td></td>${SERIES.map(([, nom]) => `<th scope="col">${nom}</th>`).join('')}</tr></thead><tbody>${chiffres()}</tbody></table></details>`;
  if (deplie) $('details', el).open = true;
  if (actif) $('.plan', el).focus({ preventScroll: true });
}

// Le détail d'un moment : le point le plus proche du doigt ou du curseur ; au clavier, d'une flèche à l'autre.
function montrer(n) {
  const plan = $('#charge .plan'), x = C && C.points[n];
  if (!plan) return;
  vu = x ? n : -1;
  $('u', plan).hidden = $('.infobulle', plan).hidden = !x;
  if (!x) return;
  $('u', plan).style.left = `${X(x[0]).toFixed(2)}%`;
  $('.infobulle', plan).style.left = `${Math.min(84, Math.max(16, X(x[0]))).toFixed(1)}%`; // sans sortir du cadre
  $('.infobulle', plan).innerHTML = `<small>${hhmm(x[0])}</small>${SERIES.map(([, nom], i) => `<span><i class="p${i + 1}"></i>${pct(x[i + 1])}<small>${nom}</small></span>`).join('')}`;
}
const suivre = (e) => {
  const plan = C && e.target.closest && e.target.closest('#charge .plan');
  if (!plan) { if (vu >= 0) montrer(-1); return; }
  const cadre = plan.getBoundingClientRect(), t = C.fin - JOUR * (1 - (e.clientX - cadre.left) / Math.max(1, cadre.width));
  montrer(C.points.reduce((m, x, i) => (Math.abs(x[0] - t) < Math.abs(C.points[m][0] - t) ? i : m), 0));
};
for (const quoi of ['pointermove', 'pointerdown']) document.addEventListener(quoi, suivre);
document.addEventListener('focusout', (e) => { if (vu >= 0 && e.target.matches('#charge .plan')) montrer(-1); });
document.addEventListener('keydown', (e) => {
  const pas = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
  if (!pas || !C || !e.target.matches || !e.target.matches('#charge .plan')) return;
  e.preventDefault();
  montrer(Math.min(C.points.length - 1, Math.max(0, vu < 0 ? C.points.length - 1 : vu + pas)));
});
