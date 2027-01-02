// L'accueil : une ligne par tâche, et où mène chaque ligne (page_faux.cjs). Lancé par test_page_accueil.py : parcours.
const path = require('path'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3], donnees = projet.donnees(), [a, b] = donnees.branches, T = donnees.genere;
const repos = (x, plus) => Object.assign(x.tache, { session: true, conversation: { etat: 'attend', joignable: true, question: null, extrait: null, ...plus } });
const autre = (nom, plus, tache = {}) => { const x = { ...structuredClone(a), nom: `tache/${nom}`, ...plus }; Object.assign(x.tache, { nom, titre: nom, ...tache }); donnees.branches.push(x); return x; };
const tourne = [{ composant: 'site', version: '1.4.2', date: T - 86400 }], livraison = (plus) => ({ attente: 2, prs: 2, titres: ['feat(liste): tri', 'Autre'], production: ['site 1.4.2'], tourne, ...plus });

if (parcours === 'tout') { // une question, une PR à décider, un changement à poser, un brouillon à essayer, une tâche au travail, une finie
  repos(autre('question', {}), { question: '<b>Rouge</b> ou bleu' });
  repos(autre('poser', {}));
  const essai = autre('essai', { a_essayer: true });
  repos(essai);
  essai.pr = { ...structuredClone(b.pr), numero: 45, titre: 'feat: essai', brouillon: true, fusionnable: false, ci: 'attente' };
  repos(autre('finie', { avance: 0 }));
  projet.jugee(b);
  donnees.livraison = livraison();
}
if (parcours === 'rien') donnees.branches = [];
if (parcours === 'beaucoup') { for (let i = 1; i < 5; i++) autre(`travail-${i}`, { date: i }); donnees.branches = donnees.branches.filter((x) => x !== b); }
if (['tri', 'tri-garde', 'tri-inconnu'].includes(parcours)) { // dix tâches aux commits frais ; une discutée à l'instant, rien de commité : `date` est celle de main
  const arretee = (dernier) => ({ etat: 'arretee', joignable: false, question: null, extrait: null, dernier });
  for (let i = 1; i < 11; i++) autre(`travail-${i}`, { avance: 1, date: T - 3600 * i }, { session: false, cree: T - 86400 - i, conversation: arretee(T - 90000) });
  autre('fil', { avance: 0, date: T - 90 * 86400, parcours: { genre: 'changement', nom: 'Petit changement', etape: 'Travail à commiter', suite: 'Poser sur main', geste: null, part: null } }, { session: false, cree: T - 2 * 86400, conversation: arretee(T - 60) });
  a.tache.cree = T - 3 * 86400; // au travail : devant, même si son dernier message date
  a.tache.conversation.dernier = T - 7200;
}
if (parcours === 'lecteur') donnees.moi.proprietaire = false;
if (parcours === 'publie') donnees.publication = { derniere: '0.1.0', nombre: 3, branches: 3, titres: ['Neuf <i>'], commit: 'f'.repeat(40), tests: 'echec', choix: {} };
if (parcours === 'accord') donnees.livraison = livraison({ operation: { id: 'x-1', etat: 'accord', reserves: ['pas essayée'] }, tourne: [{ composant: 'api', doute: 'deux dires' }] });
if (parcours === 'demande') { // l'accord d'une livraison que mène une tâche : sa ligne, et pas deux
  donnees.livraison = livraison({ operation: { id: 'x-1', etat: 'accord', reserves: ['pas essayée'] } });
  repos(autre('maj', {}, { livraison: { id: 'x-1', etat: 'accord' } }), { question: 'Je bascule le site' });
}
if (parcours === 'route') donnees.livraison = livraison({ attente: null, operation: { id: 'x-1', etat: 'echouee' } });
if (parcours === 'livrees') for (const [nom, etat, avance, reste] of [['faite', 'reussie', 0], ['ratee', 'echouee', 0], ['retenue', 'reussie', 0, { pourquoi: '1 fichier modifié, pas commité', geste: 'voir' }], ['notes', 'reussie', 1, { pourquoi: '1 commit pas sur main', geste: 'poser' }]]) repos(autre(nom, { avance }, { livraison: { id: nom, etat, reste } }));
if (parcours === 'rangees') { // tout leur travail est dans la branche principale (atboard/taches/finies.py) : l'une part seule, une autre est retenue, la dernière est à un autre que lui
  const libre = { par: 'PR #7 fusionnée', numero: 7, pourquoi: null, quoi: null, geste: 'terminer' };
  repos(autre('seule', { type: 'fusionnee' }, { finie: libre }));
  repos(autre('gardee', { type: 'dans_main', avance: 0 }, { finie: { ...libre, par: 'tout est déjà sur main', pourquoi: '1 fichier modifié, pas commité', quoi: "demande-lui d'y renoncer, ou d'ouvrir une PR", geste: 'voir' } }));
  autre('ancienne', { type: 'fusionnee' });
}
if (parcours === 'dites') Object.assign(b.pr, { relecture: { a_jour: false, sha: 'e'.repeat(40), relecteur: 'codex', tours: 1, relecteurs: {}, bloquantes: 1, importantes: 0, mineures: 0, resolues: [], remarques: [{ id: 'R1', gravite: 'bloquant', titre: "L'ordre saute", texte: '', ou: '', statut: 'nouveau', corrige: true, en_cours: null }] },
  verifications: [projet.controle('ci', 'CI', 'reussi', 'réussie sur cette version'), projet.controle('corrections', 'Corrections', 'declare', "l'agent dit avoir corrigé 1 remarque", '1 correction seulement déclarée'), projet.controle('essai', 'Ton essai', 'non_fait', 'aucun essai noté', 'pas essayée')] });
