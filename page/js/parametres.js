// Les réglages : cinq volets dans une même fiche, un module par volet, et les gestes qu'on y fait. Et « Consommation », qui n'en est pas un :
// elle a sa fenêtre, avec les seuils de dépense qui la bornent.
import { lienDe } from './adresse.js';
import { garderAjustes, proposerAjuste, rendreAjuste } from './ajustes.js';
import { $, esc } from './base.js';
import { fermerCompte, garderCompte, garderServeur, montrerComptes, ouvrirCompte, reglerServeur, retirerCompte } from './connexions.js';
import { D } from './etat.js';
import { openSheet } from './fiche.js';
import { montrerTests } from './lieux.js';
import { gererMachine, montrerMachines } from './machines.js';
import { depassee } from './outil.js';
import { aller, remplacer } from './parcours.js';
import { ajouterProjet, demanderRetrait, montrerProjets, retirerProjet } from './projets.js';
import { changerDuree, montrerUsage } from './usage.js';
import { corrigerMiseAJour, mettreAJour, montrerVersion, poserVersion } from './version.js';

const VOLETS = { comptes: ['Comptes', montrerComptes], projets: ['Projets', montrerProjets], tests: ['Tests', montrerTests], machines: ['Machines', montrerMachines], version: ['Version', montrerVersion] };

// Une version plus récente existe, celle du projet attend d'être installée, ou cette page date d'avant la dernière : le bouton le dit, et
// le volet qui l'explique.
const neuve = () => !!(D && (D.nouveaute || depassee() || D.outil && ['attente', 'echec'].includes(D.outil.etat)));

export function renderPastille() {
  const btn = $('#reglages'), oui = neuve();
  btn.classList.toggle('neuf', oui);
  btn.setAttribute('aria-label', oui ? 'Réglages, nouvelle version' : 'Réglages');
}

function montrer(volet) {
  openSheet('<h3 id="sheet-title">Réglages</h3>', '');
  $('.sheet').classList.add('large'); // la même hauteur d'un volet à l'autre
  $('#sheet-tabs').innerHTML = `<div class="seg" role="group" aria-label="Réglages">${Object.entries(VOLETS).map(([k, [nom]]) =>
    `<button aria-pressed="${k === volet}" data-regler="volet" data-volet="${k}">${nom}${k === 'version' && neuve() ? '<i class="pastille" role="img" aria-label="Nouvelle version"></i>' : ''}</button>`).join('')}</div>`;
  return VOLETS[volet][1]($('#sheet-body'));
}

const versVolet = (geste, volet) => geste(() => montrer(volet), lienDe('reglages', volet));
export function ouvrirReglages(volet = 'comptes') { return versVolet(aller, Object.hasOwn(VOLETS, volet) ? volet : 'comptes'); }

export function ouvrirConsommation() {
  return aller(() => {
    openSheet('<h3 id="sheet-title">Consommation</h3>', '');
    $('.sheet').classList.add('large');
    return montrerUsage($('#sheet-body'));
  }, lienDe('consommation'));
}

const GESTES = {
  volet: (el) => { versVolet(remplacer, el.dataset.volet); $('#sheet-tabs [aria-pressed="true"]')?.focus(); },
  'compte-ouvrir': ouvrirCompte, 'compte-fermer': fermerCompte, 'compte-garder': garderCompte, 'compte-retirer': retirerCompte,
  machine: gererMachine, serveur: reglerServeur, 'serveur-garder': garderServeur,
  duree: changerDuree, 'projet-ajouter': ajouterProjet, 'projet-demander': demanderRetrait, 'projet-retirer': retirerProjet, 'version-installer': mettreAJour,
  'ajuste-garder': garderAjustes, 'ajuste-proposer': proposerAjuste, 'ajuste-rendre': rendreAjuste, 'version-corriger': corrigerMiseAJour, 'version-poser': poserVersion
};
export const regler = (el) => GESTES[el.dataset.regler](el);

// Les comptes et les projets sont dans ce que la page a lu en s'ouvrant : elle se relit, et son adresse rouvre ce volet.
export function recharger(volet) {
  history.replaceState(history.state, '', lienDe('reglages', volet));
  location.reload();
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
