// Une tâche sans PR, les points ouverts, l'agent qui attend et « @ » dans la saisie (page_faux.cjs). Lancé par test_page_sans_pr.py : parcours.
const path = require('path'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3], { A, B, C } = projet, envois = [], donnees = projet.donnees();
const [a, b] = donnees.branches, repos = (x, plus = {}) => Object.assign(x.tache.conversation, { etat: 'attend', joignable: true, ...plus });
let refus = null;
const repondre = (url, opts) => {
  if (url.endsWith('/donnees')) return rendre(donnees);
  if (url.includes('/conversation/')) return rendre({ ...projet.echanges(), tache: url.split('/').pop() });
  if (!opts || opts.method !== 'POST') return null;
  envois.push([url.split('/').pop(), JSON.parse(opts.body)]);
  return refus ? rendre({ erreur: refus }, 400) : rendre({ etat: 'ok', commit: 'abcdef123456', conversation: 'close' });
};
const relecture = (plus) => ({ a_jour: true, sha: b.pr.tete, date: '2026-12-19T15:40:00Z', relecteur: 'codex', tours: 1, relecteurs: {}, bloquantes: 1, importantes: 0, mineures: 0, resolues: [], remarques: [
  { id: 'R1', gravite: 'bloquant', ou: 'tri.ts:21', texte: "L'ordre saute", titre: "L'ordre saute", statut: 'nouveau', corrige: false, en_cours: null }], ...plus });

