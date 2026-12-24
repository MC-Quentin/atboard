// La grille de la page : la place et la taille de chaque widget selon l'écran, et le rangement qu'on en fait (page_faux.cjs). Ce
// petit DOM ne mesure rien : une hauteur qui compte est posée à la main. Lancé par test_page_grille.py : parcours, largeur.
const path = require('path'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3], largeur = +process.argv[4], garde = JSON.parse(process.argv[5] || 'null');
const CLE = 'atboard-widgets', donnees = projet.comptes();
donnees.outil = parcours === 'attente' ? { etat: 'attente', date: donnees.genere, fusions: [{ numero: 12, titre: 'fix: le tri' }] } : { etat: 'a_jour', date: donnees.genere };
if (parcours === 'maj') donnees.livraison = { attente: 1, prs: 1, titres: ['Le tri'], production: ['site 1.0.0'] };
if (parcours === 'apercu') donnees.apercu = { etat: 'pret', sha: donnees.branches[0].tete, libelle: 'Export', adresse: '1.2.3.4' };
let muet = false; // le service ne répond plus
const repondre = (url) => rendre(muet && url.endsWith('/donnees') ? null : url.endsWith('/donnees') ? donnees : url === '/traitements.json' ? projet.traitements() : url.endsWith('/connexions') ? { comptes: [] } : {});

