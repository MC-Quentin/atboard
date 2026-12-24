// Les réglages de la page, volet par volet, et le choix d'un compte pour une tâche (page_faux.cjs). Lancé par test_parametres.py : parcours.
const path = require('path'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3], envois = [];
const attendre = globalThis.setTimeout;
globalThis.setTimeout = (f, ms, ...x) => attendre(f, ms === 3000 ? 5 : ms, ...x); // le regard sur un geste en route : tout de suite
const comptes = [
  { id: 'principal', genre: 'claude', nom: 'Principal', sigle: 'Pri', connecte: true, offre: 'max', defaut: { modele: 'opus', effort: 'xhigh' }, en_cours: null },
  { id: 'gem', genre: 'gemini', nom: 'Gemini <b>', sigle: 'Gem', connecte: false, retirable: true, defaut: { modele: '', effort: '' }, en_cours: null },
  { id: 'mis', genre: 'mistral', nom: 'Mistral', sigle: 'Mis', connecte: false, commande: 'VIBE_HOME=/h/.vibe-mis vibe --setup', defaut: { modele: '', effort: 'low' }, en_cours: null },
  { id: 'github', genre: 'github', nom: 'GitHub', connecte: true, qui: 'moi', en_cours: null }];
const gpt = { id: 'codex', genre: 'chatgpt', nom: 'ChatGPT', sigle: 'GPT', connecte: true, defaut: { modele: 'gpt-6-sol', effort: '' }, en_cours: null };
const regles = { projets: [{ id: 'atboard', nom: 'Un', github: 'exemple/un', depot: '/srv/un', porte: true, retirable: false }, { id: 'deux', nom: 'Deux', github: 'exemple/deux', depot: '/srv/deux', porte: false, retirable: true }], geste: null, ici: 'atboard' };
const jours = { principal: { '2026-01-10': { taches: [3e6, 6], relectures: [1e6, 2] }, '2026-01-12': { taches: [1e6, 2.5], autres: [5e5, null] }, '2025-12-01': { taches: [9e9, 900] } }, gem: { '2026-01-12': { taches: [2e6, null] } } };
const outil = { etat: 'nouvelle', version: '0.1.0', commit: 'abcdef12', date: 1767225600, nombre: 3, titres: ['Neuf <i>', 'Autre'], plus_recente: '0.2.0', installee: true, par_le_projet: parcours === 'fixee', geste: null, publication: null, services: [{ nom: 'Page', etat: 'ok', depuis: 1767225600 }, { nom: 'Ménage', etat: 'echec', depuis: null }] };
const attente = { derniere: '0.1.0', nombre: 2, branches: 2, titres: ['Neuf', 'Autre'], commit: 'f'.repeat(40), tests: parcours === 'rouge' ? 'echec' : 'verts', choix: { corrective: '0.1.1', classique: '0.2.0', principale: '1.0.0' } };
if (['publier', 'rouge'].includes(parcours)) Object.assign(outil, { etat: 'a_jour', plus_recente: '', publication: attente });
let refusee = false; // la première publication : main a changé