finir(async () => {
  if (parcours === 'poser' || parcours === 'toujours') repos(a);
  if (parcours === 'terminer') { repos(a); Object.assign(a, { avance: 0, parcours: { genre: 'question', nom: 'Question ou analyse', etape: 'Réponse rendue', suite: 'Archivage', geste: null, part: Date.now() / 1000 + 47.5 * 3600 } }); }
  if (parcours === 'inacheve') { repos(a); Object.assign(a, { avance: 0, parcours: { genre: 'changement', nom: 'Petit changement', etape: 'Travail à commiter', suite: 'Poser sur main', geste: "Demande-lui de commiter ce qu'il a changé, ou d'y renoncer", part: null } }); }
  if (parcours === 'attend') {
    repos(a, { question: 'Je garde les accents ?' });
    a.date = 1;
    donnees.branches.push({ ...structuredClone(a), nom: `tache/${C}`, date: 2, avance: 0, tache: { ...structuredClone(a.tache), nom: C, titre: 'Aide', rejointe: 43, conversation: { etat: 'travaille', joignable: true } } });
  }
  if (parcours === 'malgre') { repos(b); b.tache.session = true; b.pr.exige = { ...b.pr.exige, rendu: false }; b.pr.relecture = relecture(); }
  const point = (id, plus) => ({ id, gravite: 'important', ou: 'filtres.ts:4', texte: 'Le filtre se perd au retour', titre: 'Filtre perdu', statut: 'nouveau', corrige: false, en_cours: null, ...plus });
  if (parcours === 'ouverts') donnees.points = [{ pr: 42, titre: 'feat(liste): le panneau (#42)', etat: 'MERGED', branche: 'tache/panneau-filtres', relecteur: 'codex', points: [point('R3'), point('R4', { titre: '<b>Libellé</b>', gravite: 'mineur' }), point('R5', { corrige: true })] }];
  const { window, $, clic } = await ouvrir(page, repondre, { donnees, installation: (I) => { I.toujours_pr = parcours === 'toujours'; } });
  const dit = (el) => (el ? el.textContent.replace(/[\s\u00a0\u202f]+/g, ' ').trim() : null), tous = (s, el = window.document) => [...el.querySelectorAll(s)].map(dit);
  const carte = (nom) => $(`.card[data-branch="tache/${nom}"]`), touche = (key) => { const e = new window.KeyboardEvent('keydown', { bubbles: true, cancelable: true }); e.key = key; $('#c-msg').dispatchEvent(e); return e.defaultPrevented; };
  const erreur = () => ($('#sheet-err').hidden ? '' : dit($('#sheet-err span')));
  const sorties = {
    poser: async () => {
      const etapes = tous('.avance li', carte(A)), boutons = tous('.actions .btn', carte(A));
      await clic(`[data-poser="tache/${A}"]`);
      const fiche = [dit($('#sheet-title')), tous('.checks li'), tous('.msg')];
      while (!$('#sheet-root').classList.contains('open')) await souffle(); // personne ne touche un bouton avant que la fiche soit là
      refus = 'conflit avec main (a.txt)';
      await clic('#p-go');
      const manque = erreur();
      refus = null;
      await clic('#p-go');
      return { etapes, boutons, fiche, manque, envois, toast: dit($('#toast')), ouverte: $('#sheet-root').classList.contains('open') };
    },
    toujours: async () => { // du code passe toujours par une PR : rien ne se pose, ni d'une carte, ni de sa fiche
      const etapes = tous('.avance li', carte(A)), cartes = tous('.actions .btn', carte(A));
      await clic(`.card[data-branch="tache/${A}"] [data-onglet="conversation"]`);
      const rapides = tous('.quick button');
      await clic('[data-onglet="details"]');
      const fiche = tous('#sheet-body .btn'), poser = window.document.querySelectorAll('[data-poser]').length;
      await clic('#new-task');
      return { etapes, cartes, rapides, fiche, poser, departs: tous('[data-depart]'), rangs: [...window.document.querySelectorAll('[data-depart]')].map((x) => x.dataset.depart) };
    },
    terminer: async () => {
      const finie = tous('.finie-ici'), titres = tous('#encours h2'), encours = !!carte(A), accueil = tous(`#raccourcis [data-nom="tache/${A}"]`).length;
      await clic(`[data-terminer="tache/${A}"]`);
      await clic('#t-go');
      return { finie, titres, encours, accueil, envois, restent: tous('.finie-ici') };
    },
    inacheve: async () => { // rien de commité, mais des fichiers changés : ce n'est pas une question répondue
      const vu = { carte: tous('.parcours > div', carte(A)), finies: tous('.finie-ici').length, boutons: tous('.actions .btn', carte(A)) };
      await clic(`.card[data-branch="tache/${A}"] [data-onglet="conversation"]`);
      await clic('#sheet-tabs [data-onglet="details"]');
      return { ...vu, fiche: tous('#sheet-body .parcours > div') };
    },
    attend: async () => {
      const cartes = [...window.document.querySelectorAll('#encours .card.tap')];
      const vu = {
        ordre: cartes.map((x) => [x.dataset.branch, x.classList.contains('attend')]), titre: dit($('#encours h2')), question: dit($('.ask', carte(A))), bouton: tous('.actions .btn', carte(A))[0],
        contribue: [tous('.avance li', carte(C)), tous('.chip', carte(C))], pr: tous('.chip', carte(B)) };
      await clic(`.card[data-branch="tache/${A}"] [data-onglet="conversation"]`);
      return { ...vu, saisie: !!$('#c-msg') };
    },
    malgre: async () => {
      const boutons = tous('.actions .btn', carte(B)).slice(0, 2), etapes = tous('.avance li', carte(B));
      await clic(`[data-merge="tache/${B}"]`);
      const geste = dit($('#m-go'));
      await clic('#m-go');
      return { boutons, etapes, geste, envois };
    },
    ouverts: async () => {
      const resume = dit($('[data-garde="ouverts"] summary')), points = tous('[data-garde="ouverts"] .nom');
      $('[data-garde="ouverts"]').open = true;
      await clic('[data-classer="42:R4"]');
      const classe = { points: tous('[data-garde="ouverts"] .nom'), ouvert: $('[data-garde="ouverts"]').open, toast: dit($('#toast')) };
      await clic('[data-act="annuler-classement"]');
      const rouvert = dit($('[data-garde="ouverts"] summary'));
      await clic('[data-reprendre="42:R3"]');
      return { resume, points, classe, rouvert, envois, saisie: $('#c-msg').value, neuve: $('.sheet').classList.contains('neuve') };
    },
    citer: async () => {
      await clic('#new-task');
      const liste = () => tous('[data-cite] b');
      const taper = async (texte, curseur = texte.length) => { $('#c-msg').value = texte; $('#c-msg').setSelectionRange(curseur, curseur); $('#c-msg').dispatchEvent(new window.Event('input', { bubbles: true })); await souffle(); return liste(); };
      const vu = { tout: await taper('@'), mots: await taper('Reprends @filtres'), accents: await taper('@decisions'), numero: await taper('@41'), mail: await taper('ada@example'), rien: await taper('@zzz'), commande: await taper('/x @41') };
      await taper('Comme @41 mais en mieux', 9);
      await clic('[data-cite="0"]');
      vu.pose = [$('#c-msg').value, $('#c-msg').selectionStart, liste()];
      await taper('Voir @tri');
      vu.rang = [touche('ArrowDown'), $('[data-cite][aria-selected="true"]').dataset.cite, touche('Enter'), $('#c-msg').value];
      await taper('Garde @tri');
      vu.echap = [touche('Escape'), liste(), $('#sheet-root').classList.contains('open'), await taper('Garde @tris')];
      vu.apres = await taper('Garde le @tri');
      return vu;
    }
  };
  return sorties[parcours]();
});
