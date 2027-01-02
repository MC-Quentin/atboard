// Où passent les tests d'une PR, sur une page inventée (page_faux.cjs). Lancé par test_page_lieux.py : parcours.
const path = require('path'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3], { B } = projet, envois = [], demandes = [], donnees = projet.donnees();
const b = donnees.branches[1];
const lieux = [{ id: 'github', nom: 'GitHub' }, { id: 'ici', nom: 'Cette machine' }, { id: 'ssh:atelier', nom: 'atelier <b>' }], reglages = { lieu: 'github', source: 'defaut', lieux, commande: '', module: false, a_ecrire: '[tests]\ncommande = ["npm", "run", "test"]', fichier: '/etc/atboard/<p>.toml',
  machines: [], minutes: { source: 'estimation', compte: 'compte', vu: Date.now() / 1000 - 700, utilisees: 1700, incluses: 2000, restantes: 300, part: 85, remise: Date.UTC(2030, 1, 1, 12) / 1000, alerte: true, formule: null, depots: 2, reste: 3, manque: { droit: 'user', commande: 'gh auth refresh -h github.com -s user', dit: 'il manque un <droit> au jeton de gh' }, ajustes: [{ cle: 'minutes.alerte', nom: 'Prévenir à', minimum: 0, maximum: 100, unite: '%', eteint: true, propose: 80, valeur: 80, source: 'defaut', retour: null }] }, memoire: '2G', reseau: true, preparer: 'npm ci', ajustes: [{ cle: 'tests.delai', nom: 'Durée au plus', minimum: 1, maximum: 360, unite: 'min', eteint: false, propose: 0, valeur: 30, source: 'defaut', retour: null }] };
const journal = { texte: 'ligne <1>\n', passage: { etat: 'en_cours', phase: 'tests', debut: 1768200000, commande: 'npm run test' } };
let refus = null;
const repondre = (url, opts) => {
  if (url.endsWith('/donnees')) return rendre(donnees);
  if (url.endsWith('/tests/reglages')) return rendre(reglages);
  if (url.includes('/tests/journal?')) { demandes.push(url.split('?')[1]); if (demandes.length > 1) Object.assign(journal, { texte: 'ligne <1>\nfin\n', passage: { ...journal.passage, etat: 'reussi', fin: 1768200300 } }); return rendre(journal); }
  if (url.includes('/impact/resumes?')) return rendre({ resumes: { [b.pr.tete]: { directs: 2, indirects: 2, supposes: 1, tests: 3 } }, attend: [] });
  if (!opts || opts.method !== 'POST') return null;
  const route = url.split('/__versions/').pop(), corps = JSON.parse(opts.body);
  envois.push([route, corps]);
  if (refus) return rendre({ erreur: refus }, 400);
  if (route === 'tests/lieu' && corps.pr) b.pr.tests = { lieu: corps.lieu || 'github', propre: !!corps.lieu };
  if (route === 'tests/minutes') { Object.assign(reglages, { minutes: { source: 'public', compte: 'compte', ajustes: [] } }); return rendre(reglages); }
  if (route === 'tests/machine') {
    Object.assign(reglages, corps.retirer ? { lieux: lieux.slice(0, 2), machines: [] } : { lieux: [...lieux.slice(0, 2), { id: 'ssh:grange', nom: 'grange', pas_prete: true }], machines: [{ nom: 'grange', lieu: 'ssh:grange', verifiee: Date.now() / 1000, manque: ["git n'y est pas <installé>"], memoire: 8 * 2 ** 30, place: 40 * 2 ** 30, coeurs: 4 }] });
    return rendre(reglages);
  }
  if (route === 'tests/lieu' && !corps.pr) Object.assign(reglages, { lieu: corps.lieu, source: 'page' });
  if (route === 'tests/lancer') { b.pr.tests = { lieu: corps.lieu || b.pr.tests.lieu, propre: !!corps.lieu, etat: 'attend', demande: 1768200000 }; return rendre({ tests: b.pr.tests }); }
  return rendre(route === 'tests/lieu' ? reglages : { etat: 'ok' });
};

