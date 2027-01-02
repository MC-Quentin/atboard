// Les profils entiers dans l'accueil du Lab (page/js/labtrace.js) : ce qui s'affiche, ce qui s'ouvre, et ce qui part en important. Lancé par test_traces.py.
const path = require('path'), zlib = require('zlib'), { pathToFileURL } = require('url'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs');
const page = path.resolve(process.argv[2]), recus = [];
async function tout() {
  const repondre = (url, opts) => { if (opts && opts.body && url.includes('joindre')) recus.push([url.split('/__versions/')[1], opts.headers['X-atboard-Nom'], opts.body]); return rendre({ trace: {} }); };
  const { window } = await ouvrir(page, repondre, { installation: (I) => { I.modules.lab = true; } });
  const { importerTrace, tracesHtml } = await import(pathToFileURL(path.join(page, 'js/labtrace.js')));
  const el = window.document.createElement('div');
  window.document.body.append(el);
  const une = { id: 'a', nom: '<img src=x>', origine: 'import', octets: 3_200_000, t: 1_767_603_600, coupee: true, ouvrir: '/__versions/lab/afficheur/from-url/x/' };
  const montrer = (etat) => { el.innerHTML = tracesHtml(etat); const a = el.querySelector('.trace a'); return { images: el.querySelectorAll('img').length, lien: a && a.getAttribute('href'), texte: el.textContent.replace(/[\s\u00a0\u202f]+/g, ' ') }; };
  const vu = { rien: montrer({}), sans: montrer({ traces: [une], afficheur: 'pas là' }), avec: montrer({ traces: [une], afficheur: '' }) };
  const brut = Buffer.from('{"traceEvents":[]}'), compresse = zlib.gzipSync(brut);
  for (const [nom, octets] of [['é.json', brut], ['b.json.gz', compresse]]) {
    const champ = el.querySelector('#lab-trace');
    Object.defineProperty(champ, 'files', { value: [Object.assign(new Blob([octets]), { name: nom })], configurable: true });
    Object.defineProperty(champ, 'value', { value: '', writable: true, configurable: true });
    if (!(await importerTrace(champ))) throw new Error(`${nom} n'est pas partie`);
  }
  await souffle();
  vu.recus = await Promise.all(recus.map(async ([ou, nom, corps]) => [ou, nom, zlib.gunzipSync(Buffer.from(await corps.arrayBuffer())).toString()]));
  return vu;
}
finir(tout);
