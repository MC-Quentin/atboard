// Les cartes et le détail de chaque compte : la vraie page devant un projet inventé (page_faux.cjs, page_donnees.cjs), dans une
// installation qui sert un aperçu. Rend en JSON ce qu'elle montre. Lancé par test_jetons.py et test_page_modules.py.
const path = require('path'), { finir, ouvrir: ouvrirPage, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), donnees = projet.comptes(), envois = [];
// L'heure est celle des données : les âges, « aujourd'hui » et les prévisions en partent.
const Vraie = Date;
globalThis.Date = class extends Vraie { constructor(...x) { super(...(x.length ? x : [donnees.genere * 1000])); } static now() { return donnees.genere * 1000; } };
const repondre = (url, opts) => {
  if (opts && opts.method === 'POST') envois.push([url.split('/').at(-1), JSON.parse(opts.body)]);
  return rendre(url.endsWith('/donnees') ? donnees : url === '/traitements.json' ? projet.traitements() : url.includes('/conversation/') ? projet.echanges() : {});
};
const dit = (el) => (el ? el.textContent.replace(/[\s\u00a0\u202f]+/g, ' ').trim() : null);

finir(async () => {
  const { window: { document }, module } = await ouvrirPage(page, repondre, { installation: (I) => { I.modules.apercu = true; } });
  const tous = (s, el = document) => [...el.querySelectorAll(s)], ouvrir = async (s) => { document.querySelector(s).click(); await souffle(); };
  const vu = { comptes: {} };
  vu.cartes = tous('#encours .card').map((c) => [dit(c.querySelector('.marque')), dit(c.querySelector('.qui')), dit(c.querySelector('.conso')), dit(c.querySelector('.meta'))]);
  for (const compte of ['principal', 'second', 'codex']) {
    await ouvrir(`.widget [data-compte="${compte}"]`);
    const corps = document.querySelector('#compte'), court = tous('h4', corps).map((x) => dit(x.firstChild));
    await ouvrir('[data-act="suite"]');
    vu.comptes[compte] = { court, ouverts: tous('.agent[aria-expanded="true"]').map((x) => x.dataset.compte), limites: tous('.limite', corps).map((x) => [dit(x.querySelector('span')), tous('small', x).map(dit).join(' | ')]),
      modeles: tous('.conso-table tbody th', corps).map(dit), conso: dit(corps.querySelector('.totaux')) + dit(corps.querySelector('.conso-table')), rangs: tous('.rang .grow b', corps).map(dit) };
  }
  await ouvrir('.widget [data-compte="codex"]');
  vu.replie = document.querySelector('#compte').innerHTML;
  // Chaque état d'un agent, et d'une erreur, jusqu'à la carte : les données changent, la page se redessine.
  const { D: Pr } = await module('etat'), { render } = await module('cartes');
  const B = `tache/${projet.B}`, b = Pr.branches.find((x) => x.nom === B), carte = () => document.querySelector(`.card[data-branch="${B}"]`), conv = b.tache.conversation;
  const essai = (session, x, dePr = {}, deB = {}) => {
    b.tache.session = session;
    Object.assign(conv, { detail: null, question: null, url: 'https://claude.ai/code/session_x' }, x);
    Object.assign(b, { a_pousser: 0, non_poussee: false }, deB);
    Object.assign(b.pr, { ci: 'ok', echecs: [], echecs_passes: [], conflit: false }, dePr);
    projet.jugee(b);
    render();
    return { etapes: tous('.avance li', carte()).map(dit), agent: dit(carte().querySelector('.chip')), bilan: tous('.bilan span', carte()).map(dit), boutons: tous('.actions .btn', carte()).map(dit).filter(Boolean) };
  };
  const casse = [{ nom: 'Tests et construction', url: null }], attend = { etat: 'attend' }, travaille = { etat: 'travaille' };
  vu.etats = {
    travaille: essai(true, travaille), autorisation: essai(true, { ...attend, detail: 'autorisation' }), question: essai(true, { ...attend, question: 'On y va ?' }),
    arriere_plan: essai(true, { ...attend, detail: 'arriere_plan' }), repos: essai(true, attend), arretee: essai(false, { etat: 'arretee' }), veille: essai(false, { etat: 'arretee', veille: true, question: 'On y va ?' }),
    ci_en_correction: essai(true, travaille, { ci: 'echec', echecs: casse }), ci_en_echec: essai(true, attend, { ci: 'echec', echecs: casse }), ci_repasse: essai(true, attend, { ci: 'en_cours', echecs_passes: [{ nom: casse[0].nom, corrige: false }] }),
    conflit: essai(true, attend, { conflit: true }), a_pousser: essai(true, attend, { relecture: null, apercu_ouvert: true }, { a_pousser: 2, non_poussee: true }), prete: essai(true, attend, { relecture: null, apercu_ouvert: true })
  };
  essai(true, { ...attend, debut: donnees.genere - 600 });
  vu.relais = dit(carte().querySelector('.qui'));
  const neuve = structuredClone(donnees.branches.find((x) => x.nom === b.nom));
  Object.assign(b.pr, neuve.pr);
  for (const m of b.pr.relecture.remarques) if (m.id === 'R3') m.corrige = false;
  const fiche = await module('fiche'), { corriger } = await module('points');
  fiche.openBranch(b.nom, 'points');
  fiche.F.sel.add('R3').add('R4');
  for (const m of b.pr.relecture.remarques) if (m.id === 'R3') m.corrige = true;
  corriger('sel');
  await souffle();
  vu.confie = { message: envois.find((x) => x[0] === 'ecrire')[1].message, notes: envois.filter((x) => x[0] === 'corriger').map((x) => x[1]) };
  fiche.closeSheet();
  Pr.branches.splice(Pr.branches.indexOf(b), 1, structuredClone(donnees.branches.find((x) => x.nom === b.nom)));
  render();
  vu.passees = tous('#graph .row.fusion .nb').map(dit);
  const { L } = await module('arbre'), { openCommit } = await module('fiche');
  openCommit(L.rows.findIndex((r) => L.fusions.has(r.c.s)));
  vu.fusion = dit(document.querySelector('#sheet-body .somme'));
  // Les cas qu'une seule semaine ne montre pas : le début d'une fenêtre, sa fin, et la fenêtre de 5 h.
  const { D } = await module('etat'), t = donnees.genere, q = D.agents.quotas;
  const suite = async (compte, limites) => { q[compte] = { releve: t, ...limites }; const carre = `.widget [data-compte="${compte}"]`; if (document.querySelector(carre).getAttribute('aria-expanded') === 'true') await ouvrir(carre); await ouvrir(carre); return dit(tous('#compte .limite small')[2]) || ''; };
  vu.rythmes = { 'trop tôt': await suite('principal', { semaine: 9, semaine_fin: t + 6.5 * 86400 }), 'épuisée': await suite('principal', { semaine: 100, semaine_fin: t + 86400 }), '5 h': await suite('principal', { fenetre: 60, fenetre_fin: t + 2.5 * 3600 }) };
  const { coutTexte } = await module('conso');
  vu.couts = [{ cout: null, sans_prix: ['x'], traites: 58e6 }, { cout: 30.2, sans_prix: ['x'] }, { cout: 30.2, sans_prix: [] }, { cout: 0.001 }].map((x) => coutTexte(x).replace(/\u00a0/g, ' '));
  // Le nom donné à la tâche passe devant le titre de sa PR ; sans lui, la PR.
  const titre = () => dit(tous('.card').find((x) => x.dataset.branch === b.nom).querySelector('.title')), nommee = Pr.branches.find((x) => x.nom === b.nom);
  vu.nom = [titre()];
  Object.assign(nommee.tache, { nommee: true, titre: 'Tri de la liste' });
  render();
  vu.nom.push(titre());
  // Une tâche et un compte Claude dont aucun modèle n'a de prix ici : leurs jetons à la place du coût, une seule fois.
  const sans = Pr.branches.find((x) => x.nom === b.nom), rien = { cout: null, part_cout: null, sans_prix: ['neuf'] };
  Object.assign(sans.tache.jetons, rien, { lignes: [] });
  Object.assign(D.agents.comptes.second.conso.semaine, rien, { modeles: [{ modele: 'neuf', traites: 63.7e6, ...rien }] });
  render();
  const { consoHtml } = await module('conso'), bac = document.createElement('div');
  bac.innerHTML = consoHtml(sans.tache.jetons);
  if (document.querySelector('.widget [data-compte="second"]').getAttribute('aria-expanded') !== 'true') await ouvrir('.widget [data-compte="second"]');
  vu.sans = { carte: dit(tous('.card').find((x) => x.dataset.branch === b.nom).querySelector('.conso')), fiche: dit(bac.querySelector('.somme')), titre: dit(bac.querySelector('h4')),
    compte: tous('#compte .totaux > div').map(dit) };
  return vu;
});
