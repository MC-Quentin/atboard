// « Tester » dans la vraie page (page_faux.cjs) : le bouton d'une tâche et celui de la branche principale, et où en est le test. Lancé par test_page_tester.py.
const path = require('path'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3], envois = [], donnees = projet.comptes();
if (parcours === 'lecteur') donnees.moi.proprietaire = false;
const vite = globalThis.setTimeout;
globalThis.setTimeout = (f, ms, ...a) => vite(f, Math.min(ms || 0, 10), ...a);
const etat = { demandes: [], essais: [] };
const repondre = (url, opts) => {
  const route = url.split('/__versions/')[1] || url;
  if (opts && opts.body) envois.push([route, JSON.parse(opts.body)]);
  if (url === '/traitements.json') return rendre(projet.traitements());
  if (route === 'donnees') return rendre(donnees);
  if (route === 'tester/arreter') { Object.assign(etat.essais[0], { etat: 'fini', fin: 'arrêté par le propriétaire', maj: Date.now() / 1000 }); return rendre(etat); }
  return rendre(route === 'tester/etat' ? etat : {});
};

finir(async () => {
  const { window: { document }, $, clic, module } = await ouvrir(page, repondre, { installation: (I) => { I.modules.lab = parcours !== 'eteint'; I.modules.apercu = true; } });
  const jusqua = async (vrai) => { for (let i = 0; i < 200 && !vrai(); i++) await souffle(); if (!vrai()) throw new Error(`jamais : ${vrai}`); };
  const dit = (el) => (el ? el.textContent.replace(/\s+/g, ' ').trim() : null), { openBranch } = await module('fiche');
  await jusqua(() => !$('#content').hidden);
  const b = donnees.branches.find((x) => x.tache), nom = b.tache.nom, ici = () => $(`[data-test-de="${nom}"]`), vu = { main: dit($('#accueil [data-test-de=""]')) };
  openBranch(b.nom, 'details');
  await souffle(20);
  if (['eteint', 'lecteur'].includes(parcours)) return { ...vu, tache: dit(ici()) };
  await jusqua(ici);
  const form = ici().querySelector('form');
  Object.assign(vu, { repos: dit(ici()), formulaire: ['method', 'action', 'target', 'rel'].map((a) => form.getAttribute(a)), champ: [form.querySelector('input').name, form.querySelector('input').value === nom], de_main: $('#accueil form input').name });
  etat.demandes.push({ tache: nom, version: 'x', main: false });
  await jusqua(() => /attend/.test(dit(ici())));
  vu.demande = [dit(ici()), ici().querySelector('button').className];
  etat.demandes = [];
  etat.essais.push({ id: '<b>1', tache: nom, version: 'x', main: false, etat: 'actif', jusqu: 1767603600, fin: '', maj: 1, occupe: true });
  await jusqua(() => /agit/.test(dit(ici())));
  vu.actif = dit(ici()).replace(/\d\d:\d\d/, 'HH:MM');
  await clic(`[data-test-de="${nom}"] [data-tester]`);
  await jusqua(() => /Tester/.test(dit(ici())));
  return { ...vu, fini: dit(ici()), envois, main_intact: dit($('#accueil [data-test-de=""]')), gras: document.querySelectorAll('[data-test-de] b').length };
});
