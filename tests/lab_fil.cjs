// Occupé, libre, inconnu (atboard/lab/fil.js) : des cas dont la réponse est connue d'avance, sur la vraie boucle d'événements de Node, puis dans une
// session entière. node --experimental-vm-modules tests/lab_fil.cjs   (lancé par tests/test_lab_fil.py)
//
// Les marges, écrites ici parce qu'elles sont le contrat : MARGE ms sur un calcul (le battement est de 8 ms, sa tolérance de 4), et 10 % du temps
// écoulé sur ce qui reste inconnu. Chaque calcul se compare à ce qu'il a VRAIMENT duré. Une machine partagée vole parfois le fil, et le Lab le dit
// « occupé » à raison : un cas a donc ESSAIS essais pour tomber juste. Une méthode fausse les raterait tous.
const assert = require('node:assert/strict');
const path = require('node:path');
const {Worker} = require('node:worker_threads');
const {dormir, onglet} = require('./lab_onglet.cjs');
const LAB = path.join(__dirname, '../atboard/lab'), MARGE = 13, OCCUPE = '(occupé, sans nom)', REPOS = '(au repos)', ESSAIS = 5;
const calculer = ms => { const debut = performance.now(); while (performance.now() - debut < ms); return performance.now() - debut; };
const proche = (vu, vrai, marge, quoi) => assert.ok(Math.abs(vu - vrai) <= marge, `${quoi} : ${vu.toFixed(1)} ms au lieu de ${vrai.toFixed(1)}, à ${marge} ms près`);

// Un passage de profil pendant `faire`. Rend {duree, fil: {nom: ms}, inconnu, pistes}.
async function passage(faire) {
  const {fermer, ouvrir} = await import(path.join(LAB, 'profileur.js')), attentes = new Set();
  const p = {marques: [], lots: [], recus: 0, perdues: 0, images: 0, entrees: {}, attentes, depuis: performance.now()};
  const nommer = (nom, f) => { p.marques.push(nom, '', performance.now()); const dit = f(); p.marques.push(null, nom, performance.now()); return dit; };
  ouvrir(p);
  await faire({nommer, p, attentes});
  p.fin = performance.now();
  const dit = await fermer(p, {memoires: new Map(), noter() {}}), pistes = {};
  for (const {id, arbre} of dit.pistes) { pistes[id] = {}; for (let k = 0; k < arbre.length; k += 4) pistes[id][dit.noms[arbre[k + 1]][0]] = (pistes[id][dit.noms[arbre[k + 1]][0]] ?? 0) + arbre[k + 2] / 1000; }
  const fil = pistes.fil ?? {}, somme = Object.values(fil).reduce((x, y) => x + y, 0), duree = dit.duree / 1000;
  assert.ok(somme <= duree + 0.01, `rien ne se compte deux fois : ${somme} pour ${duree}`);
  return {duree, fil, inconnu: duree - somme, pistes, absents: dit.absents, cout: dit.cout};
}

