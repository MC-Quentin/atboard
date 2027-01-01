// Où part le temps (docs/lab.md) : ce que la sonde charge en plus pour un profil, et seulement alors. Pendant le passage, l'app et la sonde ne
// font qu'écrire des heures ; tout le calcul est ici, une fois le passage fini. L'arbre suit les mêmes règles que lab/arbre.py, et
// tests/profils.json tient les deux à la même réponse. Ce qui part au service, ce sont des noms et des nombres entiers : il refait tout.
import { dans, etablir, rendEntre, rendu, veiller } from './fil.js';

const NOEUDS = 4000, NOMS_MAX = 1500, PROFONDEUR = 120, EN_COURS = 256, OCTETS = 800_000;
const PAS = 10, ECHANTILLONS = 30_000; // ms entre deux échantillons de piles : Chromium n'en promet pas moins
const ATTENTE = 2000; // ms laissées à un worker occupé pour rendre ce qu'il a noté
const OCCUPE = '(occupé, sans nom)', REPOS = '(au repos)'; // lab/noms.py : ce que fil.js sait du fil principal, au-delà de ce que l'app nomme
const PETITS = '(petits postes)', RESERVEES = ['piles', 'memoire', 'memoire-app']; // celles que ce fichier remplit lui-même

// ── L'arbre ───────────────────────────────────────────────────────────────────────────────────

export class Arbre {
  constructor() { this.parents = [-1]; this.noms = [-1]; this.propre = [0]; this.appels = [0]; this.rang = [0]; this.index = new Map(); }
  enfant(parent, nom, petits = -2) {
    if (this.rang[parent] >= PROFONDEUR) { nom = petits; if (this.noms[parent] === nom) return parent; }
    const cle = parent * 1e6 + nom;
    let ici = this.index.get(cle);
    if (ici === undefined) {
      this.index.set(cle, ici = this.parents.length);
      this.parents.push(parent); this.noms.push(nom); this.propre.push(0); this.appels.push(0); this.rang.push(this.rang[parent] + 1);
    }
    return ici;
  }
}

// `lot` : [[nom, début, fin], …] d'un seul fil, en µs entières. Chaque instant revient à l'intervalle commencé le dernier parmi ceux qui durent
// encore : rien ne se compte deux fois, même quand deux intervalles se chevauchent sans s'emboîter.
export function desIntervalles(lot, debut = -Infinity, fin = Infinity) {
  const a = new Arbre(), pile = [];
  let ici = 0, chevauches = 0;
  const avancer = jusqua => {
    while (pile.length) {
      let k = pile.length - 1;
      for (let i = k - 1; i >= 0; i--) if (pile[i][1] < pile[k][1]) k = i; // le premier à finir ; à égalité, le plus récent
      const fini = pile[k][1];
      if (fini > jusqua) break;
      a.propre[pile.at(-1)[2]] += fini - ici;
      ici = fini;
      pile.splice(k, 1);
      if (k < pile.length) { // il finit avant ceux qu'il portait
        chevauches++;
        for (let i = k; i < pile.length; i++) pile[i][2] = a.enfant(i ? pile[i - 1][2] : 0, pile[i][0]);
      }
    }
    if (pile.length) a.propre[pile.at(-1)[2]] += jusqua - ici;
    ici = jusqua;
  };
  const vus = lot.map(([nom, d, f], k) => [Math.max(d, debut), Math.min(f, fin), k, nom, f >= d && f >= debut && d <= fin]).filter(x => x[4]).sort((x, y) => x[0] - y[0] || y[1] - x[1] || x[2] - y[2]);
  for (const [d, f, , nom] of vus) {
    avancer(d);
    const noeud = a.enfant(pile.length ? pile.at(-1)[2] : 0, nom);
    a.appels[noeud]++;
    if (pile.length >= EN_COURS) chevauches++;
    else pile.push([nom, f, noeud]);
  }
  if (pile.length) avancer(pile.reduce((m, x) => Math.max(m, x[1]), 0));
  return [a, chevauches];
}

