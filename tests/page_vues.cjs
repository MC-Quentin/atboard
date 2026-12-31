// Se déplacer dans la page : ses cinq vues, le chemin de fenêtre en fenêtre, « Retour » et les adresses (page_faux.cjs, dont l'historique
// est celui d'un onglet). Lancé par test_page_vues.py : parcours, puis une adresse.
const path = require('path'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3], fragment = process.argv[4] || '', { A, B } = projet, RACINE = 'https://dev.example.org/';
const demandes = projet.demandes(), donnees = parcours === 'attendent' ? demandes.donnees : projet.donnees();
Object.assign(donnees, projet.ajouts(), { finies: { nombre: 1, pr: {}, commits: {} }, livraison: { attente: 2, prs: 2, titres: ['Tri', 'Export'], production: ['site 1.4.1'] } });
if (parcours === 'lecteur') donnees.moi = { proprietaire: false };
if (parcours === 'attendent') donnees.outil = { etat: 'attente', date: donnees.genere, fusions: [{ numero: 12, titre: 'fix: le tri' }] };

if (parcours === 'etapes') { // un travail à commiter, une PR en CI, un agent qui demande, un autre au travail
  const [a, b] = donnees.branches, repos = (x, plus) => { x.tache.session = true; x.tache.conversation = { etat: 'attend', joignable: true, question: null, extrait: null, ...plus }; return x; };
  const autre = (nom, plus) => { const x = { ...structuredClone(a), nom: `tache/${nom}`, ...plus }; Object.assign(x.tache, { nom, titre: nom }); donnees.branches.push(x); return x; };
  const pas = (genre, nom, etape, suite, geste = null) => ({ genre, nom, etape, suite, geste, part: null });
  repos(autre('demande', { parcours: pas('changement', 'Petit changement', 'Travail à commiter', 'Poser sur main', 'Réponds à sa question') }), { question: 'Rouge ou bleu ?' });
  autre('travaille', { parcours: pas(null, null, "Travail de l'agent", 'Une réponse, un commit ou une PR') });
  Object.assign(repos(a), { avance: 0, parcours: pas('changement', 'Petit changement', 'Travail à commiter', 'Poser sur main', "Demande-lui de commiter ce qu'il a changé") });
  Object.assign(repos(b), { parcours: pas('developpement', 'Développement', 'CI', 'Fusion') });
  Object.assign(b.pr, { ci: 'en_cours', fusionnable: false });
}
const { T, sha } = projet, archivee = { nom: 'pourquoi', titre: 'Pourquoi ce tri ?', t: T - 900, compte: 'principal', rouvrable: true };
let rouverte = false;
if (parcours === 'archivee') donnees.finies = { nombre: 2, pr: {}, commits: {} };
if (parcours === 'livrees') { donnees.fusions[42].commit = sha('m14'); donnees.fusions[41].commit = sha('m13'); donnees.livraison.contenu = [{ composant: 'site', connu: true, manque: [sha('m14')] }]; }
const AJUSTES = [['pr.validation', 'Valider', true], ['taches.menage', 'Archiver après', 2], ['apercu.seul', "Préparer d'avance l'aperçu d'une PR", true], ['lab.actif', 'Allumé', false]];

const repondre = (url, opts) => {
  if (url.endsWith('/donnees')) return rendre(donnees);
  if (url.endsWith('/contexte/finies')) return rendre({ finies: [...(rouverte ? [] : [archivee]), { nom: 'autre', titre: 'Autre question', t: T - 1800 }] });
  if (url.endsWith('/contexte/fiche/pourquoi')) return rendre({ tache: 'pourquoi', genres: [], points: [], constats: [], fin: archivee });
  if (url.endsWith('/contexte/echanges/pourquoi')) return rendre({ messages: [], tronque: false });
  if (url.endsWith('/contexte/rouvrir') && opts) { rouverte = true; return rendre({ etat: 'rouverte' }); }
  if (url.endsWith('/conversation/pourquoi')) return rendre({ tache: 'pourquoi', etat: 'demarre', etape: 'worktree', messages: [] });
  if (url.endsWith('/projets')) return rendre({ projets: [], geste: null });
  if (url.endsWith('/ajustes')) return rendre({ ajustes: AJUSTES.map(([cle, nom, valeur]) => ({ cle, nom, valeur, source: 'defaut' })) });
  if (url === '/traitements.json') return rendre(projet.traitements());
  if (url.includes('/conversation/')) return rendre(projet.echanges());
  if (url.endsWith('/connexions')) return rendre({ comptes: [] });
  return rendre({});
};
// La page rechargée au milieu de son chemin : l'onglet garde ses étapes, et leur état (parcours.js).
const PASSE = [{ etat: { rang: 0, vue: 'accueil', fond: 0, fenetre: false }, url: RACINE }, { etat: { rang: 1, vue: 'travaux', fond: 1, fenetre: false }, url: `${RACINE}#travaux` },
  { etat: { rang: 2, vue: 'travaux', fond: 1, fenetre: true, hauts: [640] }, url: `${RACINE}#ouvrir=${B}` }];

