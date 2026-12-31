// Les chantiers et les discussions, dans la vraie page devant un service inventé (page_faux.cjs). Lancé par test_page_chantiers.py : parcours.
const path = require('path'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3], { A, T } = projet, a = `tache/${A}`;
const donnees = projet.donnees(), envois = [], brouillons = [];
const dit = (id, qui, texte, t) => ({ id, qui, t, texte, compte: 'principal', actions: 0 });
const messages = [dit('m1', 'moi', 'Faut-il un index ?', T - 900), dit('m2', 'agent', 'Un index par commit, sur <disque>.', T - 800), dit('m3', 'moi', 'Et en mémoire ?', T - 700), dit('m4', 'agent', 'Non : il se refait trop souvent.', T - 600)];
const conv = { etat: 'attend', detail: null, joignable: true, compte: 'principal', messages, tronque: false, actions_en_cours: 0, tache: 'index' };
const seule = { nom: 'discussion/index', discussion: true, type: 'discussion', compte: 'principal', date: T - 600, tache: { nom: 'index', titre: 'le bon index', nommee: true, compte: 'principal', session: true, conversation: { ...conv, messages: undefined } } };
if (parcours !== 'rien') {
  donnees.chantiers = [{ id: 'recherche', nom: 'refonte de la recherche', range: null, taches: [A, 'panneau-filtres', 'index'] }, { id: 'vieux', nom: 'Vieux chantier', range: T, taches: ['x'] }];
  donnees.discussions = { ouvertes: [seule], lecture: { principal: { tenue: 'essayee', dit: "Claude Code n'a ici que des outils de lecture" }, second: { tenue: 'annoncee', dit: "Vibe n'a ici que ses outils de lecture" }, tiers: { tenue: '', dit: 'Atboard ne sait pas tenir cet agent en lecture seule' } } };
}
if (parcours === 'autre') { donnees.moi = { ...donnees.moi, proprietaire: false }; delete donnees.chantiers; delete donnees.discussions; }
const GENRES = [['objectif', 'Objectif'], ['decision', 'Décisions'], ['reste', 'Reste à vérifier']];
const point = (id, genre, texte, plus = {}) => ({ id, genre, texte, t: T - 500, par: 'principal', preuve: '', rate: false, regle: false, ...plus });
const chantier = { id: 'recherche', nom: 'refonte de la recherche', cree: T, range: null, genres: GENRES, points: [point('D1', 'decision', 'Pas de <b>service</b> externe')],
  taches: [{ nom: A, titre: 'x', finie: false, t: null, pr: null, commit: null, discussion: false }, { nom: 'panneau-filtres', titre: 'le panneau des filtres', finie: true, t: T - 90000, pr: 42, commit: null, discussion: false }],
  remontent: [{ tache: 'panneau-filtres', titre: 'le panneau des filtres', points: [{ id: 'R1', genre: 'reste', texte: 'Un vrai téléphone' }] }] };