// Les `limite` plus gros nœuds restent ; les autres se réunissent sous leur parent. Aucune microseconde ne se perd.
export function borner(a, limite, petits = -2) {
  const n = a.parents.length;
  if (n <= limite) return a;
  const poids = [...a.propre], neuf = new Arbre(), vers = [0];
  for (let k = n - 1; k > 0; k--) poids[a.parents[k]] += poids[k];
  const gardes = new Set([0, ...[...poids.keys()].sort((x, y) => poids[y] - poids[x] || x - y).slice(0, limite)]);
  neuf.rang[0] = -PROFONDEUR;
  neuf.propre[0] = a.propre[0];
  for (let k = 1; k < n; k++) {
    const parent = vers[a.parents[k]], ici = gardes.has(k) ? neuf.enfant(parent, a.noms[k]) : neuf.noms[parent] === petits ? parent : neuf.enfant(parent, petits);
    vers.push(ici);
    neuf.propre[ici] += a.propre[k];
    neuf.appels[ici] += a.appels[k];
  }
  return neuf;
}

// ── Les noms : écrits une fois, puis désignés par leur numéro ─────────────────────────────────

export class Table {
  constructor() { this.index = new Map(); this.noms = []; }
  numero(nom, famille = '', fichier = '', ligne = 0) {
    const cle = `${nom}\n${famille}\n${fichier}\n${ligne}`;
    let ici = this.index.get(cle);
    if (ici === undefined) { this.index.set(cle, ici = this.noms.length); this.noms.push([String(nom).slice(0, 200), String(famille ?? '').slice(0, 60), fichier, ligne]); }
    return ici;
  }
}

export const us = ms => Math.round(ms * 1000);

// Ce qu'ont noté `debut` et `fin` : [nom, famille, heure], ou [null, nom ou null, heure] à la fin. Un début sans fin dure jusqu'au bout du passage.
export function paires(marques, table, bout) {
  const lot = [], ouverts = [];
  for (let k = 0; k < marques.length; k += 3) {
    const nom = marques[k], quoi = marques[k + 1], t = marques[k + 2];
    if (nom !== null) { ouverts.push([table.numero(nom, quoi), nom, t]); continue; }
    let i = ouverts.length - 1;
    if (quoi !== null) while (i >= 0 && ouverts[i][1] !== quoi) i--;
    if (i < 0) continue; // une fin dont le début a eu lieu avant le passage
    for (const [n, , d] of ouverts.splice(i)) lot.push([n, us(d), us(t)]); // ceux qu'il portait et que rien n'a fermés finissent avec lui
  }
  for (const [n, , d] of ouverts) lot.push([n, us(d), us(bout)]);
  return lot;
}

// ── Pendant le passage ────────────────────────────────────────────────────────────────────────

// `veille` : celle qui regarde déjà le fil (une session, morceau après morceau).
export function ouvrir(p, veille = veiller()) {
  p.absents = {};
  p.veille = veille;
  p.ouvriers = new Map(); // ceux qui se sont annoncés, et ce qu'ils ont rendu
  if (globalThis.BroadcastChannel) {
    const passage = `${Date.now()}-${Math.random()}`, canal = new BroadcastChannel('atboard-lab');
    canal.onmessage = ({data: x}) => {
      if (x?.bonjour) canal.postMessage({passage, ouvrir: true});
      else if (x?.passage === passage && x.de) { p.ouvriers.set(x.de, x.rendu ?? null); if (x.rendu) p.rendu?.(); }
    };
    canal.postMessage({passage, ouvrir: true});
    p.canal = {canal, passage};
  }
  if (!globalThis.Profiler) p.absents.piles = 'navigateur';
  else try { p.profiler = new Profiler({sampleInterval: PAS, maxBufferSize: ECHANTILLONS}); } catch { p.absents.piles = 'en_tete'; }
}

