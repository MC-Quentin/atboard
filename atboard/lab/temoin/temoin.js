// La page témoin du profileur : un travail aux réponses connues (les mêmes que dans atboard/lab/temoin.py). Chaque partie est aussi un intervalle nommé
// (`performance.measure`) : la trace porte ainsi, à côté des échantillons, le début et la fin que la page a chronométrés.
'use strict';

const APPELS = 2_000_000; // de `petite`
const perdre = (ms) => { const fin = performance.now() + ms; let n = 0; while (performance.now() < fin) n++; return n; };

// `feuille` a deux appelants : 300 ms demandées par `milieu`, 100 par `voisine`. L'arbre inversé doit les séparer.
function feuille(ms) { return perdre(ms); }
function milieu() { return perdre(100) + feuille(300); }
function racine() { return perdre(50) + milieu(); }
function voisine() { return feuille(100); }

// Bien plus courte que le pas du profileur, appelée deux millions de fois.
function petite(x) { return Math.sqrt(x * 1.0001 + 1); }
function boucle() { let x = 1; for (let k = 0; k < APPELS; k++) x = petite(x) + 1; return x; }

// Un module WebAssembly écrit à la main : `tourner(n)` compte de n à 0. Sa section « name » donne son nom au profileur.
const WASM = new Uint8Array([
  0, 97, 115, 109, 1, 0, 0, 0, 1, 6, 1, 96, 1, 127, 1, 127, 3, 2, 1, 0, 7, 11, 1, 7, 116, 111, 117, 114, 110, 101, 114, 0, 0,
  10, 18, 1, 16, 0, 3, 64, 32, 0, 65, 1, 107, 34, 0, 13, 0, 11, 32, 0, 11,
  0, 17, 4, 110, 97, 109, 101, 1, 10, 1, 0, 7, 116, 111, 117, 114, 110, 101, 114]);
function dansWasm(tourner) { return tourner(400_000_000); }

const nommer = async (nom, faire) => {
  const debut = performance.now();
  await faire();
  const fin = performance.now();
  if (performance.measure) performance.measure(`temoin:${nom}`, { start: debut, end: fin });
  return fin - debut;
};
const attendre = (ms) => new Promise((f) => setTimeout(f, ms));

// Un calcul lourd par pixel, puis la lecture d'un pixel : la page attend la carte. Aucune durée connue d'avance, seule sa présence se vérifie.
function carte(toile) {
  const g = toile.getContext('webgl');
  if (!g) return false;
  const source = (sorte, texte) => { const s = g.createShader(sorte); g.shaderSource(s, texte); g.compileShader(s); return s; }, p = g.createProgram();
  g.attachShader(p, source(g.VERTEX_SHADER, 'attribute vec2 p; void main() { gl_Position = vec4(p, 0., 1.); }'));
  g.attachShader(p, source(g.FRAGMENT_SHADER, 'precision highp float; void main() { float x = gl_FragCoord.x; for (int i = 0; i < 2000; i++) x = sin(x) + cos(x * 1.1); gl_FragColor = vec4(x, .5, .5, 1.); }'));
  g.linkProgram(p);
  g.useProgram(p);
  g.bindBuffer(g.ARRAY_BUFFER, g.createBuffer());
  g.bufferData(g.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), g.STATIC_DRAW);
  g.enableVertexAttribArray(0);
  g.bindAttribLocation(p, 0, 'p');
  g.vertexAttribPointer(0, 2, g.FLOAT, false, 0, 0);
  for (let k = 0; k < 10; k++) g.drawArrays(g.TRIANGLES, 0, 3);
  g.readPixels(0, 0, 1, 1, g.RGBA, g.UNSIGNED_BYTE, new Uint8Array(4));
  return true;
}

// Les mêmes étapes dans la page et sous Node (tests/temoin_node.cjs). `worker()` : lance celui de la page et rend la promesse de sa fin ; `reseau()` :
// une requête à laquelle le serveur répond après 300 ms.
async function derouler({ worker, reseau, toile }) {
  const mesures = {}, { instance } = await WebAssembly.instantiate(WASM), { tourner } = instance.exports;
  const autre = worker(); // en même temps que `racine` : les deux fils doivent se recouvrir
  mesures.racine = await nommer('racine', racine);
  mesures.worker = await autre;
  await attendre(50);
  mesures.voisine = await nommer('voisine', voisine);
  mesures.reseau = await nommer('reseau', reseau);
  mesures.boucle = await nommer('boucle', boucle);
  await attendre(50);
  mesures.wasm = await nommer('wasm', () => dansWasm(tourner));
  await attendre(50);
  if (toile) mesures.carte = await nommer('carte', () => carte(toile));
  return mesures;
}

if (typeof document !== 'undefined') {
  const DITS = { racine: ['racine → milieu → feuille', '450 ms'], worker: ['le worker, en même temps', '500 ms'], voisine: ['voisine → feuille', '100 ms'], reseau: ['une requête que le serveur retient', '300 ms'],
    boucle: [`petite, ${APPELS.toLocaleString('fr-FR')} appels`, 'inconnu'], wasm: ['WebAssembly', 'inconnu'], carte: ['carte graphique', 'inconnu'] };
  const worker = () => new Promise((fini) => { const w = new Worker('ouvrier.js'); w.onmessage = ({ data }) => { w.terminate(); fini(data); }; });
  const reseau = () => fetch(`attente?${Math.random()}`, { cache: 'no-store' }).then((r) => r.text());
  const bouton = document.getElementById('lancer');
  bouton.onclick = async () => {
    bouton.disabled = true;
    bouton.textContent = 'En cours…';
    const mesures = await derouler({ worker, reseau, toile: document.getElementById('toile') });
    document.getElementById('reponses').innerHTML = Object.entries(DITS).map(([cle, [dit, voulu]]) => `<tr><td>${dit}</td><td>${voulu}</td><td>${mesures[cle] === undefined ? 'absent' : `${mesures[cle].toFixed(1)} ms`}</td></tr>`).join('');
    bouton.id = 'fini'; // ce qu'attend un navigateur piloté
    bouton.textContent = 'Fini : arrête l\'enregistrement';
  };
}
