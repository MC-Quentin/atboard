// Ce que touche une PR dans la vraie page (page_faux.cjs) : la ligne d'une carte et des deux fenêtres, le détail, un fichier et le retour. Lancé par
// test_page_impact.py : parcours.
const path = require('path'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3], PIEGE = '<img src=x>', NOM = `tache/${projet.B}`;
const donnees = projet.donnees(), pr = donnees.branches[1].pr, demandes = [];
if (parcours === 'lecteur') donnees.moi.proprietaire = false;
if (parcours === 'valider') { pr.brouillon = true; donnees.branches[1].a_essayer = true; }
donnees.branches[1].retard = 2;
donnees.branches.forEach(projet.jugee);

const BASE = 'api/base.py', FILE = `api/${PIEGE}.py`, RESUME = { directs: 2, indirects: 2, supposes: 1, tests: 3 };
const maillon = (chemin, genre = '', raison = '') => ({ chemin, genre, raison });
const DETAIL = {
  commit: pr.tete, base: 'e'.repeat(40), resume: RESUME, coupe: false, calcules: ['api/charge.py'],
  directs: [
    { nom: 'api', paquet: '', total: 3, tests: 3, fichiers: [{ chemin: BASE, geste: 'change' }, { chemin: FILE, geste: 'ajoute' }, { chemin: 'api/vieux.py', geste: 'retire' }] },
    { nom: '', paquet: PIEGE, total: 1, tests: 0, fichiers: [{ chemin: 'main.go', geste: 'change' }] }
  ],
  indirects: [
    { nom: 'taches', paquet: '', sur: true, depuis: 'api', total: 3, chemin: [maillon(BASE), { chemin: '', saute: 4 }, maillon('taches/nuit.py', 'import')], exemples: ['taches/nuit.py'] },
    { nom: PIEGE, paquet: '', sur: false, depuis: 'api', total: 1, chemin: [maillon(BASE), maillon('seul/a.py', 'nom', PIEGE)], exemples: ['seul/a.py'] }
  ],
  tests: [{ chemin: 'tests/test_base.py', composants: ['api', ''] }], encore: [{ chemin: 'api/vieux.py', par: [FILE], total: 3 }],
  non_lus: [{ langue: 'Go', ici: 1, depot: 4 }, { langue: 'Rust', ici: 0, depot: 2 }]
};
const FICHIERS = {
  [BASE]: { langue: 'Python', lue: true, calcule: false, test: false, utilise: [], utilise_total: 0, utilise_par: [maillon(FILE, 'import'), maillon('seul/a.py', 'nom'), maillon('file.sh', 'projet', `lit ${PIEGE}`)], utilise_par_total: 303 },
  [FILE]: { langue: 'Python', lue: true, calcule: true, test: true, utilise: [maillon(BASE, 'import'), maillon('paquets/ui/', 'paquet')], utilise_total: 2, utilise_par: [], utilise_par_total: 0 },
  'main.go': { langue: 'Go', lue: false, calcule: false, test: false, utilise: [], utilise_total: 0, utilise_par: [], utilise_par_total: 0 }
};
let attentes = parcours === 'attente' ? 1 : 0;
const repondre = (url) => {
  const route = url.split('/__versions/')[1] || url;
  if (url === '/traitements.json') return rendre(projet.traitements());
  if (route === 'donnees') return rendre(donnees);
  if (!route.startsWith('impact/')) return rendre({});
  const [quoi, dit] = route.slice(7).split('?'), demande = new URLSearchParams(dit);
  demandes.push(quoi);
  if (parcours === 'panne') return quoi === 'resumes' ? rendre({ resumes: { [pr.tete]: null }, attend: [] }) : rendre({ erreur: "le dépôt ne se lit pas pour l'instant" }, 500);
  if (quoi === 'resumes') return rendre(attentes-- > 0 ? { resumes: {}, attend: demande.get('tetes').split(',') } : { resumes: { [pr.tete]: RESUME }, attend: [] });
  if (quoi === 'detail') return demande.get('tete') === pr.tete ? rendre(DETAIL) : rendre({ erreur: 'inconnu' }, 404);
  const chemin = demande.get('chemin');
  return FICHIERS[chemin] ? rendre({ chemin, commit: pr.tete, composant: 'api', ...FICHIERS[chemin] }) : rendre({ erreur: 'inconnu' }, 404);
};