export function abandonner(p) {
  p.veille?.arreter();
  p.canal?.canal.postMessage({passage: p.canal.passage, ouvrir: false});
  p.canal?.canal.close();
  p.profiler?.stop().catch(() => {});
}

// ── Après ─────────────────────────────────────────────────────────────────────────────────────

async function ouvriers(p) { // jusqu'à son premier `await`, sans attendre son tour : voir `recolter`
  if (!p.canal) return [];
  const {canal, passage} = p.canal;
  canal.postMessage({passage, fermer: true});
  await new Promise(f => {
    const fini = () => { if ([...p.ouvriers.values()].every(Boolean)) f(); };
    p.rendu = fini;
    setTimeout(f, ATTENTE);
    fini();
  });
  canal.close();
  return [...p.ouvriers.values()];
}

export function desPiles(trace, table, debut, fin) {
  const a = new Arbre(), noeuds = [], chemins = trace.resources.map(r => { try { return new URL(r).pathname; } catch { return ''; } });
  trace.stacks.forEach(({frameId, parentId}, k) => { // un parent vient avant ses enfants
    const {name, resourceId, line} = trace.frames[frameId];
    noeuds[k] = a.enfant(parentId === undefined ? 0 : noeuds[parentId] ?? 0, table.numero(name || '(anonyme)', '', chemins[resourceId] ?? '', line ?? 0));
  });
  trace.samples.forEach(({stackId, timestamp}, k) => { // sans pile : au repos, ou dans le navigateur lui-même. Cela reste « non attribué »
    const d = Math.max(timestamp, debut), f = Math.min(trace.samples[k + 1]?.timestamp ?? fin, fin);
    if (stackId !== undefined && f > d) a.propre[noeuds[stackId]] += us(f - d);
  });
  return a;
}

async function memoire(table, absents) {
  const a = new Arbre(), poser = (nom, octets) => { a.propre[a.enfant(0, table.numero(nom))] += Math.round(octets); };
  if (globalThis.crossOriginIsolated && performance.measureUserAgentSpecificMemory) {
    const dit = await Promise.race([performance.measureUserAgentSpecificMemory(), new Promise(f => { setTimeout(f, ATTENTE); })]).catch(() => null);
    if (dit) { for (const {bytes, types} of dit.breakdown) if (bytes) poser([...types].sort().join(', ') || 'Autre', bytes); return a; }
  }
  if (performance.memory) { poser('JavaScript, et ce qu\'il retient', performance.memory.usedJSHeapSize); return a; }
  absents.memoire = 'navigateur';
  return null;
}

export function declaree(memoires, table) {
  const a = new Arbre();
  for (const [nom, {octets, famille}] of memoires) {
    let vu = octets;
    try { if (typeof octets === 'function') vu = octets(); } catch { continue; }
    if (!Number.isFinite(vu) || vu < 0) continue;
    a.propre[nom.split('/').filter(Boolean).slice(0, 8).reduce((ici, x) => a.enfant(ici, table.numero(x, famille)), 0)] += Math.round(vu);
  }
  return a.parents.length > 1 ? a : null;
}

// Ce que coûte de noter : mesuré ici, sur cet appareil, avec les mêmes gestes que pendant le passage.
let unitaire = 0;
export function calibrer(noter) {
  if (unitaire) return unitaire;
  const debut = performance.now();
  noter(2000);
  return unitaire = (performance.now() - debut) / 2000;
}

// Ce qui doit se lire à l'instant où le passage finit : le fil, et ce que l'app attend encore.
function finir(p) {
  if (p.notes) return;
  p.notes = p.veille?.prendre(p.fin) ?? {taches: [], battements: []};
  p.attendues = [...p.attentes ?? []].map(x => ({...x}));
}

// Ce que d'autres ont à rendre d'un passage fini : les piles, et ce qu'ont noté les workers. Ils l'apprennent avant le premier `await` : un autre
// passage peut s'ouvrir aussitôt.
export async function recolter(p) {
  finir(p);
  const rendus = ouvriers(p), trace = await p.profiler?.stop().catch(() => null);
  return { trace, rendus: await rendus };
}

