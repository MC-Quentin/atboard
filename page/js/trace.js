// Le tracé de l'arbre : dans quelle colonne passe chaque branche, et ses traits.
import { L } from './arbre.js';
import { esc, num } from './base.js';
import { D } from './etat.js';
import { PALETTE } from './reglages.js';
import { dayMonth, short } from './textes.js';

const LANE = 14, LARGE = 28, JOINT = 15; // l'écart entre deux branches, serré à côté de la liste, au plus large dans la case de l'arbre
export const ROW = 52, DAY = 36, TRAIT = 24, PLI = 40, PAD = 12; // hauteurs : les mêmes que dans les styles

// `plie` : l'arbre par défaut, où une PR passée (fusionnée ou fermée) tient sur UNE ligne. Ses commits de travail n'y sont
// pas ; ils reviennent quand on la met en avant (mettreEnAvant) et dans la recherche, qui calculent l'arbre entier.
export function computeLayout(plie) {
  const commits = D.commits, index = new Map(commits.map((c, i) => [c.s, i]));
  const owner = new Map();
  const walk = (tip, name) => {
    let s = tip;
    while (s && index.has(s) && !owner.has(s)) { owner.set(s, name); s = commits[index.get(s)].p[0]; }
  };
  walk(D.main.tete, 'main');
  const closed = new Set((D.passees || []).map((q) => q.nom)); // celles-là se dessinent par leur PR
  const past = (b) => b.type === 'fusionnee' || (b.type === 'fermee' && closed.has(b.nom));
  const drawn = D.branches.filter((b) => b.avance > 0 && !past(b))
    .sort((a, b) => (a.type === 'active' ? 0 : 1) - (b.type === 'active' ? 0 : 1) || b.date - a.date);
  const color = { main: 'var(--accent)' };
  let k = 0;
  for (const b of drawn) { color[b.nom] = b.type === 'active' ? PALETTE[k++ % PALETTE.length] : 'var(--grey)'; walk(b.tete, b.nom); }
  for (const b of D.branches) if (!color[b.nom]) color[b.nom] = b.type === 'active' ? PALETTE[k++ % PALETTE.length] : 'var(--grey)';
  // Une branche fusionnée ou fermée garde sa ligne : de son départ de main à son commit de fusion (ou à son dernier commit).
  const passees = new Map();
  for (const q of [...(D.passees || [])].sort((a, b) => a.numero - b.numero)) { // la plus ancienne garde ses commits
    const key = 'pr:' + q.numero;
    passees.set(key, q);
    color[key] = q.etat === 'MERGED' ? PALETTE[num(q.numero) % PALETTE.length] : 'var(--grey)';
    walk(q.tete, key);
  }
  const colorOf = (s) => color[owner.get(s)] || 'var(--grey)';
  const heads = new Map();
  const addHead = (sha, h) => { if (!heads.has(sha)) heads.set(sha, []); heads.get(sha).push(h); };
  for (const b of D.branches) if (!past(b)) addHead(b.tete, { type: b.type, cle: b.avance ? (b.pr ? 'pr:' + num(b.pr.numero) : 'branche:' + b.nom) : '', texte: (b.pr ? `#${num(b.pr.numero)} ` : '') + short(b.nom), c: color[b.nom] });
  for (const [key, q] of passees) if (owner.get(q.tete) === key) addHead(q.tete, { type: 'passee', cle: key, texte: `#${num(q.numero)} ${short(q.nom)}${q.etat === 'CLOSED' ? ' · fermée' : ''}`, c: color[key] });
  const fusions = new Map((D.passees || []).filter((q) => q.fusion).map((q) => [q.fusion, q]));
  // La ligne d'une PR passée : son commit de fusion, sinon son dernier commit (`lignes`). `cache` : commit replié → sa ligne.
  const cache = new Map(), lignes = new Map(), dedans = new Map();
  if (plie) for (const c of commits) {
    const q = passees.get(owner.get(c.s));
    if (!q) continue;
    const ligne = q.fusion && index.has(q.fusion) ? q.fusion : q.tete;
    if (c.s === ligne) lignes.set(c.s, q); else cache.set(c.s, ligne);
  }
  const porte = (s) => { for (let n = 0; cache.has(s) && n < 64; n++) s = cache.get(s); return s; }; // la ligne visible d'un commit replié
  const vu = (s) => { while (s && cache.has(s)) s = commits[index.get(s)].p[0]; return s; }; // son premier ancêtre visible
  for (const s of cache.keys()) { const l = porte(s); if (!dedans.has(l)) dedans.set(l, []); dedans.get(l).push(s); }
  const lanes = [D.main.tete], lc = [colorOf(D.main.tete)], rows = [];
  let maxL = 1;
  for (const c of commits) {
    if (cache.has(c.s)) continue;
    const before = lanes.slice(), bc = lc.slice();
    const idx = [];
    lanes.forEach((s, i) => { if (s === c.s) idx.push(i); });
    let col;
    if (!idx.length) {
      col = lanes.indexOf(null, 1);
      if (col < 0) col = lanes.length;
      lanes[col] = c.s;
    } else col = idx.includes(0) ? 0 : idx[0];
    for (const i of idx) if (i !== col) { lanes[i] = null; lc[i] = null; }
    const mine = colorOf(c.s);
    const edges = [], p0 = vu(c.p[0]), q = fusions.get(c.s);
    if (!p0) { lanes[col] = null; lc[col] = null; }
    else {
      lanes[col] = p0;
      lc[col] = mine;
      for (let p of lignes.has(c.s) ? [] : c.p.slice(1).concat(c.f && index.get(c.f) > index.get(c.s) ? c.f : [])) { // f : la branche d'une PR écrasée en un commit
        if (cache.has(p)) {
          if (cache.get(p) === c.s) continue; // sa propre branche, repliée : la boucle, ci-dessous
          p = vu(p);
          if (!p || p === p0) continue;
        }
        let j = lanes.indexOf(p);
        if (j < 0) { j = lanes.indexOf(null, 1); if (j < 0) j = lanes.length; lanes[j] = p; lc[j] = colorOf(p); }
        edges.push(j);
      }
      // Repliée, la branche reste visible : une boucle à sa couleur, de sa fusion à son départ, sans commit dessus.
      const depart = q && cache.get(q.tete) === c.s ? vu(q.tete) : null;
      if (depart) {
        let j = lanes.indexOf(null, 1);
        if (j < 0) j = lanes.length;
        lanes[j] = depart;
        lc[j] = color['pr:' + q.numero] || 'var(--grey)';
        edges.push(j);
      }
    }
    while (lanes.length > 1 && lanes[lanes.length - 1] === null) { lanes.pop(); lc.pop(); }
    maxL = Math.max(maxL, before.length, lanes.length);
    rows.push({ c, col, before, bc, after: lanes.slice(), ac: lc.slice(), edges, bas: !!p0, color: mine, owner: owner.get(c.s), hay: null });
  }
  const traits = computeTraits(), passages = new Map(); // {composant: [{i, texte, prod}]}, du plus récent au plus ancien
  let vus = traits; // les traits tels que l'arbre les montre : celui d'un commit replié passe sur la ligne de sa PR
  if (cache.size) {
    vus = new Map();
    for (const [sha, t] of traits) {
      const s = porte(sha), a = vus.get(s);
      vus.set(s, a ? { prod: a.prod.concat(t.prod), versions: a.versions.concat(t.versions) } : t);
    }
  }
  rows.forEach((r, i) => {
    const t = vus.get(r.c.s);
    for (const x of t ? [...t.prod.map((y) => ({ i, texte: y.texte, prod: true })), ...t.versions.map((texte) => ({ i, texte }))] : []) {
      const name = x.texte.split(' ')[0];
      if (!passages.has(name)) passages.set(name, []);
      passages.get(name).push(x);
    }
  });
  return { plie: !!plie, rows, maxL, color, heads, passees, fusions, lignes, dedans, traits, vus, passages, commit: new Map(commits.map((c) => [c.s, c])) };
}

