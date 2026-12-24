// « @ » dans la saisie : citer une PR, une tâche ou un commit du projet, en cours ou passé. Ce qui part est un texte clair (« PR #12
// (« Tri », fusionnée) »), jamais un « @… » : le terminal de l'agent y chercherait un fichier.
import { esc, num } from './base.js';
import { D } from './etat.js';
import { parseSubj, rel, short, titleOf } from './textes.js';

const COMBIEN = 12, PASSES = 4; // au plus ; et, tant que rien n'est cherché, combien de PR closes et de commits
const DEBUT = /(?:^|[\s(«"'])@([^@\n]{0,40})$/;
const plat = (t) => String(t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
const dite = (t) => t.replace(/\s+/g, ' ').trim().slice(0, 90);

// Tout ce qui peut se citer, le plus proche du travail en cours d'abord : { nom, dit, texte, cle (ce qui se cherche), genre }.
function elements() {
  const out = [], add = (genre, nom, titre, dit, texte, plus = '') => out.push({ genre, nom: `${nom} · ${titre}`, dit, texte, cle: plat(`${nom} ${titre} ${plus}`) });
  const pr = (n, titre, etat, branche, quand) => add(etat === 'ouverte' || etat === 'brouillon' ? 'cours' : 'passee', `PR #${num(n)}`, titre, [etat, quand && rel(quand), short(branche)].filter(Boolean).join(' · '), `PR #${num(n)} (« ${titre} », ${etat}, branche ${branche})`, short(branche));
  for (const b of D.branches) {
    const titre = dite(titleOf(b)), p = b.pr;
    if (p && p.etat === 'OPEN') pr(p.numero, titre, p.brouillon ? 'brouillon' : 'ouverte', b.nom.replace(/ \(#\d+\)$/, ''), b.date);
    else if (b.type === 'active' && b.tache) add('cours', 'Tâche', titre, [num(b.avance) ? 'sans PR' : 'aucun commit', short(b.nom)].join(' · '), `tâche « ${titre} » (branche ${b.nom})`, short(b.nom));
  }
  for (const q of D.passees || []) pr(q.numero, dite(parseSubj(q.titre).text), q.etat === 'MERGED' ? 'fusionnée' : 'fermée', q.nom, q.date);
  for (const c of D.commits) {
    const sujet = dite(c.m);
    add('commit', c.s.slice(0, 7), sujet, `commit · ${rel(c.t)}`, `commit ${c.s.slice(0, 7)} (« ${sujet} »)`);
  }
  return out;
}

export function citations(texte, curseur) { // { debut, mots, trouves } de ce qui se cherche juste avant le curseur ; null : rien à citer là
  const m = DEBUT.exec(texte.slice(0, curseur));
  if (!m || texte.startsWith('/')) return null;
  const cherche = plat(m[1]).trim().split(/\s+/).filter(Boolean), passees = { passee: 0, commit: 0 };
  let trouves = elements().filter((x) => cherche.every((mot) => x.cle.includes(mot)));
  if (!cherche.length) trouves = trouves.filter((x) => x.genre === 'cours' || passees[x.genre]++ < PASSES);
  const numero = /^#?(\d+)$/.exec(cherche.join(' ')); // « @12 » : la PR 12 avant tout ce qui contient ces chiffres
  if (numero) trouves.sort((a, b) => b.cle.startsWith(`pr #${numero[1]} `) - a.cle.startsWith(`pr #${numero[1]} `));
  return trouves.length ? { debut: curseur - m[1].length - 1, mots: m[1], trouves: trouves.slice(0, COMBIEN) } : null;
}

export const citationsHtml = (x, rang) => `<div class="cmds" role="listbox" aria-label="Citer un élément du projet">${x.trouves.map((e, k) =>
  `<button data-cite="${k}" role="option" aria-selected="${k === rang}"><b>${esc(e.nom)}</b><span>${esc(e.dit)}</span></button>`).join('')}</div>`;
