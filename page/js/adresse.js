// Ce qu'une adresse demande à la page : `#tache=<texte encodé>` ouvre la saisie d'une nouvelle tâche avec ce texte, `#ouvrir=<tâche>`
// la conversation d'une tâche (le lien des messages de Discord et de traitements.json).
//
// Un fragment ne quitte pas le navigateur : aucun serveur ne le reçoit, et la page n'en envoie rien non plus tant que le propriétaire n'a
// pas écrit ou envoyé lui-même. N'importe quel lien peut pourtant l'avoir écrit : ce texte se dit venu d'ailleurs, sans caractère caché.
import { CACHES } from './attente.js';
import { toast } from './base.js';
import { proprio } from './branches.js';
import { ouvrirNeuf } from './brouillons.js';
import { D } from './etat.js';
import { openBranch } from './fiche.js';
import { cle } from './reglages.js';

const GARDE = cle('versions-adresse'), MOTS = 12000; // MOTS : ce que prend une consigne (taches.js)
const VIDE = { quoi: '', texte: '' };
let demande = VIDE; // pas encore suivie : la page se charge, ou il faut d'abord se connecter

function garder(x) { // le temps de se connecter, dans CET onglet ; un navigateur qui refuse perd le texte, sans plus
  demande = x;
  try { if (x.quoi) sessionStorage.setItem(GARDE, JSON.stringify(x)); else sessionStorage.removeItem(GARDE); } catch { /* rien */ }
}

function lire() { // le fragment quitte l'adresse aussitôt lu : ni rechargé, ni gardé dans un favori
  const m = /^#(tache|ouvrir)=([^]*)$/.exec(location.hash);
  if (!m) return;
  history.replaceState(null, '', location.pathname + location.search);
  let texte = '';
  try { texte = decodeURIComponent(m[2].replace(/\+/g, ' ')); } catch { return toast('Lien illisible : rien n\'est ouvert'); }
  texte = texte.replace(/\r\n?/g, '\n').replace(CACHES, '').trim();
  if (texte.length > MOTS) return toast('Lien trop long : une consigne a 12 000 caractères au plus');
  if (texte) garder({ quoi: m[1], texte });
}

export function suivreAdresse() { // à chaque réponse du service : il sait alors qui regarde, et quelles tâches existent
  const { quoi, texte } = demande;
  if (!quoi || !D) return;
  garder(VIDE);
  if (quoi === 'ouvrir') {
    const b = D.branches.find((x) => x.tache && x.tache.nom === texte);
    return b ? openBranch(b.nom, 'conversation') : toast('Cette tâche n\'est plus là');
  }
  if (!proprio()) return toast('Réservé au compte du propriétaire');
  toast(ouvrirNeuf(texte) ? 'Texte venu d\'un lien ; le tien est gardé dans Brouillons' : 'Texte venu d\'un lien : relis-le avant d\'envoyer');
}

export function reprendreAdresse() { // à l'ouverture de la page : l'adresse, sinon ce qui attendait une connexion
  try { demande = { ...VIDE, ...JSON.parse(sessionStorage.getItem(GARDE)) }; } catch { /* rien */ }
  lire();
}
window.addEventListener('hashchange', () => { lire(); suivreAdresse(); }); // un lien touché, la page déjà ouverte
