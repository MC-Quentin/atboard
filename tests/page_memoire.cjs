// La mémoire du projet dans la vraie page (page_faux.cjs) : lister, filtrer, chercher, lire, écrire, trancher, épingler, choisir les dossiers. `rendu` : le Markdown
// d'une note, liens compris, contre des textes faits pour percer. Lancé par test_page_memoire.py : parcours.
const path = require('path'), { pathToFileURL } = require('url'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3], PIEGE = '<img src=x>', COMMIT = 'f'.repeat(40);

// ── Le rendu seul ─────────────────────────────────────────────────────────────
// Ce que `md` a le droit d'écrire pour une note : ses balises, sous cette forme exacte, et les seuls liens que `relier` a rendus.
const OUVRE = /^<(p|em|strong|del|code|pre|ul|li|blockquote|table|tr|th|td)>$|^<(ol) start="\d{1,9}">$|^<(div) class="(?:h|tab)">$|^<(a) href="https?:\/\/[^"<>\s]*" target="_blank" rel="noopener">$|^<(a) data-vers="[^"<>]*">$/;
const FERME = /^<\/(p|em|strong|del|code|pre|ul|ol|li|blockquote|div|table|tr|th|td|a)>$/;
function fautes(html) {
  const pile = [], dit = [];
  html.split(/(<[^<>]*>)/).forEach((x, i) => {
    if (i % 2 === 0) { if (/[<>"'\0]|&(?!(?:amp|lt|gt|quot|#39);)/.test(x)) dit.push(`texte nu : ${x.slice(0, 60)}`); return; }
    const o = OUVRE.exec(x), f = FERME.exec(x), balise = o && o.slice(1).find(Boolean);
    if (balise === 'a' && pile.includes('a')) dit.push('un lien dans un lien');
    if (balise) pile.push(balise);
    else if (x !== '<br>' && (!f || pile.pop() !== f[1])) dit.push(`balise : ${x.slice(0, 80)}`);
  });
  return pile.length ? [...dit, `jamais fermé : ${pile.join(' ')}`] : dit;
}
const TEMOINS = ['<p><a data-vers="a"><a data-vers="b">x</a></a></p>', '<p><a data-vers="a" onclick="x">x</a></p>', '<img src="x">', '<p>\0r0\0</p>', '<p><script>x</script></p>'];
const CAS = [
  ['Voir [[note]] et [[Autre note|son *texte*]].', '<p>Voir <a data-vers="[[note]]">note</a> et <a data-vers="[[Autre note]]">son <em>texte</em></a>.</p>'],
  ['[un `code`](../a/b.md#c) ![image](x.png "titre")', '<p><a data-vers="../a/b.md#c">un <code>code</code></a> <a data-vers="x.png">image</a></p>'],
  ['`[[pas un lien]]` et [[|]] et [[]] et [refus](javascript:alert(1)) et [[refus]]', '<p><code>[[pas un lien]]</code> et [[|]] et [[]] et [refus](javascript:alert(1)) et [[refus]]</p>'],
  [`[[a"b|${PIEGE}]]`, '<p><a data-vers="[[a&quot;b]]">&lt;img src=x&gt;</a></p>'],
  ['https://example.org/[[note]]/x', null],
  ['une ligne\nqui continue  \npuis une autre\\\nfin', '<p>une ligne qui continue<br>puis une autre<br>fin</p>'],
  ['> cité\n> à la suite', '<blockquote>cité à la suite</blockquote>'],
  ['- [[a]]\n- b', '<ul><li><a data-vers="[[a]]">a</a></li><li>b</li></ul>']
];
const MORCEAUX = ['[[', ']]', '|', '[', ']', '](', '(', ')', '`', '*', '**', '_', '~~', '\0', '\0r0\0', '\0r1\0', '\r', '\n', '\n\n', ' ', '  \n', '\\\n', '"', "'", '&', '&lt;', '<', '>', '# ', '> ', '- ', '1. ', '| a | b |', '|---|', '```', '[[note]]', '[[a|b]]', '[x](y.md)',
  '![i](i.png)', '[x](javascript:alert(1))', '[x](data:text/html,<script>)', 'https://example.org/a_b', '[x](https://example.org/?q="x")', '<script>alert(1)</script>', '<img src=x onerror=alert(1)>', '</a>', '<a href="x">', '#', 'mot', 'été', '../', '.'];
function hostiles(n) { // toujours les mêmes : un tirage que l'on peut rejouer
  let graine = 20260105;
  const tirer = (max) => { graine = (Math.imul(graine, 1664525) + 1013904223) >>> 0; return Math.floor(graine / 4294967296 * max); };
  return Array.from({ length: n }, () => Array.from({ length: 1 + tirer(40) }, () => MORCEAUX[tirer(MORCEAUX.length)]).join(''));
}
const LONGS = ['[['.repeat(120000), '[a'.repeat(120000), '[[a|'.repeat(60000), '[[a]]'.repeat(40000), '[a](b'.repeat(40000), '[a](b "'.repeat(30000), '`[['.repeat(80000), 'a\n'.repeat(120000), ' \\\n'.repeat(60000), '*a [[b]] '.repeat(20000)];
async function rendu() {
  globalThis.document = { querySelector() {}, addEventListener() {} };
  const { md } = await import(pathToFileURL(path.join(page, 'js/markdown.js'))), { esc } = await import(pathToFileURL(path.join(page, 'js/base.js')));
  const relier = (cible, libelle) => (/refus|^javascript|^data/.test(cible) ? '' : `<a data-vers="${esc(cible)}">${libelle}</a>`), rendre_ = (texte) => md(texte, relier);
  const ecarts = CAS.map(([texte, attendu]) => ({ texte, attendu, rendu: rendre_(texte) })).filter((x) => (x.attendu !== null && x.rendu !== x.attendu) || fautes(x.rendu).length);
  const tires = hostiles(1500), debut = Date.now(), dites = [...tires, ...LONGS].flatMap((texte) => fautes(rendre_(texte)).map((faute) => ({ texte: texte.slice(0, 200), faute })));
  const ms = Date.now() - debut;
  if (/data-vers/.test(md('[[note]]'))) ecarts.push('les liens d\'une note restent après elle, dans un message');
  return { ecarts, temoins: TEMOINS.filter((html) => !fautes(html).length), fautes: dites.slice(0, 20), textes: tires.length, ms };
}

// ── La vue ────────────────────────────────────────────────────────────────────
const donnees = projet.comptes(), demandes = [], envois = [];
if (parcours === 'lecteur') donnees.moi.proprietaire = false;
if (parcours === 'finies') { const [a] = donnees.branches; Object.assign(a, { avance: 0, pr: null }); Object.assign(a.tache, { session: true, conversation: { etat: 'attend', joignable: true, question: null, extrait: null } }); }
const MOTEUR = 'docs/moteur.md', CARBURANT = 'docs/carburant.md', PLAN = 'docs/plans/plan.md';
const note = (chemin, titre, plus = {}) => ({ chemin, titre, nom: titre, description: `Sur ${titre}`, genre: '', statut: 'actif', statut_dit: '', date: 1797600000, modifiee: null, lue: true, ...plus });
const NOTES = [note(MOTEUR, `Le moteur ${PIEGE}`, { statut: 'termine', statut_dit: 'Terminé', genre: 'decision', date: 1797690000 }), note(CARBURANT, 'Le carburant'), note(PLAN, 'Plan')];
const INDEX = { commit: COMMIT, dossiers: ['docs'], coupe: false, notes: NOTES, epingles: [], avis: [{ chemin: PLAN, genre: 'chemin', quoi: `outils/${PIEGE}.py` }],
  prs: [{ chemin: MOTEUR, numero: 42, dit: 'brouillon', sur: true, phrase: `La PR #42 ${PIEGE} est en brouillon.` }, { chemin: PLAN, numero: 999, dit: 'ouverte', phrase: 'La #999 est ouverte.' }] };
const OUVERTES = {
  [MOTEUR]: { texte: `# Moteur\n\n${PIEGE} <script>x</script>\nVoir [[carburant|le carburant]], [la pompe](../outils/pompe.py), [les outils](../outils/), [[absente]], [dehors](../../../etc/passwd), [non résolu](constructor) et [un site](https://example.org/x).`,
    liens: { '[[carburant]]': { genre: 'note', chemin: CARBURANT }, '../outils/pompe.py': { genre: 'fichier', chemin: 'outils/pompe.py' }, '../outils/': { genre: 'dossier', chemin: 'outils' }, '[[absente]]': { genre: 'absente', chemin: 'absente' }, '../../../etc/passwd': { genre: 'dehors', chemin: '' } },
    citee_par: [PLAN], histoire: [{ sha: 'a'.repeat(40), date: 1797600000, auteur: PIEGE, sujet: `docs: ${PIEGE}` }] },
  [CARBURANT]: { texte: 'Du kérosène.', liens: {}, citee_par: [MOTEUR], histoire: [] }
};
const PROPOSEE = { tache: 'export-csv', chemin: CARBURANT, titre: 'Le carburant', geste: 'change', main_aussi: true, lue: true, commit: COMMIT, apres: 'b'.repeat(40), empeche: '', refusee: false, coupe: false, entete: '', texte: 'Le méthane.', liens: {}, lignes: [['', 'avant'], ['-', '<b>kérosène</b>'], ['+', 'méthane'], ['@', ''], ['', 'après']] };
const TETE_RENDUE = { commit: COMMIT, avant: 'a'.repeat(40), geste: 'change', titre: 'Le carburant', coupe: false, entete: '', liens: {} };
const FINIE = { tache: 'tri', titre: `trier ${PIEGE}`, t: 1797600000, pr: 7, decisions: [{ id: 'D1', texte: `Par date ${PIEGE}` }, { id: 'D2', texte: 'Rien en base' }] };
let choisis = false, bouge = parcours === 'bouge', finies = [FINIE], refusee = false;
const posts = [];
function ecrit(quoi, dit) { // ce que répond le service à un geste
  posts.push([quoi, dit]);
  if (quoi === 'comparer') return rendre({ ...TETE_RENDUE, chemin: dit.chemin || 'docs/trier.md', geste: dit.chemin ? 'change' : 'ajoute', avant: dit.chemin ? TETE_RENDUE.avant : '', texte: dit.texte, lignes: dit.texte.split('\n').map((x) => ['+', x]) });
  if (quoi === 'poser' && bouge) { bouge = false; return rendre({ erreur: "main a avancé depuis : rien n'est parti", bouge: true }, 409); }
  if (quoi === 'refuser') { refusee = !dit.annuler; return rendre({ etat: 'refusee' }); }
  if (quoi === 'preparer') return rendre({ chemin: dit.chemin, dossier: 'docs', titre: 'Trier', avant: '', commit: COMMIT, texte: '# Trier\n\n- Par date\n' });
  if (quoi === 'ecarter') { finies = []; return rendre({ etat: 'ecartee' }); }
  if (quoi === 'epingler') { INDEX.epingles = dit.voulu ? [dit.chemin] : []; return rendre({ epingles: INDEX.epingles }); }
  return rendre({ commit: 'c'.repeat(40) });
}
const ou = () => ({ dossiers: ['docs'], deduits: ['docs'], choisis, offerts: [{ dossier: 'docs', notes: 3 }, { dossier: 'outils/notes', notes: 1 }] });

const BRANCHE_VIVE = (donnees.branches.find((b) => b.tache) || donnees.branches[0]).nom, AVEC_FINIES = ['decisions', 'bouge'].includes(parcours);
const repondre = (url, opts) => {
  const route = url.split('/__versions/')[1] || url;
  if (url === '/traitements.json') return rendre(projet.traitements());
  if (route === 'donnees') return rendre(donnees);
  if (route === 'projets') return rendre({ projets: [], geste: null });
  if (route === 'contexte/fiche/methane') return rendre({ tache: 'methane', points: [], constats: [], genres: [], fin: { t: 1797600000, titre: 'Passer au méthane', pr: 31 } });
  if (route === 'contexte/echanges/methane') return rendre({ messages: [], tronque: false });
  if (route.startsWith('explorateur/')) { demandes.push(route); return rendre(route.startsWith('explorateur/fichier') ? { commit: COMMIT, chemin: 'outils/pompe.py', change: null, etat: 'texte', octets: 6, langue: 'Python', texte: 'x = 1\n', rognees: 0 } : { commit: COMMIT, chemin: 'outils', dossiers: [], fichiers: [{ nom: 'pompe.py' }], de_plus: 0, total: 9 }); }
  if (!route.startsWith('memoire/')) return rendre({});
  const [quoi, dit] = route.slice(8).split('?'), demande = new URLSearchParams(dit);
  if (opts && opts.body && quoi !== 'dossiers') return ecrit(quoi, JSON.parse(opts.body));
  if (opts && opts.body) { const { dossiers } = JSON.parse(opts.body); envois.push(dossiers); choisis = !!dossiers; return rendre(ou()); }
  demandes.push(route.slice(8));
  if (parcours === 'panne') return rendre({ erreur: "le dépôt ne se lit pas pour l'instant" }, 500);
  if (quoi === 'index') return rendre(INDEX);
  if (quoi === 'dossiers') return rendre(ou());
  if (quoi === 'chercher') return rendre({ total: 1, resultats: [{ chemin: CARBURANT, extrait: `…du ${PIEGE} kérosène…` }] });
  if (quoi === 'propositions') return rendre({ taches: [{ tache: 'export-csv', branche: BRANCHE_VIVE, notes: [{ chemin: CARBURANT, titre: 'Le carburant', geste: 'change', main_aussi: true, refusee }] }], finies: AVEC_FINIES ? finies : [], lieux: ['docs', 'docs/plans'] });
  if (quoi === 'proposition') return rendre({ ...PROPOSEE, refusee });
  if (quoi === 'correction') return rendre({ ...TETE_RENDUE, chemin: MOTEUR, titre: 'Le moteur', prs: [42], empeche: '', texte: 'La PR #42 est fusionnée.', lignes: [['-', 'en brouillon'], ['+', 'fusionnée']] });
  if (quoi === 'tache') return rendre({ notes: [{ chemin: CARBURANT, titre: `Le carburant ${PIEGE}`, geste: 'change', presente: true }, { chemin: 'docs/x.md', titre: 'docs/x.md', geste: 'retire', presente: false }] });
  if (quoi === 'brute') return rendre({ chemin: CARBURANT, titre: 'Le carburant', commit: COMMIT, avant: TETE_RENDUE.avant, texte: '\nDu kérosène.' });
  if (quoi === 'transmis') return rendre({ texte: `<notes>\n${PIEGE}\u202e\n</notes>`, place: 8000, notes: INDEX.epingles.map((chemin) => ({ chemin, titre: 'Le carburant', etat: 'coupee', caracteres: 4000 })) });
  if (quoi === 'origine') return rendre({ passages: [{ sha: 'a'.repeat(40), date: 1797600000, sujet: PIEGE, texte: `Du kérosène ${PIEGE}` }], coupe: false, histoire: [{ sha: 'a'.repeat(40), date: 1797600000, auteur: PIEGE, sujet: 'docs' }],
    commits: { ['a'.repeat(40)]: { pr: { numero: 31, titre: PIEGE }, tache: { nom: 'methane', titre: `passer ${PIEGE}`, finie: true, branche: '' } } } });
  const n = NOTES.find((x) => x.chemin === demande.get('chemin'));
  return n && OUVERTES[n.chemin] ? rendre({ ...n, ...OUVERTES[n.chemin], commit: COMMIT }) : rendre({ erreur: 'inconnu' }, 404);
};

async function vue() {
  const { window, $, clic, ecrire, retour, module } = await ouvrir(page, repondre, parcours === 'lecteur' ? { adresse: 'https://dev.example.org/#memoire' } : {}), { document } = window;
  const dit = (el) => (el ? el.textContent.replace(/[\s\u00a0\u202f]+/g, ' ').trim() : null), tous = (s) => [...document.querySelectorAll(s)];
  const jusqua = async (vrai) => { for (let i = 0; i < 600 && !vrai(); i++) await souffle(); if (!vrai()) throw new Error(`jamais : ${vrai}\n${dit($('#sheet-body'))}`); };
  const images = () => document.querySelectorAll('#sheet-root img').length, titres = () => tous('.mem-notes b').map(dit);
  await jusqua(() => !$('#content').hidden);
  if (parcours === 'dossiers') {
    await clic('#reglages');
    await clic('[data-regler="volet"][data-volet="projets"]');
    await jusqua(() => $('.mem-choix'));
    const cases = tous('.mem-choix input').map((x) => [x.value, x.checked]);
    await clic('[data-memoire="garder"]'); // rien n'a changé : rien ne part
    tous('.mem-choix input')[1].checked = true;
    $('#mem-autre').value = ' ailleurs ';
    await clic('[data-memoire="garder"]');
    await jusqua(() => $('[data-memoire="rendre"]'));
    await clic('[data-memoire="rendre"]');
    await jusqua(() => envois.length === 2);
    return { cases, envois };
  }
  if (parcours === 'lecteur') { await souffle(30); return { demandes, porte: !!$('#memoire'), dit: $('#toast').textContent, ouverte: $('#sheet-root').classList.contains('open') }; }
  await clic('#memoire');
  if (parcours === 'panne') { await jusqua(() => $('#memoire-vue .empty')); return { erreur: dit($('#memoire-vue')) }; }
  await jusqua(() => tous('#sheet-tabs small').length === 2);
  if (parcours === 'liste') {
    const vu = { dossiers: tous('.mem-dossier summary').map(dit), onglets: tous('#sheet-tabs button').map(dit), etats: tous('[data-memoire="filtre"]').map(dit), images: images(),
      douteuses: tous('.mem-notes li').filter((x) => /à vérifier/.test(dit(x))).map((x) => dit(x.querySelector('b'))).sort() };
    await clic('[data-etat="termine"]');
    return { ...vu, terminees: titres() };
  }
  if (parcours === 'chercher') {
    demandes.length = 0;
    for (const mot of ['k', 'kéro', 'kérosène ']) ecrire('#mem-q', mot);
    await jusqua(() => titres().length === 1 && demandes.length);
    const vu = { demandes: [...demandes], trouvees: titres(), extrait: dit($('.mem-notes span')), images: images() };
    ecrire('#mem-q', '');
    return { ...vu, vide: titres().length };
  }
  if (parcours === 'note') {
    await clic(`[data-chemin="${MOTEUR}"]`);
    await jusqua(() => $('.mem-texte'));
    const vu = { titre: dit($('#sheet-title')), liens: tous('.mem-texte a').map((a) => [dit(a), a.dataset.chemin || null, a.getAttribute('href')]), absents: tous('.mem-absent').map(dit), doute: dit($('.mem-doute')),
      citee: tous('.mem-citee li').map(dit), histoire: tous('.mem-histoire li').length, images: images(), scripts: document.querySelectorAll('#sheet-root script').length, suite: [] };
    await clic('.mem-texte a');
    await jusqua(() => /kérosène/.test(dit($('.mem-texte'))));
    vu.suite.push(dit($('#sheet-title')));
    await retour();
    await jusqua(() => $('.mem-citee') && /Moteur/.test(dit($('.mem-texte'))));
    vu.suite.push(dit($('#sheet-title')));
    await retour();
    vu.suite.push(dit($('#sheet-title')));
    await clic(`[data-chemin="${MOTEUR}"]`);
    vu.explore = [];
    for (const [genre, haut] of [['fichier', 310], ['dossier', 480]]) { // il s'ouvre dans l'explorateur ; « Retour » rend la note, où on la lisait
      await jusqua(() => $('.mem-texte'));
      $('#sheet-body').scrollTop = haut;
      await clic(`[data-memoire="explorer"][data-genre="${genre}"]`);
      await jusqua(() => $('.ex-code,.ex-liste'));
      vu.explore.push([dit($('#sheet-title')), demandes.at(-1), window.location.hash]);
      $('#sheet-body').scrollTop = 0;
      await retour();
      await jusqua(() => $('.mem-texte') && $('#sheet-body').scrollTop);
      vu.explore.push([dit($('#sheet-title')), $('#sheet-body').scrollTop, window.location.hash]);
    }
    return vu;
  }
  if (parcours === 'verifier') {
    await clic('#sheet-tabs [data-onglet-memoire="verifier"]');
    return { avis: tous('.mem-avis li').map(dit), dit: dit($('#memoire-vue')) };
  }
  const pied = () => tous('#sheet-foot .btn').map(dit), derniers = () => posts.map(([quoi, x]) => [quoi, x]);
  if (parcours === 'ecrire') {
    await clic('[data-chemin="docs/carburant.md"]');
    await jusqua(() => $('[data-memoire="modifier"]'));
    await clic('[data-memoire="modifier"]');
    await jusqua(() => $('.mem-ecrire'));
    const depart = $('.mem-ecrire').value;
    ecrire('.mem-ecrire', `Du méthane ${PIEGE}\u202e`);
    await retour(); // sans poser : le texte reste ici
    await jusqua(() => $('[data-memoire="modifier"]'));
    const reprise = dit($('[data-memoire="modifier"]'));
    await clic('[data-memoire="modifier"]');
    await jusqua(() => $('.mem-ecrire'));
    const garde = $('.mem-ecrire').value;
    await clic('[data-memoire="voir"]');
    await jusqua(() => $('.mem-diff'));
    const vu = { depart, reprise, garde, lignes: dit($('.mem-diff')), note: dit($('#memoire-vue .note')), pied: pied(), avant: derniers().map(([q]) => q), images: images() };
    await clic('[data-memoire="confirmer"]');
    await jusqua(() => $('.mem-texte') && $('[data-memoire="modifier"]'));
    return { ...vu, envoye: posts.at(-1), apres: dit($('[data-memoire="modifier"]')) };
  }
  if (parcours === 'bouge' || parcours === 'decisions') {
    await clic('#sheet-tabs [data-onglet-memoire="taches"]');
    const vu = { offertes: tous('[data-finie] label span').map(dit), images: images() };
    if (parcours === 'decisions') {
      tous('[data-finie] input')[1].checked = false;
      await clic('[data-memoire="preparer"]');
      await jusqua(() => $('.mem-ecrire'));
      Object.assign(vu, { prepare: posts.at(-1), texte: $('.mem-ecrire').value, dit: dit($('#memoire-vue .note')) });
      await retour();
      await clic('[data-memoire="ecarter"]');
      await jusqua(() => !$('[data-finie]'));
      return { ...vu, ecartee: posts.at(-1) };
    }
    await clic('[data-memoire="preparer"]');
    await jusqua(() => $('.mem-ecrire'));
    await clic('[data-memoire="voir"]');
    await jusqua(() => $('[data-memoire="confirmer"]'));
    await clic('[data-memoire="confirmer"]');
    await jusqua(() => !$('#sheet-err').hidden);
    Object.assign(vu, { refus: dit($('#sheet-err span')), encore: pied(), envois: derniers().map(([q]) => q) });
    await clic('[data-memoire="confirmer"]');
    await jusqua(() => posts.length === 5);
    return { ...vu, tache: posts.at(-1)[1].tache, titre: posts.at(-1)[1].titre };
  }
  if (parcours === 'trancher') {
    await clic('#sheet-tabs [data-onglet-memoire="taches"]');
    await clic('[data-memoire="comparer"]');
    await jusqua(() => $('.mem-diff'));
    const vu = { pied: pied() };
    await clic('[data-memoire="refuser"]');
    await jusqua(() => /Tu as refusé/.test(dit($('#memoire-vue'))));
    Object.assign(vu, { refuse: posts.at(-1), refusee: pied(), dire: !!$('[data-memoire="dire"]') });
    await clic('[data-memoire="refuser"]');
    await jusqua(() => !/Tu as refusé/.test(dit($('#memoire-vue'))));
    await clic('[data-memoire="confirmer"]');
    await jusqua(() => $('#sheet-tabs [data-onglet-memoire]'));
    const accepte = posts.at(-1);
    await clic('[data-memoire="comparer"]');
    await jusqua(() => $('.mem-diff'));
    await clic('[data-memoire="refuser"]');
    await jusqua(() => $('[data-memoire="dire"]'));
    const n = posts.length;
    await clic('[data-memoire="dire"]');
    await jusqua(() => $('#c-msg'));
    return { ...vu, accepte, saisie: $('#c-msg').value, partis: posts.length - n };
  }
  if (parcours === 'corriger') {
    await clic('#sheet-tabs [data-onglet-memoire="verifier"]');
    const boutons = tous('[data-memoire="corriger"]').length;
    await clic('[data-memoire="corriger"]');
    await jusqua(() => $('[data-memoire="confirmer"]'));
    const avant = posts.length;
    await clic('[data-memoire="confirmer"]');
    await jusqua(() => posts.length && $('#sheet-tabs [data-onglet-memoire]'));
    return { boutons, avant, envoye: posts.at(-1) };
  }
  if (parcours === 'finies') { // une tâche finie, son worktree encore là : sa ligne, « Détails », une de ses notes, et retour
    const ligne = dit($('.finie-ici b'));
    await clic('.finie-ici .grow');
    await clic('#sheet-tabs [data-onglet="details"]');
    await jusqua(() => $('#mem-tache li'));
    const vu = { ligne, siennes: tous('#mem-tache li').map(dit), titre: dit($('#sheet-title')), images: images() };
    await clic('#mem-tache a');
    await jusqua(() => $('.mem-texte'));
    vu.note = dit($('#sheet-title'));
    await retour();
    await jusqua(() => $('#mem-tache li'));
    vu.revenu = [dit($('#sheet-title')), dit($('#sheet-tabs [aria-pressed="true"]'))];
    (await module('fiche')).openBranch(donnees.branches[1].nom, 'details'); // une tâche qui n'est pas finie n'en dit rien
    await souffle(20);
    return { ...vu, autre: !!$('#mem-tache'), lues: demandes.filter((x) => x.startsWith('tache?')) };
  }
  if (parcours === 'epingler') {
    await clic('[data-chemin="docs/carburant.md"]');
    await jusqua(() => $('[data-memoire="epingler"]'));
    await clic('[data-memoire="epingler"]');
    await jusqua(() => /Ne plus/.test(dit($('[data-memoire="epingler"]'))));
    await clic('[data-memoire="origine"]');
    await jusqua(() => $('.mem-passages'));
    const vu = { envoye: posts.at(-1), passage: dit($('.mem-passages li')), liens: tous('.mem-passages .btn').map((x) => [dit(x), x.dataset.nom || x.getAttribute('href')]) };
    await clic('.mem-passages [data-contexte="finie"]'); // de la note à la tâche, et de la tâche à ses notes
    await jusqua(() => $('[data-volet="fiche"]'));
    await clic('[data-volet="fiche"]');
    await jusqua(() => $('#mem-tache li'));
    vu.siennes = tous('#mem-tache li').map(dit);
    await clic('#mem-tache a');
    await jusqua(() => $('.mem-texte'));
    await retour(); // à la tâche dont on lisait les notes
    await jusqua(() => $('#mem-tache li'));
    vu.revenu = dit($('#sheet-title'));
    await clic('[data-memoire="accueil"]');
    await jusqua(() => $('[data-memoire="transmis"]'));
    await clic('[data-memoire="transmis"]');
    await jusqua(() => $('.transmis'));
    Object.assign(vu, { etat: dit($('#mem-transmis small')), mot: dit($('.transmis')), images: images() });
    await clic('[data-memoire="epingler"]');
    await jusqua(() => /Aucune note épinglée/.test(dit($('#memoire-vue'))));
    return vu;
  }
  await clic('#sheet-tabs [data-onglet-memoire="taches"]');
  const vu = { proposees: tous('.mem-notes li').map(dit) };
  await clic('[data-memoire="comparer"]');
  await jusqua(() => $('.mem-diff'));
  Object.assign(vu, { lignes: [...$('.mem-diff').children].map((x) => [x.localName, dit(x)]), gras: document.querySelectorAll('.mem-diff b').length });
  await clic('[data-diff=""]');
  return { ...vu, entiere: dit($('.mem-texte')) };
}

finir(parcours === 'rendu' ? rendu : vue);
