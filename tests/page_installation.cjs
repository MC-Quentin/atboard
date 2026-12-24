// Ce que la page montre selon l'installation : ses comptes, ce qu'elle a branché, comment on y entre (page_faux.cjs). Chaque
// parcours règle INSTALLATION avant que la page ne la lise : `modules` et `acces` se complètent, toute autre clé remplace la
// sienne ; `ajouts` et `projets` ne sont pas des réglages : les données portent alors ce qu'un module du projet y ajoute (versions,
// livraisons), et les projets de la machine.
// Rend en JSON ce que la page montre. Lancé par test_page_installation.py : parcours, réglage (JSON), code du service.
const path = require('path'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), [parcours, reglage = '{}', code = '200'] = process.argv.slice(3), appels = [], choisis = [];
let rendu = Number(code); // ce que répond le service à qui demande les données
const A = `tache/${projet.A}`, B = `tache/${projet.B}`;
let donnees = null, reponse = [200, {}]; // reponse : ce que le service répond à qui demande ou éteint un aperçu ; null : il se tait
// L'heure est celle des données : les âges et « aujourd'hui » en partent.
const Vraie = Date;
globalThis.Date = class extends Vraie { constructor(...x) { super(...(x.length ? x : [projet.T * 1000])); } static now() { return projet.T * 1000; } };

function regler(I) {
  const { modules = {}, acces = {}, ajouts, sans_serveur, projets, ...reste } = JSON.parse(reglage);
  Object.assign(I, reste);
  Object.assign(I.modules, modules);
  Object.assign(I.acces, acces);
}
// Un service d'accord avec son installation : le travail d'un compte qu'elle n'a pas va à son compte par défaut, Codex éteint
// ne dit rien, un compte sans rien d'ouvert est là quand même ; et il n'exige un rendu regardé que s'il sait servir un aperçu
// (pr/regles.py : `a_un_apercu`).
function accorder(d, I) {
  const connu = (c) => c in I.comptes, vers = (c) => (c && c !== 'codex' && !connu(c) ? I.compte_defaut : c);
  const { app, modules } = I, apercu = !!(app && modules.apercu);
  d.branches = d.branches.filter((b) => b.compte !== 'codex' || connu('codex'));
  for (const b of d.branches) {
    b.compte = vers(b.compte);
    if (b.pr && !apercu) b.pr.exige.rendu = false;
    if (b.tache) Object.assign(b.tache, { compte: vers(b.tache.compte) }, { conversation: { ...b.tache.conversation, compte: vers(b.tache.conversation.compte), etat: 'attend', detail: null } });
  }
  for (const boite of [d.agents.comptes, d.agents.quotas]) for (const c of Object.keys(boite)) if (!connu(c)) delete boite[c];
  for (const [c, x] of Object.entries(I.comptes)) d.agents.comptes[c] ||= { sessions: 0, capacite: x.capacite, serveur: false };
  for (const c of JSON.parse(reglage).sans_serveur || []) Object.assign(d.agents.comptes[c], { capacite: 0, serveur: false });
  d.outil = { etat: 'attente', date: projet.T - 7200, fusions: [{ numero: 42, titre: 'feat(liste): le panneau des filtres se range sous la recherche (#42)' }] };
  return Object.assign(d, { projets: JSON.parse(reglage).projets || [] }, JSON.parse(reglage).ajouts ? projet.ajouts() : {});
}
const repondre = (entiere, opts) => {
  const [url] = entiere.split('?'); // un projet montré chez un autre se nomme à chaque demande
  appels.push([(opts && opts.method) || 'GET', entiere]);
  if (url.endsWith('/choisir')) choisis.push(JSON.parse(opts.body).sha);
  if (/\/(voir|arreter)$/.test(url)) return reponse ? rendre(reponse[1], reponse[0]) : Promise.reject(new Error('réseau'));
  if (url.endsWith('/etat')) return rendre((donnees && donnees.apercu) || {});
  if (url.endsWith('/donnees')) return rendre(rendu === 200 ? donnees : {}, rendu);
  return rendre(url === '/traitements.json' ? projet.traitements() : url.includes('/conversation/') ? projet.echanges() : {});
};

