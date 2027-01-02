// Le profil d'une page (atboard/lab/profileur.js, ouvrier.js) dans un navigateur de papier : l'arbre, la sonde qui note, un vrai worker de Node.
// node --experimental-vm-modules tests/lab_profileur.cjs   (lancé par tests/test_profils_page.py). Écrit ce que la page aurait envoyé.
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const vm = require('node:vm');
const {Worker} = require('node:worker_threads');
const {MISSION, dormir, jouer, lance, onglet} = require('./lab_onglet.cjs');
const PROFILEUR = path.join(__dirname, '../atboard/lab/profileur.js'), CAS_CONNUS = require('./profils.json');
const PROFIL = {...MISSION, profil: true, scenario: 'usage', sans_gestes: false, protocole: {chauffe: 0, duree: 0.4, passages: 2}};
const occuper = ms => { const fin = performance.now() + ms; while (performance.now() < fin); };
const somme = a => a.propre.reduce((x, y) => x + y, 0);
let envoye = null, tour = Promise.resolve();
// L'un après l'autre : un worker ne note que pour un passage à la fois, et ici tous les onglets sont de la même origine.
const chacunSonTour = cas => () => { const suivant = tour.then(cas); tour = suivant.catch(() => {}); return suivant; };

// {« a/b »: [propre, appels]} d'un arbre, ou de l'arbre à plat d'un envoi.
function chemins(a, nommer) {
  const vus = [''], dits = {};
  for (let k = 1; k < a.parents.length; k++) { vus[k] = `${vus[a.parents[k]]}/${nommer(a.noms[k])}`.replace(/^\//, ''); dits[vus[k]] = [a.propre[k], a.appels[k]]; }
  return dits;
}
function recu(passage, id) {
  const p = passage.pistes.find(x => x.id === id);
  assert.ok(p, `pas de piste « ${id} » : ${passage.pistes.map(x => x.id)}`);
  const a = {parents: [-1], noms: [-1], propre: [0], appels: [0]};
  for (let k = 0; k < p.arbre.length; k += 4) ['parents', 'noms', 'propre', 'appels'].forEach((c, i) => a[c].push(p.arbre[k + i]));
  return chemins(a, n => passage.noms[n][0]);
}

// L'app : une image de 10 ms environ, avec tout ce que le contrat permet.
function image(lab) {
  lab.debut('image', 'boucle');
  lab.suivre('physique', () => { occuper(2); lab.suivre('contacts', () => occuper(2), 'moteur'); }, 'moteur');
  lab.debut('dessin', 'rendu'); occuper(3); lab.fin('dessin');
  lab.fin('image');
}

const CAS = {
  'un worker de l’app écrit ses marqueurs quand la page le lui dit, même né après'() {
    return chacunSonTour(async () => {
      const o = onglet(), naitre = async () => {
        const w = new Worker(`
          const {performance, PerformanceObserver} = require('node:perf_hooks'), {parentPort} = require('node:worker_threads');
          require(${JSON.stringify(path.join(__dirname, '../atboard/lab/ouvrier.js'))});
          new PerformanceObserver(l => { for (const e of l.getEntries()) parentPort.postMessage(e.name); }).observe({type: 'measure'});
          setInterval(() => { atboardLab.suivre('trier', () => 0); atboardLab.intervalles({noms: ['wasm'], lot: [0, performance.now(), 1]}); }, 10);`, {eval: true});
        w.vus = new Set();
        w.on('message', nom => w.vus.add(nom));
        await new Promise(f => { w.once('online', f); });
        return w;
      };
      const avant = await naitre();
      await dormir(150);
      assert.deepEqual([...avant.vus], []);
      o.lab.marquer();
      const apres = await naitre();
      try {
        for (let k = 0; k < 200 && (avant.vus.size < 2 || apres.vus.size < 2); k++) await dormir(20);
        assert.deepEqual([[...avant.vus].sort(), [...apres.vus].sort()], [['trier', 'wasm'], ['trier', 'wasm']]);
        o.lab.marquer(false);
        await dormir(100);
        avant.vus.clear();
        await dormir(100);
        assert.deepEqual([...avant.vus], []);
      } finally { await Promise.all([avant.terminate(), apres.terminate()]); }
    })();
  },
  async 'les mêmes arbres que le service, sur des réponses connues'() {
    const {desIntervalles} = await import(PROFILEUR);
    for (const cas of CAS_CONNUS.intervalles) {
      const noms = [...new Set(cas.lot.map(x => x[0]))], [a, chevauches] = desIntervalles(cas.lot.map(([n, d, f]) => [noms.indexOf(n), d, f]), cas.debut, cas.fin), dits = chemins(a, n => noms[n]);
      assert.deepEqual(Object.fromEntries(Object.entries(dits).map(([c, x]) => [c, x[0]])), cas.propre, cas.cas);
      assert.deepEqual(Object.fromEntries(Object.entries(dits).map(([c, x]) => [c, x[1]])), cas.appels, cas.cas);
      assert.equal(chevauches, cas.chevauches, cas.cas);
    }
  },
  async 'rien ne se perd en bornant, et 200 000 intervalles passent vite'() {
    const {borner, desIntervalles} = await import(PROFILEUR), lot = [];
    for (let k = 0; k < 200_000; k++) { const d = k * 50; lot.push([k % 900, d, d + 40], [900 + k % 77, d + 5, d + 20]); k++; }
    const debut = performance.now(), [a] = desIntervalles(lot), avant = somme(a);
    for (const limite of [20, 500, 4000]) {
      const b = borner(a, limite, 5000);
      assert.equal(somme(b), avant);
      assert.ok(b.parents.length <= 2 * limite + 2);
      assert.ok(b.parents.every((p, k) => p < k));
    }
    assert.ok(performance.now() - debut < 5000);
  },
  async 'hors d’un profil, nommer ne garde rien et ne casse rien'() {
    const o = onglet();
    await dormir(20);
    assert.equal(o.lab.profil, false);
    o.lab.debut('a'); o.lab.fin('a'); o.lab.fin();
    o.lab.intervalles({noms: ['x'], lot: [0, 1, 2]});
    assert.equal(o.lab.suivre('a', () => 7), 7);
    assert.throws(() => o.lab.suivre('a', () => { throw new Error('la sienne'); }), /la sienne/);
    assert.equal(o.envois.length, 1);
  },
  async 'une mesure ordinaire ne profile pas'() {
    const o = await lance({mission: MISSION});
    await o.jusque('etape');
    assert.equal(o.lab.profil, false);
    await o.jusque('releve');
    assert.equal(o.recus('profil').length, 0);
  },
  'une app qui nomme : son fil, son worker, sa carte graphique, sa mémoire': chacunSonTour(async () => {
    const worker = new Worker(`
      const {performance} = require('node:perf_hooks');
      globalThis.name = 'calcul';
      require(${JSON.stringify(path.join(__dirname, '../atboard/lab/ouvrier.js'))});
      const occuper = ms => { const fin = performance.now() + ms; while (performance.now() < fin); };
      setInterval(() => atboardLab.suivre('trier', () => occuper(4), 'calcul'), 15);
      require('node:worker_threads').parentPort.postMessage('pret');`, {eval: true});
    await new Promise(f => { worker.once('message', f); });
    try {
      const o = await lance({mission: PROFIL});
      o.lab.memoire('textures/ciel', 4_000_000, 'rendu');
      o.lab.memoire('textures/sol', () => 1_000_000, 'rendu');
      o.lab.memoire('cassée', () => { throw new Error('non'); });
      o.lab.memoire('retirée', 5); o.lab.memoire('retirée', null);
      const boucle = setInterval(() => {
        if (!o.lab.profil) return;
        image(o.lab);
        o.contexte.requestAnimationFrame(() => {});
        const t = performance.now();
        o.lab.intervalles({noms: ['trier en wasm'], familles: ['moteur'], lot: new Float64Array([0, t - 1, 1])}); // du même fil, par lot
        o.lab.intervalles({piste: 'gpu', noms: ['ombres', 'scène'], familles: ['rendu'], lot: [0, -1, 1.5, 1, -1, 2.5]}); // des durées, sans heure
        o.lab.intervalles({piste: 'attente', noms: ['réseau'], lot: [0, t - 30, 30]});
        o.lab.intervalles({piste: 'piles', noms: ['x'], lot: [0, 1, 1]}); // une piste que l'app n'a pas à remplir
      }, 25);
      const r = await o.jusque('profil', 15_000);
      clearInterval(boucle);
      assert.equal(o.recus('releve').length, 0);
      assert.equal(r.passages.length, 2);
      envoye = r;
      for (const p of r.passages) {
        const fil = recu(p, 'fil'), [propre, appels] = fil['image/physique/contacts'];
        assert.ok(appels >= 3, JSON.stringify(fil));
        assert.ok(propre / appels > 1950, `${propre} pour ${appels}`); // deux millisecondes d'occupation au moins ; plus, si la machine est prise
        assert.equal(fil['image/dessin'][1], appels);
        assert.ok(fil['image'][0] < fil['image/dessin'][0]); // l'image ne garde pour elle que ce que ses parties ne prennent pas
        assert.ok(Object.keys(fil).some(x => x.endsWith('trier en wasm')));
        assert.ok(Object.values(fil).reduce((x, y) => x + y[0], 0) <= p.duree);
        const [gpu, n] = recu(p, 'gpu')['ombres'];
        assert.equal(gpu, 1500 * n); // bout à bout, sans se recouvrir
        assert.ok(Object.values(recu(p, 'attente')).reduce((x, y) => x + y[1], 0) >= 3); // deux attentes à la fois : l'une sous l'autre, un même instant compté une fois
        assert.ok(recu(p, 'worker:calcul')['trier'][1] >= 5, JSON.stringify(p.pistes.map(x => x.id)));
        assert.deepEqual(recu(p, 'memoire-app'), {textures: [0, 0], 'textures/ciel': [4_000_000, 0], 'textures/sol': [1_000_000, 0]});
        assert.deepEqual(p.absents, {piles: 'navigateur', memoire: 'navigateur'});
        assert.ok(p.cout >= 0 && p.cout < 20 && p.images > 0 && p.perdues > 0 && p.muets === 0);
      }
    } finally { await worker.terminate(); }
  }),
  'l’exemple du dépôt : une page, son worker, son attente': chacunSonTour(async () => {
    const ici = path.join(__dirname, '../exemples/module_lab/page'), ouverts = [];
    const o = await lance({mission: {...PROFIL, protocole: {chauffe: 0.3, duree: 0.6, passages: 2}}}); // la chauffe laisse au worker le temps d'arriver
    Object.assign(o.contexte, {
      Float32Array, Float64Array,
      Worker: class { // celui du navigateur, sur celui de Node
        constructor(fichier, {name}) {
          this.vrai = new Worker(`const {parentPort} = require('node:worker_threads'), vm = require('node:vm'), fs = require('node:fs');
            Object.assign(globalThis, {name: ${JSON.stringify(name)}, postMessage: m => parentPort.postMessage(m), importScripts: () => require(${JSON.stringify(path.join(__dirname, '../atboard/lab/ouvrier.js'))})});
            vm.runInThisContext(fs.readFileSync(${JSON.stringify(path.join(ici, fichier))}, 'utf8'));
            parentPort.on('message', data => globalThis.onmessage({data}));`, {eval: true});
          ouverts.push(this.vrai);
          this.vrai.on('message', data => this.onmessage({data}));
        }
        postMessage(x) { this.vrai.postMessage(x); }
      },
    });
    o.contexte.document.getElementById = () => ({getContext: () => ({clearRect() {}, fillRect() {}}), addEventListener() {}});
    try {
      vm.runInContext(fs.readFileSync(path.join(ici, 'billes.js'), 'utf8'), o.contexte);
      const r = await o.jusque('profil', 20_000), p = r.passages[1];
      const fil = recu(p, 'fil'), calcul = recu(p, 'worker:calcul');
      for (const nom of ['image', 'image/physique', 'image/physique/avancer', 'image/physique/cogner', 'image/dessiner']) assert.ok(fil[nom][1] > 0, nom);
      assert.ok(fil['image/physique/cogner'][0] > fil['image/physique/avancer'][0]); // toutes les paires, contre une fois chacune
      assert.ok(calcul.trier[1] > 0 && calcul['trier/fusionner'][1] > 0, JSON.stringify(calcul));
      assert.ok(recu(p, 'attente')['le tri du worker'][0] > 0);
      assert.deepEqual(recu(p, 'memoire-app'), {billes: [14_400, 0]});
    } finally { for (const w of ouverts) w.terminate(); }
  }),
  'une app qui note sans fin est coupée, pas la page': chacunSonTour(async () => {
    const o = await lance({mission: {...PROFIL, protocole: {chauffe: 0, duree: 0.6, passages: 1}}});
    await o.jusque('etape');
    while (!o.lab.profil) await dormir(2);
    for (let k = 0; k < 250_000; k++) { o.lab.debut(`f${k % 5000}`); o.lab.fin(); }
    const [p] = (await o.jusque('profil', 15_000)).passages;
    assert.ok(p.perdues > 0);
    assert.ok(JSON.stringify(p).length < 900_000);
    assert.ok(p.noms.length <= 1500);
  }),
};

jouer(CAS).then(() => { console.log(JSON.stringify(envoye)); process.exit(0); });
