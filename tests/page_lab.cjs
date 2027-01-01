// La fenêtre du Lab dans la vraie page (page_faux.cjs) : elle ne se charge qu'allumée, lance, suit, montre et compare. Lancé par
// test_page_lab.py : parcours.
const path = require('path'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3], envois = [], donnees = projet.comptes(), PIEGE = '<img src=x>';
if (parcours === 'lecteur') donnees.moi.proprietaire = false;
const vite = globalThis.setTimeout;
globalThis.setTimeout = (f, ms, ...a) => vite(f, Math.min(ms || 0, 10), ...a); // le suivi demande toutes les deux secondes

const protocole = { chauffe: 5, duree: 15, passages: 3 }, A = '20260105-090000-aaaa', B = '20260106-090000-bbbb', C = '20260107-090000-cccc';
const resume = (id, plus = {}) => ({ id, t: 1767603600, cible: 'api', genre: 'service', scenario: 'repos', etiquette: '', version: {}, protocole, appareil: 'machine', nom: 'Machine', va: 1, surveiller: 0, ...plus });
const etat = {
  cibles: [{ nom: 'app', titre: "L'app", genre: 'page', scenarios: ['repos', 'chargement'], ouvrir: 'https://dev.example.org:8443/' }, { nom: 'api', titre: `API ${PIEGE}`, genre: 'service', scenarios: ['repos'], ouvrir: '' }],
  scenarios: { repos: { titre: 'Au repos', consigne: "N'y touche pas.", protocole }, chargement: { titre: 'Au chargement', consigne: '', protocole: { ...protocole, chauffe: 0 } } },
  place: { dit: '0,7 Mo sur 60 au plus', effacables: 3 }, prevoir: { app: 'Ici, tu sauras quand.' }, sessions: [{ id: '20260107-080000-dddd', t: 1767603600, cible: 'app', etiquette: '', version: {}, duree: 61000, moments: 4, etapes: 0, nom: 'iPhone' }],
  releves: [resume(B, { surveiller: 2, etiquette: PIEGE }), resume(A), resume(C, { appareil: 'autre' })], references: { 'api/repos/machine': A }, machine: {}, mission: {},
};
if (parcours === 'vide') Object.assign(etat, { cibles: [], releves: [], sessions: [] });
if (['bande', 'retenue'].includes(parcours)) etat.sessions = [];
const mesure = (titre, valeur) => ({ titre, valeur, min: valeur, max: valeur, passages: [valeur, valeur, valeur], unite: 'Mo', sens: 'moins', source: 'cgroup' });
const ligne = (nom, verdict, plus) => ({ mesure: nom, titre: nom, unite: 'Mo', verdict, pourcent: 50, raison: '', dits: ['100 Mo', '150 Mo'], ...plus });
const detail = (id) => ({
  releve: { ...resume(id, { etiquette: PIEGE }), conditions: { nom: 'Machine' }, version: { commit: 'f'.repeat(40), modifie: true, vue: '' }, avertissements: ['machine chargée'], mesures: { memoire: mesure('Mémoire', 150), processus: mesure('Processus', 3) }, absents: { reseau_recu: "l'unité ne compte pas" }, poids: [], cout: { valeur: 0.1, unite: "% d'un cœur" } },
  synthese: { va: [], surveiller: [{ mesure: 'memoire', etat: 'mauvais', texte: 'Mémoire : 150 Mo (budget du projet : 120 Mo au plus)' }], pese: [], sans_avis: ['processus'], juges: { memoire: { etat: 'mauvais', borne: 120, d_ou: 'budget du projet', source: '' } } },
  comparaison: { avant: A, apres: id, comparable: true, obstacles: [], reserves: ['machine chargée'], lignes: [ligne('Mémoire', 'moins_bien'), ligne('Processus', 'pas_net', { raison: 'trop petit' })], absents: [] },
  dits: { memoire: ['150 Mo', '150 Mo', '150 Mo'], processus: ['3', '3', '3'] }, titres_absents: { reseau_recu: 'Réseau reçu' }, reference: false,
  serie: [[A, 100], [id, 150]].map(([x, v]) => ({ id: x, t: 1767603600, etiquette: PIEGE, commit: null, valeurs: { memoire: [v, `${v} Mo`] } })),
});
if (parcours === 'page') etat.mission = { id: 'm1', etat: 'attend', cible: 'app', scenario: 'repos', protocole, passage: 0, debut: 0, releve: null, erreur: null }; // demandée d'un terminal
let tours = 0, lus = 0;
// Deux agents attendent leur mesure ; l'aperçu du second se prépare quand on l'ouvre.
const demande = (id, rang, vue, plus = {}) => ({ id, rang, etat: 'attend', suite: true, secondes: 131, etape: 0, passage: 0, protocole, etapes: [{}, {}], vise: { vue, commit: vue === 'main' ? null : '1a2b3c4d'.repeat(5), taches: [`tache-${PIEGE}`] }, avec: '', apercu: vue === 'main' ? null : 'absent', ...plus });
const file = { demandes: [demande('d1', 1, 'main'), demande('d2', 2, 'apercu')], pret: null, autre: false, minutes: 60 };
if (parcours === 'suite') file.pret = 4102444800;
let ouvertures = 0;