// Tout ce qui s'est noté pendant ce passage, par piste : [nom, début, fin, arrivée], en µs. `brut` : ce qu'a rendu `recolter`, s'il en a eu le temps.
// `prouves` : [[début, fin]], en ms, de ce que le navigateur montre de lui-même sur le fil principal (ses tâches longues).
export function ranger(p, brut = {}, prouves = []) {
  finir(p);
  const {depuis, fin} = p, table = new Table(), petits = table.numero(PETITS), lots = new Map();
  const ajouter = (piste, l) => { const deja = lots.get(piste); if (deja) for (const x of l) deja.push(x); else lots.set(piste, [...l]); };
  let muets = 0, coupees = p.perdues;

  const mesures = (l, piste, decalage) => { for (const [nom, d, f, ou] of l) ajouter(ou || piste, [[table.numero(nom), us(d + decalage), us(f + decalage)]]); };
  const recus = (l, decalage) => {
    for (const {piste, noms, familles, origine, lot, quand} of l) {
      if (RESERVEES.includes(piste)) { coupees++; continue; }
      const horloge = aHeure(piste), plus = horloge ? (origine ? origine - performance.timeOrigin : decalage) : 0, arrivee = us((quand ?? depuis) + decalage), dits = [];
      const numeros = noms.map((n, k) => table.numero(n, familles[k]));
      let libre = lots.get(piste)?.libre ?? 0;
      for (let k = 0; k + 2 < lot.length; k += 3) {
        const nom = numeros[lot[k]], duree = lot[k + 2];
        if (nom === undefined || !(duree >= 0) || !Number.isFinite(duree)) { coupees++; continue; }
        if (lot[k + 1] >= 0) dits.push([nom, us(lot[k + 1] + plus), us(lot[k + 1] + plus) + us(duree)]);
        else if (!horloge) { dits.push([nom, -libre - us(duree) - 1, -libre - 1, arrivee]); libre += us(duree); } // une durée sans heure : à la suite des autres, avant toute heure
        else coupees++;
      }
      ajouter(piste, dits);
      lots.get(piste).libre = libre;
    }
  };

  ajouter('fil', paires(p.marques, table, p.coupe ?? fin));
  mesures((p.entrees.measure ?? []).map(e => [e.name, e.startTime, e.startTime + e.duration, typeof e.detail?.piste === 'string' ? e.detail.piste : '']), 'fil', 0);
  recus(p.lots, 0);
  for (const {nom, famille, debut} of p.attendues) ajouter('attente', [[table.numero(nom, famille), us(Math.max(debut, depuis)), us(fin)]]);
  const pris = new Set(), memoires = new Map();
  for (const x of brut.rendus ?? []) {
    if (!x) { muets++; continue; }
    let nom = `worker:${String(x.nom || 'worker').slice(0, 30)}`;
    for (let n = 2, seul = nom; pris.has(nom) || lots.has(nom); n++) nom = `${seul} ${n}`;
    pris.add(nom);
    const decalage = x.origine - performance.timeOrigin;
    ajouter(nom, paires(x.marques, table, x.coupe ?? fin - decalage).map(([n, d, f]) => [n, d + us(decalage), f + us(decalage)]));
    mesures(x.mesures, nom, decalage);
    recus(x.lots.map(l => l.piste === 'fil' ? {...l, piste: nom} : l), decalage);
    for (const [poste, octets, famille] of x.memoires ?? []) memoires.set(`Worker ${nom.slice(7)}/${poste}`, {octets, famille});
    coupees += x.perdues;
  }
  // Nommé, mais le fil a rendu la main au milieu : c'était une attente, pas un calcul.
  const heures = rendu(p.notes), [calculs, attentes] = [[], []];
  for (const x of lots.get('fil')) (rendEntre(heures, x[1], x[2]) ? attentes : calculs).push(x);
  lots.set('fil', calculs);
  if (attentes.length) ajouter('attente', attentes);
  const occupation = etablir(p.notes, [...calculs.map(([, d, f]) => [d, f]), ...prouves.map(([d, f]) => [us(d), us(f)])]);
  if (occupation.brides) (p.absents ??= {}).battement = 'bride';
  return {table, petits, lots, trace: brut.trace, muets, coupees, occupation, memoires};
}