finir(async () => {
  const { window, $, clic, module } = await ouvrir(page, repondre, { installation: (I) => { regler(I); donnees = accorder(projet.comptes(), I); } }), { document } = window;
  const dit = (el) => (el ? el.textContent.replace(/[\s\u00a0\u202f]+/g, ' ').trim() : null), tous = (s, el = document) => [...el.querySelectorAll(s)];
  const liens = (s) => tous(s).map((a) => [dit(a), a.getAttribute('href')]);
  const tete = { titre: document.title, marque: [$('.brand').getAttribute('aria-label'), dit($('.brand > span'))], pied: !$('#pied').hidden };
  const menu = $('#projets').hidden ? null : tous('#projets option').map((o) => [o.value, dit(o), o.selected]);
  if (parcours === 'projets') { // le menu, où mène chaque autre projet, ce que la page demande au service, et le menu une fois la session finie
    const mene = {}, choix = $('#projets select');
    (await module('fiche')).openBranch(A);
    await souffle(20);
    for (const [id, , ici] of menu) if (!ici) { choix.value = id; choix.dispatchEvent(new window.Event('change', { bubbles: true })); mene[id] = window.location.href; }
    rendu = 401;
    await clic('#refresh');
    await souffle(20);
    return { ...tete, projets: menu, mene, demandes: appels.map(([, url]) => url), sorti: [$('#projets').hidden, tous('#projets option').length] };
  }
  // Ce qui se montre à qui n'entre pas, ou quand le service ne répond pas.
  const ecran = () => ({ ...tete, dit: dit($('#state h1')), liens: liens('#state a'), mot: dit($('#state p')), boutons: tous('#state button').map(dit), contenu: !$('#content').hidden, tache: !$('#new-task').hidden });
  if (parcours === 'ecran') return ecran();
  if (parcours === 'sortir') { // « Se déconnecter » est un formulaire : la page ne retient pas le toucher et n'appelle rien elle-même
    const sortie = $('#pied'), bouton = sortie.querySelector('button'), avant = appels.length;
    const libre = bouton.dispatchEvent(new window.Event('click', { bubbles: true, cancelable: true }));
    await souffle();
    return { ...tete, forme: [sortie.tagName, sortie.getAttribute('method'), sortie.getAttribute('action')], bouton: [bouton.getAttribute('type'), dit(bouton)], libre, appels: appels.slice(avant), ou: window.location.href };
  }
  if (parcours === 'reserve') { // l'aperçu devant un service qui le garde au propriétaire (403), qui refuse pour une autre raison, puis qui se tait
    const voir = `.card[data-branch="${B}"] [data-voir]`, poster = async (s, r) => { reponse = r; $('#toast').innerHTML = ''; await clic(s); return { toast: dit($('#toast')), apercu: dit($('#apercu')), retenu: window.sessionStorage.getItem('atboard-voir') }; };
    const vu = { voir: await poster(voir, [403, { erreur: 'réservé au compte du propriétaire' }]), autre: await poster(voir, [409, { erreur: 'un aperçu se prépare déjà' }]), muet: await poster(voir, null) };
    donnees.apercu = { etat: 'pret', sha: projet.sha('b1').padEnd(40, '0'), libelle: 'Une étape plus tôt', adresse: 'b1', branche: null };
    await clic('#refresh');
    await souffle(20);
    vu.arreter = await poster('#apercu [data-act="stop"]', [403, { erreur: 'réservé au compte du propriétaire' }]);
    vu.eteint = await poster('#apercu [data-act="stop"]', [200, {}]);
    return { ...vu, appels: appels.filter(([methode]) => methode === 'POST').map(([, url]) => url) };
  }
  if (parcours === 'plusieurs') { // un module qui sert plusieurs versions : l'état de chacune avant le clic, l'ouvrir, la fermer
    const plein = (c) => projet.sha(c).padEnd(40, '0'), tete = (nom) => donnees.branches.find((b) => b.nom === nom).tete.padEnd(40, '0'), un = (sha, etat, x) => ({ etat, etape: 'version', sha, libelle: sha.slice(0, 7), branche: null, adresse: '1.2.3', servi: etat === 'pret', debut: new Date().toISOString(), ...x });
    const liste = () => tous('#apercu .ouvert').map((x) => [dit(x.querySelector('.n')), dit(x.querySelector('.m')), tous('button', x).map((y) => dit(y) || y.getAttribute('aria-label')), dit(x.querySelector('.log'))]);
    const voir = (nom) => { const x = $(`.card[data-branch="${nom}"] [data-voir]`); return [x.dataset.etat, dit(x), x.className.includes('sec')]; }, mur = () => ({ titre: dit($('#apercu h2')), liste: liste(), a: voir(A), b: voir(B) });
    const montrer = async (x) => { donnees.apercu = { construits: [], max: 3, ...x }; await clic('#refresh'); await souffle(20); return mur(); }, vu = {};
    vu.rien = await montrer({ apercus: [] });
    vu.construit = await montrer({ apercus: [], construits: [tete(B)] });
    vu.trois = await montrer({ apercus: [un(tete(A), 'pret', { branche: A }), un(tete(B), 'preparation', { branche: B, etape: 'construction' }), un(plein('vieux'), 'echec', { message: '<b>npm</b> : 1' })] });
    appels.length = 0;
    await clic(`.card[data-branch="${A}"] [data-voir]`); // prête : ouverte aussitôt, rien ne se prépare
    vu.ouvre = [appels.filter(([m]) => m === 'POST').map(([, u]) => u), choisis.splice(0)];
    vu.reserve = [await (async () => { reponse = [403, {}]; await clic(`[data-fermer="${tete(A)}"]`); return dit($('#toast')); })(), liste().length];
    reponse = [200, {}];
    await clic(`[data-fermer="${tete(A)}"]`);
    vu.ferme = mur();
    reponse = [202, { sha: tete(A) }];
    await clic(`.card[data-branch="${A}"] [data-voir]`);
    vu.demande = mur();
    const autres = [un(tete(B), 'pret', { branche: B })];
    donnees.apercu = { construits: [], max: 3, apercus: [un(tete(A), 'pret', { branche: A }), ...autres] };
    await clic('#refresh');
    await souffle(20);
    return { ...vu, suivi: choisis, attendus: [tete(A), tete(B)] };
  }
  // Le portrait : le bandeau, la carte de main, les cartes des tâches, puis les fiches ouvertes une à une.
  const { closeSheet, openBranch } = await module('fiche'), carte = (c) => ({ compte: dit(c.querySelector('.marque')), teinte: c.querySelector('.marque') && c.querySelector('.marque').className.replace('marque', '').trim(),
    etapes: tous('.avance li', c).map(dit), puces: tous('.chips .chip', c).map(dit), boutons: tous('.actions .btn', c).map(dit).filter(Boolean) });
  const vu = { ...tete, projets: menu, valeurs: tous('.widget .agent .v').map(dit), carres: tous('.widget .agent').map((x) => [x.dataset.compte || '', dit(x.querySelector('.marque')), x.querySelector('.marque') ? x.querySelector('.marque').className.replace('marque', '').trim() : '']),
    main: liens('#main-card a'), cartes: Object.fromEntries(tous('#encours .card[data-branch]').map((c) => [c.dataset.branch, carte(c)])),
    autres: tous('#encours details.others .btn').map(dit), apercu: dit($('#apercu')), outil: dit($('#outil')), historique: tous('#graph .row').length, traits: tous('#graph .trait').map(dit) };
  await clic('#new-task');
  vu.neuve = { comptes: tous('[data-account]').map((x) => [x.dataset.account, dit(x.firstChild), x.getAttribute('aria-pressed')]), reglage: [$('#c-modele').value, $('#c-effort').value],
    modeles: [...$('#c-modele').options].map((o) => o.value), efforts: [...$('#c-effort').options].map((o) => [o.value, dit(o)]) };
  closeSheet();
  openBranch(A);
  await souffle();
  vu.onglets = tous('#sheet-tabs [data-onglet]').map((x) => x.dataset.onglet);
  openBranch(B, 'points');
  await souffle();
  vu.relire = tous('#sheet-body [data-relire]').map((x) => [x.dataset.relire, dit(x.querySelector('span'))]);
  vu.releve = dit($('#sheet-body .from')) || dit($('#sheet-body .kicker'));
  closeSheet();
  if ($(`.card[data-branch="${B}"] [data-merge]`)) {
    await clic(`.card[data-branch="${B}"] [data-merge]`);
    vu.fusion = { lignes: tous('#sheet-body .checks li').map(dit), boutons: tous('#sheet-body .actions .btn').map(dit), atteste: $('#m-go') && { ...$('#m-go').dataset } };
  }
  return vu;
});
