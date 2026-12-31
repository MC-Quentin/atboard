// Se déplacer dans la page : ses cinq vues, le chemin de fenêtre en fenêtre, « Retour » et les adresses (page_faux.cjs, dont l'historique
// est celui d'un onglet). Lancé par test_page_vues.py : parcours, puis une adresse.
const path = require('path'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3], fragment = process.argv[4] || '', { A, B } = projet, RACINE = 'https://dev.example.org/';
const demandes = projet.demandes(), donnees = parcours === 'attendent' ? demandes.donnees : projet.donnees();
Object.assign(donnees, projet.ajouts(), { finies: { nombre: 1, pr: {}, commits: {} }, livraison: { attente: 2, prs: 2, titres: ['Tri', 'Export'], production: ['site 1.4.1'] } });
if (parcours === 'lecteur') donnees.moi = { proprietaire: false };
if (parcours === 'attendent') donnees.outil = { etat: 'attente', date: donnees.genere, fusions: [{ numero: 12, titre: 'fix: le tri' }] };

const repondre = (url) => {
  if (url.endsWith('/donnees')) return rendre(donnees);
  if (url === '/traitements.json') return rendre(projet.traitements());
  if (url.includes('/conversation/')) return rendre(projet.echanges());
  if (url.endsWith('/connexions')) return rendre({ comptes: [] });
  return rendre({});
};
// La page rechargée au milieu de son chemin : l'onglet garde ses étapes, et leur état (parcours.js).
const PASSE = [{ etat: { rang: 0, vue: 'accueil', fond: 0, fenetre: false }, url: RACINE }, { etat: { rang: 1, vue: 'travaux', fond: 1, fenetre: false }, url: `${RACINE}#travaux` },
  { etat: { rang: 2, vue: 'travaux', fond: 1, fenetre: true, hauts: [640] }, url: `${RACINE}#ouvrir=${B}` }];

finir(async () => {
  const { window, $, clic, retour, module } = await ouvrir(page, repondre, { donnees, adresse: RACINE + fragment, ...(parcours === 'recharge' ? { passe: PASSE } : {}) }), { document, history } = window;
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
