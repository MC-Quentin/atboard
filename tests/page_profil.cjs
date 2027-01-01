// « Où part le temps » : les calculs de la page contre des réponses connues, un gros profil, et la fenêtre dans la vraie page (page_faux.cjs).
// Lancé par test_page_profil.py : parcours, et pour `fenetre` les profils et la comparaison que le service a faits.
const fs = require('fs'), path = require('path'), { pathToFileURL } = require('url'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3];
const calculs = () => import(pathToFileURL(path.join(page, 'js/labarbre.js')));
const CAS = require('./profils.json').classement;

async function connus() {
  const { blocs, dire, part, postes, reste } = await calculs(), { noms, piste } = CAS.profil, profil = { noms, pistes: [piste] };
  const dits = {};
  for (const par of ['nom', 'famille', 'module', 'bibliotheque']) dits[par] = postes(profil, piste, { par }).map((x) => (par === 'nom' ? [x.nom, x.propre, x.total, x.appels, x.image] : [x.nom, x.propre, x.total]));
  dits.reste = Object.fromEntries(reste(profil, piste).map((x) => [x.nom, x.propre]));
  dits.somme = [...reste(profil, piste), ...postes(profil, piste)].reduce((s, x) => s + x.part, 0);
  dits.triés = ['total', 'appels'].map((tri) => postes(profil, piste, { tri })[0].nom);
  dits.cherché = postes(profil, piste, { cherche: 'MOTEUR' }).map((x) => x.nom);
  dits.lus = [[12400, 'µs'], [0.4, 'µs'], [850, 'µs'], [12e6, 'µs'], [3.2e6, 'octets'], [null, 'µs']].map(([v, u]) => dire(v, u).replace(/\u00a0/g, ' ')).concat(part(0.0001).replace(/\u00a0/g, ' '));
  // Rien ne sort de son parent, rien ne se recouvre, et un rang tient dans la largeur.
  const vue = (vide) => blocs(profil, piste, 0, 328, vide).blocs.map((b) => [b.k, b.rang, +b.x.toFixed(4), +b.l.toFixed(4)]);
  return { ...dits, plein: vue(true), nomme: vue(false), dedans: blocs(profil, piste, 1, 328, true).blocs.map((b) => [b.k, b.rang, +b.l.toFixed(4)]) };
}

// Un profil de `n` nœuds, comme en rend un long enregistrement : large, profond, et surtout fait de poussière.
function gros(n) {
  let graine = 7;
  const hasard = (m) => { graine = (graine * 1103515245 + 12345) % 2147483648; return graine % m; };
  const parents = [-1], noms = [-1], propre = [0], rang = [0];
  while (parents.length < n) {
    const p = Math.max(0, parents.length - 1 - hasard(hasard(4) ? 40 : parents.length));
    if (rang[p] > 110) continue;
    parents.push(p); rang.push(rang[p] + 1); noms.push(hasard(3000)); propre.push(hasard(50) ? hasard(100) : hasard(200000));
  }
  const duree = propre.reduce((s, x) => s + x, 0);
  return { noms: Array.from({ length: 3000 }, (_, k) => [`fonction${k}`, `famille ${k % 9}`, `src/f${k % 200}.js`, k, '']), avertissements: [], absents: [], pistes: [{ id: 'fil', titre: 'Fil', ressource: 'processeur', source: 'essai', unite: 'µs', durees: [duree], images: null, appels: null, parents, noms, propre: [propre] }] };
}

async function grosProfil() {
  const { blocs, postes } = await calculs(), dits = [];
  for (const n of [1000, 20000, 100000]) {
    const profil = gros(n), [p] = profil.pistes, t0 = performance.now();
    postes(profil, p, {});
    const t1 = performance.now(), d = blocs(profil, p, 0, 328, true), t2 = performance.now(), large = blocs(profil, p, 0, 1200, true);
    dits.push({ noeuds: n, blocs: d.blocs.length, large: large.blocs.length, classement: Math.round(t1 - t0), graphe: Math.round(10 * (t2 - t1)) / 10 });
  }
  return dits;
}