const fiche = { tache: 'index', genres: GENRES, constats: [], fin: null, points: [point('D1', 'decision', 'Un index par commit'), point('D2', 'decision', 'Abandonné', { regle: true })] };
let refus = null;
if (['tout', 'suite'].includes(parcours)) { // les comptes proposés : celui d'une tâche, celui d'une discussion ; « second » ne sait pas la tenir
  const phrase = (compte, dite) => ({ principal: { compte, phrase: dite, limite: '' } });
  donnees.agents.propositions = { '': phrase('second', 'Il reste plus à Second.'), reponse: {}, commit: {}, pr: {}, discussion: phrase('codex', 'Il reste plus à ChatGPT.') };
  Object.assign(donnees.discussions.lecture, { second: donnees.discussions.lecture.tiers, codex: { tenue: 'essayee', dit: 'Codex tourne dans son bac à sable' } });
  seule.tache.quota = { compte: 'principal', part: 92, fin: T + 3600, dite: 'de ses 5 heures', autre: 'codex', phrase: 'ChatGPT a de la place.' };
}
if (parcours === 'sous') {
  const s = (id, nom, etat, plus) => ({ id, nom, type: 'explore', etat, t: T - 700, actions: [], ouvre: true, ...plus }), fini = s('s1', 'Lire les index', 'fini', { duree: 65, resultat: 'Deux **index**.' });
  Object.assign(conv, { etat: 'travaille', nb_sous_agents: 1, sous_agents: [s('s2', 'Comparer les temps', 'travaille')] });
  messages[1].lot = [fini];
  seule.tache.conversation = { ...conv, messages: undefined };
}
const EXPLORE = 'api/base.py', RECU = 'Faut-il un index ?\n\n<notes>\nLe code se lit en français.\n</notes>\n\n<chantier>\nTrouver en une frappe\n</chantier>';
const repondre = (url, opts) => {
  const route = url.replace('/__versions/', ''), corps = opts && opts.method === 'POST' ? JSON.parse(opts.body) : null;
  if (route === 'donnees') return rendre(JSON.parse(JSON.stringify(donnees)));
  if (route === 'conversation/index') return rendre(JSON.parse(JSON.stringify(conv)));
  if (route === `conversation/${A}`) return rendre({ ...projet.echanges(), tache: A });
  if (route === 'conversation/neuve') return rendre({ messages: [], etat: 'demarre', etape: 'worktree', t: Date.now() / 1000, tache: 'neuve', joignable: false });
  if (route === 'conversation/index/s1') return rendre({ id: 's1', nom: 'Lire les index', type: 'explore', etat: 'fini', t: T - 700, actions_en_cours: 0, tronque: false, messages: [dit('x1', 'consigne', 'Lis chaque index', T - 700), dit('x2', 'agent', 'Deux index.', T - 640)] });
  if (route.startsWith('contexte/transmis/')) return rendre({ texte: 'La suite', recu: { compte: 'principal', t: T - 900, texte: RECU }, regles: [] });
  if (route.startsWith('explorateur/')) {
    const commit = 'a'.repeat(40);
    if (route.includes('/dossier')) return rendre({ commit, chemin: '', total: 1, dossiers: [], fichiers: [{ nom: EXPLORE }], de_plus: 0, changes: [], changes_total: 0 });
    return rendre({ chemin: EXPLORE, commit, etat: 'texte', octets: 9, langue: 'Python', texte: 'x = 1\n', change: null });
  }
  if (route === 'brouillons') return rendre({ brouillons: [] });
  if (route === 'brouillon') { brouillons.push(corps); return rendre({ id: corps.id, version: corps.version + 1, maj: T }); }
  if (corps) {
    envois.push([route, corps]);
    if (refus) return rendre(...refus);
    if (route === 'tache') return rendre({ etat: 'lancee', tache: 'neuve', titre: 'Neuve', t: T }, 202);
    if (route === 'chantiers/creer') return rendre({ ...chantier, id: 'neuf', nom: corps.nom });
    if (route === 'chantiers/rattacher') return rendre(corps.id ? { ...chantier, id: corps.id, nom: corps.id === 'neuf' ? 'Nouvel objectif' : chantier.nom } : { parti: true });
    if (route === 'chantiers/remonter') return rendre({ ...chantier, remontent: [], points: [...chantier.points, point('R1', 'reste', 'Un vrai téléphone')] });
    if (route === 'chantiers/ajouter') return rendre({ ...chantier, points: [...chantier.points, point('O1', 'objectif', corps.texte, { par: 'proprietaire' })] });
    if (route === 'chantiers/renommer') return rendre({ ...chantier, nom: corps.nom });
    if (route === 'chantiers/ranger') return rendre({ ...chantier, range: T });
    return rendre({ etat: 'terminee' });
  }
  return rendre({ 'chantiers/recherche': chantier, 'contexte/fiche/index': fiche, [`contexte/fiche/${A}`]: { ...fiche, tache: A }, 'contexte/finies': { finies: [{ nom: 'vieille', titre: 'vieille idée', t: T, pr: null, discussion: true }] },
    'contexte/fiche/vieille': { ...fiche, tache: 'vieille', fin: { titre: 'vieille idée', t: T, pr: null, discussion: true } }, 'contexte/echanges/vieille': { messages, tronque: false } }[route] || {});
};
donnees.finies = { nombre: 1, pr: {}, commits: {} };

