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
const avecServeurs = [{ ...comptes[0], serveur: { voulu: true, tourne: true, sessions: 2, memoire: 42991616 } },
  { id: 'second', genre: 'claude', nom: 'Second', sigle: 'Sec', connecte: true, defaut: { modele: 'opus', effort: 'medium' }, serveur: { voulu: true, tourne: false, sessions: 0, memoire: 0 }, en_cours: null },
  { ...comptes[0], id: 'troisieme', nom: 'Troisième', sigle: 'Tro', connecte: false, serveur: { voulu: true, tourne: false, sessions: 0, memoire: 0 } }, comptes[1], comptes[3]];
const regles = { projets: [{ id: 'atboard', nom: 'Un', adresse: '/', github: 'exemple/un', depot: '/srv/un', retirable: false }, { id: 'deux', nom: 'Deux', adresse: '/__versions/?projet=deux', github: 'exemple/deux', depot: '/srv/deux', retirable: true }],
  geste: null, ici: 'atboard' };
const jours = { principal: { '2026-01-10': { taches: [3e6, 6], relectures: [1e6, 2] }, '2026-01-12': { taches: [1e6, 2.5], autres: [5e5, null] }, '2025-12-01': { taches: [9e9, 900] } }, gem: { '2026-01-12': { taches: [2e6, null] } } };
const outil = { version: '0.2.0', commit: 'abcdef12', date: 1767225600, installee: true, par_le_projet: parcours === 'fixee', automatique: parcours === 'seule', geste: null, services: [{ nom: 'Page', etat: 'ok', depuis: 1767225600 }, { nom: 'Ménage', etat: 'echec', depuis: null }],
  versions: parcours === 'muet' ? null : [{ version: '0.3.0', date: 1768200000, notes: '- Neuf <i> ([#3](https://github.com/exemple/atboard/pull/3))\n- Autre', nombre: 2, etat: 'nouvelle' },
    { version: '0.2.0', date: 1767225600, notes: '- Un seul', nombre: 1, etat: 'en_service' }, { version: '0.1.1', date: null, notes: '', nombre: 0, etat: '' }, { version: '0.1.0', date: null, notes: '', nombre: 0, etat: '' }] };

// Le dépôt du projet fixe la version : ce que le service dit de la PR qui la change, cas par cas.
const PR = { numero: 43, url: 'https://github.com/exemple/projet/pull/43', branche: `tache/${projet.B}`, tete: 'x', version: '0.3.0', notre: true }, ici = { version: '0.3.0', commit: 'c'.repeat(40), fixee: '0.2.0', pr: null, tache: null, raison: null, installation: null };
const CAS = {
  possible: {}, ratee: { etat: 'possible', raison: 'GitHub <muet>' }, tests: { pr: PR }, ailleurs: { etat: 'tests', pr: { ...PR, numero: 9, branche: 'inconnue' } }, brouillon: { pr: PR }, prete: { pr: PR },
  echec: { pr: PR, raison: 'la CI échoue : Vérifications' }, confiee: { etat: 'echec', pr: PR, raison: 'la CI échoue : Vérifications', tache: { nom: projet.A, titre: 'Corriger', branche: `tache/${projet.A}` } },
  retard: { etat: 'prete', pr: { ...PR, version: '0.2.5' } }, autrui: { etat: 'tests', pr: { ...PR, version: '0.2.5', notre: false } },
  fusionnee: { etat: 'a_jour', installation: { etat: 'attente', raison: null } }, installation: { etat: 'a_jour', installation: { etat: 'en_cours', raison: null } }, bloquee: { etat: 'a_jour', installation: { etat: 'echec', raison: 'nginx refuse' } },
  refus: { raison: 'outil/version est mal formé' }, inconnu: {}, preparation: {}
};
if (parcours === 'parpr') Object.assign(outil, { par_le_projet: true, par_pr: { ...ici, etat: 'possible' } });