const repondre = (url, opts) => {
  const corps = opts && opts.body ? JSON.parse(opts.body) : null, route = url.split('/').at(-1);
  if (corps) envois.push([route, corps]);
  if (route === 'donnees') { const d = projet.comptes(); d.nouveaute = !['usage', 'depassee'].includes(parcours); if (parcours === 'depassee') d.version = '9.9.9'; if (parcours === 'defaut') d.modeles = { principal: ['fable', 'opus', 'haiku'], codex: ['gpt-6-sol', 'gpt-6-luna'] }; return rendre(d); }
  if (url === '/traitements.json') return rendre(projet.traitements());
  if (route === 'connexions') return rendre({ comptes: parcours === 'defaut' ? [...comptes, gpt] : comptes });
  if (route === 'usage') return rendre({ jour: '2026-01-12', releve: 1768200000, jours });
  if (route === 'outil') {
    const g = outil.geste;
    if (g && g.etat === 'en_cours') { g.vu += 1; if (g.vu === 2) return Promise.reject(new Error('coupé')); if (g.vu > 3) Object.assign(g, parcours === 'ratee' ? { etat: 'echec', raison: "la page ne répond pas ; l'ancienne version est toujours en service" } : { etat: 'ok' }); }
    return rendre(outil);
  }
  if (route === 'mettre-a-jour') { outil.geste = { etat: 'en_cours', version: corps.version, vu: 0 }; return rendre({ etat: 'en_cours' }, 202); }
  if (route === 'publier') {
    if (!refusee) { refusee = true; return rendre({ erreur: 'main a changé entre-temps' }, 400); }
    outil.publication = { ...attente, derniere: corps.version, nombre: 0, branches: 0, titres: [] };
    return rendre({ version: corps.version });
  }
  if (route === 'compte') return corps.sigle === 'Pri' ? rendre({ erreur: '« Pri » est déjà le sigle de Principal' }, 400) : rendre({ compte: 'x' });
  if (route === 'projets') { const g = regles.geste; if (g && g.etat === 'en_cours' && ++g.vu > 2) g.etat = 'ok'; return rendre(regles); }
  if (route === 'projet') { regles.geste = { etat: 'en_cours', projet: corps.github || corps.retirer, vu: 0 }; return rendre({ etat: 'en_cours' }, 202); }
  if (route === 'connecter') return rendre({ connexion: { etat: 'attente', lien: 'https://accounts.google.com/x', a_recoller: true } }, 202);
  if (route === 'ecrire') return rendre({ etat: 'reprise', t: 1 });
  if (url.includes('/conversation/')) return rendre(projet.echanges());
  return rendre({});
};
const plus = (I) => { // une installation aux quatre connecteurs
  I.comptes.gem = { nom: 'Gemini', sigle: 'Gem', connecteur: 'gemini', abonnement: 'Google AI', modeles: [], defaut: { modele: '', effort: '' }, capacite: 0, pret: true };
  I.comptes.mis = { nom: 'Mistral', sigle: 'Mis', connecteur: 'mistral', abonnement: 'Mistral', modeles: [], defaut: { modele: '', effort: '' }, capacite: 0, pret: false };
  I.connecteurs.mistral.pret = false;
  if (parcours === 'defaut') I.comptes.codex.defaut = { modele: 'gpt-6-sol', effort: '' };
};

