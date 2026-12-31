// Un projet inventé pour les parcours de la page (page_*.cjs) : deux tâches en cours, une branche de Codex, trois PR passées,
// vingt-sept commits. Rien d'un vrai dépôt : titres, comptes et adresses sont d'exemple. Chaque appel rend une copie neuve.
// Les données sont celles du service seul : ce qu'un module du projet y ajoute (`ajouts`) n'y est pas d'office.
const T = 1797699580; // l'heure des données, un samedi à 17 h (UTC) : les âges, « aujourd'hui » et les prévisions en partent
const GITHUB = 'https://github.com/exemple/depot', SESSION = 'https://claude.ai/code/session_test';
const A = 'export-csv', B = 'tri-colonnes', C = 'delai-de-frappe'; // les trois tâches

// Le nom d'un commit devient une empreinte inventée, toujours la même.
const sha = (nom) => {
  let a = 0x811c9dc5, b = 0x1b873593;
  for (const c of nom) { a = Math.imul(a ^ c.charCodeAt(0), 16777619); b = Math.imul(b + c.charCodeAt(0), 0x85ebca6b) ^ (b >>> 13); }
  return (a >>> 0).toString(16).padStart(8, '0') + (b >>> 16 & 0xffff).toString(16).padStart(4, '0');
};
// nom, parents, heure, message, numéro de la PR fusionnée là, tête de sa branche. Du plus récent au plus ancien, comme `git log`.
const GRAPHE = [
  ['a3', ['a2'], 1797698700, 'feat: étape 3'],
  ['b2', ['b1'], 1797698700, 'feat: étape 2'],
  ['a2', ['a1'], 1797697200, 'feat: étape 2'],
  ['b1', ['m14'], 1797697200, 'feat: étape 1'],
  ['a1', ['m13'], 1797695700, 'feat: étape 1'],
  ['m14', ['m13'], 1797694200, 'feat(liste): le panneau des filtres se range sous la recherche (#42)', 42, 'p4'],
  ['p4', ['p3'], 1797693300, 'fix(liste): le panneau garde sa hauteur au retour'],
  ['p3', ['p2', 'm13'], 1797680000, "Merge remote-tracking branch 'origin/main' into tache/panneau-filtres"],
  ['m13', ['m12'], 1797672600, "fix(liste): le tri revient à l'ordre d'origine au troisième clic (#41)", 41, 'q2'],
  ['q2', ['q1'], 1797671000, 'test(liste): le tri au troisième clic'],
  ['p2', ['p1'], 1797668000, 'feat(liste): poignée du panneau, trois hauteurs'],
  ['p1', ['m12'], 1797655000, 'feat(liste): le panneau se range sous le tableau'],
  ['m12', ['m11'], 1797651000, 'feat(rapports): onglet Semaine, jour par jour'],
  ['r2', ['r1'], 1797645000, 'wip: flèches de tri empilées'],
  ['q1', ['m11'], 1797640000, "fix(liste): le tri revient à l'ordre d'origine"],
  ['r1', ['m11'], 1797635000, "feat(liste): essai d'un tri sur plusieurs colonnes"],
  ['m11', ['m10'], 1797629400, 'docs: décisions de la semaine'],
  ['m10', ['m9'], 1797607800, 'perf(liste): moitié moins de lignes dessinées hors écran'],
  ['m9', ['m8'], 1797586200, 'feat(notes): répondre à une note depuis la liste'],
  ['m8', ['m7'], 1797564600, 'chore: version 1.4.1'],
  ['m7', ['m6'], 1797543000, "fix(api): recherche d'un nom sans accent"],
  ['m6', ['m5'], 1797521400, 'feat(admin): page Journal'],
  ['m5', ['m4'], 1797499800, "refactor(liste): une seule horloge d'animation"],
  ['m4', ['m3'], 1797478200, 'feat(import): fichiers CSV par glisser-déposer'],
  ['m3', ['m2'], 1797456600, 'chore: version 1.4.0'],
  ['m2', ['m1'], 1797435000, 'fix(liste): filtre gardé au retour'],
  ['m1', [], 1797413400, 'feat(compte): inscription en une page']
];
if (new Set(GRAPHE.map(([nom]) => sha(nom))).size !== GRAPHE.length) throw new Error('deux commits inventés ont la même empreinte');

