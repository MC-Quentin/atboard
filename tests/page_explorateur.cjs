// L'explorateur dans la vraie page (page_faux.cjs) : dossiers, recherche, fichier, secret, liens, composants, et ce qui se prépare pour un agent sans
// partir. Lancé par test_page_explorateur.py : parcours.
const path = require('path'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3], PIEGE = '<img src=x>', A = `tache/${projet.A}`, B = `tache/${projet.B}`;
const donnees = projet.donnees(), demandes = [], envois = [], MAIN = 'a'.repeat(40), TETE = 'b'.repeat(40);
if (parcours === 'lecteur') donnees.moi.proprietaire = false;
donnees.branches.forEach(projet.jugee);

const BASE = 'api/base.py', LONG = 'web/long.js', CODE = `# une remarque "${PIEGE}\ndef f(x):\n    return 'a' + 12  # \u202efin\n`;
const DOSSIERS = {
  '': { dossiers: [{ nom: 'api', fichiers: 9000, touches: 0 }, { nom: PIEGE, fichiers: 1, touches: 0 }], fichiers: [{ nom: 'LISEZMOI.md' }, { nom: 'lien', ailleurs: true }], de_plus: 0 },
  api: { dossiers: [], fichiers: [{ nom: 'base.py' }, { nom: `${PIEGE}.py` }], de_plus: 120 }
};
const lien = (chemin, genre = 'import', raison = '', composant = 'api') => ({ chemin, genre, raison, composant });
const FICHIERS = {
  [BASE]: { etat: 'texte', octets: 60, langue: 'Python', texte: CODE },
  [LONG]: { etat: 'texte', octets: 9000, langue: 'JavaScript', rognees: 1, texte: Array.from({ length: 1600 }, (_, i) => `ligne(${i});`).join('\n') },
  'prod/.env': { etat: 'secret', octets: 40, langue: '', quoi: 'un mot de passe ou une clé', ligne: 3 },
  'image.png': { etat: 'binaire', octets: 20480 }, 'gros.csv': { etat: 'gros', octets: 5242880 }, lien: { etat: 'ailleurs' },
  'LISEZMOI.md': { etat: 'texte', octets: 9, langue: '', texte: '# Accueil\n' }
};
const LIENS = {
  [BASE]: { composant: 'api', langue: 'Python', lue: true, calcule: false, test: false, utilise: [lien('paquets/ui/', 'paquet', '', 'paquets/ui')], utilise_total: 1, utilise_par: [lien(`api/${PIEGE}.py`), lien('seul/a.py', 'nom', '', 'seul'), lien('file.go', 'projet', `lit ${PIEGE}`, '')], utilise_par_total: 3, notes: [{ chemin: 'docs/plan.md', titre: `Le plan ${PIEGE}`, statut: 'actif' }] },
  [LONG]: { composant: 'web', langue: 'JavaScript', lue: true, calcule: true, test: true, utilise: [], utilise_total: 0, utilise_par: Array.from({ length: 40 }, (_, i) => lien(`p${i % 8}/f${i}.js`, i % 8 ? 'import' : 'nom', '', `p${i % 8}`)), utilise_par_total: 500, notes: [] },
  'LISEZMOI.md': { composant: '', langue: 'Go', lue: false, calcule: false, test: false, utilise: [], utilise_total: 0, utilise_par: [], utilise_par_total: 0, notes: [] }
};
const composant = (nom, fichiers, plus = {}) => ({ nom, paquet: '', dossier: nom, fichiers, langue: 'Python', touches: 0, ...plus });
const entre = (de, vers, surs = 1, supposes = 0) => ({ de, vers, surs, supposes });
const PETIT = { total: 5, coupe: false, non_lus: [['Go', 3]], composants: [composant('api', 9, { touches: 2, paquet: 'mon-api' }), composant('site', 4), composant('commun', 2), composant('', 1), composant(PIEGE, 1)], liens: [entre('site', 'api', 7), entre('api', 'commun', 3, 1), entre('site', 'commun', 0, 2), entre('commun', 'api', 1)] };
const GRAND = { total: 200, coupe: true, non_lus: [], composants: Array.from({ length: 150 }, (_, i) => composant(`p/${i}`, i)), liens: Array.from({ length: 149 }, (_, i) => entre(`p/${i + 1}`, `p/${i >> 1}`)) };
let attentes = parcours === 'attente' ? 1 : 0;
const repondre = (url, opts) => {
  const route = url.split('/__versions/')[1] || url;
  if (opts && opts.method === 'POST') envois.push(route);
  if (url === '/traitements.json') return rendre(projet.traitements());
  if (route === 'donnees') return rendre(donnees);
  if (route.startsWith('memoire/note?')) return rendre({ chemin: 'docs/plan.md', titre: 'Le plan', texte: 'Le plan.', liens: {}, lue: true, commit: MAIN, citee_par: [], histoire: [], genre: '', statut: 'actif', statut_dit: '', entete: '' });
  if (route === 'memoire/index') return rendre({ notes: [], avis: [], prs: [], dossiers: [], epingles: [] });
  if (route === 'memoire/propositions') return rendre({ taches: [], finies: [], lieux: [] });
  if (!route.startsWith('explorateur/')) return rendre({});
  const [quoi, dit] = route.slice(12).split('?'), x = Object.fromEntries(new URLSearchParams(dit)), chemin = x.chemin || '';
  demandes.push([quoi, x.tete ? x.tete[0] : `branche ${x.branche || 'principale'}`, chemin || x.mot || '']);
  if (parcours === 'panne') return rendre({ erreur: "le dépôt ne se lit pas pour l'instant" }, 500);
  const commit = x.branche || x.tete === TETE ? TETE : MAIN, change = commit === TETE;
  if (quoi === 'dossier') return rendre({ commit, chemin, total: 10000, ...DOSSIERS[chemin], ...(chemin ? {} : { changes: change ? [{ chemin: BASE, geste: 'change' }, { chemin: 'vieux.py', geste: 'retire' }] : [], changes_total: change ? 2 : 0 }) });
  if (quoi === 'recherche') return rendre({ commit, total: 90, resultats: [LONG, `api/${PIEGE}.py`] });
  if (quoi === 'composants' && attentes-- > 0) return rendre({ etat: 'en_cours' }, 202);
  if (quoi === 'composants') return rendre({ commit, ...(parcours === 'grand' ? GRAND : PETIT) });
  if (quoi === 'entre') return rendre({ total: 90, liens: [{ de: 'site/a.py', vers: BASE, genre: 'import', raison: '' }, { de: 'site/b.py', vers: 'api/', genre: 'manifeste', raison: PIEGE }] });
  if (quoi === 'histoire') return rendre({ commits: [{ sha: 'c'.repeat(40), date: 1797694200, auteur: 'exemple', sujet: `fix: ${PIEGE}` }] });
  if (quoi === 'liens') return LIENS[chemin] ? rendre({ chemin, commit, ...LIENS[chemin] }) : rendre({ erreur: 'inconnu' }, 404);
  if (chemin === 'vieux.py') return rendre({ chemin, commit, etat: 'parti', change: { geste: 'retire', etat: 'texte', lignes: [['-', 'x = 1']], coupe: false } });
  if (!FICHIERS[chemin]) return rendre({ erreur: 'inconnu' }, 404);
  const montre = x.montrer && FICHIERS[chemin].etat === 'secret' ? { etat: 'texte', texte: 'MOT=devine\n' } : {};
  return rendre({ chemin, commit, ...FICHIERS[chemin], ...montre, change: change && chemin === BASE ? { geste: 'change', etat: 'texte', lignes: [['', 'def f(x):'], ['-', PIEGE], ['+', 'b\u200b'], ['@', '']], coupe: false } : null });
};

