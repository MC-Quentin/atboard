// Le parcours d'une tâche, à la taille de ce qu'elle demande : l'étape en cours, la suivante, et ce qui est attendu du propriétaire. Le service le
// déduit de ce que l'agent a produit (atboard/taches/parcours.py) ; ici, seulement les mots.
import { esc, num } from './base.js';
import { attendMoi, gesteDe, proprio } from './branches.js';

// « dans 2 jours », « dans 5 h » : quand une question répondue s'archivera seule.
function dans(t) {
  const h = (num(t) - Date.now() / 1000) / 3600, j = Math.round(h / 24);
  return h >= 36 ? `dans ${j} jours` : h >= 1 ? `dans ${Math.round(h)} h` : 'bientôt';
}
const bas = (mot) => (/^[A-ZÀ-Ý][a-zà-ÿ]/.test(mot) ? mot[0].toLowerCase() + mot.slice(1) : mot); // « CI » reste tel quel
export const archiveDite = (b) => (b.parcours && b.parcours.part ? `s'archive seule ${dans(b.parcours.part)}` : '');

const TRAVAIL = "Travail de l'agent"; // l'étape que l'état de l'agent dit déjà
export const etapeDite = (b) => (b.parcours && b.parcours.etape !== TRAVAIL ? b.parcours.etape : ''); // pour une ligne de l'accueil

export function parcoursHtml(b, carte = false) { // sur sa carte, ce que l'agent demande est juste dessous, avec son bouton : « À toi » ne le redit pas
  const p = b.parcours, geste = gesteDe(b);
  if (!p) return '';
  const suite = archiveDite(b) || (p.suite ? `ensuite, ${bas(p.suite)}` : '');
  return `<div class="parcours"><div>${p.nom ? `<b>${esc(p.nom)}</b> ` : ''}<span class="etape">${esc(p.etape)}</span>${suite ? ` <span>· ${esc(suite)}</span>` : ''}</div>${
    proprio() && !(carte && attendMoi(b)) ? `<div class="${geste ? 'a-toi' : ''}">${geste ? `<b>À toi</b> ${esc(bas(geste))}` : "Rien à faire de ton côté pour l'instant"}</div>` : ''}</div>`;
}