const ajuste = (cle, nom, valeur, source = 'defaut', unite = '') => ({ cle, nom, minimum: 5, maximum: 480, unite, eteint: false, propose: 0, valeur, source, retour: null });
const repondre = (url, opts) => {
  const corps = opts && opts.body ? JSON.parse(opts.body) : null, route = url.split('/').at(-1);
  if (corps) envois.push([route, corps]);
  if (route === 'donnees') { const d = projet.comptes(); d.nouveaute = !['usage', 'depassee'].includes(parcours); if (parcours === 'depassee') d.version = '9.9.9'; if (parcours === 'defaut') d.modeles = { principal: ['fable', 'opus', 'haiku'], codex: ['gpt-6-sol', 'gpt-6-luna'] }; return rendre(d); }
  if (url === '/traitements.json') return rendre(projet.traitements());
  if (route === 'connexions') return rendre({ comptes: parcours === 'defaut' ? [...comptes, gpt] : parcours === 'serveur' ? avecServeurs : comptes });
  if (route === 'serveur') { // une session de plus s'est ouverte depuis que la page a compté ; systemd refuse le second compte
    if (corps.compte === 'second') return rendre({ erreur: 'le serveur ne démarre pas : essaie' }, 500);
    if (!corps.voulu && corps.sessions < 3) return rendre({ erreur: "3 sessions de l'app se fermeraient avec lui", sessions: 3 }, 409);
    avecServeurs[0].serveur = { voulu: corps.voulu, tourne: corps.voulu, sessions: 0, memoire: corps.voulu ? 20971520 : 0 };
    return rendre({ serveur: avecServeurs[0].serveur });
  }
  if (route === 'usage') return rendre({ jour: '2026-01-12', releve: 1768200000, jours });
  if (route === 'outil') {
    const g = outil.geste;
    if (g && g.etat === 'en_cours') { g.vu += 1; if (g.vu === 2) return Promise.reject(new Error('coupé')); if (g.vu > 3) Object.assign(g, parcours === 'ratee' ? { etat: 'echec', raison: "la page ne répond pas ; l'ancienne version est toujours en service" } : { etat: 'ok' }); }
    return rendre({ ...outil, versions: g && g.etat === 'en_cours' ? null : outil.versions }); // pendant ce temps, GitHub n'est pas redemandé
  }
  if (route === 'mettre-a-jour' && outil.par_pr) { outil.par_pr = { ...ici, etat: 'tests', pr: PR }; return rendre({ etat: 'en_cours' }, 202); }
  if (route === 'corriger-mise-a-jour') { outil.par_pr = { ...ici, ...CAS.confiee }; return rendre({ etat: 'lancee', tache: projet.A, titre: 'Corriger' }, 202); }
  if (route === 'installer') { outil.par_pr = { ...ici, ...CAS.installation }; return rendre({ etat: 'lancee' }, 202); }
  if (route === 'mettre-a-jour') { outil.geste = { etat: 'en_cours', version: corps.version, vu: 0 }; return rendre({ etat: 'en_cours' }, 202); }
  if (route === 'compte') return corps.sigle === 'Pri' ? rendre({ erreur: '« Pri » est déjà le sigle de Principal' }, 400) : rendre({ compte: 'x' });
  if (route === 'projets') { const g = regles.geste; if (g && g.etat === 'en_cours' && ++g.vu > 2) g.etat = 'ok'; return rendre(regles); }
  if (route === 'ajustes') return rendre({ ajustes: [ajuste('taches.menage', 'Archiver après', 2, 'defaut', 'jours'), ajuste('seuils.alerte', 'Alerte', 50), ajuste('pr.validation', 'Valider', true), ajuste('lab.actif', 'Allumé', false, 'fichier'), ajuste('lab.accord', 'Prêt', 60, 'defaut', 'min')] });
  if (route === 'ajuster') return rendre({ ajustes: [] });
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
  const { window, $, clic, ecrire, module } = await ouvrir(page, repondre, { installation: plus, ...(parcours === 'version' ? { adresse: 'https://dev.example.org/#reglages=version' } : {}) }), { document } = window;
  const dit = (el) => (el ? el.textContent.replace(/[\s\u00a0\u202f]+/g, ' ').trim() : null), tous = (s, el = document) => [...el.querySelectorAll(s)];
  let relue = 0;
  // Le fait attendu, pas un délai : une machine prise peut rester plus longtemps que lui sur une seule lecture.
  const jusqua = async (vrai) => { for (let i = 0; i < 2000 && !vrai(); i++) await souffle(); await souffle(20); };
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
    vu.relue = [relue, window.location.hash];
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
  if (parcours === 'serveur') { // les sessions de l'app : oui ou non, et rien ne se coupe sans le dire
    await volet('comptes');
    const bloc = tous('#connexions .bloc').find((b) => b.querySelector('.rang.serveur')), rangs = () => tous('.rang.serveur').map((r) => [dit(r.querySelector('b')), dit(r.querySelector('small')), dit(r.querySelector('[aria-pressed="true"]'))]);
    const vu = { titre: dit(bloc.querySelector('h4')), note: dit(bloc.querySelector('.note')), rangs: rangs(), blocs: tous('#connexions h4').map((h) => dit(h.firstChild)) };
    await clic('#app-non-principal');
    vu.demande = [dit($('.pas p')), tous('.pas .btn').map(dit), envois.length];
    await clic('[data-regler="serveur-garder"]');
    vu.garde = [tous('.pas').length, envois.length, rangs()[0][2]];
    await clic('#app-non-principal');
    await clic('.pas .btn.ko');
    await souffle(20);
    vu.encore = [dit($('.pas p')), envois.at(-1)];
    await clic('.pas .btn.ko');
    await souffle(20);
    vu.eteint = [rangs()[0], envois.at(-1), tous('.pas').length];
    await clic('#app-oui-principal');
    await souffle(20);
    vu.rallume = [rangs()[0], envois.at(-1)];
    await clic('#app-oui-second');
    await souffle(20);
    vu.rate = [dit($('#sheet-err span')), rangs()[1][1]];
    return vu;
  }
  if (parcours === 'usage') {
    await clic('#conso');
    await souffle(20);
    const bloc = () => tous('.conso-jours').map((b) => [dit(b.querySelector('h4 span:not(.marque)')), dit(b.querySelector('.somme')), tous('.jour', b).length, tous('.jour span', b).length]);
    const vu = { pastille: $('#reglages').classList.contains('neuf'), trente: bloc(), haut: dit($('.graphe .haut')) };
    vu.table = tous('.conso-jours')[0].querySelectorAll('tbody tr').map(dit);
    const g = $('[data-graphe="principal"]');
    g.dispatchEvent(new window.KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true, cancelable: true }));
    vu.jour = dit($('.infobulle'));
    await clic('[data-duree="90"]');
    vu.quatre = bloc()[0];
    jours.second = { '2026-01-11': { taches: [4e6, null], relectures: [1e6, null] } }; // un compte Claude dont aucun modèle n'a de prix ici
    await clic('#conso');
    await souffle(20);
    vu.sans = [bloc()[1], dit($('[data-graphe="second"] .haut')), tous('.conso-jours')[1].querySelectorAll('tbody tr').map(dit)];
    return vu;
  }
  if (parcours === 'projets') {
    await volet('projets');
    const vu = { rangs: tous('.raccord').map((r) => [dit(r.querySelector('b')), dit(r.querySelector('small')), tous('.btn,.chip', r).map(dit), r.querySelector('a') && r.querySelector('a').getAttribute('href')]) };
    vu.ajustes = tous('#ajustes [data-ajustes]').map((x) => [x.dataset.ajustes, tous('.ajuste', x).map((a) => [dit(a.querySelector('label')), (a.querySelector('select') || a.querySelector('input')).value, dit(a.querySelector('small'))])]);
    ecrire('[id="ajuste-pr.validation"]', '0', 'change');
    await clic('[data-ajustes="pr"] [data-regler="ajuste-garder"]');
    vu.regle = [envois.at(-1), relue, window.location.hash]; // la page l'a lu en s'ouvrant : elle se relit
    relue = 0;
    ecrire('#p-github', 'exemple/trois');
    await clic('[data-regler="projet-ajouter"]');
    vu.pendant = dit($('.suivi'));
    await jusqua(() => relue);
    vu.apres = [envois.at(-1), relue, window.location.hash];
    return vu;
  }
  if (parcours === 'version') {
    await souffle(20); // la page rechargée rouvre son volet : l'adresse le dit
    const publiees = () => tous('.publiee').map((d) => [d.open, dit(d.querySelector('b')), tous('small,.chip', d.querySelector('summary')).map(dit).filter(Boolean), tous('.md li,.md p', d).map(dit)]);
    const vu = { publiees: publiees(), lien: $('#version .md a').href, boutons: tous('#version .btn').map(dit), services: tous('#version .raccord').map(dit), onglet: !!$('#sheet-tabs [data-volet="version"] .pastille'), reste: [...tous('#sheet-tabs [aria-pressed="true"]')].map(dit) };
    tous('.publiee')[1].open = true; // déroulée à la main : elle le reste quand le volet se redessine
    await clic('[data-regler="version-installer"]');
    vu.envoi = envois.at(-1);
    vu.pendant = [dit($('#version .suivi')), relue, publiees().map((x) => x[0]), tous('#version .btn').length];
    await jusqua(() => relue);
    vu.apres = [relue, window.location.hash];
    return vu;
  }
  if (parcours === 'parpr') {
    const bloc = () => { const d = $('.publiee > div'); return [dit(d.querySelector('.suivi,.chips,.refus,.note')), tous('.btn', d).map(dit), dit(d.querySelector('.note'))]; };
    const cas = {}, versions = outil.versions;
    for (const [nom, plus] of Object.entries(CAS)) { outil.par_pr = { ...ici, etat: nom, ...plus }; await volet('version'); cas[nom] = nom === 'preparation' ? [dit($('#version .suivi')), tous('#version .btn').map(dit)] : bloc(); }
    outil.par_pr = { ...ici, etat: 'preparation' }; outil.versions = null; await volet('comptes'); await volet('version'); // rouvert pendant qu'elle se prépare : aucune liste
    const seule = tous('#version section:first-child .note').length;
    Object.assign(outil, { versions, par_pr: { ...ici, etat: 'possible' } });
    outil.versions[0].commit = ici.commit;
    await souffle(40); // le volet y revient de lui-même
    const vu = { cas, seule, geste: bloc() };
    await clic('[data-regler="version-installer"]');
    await souffle(20);
    vu.preparee = bloc();
    outil.par_pr = { ...ici, etat: 'echec', ...CAS.echec }; await volet('version');
    await clic('[data-regler="version-corriger"]');
    await souffle(20);
    vu.confiee = [dit($('#toast')), bloc()[2]];
    outil.par_pr = { ...ici, ...CAS.fusionnee }; await volet('version');
    await clic('[data-regler="version-poser"]');
    await souffle(20);
    vu.installe = bloc()[0];
    outil.par_pr = { ...ici, etat: 'prete', pr: PR }; await volet('version');
    await clic('#version [data-merge]');
    return { ...vu, envois, fusion: dit($('#sheet-title')), relue };
  }
  if (parcours === 'ratee') {
    await volet('version');
    await clic('[data-regler="version-installer"]');
    await jusqua(() => $('#version .refus'));
    return { raison: dit($('#version .refus')), bouton: dit($('[data-regler="version-installer"]')), relue };
  }
  if (parcours === 'seule') { // `[outil] automatique` : ce que dit la note, selon ce qui va se passer
    const note = async () => { await volet('version'); return dit($('#version .publiee .note')).split('. ')[0]; }, vu = [await note()], etat = await module('etat');
    outil.geste = { etat: 'echec', version: '0.3.0', raison: 'x' }; vu.push(await note());
    outil.geste = { etat: 'ok', version: '0.3.0' }; vu.push(await note());
    outil.geste = null; etat.D.outil = { etat: 'attente' }; vu.push(await note());
    outil.par_pr = { ...ici, etat: 'possible' }; vu.push(await note());
    return vu;
  }
  if (parcours === 'depassee') { // mise à jour depuis un autre appareil
    const pastille = $('#reglages').classList.contains('neuf');
    await volet('version');
    const vu = { pastille, dit: dit($('#version .chip')), boutons: tous('#version .btn').map(dit) };
    await clic('#version .btn');
    return { ...vu, relue };
  }
  if (parcours === 'fixee' || parcours === 'muet') {
    await volet('version');
    return { note: dit($('#version .note')), boutons: tous('#version .btn').map(dit), services: tous('#version .raccord').length };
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