const conso = (traites, cache, nouveaux, ecrits, parts, cout, plus = {}) => ({ traites, cache, nouveaux, ecrits, part_cout: parts && { cache: parts[0], nouveaux: parts[1], ecrits: parts[2] }, cout, sans_prix: [], ...plus });
const ligne = (compte, modele, traites, cout) => ({ ...(compte && { compte }), modele, traites, cout, sans_prix: cout === null ? [modele] : [] });
const OPUS = 'claude-opus-5-5', FABLE = 'claude-fable-5-2', HAIKU = 'claude-haiku-5-5', ASTRA = 'gpt-6.3-astra';
const vue = (lettre, t, serie, note, l = 390, h = 844) => ({ image: `${lettre.repeat(16)}.webp`, mini: `${lettre.repeat(16)}-mini.webp`, l, h, t, ...(serie && { serie, note }) });
const CAPTURES = () => [
  { nom: 'Liste filtrée', appareil: 'telephone', theme: 'clair', serie: 3, avant: vue('a', 1797690600), etats: [vue('b', 1797692400, 1, 'Bouton en haut'), vue('b', 1797696000, 2, 'Colonnes choisies'), vue('b', 1797698700, 3, 'Liste plus aérée')] },
  { nom: 'Fichier prêt', appareil: 'telephone', theme: 'sombre', serie: 3, avant: null, etats: [vue('c', 1797698700, 3, 'Liste plus aérée')] },
  { nom: 'Liste, ordinateur', appareil: 'ordinateur', theme: 'clair', serie: 3, avant: vue('d', 1797690600, 0, '', 1280, 800), etats: [vue('e', 1797698700, 3, 'Liste plus aérée', 1280, 800)] }
];
// Ce que le service dit d'une PR à la CI verte, que personne n'a relue ni essayée (atboard/pr/controles.py).
const controle = exports.controle = (cle, nom, etat, dit, reserve) => ({ cle, nom, etat, dit, ...(reserve && { reserve }) });
const VERIFICATIONS = () => [controle('ci', 'CI', 'reussi', 'réussie sur cette version'), controle('relecture', 'Relecture', 'non_fait', "personne ne l'a relue", 'pas relue'), controle('essai', 'Ton essai', 'non_fait', 'aucun essai noté', 'pas essayée')];
const pr = (numero, titre, description, tete, plus = {}) => ({ numero, titre, description, url: `${GITHUB}/pull/${numero}`, etat: 'OPEN', brouillon: false, base: 'main', tete, auteur: 'exemple', fork: false, ci: 'ok',
  controles: [{ nom: 'Vérifications', etat: 'ok' }, { nom: 'Tests et construction', etat: 'ok' }], echecs: [], conflit: false, risque: 'moyen', exige: { rendu: true, accord: false, hors: [], installe: false, site: true, invisible: null, ecartee: null }, apercu_ouvert: false,
  relecture: null, relecture_demande: null, verifications: VERIFICATIONS(), ajouts: 120, retraits: 34, fichiers: 6, ...plus });
// Ce que le service juge d'une branche (atboard/pr/regles.py, atboard/pr/decider.py) : à refaire quand un scénario en change l'état.
const jugee = exports.jugee = (b) => {
  const c = b.tache && b.tache.conversation, travaille = !!(b.tache && b.tache.session && c && (c.etat === 'travaille' || c.detail));
  if (b.pr) b.pr.fusionnable = b.pr.etat === 'OPEN' && !b.pr.brouillon && b.pr.ci === 'ok' && !b.pr.conflit;
  b.a_decider = !!(b.pr && b.pr.fusionnable && !b.a_pousser && !travaille);
  return b;
};
const branche = (nom, tete, avance, retard, plus) => ({ nom, tete: sha(tete), perimee: false, date: 1797698700, type: 'active', avance, retard, locale: true, poussee: true, non_poussee: false, a_pousser: 0, pr: null, tache: null, ...plus });
const TACHES = {
  [A]: { nom: A, titre: 'Export CSV de la liste', description: "La liste s'exporte en CSV, avec les filtres en cours." },
  [B]: { nom: B, titre: "Tri : un clic sur l'en-tête trie la colonne", description: "Le premier clic trie, le second inverse l'ordre." },
  [C]: { nom: C, titre: 'Recherche moins nerveuse à la frappe', description: 'La recherche attend la fin de la frappe.' }
};
const PR43 = () => pr(43, "feat(liste): un clic sur l'en-tête trie la colonne", TACHES[B].description, sha('b2'));
const passee = (numero, titre, nom, etat, tete, fusion, date, commits) => ({ numero, titre, nom: `tache/${nom}`, etat, tete: sha(tete), fusion: fusion && sha(fusion), date, commits, url: `${GITHUB}/pull/${numero}` });
const MEMOIRE = { total: 8589934592, dispo: 4294967296, agents: 2147483648, agents_max: 5368709120 };

