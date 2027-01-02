// Ce qui concerne tout le projet, au-dessus des travaux. Les décisions propres à une tâche
// restent sur sa ligne (cartes.js). Une publication ne dit rien de ce qui tourne en production.
import { $, esc, num } from './base.js';
import { attendMoi, finie, proprio } from './branches.js';
import { D } from './etat.js';
import { ICON } from './icones.js';
import { minutesDites } from './lieux.js';
import { etatDe } from './livraison.js';
import { APP, BRANCHE } from './reglages.js';
import { testerHtml } from './tester.js';
import { dayMonth, plural } from './textes.js';

function brancheHtml() {
  const nom = esc(BRANCHE);
  if (APP) return `<a href="${esc(APP)}/__vue/main">${ICON.eye}Voir ${nom}</a>`;
  if (proprio()) return `<button data-explorer="ouvrir">${ICON.dossier}Fichiers de ${nom}</button>`;
  return `<a href="#versions" data-aller="versions">${ICON.graphe}Historique de ${nom}</a>`;
}

function composant(x) {
  const doute = x.doute || (!x.version && 'version inconnue');
  const depuis = x.date ? ` depuis le ${dayMonth(x.date)}` : '';
  return `<span><span class="dot ${doute ? 'wait' : 'ok'}"></span>${esc(x.composant)} ${doute ? `· contenu inconnu (${esc(doute)})` : `<b>${esc(x.version)}</b>${depuis}`}</span>`;
}

function livraisonHtml(l) {
  const op = l.operation, composants = (l.tourne || []).map(composant);
  const accord = op && op.etat === 'accord', reserves = accord && (op.reserves || []).join(' · ');
  // L'accord déjà demandé par la conversation est compté sur sa tâche.
  const aCompter = accord && !D.branches.some((b) => b.type === 'active' && !finie(b) && attendMoi(b) && b.tache?.livraison?.id === op.id);
  const ecart = l.attente == null ? 'Écart inconnu' : l.attente ? `${plural(num(l.attente), 'changement')} de ${esc(BRANCHE)} à livrer` : 'Aucun changement à livrer';
  const etat = op ? `<span class="operation">${accord ? 'Livraison prête, en attente de ton accord' : `Livraison · ${esc(etatDe(op.etat, op.genre)[1])}`}${reserves ? ` · Réserves · ${esc(reserves)}` : ''}</span>` : '';
  return `<button class="deploiement" data-livrer="ouvrir"${aCompter ? ' data-accord' : ''}>
    <strong>Production</strong> <span class="deployes">${composants.join(' ') || 'Contenu inconnu'} ${etat}</span>
    <span class="ecart">${ecart}${ICON.suite}</span></button>`;
}

function publicationHtml(p) {
  const tests = { echec: 'Tests en échec', en_cours: 'Tests en cours' }[p.tests];
  const version = `<strong>Version publiée</strong> <span>${esc(p.derniere || 'Inconnue')}${tests ? ` · ${tests}` : ''}</span>`;
  if (!p.nombre) return `<div class="deploiement">${version}</div>`;
  return `<button class="deploiement" data-maj="choisir">${version} <span class="ecart">${plural(num(p.nombre), 'changement')} à publier${ICON.suite}</span></button>`;
}

export function productionHtml() {
  if (!proprio()) return '';
  if (D.livraison) return livraisonHtml(D.livraison);
  if (D.publication) return publicationHtml(D.publication);
  return '<div class="deploiement"><strong>Production</strong> Non renseignée</div>';
}

export function renderAccueil() {
  const lien = brancheHtml();
  if (renderAccueil.lien !== lien) $('#branche').innerHTML = renderAccueil.lien = lien;
  let h = productionHtml();
  if (proprio() && minutesDites()) h += `<button class="minutes" data-tests="ouvrir">${minutesDites()} · Remise à zéro le ${dayMonth(D.tests.minutes.remise)}${ICON.suite}</button>`;
  h += testerHtml();
  if (renderAccueil.html !== h) $('#accueil').innerHTML = renderAccueil.html = h;
}
