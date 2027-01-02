// Les modules de la page tiennent ensemble : chaque nom lu est déclaré ou importé, chaque import existe et sert, rien n'est
// réaffecté d'un module à l'autre. Un import oublié ne casse sinon qu'au toucher d'un bouton. Lancé par test_page_modules.py,
// avec Node seul : un découpage en jetons et les portées qu'ouvrent les accolades, les fonctions et les boucles. Ce n'est pas
// un analyseur complet : il connaît les formes que la page emploie, et s'arrête net devant les autres (classes, étiquettes).
const fs = require('fs'), path = require('path');
const NAVIGATEUR = new Set(('document window location history localStorage sessionStorage fetch setTimeout clearTimeout setInterval requestAnimationFrame performance CSS '
  + 'getComputedStyle matchMedia scrollTo scrollY innerWidth crypto Uint8Array AbortController AbortSignal IntersectionObserver ResizeObserver Image URL Event Blob FileReader Response CompressionStream '
  + 'Object Array Map Set Number String Boolean Math Date JSON Promise RegExp parseInt parseFloat isNaN undefined encodeURIComponent decodeURIComponent NaN Infinity Error').split(' '));
const MOTS = new Set('const let var function return if else for while do break continue new delete typeof instanceof in void try catch finally throw await import export default class extends super this null true false switch case yield'.split(' '));
const PHRASE = new Set('const let var return if else for while do break continue try catch finally throw import export switch case'.split(' ')); // ne commence qu'une instruction
const SIGNES = ['>>>=', '...', '===', '!==', '**=', '<<=', '>>=', '>>>', '&&=', '||=', '??=', '=>', '==', '!=', '<=', '>=', '&&', '||', '??', '?.', '++', '--', '+=', '-=', '*=', '/=', '%=', '&=', '|=', '^=', '<<', '>>', '**'];
const AFFECTE = new Set(['=', '+=', '-=', '*=', '/=', '%=', '**=', '<<=', '>>=', '>>>=', '&=', '|=', '^=', '&&=', '||=', '??=', '++', '--']);
const OUVRE = { '(': ')', '[': ']', '{': '}', '${': '}' };

// Le texte en jetons { t: id | nb | txt | re | s, v, l: ligne }. Un gabarit donne ses expressions `${…}` entre deux jetons.
function jetons(src, f) {
  const T = [], gabarits = []; // gabarits : la profondeur d'accolades où chaque gabarit ouvert reprend
  let i = 0, l = 1, creux = 0;
  const pousse = (t, v) => T.push({ t, v, l }), avant = () => T[T.length - 1];
  const texteDeGabarit = () => { // du texte jusqu'à `${` ou la fin du gabarit
    for (; i < src.length; i++) {
      if (src[i] === '\\') i++;
      else if (src[i] === '`') { i++; gabarits.pop(); return pousse('txt', '`'); }
      else if (src[i] === '$' && src[i + 1] === '{') { i += 2; creux++; return pousse('s', '${'); }
      else if (src[i] === '\n') l++;
    }
    throw new Error(`${f} : gabarit sans fin`);
  };
  while (i < src.length) {
    const c = src[i], d = src[i + 1];
    if (c === '\n') { l++; i++; } else if (/\s/.test(c)) i++;
    else if (c === '/' && d === '/') i = (src.indexOf('\n', i) + 1 || src.length + 1) - 1;
    else if (c === '/' && d === '*') { const fin = src.indexOf('*/', i + 2); l += src.slice(i, fin).split('\n').length - 1; i = fin + 2; }
    else if (c === '`') { i++; gabarits.push(creux); texteDeGabarit(); }
    else if (c === "'" || c === '"') { let j = i + 1; for (; src[j] !== c; j++) { if (src[j] === '\\') j++; if (j >= src.length) throw new Error(`${f}:${l} chaîne sans fin`); } pousse('txt', src.slice(i, j + 1)); i = j + 1; }
    else if (/[\p{L}_$]/u.test(c)) { const m = /^[\p{L}\p{N}_$]+/u.exec(src.slice(i))[0]; pousse('id', m); i += m.length; }
    else if (/\d/.test(c) || (c === '.' && /\d/.test(d || ''))) { const m = /^[\d.][\w.]*/.exec(src.slice(i))[0]; pousse('nb', m); i += m.length; }
    else if (c === '/' && (!avant() || (avant().t === 's' && ![')', ']', '}'].includes(avant().v)) || (avant().t === 'id' && MOTS.has(avant().v)))) { // une expression régulière, pas une division
      let j = i + 1, classe = false;
      for (; src[j] !== '/' || classe; j++) { if (src[j] === '\\') j++; else if (src[j] === '[') classe = true; else if (src[j] === ']') classe = false; else if (src[j] === '\n' || j >= src.length) throw new Error(`${f}:${l} expression régulière sans fin`); }
      i = j + 1 + /^[a-z]*/.exec(src.slice(j + 1))[0].length;
      pousse('re', '/');
    } else {
      const s = SIGNES.find((x) => src.startsWith(x, i)) || c;
      if (s === '{') creux++;
      if (s === '}') { creux--; pousse('s', s); i++; if (gabarits.length && gabarits[gabarits.length - 1] === creux) texteDeGabarit(); continue; }
      pousse('s', s);
      i += s.length;
    }
  }
  return T;
}

