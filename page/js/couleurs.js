// Des couleurs sobres pour du code qu'on lit : remarques, textes, nombres et mots du langage. Aucune grammaire, aucune dépendance : une forme par
// famille de langages, qui avance sans revenir sur ses pas. Elle peut se tromper d'une couleur, jamais d'une lettre : tout passe par `franc`.
import { franc } from './attente.js';

const MOTS = {
  c: 'abstract as async await break case catch class const constructor continue crate debugger declare default defer delete do dyn else enum export extends extern false final finally fn for from func function get go if impl implements import in instanceof interface is let loop match mod move mut namespace new nil null of override package private protected pub public range readonly ref return satisfies self static struct super switch this throw trait true try type typeof undefined union unsafe use using var void where while yield',
  diese: 'and as assert async await begin break case class continue def del do done elif else elsif end ensure esac except export false False fi finally for from function global if import in is lambda local match module nil None nonlocal not null or pass raise require rescue return self set then true True try unless until when while with yield',
  sql: 'add all alter and as asc begin between by case check column commit constraint create default delete desc distinct drop else end exists foreign from function group having if in index inner insert into is join key left like limit local not null offset on or order outer primary references replace return returns rollback select set table then trigger union unique update using values view when where with'
};
const CHAINE = '"(?:[^"\\\\\\n]+|\\\\[\\s\\S])*"?', SIMPLE = "'(?:[^'\\\\\\n]+|\\\\[\\s\\S])*'?", BLOC = '\\/\\*[\\s\\S]*?(?:\\*\\/|$)', LETTRE = "'(?:[^'\\\\\\n]|\\\\[^\\n][^'\\n]{0,9})'";
// Par famille : ses remarques, ses textes, ses mots.
const FAMILLES = {
  js: [`\\/\\/[^\\n]*|${BLOC}`, `${CHAINE}|${SIMPLE}|\`(?:[^\`\\\\]+|\\\\[\\s\\S])*\`?`, 'c'],
  c: [`\\/\\/[^\\n]*|${BLOC}`, `${CHAINE}|${LETTRE}`, 'c'],
  css: [BLOC, `${CHAINE}|${SIMPLE}`, ''],
  diese: ['#[^\\n]*', `"""[\\s\\S]*?(?:"""|$)|'''[\\s\\S]*?(?:'''|$)|${CHAINE}|${SIMPLE}`, 'diese'],
  sql: [`--[^\\n]*|${BLOC}`, SIMPLE, 'sql'],
  balises: ['<!--[\\s\\S]*?(?:-->|$)', CHAINE, '']
};
const DE = {
  js: 'js mjs cjs jsx ts tsx mts cts vue svelte json jsonc', c: 'rs go c h cc cpp hpp cs java kt kts swift scala dart proto php', css: 'css scss sass less',
  diese: 'py pyi sh bash zsh rb yml yaml toml ini conf cfg env tf pl r ex exs dockerfile makefile', sql: 'sql', balises: 'html htm xml svg'
};
const famille = Object.fromEntries(Object.entries(DE).flatMap(([f, l]) => l.split(' ').map((ext) => [ext, f])));
const formes = {};

function formeDe(f) { // compilée à la première lecture
  const [remarque, texte, mots] = FAMILLES[f];
  return formes[f] ||= { mots: new Set((MOTS[mots] || '').split(' ')), sql: f === 'sql', forme: new RegExp(`(${remarque})|(${texte})|(\\b\\d[\\w.]*)|([A-Za-z_][\\w]*)`, 'g') };
}

// Le HTML de ce texte ; un langage inconnu reste sans couleur.
export function colorer(texte, chemin) {
  const nom = chemin.split('/').pop().toLowerCase(), f = famille[nom.split('.').pop()];
  if (!f) return franc(texte);
  const { mots, sql, forme } = formeDe(f);
  let html = '', ou = 0;
  for (const m of texte.matchAll(forme)) {
    const sorte = m[1] ? 'r' : m[2] ? 't' : m[3] ? 'n' : mots.has(sql ? m[4].toLowerCase() : m[4]) ? 'm' : '';
    if (!sorte) continue;
    html += `${franc(texte.slice(ou, m.index))}<span class="${sorte}">${franc(m[0])}</span>`;
    ou = m.index + m[0].length;
  }
  return html + franc(texte.slice(ou));
}
