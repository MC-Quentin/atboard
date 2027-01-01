// Les calculs d'un profil (docs/lab.md, « Où part le temps »), sans rien dessiner. Les mêmes que atboard/lab/classer.py : tests/profils.json
// tient les deux à la même réponse. `p` : une piste, UN fil ou UNE mémoire ; rien ne s'additionne d'une piste à l'autre.

const REPOS = '(au repos)', OCCUPE = '(occupé, sans nom)', HORS = [OCCUPE, REPOS], RIEN = '(non attribué)';
export const GROUPES = { nom: 'Fonction ou nom', famille: 'Famille', fichier: 'Fichier', module: 'Module', bibliotheque: 'Bibliothèque' };
export const TRIS = { propre: 'Temps propre', total: 'Temps total', appels: 'Nombre d\'appels', image: 'Coût par image' };
const NOM = 0, FAMILLE = 1, FICHIER = 2, LIGNE = 3, BIBLIOTHEQUE = 4; // les colonnes de `profil.noms`

const calcules = new Map(); // une piste ne change pas : ses sommes se font une fois
function sommes(p) {
  let x = calcules.get(p);
  if (!x) {
    const propre = p.parents.map((_, k) => p.propre.reduce((s, passage) => s + passage[k], 0)), total = [...propre], fils = p.parents.map(() => []);
    for (let k = total.length - 1; k > 0; k--) total[p.parents[k]] += total[k];
    p.parents.forEach((parent, k) => { if (k) fils[parent].push(k); });
    for (const l of fils) l.sort((a, b) => total[b] - total[a] || a - b);
    if (calcules.size > 40) calcules.clear(); // des profils refermés : la page reste ouverte des jours
    calcules.set(p, x = { propre, total, fils });
  }
  return x;
}
const totaux = (p) => sommes(p).total;

const somme = (l) => l.reduce((s, x) => s + x, 0);
const base = (p) => (p.cumule ? totaux(p)[0] : Math.max(somme(p.durees), totaux(p)[0])) || 1; // cent pour cent
export const nomDe = (profil, p, k) => profil.noms[p.noms[k]] || [RIEN, '', '', 0, ''];

function groupe(n, par) {
  if (HORS.includes(n[NOM])) return n[NOM];
  if (par === 'module') return n[FICHIER].split('/').slice(0, -1).join('/') || (n[FICHIER] ? '(racine du projet)' : '(sans fichier)');
  return { famille: n[FAMILLE] || '(sans famille)', fichier: n[FICHIER] || '(sans fichier)', bibliotheque: n[BIBLIOTHEQUE] || '(le projet)' }[par];
}
// Ce qui distingue un poste d'un autre : deux lignes d'une même fonction n'en font qu'un.
const cleDe = (n, par = 'nom') => (par === 'nom' ? `${n[NOM]}\n${n[FICHIER]}` : `${groupe(n, par)}\n`);

// Un poste : {cle, nom, famille, fichier, ligne, propre, total, appels, image, part, partTotal, noeud}, en valeurs d'un passage moyen. `noeud` : où il pèse le plus.
export function postes(profil, p, { par = 'nom', tri = 'propre', cherche = '' } = {}) {
  const { propre, total } = sommes(p), cles = profil.noms.map((n) => cleDe(n, par)), vus = new Map(), n = p.durees.length, tout = base(p), images = p.images ? somme(p.images) : 0;
  for (let k = 1; k < p.parents.length; k++) {
    const cle = cles[p.noms[k]];
    let x = vus.get(cle);
    if (!x) vus.set(cle, x = { cle, de: profil.noms[p.noms[k]], propre: 0, total: 0, appels: 0, noeud: k });
    x.propre += propre[k];
    x.appels += p.appels ? p.appels[k] : 0;
    let a = p.parents[k];
    while (a > 0 && cles[p.noms[a]] !== cle) a = p.parents[a];
    if (a <= 0) x.total += total[k]; // sinon il est déjà compté dans celui qui l'appelle, du même nom
    if (total[k] > total[x.noeud]) x.noeud = k;
  }
  const mot = cherche.trim().toLowerCase(), seul = par === 'nom', dits = [];
  for (const x of vus.values()) {
    const { de } = x, nom = x.cle.split('\n')[0];
    if (HORS.includes(nom)) continue;
    const y = { cle: x.cle, noeud: x.noeud, nom, famille: seul ? de[FAMILLE] : '', fichier: seul ? de[FICHIER] : '', ligne: seul ? de[LIGNE] : 0, propre: x.propre / n, total: x.total / n,
      appels: p.appels ? x.appels / n : null, image: images ? x.propre / images : null, part: x.propre / tout, partTotal: x.total / tout };
    if (!mot || `${y.nom} ${y.famille} ${y.fichier}`.toLowerCase().includes(mot)) dits.push(y);
  }
  const ordre = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
  return dits.sort((a, b) => (b[tri] || 0) - (a[tri] || 0) || b.total - a.total || ordre(a.nom, b.nom) || ordre(a.fichier, b.fichier));
}

