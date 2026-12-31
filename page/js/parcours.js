// Le parcours d'une tâche, à la taille de ce qu'elle demande : l'étape en cours, la suivante, et ce qui est attendu du propriétaire. Le service le
// déduit de ce que l'agent a produit (atboard/taches/parcours.py) ; ici, seulement les mots.
import { esc, num } from './base.js';
import { proprio } from './branches.js';

// « dans 2 jours », « dans 5 h » : quand une question répondue s'archivera seule.
function dans(t) {
  const h = (num(t) - Date.now() / 1000) / 3600, j = Math.round(h / 24);
  return h >= 36 ? `dans ${j} jours` : h >= 1 ? `dans ${Math.round(h)} h` : 'bientôt';
}
const bas = (mot) => (/^[A-ZÀ-Ý][a-zà-ÿ]/.test(mot) ? mot[0].toLowerCase() + mot.slice(1) : mot); // « CI » reste tel quel
export const archiveDite = (b) => (b.parcours && b.parcours.part ? `s'archive seule ${dans(b.parcours.part)}` : '');

export function parcoursHtml(b) {
  const p = b.parcours;
  if (!p) return '';
  const suite = archiveDite(b) || (p.suite ? `ensuite, ${bas(p.suite)}` : '');
  return `<div class="parcours"><div>${p.nom ? `<b>${esc(p.nom)}</b> ` : ''}<span class="etape">${esc(p.etape)}</span>${suite ? ` <span>· ${esc(suite)}</span>` : ''}</div>${
    proprio() ? `<div class="${p.geste ? 'a-toi' : ''}">${p.geste ? `<b>À toi</b> ${esc(bas(p.geste))}` : "Rien à faire de ton côté pour l'instant"}</div>` : ''}</div>`;
}