finir(async () => {
  const { window, $, clic, ecrire, module } = await ouvrir(page, repondre), { openBranch } = await module('fiche'), { fiches } = await module('brouillons'), sorties = {};
  const nu = (x) => (x ? x.textContent.replace(/\s+/g, ' ').trim() : null), tous = (s) => [...window.document.querySelectorAll(s)].map(nu);
  const saisie = () => { const f = Object.values(fiches).at(-1) || {}; return { texte: ($('#c-msg') || {}).value, chantier: f.chantier, discuter: !!f.discuter, points: [...(f.points || [])] }; };
  const neuve = async () => { await clic('#new-task'); await souffle(20); };
  await ({
    rien: async () => { // aucun chantier, aucune discussion : la page d'avant, et de quoi commencer dans la saisie
      sorties.titres = tous('#encours h2');
      await neuve();
      sorties.quick = [tous('.quick button'), tous('.quick select option')];
      ecrire('#c-msg', 'Corrige le tri de la liste');
      await clic('#c-send');
      await souffle(20);
    },
    autre: async () => { // un autre compte admis sur la page
      sorties.titres = tous('#encours h2');
      sorties.boutons = tous('[data-chantier],[data-discussion]');
    },
    liste: async () => {
      Object.assign(sorties, { titres: tous('#encours h2'), lignes: tous('#encours .finie-ici .grow'), ranges: tous('[data-garde="ranges"] summary'), cartes: tous('.du-chantier') });
    },
    chantier: async () => {
      await clic('[data-chantier="ouvrir"][data-id="recherche"]');
      await souffle(20);
      Object.assign(sorties, { titre: nu($('#sheet-title')), taches: tous('#chantier .finie'), points: tous('#chantier .contexte li'), gras: !!$('#chantier .contexte li b'), laisse: tous('.remontent li') });
      await clic('[data-chantier="remonter"]');
      await souffle(20);
      sorties.garde = [tous('.remontent li'), tous('#chantier .contexte li').length];
      await clic('[data-contexte="neuf"]');
      sorties.genre = $('.recrire select').value;
      ecrire('.recrire textarea', 'Trouver en une frappe');
      await clic('[data-contexte="garder"]');
      await souffle(20);
      await clic('[data-chantier="renommer"]');
      ecrire('#ch-renom', 'La recherche');
      await clic('[data-chantier="nom"]');
      await souffle(20);
      sorties.renomme = nu($('#sheet-title'));
      await clic('[data-chantier="ranger"]');
      await souffle(20);
      sorties.range = [nu($('#sheet-head .kicker')), !!$('[data-chantier="tache"]')];
    },
    depuis: async () => { // une tâche neuve, depuis le chantier
      await clic('[data-chantier="ouvrir"][data-id="recherche"]');
      await souffle(20);
      await clic('[data-chantier="tache"]');
      await souffle(20);
      sorties.saisie = saisie();
      ecrire('#c-msg', 'Écris la page de recherche');
      await clic('#c-send');
      await souffle(20);
    },
    nommer: async () => { // un chantier nommé dans la saisie n'existe qu'à l'envoi
      await neuve();
      ecrire('#c-msg', 'Corrige le tri de la liste');
      ecrire('.quick select', '+', 'change');
      sorties.champ = !!$('[data-chantier-nom]');
      ecrire('[data-chantier-nom]', '  Nouvel   objectif ', 'change');
      await souffle(20);
      Object.assign(sorties, { choisi: $('.quick select').value, avant: envois.length, saisie: saisie() });
      await clic('#c-send');
      await souffle(20);
    },
    details: async () => { // une tâche déjà en route change de chantier
      openBranch(a, 'details');
      await souffle(20);
      sorties.avant = $('#ch-choix select').value;
      ecrire('#ch-choix select', '+', 'change');
      ecrire('[data-chantier-nom]', 'Nouvel objectif', 'change');
      await souffle(20);
      sorties.apres = $('#ch-choix select').value;
      ecrire('#ch-choix select', '', 'change');
      await souffle(20);
      sorties.sans = [$('#ch-choix select').value, !!$('#ch-choix [data-chantier="ouvrir"]')];
    },
    discuter: async () => {
      await neuve();
      ecrire('#c-msg', 'Faut-il un index ?');
      await clic('[data-depart="0"]');
      sorties.plan = saisie().texte.length > 40;
      await clic('[data-discussion="basculer"]');
      Object.assign(sorties, { titre: $('#t-titre').placeholder, texte: saisie().texte, departs: tous('[data-depart]').length, lecture: nu($('.lecture')) });
      (await module('brouillons')).changerCompte((await module('fiche')).F.nom, 'second');
      sorties.annoncee = [nu($('.lecture')), $('.lecture').classList.contains('wait')];
      await clic('#c-send');
      await souffle(20);
      const { F } = await module('fiche');
      sorties.partie = [F.nom, nu($('.travail .kicker'))];
    },
    impossible: async () => {
      donnees.discussions.lecture.principal = donnees.discussions.lecture.tiers;
      (await module('etat')).D.discussions.lecture.principal = donnees.discussions.lecture.tiers;
      await neuve();
      await clic('[data-discussion="basculer"]');
      ecrire('#c-msg', 'Faut-il un index ?');
      sorties.lecture = [nu($('.lecture')), $('.lecture').classList.contains('ko')];
      await clic('#c-send');
      await souffle(20);
      Object.assign(sorties, { refus: nu($('#sheet-err span')), saisie: saisie().texte });
    },
    discussion: async () => {
      openBranch('discussion/index', 'conversation');
      await souffle(20);
      Object.assign(sorties, { kicker: nu($('#sheet-head .kicker')), titre: nu($('#sheet-title')), quick: tous('.quick button'), lecture: nu($('.lecture')), boutons: tous('.vers-tache').length });
      ecrire('#c-msg', 'Et sur disque ?');
      await clic('#c-send');
      await souffle(20);
      await clic('#sheet-tabs [data-onglet="details"]');
      await souffle(20);
      sorties.details = [tous('#sheet-body .actions .btn').slice(0, 2), /undefined|NaN/.test($('#sheet-body').textContent), !!$('.contexte li'), $('#ch-choix select').value];
      await clic('#sheet-body [data-discussion="archiver"]');
      sorties.demande = nu($('#sheet-title'));
      await clic('[data-discussion="archiver-oui"]');
      await souffle(20);
      sorties.reste = tous('#encours h2');
    },
    toute: async () => {
      openBranch('discussion/index', 'conversation');
      await souffle(20);
      await clic('.quick [data-discussion="transformer"]');
      await souffle(20);
      Object.assign(sorties, { saisie: saisie(), cites: tous('.cites span'), avant: envois.length, toast: nu($('#toast')) });
      await clic('[data-discussion="sans-point"]');
      await clic('#c-send');
      await souffle(20);
    },
    message: async () => {
      openBranch('discussion/index', 'conversation');
      await souffle(20);
      await clic('[data-discussion="message"][data-id="m2"]');
      await souffle(20);
      sorties.saisie = saisie();
    },
    archivee: async () => {
      await clic('.finies[data-contexte="finies"]');
      await souffle(20);
      sorties.liste = tous('.finie');
      await clic('.finie');
      await souffle(20);
      sorties.kicker = nu($('#sheet-head .kicker'));
      await clic('#sheet-foot [data-discussion="transformer"]');
      await souffle(20);
      sorties.saisie = saisie();
    },
    tout: async () => { // une tâche neuve : Discuter, le chantier et le conseil de compte, ensemble
      await neuve();
      ecrire('.quick select', 'refonte de la recherche', 'change');
      await souffle(20);
      const vu = () => ({ quick: tous('.quick button')[0], chantier: $('.quick select').value, conseil: tous('#c-haut .conseil p'), vers: tous('#c-haut .conseil button'), haut: [...$('#c-haut').children].map((x) => x.className.split(' ').at(-1)) });
      sorties.tache = vu();
      await clic('[data-discussion="basculer"]');
      sorties.discussion = vu();
      await clic('#c-haut .conseil [data-account]');
      sorties.pris = { compte: $('#sheet-tabs [aria-pressed="true"]').dataset.account, lecture: nu($('.lecture')), ...vu() };
      (await module('brouillons')).changerCompte((await module('fiche')).F.nom, 'second'); // un compte qui ne garantit rien : il le dit, sans conseiller par-dessus
      sorties.refuse = { lecture: $('.lecture').classList.contains('ko'), ...vu() };
    },
    suite: async () => { // « Passer la main à… », dans une discussion puis dans une tâche
      const offerts = () => [...window.document.querySelectorAll('[data-choix="compte"] option')].map((x) => x.value);
      openBranch('discussion/index', 'conversation');
      await souffle(20);
      Object.assign(sorties, { discussion: offerts(), conseil: tous('#c-haut .conseil button') });
      await clic('#c-haut .conseil [data-account]');
      sorties.message = [$('[data-choix="compte"]').value, $('#c-msg').value];
      openBranch(a, 'conversation');
      await souffle(20);
      sorties.tache = offerts();
    },
    sous: async () => { // ses sous-agents, comme ceux d'une tâche
      openBranch('discussion/index', 'conversation');
      await souffle(20);
      Object.assign(sorties, { lots: tous('.lot > summary'), confies: tous('.lot .sous-agent'), gras: nu($('.lot .md strong, .lot .md b')), vivants: tous('.annexes .sous-agent') });
      await clic('.lot [data-sous-agent="s1"]');
      await souffle(20);
      sorties.sien = [nu($('.tete-sous b')), /Deux index\./.test($('#sheet-body').textContent)];
    },
    sait: async () => { // ce que l'agent a reçu : le chantier et les notes y sont ; un chantier, lui, n'a pas d'agent
      for (const nom of ['discussion/index', a]) {
        openBranch(nom, 'details');
        await souffle(20);
        await clic('[data-contexte="sait"]');
        await souffle(20);
        sorties[nom] = [...window.document.querySelectorAll('#transmis .transmis')].map((x) => x.textContent).filter((x) => x.includes('<chantier>') && x.includes('<notes>')).length;
      }
      await clic('[data-close]');
      await clic('[data-chantier="ouvrir"][data-id="recherche"]');
      await souffle(20);
      sorties.chantier = [!!$('#chantier [data-contexte="neuf"]'), !!$('#chantier [data-contexte="sait"]')];
    },
    explorateur: async () => {
      const voir = async (branche) => {
        await clic('#main-card [data-explorer="ouvrir"]');
        await souffle(30);
        if (branche) { $('#ex-branche').value = branche; $('#ex-branche').dispatchEvent(new window.Event('change', { bubbles: true })); await souffle(30); }
        window.document.body.insertAdjacentHTML('beforeend', '<button id="essai" data-explorer="fichier"></button>');
        $('#essai').dataset.chemin = EXPLORE; $('#essai').click(); $('#essai').remove();
        await souffle(30);
      };
      await voir();
      await clic('[data-explorer="conversation"]');
      sorties.offertes = [...window.document.querySelectorAll('[data-explorer="confier"]')].map((x) => x.dataset.nom);
      await clic('[data-explorer="confier"][data-nom="discussion/index"]');
      sorties.ajoute = [nu($('#sheet-title')), $('#c-msg').value.includes(EXPLORE), envois.length];
      await clic('[data-close]');
      await voir();
      await clic('[data-explorer="tache"]');
      sorties.sans = saisie().chantier || '';
      await clic('[data-close]');
      await voir(a); // la branche d'une tâche du chantier
      await clic('[data-explorer="tache"]');
      sorties.regardee = [saisie().chantier, saisie().texte.includes(EXPLORE)];
      ecrire('.quick select', '+', 'change');
      ecrire('[data-chantier-nom]', 'Nouvel objectif', 'change');
      await souffle(20);
      await clic('[data-close]');
      await voir();
      await clic('[data-explorer="tache"]');
      sorties.choisi = saisie().chantier; // celui choisi dans la saisie laissée de côté
    },
    longue: async () => { // tout ne tient pas : ses dernières demandes d'abord, et la fin
      conv.messages = [...Array(40)].flatMap((_, k) => [dit(`q${k}`, 'moi', `Question ${k} ${'x'.repeat(900)}`, T - 9000 + 2 * k), dit(`r${k}`, 'agent', `Réponse ${k} ${'y'.repeat(12000)}`, T - 8999 + 2 * k)]);
      openBranch('discussion/index', 'conversation');
      await souffle(20);
      await clic('.quick [data-discussion="transformer"]');
      await souffle(20);
      const { texte } = saisie();
      Object.assign(sorties, { taille: texte.length, premiere: texte.includes('Question 0 '), derniere: texte.includes('Question 39 '), fin: texte.includes('Réponse 39 '), coupes: texte.split('[…]').length - 1 });
    }
  })[parcours]();
  return { ...sorties, envois, brouillons };
});
