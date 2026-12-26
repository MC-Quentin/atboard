// Le volet « Utilisation » des réglages : ce que chaque compte a consommé, jour après jour, et par où c'est passé. Un graphe par
// compte, chacun à son échelle : leurs unités diffèrent (un coût équivalent API pour Claude, des jetons ailleurs, ou quand aucun
// des modèles de la période n'a de prix ici).
import { renderAgents } from './bandeau.js';
import { $, esc, fail, num } from './base.js';
import { marque } from './conso.js';
import { attendre } from './parametres.js';
import { COMPTES, estClaude, NOMS } from './reglages.js';
import { api } from './reseau.js';
import { montrerSeuils } from './seuils.js';
import { dayMonth, dollars, jetons, rel } from './textes.js';

const PARTS = [['taches', 'Tâches'], ['relectures', 'Relectures et points'], ['autres', 'Hors de ce projet']];
const DUREES = [7, 30, 90];
const TUILE = 14, GARDE = 600000; // les jours d'une tuile de la bande ; elle se relit toutes les dix minutes
let lu = null, demande = 0, duree = 30; // la dernière réponse, quand elle a été demandée ; combien de jours

const quand = (jour) => new Date(`${jour}T12:00:00`).getTime() / 1000;
const cleDe = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
function joursJusqua(dernier, combien = duree) { // les jours montrés, le plus ancien d'abord : ceux où rien n'a tourné en sont
  const d = new Date(`${dernier}T12:00:00`);
  d.setDate(d.getDate() - combien);
  return Array.from({ length: combien }, () => { d.setDate(d.getDate() + 1); return cleDe(d); });
}
const rond = (v) => { const p = 10 ** Math.floor(Math.log10(v)); return [1, 2, 5, 10].map((k) => k * p).find((x) => x >= v); }; // le haut de l'échelle

function lire(compte, jours) { // [{ jour, parts: { taches: [jetons, coût] }, total: [jetons, coût], sans_prix }]
  const siens = (lu.jours || {})[compte] || {};
  return jours.map((jour) => {
    const parts = siens[jour] || {}, vus = PARTS.map(([k]) => parts[k] || [0, 0]);
    return { jour, parts, total: [0, 1].map((i) => vus.reduce((s, x) => s + num(x[i]), 0)), sansPrix: vus.some((x) => x[0] && x[1] == null) };
  });
}

const enCout = (compte, l) => estClaude(compte) && (l.some((x) => x.total[1]) || !l.some((x) => x.sansPrix));
const enJetons = (n) => `${jetons(num(n))} jetons`;

function compteHtml(compte, jours) {
  const l = lire(compte, jours), cout = enCout(compte, l), i = cout ? 1 : 0, dit = (v) => (cout ? dollars(v) : jetons(v));
  const total = l.reduce((s, x) => s + x.total[i], 0), tous = l.reduce((s, x) => s + x.total[0], 0), max = Math.max(...l.map((x) => x.total[i]));
  const tete = `<h4>${marque(compte)}<span>${esc(NOMS[compte])}</span><small>${cout ? 'équivalent API' : 'jetons'}</small></h4>`;
  if (!tous) return `<section class="bloc conso-jours">${tete}<div class="empty">Rien sur ${duree} jours</div></section>`;
  const haut = max ? rond(max) : 1, somme = `${l.some((x) => x.sansPrix) && cout ? '> ' : ''}${dit(total)}`;
  const colonne = (x) => `<i class="jour" data-jour="${x.jour}">${x.total[i] ? `<span style="height:${((100 * x.total[i]) / haut).toFixed(1)}%">${PARTS.map(([k], n) => (num((x.parts[k] || [])[i]) ? `<b class="p${n + 1}" style="flex:${num(x.parts[k][i])} 0 0"></b>` : '')).reverse().join('')}</span>` : ''}</i>`;
  const cellules = (x) => PARTS.map(([k]) => `<td>${num((x.parts[k] || [])[i]) ? dit(x.parts[k][i]) : num((x.parts[k] || [])[0]) && x.parts[k][1] == null ? enJetons(x.parts[k][0]) : '–'}</td>`).join('');
  return `<section class="bloc conso-jours">${tete}<div class="somme"><b>${somme}</b>${cout ? `<span>${jetons(tous)} jetons</span>` : ''}</div>
    <div class="graphe n${duree}" data-graphe="${esc(compte)}" tabindex="0" role="img" aria-label="${esc(`${NOMS[compte]}, ${duree} jours : ${somme}. Le détail par jour est dans « Chiffres ».`)}"><small class="haut">${dit(haut)}</small>${l.map(colonne).join('')}<div class="infobulle" role="status" hidden></div></div>
    <div class="bornes"><small>${dayMonth(quand(jours[0]))}</small><small>Aujourd'hui</small></div>
    <details><summary>Chiffres</summary><table class="conso-table"><thead><tr><td></td>${PARTS.map(([, nom]) => `<th scope="col">${esc(nom)}</th>`).join('')}</tr></thead><tbody>${l.filter((x) => x.total[0]).reverse().map((x) =>
    `<tr><th scope="row">${dayMonth(quand(x.jour))}</th>${cellules(x)}</tr>`).join('')}</tbody></table></details></section>`;
}

