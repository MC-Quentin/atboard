// Fusionné n'est pas livré : ce que la page dit d'une PR, d'un commit et d'une tâche finie (page_faux.cjs). Lancé par test_page_arrivee.py : parcours.
const path = require('path'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3], { T, sha } = projet, donnees = projet.donnees();
Object.assign(donnees.fusions[42], { commit: sha('m14') });
Object.assign(donnees.fusions[41], { commit: sha('m13') });
donnees.fusions[39] = { ...donnees.fusions[41], numero: 39, commit: undefined }; // fusionnée, mais pas arrivée dans la branche principale d'ici
const lieu = (composant, manque, connu = true) => ({ composant, connu, manque: manque.map(sha) }), M = ['m14'];
const livraison = (...contenu) => { donnees.livraison = { attente: 1, production: [], tourne: [], contenu }; };
if (parcours === 'un') livraison(lieu('site', M));
if (parcours === 'plusieurs') livraison(lieu('api', []), lieu('site', M), lieu('<b>web', [], false));
if (parcours === 'inconnue') livraison(lieu('site', [], false));
if (parcours === 'publiee') donnees.publication = { derniere: '1.4.1', nombre: 0, titres: [], contenu: [lieu('', M)] };
donnees.genere = T;
donnees.finies = { nombre: 8, pr: {}, commits: {} };
const finies = [['a', { pr: 42 }], ['b', { pr: 41 }], ['c', { pr: 40 }], ['d', { pr: 7 }], ['e', { commit: sha('m12') }], ['f', { commit: sha('m12'), t: T + 60 }], ['g', {}], ['h', { discussion: true }], ['i', { pr: 39 }]].map(([nom, plus]) => ({ nom, titre: nom, t: T - 900, ...plus }));
const repondre = (url) => {
  const route = url.replace('/__versions/', '');
  if (route === 'donnees') return rendre(donnees);
  if (route === 'contexte/finies') return rendre({ finies });
  if (route === 'contexte/fiche/a') return rendre({ tache: 'a', genres: [], points: [], constats: [], fin: { titre: 'a', t: T - 900, pr: 42 } });
  return route === 'contexte/echanges/a' ? rendre({ messages: [], tronque: false }) : null;
};

finir(async () => {
  const { window, $, clic, module } = await ouvrir(page, repondre), { L } = await module('arbre'), { openCommit } = await module('fiche');
  const nu = (x) => (x ? x.textContent.replace(/[\s\u00a0\u202f]+/g, ' ').trim() : null), tous = (s) => [...window.document.querySelectorAll(s)].map(nu);
  const lignes = tous('.row.fusion .quoi'), commits = {};
  for (const nom of ['m14', 'm13', 'm12', 'a1']) { openCommit(L.rows.findIndex((x) => x.c.s === sha(nom))); commits[nom] = tous('#sheet-body .chips .chip').filter((x) => /product|publi|livraison/.test(x.toLowerCase())); }
  await clic('.finies');
  await souffle(20);
  const liste = Object.fromEntries([...window.document.querySelectorAll('.finie')].map((x) => [nu(x.querySelector('b')), nu(x.querySelector('small')).split(' · ').slice(0, -1)]));
  await clic('.finie');
  await souffle(20);
  return { lignes, commits, liste, tete: nu($('#sheet-head .kicker')), injecte: !!$('#sheet-head .kicker b') };
}, { donnees });
