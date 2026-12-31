// La fiche de contexte, ce qui serait transmis à un autre agent, le fil d'une tâche à travers ses agents, les tâches finies (page_faux.cjs).
// Lancé par test_page_contexte.py : parcours.
const path = require('path'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3], { A, T, sha } = projet, a = `tache/${A}`;
const donnees = projet.donnees(), recus = [], envois = [];
donnees.finies = { nombre: 2, pr: { 42: 'panneau-filtres' }, commits: { [sha('m12')]: 'onglet-semaine' } };
const dit = (id, qui, t, texte, compte) => ({ id, qui, t, texte, compte, actions: 0 });
const conv = { ...projet.echanges(), compte: 'principal', tache: A, tronque: true, messages: [dit('m3', 'moi', T - 900, 'Et sur mobile ?', 'second'), dit('m4', 'agent', T - 800, 'Aussi.', 'second'), dit('m5', 'moi', T - 700, 'Garde la deuxième', 'principal'), dit('m6', 'agent', T - 600, 'Fait.', 'principal')] };
const GENRES = [['objectif', 'Objectif'], ['decision', 'Décisions'], ['verifie', 'Contrôles faits'], ['reste', 'Reste à vérifier']];
const point = (id, genre, texte, plus = {}) => ({ id, genre, texte, t: T - 500, par: 'principal', preuve: '', rate: false, regle: false, ...plus });
const fiche = { tache: A, genres: GENRES, fin: null, constats: [{ par: 'ci', ok: true, dit: 'CI de la PR #7 réussie' }],
  points: [point('D1', 'decision', 'On garde <b>SQLite</b>'), point('V1', 'verifie', 'Le tri marche'), point('V2', 'verifie', 'npm test', { preuve: 'test en échec, code 1', rate: true }), point('R1', 'reste', 'Un vrai téléphone'), point('D2', 'decision', 'Un cache', { regle: true })] };
const finie = { ...fiche, tache: 'panneau-filtres', fin: { titre: 'le panneau des filtres', t: T, pr: 42 } };
const su = { texte: 'Tu reprends la tâche\n<fiche>\nD1 <b>', recu: { compte: 'principal', t: T - 7200, texte: 'Trie la liste\n\n(Tâche <b>)' }, regles: [{ fichier: 'AGENTS.md', texte: 'Teste <avant>', lien: '' }, { fichier: 'CLAUDE.md', texte: '', lien: 'AGENTS.md' }] };
let refus = null;
const repondre = (url, opts) => {
  const route = url.replace('/__versions/', '');
  if (route === 'donnees') return rendre(donnees);
  if (route === `conversation/${A}`) return rendre(JSON.parse(JSON.stringify(conv)));
  if (route === 'conversation/pourquoi-ce-tri') return rendre({ tache: 'pourquoi-ce-tri', messages: [], etat: 'demarre', etape: 'worktree', t: Date.now() / 1000, joignable: false }); // rouverte à l'instant
  if (!route.startsWith('contexte/')) return null;
  if (route === 'contexte/rouvrir') { envois.push(JSON.parse(opts.body)); if (refus) return rendre(...refus); donnees.finies.nombre = 1; return rendre({ tache: 'pourquoi-ce-tri' }); }
  if (opts && opts.method === 'POST') { envois.push(JSON.parse(opts.body)); return refus ? rendre(...refus) : rendre({ ...fiche, points: [...fiche.points, point('D3', 'decision', 'Un index', { par: 'proprietaire' })] }); }
  recus.push(route.slice(9));
  return rendre({ [`fiche/${A}`]: fiche, [`transmis/${A}/second`]: su, [`transmis/${A}`]: su, [`echanges/${A}/m3`]: { messages: [dit('m1', 'moi', T - 9000, 'Trie la liste', 'second'), dit('m2', 'agent', T - 8900, 'Deux pistes.', 'second'), dit('m3', 'moi', T - 900, 'Et sur mobile ?', 'second')], tronque: false },
    finies: { finies: [{ nom: 'panneau-filtres', titre: 'le panneau des filtres', t: T, pr: 42 }] }, 'fiche/panneau-filtres': finie, 'echanges/panneau-filtres': { messages: [{ ...dit('x1', 'moi', T - 50, 'Range le panneau', 'second'), images: ['a.png'] }, dit('x2', 'agent', T - 40, 'Rangé.', 'parti')], tronque: true },
    'fiche/pourquoi-ce-tri': { ...fiche, tache: 'pourquoi-ce-tri', fin: { titre: 'pourquoi ce tri ?', t: T, pr: null, compte: 'second', rouvrable: true } }, 'echanges/pourquoi-ce-tri': { messages: [{ ...dit('y1', 'moi', T - 50, 'Pourquoi ce tri ?', 'second'), images: ['0123456789abcdef.png'] }, dit('y2', 'agent', T - 40, 'Parce que.', 'second')], tronque: false },
    'echanges/panneau-filtres/x1': { messages: [dit('x0', 'moi', T - 60, 'Bonjour', 'second')], tronque: false } }[route.slice(9)] || { erreur: 'inconnu' });
};

