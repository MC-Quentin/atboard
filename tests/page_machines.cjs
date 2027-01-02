// Le volet « Machines », jumelage allumé, sur une page inventée (page_faux.cjs). Lancé par test_page_machines.py : parcours.
const path = require('path'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3], envois = [], lectures = [], T = 1768200000, maintenant = Date.now() / 1000;
const attendre = globalThis.setTimeout;
globalThis.setTimeout = (f, ms, ...x) => attendre(f, ms === 3000 ? 5 : ms, ...x); // une machine est attendue : tout de suite
const infos = { nom: 'Portable <b>', famille: 'macos', systeme: 'macOS 26.4', processeur: 'Apple M3', carte: 'Apple M3', coeurs: 8, memoire: 24 * 2 ** 30, navigateurs: ['Chrome', 'Safari'] };
const machine = (plus) => ({ id: 'a1', etat: 'jumelee', infos, duree: 'toujours', depuis: T, fin: null, vu: maintenant, arretee: false, en_cours: [], journal: [[T, 'a rendu son code'], [T + 60, 'jumelée']], en_ligne: true, nombre: null, dit: '', capacites: [], ...plus });
const etat = { machines: [], invitation: null, durees: [] }, lignes = { unix: 'curl <unix>', windows: 'irm windows' };
if (parcours === 'vues') etat.machines = [machine({}), machine({ id: 'b2', en_ligne: false, arretee: true, fin: T + 3600 }), machine({ id: 'c3', en_ligne: false }), machine({ id: 'd4', etat: 'finie', dit: 'sa durée est passée' })];
if (parcours === 'capacite') etat.machines = [machine({ capacites: [{ id: 'navigateur', nom: 'Navigateur', dit: 'un agent <ouvre>', accordee: false, manque: 'tu ne le lui as pas accordé' }] })];
const NAVIGATEUR = { id: 'navigateur', nom: 'Navigateur', dit: 'un agent <ouvre>', accordee: true, manque: '' };
const ouverture = { tache: 'ma-tache <b>', adresse: 'https://app.example.org/', version: 'main', depuis: T, vu: maintenant };
const nav = (id, plus) => machine({ id, capacites: [NAVIGATEUR], navigateur: { arretee: '', ouverture: null, image: null, ligne: '', ...plus } });
if (parcours === 'navigateur') etat.machines = [nav('a1', { ouverture, image: { id: 'f'.repeat(16), t: maintenant } }), nav('b2', { arretee: 'page' }), nav('c3', { arretee: 'machine' }), nav('d4', { ligne: 'colle <moi>' })];
let refus = null, vues = 0;
const repondre = (adresse, opts) => {
  const url = adresse.split('?')[0]; // chez un autre projet, chaque adresse nomme le sien
  if (url.endsWith('/donnees')) return rendre(projet.donnees());
  if (url.endsWith('/projets')) return rendre({ projets: [] });
  if (url.endsWith('/tests/reglages')) return rendre({ machines: [{ nom: 'grange', lieu: 'ssh:grange', verifiee: maintenant, manque: [], memoire: 8 * 2 ** 30, place: 40 * 2 ** 30, coeurs: 4 }] });
  if (url.endsWith('/jumelage/etat')) {
    lectures.push(1);
    if (etat.invitation && ++vues === 2) Object.assign(etat, { invitation: null, machines: [machine({ etat: 'attente', nombre: '042 137', journal: [] })] });
    return rendre(etat);
  }
  if (!opts || opts.method !== 'POST') return null;
  const route = url.split('/__versions/').pop(), corps = JSON.parse(opts.body);
  envois.push([route, corps]);
  if (refus) return rendre({ erreur: refus }, 400);
  if (route === 'jumelage/inviter') { etat.invitation = { fin: T + 600, duree: corps.duree }; return rendre({ ...etat, code: 'ABCD-EFGH', lignes }); }
  if (route === 'jumelage/annuler') etat.invitation = null;
  if (route === 'jumelage/confirmer') etat.machines = [machine({})];
  if (route === 'jumelage/retirer') etat.machines = [machine({ etat: 'finie', dit: 'retirée depuis la page' })];
  return rendre(etat);
};

