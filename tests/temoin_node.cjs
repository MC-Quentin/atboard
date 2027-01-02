// Le témoin joué sous Node : les mêmes fonctions que la page, de VRAIS échantillons de V8 pris toutes les 100 µs sur les deux fils, rangés comme Chrome les
// écrit dans une trace (Profile, ProfileChunk, intervalles nommés, requête). Ce qui n'est pas de Chrome : ses tâches, sa carte graphique, son réseau.
//   node tests/temoin_node.cjs > trace.json      puis : atboard lab trace importer trace.json ; atboard lab trace temoin
'use strict';
const { Worker, isMainThread, parentPort } = require('worker_threads');
const { Session } = require('inspector/promises');
const fs = require('fs'), http = require('http'), path = require('path'), vm = require('vm');

const DOSSIER = path.join(__dirname, '..', 'atboard', 'lab', 'temoin');
const jouer = (nom, suite = '') => vm.runInThisContext(fs.readFileSync(path.join(DOSSIER, nom), 'utf8') + suite, { filename: `https://app.example.org/${nom}` });
const CAT = 'disabled-by-default-v8.cpu_profiler', micro = () => Number(process.hrtime.bigint() / 1000n);

// L'horloge des profils de V8 et celle de `performance.now` n'ont pas le même zéro : la trace n'en a qu'une.
async function profiler(faire) {
  const s = new Session(), zero = micro() - performance.now() * 1000;
  s.connect();
  await s.post('Profiler.enable');
  await s.post('Profiler.setSamplingInterval', { interval: 100 });
  await s.post('Profiler.start');
  await faire();
  const { profile } = await s.post('Profiler.stop');
  return { profile, intervalles: performance.getEntriesByType('measure').map((m) => [m.name, zero + m.startTime * 1000, zero + (m.startTime + m.duration) * 1000]) };
}

if (!isMainThread) {
  let duree;
  globalThis.postMessage = (x) => { duree = x; };
  profiler(async () => { jouer('ouvrier.js'); await new Promise((f) => setTimeout(f, 150)); }).then((p) => parentPort.postMessage({ ...p, duree }));
} else {
  const serveur = http.createServer((_, r) => setTimeout(() => r.end('fait'), 300));
  serveur.listen(0, '127.0.0.1', async () => {
    const derouler = jouer('temoin.js', '\nderouler;'), adresse = `http://127.0.0.1:${serveur.address().port}/attente`;
    let autre, requete;
    const worker = () => new Promise((fini) => { new Worker(__filename).on('message', (m) => { autre = m; fini(m.duree); }); });
    const reseau = async () => { const d = micro(); await (await fetch(adresse)).text(); requete = [d, micro()]; };
    const principal = await profiler(() => derouler({ worker, reseau, toile: null }));
    serveur.close();
    const lot = [], ecrire = (e) => lot.push({ pid: 7, cat: 'x', ...e });
    [['CrRendererMain', principal], ['DedicatedWorker thread', autre]].forEach(([name, { profile: p, intervalles }], k) => {
      const tid = k + 1, id = `0x${tid}`, parent = {};
      for (const n of p.nodes) for (const e of n.children || []) parent[e] = n.id;
      ecrire({ ph: 'M', tid, ts: 0, name: 'thread_name', args: { name } });
      ecrire({ ph: 'P', tid, id, cat: CAT, name: 'Profile', ts: p.startTime, args: { data: { startTime: p.startTime } } });
      const nodes = p.nodes.map((n) => ({ id: n.id, callFrame: n.callFrame, ...(parent[n.id] ? { parent: parent[n.id] } : {}) }));
      ecrire({ ph: 'P', tid: 9, id, cat: CAT, name: 'ProfileChunk', ts: p.endTime, args: { data: { cpuProfile: { nodes, samples: p.samples }, timeDeltas: p.timeDeltas, endTime: p.endTime } } });
      intervalles.forEach(([nom, d, f], n) => { const i = { tid, cat: 'blink.user_timing', name: nom, id2: { local: `0x${tid}${n}` }, args: {} }; ecrire({ ...i, ph: 'b', ts: d }); ecrire({ ...i, ph: 'e', ts: f }); });
    });
    ecrire({ ph: 'I', tid: 1, ts: requete[0], name: 'ResourceSendRequest', args: { data: { requestId: '1.1', url: 'https://app.example.org/attente' } } });
    ecrire({ ph: 'I', tid: 1, ts: requete[1], name: 'ResourceFinish', args: { data: { requestId: '1.1', didFail: false, encodedDataLength: 4 } } });
    fs.writeSync(1, JSON.stringify({ traceEvents: lot }));
  });
}