// La base : A travaille, sans PR encore (compte principal) ; B a la sienne, ouverte, et son agent arrêté (compte second).
exports.donnees = () => ({
  genere: T, github: true, depot: GITHUB, main: { tete: sha('m14'), locale: sha('m14'), date: 1797694200 },
  branches: [
    branche(`tache/${A}`, 'a3', 3, 1, { tache: { ...TACHES[A], cree: 1797690600, compte: 'principal', session: true, activite: T - 40, conversation: { etat: 'travaille', joignable: true, question: null, extrait: null }, captures: CAPTURES() } }),
    branche(`tache/${B}`, 'b2', 2, 0, { pr: PR43(), tache: { ...TACHES[B], cree: 1797690600, compte: 'second', session: false, activite: T - 40, conversation: { etat: 'arretee', joignable: false, question: null, extrait: null }, captures: null } })
  ],
  passees: [
    passee(42, 'feat(liste): le panneau des filtres se range sous la recherche (#42)', 'panneau-filtres', 'MERGED', 'p4', 'm14', 1797694200, 4),
    passee(41, "fix(liste): le tri revient à l'ordre d'origine au troisième clic (#41)", 'tri-troisieme-clic', 'MERGED', 'q2', 'm13', 1797672600, 2),
    passee(40, 'feat(liste): tri sur plusieurs colonnes', 'tri-multiple', 'CLOSED', 'r2', null, 1797646000, 2)
  ],
  commits: GRAPHE.map(([nom, parents, t, m, numero, tete]) => ({ s: sha(nom), p: parents.map(sha), t, m, ...(numero && { pr: numero, f: sha(tete) }) })),
  fusions: {
    42: { numero: 42, titre: 'feat(liste): le panneau des filtres se range sous la recherche (#42)', branche: 'tache/panneau-filtres', url: `${GITHUB}/pull/42`, ajouts: 212, retraits: 48, fichiers: 7, auteur: 'exemple' },
    41: { numero: 41, titre: "fix(liste): le tri revient à l'ordre d'origine au troisième clic (#41)", branche: 'tache/tri-troisieme-clic', url: `${GITHUB}/pull/41`, ajouts: 36, retraits: 9, fichiers: 3, auteur: 'exemple' }
  },
  agents: { comptes: { principal: { sessions: 2, capacite: 4, serveur: true }, second: { sessions: 0, capacite: 2, serveur: true }, codex: { occupe: false } },
    quotas: { principal: { semaine: 31, fenetre: 12, releve: T - 280 }, second: { semaine: 8, fenetre: 0, releve: T - 280 }, codex: { semaine: 44, fenetre: 20, releve: T - 280 } }, memoire: { ...MEMOIRE } },
  apercu: { etat: 'aucun' }, modeles: { principal: ['fable', 'opus', 'sonnet', 'haiku'], second: ['opus', 'sonnet', 'haiku'] }, moi: { vue: null, proprietaire: true }
});

// Ce qu'un module du projet peut ajouter aux données : les versions annoncées, et ce qui est parti en production.
exports.ajouts = () => ({ jalons: { [sha('m8')]: ['v1.4.1'], [sha('m3')]: ['v1.4.0'] },
  // La 1.4.0 y est deux fois : revenue en arrière, elle est repartie en production. L'historique ne la dit qu'une.
  livraisons: [{ composant: 'site', version: '1.4.0', sha: sha('m4'), date: T - 4 * 86400 }, { composant: 'site', version: '1.4.1', sha: sha('m10'), date: T - 86400 }, { composant: 'site', version: '1.4.0', sha: sha('m4'), date: T - 3 * 86400 }, { composant: 'api', version: '2.0.3', sha: sha('m10'), date: T - 86400 }] });