// La tuile d'un compte dans la bande : ses quatorze jours, sans leurs parts ; la toucher ouvre ce volet.
export function usageTile(compte) {
  const l = lu ? lire(compte, joursJusqua(lu.jour, TUILE)) : [], i = enCout(compte, l) ? 1 : 0, total = l.reduce((s, x) => s + x.total[i], 0), max = Math.max(0, ...l.map((x) => x.total[i]));
  const somme = !lu ? '—' : `${i && l.some((x) => x.sansPrix) ? '> ' : ''}${i ? dollars(total) : jetons(total)}`;
  return `<button class="agent long" data-act="usage" aria-label="${esc(`Consommation de ${NOMS[compte]}, ${TUILE} jours : ${somme}`)}"><span class="k">${marque(compte)}<span class="nom">${TUILE} jours</span><b class="total">${somme}</b></span><span class="barres">${l.map((x) =>
    `<i style="height:${max ? ((100 * x.total[i]) / max).toFixed(1) : 0}%"></i>`).join('')}</span></button>`;
}

export async function refreshUsage() { // pour les tuiles ; un échec se retente dans une minute
  if (document.hidden || Date.now() - demande < GARDE) return;
  demande = Date.now();
  const r = await api('usage').catch(() => null);
  if (r && r.ok) lu = r.body; else demande += 60000 - GARDE;
  renderAgents();
}

function rendre() {
  const corps = $('#usage');
  if (!corps) return;
  if (!lu) { corps.innerHTML = attendre('Lecture'); return; }
  const jours = joursJusqua(lu.jour);
  corps.innerHTML = `<div class="filtres"><div class="seg" role="group" aria-label="Durée">${DUREES.map((n) => `<button aria-pressed="${n === duree}" data-regler="duree" data-duree="${n}">${n} jours</button>`).join('')}</div>
      <ul class="legende">${PARTS.map(([, nom], n) => `<li><i class="p${n + 1}"></i>${esc(nom)}</li>`).join('')}</ul></div>
    ${COMPTES.map((c) => compteHtml(c, jours)).join('')}${lu.releve ? `<p class="releve">Relevé ${rel(lu.releve)}</p>` : ''}`;
}

export async function montrerUsage(el) {
  el.innerHTML = '<div id="seuils"></div><div id="usage"></div>';
  montrerSeuils($('#seuils'));
  rendre(); // la dernière lecture reste, le temps de la suivante
  const r = await api('usage').catch(() => null);
  if (!$('#usage')) return;
  if (!r || !r.ok) return fail((r && r.body.erreur) || 'Service injoignable');
  lu = r.body;
  rendre();
}

export function changerDuree(btn) {
  duree = num(btn.dataset.duree);
  rendre();
  $(`#usage [data-duree="${duree}"]`)?.focus({ preventScroll: true });
}

// Le détail d'un jour : la colonne la plus proche du doigt ou du curseur ; au clavier, d'une flèche à l'autre.
function pointer(graphe, jour) {
  const bulle = graphe.querySelector('.infobulle'), cols = [...graphe.querySelectorAll('.jour')], n = cols.findIndex((x) => x.dataset.jour === jour);
  cols.forEach((x, k) => x.classList.toggle('vu', k === n));
  bulle.hidden = n < 0;
  if (n < 0) return;
  const compte = graphe.dataset.graphe, cout = enCout(compte, lire(compte, cols.map((c) => c.dataset.jour))), [x] = lire(compte, [jour]);
  const dit = (v) => (!cout ? jetons(num(v[0])) : v[1] == null ? enJetons(v[0]) : dollars(v[1])); // sans prix ce jour-là : ses jetons
  bulle.innerHTML = `<b>${x.sansPrix && x.total[1] && cout ? '> ' : ''}${dit([x.total[0], x.sansPrix && !x.total[1] ? null : x.total[1]])}</b><small>${dayMonth(quand(jour))}</small>${PARTS.map(([k, nom], p) => (x.parts[k] ? `<span><i class="p${p + 1}"></i>${dit(x.parts[k])}<small>${esc(nom)}</small></span>` : '')).join('')}`;
  bulle.style.left = `${Math.min(74, Math.max(26, (100 * (n + 0.5)) / cols.length)).toFixed(1)}%`; // sans sortir du cadre
}

const voir = (e) => {
  const graphe = e.target.closest && e.target.closest('[data-graphe]');
  if (!graphe) return;
  const cadre = graphe.getBoundingClientRect(), cols = graphe.querySelectorAll('.jour');
  const n = Math.min(cols.length - 1, Math.max(0, Math.floor((cols.length * (e.clientX - cadre.left)) / Math.max(1, cadre.width))));
  if (cols[n] && !cols[n].classList.contains('vu')) pointer(graphe, cols[n].dataset.jour);
};
document.addEventListener('pointermove', voir);
document.addEventListener('pointerdown', voir);
const quitter = (e) => { const graphe = e.target.closest && e.target.closest('[data-graphe]'); if (graphe && !graphe.contains(e.relatedTarget)) pointer(graphe, ''); };
document.addEventListener('pointerout', (e) => { if (e.pointerType === 'mouse') quitter(e); });
document.addEventListener('focusout', quitter);
document.addEventListener('keydown', (e) => {
  const pas = { ArrowLeft: -1, ArrowRight: 1 }[e.key], graphe = pas && e.target.closest && e.target.closest('[data-graphe]');
  if (!graphe) return;
  e.preventDefault();
  const cols = [...graphe.querySelectorAll('.jour')], ici = cols.findIndex((x) => x.classList.contains('vu'));
  pointer(graphe, cols[ici < 0 ? cols.length - 1 : Math.min(cols.length - 1, Math.max(0, ici + pas))].dataset.jour);
});
