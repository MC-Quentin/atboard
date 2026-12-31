// Où passent les tests d'une PR : GitHub, cette machine, ou une machine associée (atboard/ci/lieux.py). Le choix du projet est dans les
// réglages, celui d'une PR dans sa fiche ; et ce que GitHub a refusé de lancer se dit sur sa carte (atboard/pr/refus.py).
import { $, busy, esc, fail, num, toast, unfail } from './base.js';
import { branchByName, proprio } from './branches.js';
import { D } from './etat.js';
import { attendre } from './parametres.js';
import { PROJET } from './reglages.js';
import { api, post, schedule } from './reseau.js';

let lu = null; // les réglages, tels que le service vient de les dire
const nomDe = (id) => (((D && D.tests) || {}).lieux || []).find((x) => x.id === id)?.nom || id;

export const refusDit = (p) => (p && p.refus ? `GitHub n'a pas lancé les tests : ${p.refus.raison}` : '');

// Sur la carte d'une PR : GitHub la dit en échec, alors que rien n'a tourné. Personne n'a rien à y corriger.
export function refusHtml(b) {
  const p = b.pr;
  if (!p || p.etat !== 'OPEN' || p.ci !== 'refusee') return '';
  return `<div class="ask"><b>GitHub n'a pas lancé les tests</b>${esc(p.refus.raison)}. Le code n'y est pour rien.</div>`;
}

const choixHtml = (lieux, choisi, plus = '') => `<div class="seg rangees" role="group" aria-label="Où passent les tests">${lieux.map((x) =>
  `<button aria-pressed="${x.id === choisi}" data-tests="lieu" data-lieu="${esc(x.id)}"${plus}>${esc(x.nom)}</button>`).join('')}</div>`;

// Dans la fiche d'une PR : le même choix, pour elle seule.
const reglable = (p) => proprio() && D.tests && p && p.etat === 'OPEN' && !p.fork && p.tests;
export const lieuHtml = (b) => (reglable(b.pr) ? `<section class="bloc" id="lieu-pr">${lieuCorps(b)}</section>` : '');

function lieuCorps(b) {
  const p = b.pr, tests = D.tests;
  return `<h4>Où passent ses tests</h4>${choixHtml(tests.lieux, p.tests.lieu, ` data-pr="${num(p.numero)}" data-nom="${esc(b.nom)}"`)}
    <p class="note">${p.tests.propre ? `Pour cette PR seulement ; le projet : ${esc(nomDe(tests.lieu))}.` : 'Comme le projet. Un autre choix ne vaudra que pour cette PR.'}</p>`;
}

const SOURCES = { page: 'Choisi ici', fichier: 'Fichier de réglages', defaut: 'Par défaut' };

function rendre() {
  const corps = $('#tests-regles');
  if (!corps) return;
  corps.innerHTML = !lu ? attendre('Lecture des réglages') : `<section class="bloc"><h4>Où passent les tests de ${esc(PROJET)} <small>${SOURCES[lu.source] || ''}</small></h4>
    ${choixHtml(lu.lieux, lu.lieu)}
    <p class="note">Vaut pour toutes ses PR ; la fiche d'une PR peut en choisir un autre, pour elle seule. Celle d'un fork reste toujours chez GitHub.</p></section>`;
}

export async function montrerTests(el) {
  el.innerHTML = '<div id="tests-regles"></div>';
  lu = null;
  rendre();
  const r = await api('tests/reglages').catch(() => null);
  if (!$('#tests-regles')) return;
  if (!r || !r.ok) return fail((r && r.body.erreur) || 'Service injoignable');
  lu = r.body;
  rendre();
}

async function choisir(btn) {
  const { lieu, pr, nom } = btn.dataset, b = nom && branchByName(nom);
  if (btn.getAttribute('aria-pressed') === 'true') return;
  unfail();
  const r = await busy(btn, btn.textContent, () => post('tests/lieu', pr ? { pr: Number(pr), lieu: lieu === D.tests.lieu ? null : lieu } : { lieu }).catch(() => null));
  if (!r || !r.ok) return fail(`Pas changé : ${(r && r.body.erreur) || 'service injoignable'}`);
  if (!pr) { lu = r.body; D.tests.lieu = lu.lieu; rendre(); }
  else if (b && b.pr && $('#lieu-pr')) { b.pr.tests = { ...b.pr.tests, lieu, propre: lieu !== D.tests.lieu }; $('#lieu-pr').innerHTML = lieuCorps(b); }
  toast(pr ? `Tests de la #${pr} : ${nomDe(lieu)}` : `Tests : ${nomDe(lieu)}`);
  schedule(2500); // le service finit de recalculer : plus tôt, il redirait l'ancien choix
}

const GESTES = { lieu: choisir };
export const gererTests = (el) => GESTES[el.dataset.tests](el);
