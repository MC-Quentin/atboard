// Les réglages : cinq volets dans une même fiche, un module par volet, et les gestes qu'on y fait.
import { garderAjustes, proposerAjuste, rendreAjuste } from './ajustes.js';
import { $, esc } from './base.js';
import { fermerCompte, garderCompte, garderServeur, montrerComptes, ouvrirCompte, reglerServeur, retirerCompte } from './connexions.js';
import { D } from './etat.js';
import { openSheet } from './fiche.js';
import { montrerTests } from './lieux.js';
import { depassee } from './outil.js';
import { ajouterProjet, demanderRetrait, montrerProjets, retirerProjet } from './projets.js';
import { cle } from './reglages.js';
import { changerDuree, montrerUsage } from './usage.js';
import { corrigerMiseAJour, mettreAJour, montrerVersion, poserVersion } from './version.js';

const VOLETS = { comptes: ['Comptes', montrerComptes], usage: ['Utilisation', montrerUsage], projets: ['Projets', montrerProjets], tests: ['Tests', montrerTests], version: ['Version', montrerVersion] };
const REPRISE = cle('reglages'); // le volet à rouvrir une fois la page rechargée

// Une version plus récente existe, celle du projet attend d'être installée, ou cette page date d'avant la dernière : le bouton le dit, et
// le volet qui l'explique.
const neuve = () => !!(D && (D.nouveaute || depassee() || D.outil && ['attente', 'echec'].includes(D.outil.etat)));

export function renderPastille() {
  const btn = $('#reglages'), oui = neuve();
  btn.classList.toggle('neuf', oui);
  btn.setAttribute('aria-label', oui ? 'Réglages, nouvelle version' : 'Réglages');
}

function montrer(volet) {
  $('#sheet-tabs').innerHTML = `<div class="seg" role="group" aria-label="Réglages">${Object.entries(VOLETS).map(([k, [nom]]) =>
    `<button aria-pressed="${k === volet}" data-regler="volet" data-volet="${k}">${nom}${k === 'version' && neuve() ? '<i class="pastille" role="img" aria-label="Nouvelle version"></i>' : ''}</button>`).join('')}</div>`;
  $('#sheet-body').scrollTop = 0;
  VOLETS[volet][1]($('#sheet-body'));
}

export function ouvrirReglages(volet = 'comptes') {
  openSheet('<h3 id="sheet-title">Réglages</h3>', '');
  $('.sheet').classList.add('large'); // la même hauteur d'un volet à l'autre
  montrer(volet in VOLETS ? volet : 'comptes');
}

const GESTES = {
  volet: (el) => { montrer(el.dataset.volet); $('#sheet-tabs [aria-pressed="true"]')?.focus(); },
  'compte-ouvrir': ouvrirCompte, 'compte-fermer': fermerCompte, 'compte-garder': garderCompte, 'compte-retirer': retirerCompte,
  serveur: reglerServeur, 'serveur-garder': garderServeur,
  duree: changerDuree, 'projet-ajouter': ajouterProjet, 'projet-demander': demanderRetrait, 'projet-retirer': retirerProjet, 'version-installer': mettreAJour,
  'ajuste-garder': garderAjustes, 'ajuste-proposer': proposerAjuste, 'ajuste-rendre': rendreAjuste, 'version-corriger': corrigerMiseAJour, 'version-poser': poserVersion
};
export const regler = (el) => GESTES[el.dataset.regler](el);

// Les comptes et les projets sont dans ce que la page a lu en s'ouvrant : elle se relit, et rouvre ce volet.
export function recharger(volet) {
  sessionStorage.setItem(REPRISE, volet);
  location.reload();
}

export function reprendreReglages() {
  const volet = sessionStorage.getItem(REPRISE);
  if (!volet) return;
  sessionStorage.removeItem(REPRISE);
  ouvrirReglages(volet);
}

// Redessiner sans rien perdre de ce qui s'y tape : les champs gardent leur texte, et le curseur.
export function refaire(el, h) {
  const champs = [...el.querySelectorAll('input,select')].filter((x) => x.id).map((x) => [x.id, x.value]), actif = el.contains(document.activeElement) ? document.activeElement.id : '';
  const la = (id) => el.querySelector(`[id="${CSS.escape(id)}"]`);
  el.innerHTML = h;
  for (const [id, valeur] of champs) if (la(id)) la(id).value = valeur;
  if (actif) la(actif)?.focus({ preventScroll: true });
}

export const attendre = (mot) => `<div class="suivi" role="status"><span class="tourne"></span>${esc(mot)}</div>`;