// Un trait au-dessus d'un commit : ce qui est dessous forme la version annoncée, ou est parti en production.
function computeTraits() {
  const traits = new Map(), seen = new Set();
  const at = (sha) => { if (!traits.has(sha)) traits.set(sha, { prod: [], versions: [] }); return traits.get(sha); };
  for (const x of [...(D.livraisons || [])].sort((a, b) => b.date - a.date)) {
    at(x.sha).prod.push({ texte: `${x.composant} ${x.version}`, date: x.date, service: !seen.has(x.composant) });
    seen.add(x.composant);
  }
  for (const [sha, list] of Object.entries(D.jalons || {})) {
    const t = at(sha);
    t.versions = list.filter((v) => !t.prod.some((x) => x.texte === v));
  }
  return traits;
}

export function traitHtml(r, i) {
  const t = L.vus.get(r.c.s);
  if (!t || !(t.prod.length || t.versions.length)) return '';
  const prod = t.prod.length ? `${t.prod.some((x) => x.service) ? '<span class="dot"></span>' : ''}<b>${esc(t.prod.map((x) => x.texte).join(' · '))}</b> en production ${esc(dayMonth(t.prod[0].date))}` : '';
  return `<div class="trait${prod ? ' prod' : ''}" role="button" tabindex="0" data-i="${i}"><i></i><span>${[prod, t.versions.map(esc).join(' · ')].filter(Boolean).join(' · ')}</span></div>`;
}
let ecart = LANE, bord = PAD;
export function etaler(largeur) { // dans sa case, l'arbre s'écarte et se tient au milieu ; à côté de la liste (0), il se serre
  const n = L.maxL - 1;
  ecart = largeur ? Math.max(LANE, Math.min(LARGE, Math.floor((largeur - PAD * 2) / Math.max(n, 1)))) : LANE;
  bord = Math.max(PAD, Math.round((largeur - n * ecart) / 2));
}
export const X = (i) => bord + i * ecart;
const courbe = (x1, y1, x2, y2, c) => { const m = (y1 + y2) / 2; return `<path d="M${x1} ${y1}C${x1} ${m} ${x2} ${m} ${x2} ${y2}" fill="none" stroke="${c}" stroke-width="2"/>`; };

