// Le worker des billes : il les trie par hauteur. Il a son `atboardLab` à lui, chargé en développement seulement.
try { importScripts('/__vue/lab/ouvrier.js'); } catch { /* servi sans Atboard : il s'en passe */ }
const lab = globalThis.atboardLab ?? {debut() {}, fin() {}, suivre: (nom, f) => f(), intervalles() {}};

// Des intervalles par lot, comme les rend un programme en WebAssembly : il écrit [rang du nom, début, durée] dans sa mémoire, à la suite, et
// l'envoie en une fois. Ici, la mémoire est un simple tableau ; là-bas, ce serait `new Float64Array(memory.buffer, adresse, 3 * combien)`.
const NOMS = ['fusionner'], lot = new Float64Array(3 * 4096);
let combien = 0;

function fusionner(a, b) {
  const debut = performance.now(), l = [];
  while (a.length && b.length) l.push((a[0][1] < b[0][1] ? a : b).shift());
  if (lab.profil && combien < 4096) lot.set([0, debut, performance.now() - debut], 3 * combien++);
  return l.concat(a, b);
}
const trier = (l) => (l.length < 2 ? l : fusionner(trier(l.slice(0, l.length >> 1)), trier(l.slice(l.length >> 1))));

globalThis.onmessage = ({data: billes}) => {
  const paires = Array.from({length: billes.length / 4}, (_, k) => [k, billes[4 * k + 1]]);
  const ordre = lab.suivre('trier', () => trier(paires), 'calcul').map(([k]) => k);
  if (combien) lab.intervalles({noms: NOMS, familles: ['calcul'], lot: lot.subarray(0, 3 * combien)});
  combien = 0;
  postMessage(ordre);
};