finir(async () => {
  const { window, $, clic, ecrire, module } = await ouvrir(page, repondre), { openBranch } = await module('fiche'), { loadConv } = await module('conversation'), sorties = {};
  const nu = (x) => (x ? x.textContent.replace(/\s+/g, ' ').trim() : null), tous = (s) => [...window.document.querySelectorAll(s)].map(nu), fil = () => [...window.document.querySelectorAll('.conv > *')].filter((x) => !x.classList.contains('when')).map(nu);
  await ({
    fil: async () => {
      openBranch(a, 'conversation');
      await souffle(20);
      sorties.avant = fil();
      await clic('[data-contexte="avant"]');
      await souffle(20);
      sorties.remonte = fil();
      conv.messages = [...conv.messages.slice(2), dit('m7', 'moi', T - 500, 'Merci', 'principal')]; // le service ne rend que la fin
      await loadConv();
      sorties.relu = fil();
    },
    transmis: async () => {
      openBranch(a, 'conversation');
      await souffle(20);
      ecrire('#c-msg', 'Applique la deuxième');
      sorties.sans = !!$('[data-contexte="transmis"]');
      ecrire('[data-choix="compte"]', 'second', 'change');
      sorties.cout = nu($('.cout'));
      await clic('[data-contexte="transmis"]');
      await souffle(20);
      Object.assign(sorties, { titre: nu($('#sheet-title')), texte: $('.transmis').textContent, gras: !!$('.transmis b'), volets: tous('#transmis summary') });
      await clic('[data-contexte="revenir"]');
      await souffle(20);
      sorties.retour = [$('#c-msg').value, $('[data-choix="compte"]').value, nu($('.cout'))];
    },
    sait: async () => {
      openBranch(a, 'details');
      await souffle(20);
      const voir = async () => { await clic('[data-contexte="sait"]'); await souffle(20); return { titre: nu($('#sheet-title')), volets: tous('#transmis summary'), ouverts: tous('#transmis details[open] summary'), textes: [...window.document.querySelectorAll('.transmis')].map((x) => x.textContent), notes: tous('#transmis .note'), boutons: tous('#transmis .btn'), gras: !!$('.transmis b') }; };
      sorties.su = await voir();
      await clic('#transmis [data-onglet="details"]');
      await souffle(20);
      sorties.retour = !!$('[data-contexte="sait"]');
      Object.assign(su, { recu: null, regles: [] });
      sorties.rien = await voir();
    },
    fiche: async () => {
      openBranch(a, 'details');
      await souffle(20);
      Object.assign(sorties, { titres: tous('.contexte h5'), points: tous('.contexte li'), gras: !!$('.contexte li b') });
      await clic('[data-ref="D1"]');
      sorties.champ = [$('.recrire textarea').value, !!$('[data-contexte="verifier"]')];
      ecrire('.recrire textarea', 'On garde SQLite, en lecture');
      (await module('fiche')).renderFiche(true); // un rafraîchissement pendant qu'il écrit
      await souffle(20);
      sorties.garde = $('.recrire textarea').value;
      refus = [{ erreur: 'une phrase de 3 à 400 caractères' }, 400];
      await clic('[data-contexte="garder"]');
      sorties.refus = [nu($('#sheet-err span')), $('.recrire textarea').value];
      refus = null;
      await clic('[data-contexte="garder"]');
      sorties.note = [!!$('.recrire'), tous('.contexte li').some((x) => x.includes('D3 · noté par toi'))];
      await clic('[data-ref="R1"]');
      await clic('[data-contexte="verifier"]');
      await clic('[data-contexte="neuf"]');
      ecrire('.recrire select', 'reste');
      ecrire('.recrire textarea', 'La migration');
      await clic('[data-contexte="garder"]');
    },
    finies: async () => {
      sorties.bouton = nu($('.finies'));
      await clic('.finies');
      await souffle(20);
      sorties.liste = tous('.finie');
      await clic('.finie');
      await souffle(20);
      Object.assign(sorties, { titre: nu($('#sheet-title')), fil: fil(), images: !!$('.conv img') });
      await clic('[data-contexte="avant"]');
      await souffle(20);
      sorties.remonte = fil();
      await clic('[data-volet="fiche"]');
      sorties.fiche = [tous('.contexte h5').length, !!$('.contexte li button'), !!$('[data-contexte="neuf"]')];
      const { L } = await module('arbre'), { openCommit } = await module('fiche');
      for (const nom of ['m14', 'm12', 'm11']) { openCommit(L.rows.findIndex((x) => x.c.s === sha(nom))); (sorties.commits ||= []).push(($('[data-contexte="finie"]') || { dataset: {} }).dataset.nom || null); }
    },
    rouvrir: async () => {
      const { relire } = await module('contexte'), pied = () => [!!$('#r-mot'), tous('#sheet-foot .btn')];
      await relire('panneau-filtres');
      sorties.avec_pr = pied();
      await relire('pourquoi-ce-tri');
      Object.assign(sorties, { sans_pr: pied(), images: !!$('.conv img') });
      while (!$('#sheet-root').classList.contains('open')) await souffle(); // personne ne touche un bouton avant que la fiche soit là
      await clic('[data-contexte="rouvrir"]');
      sorties.vide = nu($('#sheet-err span'));
      ecrire('#r-mot', 'Et par nom ?');
      await clic('[data-volet="fiche"]');
      sorties.garde = $('#r-mot').value;
      refus = [{ erreur: 'la tâche démarre encore : dans un instant' }, 400];
      await clic('[data-contexte="rouvrir"]');
      sorties.refus = [nu($('#sheet-err span')), $('#r-mot').value];
      refus = null;
      await clic('[data-contexte="rouvrir"]');
      await souffle(20);
      Object.assign(sorties, { titre: nu($('#sheet-title')), puce: tous('#sheet-head .chip'), dit: fil().filter((x) => x.includes('Et par nom ?')).length, finies: nu($('.finies')) });
      const garde = JSON.parse(window.localStorage.getItem(Object.keys(window.localStorage).find((k) => k.endsWith('versions-departs'))));
      sorties.depart = garde.map((d) => [d.tache, d.rouverte, d.texte]);
    },
    autre: async () => { // un autre compte admis sur la page
      sorties.bouton = !!$('.finies');
      openBranch(a, 'details');
      await souffle(20);
      sorties.fiche = !!$('.contexte');
    }
  })[parcours]();
  return { ...sorties, recus, envois };
});
if (parcours === 'autre') donnees.moi = { ...donnees.moi, proprietaire: false };