if (parcours === 'dites') projet.jugee(b);

finir(async () => {
  const repondre = (url) => (url.endsWith('/donnees') ? rendre(donnees) : url === '/traitements.json' ? rendre(projet.traitements()) : rendre({}));
  const { window, $, clic } = await ouvrir(page, repondre, { garde: { 'atboard-tri-travaux': { 'tri-garde': 'nom', 'tri-inconnu': 'toString' }[parcours] || '' }, installation: (I) => { if (parcours === 'sans' || parcours === 'lecteur') { I.app = ''; I.branche = 'stable'; } I.validation = !['rien', 'sans'].includes(parcours); I.modules.apercu = !['rien', 'sans'].includes(parcours); } });
  await souffle(20);
  const dit = (el) => (el ? el.textContent.replace(/[\s\u00a0\u202f]+/g, ' ').trim() : null), tous = (s, el = window.document) => [...el.querySelectorAll(s)];
  const lignes = () => tous('#encours .ligne-tache').filter((x) => !x.hidden).map((x) => dit(x.querySelector('.title')));
  const vu = { lignes: lignes(), etats: tous('.etat-travail').map(dit), production: dit($('#accueil')), branche: dit($('#branche')),
    appel: dit($('#barre [data-aller="travaux"] i')), raccourcis: tous('#raccourcis button').map(dit), creation: !$('#new-task').hidden,
    injecte: !!$('#accueil b b, #accueil i, .extrait-demande b'), premier: tous('[data-widget]').find((w) => w.querySelector('.corps').firstChild)?.dataset.widget,
    titres: tous('#encours h2').map(dit), finies: tous('.finie-ici b').map(dit), dites: tous('.finie-ici').map((x) => [dit(x.querySelector('small')), dit(x.querySelector('.btn'))]) };
  const titre = () => dit($('#sheet-title')), toucher = async (s) => { await clic(s); await souffle(20); return titre(); };
  if (parcours === 'tout') {
    vu.essai = tous('.ligne-tache[data-branch="tache/essai"] .actions .btn').map(dit);
    vu.question = dit($('.extrait-demande'));
    vu.reserves = tous('.reserves').map(dit);
    await clic('#a-traiter');
    vu.filtre = lignes();
    const chercher = (texte) => {
      const el = $('#chercher-travail');
      el.value = texte;
      el.dispatchEvent(new window.Event('input', { bubbles: true }));
      return lignes();
    };
    vu.cherche = [chercher('#45'), chercher('TRI-COLONNES'), chercher('export'), dit($('#resultats'))];
    await clic('#a-traiter');
    vu.retrouve = lignes();
    $('.progression').open = true;
    donnees.branches[0].avance++;
    await clic('#refresh');
    await souffle(30);
    vu.relu = [lignes(), $('.progression').open];
    chercher('');
    vu.mene = {};
    for (const [quoi, sel] of Object.entries({ question: '[data-onglet="conversation"][data-nom="tache/question"]', fusionner: '[data-merge]', poser: '[data-poser]', essai: '[data-valider]', encours: '[data-branch="tache/export-csv"] .intitule', livrer: '[data-livrer="ouvrir"]' })) {
      vu.mene[quoi] = await toucher(quoi === 'livrer' ? '#accueil ' + sel : '#encours ' + sel);
    }
  }
  if (parcours.startsWith('tri')) vu.tri = $('#trier').value;
  if (parcours === 'tri') {
    vu.tris = {};
    const ligne = $('.ligne-tache'), depliee = ligne.dataset.branch;
    ligne.querySelector('.progression').open = true;
    for (const quoi of ['activite', 'recentes', 'anciennes', 'nom']) {
      $('#trier').value = quoi;
      $('#trier').dispatchEvent(new window.Event('change', { bubbles: true }));
      vu.tris[quoi] = lignes();
    }
    vu.deplie = $(`.ligne-tache[data-branch="${depliee}"]`).querySelector('.progression').open;
    vu.garde = window.localStorage.getItem('atboard-tri-travaux');
  }
  if (parcours === 'livrees') vu.mene = await toucher('.finie-ici [data-poser]');
  if (parcours === 'rangees') { await clic('[data-terminer="tache/seule"]'); vu.fiche = [titre(), tous('.msg').map(dit).at(-1)]; }
  if (parcours === 'dites') {
    const carte = $(`.card[data-branch="${b.nom}"]`);
    Object.assign(vu, { etapes: tous('.avance li', carte).map(dit), bilan: tous('.bilan span', carte).map(dit), reserves: dit(carte.querySelector('.reserves')) });
    await clic('.reserves');
    vu.fiche = tous('#sheet-body .controle').map(dit);
  }
  return vu;
});
