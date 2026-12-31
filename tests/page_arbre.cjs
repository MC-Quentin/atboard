// L'arbre à côté de sa liste, et les cartes sans réponses rapides, dans la vraie page (page_faux.cjs). Lancé par test_page_arbre.py.
const path = require('path'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3], { A, B } = projet, donnees = projet.donnees();
Object.assign(donnees, projet.ajouts());

const tache = (nom, i, plus) => { // une branche de plus, d'un commit, partie du même commit de main que les autres
  const s = `${i}`.repeat(12), c = donnees.commits.find((x) => x.s === donnees.main.tete);
  donnees.commits.unshift({ s, p: [c.s], t: donnees.commits[0].t + 60, m: `feat: ${nom}` });
  donnees.branches.push({ ...structuredClone(donnees.branches[0]), nom: `tache/${nom}`, tete: s, avance: 1, ...plus });
};

finir(async () => {
  if (parcours !== 'deux') for (let i = 1; i <= (parcours === 'ordinateur' ? 35 : 5); i++) tache(`lot-${i}`, i);
  const { window, $, clic, module } = await ouvrir(page, (url) => (url.endsWith('/donnees') ? rendre(donnees) : url.includes('/conversation/') ? rendre(projet.echanges()) : null));
  const tous = (s) => [...window.document.querySelectorAll(s)], dit = (el) => el.textContent.replace(/\s+/g, ' ').trim(), arbre = $('#arbre');
  const relire = async () => { await clic('#refresh'); await souffle(20); };
  const colonnes = () => ({ cadre: $('.hist').style['--arbre'], dessin: $('#arbre .dessin').style.width, lignes: tous('#graph .row').length, noeuds: tous('#arbre .dessin g').length, dessins: tous('#graph .row > svg').length });
  return ({
    cartes: async () => {
      const carte = tous('#encours .quick').length;
      (await module('fiche')).openBranch(`tache/${B}`, 'conversation');
      await souffle(30);
      return { carte, boutons: tous(`#encours [data-branch="tache/${B}"] .actions [data-merge], #encours [data-branch="tache/${B}"] .actions .more`).length, fiche: tous('#sheet-foot .quick button').map(dit) };
    },
    deux: async () => ({ ...colonnes(), traits: tous('#graph .trait').length, jours: tous('#graph .day').length }),
    sept: async () => {
      await clic('#barre [data-aller="versions"]'); // cachée, elle ne se mesure pas
      window.dispatchEvent(new window.Event('resize')); // dans un navigateur, la case qui se montre suffit (ResizeObserver)
      await souffle();
      const vu = { repos: colonnes(), cote: dit($('#cote')), dit: $('#cote').getAttribute('aria-label') };
      arbre.scrollLeft = 42;
      donnees.commits[0].m = 'feat: autre';
      donnees.commits.unshift({ s: 'abcabcabcabc', p: [donnees.commits[0].s], t: donnees.commits[0].t + 60, m: 'feat: encore' });
      await relire();
      return { ...vu, apres: colonnes(), glisse: arbre.scrollLeft };
    },
    mise: async () => {
      const cle = '[data-mise="pr:42"]';
      arbre.scrollLeft = 14;
      await clic(`#graph .row${cle}`);
      const vu = { ouverte: colonnes(), ligne: $(`#graph .row${cle}`).getAttribute('aria-expanded'), plis: tous('#graph .pli').length };
      arbre.scrollLeft = 0;
      await clic('[data-act="mise"]');
      return { ...vu, fermee: colonnes(), glisse: arbre.scrollLeft };
    },
    recherche: async () => {
      $('#q').value = 'panneau';
      $('#q').dispatchEvent(new window.Event('input', { bubbles: true }));
      await souffle(160);
      return colonnes();
    },
    ordinateur: async () => { // ce petit DOM ne mesure rien : la page et la case de l'historique reçoivent leur largeur à la main
      const chercher = async (mot) => { $('#q').value = mot; $('#q').dispatchEvent(new window.Event('input', { bubbles: true })); await souffle(160); };
      const mesurer = async (fenetre, page_, liste) => {
        for (const [s, value] of [['#grille', page_], ['.hist', liste]]) Object.defineProperty($(s), 'clientWidth', { value, configurable: true });
        window.innerWidth = fenetre;
        window.dispatchEvent(new window.Event('resize'));
        await chercher(''); // dans un navigateur, la case qui change de largeur suffit (ResizeObserver)
        return colonnes();
      };
      const vu = { ou: arbre.closest('[data-widget]').dataset.widget, large: await mesurer(1440, 1392, 924), etroite: await mesurer(1440, 1392, 456), minuscule: await mesurer(1024, 976, 317), immense: await mesurer(1920, 1872, 1244), compte: dit($('#hist-count')) };
      await chercher('panneau');
      return { ...vu, recherche: colonnes(), telephone: await mesurer(390, 366, 366) };
    }
  })[parcours]();
});
