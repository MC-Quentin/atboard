// Une PR qui s'essaie et se valide avant sa CI (`[pr] validation`), sur une page inventée (page_faux.cjs). Lancé par test_page_validation.py : parcours.
const path = require('path'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3], { A, B } = projet, envois = [], donnees = projet.donnees();
const [a, b] = donnees.branches;
let refus = null;
const repondre = (url, opts) => {
  if (url.endsWith('/donnees')) return rendre(donnees);
  if (url.includes('/conversation/')) return rendre({ ...projet.echanges(), tache: url.split('/').pop() });
  if (!opts || opts.method !== 'POST') return null;
  envois.push([url.split('/').pop(), JSON.parse(opts.body)]);
  return refus ? rendre({ erreur: refus }, 400) : rendre({ etat: 'ok' });
};
const brouillon = (plus = {}) => Object.assign(b.pr, { brouillon: true, ci: 'aucune', controles: [{ nom: 'Tests et construction', etat: 'attente' }], fusionnable: false, ...plus });
const point = (id, plus) => ({ id, gravite: 'important', ou: 'tri.ts:21', texte: "L'ordre saute", titre: "L'ordre saute", statut: 'nouveau', corrige: false, en_cours: null, ...plus });
const relecture = () => ({ a_jour: true, sha: b.pr.tete, date: '2026-12-19T15:40:00Z', relecteur: 'codex', tours: 1, relecteurs: {}, bloquantes: 0, importantes: 1, mineures: 0, resolues: [], remarques: [point('R1')] });