// Ce qui n'est à aucun poste : le fil pris sans qu'on sache par quoi, le repos, et ce dont on ne sait rien. Toujours montré.
export function reste(profil, p) {
  const { propre } = sommes(p), n = p.durees.length, tout = base(p);
  const de = (nom) => [nom, propre.reduce((s, v, k) => s + (k && nomDe(profil, p, k)[NOM] === nom ? v : 0), 0)];
  return [...HORS.map(de), [RIEN, propre[0]]].filter(([, v]) => v).map(([nom, v]) => ({ nom, propre: v / n, part: v / tout }));
}

function nombre(v, decimales, unite) {
  let texte = v.toLocaleString('fr-FR', { minimumFractionDigits: 0, maximumFractionDigits: decimales });
  if (v && !/[1-9]/.test(texte)) texte = `< ${(10 ** -decimales).toLocaleString('fr-FR', { maximumFractionDigits: decimales })}`;
  return `${texte}\u00a0${unite}`;
}
export function dire(v, unite) {
  if (v == null) return 'absent';
  if (unite === 'octets') return v >= 1e6 ? nombre(v / 1e6, 1, 'Mo') : nombre(v / 1000, 0, 'Ko');
  if (unite === 'échantillons') return nombre(v, 0, 'éch.');
  if (v < 1000) return nombre(v, v >= 10 ? 0 : 1, 'µs');
  return v >= 1e6 ? nombre(v / 1e6, v >= 1e7 ? 1 : 2, 's') : nombre(v / 1000, v >= 1e5 ? 0 : 1, 'ms');
}
export const part = (x) => nombre(100 * x, 1, '%');

// ── Le graphe : quels blocs, et où ────────────────────────────────────────────

const FIN = 10, BLOCS = 1200, RANGS = 60; // px : plus étroit, un bloc ne se touche pas ; au plus tant de blocs et de rangs à la fois

// Les blocs à dessiner sous le nœud `z`, large de `largeur` px : [{k, rang, x, l}], x et l en part de la largeur. `k` négatif : ce n'est pas un
// nœud (-1 : des frères trop fins pour se toucher, réunis ; -2 : ce que rien ne nomme). Un gros profil n'en dessine pas plus qu'un petit.
export function blocs(profil, p, z, largeur, vide) {
  const { propre, total, fils } = sommes(p), repos = (k) => nomDe(profil, p, k)[NOM] === REPOS, faits = [];
  const cache = z || vide ? 0 : propre[0] + somme(fils[0].filter(repos).map((k) => total[k])), entier = (z ? total[z] : Math.max(total[0], 1)) - cache || 1;
  let rang = [[z, 0]], n = 0, coupe = false;
  while (rang.length) {
    const suivant = [];
    if (n >= RANGS) { coupe = true; break; }
    for (const [parent, debut] of rang) {
      let x = debut, fins = 0, combien = 0;
      for (const k of fils[parent]) {
        if (!vide && !z && !parent && repos(k)) continue;
        const l = total[k] / entier;
        if (l * largeur < FIN || faits.length >= BLOCS) { fins += l; combien++; if (faits.length >= BLOCS) coupe = true; continue; } // les plus gros d'abord : les suivants sont tous fins
        faits.push({ k, rang: n, x, l });
        suivant.push([k, x]);
        x += l;
      }
      if (fins * largeur >= 2 && faits.length < BLOCS + 100) faits.push({ k: -1, rang: n, x, l: fins, combien, parent });
      if (!parent && !z && vide && propre[0]) faits.push({ k: -2, rang: n, x: x + fins, l: propre[0] / entier });
    }
    rang = suivant;
    n++;
  }
  return { blocs: faits, rangs: Math.max(1, n - 1), coupe, entier };
}

export function ancetres(p, k) {
  const l = [];
  for (let a = p.parents[k]; k && a >= 0; a = p.parents[a]) l.unshift(a);
  return l;
}
export const voisins = (p, k) => ({ parent: p.parents[k], enfant: sommes(p).fils[k][0], freres: k ? sommes(p).fils[p.parents[k]] : [0] });
export const mesure = (p, k) => { const { propre, total } = sommes(p), n = p.durees.length; return { propre: propre[k] / n, total: total[k] / n, part: propre[k] / base(p), partTotal: total[k] / base(p), appels: p.appels ? p.appels[k] / n : null }; };
