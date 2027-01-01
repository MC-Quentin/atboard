// L'app inventée : des billes qui tombent et se cognent, un tri dans un worker, un dessin. Elle nomme ce qui prend du temps, et le Lab dit où il
// part (docs/modules.md, « Nommer ce qui prend du temps »).
//
// Sans la sonde (en production, chez un visiteur), ces fonctions ne font rien. C'est la seule ligne à ajouter pour que l'app s'en passe.
const lab = globalThis.atboardLab ?? {debut() {}, fin() {}, suivre: (nom, f) => f(), intervalles() {}, memoire() {}, ecran() {}, geste() {}};

const N = 900, billes = new Float32Array(N * 4); // x, y, vitesse en x, vitesse en y
for (let k = 0; k < billes.length; k++) billes[k] = Math.random() * (k % 4 < 2 ? 360 : 2);
lab.memoire('billes', () => billes.byteLength, 'physique'); // lue une fois, à la fin du passage

const scene = document.getElementById('scene'), dessin = scene.getContext('2d');
const calcul = new Worker('calcul.js', {name: 'calcul'});
let ordre = null, demandee = 0;
calcul.onmessage = ({data}) => {
  ordre = data;
  // Une attente n'occupe pas le fil : elle a sa piste, et ne se mêle pas à son temps.
  lab.intervalles({piste: 'attente', noms: ['le tri du worker'], lot: [0, demandee, performance.now() - demandee]});
  demandee = 0;
};

function avancer() {
  for (let i = 0; i < billes.length; i += 4) {
    billes[i + 3] += 0.05;
    billes[i] = (billes[i] + billes[i + 2] + 360) % 360;
    billes[i + 1] += billes[i + 3];
    if (billes[i + 1] > 480) { billes[i + 1] = 480; billes[i + 3] *= -0.8; }
  }
}
function cogner() {
  for (let i = 0; i < billes.length; i += 4) for (let j = i + 4; j < billes.length; j += 4) {
    const x = billes[i] - billes[j], y = billes[i + 1] - billes[j + 1];
    if (x * x + y * y < 9) [billes[i + 2], billes[j + 2]] = [billes[j + 2], billes[i + 2]];
  }
}
function dessiner() {
  dessin.clearRect(0, 0, 360, 480);
  for (let i = 0; i < billes.length; i += 4) dessin.fillRect(billes[i], billes[i + 1], 3, 3);
}

function image() {
  lab.debut('image');
  lab.debut('physique', 'physique');
  lab.suivre('avancer', avancer, 'physique');
  lab.suivre('cogner', cogner, 'physique'); // sous « physique », puisqu'elle est ouverte
  lab.fin('physique');
  lab.suivre('dessiner', dessiner, 'rendu');
  if (!demandee) { demandee = performance.now(); calcul.postMessage(billes); }
  lab.fin('image');
  requestAnimationFrame(image);
}
requestAnimationFrame(image);

// Pour une session en direct (docs/lab.md, « Se servir de l'app ») : où l'on est, et ce qu'un geste veut dire. Dans un canvas, le navigateur ne voit
// qu'un toucher ; l'app, elle, sait ce qu'on y fait.
lab.ecran?.('les billes');
document.getElementById('secouer').addEventListener('click', () => {
  lab.geste?.('secouer');
  // Exprès trop lourd, et dans l'image même : c'est ce que la session doit montrer, avec son nom.
  lab.suivre('tout secouer', () => { for (let k = 0; k < 60; k++) { avancer(); cogner(); } }, 'physique');
});