const CAS = {
  async 'un calcul de 40 ms nommé'() {
    let vrai = 0;
    const {fil, duree, inconnu} = await passage(async ({nommer}) => { await dormir(150); vrai = nommer('trier', () => calculer(40)); await dormir(150); });
    proche(fil.trier, vrai, 2, 'nommé');
    assert.ok((fil[OCCUPE] ?? 0) <= MARGE, `rien d'autre ne l'occupait : ${fil[OCCUPE]}`);
    assert.ok(fil[REPOS] >= duree - vrai - MARGE - 0.1 * duree && inconnu <= 0.1 * duree + MARGE, JSON.stringify({fil, duree, inconnu}));
  },
  async 'le même, que rien ne nomme'() {
    let vrai = 0;
    const {fil, duree, inconnu} = await passage(async () => { await dormir(150); vrai = calculer(40); await dormir(150); });
    proche(fil[OCCUPE], vrai, MARGE, 'occupé sans nom');
    assert.ok(inconnu <= 0.1 * duree + MARGE, `${inconnu} inconnues sur ${duree}`);
  },
  async 'le même, dans une image : la tâche se connaît dès son début'() {
    let vrai = 0;
    const {fil} = await passage(async ({p}) => { await dormir(100); p.veille.entrer(); vrai = calculer(40); await dormir(100); });
    proche(fil[OCCUPE], vrai, 6, 'occupé sans nom');
  },
  async 'une attente n’occupe pas le fil, même nommée comme un calcul, même jamais finie'() {
    const {fil, pistes, duree} = await passage(async ({p, attentes}) => {
      p.marques.push('réseau', '', performance.now());
      await dormir(200);
      p.marques.push(null, 'réseau', performance.now());
      attentes.add({nom: 'sans fin', famille: '', debut: performance.now()});
      await dormir(150);
    });
    assert.equal(fil['réseau'], undefined);
    proche(pistes.attente['réseau'], 200, 30, 'attente');
    proche(pistes.attente['sans fin'], duree - pistes.attente['réseau'], 5, 'jamais finie, elle compte jusqu’au bout');
    assert.ok(fil[REPOS] > 0.8 * duree, JSON.stringify(fil));
  },
  async 'un worker chargé : sa piste à lui, et le fil principal libre'() {
    const worker = new Worker(`globalThis.name = 'calcul'; require(${JSON.stringify(path.join(LAB, 'ouvrier.js'))});
      const calculer = ms => { const d = performance.now(); while (performance.now() - d < ms); };
      atboardLab.memoire('grille', 3_000_000); let dite = false;
      setInterval(() => { if (atboardLab.profil && !dite) { dite = true; atboardLab.attente('une réponse'); } atboardLab.suivre('simuler', () => calculer(16)); }, 20);
      require('node:worker_threads').parentPort.postMessage('pret');`, {eval: true});
    await new Promise(f => { worker.once('message', f); });
    try {
      const {fil, pistes, duree} = await passage(() => dormir(500));
      assert.ok(pistes['worker:calcul'].simuler > 0.5 * duree, JSON.stringify(pistes));
      assert.ok(fil[REPOS] > 0.75 * duree, JSON.stringify(fil));
      assert.equal(fil.simuler, undefined);
      assert.ok(pistes.attente['une réponse'] > 0.7 * duree);
      assert.equal(pistes['memoire-app'].grille * 1000, 3_000_000);
    } finally { await worker.terminate(); }
  },
  async 'un message qui traîne ne fait pas un calcul'() {
    const {etablir} = await import(path.join(LAB, 'fil.js'));
    assert.deepEqual(etablir({taches: [100, 200], battements: [95, 110, 110, 118, 118, 126]}, []).pris, [100_000, 110_000]);
  },
  async 'un appareil qui bride ses minuteurs : rien n’est dit libre'() {
    const {etablir} = await import(path.join(LAB, 'fil.js')), battements = Array.from({length: 60}, (_, k) => [30 * k, 30 * k + 30]).flat();
    assert.deepEqual(etablir({taches: [], battements}, [[5000, 9000]]), {pris: [5000, 9000], libre: [], brides: true});
  },
  async 'veiller ne coûte presque rien'() {
    const avant = process.cpuUsage();
    const {cout, duree} = await passage(() => dormir(1000)), {user, system} = process.cpuUsage(avant);
    assert.ok(cout < 1, `${cout} %`);
    assert.ok((user + system) / 1000 < 0.08 * duree, `${(user + system) / 1000} ms de processeur en ${duree} ms, tout Node compris`);
    return {cout_dit: +cout.toFixed(3), processeur: +((user + system) / 10 / duree).toFixed(2)};
  },
  async 'dans une session : une baisse régulière, le fil libre ; puis la même avec un fil chargé'() {
    const mission = {id: 's1', cible: "L'app", scenario: 'session', titre: '', consigne: '', protocole: {chauffe: 0, duree: 0, passages: 1}, session: {consignes: [], accord: true}};
    const o = onglet({mission, direct: c => (c.raison ? {finir: true, voir: 'https://dev.example.org/'} : {finir: false})});
    while (!/enregistre/.test(o.bandeau())) await dormir(5);
    o.cadence = 40; // 25 images par seconde, sans que rien n'occupe le fil
    await dormir(3000);
    let tourne = true;
    const image = () => { o.lab.suivre('dessiner', () => calculer(36)); if (tourne) o.contexte.requestAnimationFrame(image); };
    o.cadence = 2;
    image();
    await dormir(3000);
    tourne = false;
    o.toucher('Terminer');
    while (!o.recus('direct').some(c => c.raison)) await dormir(20);
    const secondes = [];
    for (const m of o.recus('direct').flatMap(c => c.moments)) for (let k = 0; k < m.trame.length; k += 5) secondes.push(m.trame.slice(k, k + 5));
    const [calme, charge] = [secondes[1], secondes[4]];
    assert.ok(calme[0] >= 18 && calme[0] <= 26 && calme[4] > 800 && calme[3] < 150, `libre : ${JSON.stringify(secondes)}`);
    assert.ok(charge[0] <= 30 && charge[3] > 800 && charge[4] < 200, `chargé : ${JSON.stringify(secondes)}`);
    assert.ok(calme[2] > 300 && charge[2] > 300); // le même retard : c'est le fil qui les distingue
  },
};

(async () => { // l'un après l'autre : ils se chronomètrent
  const dits = {};
  let rate = false;
  await passage(() => dormir(200)); // Node charge ses canaux au premier : cent millisecondes de fil pris, qui ne sont pas aux cas
  for (const [nom, cas] of Object.entries(CAS)) {
    for (let essai = 1; !dits[nom] && !rate; essai++) try { dits[nom] = await cas() ?? `juste à l'essai ${essai}`; } catch (e) { if (essai === ESSAIS) { rate = true; console.error(`✗ ${nom}\n${e.stack}`); } }
  }
  console.log(JSON.stringify(dits));
  process.exit(rate ? 1 : 0);
})();
