// Où passent les tests d'une PR, sur une page inventée (page_faux.cjs). Lancé par test_page_lieux.py : parcours.
const path = require('path'), { finir, ouvrir, rendre } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3], { B } = projet, envois = [], donnees = projet.donnees();
const b = donnees.branches[1];
const repondre = (url, opts) => {
  if (url.endsWith('/donnees')) return rendre(donnees);
  if (!opts || opts.method !== 'POST') return null;
  envois.push([url.split('/').pop(), JSON.parse(opts.body)]);
  return rendre({ etat: 'ok' });
};

finir(async () => {
  Object.assign(b.pr, { ci: 'refusee', fusionnable: false, echecs: [], refus: { raison: 'plus de minutes de CI, ou un <paiement> refusé', url: 'https://example.org/1' } });
  projet.jugee(b);
  const { window, $, clic } = await ouvrir(page, repondre, { donnees });
  const dit = (el) => (el ? el.textContent.replace(/[\s\u00a0\u202f]+/g, ' ').trim() : null), tous = (s, el = window.document) => [...el.querySelectorAll(s)].map(dit);
  const carte = $(`.card[data-branch="tache/${B}"]`);
  const sorties = {
    refus: async () => ({ etapes: tous('.avance li', carte), dit: tous('.ask', carte), boutons: tous('.actions .btn', carte), bilan: tous('.bilan', carte) }),
  };
  return sorties[parcours]();
});
