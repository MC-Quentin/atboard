// La fenêtre « Livraison » (page_faux.cjs), devant un service inventé où #14 a besoin de #12 ; le retour en arrière et le journal. Lancé par test_page_livraison.py : parcours.
const path = require('path'), projet = require('./page_donnees.cjs');
const JOUR = 86400, T = projet.donnees().genere, MAIN = 'a'.repeat(40), PROD = 'b'.repeat(40);
const element = (numero, titre, jours, risque, plus = {}) => ({ cle: numero ? `pr:${numero}` : 'sans', numero, titre, url: null, risque, date: T - jours * JOUR, commits: ['c'.repeat(40)], sujets: [`${titre} (#${numero})`], manque: ['site'], impose: false, ...plus });

exports.etat = (plus = {}) => ({ main: MAIN, marque: 'm1', connu: true, base: PROD, partiel: true, pourquoi: null, correctifs: [], operations: [], illisible: null, t: 1000, suite: { module: false, compte: 'Principal' },
  production: [{ composant: 'site', version: '1.4.2', date: T - 9 * JOUR, livre: PROD }],
  elements: [element(12, 'feat(liste): filtres par étiquette', 7, 'moyen'), element(null, null, 6, null, { sujets: ['docs: décisions de la semaine', 'chore: version 1.5.0'] }), element(14, 'feat(liste): enregistrer ses filtres', 4, 'faible'),
    element(15, 'fix(notes): <b>le brouillon</b> ne se perd plus', 2, 'faible'), element(17, 'feat(compte): connexion par clé de sécurité', 1, 'eleve')], ...plus });

exports.operation = (plus = {}) => ({ id: 'x-1', commit: 'd'.repeat(40), etat: 'accord', part: [{ numero: 12, titre: 'x' }, { numero: null, titre: '' }], tout: false, accord: null, cree: T, maj: 900, tache: null, dit: '', refus: false, reste: null,
  prets: [], a_basculer: false, depassee: null, controles: [], verifications: [], composants: [{ nom: 'site', etat: 'accord', version: '', message: '', livre: null, retour: null, intacte: null, t: T }], ...plus });

exports.BRANCHES = [['release/1.4.2', { etat: 'production', composants: ['site'], prs: [11, 13], autres: 0 }], ['release/1.5.0', { etat: 'preparee', composants: [], prs: [15], autres: 2 }], ['release/1.4.1', { etat: 'passee', composants: [], prs: [9], autres: 0 }]];

// `reponses` : ce que la préparation rend, dans l'ordre ; à défaut, elle réussit et une tâche part.
exports.service = (etat, { reponses = [], envois = [] } = {}) => (url, corps) => {
  const route = url.split('?')[0].split('/').at(-1);
  if (corps) envois.push([route, corps]);
  if (route === 'donnees') { const d = projet.donnees(); if (etat.branches) d.branches.push(...etat.branches.map(([nom, livraison]) => ({ ...d.branches[0], nom, tache: null, type: 'livraison', date: T - 9 * JOUR, avance: 17, livraison })));
    d.livraison = { attente: etat.connu ? etat.elements.length : null, ...(etat.operation ? { operation: etat.operation } : {}) }; if (etat.tache) d.branches[0].tache = { ...d.branches[0].tache, nom: 'maj', livraison: etat.tache }; d.branches[1].pr.titre = 'feat(liste): tri par colonne'; return [200, d]; }
  if (route === 'livraison') return [200, { livraison: etat }];
  if (route === 'livraison-essai') {
    const c = new Set(corps.choix), tout = c.size === etat.elements.length;
    const conflit = c.has('pr:14') && !c.has('pr:12') ? { cle: 'pr:14', fichiers: ['app/src/liste/filtres.ts'], inclure: ['pr:12'] } : null;
    return [200, { tout, commit: conflit ? null : tout ? MAIN : 'd'.repeat(40), conflit, marque: etat.marque, t: 1000 }];
  }
  if (route === 'livraison-preparer') return reponses.shift() || [200, { commit: corps.commit, branche: corps.commit === MAIN ? null : 'release/2026-12-19-ddddddd', suite: { tache: 'maj' } }];
  if (route === 'livraison-accord') return reponses.shift() || [200, { dit: 'Bascule lancée', livraison: { ...etat, operations: [{ ...etat.operations[0], etat: 'en_cours', a_basculer: false, prets: [] }] } }];
  if (corps ? route === 'revenir' : ['retour', 'journal'].includes(route)) return reponses.shift();
  return null;
};
if (require.main !== module) return;

const { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs'), parcours = process.argv[3], envois = [];
const compose = (nom, etat, plus = {}) => ({ nom, etat, version: '', message: '', livre: null, retour: null, intacte: null, t: T, ...plus });
const SUIVIES = [
  exports.operation({ etat: 'partielle', tache: 'maj', accord: { par: 'propriétaire', t: T }, composants: [compose('site', 'reussie', { version: '1.5.0' }), compose('api', 'echouee', { message: '<b>port</b> occupé', intacte: true })] }),
  exports.operation({ id: 'x-2', etat: 'reussie', tache: 'maj', composants: [compose('site', 'reussie')], reste: { pourquoi: '1 commit pas sur main', geste: 'voir' } }),
  exports.operation({ id: 'x-3', etat: 'retour', composants: [compose('site', 'retour', { retour: { vers: PROD, version: '1.4.2' } })] }),
];
const RECULER = ['retour', 'refus', 'direct', 'recharge'].includes(parcours), AVANT = 'f'.repeat(40);
const reculee = (etat, plus = {}, c = {}) => exports.operation({ id: 'x-9', genre: 'retour', commit: AVANT, vers: { livre: AVANT, version: '1.4.1' }, etat, part: [], tout: null, accord: { par: 'propriétaire', t: T }, journal: true, composants: [compose('site', etat, c)], ...plus });
const journal = (vivante, etat, tour, depuis, entier, entrees) => [200, { id: 'x-9', etat, genre: 'retour', vivante, journal: { tour, depuis, entier, entrees } }];
const RECULS = {
  retour: [[200, { t: 1000, retour: { composant: 'site', vers: { livre: AVANT, version: '1.4.1', date: T - 20 * JOUR }, remplace: { livre: PROD, version: '1.4.2' }, retire: { prs: [{ numero: 13, titre: 'feat(liste): <img src=x>' }], sans: ['chore: réglage'] } } }],
    [409, { erreur: 'ce qui tourne a changé : relis ce qui revient', t: 1100, retour: { composant: 'site', vers: { livre: AVANT, version: '1.4.1', date: T }, remplace: { livre: null, doute: 'rien de sûr' }, retire: null } }],
    [200, { dit: 'Retour lancé.', livraison: exports.etat({ suite: { module: true, accord: true, retour: true }, operations: [reculee('en_cours')] }) }]],
  refus: [[200, { t: 1000, retour: { composant: 'site', refus: "aucune n'a été notée <b>avant</b>" } }], [409, { erreur: 'service en panne' }]],
  direct: [journal(true, 'en_cours', 1, 10, true, [{ t: T, etape: 'Copie <b>' }, { t: T, texte: '<img src=x>\nligne' }]), journal(true, 'en_cours', 1, 20, false, [{ t: T, texte: 'suite' }]), journal(true, 'en_cours', 2, 9, true, [{ t: T, etape: 'Copie' }, { t: T, coupe: 5000 }]), journal(false, 'reussie', 2, 12, false, [{ t: T, texte: 'fin' }])],
  recharge: [],
};
const etat = exports.etat(RECULER ? { suite: { module: true, bascule: false, accord: true, retour: true }, ...(['direct', 'recharge'].includes(parcours) ? { operation: { id: 'x-9', etat: 'en_cours', genre: 'retour' }, operations: [reculee('en_cours')] } : {}) } : parcours === 'inconnu' ? { connu: false, partiel: false, pourquoi: 'contenu', elements: [], production: [{ composant: 'site', version: '1.4.2', date: T, livre: null }] }
  : parcours === 'bascule' ? { suite: { module: true, bascule: true }, correctifs: [{ sha: 'e'.repeat(12), sujet: 'fix: urgence' }] }
    : parcours === 'branches' ? { branches: exports.BRANCHES }
    : parcours === 'divers' ? { partiel: false, pourquoi: 'diverge', operations: [exports.operation({ etat: 'preparation', depassee: 'la branche principale a avancé', dit: 'En route' })] }
    : parcours === 'accord' ? { suite: { module: true, bascule: false, accord: true }, operation: { id: 'x-1', etat: 'accord' }, operations: [exports.operation({ prets: ['site'], a_basculer: true, controles: [{ nom: 'tests', ok: true, detail: '' }, { nom: 'taille', ok: false, detail: '+12 %' }],
      verifications: [projet.controle('note-0', 'tests', 'reussi', 'constaté par le projet'), projet.controle('note-1', 'taille', 'echoue', '+12 %', '« taille » en échec'), projet.controle('essai', 'Ton essai', 'non_fait', 'pas fait : #12', '1 PR sur 1 sans essai de ta part'), projet.controle('accord', 'Ton accord', 'non_fait', "elle l'attend")] })] }
    : parcours === 'suivi' ? { tache: { id: 'x-1', etat: 'partielle', reste: null }, operations: SUIVIES }
    : parcours === 'doute' ? { connu: false, partiel: false, pourquoi: 'contenu', elements: [], illisible: 'le registre des livraisons ne se lit pas (x.json)', production: [{ composant: 'site', version: '1.4', date: T, livre: null, doute: 'le projet dit 1.4 aaaaaaa, le registre d\'Atboard dit 1.5 <b>bbbbbbb</b>' }] }
    : parcours === 'composants' ? { production: [{ composant: 'site', version: '1.4.2', date: T, livre: PROD }, { composant: 'api', version: '1.4.2', date: T, livre: PROD }] } : {});
const neuf = exports.etat({ marque: 'm2', elements: [...exports.etat().elements, element(18, 'Arrivée entre-temps', 0, 'faible')] });
const servir = exports.service(etat, { envois, reponses: parcours === 'bouge' ? [[409, { erreur: 'main ou la production ont changé : relis ce qui part', livraison: neuf }]] : parcours === 'echec' ? [[200, { commit: MAIN, suite: { erreur: 'la tâche n\'est pas partie : plein' } }]] : RECULS[parcours] || [] });
const demandes = [];
const repondre = (url, opts) => { if (/livraison\//.test(url)) demandes.push(url.split('livraison/')[1]); const r = servir(url, opts && opts.body ? JSON.parse(opts.body) : null); return r && rendre(r[1], r[0]); };

finir(async () => {
  const { window, $, clic, module, retour } = await ouvrir(path.resolve(process.argv[2]), repondre, { installation: (I) => { I.risque_etiquete = true; } }), { document } = window;
  const dit = (el) => (el ? el.textContent.replace(/[\s\u00a0\u202f]+/g, ' ').trim() : null), tous = (s, el = document) => [...el.querySelectorAll(s)].map(dit);
  const groupes = () => { const out = {}; let g; for (const el of $('#livraison').children) { if (el.localName === 'h4') g = dit(el.firstChild); else if (g) out[g] ??= tous('.part b,.noms li', el); } return out; };
  const cocher = async (cle, mis) => { const x = $(`[data-part="${cle}"]`); x.checked = mis; x.dispatchEvent(new window.Event('change', { bubbles: true })); await souffle(); };
  const pied = () => tous('#sheet-foot button');
  await souffle(20);
  const vu = { entree: [dit($('#maj')), $('#maj .chip').getAttribute('aria-label')] };
  if (parcours === 'branches') {
    const { livraisonDite } = await module('livraison');
    return [tous('.line-item .m'), [{ type: 'dormante' }, { type: 'livraison' }, { type: 'livraison', livraison: { etat: null, prs: [1, 2, 3, 4, 5, 6], autres: 1 } }].map(livraisonDite)];
  }
  if (parcours === 'autre') {
    const { D } = await module('etat'), { renderMiseAJour } = await module('miseajour'), offertes = [];
    for (const change of [() => { D.moi.proprietaire = false; }, () => { D.moi.proprietaire = true; delete D.livraison; }]) { change(); renderMiseAJour(); offertes.push(!!$('#maj [data-livrer]')); }
    return offertes;
  }
  await clic('#maj [data-livrer="ouvrir"]');
  await souffle(20);
  const attends = async (vrai) => { for (let i = 0; i < 1500 && !vrai(); i++) await souffle(); if (!vrai()) throw new Error(`jamais : ${vrai}`); }, images = () => document.querySelectorAll('#sheet-root img').length;
  if (parcours === 'retour' || parcours === 'refus') {
    vu.boutons = tous('.enprod button');
    await clic('[data-retour="voir"]');
    await attends(() => $('#revenir h4,#revenir .alerte'));
    const montre = () => [dit($('#sheet-title')), tous('#revenir h4').map((x) => x.replace(/\d+$/, '')), tous('#revenir .apres'), tous('.noms li'), pied(), images()];
    vu.vu = montre();
    if (parcours === 'refus') {
      vu.dit = dit($('#revenir'));
      await retour();
      await clic('[data-retour="voir"]');
      await attends(() => $('#revenir .empty'));
      return { ...vu, panne: dit($('#revenir')) };
    }
    await clic('[data-retour="accorder"]');
    await attends(() => dit($('#sheet-err span')));
    vu.change = [dit($('#sheet-err span')), tous('#revenir .apres')[1], dit($('#revenir .note')), pied()];
    await clic('[data-retour="accorder"]');
    await attends(() => $('#livraison .op'));
    return { ...vu, envois: envois.filter((x) => x[0] === 'revenir').map((x) => x[1]), apres: [dit($('#sheet-title')), dit($('.op')), tous('.op .btn')], demandes };
  }
  if (parcours === 'direct') {
    await clic('[data-retour="journal"]');
    await attends(() => $('#journal-lignes .log'));
    vu.debut = [dit($('#sheet-title')), dit($('#journal-dit')), tous('#journal-lignes .log'), images()];
    await attends(() => /réussi/.test(dit($('#journal-dit'))));
    return { ...vu, fin: [dit($('#journal-dit')), [...$('#journal-lignes').children].map((x) => dit(x).replace(/\d\d:\d\d$/, ''))], demandes };
  }
  if (parcours === 'recharge') { // le retour avance pendant que la fenêtre reste ouverte : ses cartes se relisent, le choix reste
    vu.avant = dit($('.op'));
    await cocher('pr:17', false);
    $('.op details,#operations').open = true;
    etat.operations = [reculee('retour', { composants: [compose('site', 'retour', { message: 'pas de réponse', retour: { version: '1.4.2', vers: PROD, identite: 'sha256:<b>' } })] })];
    await attends(() => /annulé/.test(dit($('.op'))));
    return { ...vu, apres: dit($('.op')), reste: groupes()['Restera à livrer'], injecte: $('#livraison').innerHTML.includes('sha256:<b>') };
  }
  if (parcours === 'inconnu') {
    Object.assign(vu, { alerte: dit($('.alerte')), cases: tous('.part input').length, pied: pied() });
    await clic('[data-livrer="recap"]');
    await clic('[data-livrer="preparer"]');
    return { ...vu, envoi: envois.at(-1) };
  }
  if (parcours === 'divers') return { note: dit($('#livraison .note')), prep: dit($('.op')), figees: document.querySelectorAll('[data-part]').every((x) => x.disabled) };
  if (parcours === 'suivi') return { chip: tous('#encours .chip[data-livrer]'), ops: tous('.op'), passees: tous('details .op').length, boutons: tous('.op .btn'), injecte: $('#livraison').innerHTML.includes('<b>port') };
  if (parcours === 'doute') return { alertes: tous('.alerte'), production: tous('.enprod li'), injecte: $('#livraison').innerHTML.includes('<b>bbbbbbb') };
  if (parcours === 'accord') {
    vu.op = [dit($('.op')), tous('.op .btn')];
    await clic('[data-livrer="accord"]');
    vu.relu = [dit($('#sheet-title')), tous('.checks li'), dit($('.alerte.ko')), pied()];
    await clic('[data-livrer="accorder"]');
    await souffle(20);
    return { ...vu, envoi: envois.find((x) => x[0] === 'livraison-accord'), apres: [dit($('.op .chip')), tous('.op .btn')] };
  }
  if (parcours === 'composants') {
    await clic('[data-livrer="recap"]');
    vu.sur = document.querySelectorAll('[data-sur]').map((x) => [x.dataset.sur, x.checked]);
    const mettre = async (nom, mis) => { const x = $(`[data-sur="${nom}"]`); x.checked = mis; x.dispatchEvent(new window.Event('change', { bubbles: true })); await souffle(); };
    await mettre('api', false);
    await mettre('site', false);
    vu.aucun = $('[data-livrer="preparer"]').disabled;
    await mettre('site', true);
    await clic('[data-livrer="preparer"]');
    return { ...vu, envoi: envois.at(-1)[1].composants };
  }
  if (parcours === 'choix') {
    vu.tout = [groupes(), pied(), $('#livraison').innerHTML.includes('<b>le brouillon')];
    await cocher('pr:12', false);
    vu.conflit = [groupes()['Restera à livrer'], dit($('.bloque > b')), pied()];
    await clic('[data-livrer="inclure"]');
    vu.inclus = [groupes()['Restera à livrer'], pied()];
    await cocher('pr:12', false);
    await clic('[data-livrer="ecarter"]');
    vu.ecartes = [groupes()['Restera à livrer'], pied()];
    await clic('[data-livrer="recap"]');
    vu.recap = [dit($('#sheet-title')), groupes(), dit($('.alerte.ko')), dit($('.apres')), pied()];
    await clic('[data-livrer="preparer"]');
    vu.envoi = envois.at(-1);
    vu.fin = [dit($('#sheet-title')), tous('.checks li'), dit($('.apres'))];
    return vu;
  }
  if (parcours === 'bouge') await cocher('pr:17', false);
  await clic('[data-livrer="recap"]');
  if (parcours === 'bascule') return { titre: dit($('#sheet-title')), alertes: tous('.alerte'), suite: dit($('.apres')), pied: pied() };
  await clic('[data-livrer="preparer"]');
  await souffle(20);
  if (parcours === 'echec') return { dit: dit($('.alerte')), pied: pied() };
  return { titre: dit($('#sheet-title')), erreur: dit($('#sheet-err span')), groupes: groupes(), pied: pied(), essai: envois.at(-1) };
});
