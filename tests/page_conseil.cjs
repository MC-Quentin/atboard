// Quel compte prendre, le quota qui arrive au bout, à qui confier la relecture (page_faux.cjs). Lancé par test_page_conseil.py : parcours.
const path = require('path'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3], { A, B, T } = projet, envois = [];
const donnees = projet.comptes(), [a, b] = donnees.branches;
const phrase = (x, compte = 'second', limite = '') => ({ compte, phrase: x, limite });
donnees.agents.propositions = { '': { principal: phrase('Il reste <plus> à second.') }, reponse: { principal: phrase('Moins cher ailleurs.', 'codex') }, commit: {}, pr: { principal: phrase('Fable est au bout.', 'second', 'Fable') } };
const QUOTA = { compte: 'principal', part: 92, fin: T + 3600, dite: 'de ses 5 heures', autre: 'second', phrase: 'Second a de la place.' };
if (['tache', 'travaille', 'autre'].includes(parcours)) a.tache.quota = QUOTA;
if (parcours === 'seul') a.tache.quota = { ...QUOTA, part: 100, autre: undefined, phrase: undefined };
if (parcours !== 'travaille') a.tache.conversation.detail = null;
if (parcours === 'travaille') a.tache.conversation.etat = 'travaille';
if (parcours === 'autre') donnees.moi = { ...donnees.moi, proprietaire: false };
b.pr.relecteur_conseille = { relecteur: 'principal', raison: 'Codex a écrit <ce> code' };
if (parcours === 'dejalue') { b.pr.relecture.relecteurs.principal = { date: '2026-12-19T15:40:00Z', a_jour: true }; b.pr.relecture.verifiee = { relecteur: 'principal', date: '2026-12-19T15:50:00Z' }; }
if (parcours === 'encours') b.pr.relecture_demande = { etat: 'en_cours', relecteur: 'principal', quand: T - 120, corriges: true };
const repondre = (url, opts) => {
  if (url.endsWith('/donnees')) return rendre(donnees);
  if (url.includes('/conversation/')) return rendre({ ...projet.echanges(), tache: url.split('/').pop(), etat: parcours === 'travaille' ? 'travaille' : 'attend' });
  if (!opts || opts.method !== 'POST') return null;
  envois.push([url.split('/').pop(), JSON.parse(opts.body)]);
  return parcours === 'refus' ? rendre({ erreur: 'aucun point corrigé' }, 409) : rendre({ etat: 'ok' });
};

finir(async () => {
  const { window, $, clic, ecrire } = await ouvrir(page, repondre, { donnees }), { document } = window;
  const dit = (el) => (el ? el.textContent.replace(/[\s\u00a0\u202f]+/g, ' ').trim() : null), tous = (s, el = document) => [...el.querySelectorAll(s)].map(dit);
  const encart = () => tous('#c-haut .conseil');
  if (parcours === 'neuve') {
    await clic('#new-task');
    await souffle(20);
    const vu = { depart: encart(), gras: !!$('.conseil plus') };
    const partir = async (mot) => { [...document.querySelectorAll('.quick button')].find((x) => dit(x) === mot).click(); await souffle(); return encart(); };
    vu.departs = tous('.quick button');
    vu.reponse = await partir('Enquête');
    vu.commit = await partir('Simple commit');
    vu.pr = await partir('Avec une PR'); // la raison ne vaut que pour Fable, qui n'est pas choisi
    ecrire('[data-choix="modele"]', 'fable', 'change');
    vu.fable = encart();
    await clic('#c-haut .conseil [data-account]');
    return { ...vu, choisi: $('#sheet-tabs [aria-pressed="true"]').dataset.account, apres: encart(), envois: envois.filter(([x]) => x !== 'brouillon') };
  }
  if (['relecture', 'dejalue', 'encours', 'refus'].includes(parcours)) {
    await clic(`.card[data-branch="tache/${B}"] [data-onglet="points"]`);
    const vu = { relecteurs: tous('#sheet-body .seg [data-relire]'), conseille: [...document.querySelectorAll('#sheet-body .conseille')].map((x) => x.dataset.relire), notes: tous('#sheet-body .note'), verifier: tous('#sheet-body [data-corriges]'), kicker: tous('#sheet-body .kicker').at(-1) };
    if (!$('#sheet-body [data-corriges]')) return vu;
    while (!$('#sheet-root').classList.contains('open')) await souffle(); // avant, une erreur se dirait hors de la fiche
    await clic('#sheet-body [data-corriges]');
    await souffle(20);
    return { ...vu, envois, apres: tous('#sheet-body .seg [data-relire]'), erreur: $('#sheet-err').hidden ? null : dit($('#sheet-err span')) };
  }
  const vu = { puces: tous('.chip', $(`.card[data-branch="tache/${A}"]`)).filter((x) => /Quota/.test(x)) };
  await clic(`.card[data-branch="tache/${A}"]`);
  if (parcours !== 'autre') await clic('#sheet-tabs [data-onglet="conversation"]');
  await souffle(20);
  vu.saisie = encart();
  if (parcours === 'tache') {
    await clic('#c-haut .conseil [data-account]');
    Object.assign(vu, { message: $('#c-msg').value, compte: $('[data-choix="compte"]').value, cout: dit($('.cout')), apres: encart() });
    ecrire('[data-choix="compte"]', 'principal', 'change');
    ecrire('#c-msg', 'Garde mon texte');
    await clic('#c-haut .conseil [data-account]');
    vu.garde = $('#c-msg').value;
  }
  return { ...vu, envois };
});