const repondre = (url, opts) => {
  const corps = opts && opts.body ? JSON.parse(opts.body) : null, route = url.split('/__versions/')[1] || url;
  if (corps) envois.push([route, corps]);
  if (url === '/traitements.json') return rendre(projet.traitements());
  if (route === 'donnees') return rendre(donnees);
  if (['agents', 'suite'].includes(parcours)) {
    if (['lab/demandes', 'lab/suivi', 'lab/etat'].includes(route)) return rendre({ ...etat, ...file });
    if (route === 'lab/ouvrir') return ++ouvertures < 3 ? rendre({ id: corps.id, etat: 'preparation', etape: 'construction' }, 202) : rendre({ id: corps.id, ouvrir: `https://dev.example.org:8443/#${corps.id}` });
    if (route === 'lab/arreter') { file.demandes = file.demandes.filter((d) => d.id !== corps.id); return rendre({}); }
    if (route === 'lab/pret') { file.pret = corps.arreter ? null : 4102444800; return rendre({ pret: file.pret }); }
  }
  if (route === 'lab/etat') { lus++; return rendre(etat); }
  if (route === 'lab/mesurer') {
    if (parcours === 'occupee') return rendre({ erreur: 'une autre mesure est en cours' }, 409);
    etat.machine = { etat: 'lancee', ...corps, protocole, passage: 0, debut: 1, releve: null, erreur: null };
    return rendre({ machine: etat.machine }, 202);
  }
  if (route === 'lab/suivi') {
    tours++;
    if (etat.machine.etat && tours > 1) Object.assign(etat.machine, tours < 4 ? { etat: 'en_cours', passage: 2 } : parcours === 'rate' ? { etat: 'echec', erreur: 'mon-api.service ne tourne pas' } : { etat: 'finie', releve: B });
    return rendre({ machine: etat.machine, mission: etat.mission });
  }
  if (route === 'lab/arreter') { etat.mission = { ...etat.mission, etat: 'arretee', erreur: 'arrêtée' }; return rendre({}); }
  if (route.startsWith('lab/releve/')) return rendre(detail(route.split('/')[2]));
  if (route.startsWith('lab/comparer/')) { envois.push([route]); return rendre({ comparaison: { comparable: false, obstacles: ['deux appareils différents'], reserves: [], lignes: [], absents: [] } }); }
  if (route === 'lab/reference') return rendre({ references: { 'api/repos/machine': corps.releve } });
  return rendre({});
};

