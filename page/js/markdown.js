// Le Markdown des messages et des notes : tout est échappé d'abord, seules quelques formes deviennent des balises. Aucune balise du texte
// n'est jamais interprétée ; un lien ne mène qu'à une adresse http(s), ou, dans une note, là où dit `relier` (memoire.js).
import { esc } from './base.js';

// Les accents d'un texte DÉJÀ échappé : gras, barré, italique. Chaque forme se ferme avant celle qui la contient (jamais de
// balises croisées) ; ce qui n'a pas sa fin reste tel quel. `_` et `*` ne valent qu'aux bords d'un mot : `nom_de_fichier` et
// `2*3*4` ne changent pas.
const FORMES = [['**', 'strong'], ['~~', 'del'], ['*', 'em'], ['_', 'em']];
const MOT = /[\p{L}\p{N}_]/u;
const colle = (c) => c !== undefined && !/\s/.test(c);
const seul = (t, i, d) => d.length > 1 || (t[i - 1] !== d && t[i + 1] !== d); // un signe simple n'est pas la moitié d'un double
const ouvre = (t, i, d) => colle(t[i + d.length]) && seul(t, i, d) && (d.length > 1 || !MOT.test(t[i - 1] || ''));

// Chercher une fin se compte : des milliers de formes jamais fermées ne figent pas la page. Le compte d'un message épuisé
// (jamais par un texte ordinaire), ce qui reste garde ses signes tels quels.
let pas = 0;

function ferme(t, de, d) { // où se ferme la forme ouverte juste avant `de`, ou -1
  for (let j = de + 1; j < t.length; j++) {
    if (--pas < 0) return -1;
    if (d === '*' && t.startsWith('**', j) && ouvre(t, j, '**')) { // un gras dans l'italique : sa fin n'est pas celle de l'italique
      const fin = ferme(t, j + 2, '**');
      if (fin > 0) { j = fin + 1; continue; }
    }
    if (t.startsWith(d, j) && colle(t[j - 1]) && t[j + d.length] !== d[0] && seul(t, j, d) && (d.length > 1 || !MOT.test(t[j + 1] || ''))) return j;
  }
  return -1;
}

function accents(t, dans = []) { // dans : les signes déjà ouverts autour ; aucun ne se rouvre dans lui-même
  let out = '';
  for (let i = 0; i < t.length;) {
    const f = '*~_'.includes(t[i]) && FORMES.find(([d]) => !dans.includes(d) && t.startsWith(d, i) && ouvre(t, i, d)), fin = f ? ferme(t, i + f[0].length, f[0]) : -1;
    if (fin < 0) { out += t[i++]; continue; }
    out += `<${f[1]}>${accents(t.slice(i + f[0].length, fin), [...dans, f[0]])}</${f[1]}>`;
    i = fin + f[0].length;
  }
  return out;
}

// Une adresse s'arrête avant ce qui la ferme dans une phrase : une parenthèse, un guillemet ou un chevron (échappés : tout `&`
// qui n'est pas `&amp;`, pris d'un bloc), une ponctuation finale. Un libellé a une longueur bornée : une ligne de crochets
// jamais fermés se lit d'un trait.
const LIEN = /\[([^\]\n\0]{1,300})\]\((https?:\/\/[^\s)\0]+)\)|(https?:\/\/(?:&amp;|[^\s&<)\0])*(?:&amp;|[^\s&<).,;:!?\0]))/g; // `\0` : un lien de note déjà mis de côté, jamais dans une adresse

