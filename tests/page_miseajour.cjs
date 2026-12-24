// « Mise à jour » du projet, au-dessus de l'historique : l'indication, et la fenêtre qui choisit le numéro et publie (page_faux.cjs). Lancé
// par test_page_miseajour.py : parcours.
const path = require('path'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3], envois = [], donnees = projet.comptes();
const attente = { derniere: '0.1.0', nombre: 1, branches: 1, titres: ['Neuf <i>'], commit: 'f'.repeat(40), tests: 'verts', choix: { corrective: '0.1.1', classique: '0.2.0', principale: '1.0.0' } };
if (!['sans_version', 'livraison', 'livre', 'inconnue'].includes(parcours)) donnees.publication = attente;
if (parcours === 'sans_version') donnees.publication = null;
if (parcours === 'a_jour') Object.assign(attente, { nombre: 0, branches: 0, titres: [] });
if (parcours === 'melange') Object.assign(attente, { nombre: 3, branches: 2, titres: ['Neuf <i>', 'Autre'] });
if (parcours === 'rouge') attente.tests = 'echec';
if (parcours === 'tests') attente.tests = 'en_cours';
if (parcours === 'lecteur') donnees.moi.proprietaire = false;
if (parcours === 'livraison') donnees.livraison = { attente: 2, prs: 2, titres: ['feat(liste): tri', 'Autre'], production: ['site 1.4.0', 'api 2.0.0'] };
if (parcours === 'livre') donnees.livraison = { attente: 0, prs: 0, titres: [], production: ['site 1.4.0'] };
if (parcours === 'inconnue') donnees.livraison = { attente: null, prs: 0, titres: [], production: ['site 1.4.0'] };

const repondre = (url, opts) => {
  const corps = opts && opts.body ? JSON.parse(opts.body) : null, route = url.split('/').at(-1);
  if (corps) envois.push([route, corps]);
  if (url === '/traitements.json') return rendre(projet.traitements());
  if (route === 'donnees') return rendre(donnees);
  if (route === 'livraison') { envois.push([route]); return rendre({ livraison: null }); }
  if (route === 'publier') {
    if (parcours === 'refus') { Object.assign(attente, { nombre: 2, branches: 2, titres: ['Autre', 'Neuf <i>'] }); return rendre({ erreur: 'main a changé entre-temps' }, 400); }
    return rendre({ version: corps.version }); // « donnees » dit encore, un instant, ce qui attendait
  }
  return rendre({});
};

finir(async () => {
  const { window, $, clic, ecrire } = await ouvrir(page, repondre), { document } = window;
  const dit = (el) => (el ? el.textContent.replace(/[\s\u00a0\u202f]+/g, ' ').trim() : null), tous = (s) => [...document.querySelectorAll(s)].map(dit);
  // Attendre ce qu'on doit voir, jamais une durée : la machine des tests est parfois chargée.
  const jusqua = async (vrai) => { for (let i = 0; i < 1000 && !vrai(); i++) await souffle(); };
  await jusqua(() => !$('#content').hidden);
  const indique = () => { const b = $('#maj button'); return b ? { texte: dit(b), entier: b.getAttribute('aria-label'), genre: b.className } : null; };
  const vu = { indique: indique(), ou: [$('#maj').closest('#repere') !== null, $('#repere').hidden, $('#maj').closest('[aria-hidden]') === null] };
  if (parcours === 'livraison') {
    await clic('#maj button');
    await jusqua(() => envois.length);
    return { ...vu, envois };
  }
  if (!['fusion', 'melange', 'refus', 'rouge', 'tests'].includes(parcours)) return vu;
  await clic('[data-maj="choisir"]');
  await jusqua(() => $('#sheet-root').classList.contains('open'));
  const fenetre = () => ({ titre: dit($('#sheet-title')), titres: tous('#montee li'), choisi: tous('#montee label').find((_, i) => document.querySelectorAll('#montee input')[i].checked), bouton: dit($('#v-publier')), eteint: $('#v-publier').disabled });
  vu.fenetre = fenetre();
  vu.niveaux = tous('#montee label');
  if (parcours === 'melange') return vu;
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
  if (parcours === 'refus') {
    await jusqua(() => !$('#sheet-err').hidden && tous('#montee li').length === 2);
    return { ...vu, envois, erreur: dit($('#sheet-err span')), apres: fenetre() };
  }
  await jusqua(() => dit($('#toast')));
  await clic('#refresh'); // des données d'avant la publication ne la reproposent pas
  await souffle(20);
  return { ...vu, envois, toast: dit($('#toast')), ouverte: $('#sheet-root').classList.contains('open'), apres: indique() };
});
