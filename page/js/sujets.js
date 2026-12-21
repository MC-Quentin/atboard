// Un sujet déjà en cours : la tâche ou la PR ouverte à laquelle ressemble ce qui s'écrit dans « + Tâche ». Des mots en commun,
// pesés par leur rareté dans l'historique : ni modèle, ni jeton. Dans le doute, rien (exemples : tests/sujets.json).
import { num } from './base.js';
import { D } from './etat.js';
import { descOf, parseSubj, short, titleOf } from './textes.js';

// Ce que disent toutes les demandes : articles, politesses, verbes à tout faire, et les noms de l'outil lui-même.
const VIDES = new Set(('les des une aux dans sur sous avec sans pour par que qui quoi dont est sont ete etre avoir ont fait faire fais quand comme plus moins tres tout toute tous toutes trop encore aussi '
  + 'mais donc car puis alors son ses leur leurs mes mon tes ton nos notre vos votre cet cette ces ceux celle celui elle elles ils nous vous moi toi lui soi ici rien chaque entre vers apres avant depuis pendant '
  + 'peut peux peu doit dois faut veux veut voudrais aimerais serait ajoute ajouter change changer corrige corriger ameliore ameliorer modifie modifier mets mettre rends rendre devient devenir reste rester '
  + 'nouveau nouvelle nouveaux bien mieux meme autre autres premier premiere deux trois fois jour lieu petit petite grand grande atboard app dev outil tache taches feat fix pas non oui').split(' '));

function mots(texte) { // sans accent ni pluriel, six lettres au plus : « fusionner » et « fusion » se valent
  const nus = String(texte || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().match(/[a-z0-9]{3,}/g) || [];
  return new Set(nus.filter((m) => !VIDES.has(m)).map((m) => m.replace(/(?<=.{3})[sx]$/, '').slice(0, 6)));
}

let rarete = null; // { D, n, vus } : combien de titres de l'historique portent chaque mot

function poids(mot) {
  if (!rarete || rarete.D !== D) {
    rarete = { D, n: 1, vus: {} };
    for (const c of D.commits || []) { rarete.n++; for (const m of mots(parseSubj(c.m).text)) rarete.vus[m] = num(rarete.vus[m]) + 1; }
  }
  return Math.log((rarete.n + 1) / (num(rarete.vus[mot]) + 1));
}

function ressemblance(texte, titre, suite) { // de 0 à 1 : la part du titre retrouvée dans le texte ; la suite confirme
  const dits = mots(texte), duTitre = [...mots(titre)], somme = (l) => l.reduce((s, m) => s + poids(m), 0);
  const communs = duTitre.filter((m) => dits.has(m)), autres = [...mots(suite)].filter((m) => dits.has(m) && !communs.includes(m));
  if (communs.length + autres.length < 3 || !communs.length) return 0; // un ou deux mots en commun ne disent rien
  return Math.min(1, (somme(communs) + 0.5 * somme(autres)) / Math.max(1, somme(duTitre)));
}
const SEUIL = 0.45;
const DEBUT = 400; // le sujet se dit au début ; un long texte finirait par ressembler à tout

export function sujetProche(texte, ecartes) { // la branche la plus ressemblante, ou rien
  let mieux = null, haut = SEUIL;
  const debut = texte.trim().slice(0, DEBUT);
  for (const b of D.branches) {
    if (b.type !== 'active' || !(b.tache || b.pr) || ecartes.includes(b.nom)) continue;
    const n = ressemblance(debut, titleOf(b), `${descOf(b)} ${short(b.nom).replace(/-/g, ' ')}`);
    if (n >= haut) { mieux = b; haut = n; }
  }
  return mieux;
}
