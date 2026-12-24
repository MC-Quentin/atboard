// La mise à jour de l'outil, sur la page principale : la carte, la fenêtre qui choisit le numéro, et la page qui se recharge
// (page_faux.cjs). Lancé par test_page_miseajour.py : parcours.
const path = require('path'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3], envois = [], donnees = projet.comptes();
const attendre = globalThis.setTimeout;
globalThis.setTimeout = (f, ms, ...x) => attendre(f, ms === 3000 ? 5 : ms, ...x); // le regard sur une mise à jour en route : tout de suite
const attente = { derniere: '0.1.0', nombre: 1, branches: 1, titres: ['Neuf <i>'], commit: 'f'.repeat(40), tests: 'verts', choix: { corrective: '0.1.1', classique: '0.2.0', principale: '1.0.0' } };
const publiee = { etat: 'nouvelle', nombre: 3, titres: ['Neuf <i>', 'Autre'], plus_recente: '0.2.0' };
const x = { etat: 'a_jour', version: '0.1.0', commit: 'abcdef12', nombre: 0, titres: [], plus_recente: '', geste: null, installee: true, par_le_projet: false, publication: null };
donnees.version = '0.1.0';
donnees.nouveaute = x;
if (['version', 'ratee', 'essai', 'projet', 'devance'].includes(parcours)) Object.assign(x, publiee);
if (['fusion', 'refus', 'rouge', 'tests', 'devance', 'deja'].includes(parcours)) x.publication = attente;
if (parcours === 'essai') x.installee = false;
if (parcours === 'projet') x.par_le_projet = true;
if (parcours === 'rouge') attente.tests = 'echec';
if (parcours === 'tests') attente.tests = 'en_cours';
if (parcours === 'deja') x.commit = 'ffffffff'; // installé depuis un clone de main
if (parcours === 'lecteur') { delete donnees.nouveaute; donnees.moi.proprietaire = false; }
if (parcours === 'depassee') donnees.version = '9.9.9';

let vus = 0, fini = !['version', 'ratee'].includes(parcours); // fini : ce qui se montre pendant la mise à jour a été lu, elle peut s'achever
const repondre = (url, opts) => {
  const corps = opts && opts.body ? JSON.parse(opts.body) : null, route = url.split('/').at(-1);
  if (corps) envois.push([route, corps]);
  if (url === '/traitements.json') return rendre(projet.traitements());
  if (route === 'donnees') {
    if (donnees.mise_a_jour && ++vus === 2) return Promise.reject(new Error('coupé')); // le service redémarre
    if (donnees.mise_a_jour && vus > 3 && fini) { donnees.mise_a_jour = false; Object.assign(x.geste, parcours === 'ratee' ? { etat: 'echec', raison: "la page ne répond pas ; l'ancienne version est toujours en service" } : { etat: 'ok' }); }
    return rendre(donnees);
  }
  if (route === 'publier') {
    if (parcours === 'refus') { attente.nombre = 2; attente.branches = 2; attente.titres = ['Autre', 'Neuf <i>']; return rendre({ erreur: 'main a changé entre-temps' }, 400); }
    x.publication = { ...attente, derniere: corps.version, nombre: 0, branches: 0, titres: [] };
    return rendre({ version: corps.version });
  }
  if (route === 'mettre-a-jour') { donnees.mise_a_jour = true; x.geste = { etat: 'en_cours', version: corps.version }; return rendre({ etat: 'en_cours' }, 202); }
  return rendre({});
};

finir(async () => {
  const { window, $, clic, ecrire } = await ouvrir(page, repondre, { installation: (I) => { I.modules.outil = false; } }), { document } = window;
  const dit = (el) => (el ? el.textContent.replace(/[\s\u00a0\u202f]+/g, ' ').trim() : null), tous = (s) => [...document.querySelectorAll(s)].map(dit);
  // Attendre ce qu'on doit voir, jamais une durée : la machine des tests est parfois chargée.
  const jusqua = async (vrai) => { for (let i = 0; i < 1000 && !vrai(); i++) await souffle(); };
  let relue = 0;
  window.location.reload = () => { relue += 1; };
  await jusqua(() => !$('#content').hidden);
  const carte = () => ($('#outil .card') ? { chips: tous('#outil .chip'), titres: tous('#outil li'), note: dit($('#outil .note')), boutons: tous('#outil .btn') } : null);
  const vu = { carte: carte(), reglages: $('#reglages').getAttribute('aria-label') };
  if (['version', 'ratee'].includes(parcours)) {
    await clic('[data-maj="installer"]');
    await jusqua(() => tous('#outil .chip')[0] === 'Vers la 0.2.0' && vus > 3); // et le service s'est tu entre-temps
    vu.envois = [...envois];
    vu.pendant = carte();
    fini = true;
    await jusqua(() => relue || tous('#outil .btn')[0] === 'Réessayer');
    return { ...vu, relue, apres: carte() };
  }
  if (parcours === 'depassee') { await clic('#outil .btn'); return { ...vu, relue }; }
  if (!['fusion', 'refus', 'rouge', 'tests', 'deja'].includes(parcours)) return vu;
  await clic('[data-maj="choisir"]');
  await jusqua(() => $('#sheet-root').classList.contains('open'));
  const fenetre = () => ({ titre: dit($('#sheet-title')), titres: tous('#montee li'), choisi: tous('#montee label').find((_, i) => document.querySelectorAll('#montee input')[i].checked), bouton: dit($('#v-publier')), eteint: $('#v-publier').disabled });
  vu.fenetre = fenetre();
  vu.niveaux = tous('#montee label');
  if (parcours === 'rouge') return { ...vu, note: dit($('#montee .note.ko')) };
  if (parcours === 'tests') { // ils finissent pendant qu'on regarde
    vu.suivi = dit($('#montee .suivi'));
    ecrire('#n-corrective', 'corrective', 'change');
    attente.tests = 'verts';
    await clic('#refresh');
    await jusqua(() => !$('#v-publier').disabled);
    return { ...vu, apres: fenetre() };
  }
  ecrire('#n-principale', 'principale', 'change');
  vu.change = fenetre();
  await clic('#v-publier');
  await jusqua({ fusion: () => relue, refus: () => !$('#sheet-err').hidden && tous('#montee li').length === 2, deja: () => dit($('#toast')) }[parcours]);
  return { ...vu, envois, relue, toast: dit($('#toast')), erreur: $('#sheet-err').hidden ? null : dit($('#sheet-err span')), apres: $('#v-publier') && fenetre() };
});