// Avec ce que chaque compte a dépensé, ses limites, et une branche de Codex : ce que montrent les cartes et les carrés du bandeau.
exports.comptes = () => {
  const d = exports.donnees(), [a, b] = d.branches, remarque = (id, gravite, ligne_, titre, corrige, en_cours) => ({ id, gravite, ou: `app/src/liste/tri.ts:${ligne_}`, texte: titre, statut: 'nouveau', titre, corrige, en_cours });
  Object.assign(a, { compte: 'principal' });
  Object.assign(a.tache, { cree: 1797519780, conversation: { etat: 'attend', joignable: true, question: null, extrait: null, compte: 'principal', modele: OPUS, effort: 'xhigh', detail: 'autorisation', url: SESSION },
    jetons: conso(50420000, 48700000, 1400000, 320000, [32, 43, 25], 30.06, { debut: 1797519780, conversations: 3, lignes: [ligne('principal', OPUS, 39340000, 19.28), ligne('principal', FABLE, 6450000, 7.78), ligne('second', OPUS, 4630000, 3.0)] }) });
  delete a.tache.activite;
  Object.assign(b, { compte: 'second', avance: 6 });
  Object.assign(b.pr, { echecs_passes: [{ nom: 'Tests et construction', corrige: true }], relecture: { a_jour: false, sha: 'e'.repeat(40), date: '2026-12-19T15:40:00Z', relecteur: 'codex', tours: 1, relecteurs: { codex: { date: '2026-12-19T15:40:00Z', a_jour: false } },
    resume: 'Trois points à reprendre.', bloquantes: 0, importantes: 3, mineures: 1, resolues: [], remarques: [
      remarque('R1', 'important', 21, "L'ordre saute si la liste se recharge", false, true), remarque('R2', 'important', 22, 'Le second clic ignore les lignes épinglées', false, true),
      remarque('R3', 'important', 23, 'Le tri reste actif sur une liste vide', true, false), remarque('R4', 'mineur', 24, 'Un libellé dit encore « ordre »', false, false)] } });
  b.pr.verifications = [controle('ci', 'CI', 'reussi', 'réussie sur cette version'), controle('relecture', 'Relecture', 'a_refaire', "faite sur une version d'avant, le code a changé depuis", "relue sur une version d'avant"),
    controle('corrections', 'Corrections', 'non_fait', "3 remarques à corriger ; 1 de plus : l'agent les dit corrigées", '3 remarques à corriger'), controle('verification', 'Corrections relues', 'non_fait', "personne n'a relu ces corrections", 'corrections pas relues'), controle('essai', 'Ton essai', 'non_fait', 'aucun essai noté', 'pas essayée')];
  Object.assign(b.tache, { cree: 1797688780, session: true, conversation: { etat: 'travaille', joignable: true, question: null, extrait: null, compte: 'second', modele: OPUS, effort: 'medium', detail: null },
    jetons: conso(6270000, 5900000, 310000, 60000, [25, 50, 25], 4.736, { debut: 1797688780, conversations: 1, lignes: [ligne('second', OPUS, 6270000, 4.736)] }) });
  delete b.tache.activite;
  d.branches.push(branche('codex/libelles-lisibles', 'b2', 1, 0, { date: 1797681580, compte: 'codex',
    pr: pr(44, 'Libellés lisibles sur fond sombre', 'Un contour clair suit le texte ; la taille ne change pas.', 'c'.repeat(40), { auteur: 'chatgpt-codex-connector', risque: 'faible' }) }));
  const couts = [[83880000, 81000000, 2300000, 580000, [36, 39, 26], 45.28, { debut: 1797521400, fin: 1797694200, conversations: 4, lignes: [ligne('principal', OPUS, 74400000, 38.84), ligne('second', OPUS, 9480000, 6.44)] }],
    [14600000, 14000000, 500000, 100000, [33, 44, 23], 8.6, { debut: 1797586200, fin: 1797672600, conversations: 1, lignes: [ligne('second', OPUS, 14600000, 8.6)] }],
    [3350000, 3100000, 200000, 50000, [20, 48, 32], 3.14, { debut: 1797559600, fin: 1797646000, conversations: 1, lignes: [ligne('principal', OPUS, 3350000, 3.14)] }]];
  d.passees.forEach((q, i) => { q.jetons = conso(...couts[i]); });
  const releve = { releve: T - 220 }, sans = (jour) => ({ part_cout: null, cout: null, sans_prix: [ASTRA, 'relecture'], modeles: [ligne('', 'relecture', jour ? 12930000 : 58000000, null), ligne('', ASTRA, jour ? 6550000 : 19600000, null)] });
  d.agents.comptes = {
    principal: { sessions: 2, capacite: 4, serveur: true, conso: {
      jour: conso(113320000, 109400000, 3200000, 720000, [33, 43, 24], 66.713, { modeles: [ligne('', OPUS, 101000000, 49.84), ligne('', FABLE, 11800000, 16.84), ligne('', HAIKU, 520000, 0.033)] }),
      semaine: conso(1425500000, 1377100000, 39800000, 8600000, [33, 43, 23], 824.233, { modeles: [ligne('', OPUS, 1248400000, 625.6), ligne('', FABLE, 173100000, 198.4), ligne('', HAIKU, 4000000, 0.233)] }) } },
    second: { sessions: 1, capacite: 2, serveur: true, conso: {
      jour: conso(25000000, 24000000, 800000, 200000, [32, 41, 27], 14.88, { modeles: [ligne('', OPUS, 25000000, 14.88)] }),
      semaine: conso(63700000, 61000000, 2200000, 500000, [31, 43, 26], 38.92, { modeles: [ligne('', OPUS, 63700000, 38.92)] }) } },
    codex: { occupe: false, conso: { jour: conso(19480000, 18100000, 1300000, 80000, null, null, sans(true)), semaine: conso(77600000, 72000000, 5300000, 300000, null, null, sans(false)) } }
  };
  d.agents.quotas = {
    principal: { ...releve, semaine: 83, semaine_fin: 1797930000, fenetre: 12, fenetre_fin: 1797708600, modeles: { Fable: { semaine: 29, semaine_fin: 1797930000 } } },
    second: { ...releve, semaine: 8, semaine_fin: 1797966000, fenetre: 0 },
    codex: { ...releve, semaine: 44, semaine_fin: 1797969600, fenetre: 20, fenetre_fin: 1797703200 }
  };
  delete d.modeles;
  return d;
};

