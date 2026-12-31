// Où passent les tests d'une PR, sur une page inventée (page_faux.cjs). Lancé par test_page_lieux.py : parcours.
const path = require('path'), { finir, ouvrir, rendre } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3], { B } = projet, envois = [], donnees = projet.donnees();
const b = donnees.branches[1];
const lieux = [{ id: 'github', nom: 'GitHub' }, { id: 'ici', nom: 'Cette machine' }, { id: 'ssh:atelier', nom: 'atelier <b>' }], reglages = { lieu: 'github', source: 'defaut', lieux };
let refus = null;
const repondre = (url, opts) => {
  if (url.endsWith('/donnees')) return rendre(donnees);
  if (url.endsWith('/tests/reglages')) return rendre(reglages);
  if (!opts || opts.method !== 'POST') return null;
  const route = url.split('/__versions/').pop(), corps = JSON.parse(opts.body);
  envois.push([route, corps]);
  if (refus) return rendre({ erreur: refus }, 400);
  if (route === 'tests/lieu' && corps.pr) b.pr.tests = { lieu: corps.lieu || 'github', propre: !!corps.lieu };
  if (route === 'tests/lieu' && !corps.pr) Object.assign(reglages, { lieu: corps.lieu, source: 'page' });
  return rendre(route === 'tests/lieu' ? reglages : { etat: 'ok' });
};

finir(async () => {
  donnees.tests = { lieu: 'github', lieux };
  b.pr.tests = { lieu: 'github', propre: false };
  b.pr.fork = parcours === 'fork';
  if (parcours === 'refus') Object.assign(b.pr, { ci: 'refusee', fusionnable: false, echecs: [], refus: { raison: 'plus de minutes de CI, ou un <paiement> refusé', url: 'https://example.org/1' } });
  projet.jugee(b);
  const { window, $, clic } = await ouvrir(page, repondre, { donnees });
  const dit = (el) => (el ? el.textContent.replace(/[\s\u00a0\u202f]+/g, ' ').trim() : null), tous = (s, el = window.document) => [...el.querySelectorAll(s)].map(dit);
  const carte = $(`.card[data-branch="tache/${B}"]`);
  const choix = (ou) => tous(`${ou} [data-tests="lieu"]`).map((nom, i) => (window.document.querySelectorAll(`${ou} [data-tests="lieu"]`)[i].getAttribute('aria-pressed') === 'true' ? `[${nom}]` : nom));
  const sorties = {
    refus: async () => ({ etapes: tous('.avance li', carte), dit: tous('.ask', carte), boutons: tous('.actions .btn', carte), bilan: tous('.bilan', carte) }),
    projet: async () => {
      await clic('#reglages');
      await clic('[data-volet="tests"]');
      const vu = { avant: choix('#tests-regles'), source: dit($('#tests-regles h4 small')) };
      refus = 'cette page est à l\'essai';
      await clic('#tests-regles [data-lieu="ici"]');
      vu.refus = [dit($('#sheet-err span')), choix('#tests-regles')];
      refus = null;
      await clic('#tests-regles [data-lieu="ici"]');
      await clic('#tests-regles [data-lieu="ici"]'); // déjà choisi : rien ne part
      return { ...vu, apres: choix('#tests-regles'), dit: dit($('#toast')), envois };
    },
    pr: async () => {
      await clic(`.card[data-branch="tache/${B}"]`);
      if (!$('#lieu-pr')) await clic('.seg [data-onglet="details"]');
      const vu = { avant: choix('#lieu-pr'), note: dit($('#lieu-pr .note')) };
      await clic('#lieu-pr [data-lieu="ici"]');
      Object.assign(vu, { apres: choix('#lieu-pr'), propre: dit($('#lieu-pr .note')) });
      await clic('#lieu-pr [data-lieu="github"]'); // celui du projet : elle n'a plus le sien
      return { ...vu, rendu: dit($('#lieu-pr .note')), envois };
    },
    fork: async () => { await clic(`.card[data-branch="tache/${B}"]`); if ($('.seg [data-onglet="details"]')) await clic('.seg [data-onglet="details"]'); return { la: !!$('#lieu-pr') }; }
  };
  return sorties[parcours]();
});
