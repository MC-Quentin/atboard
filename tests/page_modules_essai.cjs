// Le contrôle des modules (page_modules.cjs) voit-il ce qu'il cherche ? Trois modules écrits ici : deux fautifs, chaque faute
// une fois, et un troisième fait de formes justes qu'il ne doit pas prendre pour des fautes. Puis des formes que la page
// n'emploie pas : devant elles il s'arrête, ou il se plaint, jamais il ne se tait. Rend en JSON ce qu'il en dit. Lancé par
// test_page_modules.py.
const { controler } = require('./page_modules.cjs');
const MODULES = {
  'a.js': [
    "import { absent, present } from './b.js';", // absent : n'existe pas là-bas, et ne sert pas ici
    "import { inutile } from './b.js';", // importé pour rien
    "import { compteur } from './b.js';",
    "import { sortie } from './c.js';",
    'export const utile = () => present() + inconnu + compteur + sortie;', // inconnu : ni déclaré, ni importé
    'compteur++;', // réaffecté, alors que b.js l'exporte
    'const oublie = 1;', // ne sert à rien
    'function jamais() { return jamais; }', // ne se cite qu'elle-même : pas vue (une limite, celle des analyseurs de portées aussi)
    'export const seul = 2;' // exporté pour rien
  ],
  'b.js': [
    "import { utile } from './a.js';",
    'export const present = () => 1, inutile = 2;',
    'export let compteur = 0;',
    'utile();'
  ],
  'c.js': [ // rien à redire : motifs emboîtés, valeurs par défaut, gabarits et expressions régulières, clés qui sont aussi des mots
    "import { present } from './b.js';",
    'const { a, b: [c, d = present()], ...reste } = { a: 1, b: [2] };',
    'const f = ({ x, y: { z } = {} }, [p, q] = [], ...autres) => x + z + p + q + autres.length;',
    'function g(n = 1) { try { return n / 0; } catch { return 0; } finally { f(c); } }',
    'for (const [k, v] of Object.entries(reste)) g(k + v);',
    'for (let i = 0; i < 2; i++) if (i) g(i); else g(-i);',
    "const gabarit = `a ${`b ${a} ${d}`} ${f({ x: 1 }, [])} \\${non} \\``, motif = /[/\"'`]\\/${}/g.test(gabarit) ? 1 / 2 / 3 : 0;",
    "const objet = { cle: 1, 'autre': 2, [gabarit]: 3, a, methode: (cle) => cle, async: 1, of: 2, in: 3 };",
    'export const sortie = async (e) => { await e; e.catch = 1; return objet?.cle ?? (motif || objet.async.of); };'
  ]
};
const INCONNUES = ['export class Forme {}', "import tout from './a.js';\nexport const f = () => tout;", "import * as tout from './a.js';\nexport const f = () => tout;", 'export default 1;', 'const a = 1;\nexport { a };',
  'export function* f() { yield 1; }', 'export const f = (n) => { for (const i of n) do { n--; } while (n); };', 'export const f = () => { boucle: for (;;) { break boucle; } };'];
const sources = Object.fromEntries(Object.entries(MODULES).map(([f, lignes]) => [f, `${lignes.join('\n')}\n`]));
const devant = (texte) => { try { return controler({ 'd.js': texte }).filter((x) => !x.includes('exporté pour rien')); } catch (e) { return e.message; } };
console.log(JSON.stringify({ fautes: controler(sources).sort(), inconnues: INCONNUES.map(devant) }));