finir(async () => {
  const { $, clic, window } = await ouvrir(page, repondre, { installation: (I) => { I.modules.jumelage = parcours !== 'eteint'; I.chez = parcours === 'chez'; if (parcours === 'essai') I.page_installee = 'https://dev.example.org'; } });
  const dit = (el) => (el ? el.textContent.replace(/[\s\u00a0\u202f]+/g, ' ').trim() : null), tous = (s) => [...window.document.querySelectorAll(s)].map(dit);
  await clic('#reglages');
  await clic('#sheet-tabs [data-volet="machines"]'); // un geste, depuis les réglages
  await souffle(10);
  const jusque = async (vrai) => { for (let i = 0; i < 300 && !vrai(); i++) await souffle(5); };
  const sorties = {
    parcours: async () => {
      const vu = { durees: tous('#jumelage-duree option'), ssh: dit($('[data-machine="grange"]')) };
      $('#jumelage-duree').value = 'jour';
      await clic('[data-geste="inviter"]');
      vu.lignes = tous('#jumeler .court code');
      vu.copier = [...window.document.querySelectorAll('#jumeler [data-copier]')].map((x) => x.dataset.copier);
      await jusque(() => $('.nombre'));
      vu.attente = dit($('[data-machine="a1"]'));
      await clic('[data-geste="confirmer"]');
      vu.jumelee = dit($('[data-machine="a1"]'));
      await clic('[data-machine="a1"] [data-geste="retirer"]');
      return { ...vu, restent: !!$('[data-machine="a1"]'), finies: dit($('#machines-finies')), dit: dit($('#toast')), envois };
    },
    refus: async () => { refus = '10 machines au plus'; await clic('[data-geste="inviter"]'); return { erreur: dit($('#sheet-err span')) || dit($('#toast')), formulaire: !!$('#jumelage-duree') }; },
    annuler: async () => { await clic('[data-geste="inviter"]'); await clic('[data-geste="annuler"]'); return { formulaire: !!$('#jumelage-duree'), envois }; },
    vues: async () => ({ machines: ['a1', 'b2', 'c3', 'd4'].map((id) => dit($(`[data-machine="${id}"]`))), finies: dit($('#machines-finies')), gras: !!$('#machines-liste b b') }),
    capacite: async () => { const vu = dit($('[data-machine="a1"]')); await clic('[data-geste="accorder"]'); return { vu, envois }; },
    navigateur: async () => {
      const vu = { active: dit($('[data-machine="a1"]')), dits: ['a1', 'b2', 'c3', 'd4'].map((id) => dit($(`[data-navigateur="${id}"]`))), image: $('[data-navigateur="a1"] img').getAttribute('src'), copier: $('[data-navigateur="d4"] [data-copier]').dataset.copier, gras: tous('[data-navigateur="a1"] b') };
      await clic('[data-navigateur="a1"] [data-geste="arreter"]');
      await clic('[data-navigateur="b2"] [data-geste="arreter"]');
      return { ...vu, envois };
    },
    essai: async () => {
      const lien = $('#jumeler a').getAttribute('href'), activation = !!$('#jumeler button'), ssh = !!$('[data-machine="grange"]');
      await clic('#sheet-tabs [data-volet="projets"]');
      return { lien, activation, ssh, lectures: lectures.length, projet: $('#ajustes a').getAttribute('href') };
    },
    chez: async () => ({ dit: dit($('#jumeler')), lectures: lectures.length, ssh: !!$('[data-machine="grange"]') }),
    eteint: async () => { const vu = dit($('#jumeler')); await clic('[data-geste="allumer"]'); return { dit: vu, lectures: lectures.length, ssh: !!$('[data-machine="grange"]'), envois }; }
  };
  return sorties[parcours]();
});
