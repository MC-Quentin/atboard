// Les réglages de la page. Ce qui dépend de l'installation (son nom, ses comptes, son app, ses modules) vient de
// installation.js, écrit par le service depuis atboard/socle/declaration.py : rien de cela n'est écrit ici.
import { INSTALLATION } from './installation.js';

export const PALETTE = ['#2a9d8f', '#e07a5f', '#3d7dd8', '#6a994e', '#c05299', '#c79a1e'];
export const STEPS = [['version', 'Version'], ['construction', 'Construction'], ['dependances', 'Dépendances'], ['demarrage', 'Démarrage'], ['chauffe', 'Premier chargement']];
export const RISK = { faible: ['', 'Risque faible'], moyen: ['wait', 'Risque moyen'], eleve: ['ko', 'Risque élevé'] };
export const GRAVITE = { bloquant: ['ko', 'Bloquant'], important: ['wait', 'Important'], mineur: ['', 'Mineur'] };
const REFLEXION = { low: 'Faible', medium: 'Moyenne', high: 'Élevée', xhigh: 'Très élevée', max: 'Max' }; // la réflexion (`--effort`), en clair

const I = INSTALLATION, comptes = I.comptes || {}, modules = I.modules || {}, codex = I.codex || {}, { app } = I;
export const PROJET = I.projet || '';
export const PROJETS = I.projets || []; // plusieurs projets sur cette page : [{ id, nom }], celui qui a l'adresse en tête
// L'adresse d'un projet, et celle d'une demande au service : celui qui n'a pas la page se nomme à chaque fois (socle/voisins.py).
export const pageDe = (id) => (id === (PROJETS[0] || {}).id ? '/' : `/__versions/?projet=${encodeURIComponent(id)}`);
export const vers = (chemin) => (I.chez ? `${chemin}${chemin.includes('?') ? '&' : '?'}projet=${encodeURIComponent(I.prefixe)}` : chemin);
export const ICI = I.prefixe || 'atboard';
export const NOM_MACHINE = I.machine || 'Machine'; // le nom du carré de la machine, dans le bandeau
export const COMMANDE = I.commande || 'atboard'; // la commande de l'outil sur cette installation, telle qu'un agent l'écrit
// Le nom de ce que le navigateur garde pour la page (brouillons, dernier commit vu…) : au préfixe de l'installation.
export const cle = (nom) => `${ICI}-${nom}`;
export const APP = app || ''; // l'app (main ou aperçu) ; cette page a sa propre origine. Vide : l'installation n'en sert pas
// Les comptes, dans l'ordre de l'installation. Aucun nom n'est particulier : ce qui distingue un compte à l'écran est son rang.
export const COMPTES = Object.keys(comptes);
export const COMPTE_DEFAUT = I.compte_defaut in comptes ? I.compte_defaut : COMPTES[0] || '';
export const CODEX = !!codex.actif; // sans lui : ni son carré, ni son détail, ni sa relecture
export const NOMS = { ...Object.fromEntries(COMPTES.map((c) => [c, comptes[c].nom || c])), ...(CODEX ? { codex: 'Codex' } : {}) };
export const RANGS = Object.fromEntries(COMPTES.map((c, i) => [c, i + 1]));
export const RELECTEURS = I.relecteurs || {};
// Qui a relu, par son nom ; une relecture d'avant qu'on note qui : Codex. Un relecteur sorti des réglages garde son identifiant.
export const relecteur = (k) => RELECTEURS[k || 'codex'] || (k && k !== 'codex' ? k : 'Codex');
export const ABONNEMENTS = { ...Object.fromEntries(COMPTES.map((c) => [c, comptes[c].abonnement || ''])), ...(CODEX ? { codex: codex.abonnement || '' } : {}) };
export const EFFORTS = Object.fromEntries((I.efforts || []).map((e) => [e, REFLEXION[e] || e]));
export const DEFAUTS = Object.fromEntries(COMPTES.map((c) => [c, comptes[c].defaut || {}])); // sans choix, ce que le compte ferait
export const MODELES = Object.fromEntries(COMPTES.map((c) => [c, comptes[c].modeles || []]));
export const ACCES = I.acces || {};
// Ce que l'installation n'a pas ne se montre pas : ni bouton, ni état, ni pastille.
export const APERCU = !!(APP && modules.apercu);
export const CAPTURES = !!modules.captures;
export const OUTIL = !!modules.outil;
export const RISQUE = !!I.risque_etiquete;
