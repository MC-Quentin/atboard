// La mémoire du projet, les livraisons, la fiche et les tâches finies dans une même page (page_faux.cjs) : chacune s'ouvre par son bouton, l'une après
// l'autre, et aucune ne prend le geste d'une autre. Lancé par test_page_ensemble.py.
const path = require('path'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs'), livraison = require('./page_livraison.cjs'), projet = require('./page_donnees.cjs');
const T = projet.donnees().genere, recus = [];
const servir = livraison.service(livraison.etat({ tache: { id: 'x-1', etat: 'accord', reste: null }, operation: { id: 'x-1', etat: 'accord' }, operations: [livraison.operation({ tache: 'maj' })] }));
const fiche = { tache: 'maj', genres: [['decision', 'Décisions']], fin: null, constats: [], points: [{ id: 'D1', genre: 'decision', texte: 'On livre sans la migration', t: T, par: 'principal', preuve: '', rate: false, regle: false }] };
const NOTE = { chemin: 'docs/moteur.md', titre: 'Le moteur', nom: 'moteur', description: '', genre: '', statut: 'actif', statut_dit: '', date: T, modifiee: null, lue: true };
const AUTRES = {
  'contexte/fiche/maj': fiche,
  'contexte/finies': { finies: [{ nom: 'vieille', titre: 'une livraison rangée', t: T, pr: null }] },
  'contexte/fiche/vieille': { ...fiche, tache: 'vieille', fin: { titre: 'une livraison rangée', t: T, pr: null } },
  'contexte/echanges/vieille': { messages: [{ id: 'm1', qui: 'agent', t: T, texte: 'Livrée.', compte: 'principal', actions: 0 }], tronque: false },
  'memoire/index': { commit: 'f'.repeat(40), dossiers: ['docs'], coupe: false, notes: [NOTE], epingles: [], avis: [], prs: [] },
  'memoire/propositions': { taches: [], finies: [], lieux: [] }
};
const repondre = (url, opts) => {
  const route = (url.split('/__versions/')[1] || url).split('?')[0];
  if (AUTRES[route]) { recus.push(route); return rendre(AUTRES[route]); }
  const r = servir(url, opts && opts.body ? JSON.parse(opts.body) : null);
  if (r && route === 'donnees') r[1].finies = { nombre: 1, pr: {}, commits: {} };
  return r && rendre(r[1], r[0]);
};

finir(async () => {
  const { window, $, clic, module } = await ouvrir(path.resolve(process.argv[2]), repondre), { document } = window;
  const dit = (el) => (el ? el.textContent.replace(/[\s\u00a0\u202f]+/g, ' ').trim() : null), tous = (s) => [...document.querySelectorAll(s)].map(dit), vu = {};
  const jusqua = async (vrai) => { for (let i = 0; i < 600 && !vrai(); i++) await souffle(); if (!vrai()) throw new Error(`jamais : ${vrai}\n${dit($('#sheet-body'))}`); };
  await jusqua(() => !$('#content').hidden && $('.finies'));
  Object.assign(vu, { entrees: [!!$('#memoire'), dit($('#maj')), dit($('.finies'))], carte: tous('#encours .chip[data-livrer]') });
  await clic('#memoire');
  await jusqua(() => $('.mem-notes b'));
  vu.memoire = tous('.mem-notes b');
  await clic('#maj [data-livrer="ouvrir"]');
  await jusqua(() => $('.op'));
  vu.livraison = [dit($('#sheet-title')), !!$('#memoire-vue')];
  await clic('.finies');
  await jusqua(() => $('.finie'));
  await clic('.finie');
  await jusqua(() => $('.conv > *'));
  vu.finie = [dit($('#sheet-title')), tous('.conv > *').includes('Livrée.')];
  const { D } = await module('etat'), { openBranch } = await module('fiche');
  openBranch(D.branches.find((b) => b.tache && b.tache.nom === 'maj').nom, 'details');
  await jusqua(() => $('.contexte li'));
  vu.fiche = tous('.contexte li button');
  await clic('#memoire'); // et la première s'ouvre encore après les autres
  await jusqua(() => $('.mem-notes b'));
  return { ...vu, retour: !!$('#memoire-vue'), recus: [...new Set(recus)].sort() };
});