finir(async () => {
  b.date = 1; // la plus ancienne : ce qui l'attend passe quand même devant
  Object.assign(b.tache.conversation, { etat: 'attend', joignable: true });
  b.tache.session = true;
  if (parcours === 'essai' || parcours === 'relire' || parcours === 'eteint') { brouillon(); b.a_essayer = parcours !== 'eteint'; }
  if (parcours === 'travail') { brouillon(); b.tache.conversation.etat = 'travaille'; }
  if (parcours === 'relire') b.pr.relecture = relecture();
  if (parcours === 'verte' || parcours === 'casse') { brouillon({ ci: parcours === 'verte' ? 'ok' : 'echec', apercu_ouvert: true }); b.a_essayer = true; }
  if (parcours === 'sansci') { brouillon({ controles: [], apercu_ouvert: true }); b.a_essayer = true; }
  if (parcours === 'conflit') { brouillon({ conflit: true, apercu_ouvert: true }); b.a_essayer = true; }
  if (parcours === 'validee') Object.assign(b.pr, { verifications: [projet.controle('ci', 'CI', 'reussi', 'réussie sur cette version'), projet.controle('essai', 'Ton essai', 'a_refaire', 'tu avais validé eeeeeee, le code a changé depuis', "essayée sur une version d'avant")], validee: 'e'.repeat(40), relecture: relecture(), exige: { ...b.pr.exige, rendu: false, essaye: true } });
  if (parcours === 'rouge') Object.assign(b.pr, { validee: b.pr.tete, ci: 'echec', fusionnable: false, echecs: [{ nom: 'Tests et construction', url: 'https://example.org/1' }] });
  if (parcours === 'validee' || parcours === 'rouge') projet.jugee(b);
  const { window, $, clic } = await ouvrir(page, repondre, { donnees, installation: (I) => { I.validation = parcours !== 'eteint'; I.modules.apercu = parcours !== 'conflit'; } });
  const dit = (el) => (el ? el.textContent.replace(/[\s\u00a0\u202f]+/g, ' ').trim() : null), tous = (s, el = window.document) => [...el.querySelectorAll(s)].map(dit);
  const carte = $(`.card[data-branch="tache/${B}"]`), vers = async (onglet) => clic(`.seg [data-onglet="${onglet}"]`);
  const vue = () => ({ titre: dit($('#encours h2')), premiere: $('#encours .card.tap').dataset.branch, cernee: carte.classList.contains('attend'), etapes: tous('.avance li', carte), boutons: tous('.actions .btn', carte), puces: tous('.chip', carte) });
  const rapide = async (mot) => { // ce qu'une réponse toute faite écrit dans la saisie
    const el = [...window.document.querySelectorAll('.quick button')].find((x) => dit(x) === mot);
    if (!el) return null;
    $('#c-msg').value = '';
    $('#c-msg').dispatchEvent(new window.Event('input', { bubbles: true }));
    el.click();
    await souffle();
    return $('#c-msg').value;
  };
  const sorties = {
    essai: async () => {
      const vu = vue();
      await clic(`.card[data-branch="tache/${B}"] [data-onglet="conversation"]`);
      vu.rapides = { liste: tous('.quick button'), regarder: await rapide('Que regarder ?'), relis: await rapide('Relis-toi') };
      await vers('details');
      Object.assign(vu, { tete: tous('#sheet-head .chip'), fiche: tous('#sheet-body .btn') });
      await clic('#sheet-body [data-valider]');
      Object.assign(vu, { valider: [dit($('#sheet-title')), tous('.checks li'), tous('.msg')], gestes: tous('#sheet-body .btn') });
      while (!$('#sheet-root').classList.contains('open')) await souffle();
      refus = 'la PR a changé depuis';
      await clic('#v-go');
      vu.manque = dit($('#sheet-err span'));
      refus = null;
      await clic('#v-go');
      return { ...vu, envois, toast: dit($('#toast')), ouverte: $('#sheet-root').classList.contains('open') };
    },
    travail: async () => {
      const vu = vue();
      await clic(`.card[data-branch="tache/${B}"] [data-onglet="conversation"]`);
      vu.terminer = await rapide('Terminer');
      await vers('details');
      vu.valider = window.document.querySelectorAll('[data-valider]').length;
      await clic(`.card[data-branch="tache/${A}"] [data-onglet="conversation"]`);
      vu.ouvrir = await rapide('Ouvrir la PR');
      await clic('#new-task');
      await clic('[data-depart="3"]');
      vu.depart = $('#c-msg').value;
      return vu;
    },
    relire: async () => {
      await clic(`.card[data-branch="tache/${B}"] [data-onglet="points"]`);
      const vu = { relecteurs: tous('[data-relire]').length, kicker: tous('#sheet-body .kicker')[0] };
      await clic('[data-relire="codex"]');
      await clic('[data-corriger="tout"]');
      return { ...vu, envois };
    },
    conflit: async () => {
      const vu = vue();
      await clic('[data-valider]');
      Object.assign(vu, { lignes: tous('.checks li'), msg: tous('.msg')[1] });
      while (!$('#sheet-root').classList.contains('open')) await souffle();
      await clic('#v-go');
      return { ...vu, toast: dit($('#toast')) };
    },
    validee: async () => {
      const vu = vue();
      await clic('[data-merge]');
      vu.lignes = tous('.checks li');
      vu.geste = dit($('#m-go'));
      await clic(`.card[data-branch="tache/${B}"] [data-onglet="points"]`);
      await clic('[data-corriger="tout"]');
      return { ...vu, envois };
    },
    rouge: async () => {
      const vu = vue();
      await clic(`.card[data-branch="tache/${B}"] [data-onglet="points"]`);
      await clic('[data-corriger="tout"]');
      return { ...vu, envois };
    },
    eteint: async () => {
      const vu = vue();
      await clic(`.card[data-branch="tache/${B}"] [data-onglet="conversation"]`);
      vu.terminer = await rapide('Terminer');
      vu.onglets = tous('#sheet-tabs button');
      return vu;
    }
  };
  Object.assign(sorties, { verte: sorties.conflit, casse: sorties.conflit, sansci: sorties.conflit });
  return sorties[parcours]();
});