const aHeure = id => id === 'fil' || id.startsWith('worker:'); // un fil : ses intervalles ont une heure, et se coupent au bord

// [[[piste, arbre], …], chevauchements] de ce qui s'est passé de `depuis` à `fin`. `moment` : une partie seulement du passage.
export function arbresDe({table, lots, trace, occupation}, depuis, fin, moment = false) {
  const arbres = [], debut = us(depuis), bout = us(fin);
  let chevauches = 0;
  for (const [id, lot] of lots) {
    const horloge = aHeure(id), ici = horloge || !moment ? lot
      : lot.flatMap(([nom, d, f, arrivee]) => d < 0 ? (arrivee >= debut && arrivee < bout ? [[nom, d, f]] : []) : f > debut && d < bout ? [[nom, Math.max(d, debut), Math.min(f, bout)]] : []);
    const [a, n] = horloge ? desIntervalles(ici, debut, bout) : desIntervalles(ici);
    if (horloge) chevauches += n;
    if (id === 'fil') { // ce qu'aucun des deux ne dit reste à la racine : inconnu
      const nomme = a.propre.reduce((x, y) => x + y, 0);
      for (const [nom, v] of [[OCCUPE, dans(occupation.pris, debut, bout) - nomme], [REPOS, dans(occupation.libre, debut, bout)]]) if (v > 0) a.propre[a.enfant(0, table.numero(nom))] += v;
    }
    if (a.parents.length > 1) arbres.push([id, a]);
  }
  if (trace) arbres.push(['piles', desPiles(trace, table, depuis, fin)]);
  return [arbres, chevauches];
}

// Ces arbres tels qu'ils partent : {noms, pistes: [{id, arbre: [parent, nom, propre, appels, …]}]}, `limite` nœuds en tout.
export function plier({table, petits}, arbres, limite) {
  const numeros = new Map([[petits, 0]]), noms = [table.noms[petits]], pistes = arbres.map(([id, a]) => {
    const b = borner(a, Math.max(20, Math.floor(limite / arbres.length)), petits), plat = [];
    for (let k = 1; k < b.parents.length; k++) {
      let n = b.noms[k] < 0 ? petits : b.noms[k];
      if (!numeros.has(n)) { if (noms.length < NOMS_MAX) { numeros.set(n, noms.length); noms.push(table.noms[n]); } else n = petits; }
      plat.push(b.parents[k], numeros.get(n), b.propre[k], b.appels[k]);
    }
    return {id, arbre: plat};
  });
  return {noms, pistes};
}

// Ce que le passage a donné : {duree, images, cout, noms, pistes, absents, chevauches, perdues, muets}.
export async function fermer(p, {memoires, noter, passages = 1}) {
  const {depuis, fin} = p, absents = p.absents ?? {}, r = ranger(p, await recolter(p));
  const [arbres, chevauches] = arbresDe(r, depuis, fin), vue = await memoire(r.table, absents), dite = declaree(new Map([...memoires, ...r.memoires]), r.table);
  if (vue) arbres.push(['memoire', vue]);
  if (dite) arbres.push(['memoire-app', dite]);
  p.veille?.arreter();
  const cout = calibrer(noter) * p.marques.length / 3 + (p.veille?.cout() ?? 0);
  for (let limite = NOEUDS; ; limite >>= 1) {
    const dit = {duree: us(fin) - us(depuis), images: p.images, cout: 100 * cout / (fin - depuis), ...plier(r, arbres, limite), absents, chevauches, perdues: r.coupees, muets: r.muets};
    if (limite < 100 || JSON.stringify(dit).length < OCTETS / passages) return dit;
  }
}