// Ce que la machine porte (/traitements.json) : la tâche A, et une session ouverte hors de toute tâche.
exports.traitements = () => ({ v: 1, t: T + 15, releve: T + 15, github_releve: T + 15, en_cours: [], attente: [], termines: [],
  machine: { etat: 'calme', cause: null, attente_memoire_pct: 0, charge: 0.8, coeurs: 4, memoire_mo: 16000, dispo_mo: 8320, swap_mo: 300, agents_mo: 2300, agents_frein_mo: 8192 },
  taches: [
    { groupe: A, tache: A, branche: `tache/${A}`, titre: TACHES[A].titre, pr: null, compte: 'principal', agent: 'travaille', depuis: T - 9000, mo: 820, jetons: conso(50420000, 48700000, 1400000, 320000, [32, 43, 25]) },
    { groupe: 'Session Claude', tache: null, branche: null, titre: 'Session Claude', pr: null, compte: 'principal', agent: 'attend', depuis: T - 18000, mo: 310, jetons: conso(8400000, 8100000, 260000, 40000, [50, 28, 22]) }
  ] });

// Une conversation déjà commencée, avec une image et deux fichiers joints.
exports.echanges = () => ({ etat: 'attend', modele: OPUS, effort: 'xhigh', contexte: 310000, fenetre: 400000, chaud_jusqua: T + 2420, joignable: true, tache: A, actions_en_cours: 0, compte: 'principal', messages: [
  { id: 'm1', qui: 'moi', t: T - 1580, texte: "Le fichier s'ouvre mal dans le tableur, regarde.", actions: 0, images: ['0123456789abcdef.jpg'] },
  { id: 'm2', qui: 'agent', t: T - 1180, texte: "Vu : les accents partaient dans un autre codage. Le fichier sort maintenant en UTF-8, et le tableur le lit du premier coup.", actions: 6 },
  { id: 'm2b', qui: 'moi', t: T - 1020, texte: '', actions: 0, fichiers: [{ nom: '0123456789abcdef.gz', origine: 'export du 19 décembre, 40 000 lignes.csv.gz', taille: '3,2 Mo' }, { nom: '0123456789abcdee.pdf', origine: 'mesures.pdf', taille: '240 ko' }] },
  { id: 'm3', qui: 'agent', t: T - 880, texte: "C'est poussé. Je passe au choix des colonnes, ou tu veux d'abord regarder ?", actions: 3 }] });