finir(async () => {
  const { window, $, clic } = await ouvrir(page, repondre), { document } = window;
  const dit = (el) => (el ? el.textContent.replace(/[\s\u00a0\u202f]+/g, ' ').trim() : null), tous = (s) => [...document.querySelectorAll(s)];
  const jusqua = async (vrai) => { for (let i = 0; i < 1200 && !vrai(); i++) await souffle(); if (!vrai()) throw new Error(`jamais : ${vrai}\n${dit($('#sheet-body'))}`); };
  const lignes = () => tous('.touche').map(dit), titre = () => dit($('#sheet-title')), images = () => document.querySelectorAll('#sheet-root img').length;
  await jusqua(() => !$('#content').hidden);
  if (parcours === 'lecteur') { await souffle(30); return { lignes: lignes(), demandes }; }
  if (parcours === 'attente') {
    const avant = lignes();
    await jusqua(() => /composants/.test(lignes()[0]));
    return { avant, apres: lignes(), demandes };
  }
  await jusqua(() => lignes().length && !/lecture/.test(lignes()[0]));
  const controles = () => tous('#sheet-body .controle').map(dit), carte = () => $(`.card[data-branch="${NOM}"]`);
  if (parcours === 'fusionner' || parcours === 'valider') {
    const surCarte = [...carte().children].map((x) => x.className).filter((x) => ['reserves', 'touche', 'actions'].includes(x)); // l'un sous l'autre, chacun son geste
    await clic(parcours === 'valider' ? '.card [data-valider]' : '.card [data-merge]');
    const fenetre = titre(), ligne = dit($('#sheet-body .touche')), verifie = controles();
    await clic('#sheet-body .touche');
    await jusqua(() => $('.tou-dit'));
    const detail = titre();
    await clic('[data-impact="retour"]');
    return { fenetre, ligne, detail, retour: titre(), demandes, verifie, garde: JSON.stringify(controles()) === JSON.stringify(verifie) && dit($('#sheet-body .touche')) === ligne, carte: surCarte };
  }
  await clic('.touche');
  if (parcours === 'panne') { await jusqua(() => $('#impact-vue .empty')); return { ligne: lignes()[0], dit: dit($('#impact-vue')) }; }
  await jusqua(() => $('.tou-dit'));
  if (parcours === 'detail') {
    return { titre: titre(), dit: dit($('.tou-dit')), composants: tous('.tou-pli summary').map(dit), fichiers: [...$('.tou-pli').querySelectorAll('.tou-ligne')].map((x) => [dit(x), x.disabled]), chemin: [...tous('.tou-pli')[2].querySelectorAll('li')].map(dit),
      doute: [...tous('.tou-pli')[3].querySelectorAll('li')].map(dit), encore: dit($('.tou-doute')), notes: tous('.bloc').pop().querySelectorAll('.note').length, savoir: dit(tous('.bloc').pop()), sans: dit([...tous('.bloc')[2].children].pop()), images: images() };
  }
  const suite = [], voir = async (chemin) => { tous('button.tou-ligne').find((x) => x.dataset.chemin === chemin).click(); await jusqua(() => $('.fullsha') && dit($('.fullsha')) === chemin); suite.push(titre()); };
  tous('.tou-pli')[0].open = true;
  await voir(BASE);
  const vu = { blocs: tous('.bloc').map(dit), github: $('#sheet-foot a').getAttribute('href') };
  await voir(FILE);
  Object.assign(vu, { hostile: tous('.bloc').map(dit), puces: tous('#impact-vue .chips .chip').map(dit), dossier: $('div.tou-ligne') && dit($('div.tou-ligne')), images: images() });
  await clic('[data-impact="retour"]');
  await jusqua(() => $('.fullsha'));
  suite.push(titre());
  await clic('[data-impact="retour"]');
  suite.push(titre());
  vu.ouvert = tous('.tou-pli')[0].open;
  await voir('main.go');
  vu.go = dit($('#impact-vue'));
  await clic('[data-impact="retour"]');
  await clic('[data-impact="retour"]');
  suite.push(titre());
  return { ...vu, suite, demandes };
});