function analyser(f, src) {
  const T = jetons(src, f), paire = [], pile = [], fautes = [], exports = new Set(), groupes = [], imports = [];
  T.forEach((j, i) => {
    if (j.t !== 's') return;
    if (OUVRE[j.v]) pile.push(i);
    else if ([')', ']', '}'].includes(j.v)) { const o = pile.pop(); if (o === undefined || OUVRE[T[o].v] !== j.v) throw new Error(`${f}:${j.l} « ${j.v} » sans son ouverture`); paire[o] = i; paire[i] = o; }
  });
  if (pile.length) throw new Error(`${f}:${T[pile[0]].l} « ${T[pile[0]].v} » jamais fermé`);
  const v = (i) => (T[i] ? T[i].v : undefined), est = (i, x) => !!T[i] && T[i].t === 's' && T[i].v === x, nom = (i) => !!T[i] && T[i].t === 'id' && !MOTS.has(T[i].v);
  const module_ = { de: 0, a: T.length, noms: new Set() }, portees = [module_];
  const ouvrante = (i) => { for (let k = i - 1; k >= 0; k--) { if (est(k, ')') || est(k, ']') || est(k, '}')) k = paire[k]; else if (T[k].t === 's' && OUVRE[T[k].v]) return k; } return -1; }; // le groupe qui contient le jeton i
  // Où finit l'expression qui commence en k : une virgule, un point-virgule, la fin de son groupe, ou une instruction sans `;` avant elle.
  const finExpr = (k) => { for (; k < T.length; k++) { if (T[k].t === 's' && OUVRE[T[k].v]) k = paire[k]; else if (est(k, ',') || est(k, ';') || est(k, ')') || est(k, ']') || est(k, '}') || (T[k].t === 'id' && PHRASE.has(T[k].v))) return k; } return k; };
  const sauteDefaut = (k) => (est(k, '=') ? finExpr(k + 1) : k);
  function finInstruction(k) { // le dernier jeton de l'instruction qui commence en k : ce que couvre la variable d'une boucle
    if (est(k, '{')) return paire[k];
    const mot = T[k] && T[k].t === 'id' ? T[k].v : '';
    if (mot === 'if') { const f1 = finInstruction(paire[k + 1] + 1); return T[f1 + 1] && T[f1 + 1].t === 'id' && T[f1 + 1].v === 'else' ? finInstruction(f1 + 2) : f1; }
    if (mot === 'for' || mot === 'while') return finInstruction(paire[k + 1] + 1);
    if (mot === 'try') { let fin = paire[k + 1]; if (v(fin + 1) === 'catch') fin = est(fin + 2, '(') ? paire[paire[fin + 2] + 1] : paire[fin + 2]; if (v(fin + 1) === 'finally') fin = paire[fin + 2]; return fin; }
    if (mot === 'do' || mot === 'switch') throw new Error(`${f}:${T[k].l} « ${mot} » : forme que ce contrôle ne connaît pas`);
    for (let j = k; j < T.length; j++) { if (T[j].t === 's' && OUVRE[T[j].v]) j = paire[j]; else if (est(j, ';')) return j; else if (est(j, ')') || est(j, ']') || est(j, '}')) return j - 1; }
    return T.length - 1;
  }
  function motif(i, noms) { // marque ce qu'un motif lie (`a`, `{ a, b: [c] = d, ...e }`) ; rend l'indice d'après
    if (est(i, '...')) return motif(i + 1, noms);
    if (nom(i)) { T[i].r = 'lie'; noms.push(T[i].v); return i + 1; }
    if (!est(i, '{') && !est(i, '[')) throw new Error(`${f}:${T[i].l} motif inattendu « ${v(i)} »`);
    for (let k = i + 1; k < paire[i];) {
      if (est(k, ',')) k++;
      else if (est(i, '{') && est(k, '[')) k = sauteDefaut(motif(paire[k] + 2, noms)); // une clé calculée : `[cle]: motif`
      else if (est(i, '{') && est(k + 1, ':')) { T[k].r = 'cle'; k = sauteDefaut(motif(k + 2, noms)); }
      else k = sauteDefaut(motif(k, noms));
    }
    return paire[i] + 1;
  }
  const parametres = (o, noms) => { for (let k = o + 1; k < paire[o];) k = est(k, ',') ? k + 1 : sauteDefaut(motif(k, noms)); };
  const plusPetite = (i) => portees.filter((p) => p.de <= i && i <= p.a).reduce((a, b) => (b.a - b.de < a.a - a.de ? b : a));
  const exporte = (i) => (v(i - 1) === 'export' ? true : v(i - 1) === 'async' && v(i - 2) === 'export');

  // Première passe : les portées et ce qu'elles déclarent.
  T.forEach((j, i) => { if (est(i, '{')) portees.push({ de: i, a: paire[i], noms: new Set() }); });
  const declarations = []; // [indice, noms] : rangées quand toutes les portées sont connues
  for (let i = 0; i < T.length; i++) {
    const j = T[i];
    if (est(i - 1, '.') || est(i - 1, '?.')) continue; // `.catch(…)`, `.delete(…)` : des propriétés, pas des mots de la langue
    if (j.t === 'id' && j.v === 'class') throw new Error(`${f}:${j.l} une classe : forme que ce contrôle ne connaît pas`);
    if (j.t === 'id' && j.v === 'import' && !est(i + 1, '.')) { // import { a, b as c } from './x.js'
      if (!est(i + 1, '{')) throw new Error(`${f}:${j.l} import sans accolades : forme que ce contrôle ne connaît pas`);
      const fin = paire[i + 1], de = T[fin + 2].v.slice(1, -1);
      for (let k = i + 2; k < fin; k++) {
        if (est(k, ',')) continue;
        const local = v(k + 1) === 'as' ? k + 2 : k;
        imports.push({ nom: T[k].v, local: T[local].v, de });
        module_.noms.add(T[local].v);
        k = local;
      }
      for (let k = i; k <= fin + 2; k++) T[k].r = 'mot';
      i = fin + 2;
    } else if (j.t === 'id' && ['const', 'let', 'var'].includes(j.v)) {
      const noms = [], boucle = est(i - 1, '(') && v(i - 2) === 'for';
      let k = i + 1;
      for (;;) { k = sauteDefaut(motif(k, noms)); if (est(k, ',')) k++; else break; }
      if (boucle && ['of', 'in'].includes(v(k))) T[k].r = 'mot';
      if (boucle) portees.push({ de: i - 1, a: finInstruction(i - 2), noms: new Set(noms) }); // la boucle entière : sa tête et son corps
      else declarations.push([i, noms]);
      if (exporte(i)) { noms.forEach((x) => exports.add(x)); groupes.push(noms); }
    } else if (j.t === 'id' && j.v === 'function') {
      const o = nom(i + 1) ? i + 2 : i + 1, noms = [];
      if (!est(o, '(') || !est(paire[o] + 1, '{')) throw new Error(`${f}:${j.l} fonction : forme que ce contrôle ne connaît pas`);
      if (nom(i + 1)) { T[i + 1].r = 'lie'; declarations.push([i, [T[i + 1].v]]); if (exporte(i)) { exports.add(T[i + 1].v); groupes.push([T[i + 1].v]); } }
      parametres(o, noms);
      portees.push({ de: o, a: paire[paire[o] + 1], noms: new Set(noms) });
    } else if (est(i, '=>')) {
      const noms = [], de = est(i - 1, ')') ? paire[i - 1] : i - 1;
      if (est(i - 1, ')')) parametres(de, noms); else motif(de, noms);
      if (v(de - 1) === 'async') T[de - 1].r = 'mot';
      portees.push({ de, a: est(i + 1, '{') ? paire[i + 1] : finExpr(i + 1) - 1, noms: new Set(noms) });
    } else if (j.t === 'id' && j.v === 'catch' && est(i + 1, '(')) {
      const noms = [];
      parametres(i + 1, noms);
      portees.push({ de: i + 1, a: paire[paire[i + 1] + 1], noms: new Set(noms) });
    } else if (j.t === 'id' && j.v === 'async' && v(i + 1) === 'function') j.r = 'mot';
    else if (j.t === 'id' && j.v === 'export' && !['const', 'let', 'function', 'async'].includes(v(i + 1))) throw new Error(`${f}:${j.l} export « ${v(i + 1)} » : forme que ce contrôle ne connaît pas`);
  }
  for (const [i, noms] of declarations) { const p = plusPetite(i); noms.forEach((x) => p.noms.add(x)); }

  // Seconde passe : chaque nom lu se trouve dans une portée qui le contient, ou le navigateur le fournit.
  const servis = new Set(), locaux = new Set(imports.map((x) => x.local));
  T.forEach((j, i) => {
    if (j.t !== 'id' || j.r === 'mot' || j.r === 'cle' || MOTS.has(j.v) || est(i - 1, '.') || est(i - 1, '?.')) return;
    if (est(i + 1, ':') && (est(i - 1, '{') || est(i - 1, ',')) && est(ouvrante(i), '{')) return; // la clé d'un objet
    const dedans = portees.filter((p) => p !== module_ && p.de <= i && i <= p.a && p.noms.has(j.v)).length > 0;
    if (j.r === 'lie') return;
    if (dedans) return;
    if (!module_.noms.has(j.v)) { if (!NAVIGATEUR.has(j.v)) fautes.push(`${f}:${j.l} ${j.v} : ni déclaré, ni importé`); return; }
    servis.add(j.v);
    if (locaux.has(j.v) && (AFFECTE.has(v(i + 1)) && T[i + 1].t === 's' || est(i - 1, '++') || est(i - 1, '--'))) fautes.push(`${f} : ${j.v} réaffecté, alors qu'un autre module l'exporte`);
  });
  for (const x of imports) if (!servis.has(x.local)) fautes.push(`${f} : ${x.local} importé pour rien`);
  for (const x of module_.noms) if (!locaux.has(x) && !servis.has(x) && !exports.has(x)) fautes.push(`${f} : ${x} ne sert à rien`);
  return { exports, groupes, imports, fautes };
}

// Les modules d'un dossier ({ fichier: son texte }) : les fautes de chacun, puis celles qui ne se voient qu'entre eux.
function controler(sources) {
  const modules = {}, fautes = [], lus = new Set();
  for (const f of Object.keys(sources).sort()) { modules[f] = analyser(f, sources[f]); fautes.push(...modules[f].fautes); }
  for (const [f, { imports }] of Object.entries(modules)) for (const { nom, de } of imports) {
    const m = modules[path.basename(de)];
    if (!m || !m.exports.has(nom)) fautes.push(`${f} : ${nom} n'existe pas dans ${de}`);
    lus.add(`${path.basename(de)} ${nom}`);
  }
  for (const [f, { groupes }] of Object.entries(modules)) for (const noms of groupes) if (!noms.some((x) => lus.has(`${f} ${x}`))) fautes.push(`${f} : ${noms.join(', ')} exporté pour rien`);
  return fautes;
}

Object.assign(exports, { analyser, controler });
if (require.main === module) {
  const dossier = process.argv[2];
  console.log(JSON.stringify(controler(Object.fromEntries(fs.readdirSync(dossier).filter((x) => x.endsWith('.js')).map((f) => [f, fs.readFileSync(path.join(dossier, f), 'utf8')])))));
}