const suivie = (compte, plus) => ({ compte, debut: 1797690600, etat: 'attend', joignable: true, question: null, extrait: null, url: SESSION, dernier: T + 320, modele: OPUS, effort: 'xhigh', contexte: 182000, fenetre: 1000000, chaud_jusqua: null, detail: null, ...plus });
const COMMANDE = ['set -euo pipefail', 'for jeu in petit moyen grand; do', '  python3 scripts/essais/tri.py \\', '    --jeu "$jeu" \\', '    --colonne nom --colonne date --colonne montant --colonne etat \\', '    --sortie "/tmp/tri/$jeu.json"', 'done',
  'python3 scripts/essais/comparer.py \\', '  --avant /tmp/tri-main \\', '  --apres /tmp/tri \\', '  --ecart-max 0.5 \\', '  > /tmp/tri/rapport.txt', 'rm -rf /tmp/tri-main', 'tail -n 20 /tmp/tri/rapport.txt'].join('\n');

// Trois tâches qui attendent le propriétaire : une question à deux volets (A), une commande (B), un fichier à modifier (C).
exports.demandes = () => {
  const d = exports.donnees(), question = 'Où ranger les derniers exports ? Sur quels écrans ?', attente = (n, genre, outil, nom, extrait, plus) => ({ id: `${n}`.padStart(16, '0'), empreinte: `${n}`.padStart(64, '0'), genre, agent: null, t: T + 320, repondable: true, outil, nom, extrait, ...plus });
  const attentes = {
    [A]: attente(1, 'question', 'AskUserQuestion', 'AskUserQuestion', question, { questions: [
      { question: 'Où ranger les derniers exports ?', titre: 'Emplacement', plusieurs: false, choix: [{ nom: 'Sous le bouton', description: "Visibles dès l'ouverture, avant de choisir.", apercu: '' }, { nom: 'Dans un menu', description: 'Le bouton reste seul ; un geste de plus pour les revoir.', apercu: '' }] },
      { question: 'Sur quels écrans ?', titre: 'Écrans', plusieurs: true, choix: ['Téléphone', 'Tablette', 'Ordinateur'].map((nom) => ({ nom, description: '', apercu: '' })) }] }),
    [B]: attente(2, 'autorisation', 'Bash', 'Commande', `${COMMANDE.slice(0, 200)}…`, { parties: [{ nom: '', texte: "Comparer le tri avant et après, puis effacer l'ancienne série", dit: true }, { nom: '', texte: COMMANDE }, { nom: 'timeout', texte: '600000' }] }),
    [C]: attente(3, 'autorisation', 'Edit', 'Modifier un fichier', '/etc/exemple/essai/recherche.conf', { parties: [{ nom: '', texte: '/etc/exemple/essai/recherche.conf' }, { nom: '', lignes: [[' ', '[recherche]'], ['-', 'delai = 0.2'], ['+', 'delai = 0.35'], ['+', 'accents = non'], [' ', ''], [' ', '[liste]']] }] })
  };
  const messages = { [A]: ["L'export devrait garder les filtres en cours.", "Le bouton passe en haut et le fichier suit les filtres. Il me reste deux choix à faire avec toi."], [B]: ["L'ordre saute quand la liste se recharge.", "Le saut venait du rechargement, qui oubliait la colonne triée. Je compare les trois jeux avant et après."], [C]: ['La recherche part à chaque lettre.', 'Je règle le délai et je vérifie.'] };
  const conversation = (nom, entiere) => { const { empreinte, questions, parties, ...courte } = attentes[nom]; return suivie('principal', { question: nom === A ? question : null, detail: nom === A ? 'question' : 'autorisation', attentes: [entiere ? attentes[nom] : courte] }); };
  d.genere = T + 400;
  d.branches.push(branche(`tache/${C}`, 'b1', 1, 0, { tache: { ...TACHES[C], cree: 1797690600, compte: 'second', session: true, activite: T - 40, captures: [] } }));
  for (const b of d.branches) Object.assign(b, { date: T + 20 }, { tache: { ...b.tache, session: true, captures: [], conversation: conversation(b.tache.nom, false) } });
  const conversations = Object.fromEntries([A, B, C].map((nom) => [nom, { ...conversation(nom, true), tache: nom, actions_en_cours: 1, messages: [{ id: 'm1', qui: 'moi', t: T - 3480, texte: messages[nom][0], actions: 0 }, { id: 'm2', qui: 'agent', t: T + 300, texte: messages[nom][1], actions: 12 }] }]));
  return { donnees: d, conversations };
};