finir(async () => {
  const { window, $, clic } = await ouvrir(page, repondre, { garde: garde && { [CLE]: JSON.stringify(garde) }, installation: (I) => {
    Object.assign(globalThis.window, { innerWidth: largeur, innerHeight: 900 });
    I.modules.apercu = parcours === 'apercu';
    I.modules.outil = parcours !== 'sans_outil';
    if (parcours === 'carres') { // `garde` : combien de comptes, en plus de la machine
      I.codex = { ...I.codex, actif: false };
      I.comptes = Object.fromEntries(Array.from({ length: garde }, (_, i) => [`c${i}`, { ...Object.values(I.comptes)[0], nom: `Compte ${i}` }]));
      donnees.agents.comptes = Object.fromEntries(Object.keys(I.comptes).map((c) => [c, { sessions: 0, capacite: 2, serveur: true }]));
    }
  } });
  await souffle(20);
  const { document } = window, tous = (s) => [...document.querySelectorAll(s)], caseDe = (id) => $(`[data-widget="${id}"]`), montrees = () => tous('[data-widget]').filter((w) => $(`[data-widget="${w.dataset.widget}"] .corps`).firstChild);
  // Chaque case montrée : son widget, sa taille, sa première colonne et sa largeur ; « boîte » si elle défile chez elle.
  const vue = () => montrees().map((w) => [w.dataset.widget, w.dataset.taille, +w.style.getPropertyValue('--col'), +w.style.getPropertyValue('--large'), ...(w.classList.contains('boite') ? ['boîte'] : [])]);
  const retenu = () => JSON.parse(window.localStorage.getItem(CLE)), recaler = () => window.dispatchEvent(new window.Event('resize'));
  const mesurer = (id, px) => Object.defineProperty($(`[data-widget="${id}"] .corps`), 'offsetHeight', { value: px, configurable: true }), lignes = (id) => +caseDe(id).style.getPropertyValue('--lignes');
  const deroule = () => { const d = $('#deroule'), v = (n) => +d.style.getPropertyValue(n); return [d.previousElementSibling.dataset.widget, v('--col'), v('--large')]; };
  const ouvrirRangement = async () => { await clic('#reglages'); await clic('[data-act="organiser"]'); };
  const doigt = (type, cible, sous, pointerType = 'touch') => { document.elementFromPoint = () => sous; cible.dispatchEvent(new window.Event(type, { bubbles: true, cancelable: true, pointerType, clientX: 0, clientY: 0 })); };

  recaler(); // dans un navigateur, l'arrivée des données suffit (ResizeObserver)
  if (['origine', 'sans_outil', 'attente', 'maj', 'apercu', 'relu'].includes(parcours)) return { vue: vue(), widgets: tous('[data-widget]').map((w) => [w.dataset.widget, w.getAttribute('aria-label')]), cols: $('#grille').style.getPropertyValue('--cols') };
  if (parcours === 'deroule') { // un compte déroulé
    const avant = vue();
    const vus = [];
    for (const quoi of ['[data-compte="principal"]', '[data-compte="codex"]', '[data-act="machine"]']) { await clic(quoi); vus.push(deroule()); }
    Object.defineProperty($('#deroule .corps'), 'offsetHeight', { value: 600 });
    recaler();
    return { avant, vus, apres: vue(), lignes: +$('#deroule').style.getPropertyValue('--lignes') };
  }
  if (parcours === 'droite') { // la machine rangée tout à droite
    await clic('[data-act="machine"]');
    return { vue: vue(), ou: deroule() };
  }
  if (parcours === 'panne') { // sans données, la machine reste, seule au-dessus ; elles reviennent, elle reprend sa case
    const ou = () => [caseDe('machine').parentNode.id, $('#deroule').parentNode.id, $('#avant').hidden, $('#content').hidden], avant = ou();
    muet = true;
    await clic('#refresh');
    await souffle(20);
    const pendant = [...ou(), !!$('#machine').firstChild];
    muet = false;
    await clic('[data-act="recharger"]');
    await souffle(20);
    return { avant, pendant, apres: ou(), vue: vue() };
  }
  if (parcours === 'hauteurs') { // le contenu, arrondi aux lignes ; deux petits de front ont la même hauteur
    mesurer('compte-principal', 84); mesurer('main', 60); mesurer('outil', 130); mesurer('encours', 5000);
    recaler();
    return Object.fromEntries(['compte-principal', 'machine', 'main', 'outil', 'encours', 'arbre', 'historique'].map((id) => [id, lignes(id)]));
  }
  if (parcours === 'bande') { // au-dessus d'une des listes, une case plus haute que les autres ; puis plus rien ne dépasse
    const hauts = (...px) => ['encours', 'arbre', 'historique'].forEach((id, i) => Object.defineProperty(caseDe(id), 'offsetTop', { value: px[i], configurable: true })), rangs = () => ['encours', 'arbre', 'historique'].map((id) => caseDe(id).style.getPropertyValue('--rang'));
    hauts(96, 96, 192);
    recaler();
    const inegales = rangs();
    hauts(96, 96, 96);
    recaler();
    return { inegales, egales: rangs() };
  }
  if (parcours === 'carres') {
    const telephone = vue();
    window.innerWidth = 800;
    recaler();
    const tablette = vue();
    window.innerWidth = 1440;
    recaler();
    return { telephone, tablette, ordinateur: vue() };
  }
  if (parcours === 'ecrans') { // la fenêtre change de largeur : chaque écran a son rangement
    const suite = [vue()];
    for (const l of [800, 390, largeur]) { window.innerWidth = l; recaler(); suite.push(vue()); }
    return { suite };
  }
  await ouvrirRangement();
  const vu = { barre: !$('#rangement').hidden, inertes: tous('[data-widget] .corps').every((c) => c.inert), tailles: Object.fromEntries(montrees().map((w) => [w.dataset.widget, [...w.querySelectorAll('[data-vers]')].map((b) => b.dataset.vers + (b.getAttribute('aria-pressed') === 'true' ? '*' : '')).join(' ')])) };
  if (parcours === 'taille') {
    await clic('[data-de="historique"][data-vers="x"]');
    Object.assign(vu, { choisie: tous('[data-de="historique"][aria-pressed="true"]').map((b) => b.dataset.vers), retenu: retenu(), vue: vue() });
    await clic('[data-act="range"]');
    return { ...vu, fini: [$('#rangement').hidden, tous('.reglage').length, tous('[data-widget] .corps').some((c) => c.inert)] };
  }
  if (parcours === 'clavier') {
    const fleche = (key) => { const p = $('[data-prise="encours"]'); p.focus(); p.dispatchEvent(new window.KeyboardEvent('keydown', { bubbles: true, cancelable: true, key })); return [montrees().map((w) => w.dataset.widget), document.activeElement.dataset.prise, $('#toast').textContent]; };
    return { ...vu, avance: fleche('ArrowDown'), bout: fleche('ArrowDown')[0], recule: fleche('ArrowUp')[0], retenu: retenu() };
  }
  if (parcours === 'tirer') {
    const h = caseDe('historique'), c = caseDe('compte-principal'), m = caseDe('main'), ordre = () => tous('[data-widget]').map((w) => w.dataset.widget);
    doigt('pointerdown', $('[data-widget="historique"] .reglage'), h); // à côté de la poignée, un doigt fait défiler la page
    doigt('pointermove', h, c);
    doigt('pointerup', h, c);
    vu.acote = retenu();
    doigt('pointerdown', $('[data-prise="historique"]'), h);
    doigt('pointermove', h, c);
    vu.pendant = [ordre(), c.style.order, h.style.order, h.classList.contains('tenu')]; // le document, lui, n'a pas bougé
    doigt('pointermove', h, c); // le doigt n'a pas quitté la case : elle ne revient pas en arrière
    doigt('pointerup', h, m);
    Object.assign(vu, { apres: ordre(), retenu: retenu(), styles: [h.style.order, h.classList.contains('tenu')] });
    return vu;
  }
  if (parcours === 'origine_reprise') {
    await clic('[data-act="origine"]');
    return { ...vu, vue: vue(), retenu: retenu() };
  }
  throw new Error(`parcours inconnu : ${parcours}`);
});