finir(async () => {
  const garde = parcours === 'retenue' ? { 'atboard-visualisations': JSON.stringify({ vues: ['lab', 'machine'], retirees: [] }) } : {};
  const { window, $, clic, ecrire, module } = await ouvrir(page, repondre, { garde, installation: (I) => { I.modules.lab = parcours !== 'eteint'; }, ...(parcours === 'suite' ? { adresse: 'https://dev.example.org/#lab=suite' } : {}) }), { document } = window;
  const dit = (el) => (el ? el.textContent.replace(/[\s\u00a0\u202f]+/g, ' ').trim() : null), tous = (s) => [...document.querySelectorAll(s)].map(dit);
  const jusqua = async (vrai) => { for (let i = 0; i < 600 && !vrai(); i++) await souffle(); if (!vrai()) throw new Error(`jamais : ${vrai}\n${dit($('#sheet-body'))}`); };
  await jusqua(() => !$('#content').hidden);
  const charge = [...document.head.querySelectorAll('script')].map((x) => String(x.src || x.getAttribute('src')).replace(/^.*\/js\//, 'js/'));
  if (parcours === 'eteint') return { charge, bouton: $('#lab') !== null };
  window.navigator = {}; // sans veille d'écran : la page s'en passe
  await module('lab');
  const styles = [...document.head.querySelectorAll('link')].at(-1);
  styles.dispatchEvent(new window.Event('load'));
  const vu = { charge, apres: $('#lab').previousElementSibling.id, cache: $('#conso').hidden };
  const bande = () => [...$('#vues').children].map((x) => x.dataset.visu).filter(Boolean);
  if (parcours === 'retenue') { await jusqua(() => /surveiller/.test(dit($('[data-visu="lab"]')))); return { gardee: bande().filter((x) => ['lab', 'machine'].includes(x)), lus }; }
  if (['lecteur', 'bande'].includes(parcours)) {
    await clic('[data-bande="ouvrir"]');
    await jusqua(() => $('#sheet-root').classList.contains('open'));
    const offre = $('[data-bande="ajouter"][data-id="lab"]');
    if (parcours === 'lecteur') return { ...vu, offre: dit(offre) };
    Object.assign(vu, { offre: dit(offre), avant: [bande().includes('lab'), lus] });
    offre.click();
    await jusqua(() => /surveiller/.test(dit($('[data-visu="lab"]'))) && !$('#sheet-root').classList.contains('open'));
    vu.tuile = dit($('[data-visu="lab"]'));
    await clic('#refresh');
    await souffle(30);
    vu.lus = lus; // une fois par minute, pas à chaque dessin
    await clic('[data-visu="lab"] button');
    await jusqua(() => $('#lab-releve'));
    return { ...vu, ouvert: dit($('.kicker')), images: document.querySelectorAll('#vues img').length };
  }
  if (parcours === 'suite') { // un appareil prêt revient de l'app : la première demande s'ouvre seule, une fois son aperçu prêt
    await jusqua(() => /#d1$/.test(window.location.href));
    return { envois, href: window.location.href };
  }
  if (parcours === 'agents') {
    await jusqua(() => $('.attendue-avis'));
    vu.avis = dit($('.attendue-avis'));
    await clic('.attendue-avis [data-lab="accueil"]');
    await jusqua(() => $('.attendues'));
    vu.demandes = tous('.attendue');
    vu.images = document.querySelectorAll('.attendue img, #lab-avis img').length;
    await clic('.attendue [data-lab="retirer"]');
    await jusqua(() => tous('.attendue').length === 1);
    await clic('.attendue [data-lab="viser"]');
    await jusqua(() => /#d2$/.test(window.location.href));
    return { ...vu, envois };
  }
  await clic('#lab');
  if (parcours === 'vide') { await jusqua(() => $('#lab-accueil .bloc')); return { ...vu, dit: dit($('#lab-accueil')) }; }
  await jusqua(() => $('.passees') && $('#sheet-root').classList.contains('open'));
  Object.assign(vu, { titre: dit($('#sheet-title')), choix: document.querySelectorAll('#lab-accueil select').length, servir: dit($('.servir')), machines: tous('.machines li'), replies: [...document.querySelectorAll('#lab-accueil details')].map((x) => [dit(x.querySelector('summary')), x.open]), gardes: tous('.passees li'), repos: tours });
  if (parcours === 'page') {
    await jusqua(() => $('.mesurant a'));
    vu.lien = $('.mesurant a').getAttribute('href');
    await clic('[data-lab="arreter"]');
    await jusqua(() => !$('.mesurant'));
    return { ...vu, envois, raison: dit($('.prudence')) };
  }
  if (parcours === 'vider') {
    $('#lab-place').open = true;
    await clic('[data-lab="vider"][data-tout]');
    vu.demande = [dit($('[data-lab="vider"][data-tout]')), envois.length];
    await clic('[data-lab="vider"][data-tout]');
    await jusqua(() => envois.length);
    return { ...vu, envois };
  }
  await clic('.machines [data-lab="mesurer"]');
  if (parcours === 'occupee') { await jusqua(() => !$('#sheet-err').hidden); return { ...vu, envois, erreur: dit($('#sheet-err span')) }; }
  await jusqua(() => /Passage 2 sur 3/.test(dit($('.mesurant')) || ''));
  if (parcours === 'rate') { await jusqua(() => $('.prudence')); return { ...vu, raison: dit($('.prudence')), relancer: $('[data-lab="mesurer"]') !== null }; }
  await jusqua(() => $('#lab-releve')); // le relevé s'ouvre seul
  const finis = tours;
  Object.assign(vu, { envois: [...envois], entete: dit($('.kicker')), prudence: dit($('.prudence')), surveiller: tous('.constats .ko'), ecarts: tous('#lab-ecart .ecart'), mesures: tous('.mesure summary'), absents: tous('.repli .faits li'),
    contre: [...document.querySelectorAll('#lab-avec option')].map((o) => [o.getAttribute('value'), dit(o)]), images: document.querySelectorAll('#sheet-root img').length, points: document.querySelectorAll('.trace button').length });
  await clic('.trace button');
  vu.point = dit($('.evolution figcaption'));
  ecrire('#lab-avec', C, 'change');
  await jusqua(() => /ne se comparent pas/.test(dit($('#lab-ecart'))));
  vu.incomparables = dit($('#lab-ecart'));
  await clic('[data-lab="reference"]');
  await jusqua(() => envois.some(([r]) => r === 'lab/reference'));
  await clic('[data-lab="effacer"]'); // une première fois : il demande
  vu.efface = [envois.some(([r]) => r === 'lab/effacer'), dit($('[data-lab="effacer"]'))];
  await souffle(60);
  return { ...vu, sans_suivi: tours === finis };
});