// Le même graphe, à la largeur d'un téléphone : ce qui est trop étroit pour trois lettres n'en montre aucune, et se touche quand même.
async function etroit() {
  const { window, $ } = await ouvrir(page, () => rendre({}), { installation: (I) => { I.modules.lab = true; } }), { poser, teintesDe } = await import(pathToFileURL(path.join(page, 'js/flammes.js')));
  const parts = [600, 200, 100, 60, 40], noms = ['image', 'physique', 'contacts', 'ombres', 'peau'];
  const profil = { noms: noms.map((n) => [n, '', '', 0, '']) }, piste = { unite: 'µs', durees: [1000], images: null, appels: null, parents: [-1, 0, 0, 0, 0, 0], noms: [-1, 0, 1, 2, 3, 4], propre: [[0, ...parts]] };
  const el = window.document.createElement('div');
  $('#content').append(el);
  poser(el, { profil, piste, teintes: teintesDe({ ...profil, pistes: [piste] }) });
  return [...el.querySelectorAll('.fl-scene button')].map((x) => [x.getAttribute('aria-label').split(',')[0], x.textContent, x.classList.contains('muet')]);
}

async function fenetre() {
  const { profils, comparaison } = JSON.parse(fs.readFileSync(0, 'utf8')), [avant, apres] = profils, envois = [], donnees = projet.comptes();
  const vite = globalThis.setTimeout;
  globalThis.setTimeout = (f, ms, ...a) => vite(f, Math.min(ms || 0, 10), ...a);
  const resume = (p) => ({ ...p, noms: undefined, nom: p.conditions.nom, pistes: p.pistes.map((x) => x.titre) }), protocole = { chauffe: 0, duree: 10, passages: 2 };
  const etat = { cibles: [{ nom: 'app', titre: "L'app", genre: 'service', scenarios: ['usage'], ouvrir: 'https://dev.example.org:8443/' }], scenarios: { usage: { titre: 'Pendant que je m\'en sers', consigne: 'Sers-toi de l\'app.', protocole } },
    releves: [], references: {}, profils: [resume(apres), resume(avant)], machine: {}, mission: {} };
  let tours = 0;
  const repondre = (url, opts) => {
    const route = url.split('/__versions/')[1] || url, corps = opts && typeof opts.body === 'string' ? JSON.parse(opts.body) : null;
    if (corps) envois.push([route, corps]);
    if (url === '/traitements.json') return rendre(projet.traitements());
    if (route === 'donnees') return rendre(donnees);
    if (route === 'lab/etat') return rendre(etat);
    if (route === 'lab/profiler') { etat.mission = { id: 'm1', etat: 'attend', ...corps, protocole, passage: 0, profil: true, profil_rendu: null, releve: null, erreur: null }; return rendre({ mission: etat.mission }, 202); }
    if (route === 'lab/suivi') { if (++tours > 2) Object.assign(etat.mission, { etat: 'finie', profil_rendu: apres.id }); return rendre({ machine: {}, mission: etat.mission }); }
    if (route.startsWith('lab/profil-comparer/')) { envois.push([route]); return rendre({ comparaison }); }
    if (route.startsWith('lab/profil/')) return rendre({ profil: apres, autres: [resume(avant)] });
    if (route === 'joindre/~lab-profil') { envois.push([route, opts.headers['X-atboard-Nom']]); return rendre({ profil: apres.id }); }
    return rendre({});
  };
  const { window, $, clic, ecrire, module } = await ouvrir(page, repondre, { installation: (I) => { I.modules.lab = true; } }), { document } = window;
  const dit = (el) => (el ? el.textContent.replace(/[\s\u00a0\u202f]+/g, ' ').trim() : null), tous = (s) => [...document.querySelectorAll(s)].map(dit);
  const jusqua = async (vrai) => { for (let i = 0; i < 600 && !vrai(); i++) await souffle(); if (!vrai()) throw new Error(`jamais : ${vrai}\n${dit($('#sheet-body'))}`); };
  await jusqua(() => !$('#content').hidden);
  await module('lab');
  [...document.head.querySelectorAll('link')].at(-1).dispatchEvent(new window.Event('load'));
  await clic('#lab');
  await jusqua(() => $('[data-lab="profil"]'));
  const vu = { liste: tous('[data-lab="profil"]') };
  await clic('[data-lab="profiler"]');
  await jusqua(() => $('.mesurant'));
  vu.attend = dit($('.mesurant .title'));
  await jusqua(() => $('#lab-profil .postes')); // fini, il s'ouvre seul
  const montre = () => ['#lab-trier', '#lab-classement', '#lab-flammes', '#lab-cherche'].filter((s) => !$(s).hidden);
  const flammes = () => [...document.querySelectorAll('.fl-scene .fl')].map((x) => [dit(x), x.getAttribute('class').replace('fl ', '')]);
  Object.assign(vu, { kicker: dit($('.kicker')), postes: tous('.postes li'), sansNom: tous('.sans-nom'), plus: [dit($('#lab-plus summary')), $('#lab-plus').open], ouverte: montre(), avant: flammes().length });
  const profil = $('#lab-profil').innerHTML, places = ['id="lab-ressources"', 'id="lab-tete"', 'id="lab-vues"', 'id="lab-trier"', 'id="lab-plus"', 'id="lab-classement"', 'id="lab-flammes"', 'Effacer ce profil'].map((x) => profil.indexOf(x));
  vu.ordre = places.every((x, k) => x > (k ? places[k - 1] : -1));
  await clic('[data-lab="vue"][data-id="graphe"]');
  Object.assign(vu, { graphe: montre(), flammes: flammes(), legende: dit($('.fl-legende')), images: document.querySelectorAll('#sheet-root img').length });
  await clic('.fl-scene [data-k]');
  Object.assign(vu, { agrandi: flammes(), detail: dit($('.fl-detail')), tetes: tous('.fl-tete') });
  await clic('[data-fl="retour"]');
  vu.revenu = JSON.stringify(flammes()) === JSON.stringify(vu.flammes) && $('[data-fl="retour"]').disabled;
  await clic('[data-lab="vue"][data-id="classement"]');
  $('.sheet-body').scrollTop = 240;
  await clic('.postes li button');
  Object.assign(vu, { depuisLeClassement: [dit($('.fl-tete.ici')), montre()] });
  $('.sheet-body').scrollTop = 0;
  await clic('[data-lab="vue"][data-id="classement"]');
  vu.retrouve = $('.sheet-body').scrollTop;
  ecrire('#lab-tri', 'total', 'change');
  vu.parTotal = tous('.postes b');
  ecrire('#lab-cherche', 'contacts', 'input');
  Object.assign(vu, { cherche: tous('.postes b'), replie: dit($('#lab-plus summary')) });
  ecrire('#lab-cherche', '', 'input');
  ecrire('#lab-par', 'famille', 'change');
  vu.familles = tous('.postes b');
  ecrire('#lab-par', 'nom', 'change');
  vu.ressources = {};
  for (const r of ['carte_graphique', 'memoire', 'projet']) { await clic(`#lab-ressources [data-id="${r}"]`); vu.ressources[r] = `${dit($('#lab-tete'))} ${$('#lab-lecture').hidden ? '' : dit($('#lab-source'))}`; }
  await clic('#lab-ressources [data-id="processeur"]');
  ecrire('#lab-autre', avant.id, 'change');
  await jusqua(() => $('#lab-classement .ecarts'));
  vu.ecarts = tous('#lab-classement .ecart');
  await clic('[data-lab="vue"][data-id="graphe"]');
  Object.assign(vu, { couleurs: flammes(), reserves: dit($('#lab-reserves')), compare: dit($('#lab-plus summary')) });
  await clic('[data-lab="effacerProfil"]');
  vu.efface = envois.some(([r]) => r === 'lab/profil-effacer');
  await clic('[data-lab="effacerProfil"]');
  await jusqua(() => $('#lab-accueil .importer'));
  Object.defineProperty($('#lab-fichier'), 'files', { value: [{ name: 'trace é.json' }], configurable: true });
  $('#lab-fichier').dispatchEvent(new window.Event('change', { bubbles: true }));
  await jusqua(() => $('#lab-profil'));
  return { ...vu, envois };
}

finir({ connus, gros: grosProfil, etroit, fenetre }[parcours]);
