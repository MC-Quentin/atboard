// Ce qu'une adresse demande à la page. Chaque vue a la sienne (`#travaux`), et chaque fenêtre qui se rouvre seule : `#ouvrir=<tâche>` (le lien
// des messages de Discord et de traitements.json), `#memoire=<note>`… `#tache=<texte encodé>` ouvre la saisie d'une nouvelle tâche avec ce texte.
//
// Un fragment ne quitte pas le navigateur : aucun serveur ne le reçoit, et la page n'en envoie rien non plus tant que le propriétaire n'a
// pas écrit ou envoyé lui-même. N'importe quel lien peut pourtant l'avoir écrit : il ouvre et n'agit jamais ; le texte d'une tâche se dit
// venu d'ailleurs, sans caractère caché, et ne reste pas dans l'adresse.
import { CACHES } from './attente.js';
import { toast } from './base.js';
import { branchByName, proprio, tacheNommee } from './branches.js';
import { ouvrirNeuf } from './brouillons.js';
import { ouvrirChantier } from './chantiers.js';
import { lister, relire } from './contexte.js';
import { D } from './etat.js';
import { ouvrirExplorateur } from './explorateur.js';
import { openBranch } from './fiche.js';
import { ouvrirLivraison } from './livraison.js';
import { ouvrirMemoire } from './memoire.js';
import { ouvrirConsommation, ouvrirReglages } from './parametres.js';
import { adopter, arriver, commencer } from './parcours.js';
import { cle, LAB } from './reglages.js';
import { VUES } from './vues.js';

const GARDE = cle('versions-adresse'), MOTS = 12000; // MOTS : ce que prend une consigne (taches.js)
const VIDE = { quoi: '', texte: '' };
let demande = VIDE; // pas encore suivie : la page se charge, ou il faut d'abord se connecter

const FENETRES = {
  ouvrir: (nom) => { const b = tacheNommee(nom) || branchByName(nom); if (b) return openBranch(b.nom, 'conversation'); toast('Cette tâche n\'est plus là'); return false; },
  tache: (texte) => toast(ouvrirNeuf(texte) ? 'Texte venu d\'un lien ; le tien est gardé dans Brouillons' : 'Texte venu d\'un lien : relis-le avant d\'envoyer'),
  memoire: ouvrirMemoire, explorateur: ouvrirExplorateur, livraison: ouvrirLivraison, consommation: ouvrirConsommation, reglages: (volet) => ouvrirReglages(volet || undefined),
  finies: lister, finie: (nom) => (nom ? relire(nom) : lister()), chantier: ouvrirChantier,
  ...(LAB ? { lab: null } : {}) // lab.js se charge à part : il se nomme en arrivant
};
const LIBRES = ['ouvrir']; // pour tout compte ; le reste, au propriétaire seul
const AVEC = ['ouvrir', 'tache', 'chantier']; // sans texte, rien à ouvrir

export const lienDe = (quoi, texte = '') => `#${quoi}${texte ? `=${encodeURIComponent(texte).replace(/%2F/g, '/').replace(/%3A/g, ':')}` : ''}`;
export function nommer(quoi, ouvrir) {
  FENETRES[quoi] = ouvrir;
  suivreAdresse();
}

function garder(x) { // le temps de se connecter, dans CET onglet ; un navigateur qui refuse perd le texte, sans plus
  demande = x;
  try { if (x.quoi) sessionStorage.setItem(GARDE, JSON.stringify(x)); else sessionStorage.removeItem(GARDE); } catch { /* rien */ }
}

function lire() { // { vue } ; { fenetre } ; { texte } : à nous, mais rien ne s'ouvrira ; {} : un fragment qui n'est pas à nous, laissé tel quel
  const [, quoi, brut = ''] = /^#([a-z]+)(?:=([^]*))?$/.exec(location.hash) || [];
  if (Object.hasOwn(VUES, quoi || '')) return { vue: quoi };
  if (!Object.hasOwn(FENETRES, quoi || '')) return {};
  const rien = { texte: true };
  let texte = '';
  try { texte = decodeURIComponent(brut.replace(/\+/g, ' ')); } catch { toast('Lien illisible : rien n\'est ouvert'); return rien; }
  texte = texte.replace(/\r\n?/g, '\n').replace(CACHES, '').trim();
  if (texte.length > MOTS) { toast('Lien trop long : une consigne a 12 000 caractères au plus'); return rien; }
  if (!texte && AVEC.includes(quoi)) return rien;
  garder({ quoi, texte });
  return { fenetre: true };
}

export function suivreAdresse() { // à chaque réponse du service : il sait alors qui regarde, et quelles tâches existent
  if (!D) return undefined;
  arriver();
  const { quoi, texte } = demande;
  if (!quoi || !FENETRES[quoi]) return undefined;
  garder(VIDE);
  if (!LIBRES.includes(quoi) && !proprio()) return toast('Réservé au compte du propriétaire');
  return FENETRES[quoi](texte);
}

export function reprendreAdresse() { // à l'ouverture de la page : l'adresse, sinon ce qui attendait une connexion
  try { demande = { ...VIDE, ...JSON.parse(sessionStorage.getItem(GARDE)) }; } catch { /* rien */ }
  commencer(lire());
}
export function relireAdresse() { // revenu à une étape d'avant un rechargement
  return lire().fenetre ? suivreAdresse() : false;
}
window.addEventListener('hashchange', () => { // « Retour » change aussi l'adresse : l'étape porte alors son rang (parcours.js)
  if (history.state && history.state.rang !== undefined) return;
  adopter(lire());
  suivreAdresse();
});