export function nodeSvg(r, cx, mid, isHead, isPrev) {
  const q = L.fusions.get(r.c.s) || L.lignes.get(r.c.s);
  if (q) { // une fusion, ou la ligne d'une PR repliée : un losange à la couleur de la branche, jamais le rond d'un commit
    const c = L.color['pr:' + q.numero] || 'var(--grey)';
    return `${isPrev ? `<circle cx="${cx}" cy="${mid}" r="12" fill="none" stroke="var(--ko)" stroke-width="2"/>` : ''}<rect x="${cx - 6.5}" y="${mid - 6.5}" width="13" height="13" rx="3" transform="rotate(45 ${cx} ${mid})" fill="var(--surface)" stroke="${c}" stroke-width="2.5"/><circle cx="${cx}" cy="${mid}" r="2.5" fill="${c}"/>`;
  }
  let s = isPrev ? `<circle cx="${cx}" cy="${mid}" r="9" fill="none" stroke="var(--ko)" stroke-width="2"/>` : '';
  if (r.edges.length) s += `<circle cx="${cx}" cy="${mid}" r="4.5" fill="var(--surface)" stroke="${r.color}" stroke-width="2.5"/>`;
  else if (isHead) s += `<circle cx="${cx}" cy="${mid}" r="6.5" fill="${r.color}" stroke="var(--surface)" stroke-width="2"/>`;
  else s += `<circle cx="${cx}" cy="${mid}" r="${r.col === 0 ? 4.5 : 4}" fill="${r.color}"/>`;
  return s;
}

// Le dessin d'un lot de lignes, en une image : `haut` est la hauteur où il commence, les autres se comptent depuis le haut de l'arbre.
// Une branche qui passe tout droit d'une ligne à la suivante est UN trait, aussi long qu'il faut.
export function dessiner(haut) {
  const fonds = [], droits = [], cours = new Map(), formes = [];
  const droit = (i, y, h, c, plus = '') => {
    const d = cours.get(i), couleur = c || 'var(--grey)';
    if (d && d.y + d.h === y && d.couleur === couleur && d.plus === plus) d.h += h;
    else { const neuf = { i, y, h, couleur, plus }; cours.set(i, neuf); droits.push(neuf); }
  };
  const passe = (voies, couleurs, y, h, plus) => voies.forEach((sha, i) => { if (sha) droit(i, y, h, couleurs[i], plus); });
  const noeud = (r, y, isHead, isPrev, plus = '', traits = '') => { // le fond d'une PR passée continue celui de sa ligne (arbre.css)
    const q = L.fusions.get(r.c.s) || L.lignes.get(r.c.s);
    if (q) fonds.push(`<rect class="fond" y="${y - haut}" width="100%" height="${ROW}" fill="${L.color['pr:' + num(q.numero)] || 'var(--grey)'}"/>`);
    formes.push(`<g${plus}>${traits}${nodeSvg(r, X(r.col), y + ROW / 2 - haut, isHead, isPrev)}</g>`);
  };
  return {
    passe, // les branches qui passent, sans commit
    noeud, // un commit seul, sans ses branches : un résultat de recherche
    ligne: (r, y, isHead, isPrev, hors) => {
      const mid = y + ROW / 2, cx = X(r.col), plus = hors ? ' opacity=".38"' : '';
      let s = '';
      r.before.forEach((sha, i) => {
        // Une branche rejoint sa ligne de départ au-dessus du commit, pas sur lui : elle en part, elle n'y est pas fusionnée.
        if (sha && sha === r.c.s && i !== r.col) s += courbe(X(i), y - haut, cx, y - haut + JOINT, r.bc[i] || 'var(--grey)');
        else if (sha) droit(i, y, sha === r.c.s ? ROW / 2 : ROW, r.bc[i], plus);
      });
      if (r.bas) droit(r.col, mid, ROW / 2, r.ac[r.col] || r.color, plus);
      for (const k of r.edges) s += courbe(cx, mid - haut, X(k), y - haut + ROW, r.ac[k] || 'var(--grey)');
      noeud(r, y, isHead, isPrev, plus, s);
    },
    svg: (bas) => `<svg width="${graphWidth()}" height="${bas - haut}">${fonds.join('')}${droits.map((d) => `<path d="M${X(d.i)} ${d.y - haut}v${d.h}" stroke="${d.couleur}" stroke-width="2"${d.plus}/>`).join('')}${formes.join('')}</svg>`
  };
}
export const graphWidth = (voies = L.maxL) => bord * 2 + (voies - 1) * ecart;
