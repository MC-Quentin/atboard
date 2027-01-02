// Les réglages de la page. Ce qui dépend de l'installation (son nom, ses comptes, son app, ses modules) vient de
// installation.js, écrit par le service depuis atboard/socle/declaration.py : rien de cela n'est écrit ici.
import { INSTALLATION } from './installation.js';

export const PALETTE = ['#2a9d8f', '#e07a5f', '#3d7dd8', '#6a994e', '#c05299', '#c79a1e'];
export const STEPS = [['version', 'Version'], ['construction', 'Construction'], ['dependances', 'Dépendances'], ['demarrage', 'Démarrage'], ['chauffe', 'Premier chargement']];
export const RISK = { faible: ['', 'Risque faible'], moyen: ['wait', 'Risque moyen'], eleve: ['ko', 'Risque élevé'] };
export const GRAVITE = { bloquant: ['ko', 'Bloquant'], important: ['wait', 'Important'], mineur: ['', 'Mineur'] };
const REFLEXION = { low: 'Faible', medium: 'Moyenne', high: 'Élevée', xhigh: 'Très élevée', max: 'Max' }; // la réflexion (`--effort`), en clair

const I = INSTALLATION, comptes = I.comptes || {}, modules = I.modules || {}, { app } = I;
export const VERSION = I.version || '';
export const PROJET = I.projet || '';
// L'adresse d'une demande au service : un projet montré dans la page d'un autre se nomme à chaque fois (socle/voisins.py).
export const vers = (chemin) => (I.chez ? `${chemin}${chemin.includes('?') ? '&' : '?'}projet=${encodeURIComponent(I.prefixe)}` : chemin);
const ICI = I.prefixe || 'atboard';
export const NOM_MACHINE = I.machine || 'Machine'; // le nom du carré de la machine, dans la bande
export const BRANCHE = I.branche || 'main'; // la branche principale du dépôt, par son nom
export const COMMANDE = I.commande || 'atboard'; // la commande de l'outil sur cette installation, telle qu'un agent l'écrit
// Le nom de ce que le navigateur garde pour la page (brouillons, dernier commit vu…) : au préfixe de l'installation.
export const cle = (nom) => `${ICI}-${nom}`;
export const APP = app || ''; // l'app (main ou aperçu) ; cette page a sa propre origine. Vide : l'installation n'en sert pas
// Les connecteurs (Claude, ChatGPT, Mistral, Gemini, et ceux que l'installation déclare) : { id: { nom, agent, programme, installer, pret,
// reflexion } }, dans l'ordre où ils se montrent.
export const CONNECTEURS = I.connecteurs || {};
// Les comptes, dans l'ordre de l'installation. Aucun nom n'est particulier : ce qui distingue un compte à l'écran est son sigle, et
// la teinte de son rang.
export const COMPTES = Object.keys(comptes);
export const connecteurDe = (c) => (comptes[c] || {}).connecteur || (c === 'codex' ? 'chatgpt' : 'claude');
export const estClaude = (c) => connecteurDe(c) === 'claude'; // lui seul dit le prix de ses jetons, son contexte et son cache
export const reflechit = (genre) => (CONNECTEURS[genre] || {}).reflexion !== false; // ce connecteur prend-il une réflexion ?
const prets = COMPTES.filter((c) => comptes[c].pret !== false);
export const PRETS = prets.length ? prets : COMPTES; // ceux à qui confier du travail : leur programme est sur la machine
export const COMPTE_DEFAUT = PRETS.includes(I.compte_defaut) ? I.compte_defaut : PRETS[0] || '';
export const NOMS = Object.fromEntries(COMPTES.map((c) => [c, comptes[c].nom || c]));
export const SIGLES = Object.fromEntries(COMPTES.map((c) => [c, comptes[c].sigle || NOMS[c].slice(0, 3)]));
export const RANGS = Object.fromEntries(COMPTES.filter((c) => c !== 'codex').map((c, i) => [c, i + 1]));
export const RELECTEURS = (I.relecteurs || []).filter((c) => PRETS.includes(c)); // à qui demander une relecture
// Qui a relu, par son nom ; une relecture d'avant qu'on note qui : Codex. Un relecteur sorti des réglages garde son identifiant.
export const relecteur = (k) => NOMS[k || 'codex'] || (k && k !== 'codex' ? k : 'Codex');
export const ABONNEMENTS = Object.fromEntries(COMPTES.map((c) => [c, comptes[c].abonnement || '']));
export const EFFORTS = Object.fromEntries((I.efforts || []).map((e) => [e, REFLEXION[e] || e]));
export const DEFAUTS = Object.fromEntries(COMPTES.map((c) => [c, comptes[c].defaut || {}])); // sans choix, ce que le compte ferait
export const MODELES = Object.fromEntries(COMPTES.map((c) => [c, comptes[c].modeles || []]));
export const ACCES = I.acces || {};
// Ce que l'installation n'a pas ne se montre pas : ni bouton, ni état, ni pastille.
export const APERCU = !!(APP && modules.apercu), APERCU_GRATUIT = !!modules.apercu_gratuit;
export const CAPTURES = !!modules.captures;
export const OUTIL = !!modules.outil;
export const LAB = !!modules.lab;
export const PAGE_INSTALLEE = I.page_installee || ''; // seulement à l'essai
export const JUMELAGE = !!modules.jumelage && !PAGE_INSTALLEE, CHEZ = !!I.chez; // chez : montré dans la page d'un autre projet, qui tient les machines jumelées
export const LOURDS = I.lourds || 1; // les traitements lourds que la machine laisse passer à la fois
export const RISQUE = !!I.risque_etiquete;
export const TOUJOURS_PR = !!I.toujours_pr; // du code ne va sur main que par une PR : rien ne s'y pose d'un geste
export const VALIDATION = !!I.validation; // une PR en brouillon s'essaie et se valide avant sa CI (valider.js)