const attendre = globalThis.setTimeout;
// Le regard sur un journal en route : tout de suite. Dans son seul parcours.
if (parcours === 'journal') globalThis.setTimeout = (f, ms, ...x) => attendre(f, ms === 3000 ? 5 : ms, ...x);

finir(async () => {
  donnees.tests = { lieu: 'github', lieux, ...(parcours === 'minutes' && { minutes: { part: 85, remise: Date.UTC(2030, 1, 1, 12) / 1000, source: 'estimation' } }) };
  if (parcours === 'minutes') Object.assign(b.pr, { brouillon: true, ci: 'aucune', fusionnable: false });
  b.pr.tests = { lieu: 'github', propre: false };
  b.pr.fork = parcours === 'fork';
  if (parcours === 'journal') b.pr.tests = { lieu: 'ici', propre: false, ...journal.passage };
  if (parcours === 'passage') b.pr.tests = { lieu: 'ici', propre: true };
  if (parcours === 'refus') Object.assign(b.pr, { ci: 'refusee', fusionnable: false, echecs: [], refus: { raison: 'plus de minutes de CI, ou un <paiement> refusé', url: 'https://example.org/1' } });
  if (['fusion', 'casses', 'coupes'].includes(parcours)) b.pr.tests = { lieu: 'ici', propre: false, etat: 'reussi', dit: 'coupés <net>' };
  if (parcours === 'casses') Object.assign(b.pr, { ci: 'echec', echecs: [{ nom: 'Tests, cette machine', url: null, dit: 'code 3 ; journal : `atboard tests 43 --journal`' }] });
  if (parcours === 'coupes') Object.assign(b.pr, { ci: 'refusee', echecs: [] });
  projet.jugee(b);
  if (parcours === 'fusion') {
    Object.assign(b, { retard: 2 });
    Object.assign(b.pr, { risque: null, exige: { ...b.pr.exige, accord: true }, verifications: [projet.controle('ci', 'Tests, cette machine', 'reussi', 'ont réussi sur cette machine ; GitHub ne les a pas vérifiés')] });
  }
  if (parcours === 'ensemble') Object.assign(b.pr, JSON.parse(process.argv[4])); // ce que le service dit vraiment de cette PR (test_ailleurs.py)
  const { window, $, clic } = await ouvrir(page, repondre, { donnees, installation: (I) => { I.risque_etiquete = parcours === 'fusion'; } });
  const dit = (el) => (el ? el.textContent.replace(/[\s\u00a0\u202f]+/g, ' ').trim() : null), tous = (s, el = window.document) => [...el.querySelectorAll(s)].map(dit);
  const carte = $(`.card[data-branch="tache/${B}"]`);
  const choix = (ou) => tous(`${ou} [data-tests="lieu"]`).map((nom, i) => (window.document.querySelectorAll(`${ou} [data-tests="lieu"]`)[i].getAttribute('aria-pressed') === 'true' ? `[${nom}]` : nom));
  const surLaCarte = () => ({ etapes: tous('.avance li', carte), dit: tous('.ask', carte), boutons: tous('.actions .btn', carte), carte: dit(carte) });
  const sorties = {
    fusion: async () => { const vu = surLaCarte(); await clic('[data-merge]'); return { ...vu, controles: tous('#sheet-body .checks li'), mots: tous('#sheet-body .msg'), geste: dit($('#m-go')) }; },
    casses: async () => surLaCarte(),
    ensemble: async () => {
      const touche = () => dit($('#sheet-body .touche')), controles = () => tous('#sheet-body .controle');
      for (let i = 0; i < 400 && !/composant/.test(dit(carte) || ''); i++) await souffle(5);
      const surCarte = dit($(`.card[data-branch="tache/${B}"] .touche`));
      await clic(`.card[data-branch="tache/${B}"]`);
      if (!$('#lieu-pr')) await clic('.seg [data-onglet="details"]');
      const vu = { carte: surCarte, details: { controles: controles(), lieu: choix('#lieu-pr') } };
      await clic('#sheet-root [data-merge]');
      return { ...vu, fusion: { titre: dit($('#sheet-title')), controles: controles(), touche: touche(), geste: dit($('#m-go')) } };
    },
    coupes: async () => { const vu = surLaCarte(); await clic('[data-tests="lancer"]'); return { ...vu, envois }; },
    refus: async () => ({ etapes: tous('.avance li', carte), dit: tous('.ask', carte), boutons: tous('.actions .btn', carte), bilan: tous('.bilan', carte), ...(await (async () => { await clic('[data-tests="lancer"][data-lieu="ici"]'); return { envois, dite: dit($('#toast')) }; })()) }),
    passage: async () => {
      await clic(`.card[data-branch="tache/${B}"]`);
      if (!$('#lieu-pr')) await clic('.seg [data-onglet="details"]');
      const vue = () => [dit($('#lieu-pr .chip')), tous('#lieu-pr .btn')], vu = { avant: vue() };
      await clic('#lieu-pr [data-tests="lancer"]');
      vu.parti = vue();
      await clic('#lieu-pr [data-tests="arreter"]');
      vu.arrete = vue();
      return { ...vu, envois };
    },
    journal: async () => {
      await clic(`.card[data-branch="tache/${B}"]`);
      if (!$('#lieu-pr')) await clic('.seg [data-onglet="details"]');
      await clic('#lieu-pr [data-tests="journal"]');
      const vu = { titre: dit($('#sheet-title')), texte: $('#journal-tests').textContent };
      for (let i = 0; i < 20 && demandes.length < 2; i++) await souffle(5);
      await souffle(20);
      return { ...vu, fin: $('#journal-tests').textContent, etat: dit($('#journal-etat .chip')), note: dit($('#journal-etat .note')), demandes };
    },
    projet: async () => {
      await clic('#reglages');
      await clic('[data-volet="tests"]');
      const vu = { avant: choix('#tests-regles'), source: dit($('#tests-regles h4 small')), commande: dit($('#tests-regles .pas')), delai: $('[id="ajuste-tests.delai"]').value };
      for (let i = 0; i < 200 && !$('#sheet-root').classList.contains('open'); i++) await souffle(5); // avant, un refus se dit en bas de l'écran
      refus = 'cette page est à l\'essai';
      await clic('#tests-regles [data-lieu="ici"]');
      vu.refus = [dit($('#sheet-err span')), choix('#tests-regles')];
      refus = null;
      await clic('#tests-regles [data-lieu="ici"]');
      await clic('#tests-regles [data-lieu="ici"]'); // déjà choisi : rien ne part
      return { ...vu, apres: choix('#tests-regles'), dit: dit($('#toast')), envois };
    },
    minutes: async () => {
      const vu = { accueil: tous('#accueil [data-tests="ouvrir"]').filter((x) => x.includes('minutes')) };
      await clic('[data-tests="ouvrir"]'); // la ligne de l'accueil mène au volet
      Object.assign(vu, { titre: dit($('#minutes h4')), dit: tous('#minutes p'), commande: dit($('#minutes .court code')), seuil: $('[id="ajuste-minutes.alerte"]').value, ailleurs: !!$('[id="ajuste-tests.delai"]') });
      await clic('#minutes [data-tests="minutes"]');
      return { ...vu, public: tous('#minutes p'), champ: !!$('[id="ajuste-minutes.alerte"]'), envois };
    },
    machines: async () => {
      await clic('#reglages');
      await clic('[data-volet="tests"]');
      await clic('#tests-regles [data-volet="machines"]');
      await clic('#machine-ajouter'); // sans nom : rien ne part
      const vu = { vide: envois.length, jumelage: dit($('#jumeler')) };
      $('#machine-nom').value = ' grange ';
      await clic('#machine-ajouter');
      Object.assign(vu, { ligne: dit($('[data-machine="grange"]')), dit: dit($('#toast')) });
      await clic('#sheet-tabs [data-volet="tests"]');
      vu.choix = choix('#tests-regles');
      await clic('#sheet-tabs [data-volet="machines"]');
      await clic('[data-machine="grange"] [data-retirer]');
      vu.reste = !!$('[data-machine]');
      await clic('#sheet-tabs [data-volet="tests"]');
      return { ...vu, apres: [vu.reste, choix('#tests-regles')], envois };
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