finir(async () => {
  const { window, $, clic, retour, module } = await ouvrir(page, repondre, { donnees, adresse: RACINE + fragment, installation: (I) => { if (parcours.startsWith('reglages')) { Object.assign(I.modules, { apercu: true, apercu_gratuit: parcours === 'reglages-gratuit' }); I.lourds = parcours === 'reglages-gratuit' ? 2 : 1; } }, ...(parcours === 'recharge' ? { passe: PASSE } : {}) }), { document, history } = window;
  const calme = async () => { for (let i = 0; i < 10; i++) await souffle(2); }; // des tours, pas une durée : une étape sautée en demande deux, la machine chargée ou non
  await calme();
  const dit = (el) => (el ? el.textContent.replace(/[\s\u00a0\u202f]+/g, ' ').trim() : null), tous = (s) => [...document.querySelectorAll(s)];
  const ouverte = () => document.documentElement.classList.contains('fige');
  const ou = () => ({ adresse: window.location.href.replace(RACINE, ''), vue: $('#barre [aria-current]').dataset.aller, fenetre: ouverte() ? dit($('#sheet-title')) || dit($('#sheet-head')) : null, retour: ouverte() && !$('#sheet-retour').hidden, haut: window.scrollY });
  const cases = () => tous('#grille > [data-widget]').filter((w) => !w.hidden && w.querySelector('.corps').firstChild).map((w) => w.dataset.widget);
  const aller = (nom) => clic(`#barre [data-aller="${nom}"]`), reculer = async (n = -1) => { history.go(n); await calme(); return ou(); };
  const onglets = () => tous('#barre a').filter((a) => !a.hidden).map((a) => [a.getAttribute('aria-label'), dit(a.querySelector('i')), a.querySelector('i').hidden]);

  if (parcours === 'vues') {
    const vu = { depart: ou(), aller: [], titres: [], revient: [] };
    for (const [i, nom] of ['travaux', 'projet', 'versions', 'plus'].entries()) {
      window.scrollTo(0, 100 * (i + 1)); // où l'on en était dans celle qu'on quitte
      await aller(nom);
      vu.aller.push([ou(), cases()]);
      vu.titres.push(document.title);
    }
    await aller('plus'); // déjà là : aucune étape de plus
    vu.etapes = history.length;
    for (let i = 0; i < 4; i++) vu.revient.push(await reculer());
    vu.avance = await reculer(1);
    const nouvelOnglet = new window.MouseEvent('click', { bubbles: true, cancelable: true, ctrlKey: true });
    $('#barre [data-aller="plus"]').dispatchEvent(nouvelOnglet);
    return { ...vu, ailleurs: [ou().vue, nouvelOnglet.defaultPrevented] };
  }
  if (parcours === 'chemin') { // de la liste à une tâche, à un de ses fichiers, puis retour pas à pas ; et la croix, d'un coup
    const vu = {}, monter = async () => { await clic(`#encours [data-branch="tache/${B}"]`); await clic('#sheet-tabs [data-onglet="details"]'); $('#sheet-body').scrollTop = 220; const dans = ou(); await clic('#sheet-body [data-merge]'); return dans; };
    await aller('travaux');
    window.scrollTo(0, 700);
    vu.tache = await monter();
    vu.dessus = ou();
    await retour();
    vu.revenu = [ou(), $('#sheet-body').scrollTop, dit($('#sheet-tabs [aria-pressed="true"]'))];
    vu.ferme = await reculer();
    await monter();
    await clic('#sheet-root [data-close]');
    await calme();
    vu.croix = ou();
    vu.rouverte = await reculer(1);
    await clic('#sheet-root [data-close]');
    await clic('#barre [data-aller="projet"]'); // touché avant que le navigateur soit revenu
    await calme();
    vu.enchaine = [ou(), await reculer()];
    return vu;
  }
  if (parcours === 'partie') { // ce que montrait une étape n'existe plus : elle se saute
    await aller('travaux');
    await clic(`#encours [data-branch="tache/${A}"]`);
    await aller('versions');
    donnees.branches = donnees.branches.filter((b) => b.nom !== `tache/${A}`);
    await clic('#refresh');
    await calme();
    return { revenu: await reculer() };
  }
  if (parcours === 'etapes') { // la même tâche, dans l'accueil puis sur sa carte
    const lignes = (cle) => tous(`[data-reponse="${cle}"] .rep`).map((x) => [dit(x.querySelector('b')), dit(x.querySelector('small')), dit(x.querySelector('.mot'))]);
    const vu = { decision: lignes('decision'), encours: lignes('encours'), essai: lignes('essai'), onglet: onglets()[0][0] };
    await aller('travaux');
    vu.titre = dit($('#encours h2'));
    vu.cartes = Object.fromEntries(tous('#encours .card[data-branch]').map((c) => [c.dataset.branch, [...c.querySelectorAll('.parcours > div')].map(dit)]));
    vu.devant = tous('#encours .card.attend').map((c) => c.dataset.branch);
    return vu;
  }
  if (parcours === 'archivee') { // relue depuis « Travaux », un message la rouvre ; « Retour » rend la liste, puis la vue
    const vu = {}, liste = () => tous('.finie b').map(dit);
    await aller('travaux');
    window.scrollTo(0, 500);
    await clic('.finies');
    await calme();
    vu.liste = [ou(), liste()];
    await clic('[data-contexte="finie"][data-nom="pourquoi"]');
    await calme();
    vu.archive = ou();
    Object.assign($('#r-mot'), { value: 'Et par nom ?' }).dispatchEvent(new window.Event('input', { bubbles: true }));
    await clic('[data-contexte="rouvrir"]');
    await calme();
    vu.rouverte = [ou(), tous('.conv').map(dit).join().includes('Et par nom ?')];
    vu.revient = [await reculer(), liste()];
    vu.fin = await reculer();
    return vu;
  }
  if (parcours === 'livrees') { // ce qui est livré ou non se lit là où sont les PR passées
    await aller('versions');
    return { ici: ou(), dites: tous('[data-widget="historique"] .row.fusion .quoi').map(dit), cases: cases() };
  }
  if (parcours.startsWith('reglages')) { // de « Plus » aux réglages du projet, et retour
    await aller('plus');
    await clic('#reglages');
    await clic('[data-regler="volet"][data-volet="projets"]');
    await calme();
    return { ici: ou(), blocs: tous('#sheet-body [data-ajustes]').map((x) => [x.dataset.ajustes, dit(x.querySelector('label'))]), apercu: dit($('[data-ajustes="apercu"]').parentElement.querySelector('.note')), revient: await reculer() };
  }
  if (parcours === 'adresse') return { ...ou(), toast: dit($('#toast')) };
  if (parcours === 'lien') { // une adresse touchée ou tapée, la page déjà ouverte
    const vu = {}, taper = async (x) => { window.location.hash = x; await calme(); return ou(); };
    window.scrollTo(0, 300);
    vu.vue = await taper('#versions');
    vu.fenetre = await taper(`#ouvrir=${B}`);
    vu.dessus = await taper('#livraison');
    vu.inconnue = await taper('#ailleurs');
    vu.recule = [await reculer(), await reculer(), await reculer(), await reculer()];
    return vu;
  }
  if (parcours === 'recharge') {
    const vu = { ici: ou() };
    vu.dessous = await reculer();
    vu.accueil = await reculer();
    return vu;
  }
  if (parcours === 'cherche') { // une fenêtre s'ouvre pendant que la croix en ferme une : le chemin reste juste
    const { openBranch } = await module('fiche'), { closeSheet } = await module('fiche');
    openBranch(`tache/${B}`, 'details');
    closeSheet();
    openBranch(`tache/${A}`, 'details');
    await calme();
    return { ici: ou(), revenu: await reculer(), etapes: history.length };
  }
  return { ici: ou(), onglets: onglets(), cases: cases(), memoire: !!$('#memoire'), conso: !$('#conso').hidden, reglages: !$('#reglages').hidden };
});
