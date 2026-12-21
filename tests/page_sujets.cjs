// Le sujet proche (page/js/sujets.js), sans la page : devant les titres de tâches et l'historique inventés de sujets.json, la
// tâche que la page proposerait pour chaque demande (null : elle se tait). Rend en JSON { demande: tâche }. Lancé par
// test_page_modules.py.
const fs = require('fs'), path = require('path'), { pathToFileURL } = require('url');
globalThis.document = { querySelector() {}, addEventListener() {} }; // base.js ne s'en sert qu'à l'usage
const page = path.resolve(process.argv[2]), x = JSON.parse(fs.readFileSync(path.join(__dirname, 'sujets.json'), 'utf8')), module_ = (nom) => import(pathToFileURL(path.join(page, `js/${nom}.js`)));
(async () => {
  const { poserD } = await module_('etat'), { sujetProche } = await module_('sujets');
  poserD({ commits: x.historique.map((m) => ({ m })), branches: Object.entries(x.titres).map(([nom, [titre, description]]) => ({ nom, type: 'active', tache: { titre, description } })) });
  console.log(JSON.stringify(Object.fromEntries([...x.proches.map(([demande]) => demande), ...x.manques, ...x.etrangers].map((demande) => [demande, (sujetProche(demande, []) || { nom: null }).nom]))));
})().catch((e) => { console.error(e); process.exit(1); });
