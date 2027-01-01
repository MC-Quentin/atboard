// Une session en direct dans la vraie page (page_faux.cjs) : la lancer, la suivre, la lire. Lancé par test_sessions.py :
// node page_session.cjs <page> <parcours> <ce que le service en dit, en JSON>
const fs = require('fs'), path = require('path'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3], lu = JSON.parse(fs.readFileSync(process.argv[4], 'utf8')), envois = [], donnees = projet.comptes();
const vite = globalThis.setTimeout;
globalThis.setTimeout = (f, ms, ...a) => vite(f, Math.min(ms || 0, 10), ...a);

const protocole = { chauffe: 0, duree: 0, passages: 1 }, consignes = ['Ouvre <img src=x>', 'Zoome'];
const session = (plus) => ({ consignes: [], etape: 0, moments: 0, duree: 0, cachee: false, finir: false, ...plus });
const mission = (plus) => ({ id: 's1', cible: 'app', scenario: 'session', etat: 'attend', protocole, passage: 0, session: session(), session_rendue: null, releve: null, erreur: null, vise: null, ...plus });
const etat = { cibles: [{ nom: 'app', titre: "L'app", genre: 'page', scenarios: ['repos'], ouvrir: 'https://dev.example.org:8443/' }], scenarios: { repos: { titre: 'Au repos', consigne: '', protocole: { chauffe: 5, duree: 15, passages: 3 } } },
  releves: [], profils: [], sessions: [lu.resume], references: {}, machine: {}, mission: {}, demandes: [], pret: null, autre: false, minutes: 60 };
if (parcours === 'demandee') {
  const d = { id: 'd1', rang: 1, suite: false, secondes: 300, etape: 0, etapes: [{}], avec: '', apercu: null, vise: { vue: 'main', commit: null, taches: ['ma-tache'] }, ...mission({ id: 'd1', session: session({ consignes }), vise: { vue: 'main', commit: null, taches: ['ma-tache'] } }) };
  etat.demandes = [d];
}
let tours = 0;

const repondre = (url, opts) => {
  const corps = opts && opts.body ? JSON.parse(opts.body) : null, route = url.split('/__versions/')[1] || url;
  if (corps) envois.push([route, corps]);
  if (url === '/traitements.json') return rendre(projet.traitements());
  if (route === 'donnees') return rendre(donnees);
  if (route === 'lab/utiliser') { etat.mission = mission(); return rendre({ mission: etat.mission, ouvrir: 'https://dev.example.org:8443/' }, 202); }
  if (route === 'lab/suivi') {
    tours++;
    if (etat.mission.id) Object.assign(etat.mission, tours < 3 ? { etat: 'en_cours', session: session({ duree: 61_000, moments: 4 }) } : { etat: 'finie', session_rendue: lu.session.id });
    if (etat.demandes[0]) Object.assign(etat.demandes[0], { etat: 'en_cours', session: session({ consignes, etape: 1, duree: 1000 }) });
    return rendre(etat);
  }
  if (['lab/etat', 'lab/demandes'].includes(route)) return rendre(etat);
  if (/^lab\/session\/[^/]+$/.test(route)) return rendre({ session: lu.session });
  if (/^lab\/session\/[^/]+\/\d+$/.test(route)) { envois.push([route]); return rendre({ profil: lu.arbre, autres: [] }); }
  return rendre({});
};

finir(async () => {
  const { window, $, clic, ecrire, module } = await ouvrir(page, repondre, { installation: (I) => { I.modules.lab = true; }, ...(parcours === 'adresse' ? { adresse: `https://dev.example.org/#lab=session-${lu.session.id}` } : {}) }), { document } = window;
  const dit = (el) => (el ? el.textContent.replace(/[\s\u00a0\u202f]+/g, ' ').trim() : null), tous = (s) => [...document.querySelectorAll(s)].map(dit);
  const jusqua = async (vrai) => { for (let i = 0; i < 600 && !vrai(); i++) await souffle(); if (!vrai()) throw new Error(`jamais : ${vrai}\n${dit($('#sheet-body'))}`); };
  await jusqua(() => !$('#content').hidden);
  window.navigator = {};
  const fenetre = { opener: window, location: { href: '' }, close() { this.fermee = true; } };
  window.open = (adresse) => { envois.push(['fenêtre', adresse]); return fenetre; };
  await module('lab');
  [...document.head.querySelectorAll('link')].at(-1).dispatchEvent(new window.Event('load'));
  const vu = {};
  if (parcours === 'demandee') {
    await jusqua(() => $('.attendue-avis'));
    vu.avis = dit($('.attendue-avis'));
    await clic('#lab');
    await jusqua(() => /Étape 2 sur 2/.test(dit($('.attendue')) || ''));
    return { ...vu, demande: dit($('.attendue')), images: document.querySelectorAll('.attendue img').length };
  }
  if (parcours === 'libre') {
    await clic('#lab');
    await jusqua(() => $('[data-lab="utiliser"]'));
    vu.sessions = tous('.passees li');
    await clic('[data-lab="utiliser"]');
    await jusqua(() => /Usage libre/.test(dit($('.mesurant')) || ''));
    Object.assign(vu, { ouverte: [fenetre.opener, fenetre.location.href], encours: dit($('.mesurant')) });
  }
  await jusqua(() => $('#lab-moment') && dit($('#lab-moment'))); // finie, ou nommée par l'adresse : elle s'ouvre seule
  Object.assign(vu, { titre: dit($('#sheet-title')), verdict: dit($('.verdict')), problemes: tous('.probleme'), parts: tous('.occupation-dite li'), depenses: tous('.depenses li'), moment: dit($('#lab-moment')), etapes: tous('.consignes li'), barres: document.querySelectorAll('.bd-trace rect').length,
    images: document.querySelectorAll('#sheet-root img').length, hauteurs: [...document.querySelectorAll('.bd-trace rect')].every((r) => Number(r.getAttribute('height')) <= 60), absents: tous('.absente b') });
  $('#lab-tous').open = true;
  $('#lab-tous').dispatchEvent(new window.Event('toggle'));
  await souffle();
  vu.liste = tous('#lab-liste li');
  ecrire('#lab-temps', '0', 'input');
  vu.premier = dit($('#lab-moment h4'));
  await clic('[data-lab="suivant"]');
  vu.second = dit($('#lab-moment h4'));
  await clic('.probleme button'); // mène à son pire moment
  await clic('#lab-moment [data-lab="arbre"]');
  await jusqua(() => $('#lab-profil'));
  Object.assign(vu, { arbre: dit($('.postes li')), sans_effacer: $('[data-lab="effacerProfil"]') === null, retour: dit($('#sheet-foot')) });
  await clic('#sheet-foot [data-lab="session"]');
  await jusqua(() => $('#lab-moment'));
  await clic('[data-lab="effacerSession"]');
  vu.demande = dit($('[data-lab="effacerSession"]'));
  await clic('[data-lab="effacerSession"]');
  await jusqua(() => envois.some(([r]) => r === 'lab/session-effacer'));
  return { ...vu, envois };
});