finir(async () => {
  const { window, $, clic, ecrire, module } = await ouvrir(page, repondre, { installation: plus }), { document } = window;
  const dit = (el) => (el ? el.textContent.replace(/[\s\u00a0\u202f]+/g, ' ').trim() : null), tous = (s, el = document) => [...el.querySelectorAll(s)];
  let relue = 0;
  window.location.reload = () => { relue += 1; };
  const volet = async (nom) => { if (!$('#sheet-tabs [data-volet]')) await clic('#reglages'); await clic(`[data-volet="${nom}"]`); await souffle(20); };
  if (parcours === 'comptes') {
    const pastille = [$('#reglages').classList.contains('neuf'), $('#reglages').getAttribute('aria-label')];
    await volet('comptes');
    const vu = { pastille, blocs: tous('#connexions .bloc').map((b) => [dit(b.querySelector('h4').firstChild), tous('.raccord', b).map((r) => dit(r.querySelector('.rang b'))), dit(b.querySelector('.relier'))]), commande: dit($('.court code')) };
    await clic('[data-id="+claude"]');
    ecrire('[id="r-nom-+claude"]', 'Compte perso 3');
    vu.propose = $('[id="r-sigle-+claude"]').value;
    ecrire('[id="r-sigle-+claude"]', 'Pri');
    ecrire('[id="r-nom-+claude"]', 'Compte perso 4');
    vu.garde = $('[id="r-sigle-+claude"]').value; // choisi : le nom n'y touche plus
    await clic('[data-regler="compte-garder"]');
    vu.refus = [dit($('#sheet-err span')), $('[id="r-nom-+claude"]').value, relue];
    ecrire('[id="r-sigle-+claude"]', 'Cp4');
    await clic('[data-regler="compte-garder"]');
    vu.envois = envois.map((x) => x[1]);
    vu.relue = [relue, window.sessionStorage.getItem('atboard-reglages')];
    await clic('[data-id="gem"]');
    await clic('[data-id="-gem"]');
    await clic('[data-regler="compte-retirer"]');
    vu.retire = envois.at(-1)[1];
    return vu;
  }
  if (parcours === 'defaut') { // le modèle et la réflexion qu'une tâche prend sans choix
    await volet('comptes');
    const listes = () => tous('#connexions .pas select').map((s) => [dit(s.closest('label').firstChild), s.value, [...s.options].map(dit)]);
    const vu = { rangs: tous('.raccord .grow').map((g) => tous('small', g).map(dit)[1] || null) };
    await clic('[data-id="+claude"]');
    vu.neuf = listes(); // ses modèles ne se savent qu'une fois relié
    for (const id of ['gem', 'codex', 'principal']) { await clic(`[data-regler="compte-ouvrir"][data-id="${id}"]`); vu[id] = listes(); }
    ecrire('#r-modele-principal', 'haiku', 'change');
    ecrire('#r-effort-principal', 'low', 'change');
    await clic('[data-connecter="gem"]'); // la liste se redessine : ce qui est choisi reste
    await souffle(20);
    vu.garde = [!!$('#recolle'), ...listes().map((x) => x[1])];
    await clic('[data-regler="compte-garder"]');
    vu.envoi = envois.at(-1);
    await clic('#new-task');
    await clic('[data-account="codex"]');
    vu.tache = tous('#c-modele option').map(dit); // réglé : « Modèle par défaut » ne dirait rien de plus
    vu.choisi = $('#c-modele').value;
    return vu;
  }
  if (parcours === 'usage') {
    await volet('usage');
    const bloc = () => tous('.conso-jours').map((b) => [dit(b.querySelector('h4 span:not(.marque)')), dit(b.querySelector('.somme')), tous('.jour', b).length, tous('.jour span', b).length]);
    const vu = { pastille: $('#reglages').classList.contains('neuf'), trente: bloc(), haut: dit($('.graphe .haut')) };
    vu.table = tous('.conso-jours')[0].querySelectorAll('tbody tr').map(dit);
    const g = $('[data-graphe="principal"]');
    g.dispatchEvent(new window.KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true, cancelable: true }));
    vu.jour = dit($('.infobulle'));
    await clic('[data-duree="90"]');
    vu.quatre = bloc()[0];
    jours.second = { '2026-01-11': { taches: [4e6, null], relectures: [1e6, null] } }; // un compte Claude dont aucun modèle n'a de prix ici
    await volet('usage');
    vu.sans = [bloc()[1], dit($('[data-graphe="second"] .haut')), tous('.conso-jours')[1].querySelectorAll('tbody tr').map(dit)];
    return vu;
  }
  if (parcours === 'projets') {
    await volet('projets');
    const vu = { rangs: tous('.raccord').map((r) => [dit(r.querySelector('b')), dit(r.querySelector('small')), tous('.btn,.chip', r).map(dit)]) };
    ecrire('#p-github', 'exemple/trois');
    await clic('[data-regler="projet-ajouter"]');
    vu.pendant = dit($('.suivi'));
    await souffle(80);
    vu.apres = [envois.at(-1), relue, window.sessionStorage.getItem('atboard-reglages')];
    return vu;
  }
  if (parcours === 'version') {
    window.sessionStorage.setItem('atboard-reglages', 'version');
    (await module('parametres')).reprendreReglages(); // la page rechargée rouvre son volet
    await souffle(20);
    const vu = { dit: dit($('#version .chip')), titres: tous('.nouveautes li').map(dit), bouton: dit($('[data-regler="version-installer"]')), services: tous('#version .raccord').map(dit), onglet: !!$('#sheet-tabs [data-volet="version"] .pastille'), reste: window.sessionStorage.getItem('atboard-reglages') };
    await clic('[data-regler="version-installer"]');
    vu.envoi = envois.at(-1);
    vu.pendant = [dit($('#version .suivi')), relue];
    await souffle(80);
    vu.apres = [relue, window.sessionStorage.getItem('atboard-reglages')];
    return vu;
  }
  if (parcours === 'ratee') {
    await volet('version');
    await clic('[data-regler="version-installer"]');
    await souffle(80);
    return { raison: dit($('#version .refus')), bouton: dit($('[data-regler="version-installer"]')), relue };
  }
  if (parcours === 'depassee') { // mise à jour depuis un autre appareil
    const pastille = $('#reglages').classList.contains('neuf');
    await volet('version');
    const vu = { pastille, dit: dit($('#version .chip')), boutons: tous('#version .btn').map(dit) };
    await clic('#version .btn');
    return { ...vu, relue };
  }
  if (parcours === 'fixee') {
    await volet('version');
    return { note: dit($('#version .note')), boutons: tous('#version .btn').map(dit) };
  }
  if (parcours === 'publier' || parcours === 'rouge') {
    await volet('version');
    const vu = { ferme: dit($('#v-monter')) };
    await clic('#v-monter');
    if (parcours === 'rouge') return { dit: dit($('#version .note.ko')), eteint: $('#v-publier').disabled };
    vu.ouvert = document.activeElement.id;
    vu.niveaux = tous('.niveaux label').map(dit);
    vu.boutons = [dit($('#v-publier'))];
    ecrire('#n-principale', 'principale', 'change');
    vu.boutons.push(dit($('#v-publier')));
    await clic('#v-publier');
    await souffle(20);
    vu.refus = dit($('#sheet-err span'));
    vu.garde = dit($('#v-publier'));
    await clic('#v-publier');
    await souffle(20);
    vu.envoi = envois.at(-1);
    vu.dit = dit($('#toast'));
    vu.reste = dit($('#version .note'));
    return vu;
  }
  // Confier la suite d'une tâche à un autre compte, puis préparer une tâche pour un compte qui n'a pas de liste de modèles.
  const { openBranch } = await module('fiche'), B = `tache/${projet.B}`, vu = {};
  openBranch(B, 'conversation');
  await souffle(20);
  vu.comptes = tous('#c-compte option').map(dit);
  ecrire('#c-compte', 'codex', 'change');
  vu.choisi = [dit($('#c-haut .cout')), tous('#c-choix .long').map(dit), tous('#c-modele option').map(dit)];
  await clic('#c-send');
  vu.vide = [dit($('#toast')), envois.filter((x) => x[0] === 'ecrire').length];
  ecrire('#c-modele', 'gpt-6-sol', 'change');
  ecrire('#c-msg', 'Finis les tests');
  await clic('#c-send');
  await souffle(20);
  vu.envoi = envois.find((x) => x[0] === 'ecrire')[1];
  await clic('#new-task');
  vu.onglets = tous('#sheet-tabs [data-account]').map((x) => [x.dataset.account, dit(x.querySelector('.marque'))]);
  await clic('[data-account="gem"]');
  vu.gemini = [!!$('#c-modele'), dit($('#c-choix .long'))];
  ecrire('#c-effort', 'high', 'change');
  ecrire('#c-msg', 'Corrige la page des réglages');
  await clic('#c-send');
  await souffle(20);
  const { consigne, compte, modele, effort } = envois.find((x) => x[0] === 'tache')[1];
  vu.tache = { consigne, compte, modele, effort };
  return vu;
});