// B au travail : une action en cours, deux sous-agents vivants et un fini, une attente en arrière-plan.
exports.activite = () => {
  const d = exports.donnees(), [a, b] = d.branches, V = '/__versions';
  d.genere = T + 400;
  for (const x of [a, b]) Object.assign(x, { date: T + 20 }, { tache: { ...x.tache, session: true, captures: [], conversation: suivie('principal', { attentes: [], etat: x === a ? 'attend' : 'travaille', nb_sous_agents: x === a ? 0 : 2 }) } });
  const sous = (id, nom, type, etat, t, action, plus) => ({ id, nom, type, etat, t, actions: action ? [action] : [], ouvre: true, ...plus }), debut = [{ id: 'm1', qui: 'moi', t: T - 1480, texte: "L'ordre saute quand la liste se recharge.", actions: 0 }, { id: 'm2', qui: 'agent', t: T - 1180, texte: "Le saut vient du rechargement, qui oublie la colonne triée. J'ai un choix à te laisser.", actions: 12 }];
  const chercher = sous('a11', "Chercher où l'ordre est gardé", 'Explore', 'travaille', T - 220, 'Lire un fichier · tri.ts'), relire = sous('a12', "Relire les essais de l'an dernier", 'general-purpose', 'travaille', T - 100, 'Comparer les deux séries de mesures');
  const finis = [sous('a10', "Lister les écrans qui montrent l'ordre", 'Explore', 'fini', T - 1160, null, { duree: 65, jetons: 41200, resultat: 'Trois écrans : **la liste**, l\'export et le panneau.' }), sous('a9', 'Mesurer le rechargement', '', 'rate', T - 1150, null, { duree: 175, ouvre: false })];
  const action = (texte, etat = '', sous_agent = null) => ({ texte, t: T - 40, etat, sous_agent });
  return { donnees: d, reponses: {
    [`${V}/conversation/${B}`]: { ...suivie('principal', { etat: 'travaille', attentes: [], nb_sous_agents: 2 }), tache: B, actions_en_cours: 6, action: { texte: 'Vérifier le tri sur les trois jeux', t: T }, tronque: false, fonds: [{ nom: 'Attendre la CI de la PR', t: T - 340 }],
      sous_agents: [chercher, relire], lot: [chercher, relire], avancee: null, pourquoi: 'Je lance deux recherches et je corrige pendant ce temps.',
      messages: [...debut, { id: 'm3', qui: 'reponse', t: T - 1080, texte: '', actions: 1, lot: finis, reponses: [['Quand la liste se trie-t-elle ?', 'Seulement au second clic'], ['Sur quels écrans ?', 'Téléphone, Tablette']] },
        { id: 'm4', qui: 'agent', t: T - 980, texte: 'Noté : au second clic, sur téléphone et tablette. Je lance deux recherches et je corrige pendant ce temps.', actions: 0 }] },
    [`${V}/conversation/${B}/a11`]: { ...chercher, actions_en_cours: 3, tronque: false, messages: [
      { id: 's1', qui: 'consigne', t: T - 220, texte: "Trouve chaque endroit où l'ordre du tri est gardé. Rends les fichiers, les lignes et la clé employée. Ne modifie rien.", actions: 0 },
      { id: 's2', qui: 'agent', t: T - 130, texte: "Deux endroits pour l'instant : le tableau lui-même et l'export. Je vérifie s'ils partagent la clé.", actions: 7 }] },
    [`${V}/actions/${B}/fin`]: { actions: [action('Écrire la correction du rechargement'), action("Chercher où l'ordre est gardé", '', 'a11'), action("Relire les essais de l'an dernier", '', 'a12'), action('Lancer les essais du tri', 'rate'), action("Corriger l'essai du grand jeu"), action('Vérifier le tri sur les trois jeux', 'cours')] },
    [`${V}/conversation/${A}`]: { ...suivie('principal', { attentes: [], nb_sous_agents: 0 }), tache: A, actions_en_cours: 0, action: null, sous_agents: [], fonds: [], tronque: false, messages: debut }
  } };
};

Object.assign(exports, { T, A, B, C, TACHES, sha });