finir(async () => {
  const { window, $, clic, ecrire, module } = await ouvrir(page, repondre), { document } = window;
  const dit = (el) => (el ? el.textContent.replace(/[\s\u00a0\u202f]+/g, ' ').trim() : null), tous = (s) => [...document.querySelectorAll(s)];
  const jusqua = async (vrai) => { for (let i = 0; i < 1200 && !vrai(); i++) await souffle(); if (!vrai()) throw new Error(`jamais : ${vrai}\n${dit($('#sheet-body'))}`); };
  const titre = () => dit($('#sheet-title')), images = () => tous('#sheet-root img').length, pret = () => jusqua(() => $('#explorer-vue') && !$('#explorer-vue .suivi'));
  const toucher = async (sel, texte) => { const el = tous(sel).find((x) => dit(x).startsWith(texte)); if (!el) throw new Error(`absent : ${sel} « ${texte} » dans ${tous(sel).map(dit)}`); el.click(); await souffle(); await pret(); };
  const volet = (nom) => toucher('#sheet-tabs button', nom), voletsDits = () => tous('#sheet-tabs button').map(dit), revenir = async () => { await clic('[data-explorer="retour"]'); await pret(); };
  await jusqua(() => !$('#content').hidden);
  if (parcours === 'lecteur') return { bouton: !!$('#main-card [data-explorer]'), demandes };
  const ouvrirFichier = async (chemin) => { document.body.insertAdjacentHTML('beforeend', '<button id="essai" data-explorer="fichier"></button>'); $('#essai').dataset.chemin = chemin; $('#essai').click(); $('#essai').remove(); await souffle(); await pret(); };
  await clic('#main-card [data-explorer="ouvrir"]');
  await pret();
  if (parcours === 'panne') { const avant = dit($('#ex-liste')); await clic('[data-explorer="refaire"]'); await pret(); return { avant, apres: dit($('#ex-liste')), demandes: demandes.length }; }
  if (parcours === 'dossiers') {
    const vu = { titre: titre(), volets: voletsDits(), choix: tous('#ex-branche option').map(dit), rangs: tous('.ex-rang').map(dit), pied: dit($('#ex-liste')).split('Vider')[0].slice(-48), sansRetour: !$('[data-explorer="retour"]') };
    await toucher('.ex-rang', 'api');
    Object.assign(vu, { api: tous('.ex-rang').map(dit), fil: dit($('.ex-fil')), plus: dit($('#ex-liste .note')) });
    ecrire('#ex-q', 'long');
    const pendant = dit($('#ex-liste'));
    await jusqua(() => tous('#ex-liste .tou-ligne').length);
    Object.assign(vu, { pendant, trouves: tous('#ex-liste .tou-ligne').map(dit), autres: dit($('#ex-liste .note')) });
    await toucher('#ex-liste .tou-ligne', 'long.js');
    const fichier = titre();
    await revenir();
    Object.assign(vu, { fichier, retrouve: [$('#ex-q').value, tous('#ex-liste .tou-ligne').length] });
    await revenir();
    $('#ex-branche').value = B;
    $('#ex-branche').dispatchEvent(new window.Event('change', { bubbles: true }));
    await pret();
    Object.assign(vu, { changes: tous('.tou-pli .tou-ligne').map(dit), choisi: $('#ex-branche').value, images: images() });
    await toucher('.tou-pli .tou-ligne', 'vieux.py');
    vu.retire = [voletsDits(), dit($('.ex-diff'))];
    return { ...vu, demandes, envois };
  }
  if (parcours === 'fichier') {
    await ouvrirFichier(BASE);
    const vu = { titre: titre(), volets: voletsDits(), texte: $('.ex-texte').textContent, numeros: $('.ex-nums').textContent, couleurs: tous('.ex-texte span').map((x) => [x.className, x.textContent]), github: $('.ex-github a').getAttribute('href').replace(MAIN, 'A'), pied: tous('#sheet-foot button').map(dit) };
    await volet('Liens');
    Object.assign(vu, { liens: tous('#explorer-vue .bloc').map(dit), noeuds: tous('.ex-etage').map((e) => [...e.children].map(dit)), traits: tous('.ex-dessin path').map((x) => x.getAttribute('class') || ''), puces: tous('#explorer-vue .chips>*').map(dit) });
    await clic('[data-explorer="note"]');
    await jusqua(() => $('.mem-texte'));
    const note = titre();
    await clic('[data-memoire="retour"]');
    await pret();
    Object.assign(vu, { note, retour: [titre(), $('#sheet-tabs [aria-pressed="true"]').textContent] });
    await volet('Commits');
    vu.histoire = dit($('.mem-histoire'));
    await ouvrirFichier(LONG);
    vu.long = [$('.ex-nums').textContent.split('\n').length, dit($('#explorer-vue .note')), dit($('[data-explorer="suite"]'))];
    await clic('[data-explorer="suite"]');
    await pret();
    vu.long.push($('.ex-nums').textContent.split('\n').length, !!$('[data-explorer="suite"]'));
    await volet('Liens');
    vu.groupes = [tous('.ex-etage').map((e) => [...e.children].map(dit)), tous('#explorer-vue .note').map(dit)];
    vu.fermes = [];
    for (const c of ['image.png', 'gros.csv', 'lien', 'absent.py']) { await ouvrirFichier(c); vu.fermes.push([dit($('#explorer-vue .empty')), voletsDits()]); }
    await ouvrirFichier('LISEZMOI.md');
    vu.prose = [!!$('.ex-code.prose'), !$('.ex-nums')];
    await volet('Liens');
    return { ...vu, muet: dit($('#explorer-vue')), images: images() };
  }
  if (parcours === 'secret') {
    await ouvrirFichier('prod/.env');
    const avant = dit($('.tou-doute')), cache = !$('.ex-texte');
    await clic('[data-explorer="montrer"]');
    await pret();
    const montre = $('.ex-texte').textContent;
    await ouvrirFichier(BASE);
    await ouvrirFichier('prod/.env');
    return { avant, cache, montre, encore: !!$('[data-explorer="montrer"]') };
  }
  if (parcours === 'agent') {
    const { drafts } = await module('saisie');
    drafts[A] = 'déjà écrit';
    await ouvrirFichier(`api/${PIEGE}.py`).catch(() => null);
    await ouvrirFichier(BASE);
    await clic('[data-explorer="conversation"]');
    const vu = { titre: titre(), choix: tous('[data-explorer="confier"]').map((x) => x.dataset.nom) };
    await clic(`[data-explorer="confier"][data-nom="${A}"]`);
    vu.saisie = $('#c-msg').value;
    await clic('[data-close]');
    await clic('#main-card [data-explorer="ouvrir"]');
    await pret();
    $('#ex-branche').value = B;
    $('#ex-branche').dispatchEvent(new window.Event('change', { bubbles: true }));
    await pret();
    await ouvrirFichier(BASE);
    vu.change = [voletsDits(), $('#sheet-tabs [aria-pressed="true"]').textContent];
    await volet('Changé');
    vu.diff = [...$('.ex-diff').children].map((x) => [x.localName, x.textContent]);
    await clic('[data-explorer="conversation"]'); // sa branche a une conversation : c'est la sienne
    vu.directe = $('#c-msg').value;
    await clic('[data-close]');
    await clic('#main-card [data-explorer="ouvrir"]');
    await pret();
    await ouvrirFichier(BASE);
    await clic('[data-explorer="tache"]');
    vu.neuve = [$('#c-msg').value, !!$('.sheet.neuve')];
    return { ...vu, envois: envois.filter((x) => !/brouillon|vu/.test(x)) };
  }
  if (parcours === 'couleurs') {
    const { colorer } = await module('couleurs'), nu = (html) => { const el = document.createElement('div'); el.innerHTML = html; return el.textContent; };
    const textes = ['a "b\\" c" /* d */ // e\n\'f\' `g ${h}` 0x1f', "fn f<'a>(x: &'a str) -> char { '\\'' } // r#\"x\"#", '"""a\nb""" # c\n\'\'\'d', 'SELECT * FROM t -- x', '<b class="x">&amp;<!-- y --></b>', '"jamais fermée\nx = 1', '/* jamais fermée'];
    const memes = textes.flatMap((t) => ['a.js', 'a.rs', 'a.py', 'a.sql', 'a.html', 'a.css', 'Dockerfile', 'a.inconnu'].map((c) => nu(colorer(t, c)) === t));
    const debut = Date.now();
    for (const t of ['"' + '\\"'.repeat(200000), '/*'.repeat(200000), "'".repeat(400000), '`${'.repeat(100000), 'a'.repeat(400000), '1.'.repeat(200000), '"""'.repeat(100000), '<!--'.repeat(100000)]) for (const c of ['a.js', 'a.rs', 'a.py', 'a.html']) colorer(t, c);
    return { memes: memes.every(Boolean), vite: Date.now() - debut < 20000, rust: [...(() => { const el = document.createElement('div'); el.innerHTML = colorer("fn f<'a>(x: &'a str) {}", 'a.rs'); return el.children; })()].map((x) => x.textContent) };
  }
  await volet('Composants');
  await jusqua(() => $('#ex-ensemble .bloc'));
  const dessin = () => tous('.ex-etage').map((e) => [...e.children].map(dit)), traits = () => tous('.ex-dessin path').map((x) => x.getAttribute('class') || '').sort();
  if (parcours === 'attente') return { demandes: demandes.map((x) => x[0]), etages: dessin().length };
  const vu = { etages: dessin(), traits: traits(), notes: tous('#explorer-vue .note').map(dit), liste: tous('#ex-ensemble .tou-ligne').map(dit).slice(0, 5), combien: tous('#ex-ensemble .tou-ligne').length };
  if (parcours === 'grand') return { noeuds: tous('.ex-noeud').length, traits: vu.traits.length, notes: vu.notes, combien: vu.combien, large: Math.max(...vu.etages.map((e) => e.length)) };
  await toucher('.ex-noeud', 'api');
  Object.assign(vu, { titre: titre(), puces: tous('#explorer-vue .chip').map(dit), voisins: dessin(), blocs: tous('#explorer-vue .bloc').map(dit) });
  await toucher('.tou-ligne', 'site');
  Object.assign(vu, { entre: [dit($('.sheet .kicker')), titre(), dit($('#explorer-vue .bloc'))] });
  await revenir();
  await toucher('#sheet-foot button', 'Ses fichiers');
  return { ...vu, dossier: dit($('.ex-fil')), images: images(), demandes: demandes.map(([quoi, version]) => `${quoi} ${version}`) };
});
