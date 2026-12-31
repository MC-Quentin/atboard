// Ce que touche une PR dans la vraie page (page_faux.cjs) : la ligne d'une carte et des deux fenêtres, le détail, un fichier dans l'explorateur et le retour. Lancé par
// test_page_impact.py : parcours.
const path = require('path'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3], PIEGE = '<img src=x>', NOM = `tache/${projet.B}`;
const donnees = projet.donnees(), pr = donnees.branches[1].pr, demandes = [], vus = [];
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
  controles: [],
  non_lus: [{ langue: 'Go', ici: 1, depot: 4 }, { langue: 'Rust', ici: 0, depot: 2 }]
};
// Deux contrôles à faire à la main : l'un coché sur une version d'avant, l'autre jamais.
const MAIN = [{ cle: 'main-1', nom: `Essai ${PIEGE}`, composants: ['api', 'taches'], fait: null, avant: true }, { cle: 'main-2', nom: 'Temps de chargement', composants: ['api'], fait: null, avant: false }], coches = [];
if (parcours === 'main') { DETAIL.controles = MAIN; donnees.branches[1].pr.verifications = MAIN.map((c) => projet.controle(c.cle, c.nom, 'non_fait', 'à faire à la main')); }
let attentes = parcours === 'attente' ? 1 : 0;
const repondre = (url, opts) => {
  const route = url.split('/__versions/')[1] || url;
  if (url === '/traitements.json') return rendre(projet.traitements());
  if (route === 'donnees') return rendre(donnees);
  if (route.startsWith('explorateur/fichier?')) { const dit = new URLSearchParams(route.split('?')[1]); vus.push(dit.get('tete'), dit.get('chemin')); return rendre({ chemin: dit.get('chemin'), commit: pr.tete, etat: 'texte', octets: 3, texte: PIEGE, change: null }); }
  if (!route.startsWith('impact/')) return rendre({});
  const [quoi, dit] = route.slice(7).split('?'), demande = new URLSearchParams(dit);
  demandes.push(quoi);
  if (quoi === 'cocher') {
    const x = JSON.parse(opts.body);
    coches.push(x);
    return x.cle === 'main-2' ? rendre({ erreur: 'relis la PR' }, 400) : rendre({ controles: [{ ...MAIN[0], fait: x.fait ? donnees.genere : null, avant: false }, MAIN[1]] });
  }
  if (parcours === 'panne') return quoi === 'resumes' ? rendre({ resumes: { [pr.tete]: null }, attend: [] }) : rendre({ erreur: "le dépôt ne se lit pas pour l'instant" }, 500);
  if (quoi === 'resumes') return rendre(attentes-- > 0 ? { resumes: {}, attend: demande.get('tetes').split(',') } : { resumes: { [pr.tete]: RESUME }, attend: [] });
  if (quoi === 'detail') return demande.get('tete') === pr.tete ? rendre(DETAIL) : rendre({ erreur: 'inconnu' }, 404);
  return rendre({ erreur: 'inconnu' }, 404);
};

finir(async () => {
  const { window, $, clic, retour } = await ouvrir(page, repondre), { document } = window;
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
    await retour();
    return { fenetre, ligne, detail, retour: titre(), demandes, verifie, garde: JSON.stringify(controles()) === JSON.stringify(verifie) && dit($('#sheet-body .touche')) === ligne, carte: surCarte };
  }
  await clic('.touche');
  if (parcours === 'panne') { await jusqua(() => $('#impact-vue .empty')); return { ligne: lignes()[0], dit: dit($('#impact-vue')) }; }
  await jusqua(() => $('.tou-dit'));
  if (parcours === 'detail') {
    return { titre: titre(), dit: dit($('.tou-dit')), composants: tous('.tou-pli summary').map(dit), fichiers: [...$('.tou-pli').querySelectorAll('.tou-ligne')].map((x) => [dit(x), x.disabled]), chemin: [...tous('.tou-pli')[2].querySelectorAll('li')].map(dit),
      doute: [...tous('.tou-pli')[3].querySelectorAll('li')].map(dit), encore: dit($('.tou-doute')), notes: tous('.bloc').pop().querySelectorAll('.note').length, savoir: dit(tous('.bloc').pop()), sans: dit([...tous('.bloc')[2].children].pop()), images: images() };
  }
  if (parcours === 'main') {
    const etat = () => [tous('#impact-main .part').map(dit), tous('#impact-main input').map((x) => x.checked)];
    const cocher = async (i, mis) => { const x = tous('#impact-main input')[i], n = coches.length; x.checked = mis; x.dispatchEvent(new window.Event('change', { bubbles: true })); await jusqua(() => coches.length > n && !tous('#impact-main input')[i].disabled); };
    const out = { ligne: lignes()[0], avant: etat(), images: images() };
    await cocher(0, true);
    out.faite = etat();
    await cocher(1, true);
    out.refusee = [etat()[1], dit($('#sheet-err span'))];
    return { ...out, coches: coches.map((x) => ({ ...x, tete: x.tete === pr.tete })), numero: pr.numero };
  }
  const suite = [];
  tous('.tou-pli')[0].open = true;
  tous('button.tou-ligne').find((x) => x.dataset.chemin === FILE).click();
  await jusqua(() => $('.ex-texte'));
  suite.push(titre());
  const pieges = images();
  await retour();
  suite.push(titre());
  const { open } = tous('.tou-pli')[0];
  return { suite, premiere: $('#sheet-retour').hidden, demande: vus, tete: pr.tete, images: pieges, ouvert: open };
});