// Ce qu'une note relie en plus : `[[note]]`, `[[note|texte]]`, `[texte](chemin relatif)`. Les mêmes formes qu'atboard/memoire/notes.py ; un
// crochet ouvrant arrête le libellé. `relier(cible, libellé en HTML)`, posé par `md` le temps d'une note, rend le HTML du lien, ou rien.
const RELIE = /`[^`\n]+`|\[\[([^[\]|\n]{1,200})(?:\|([^[\]\n]{1,200}))?\]\]|!?\[([^[\]\n]{1,300})\]\(([^\s()<>]{1,600})(?:\s+"[^"\n]{0,200}")?\)/g;
let relier = null;
const sansLien = (t) => t.split(/(`[^`\n]+`)/).map((part) => (/^`[^`\n]+`$/.test(part) ? `<code>${esc(part.slice(1, -1))}</code>` : accents(esc(part)))).join('');

function inline(t) {
  if (!relier) return ligne(t);
  const relies = []; // mis de côté comme les autres liens : `\0` ne peut pas venir du texte
  const reste = t.replace(RELIE, (tout, note, dite, texte, cible) => {
    const h = note ? relier(`[[${note.trim()}]]`, sansLien(dite || note)) : cible && relier(cible, sansLien(texte));
    return h ? `\0r${relies.push(h) - 1}\0` : tout;
  });
  return ligne(reste).replace(/\0r(\d+)\0/g, (_, n) => relies[n]);
}

// Une ligne : le code tel quel ; ailleurs, les liens d'abord (mis de côté : une adresse garde ses `_` et ses `*`), puis les accents.
function ligne(t) {
  return String(t).split(/(`[^`\n]+`)/).map((part) => {
    if (/^`[^`\n]+`$/.test(part)) return `<code>${esc(part.slice(1, -1))}</code>`;
    const liens = [];
    const texte = esc(part).replace(LIEN, (_, label, href, bare) => `\0${liens.push(`<a href="${href || bare}" target="_blank" rel="noopener">${label ? accents(label) : bare}</a>`) - 1}\0`);
    return accents(texte).replace(/\0(\d+)\0/g, (_, n) => liens[n]);
  }).join('');
}

// Une liste et ses sous-listes : un élément plus en retrait (deux espaces au moins) ouvre une liste dans celui qui le précède ;
// à retrait égal, changer de genre (puces, numéros) en ouvre une autre. Une liste numérotée garde le numéro de son premier élément.
function liste(items) {
  const pile = [], haut = () => pile[pile.length - 1], fin = () => `</li></${pile.pop().o ? 'ol' : 'ul'}>`;
  let h = '';
  for (const x of items) {
    while (pile.length && (x.n < haut().n || (x.n < haut().n + 2 && x.o !== haut().o))) h += fin();
    if (pile.length && x.n < haut().n + 2) h += '</li>';
    else { pile.push({ n: x.n, o: x.o }); h += x.o ? `<ol start="${x.s}">` : '<ul>'; }
    h += `<li>${inline(x.t)}`;
  }
  while (pile.length) h += fin();
  return h;
}

const ELEMENT = /^([-*•]|\d{1,9}[.)])\s+(.*)$/; // un numéro d'élément, pas un nombre sans fin (il devient l'attribut `start`)
const retrait = (ligne) => /^\s*/.exec(ligne)[0].replace(/\t/g, '    ').length;

// Dans un message, chaque retour à la ligne compte. Une note est écrite en lignes coupées : elles se suivent, sauf après deux espaces ou « \ ».
const suivre = (lignes) => (relier ? lignes.join(' ').split(/\\?\n ?/).filter(Boolean) : lignes).map(inline).join('<br>');

export function md(src, relie = null) {
  relier = relie;
  try { return rendre(src); } finally { relier = null; }
}

function rendre(src) {
  const out = [], lines = String(src || '').replace(/[\r\0]/g, '').split('\n');
  let para = [];
  pas = 200000 + 100 * String(src || '').length;
  const flush = () => { if (para.length) out.push(`<p>${suivre(para)}</p>`); para = []; };
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i], t = line.trim();
    if (/^```/.test(t)) {
      const code = [];
      flush();
      while (++i < lines.length && !/^```/.test(lines[i].trim())) code.push(lines[i]);
      out.push(`<pre>${esc(code.join('\n'))}</pre>`);
    } else if (/^\|.*\|$/.test(t)) {
      const rows = [];
      flush();
      for (; i < lines.length && /^\|.*\|$/.test(lines[i].trim()); i++) if (!/^[|\s:-]+$/.test(lines[i])) rows.push(lines[i].trim().slice(1, -1).split('|'));
      i--;
      out.push(`<div class="tab"><table>${rows.map((r, k) => `<tr>${r.map((c) => `<${k ? 'td' : 'th'}>${inline(c.trim())}</${k ? 'td' : 'th'}>`).join('')}</tr>`).join('')}</table></div>`);
    } else if (ELEMENT.test(t)) {
      const items = [];
      flush();
      for (; i < lines.length; i++) {
        const u = lines[i].trim(), m = ELEMENT.exec(u);
        if (m) items.push({ n: retrait(lines[i]), o: /^\d/.test(u), s: parseInt(u, 10), t: m[2] });
        else if (u && /^\s/.test(lines[i])) items[items.length - 1].t += ' ' + u; // la suite d'un élément, en retrait
        else break;
      }
      i--;
      out.push(liste(items));
    } else if (/^#{1,6}\s/.test(t)) { flush(); out.push(`<div class="h">${inline(t.replace(/^#+\s+/, ''))}</div>`); }
    else if (/^>\s?/.test(t)) {
      const q = [];
      flush();
      for (; i < lines.length && /^>/.test(lines[i].trim()); i++) q.push(lines[i].trim().replace(/^>\s?/, ''));
      i--;
      out.push(`<blockquote>${suivre(q)}</blockquote>`);
    } else if (!t) flush();
    else para.push(relier && /(?: {2}|\\)$/.test(line) ? `${t}\n` : t);
  }
  flush();
  return out.join('');
}
