// La bande des visualisations : ce qu'elle montre d'origine, ce que son « + » ajoute, range et retire, et les graphiques (page_faux.cjs).
// Ce petit DOM ne mesure rien : le défilement lui-même ne se voit que dans un navigateur. Lancé par test_page_bandeau.py : parcours, garde.
const path = require('path'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3], garde = JSON.parse(process.argv[4] || 'null');
let muet = false; // le service ne répond plus
const CLE = 'atboard-visualisations', MACHINE = 'atboard-versions-machine', donnees = projet.comptes(), T = Math.floor(Date.now() / 1000), demandes = [];
if (parcours === 'lecture_seule') donnees.moi = { ...donnees.moi, proprietaire: false };
const jour = (n) => { const d = new Date(T * 1000); d.setDate(d.getDate() - n); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; };
const usage = { jour: jour(0), releve: T, jours: { principal: { [jour(0)]: { taches: [2e6, 30], autres: [1e6, 10] }, [jour(3)]: { taches: [1e6, 20] }, [jour(20)]: { taches: [9e6, 900] } } } };
// Un point sur quatre manque au début : le service ne tournait pas.
const courbe = { pas: 21600, fin: T - 100, processeur: [null, 20, 40, 60], memoire: [null, 50, 50, 70], maintenant: [80, 72] };
const repondre = (url) => {
  demandes.push(url);
  return rendre(url.endsWith('/donnees') ? (muet ? null : donnees) : url === '/traitements.json' ? projet.traitements() : url === '/traitements.json?courbe=1' ? { v: 1, t: T, courbe } : url.endsWith('/usage') ? usage : {});
};
const dit = (el) => (el ? el.textContent.replace(/[\s\u00a0\u202f]+/g, ' ').trim() : null);

finir(async () => {
  const { window, $, clic } = await ouvrir(page, repondre, { garde: garde && { [CLE]: JSON.stringify(garde), ...(parcours === 'deroulee' && { [MACHINE]: '1' }) } });
  await souffle(30);
  const { document } = window, tous = (s) => [...document.querySelectorAll(s)];
  const cases = () => [...$('#vues').children].map((x) => x.dataset.visu || x.dataset.bande), retenu = () => JSON.parse(window.localStorage.getItem(CLE));
  const lignes = (geste) => tous(`#sheet-body [data-bande="${geste}"]`).map((x) => x.dataset.id), touche = (geste, id) => clic(`#sheet-body [data-bande="${geste}"][data-id="${id}"]`);
  const combien = (bout) => demandes.filter((x) => x.endsWith(bout)).length;
  if (parcours === 'origine') {
    const vu = { cases: cases(), charge: dit($('[data-visu="charge"]')), traits: tous('[data-visu="charge"] path').map((x) => x.getAttribute('d')), usage: combien('/usage'), glisse: tous('.glisse').map((x) => x.hidden) };
    await clic('[data-bande="ouvrir"]');
    Object.assign(vu, { offertes: lignes('ajouter'), ici: lignes('retirer'), eteints: tous('#sheet-body button').filter((x) => x.disabled).map((x) => [x.dataset.bande, x.dataset.id]) });
    await clic('#refresh');
    await souffle(20);
    return { ...vu, courbes: combien('?courbe=1') }; // relue une fois par minute, pas à chaque dessin
  }
  if (parcours === 'relu') return { cases: cases() };
  if (parcours === 'lecture_seule') { await clic('[data-bande="ouvrir"]'); return { cases: cases(), offertes: lignes('ajouter'), usage: combien('/usage') }; }
  if (parcours === 'ajouter') {
    await clic('[data-bande="ouvrir"]');
    await souffle(20); // la fiche est ouverte pour de bon
    const ouverte = $('#sheet-root').classList.contains('open');
    await touche('ajouter', 'limites-principal');
    const vu = { cases: cases(), fiche: [ouverte, $('#sheet-root').classList.contains('open')], dit: dit($('#toast')), limites: $('[data-visu="limites-principal"] button').getAttribute('aria-label') };
    await clic('[data-bande="ouvrir"]');
    await touche('ajouter', 'usage-principal');
    await souffle(20);
    const barres = tous('[data-visu="usage-principal"] .barres i').map((x) => x.getAttribute('style'));
    Object.assign(vu, { usage: dit($('[data-visu="usage-principal"]')), barres: [barres.length, barres.at(-1), barres.at(-4), barres[0]], retenu: retenu() });
    await clic('[data-visu="limites-principal"] button');
    vu.deroule = [!!$('#compte').firstChild, tous('#vues [aria-expanded="true"]').map((x) => x.parentNode.dataset.visu)];
    await clic('[data-visu="usage-principal"] button');
    vu.volet = dit($('#sheet-tabs [aria-pressed="true"]'));
    return vu;
  }
  if (parcours === 'ranger') {
    await clic('[data-visu="compte-second"] button');
    await clic('[data-bande="ouvrir"]');
    await touche('descendre', 'compte-principal');
    const vu = { descendue: cases(), clavier: [document.activeElement.dataset.bande, document.activeElement.dataset.id] };
    await touche('monter', 'compte-principal');
    vu.remontee = cases();
    vu.avant = !!$('#compte').firstChild;
    await touche('retirer', 'compte-second');
    vu.apres = [!!$('#compte').firstChild, cases(), lignes('ajouter').includes('compte-second')];
    vu.retenu = retenu();
    for (const id of ['compte-principal', 'compte-codex', 'machine', 'charge']) await touche('retirer', id);
    return { ...vu, vide: cases() };
  }
  if (parcours === 'coupure' || parcours === 'deroulee') { // la machine retirée de la bande : touchée pendant une coupure, ou restée déroulée d'avant
    const etat = () => [cases()[0], !!$('#machine').firstChild, window.localStorage.getItem(MACHINE)], vu = { ouverte: etat() };
    muet = true;
    await clic('#refresh');
    await souffle(20);
    if (parcours === 'coupure') await clic('[data-visu="machine"] button');
    vu.coupee = etat();
    muet = false;
    await clic('[data-act="recharger"]');
    await souffle(20);
    return { ...vu, revenue: etat() };
  }
  if (parcours === 'charge') { // le grand graphique : au doigt, au clavier, et ses chiffres
    await clic('[data-visu="charge"] button');
    const plan = $('#charge .plan'), touches = (key) => { plan.dispatchEvent(new window.KeyboardEvent('keydown', { bubbles: true, cancelable: true, key })); return dit($('#charge .infobulle')).replace(/^\d\d:\d\d ?/, ''); };
    const vu = { deroule: [!!$('#machine').firstChild, tous('#vues [aria-expanded="true"]').map((x) => x.parentNode.dataset.visu)], cache: $('#charge .infobulle').hidden, dernier: touches('ArrowLeft'), avant: touches('ArrowLeft'), chiffres: tous('#charge tbody tr').map((x) => dit(x).replace(/^\d\d:\d\d ?/, '')) };
    plan.getBoundingClientRect = () => ({ left: 0, width: 100 });
    plan.dispatchEvent(new window.Event('pointermove', { bubbles: true, pointerType: 'mouse', clientX: 50 }));
    vu.pointe = dit($('#charge .infobulle')).replace(/^\d\d:\d\d ?/, '');
    document.body.dispatchEvent(new window.Event('pointermove', { bubbles: true, pointerType: 'mouse' }));
    vu.quitte = $('#charge .infobulle').hidden;
    await clic('[data-visu="charge"] button');
    return { ...vu, replie: $('#charge').innerHTML };
  }
  throw new Error(`parcours inconnu : ${parcours}`);
});
