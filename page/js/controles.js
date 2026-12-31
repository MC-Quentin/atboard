// Ce qui a été vérifié d'une PR ou d'une livraison, contrôle par contrôle (atboard/pr/controles.py, atboard/livraison/controles.py). Chacun
// dit son état en toutes lettres : ce que l'agent déclare n'a jamais la même couleur que ce que quelqu'un d'autre a constaté.
import { esc } from './base.js';

const ETATS = { reussi: ['ok', 'Réussi'], echoue: ['ko', 'Échoué'], declare: ['wait', 'Déclaré'], non_fait: ['', 'Pas fait'], a_refaire: ['wait', 'À refaire'], en_cours: ['now', 'En cours'] };
const vus = (liste, sauf) => (liste || []).filter((c) => !sauf.includes(c.cle)); // les données d'un service pas encore à jour n'ont pas de liste

export const controlesHtml = (liste, sauf = []) => vus(liste, sauf).map((c) => {
  const [cls, dit] = ETATS[c.etat] || ['', String(c.etat)];
  return `<li class="controle"><span>${esc(c.nom)}<small>${esc(c.dit)}</small></span><b class="${cls}">${dit}</b></li>`;
}).join('');

// Ce qui manque, en trois mots chacun : « pas relue · pas essayée ».
export const reservesDe = (liste, sauf = []) => vus(liste, sauf).map((c) => c.reserve).filter(Boolean);
