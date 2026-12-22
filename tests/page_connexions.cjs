// Les réglages de la page : les comptes connectés, et s'y connecter (page_faux.cjs). Lancé par test_connexions.py : parcours.
const path = require('path'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3], envois = [];
const comptes = [
  { id: 'principal', genre: 'claude', nom: 'Principal', connecte: true, qui: 'moi@example.org', offre: 'max', fin: 4102444800, coupe: false, en_cours: null },
  { id: 'second', genre: 'claude', nom: 'Second', connecte: false, qui: null, offre: null, fin: null, coupe: false, en_cours: null },
  { id: 'codex', genre: 'chatgpt', nom: 'ChatGPT', connecte: true, offre: 'ChatGPT', coupe: true, en_cours: null },
  { id: 'github', genre: 'github', nom: 'GitHub', connecte: true, qui: 'moi', coupe: false, en_cours: null }];
const LIENS = { second: ['https://claude.ai/oauth/authorize?a=1&b=2', null, true], codex: ['https://auth.openai.com/codex/device', 'F3K9-GQPDO', false] };
let cours = {};
const connexion = (id, etat) => ({ etat, lien: LIENS[id][0], code: LIENS[id][1], a_recoller: LIENS[id][2], erreur: null });
// Le regard sur une connexion revient toutes les 2 s : ici, tout de suite.
const attendre = globalThis.setTimeout;
globalThis.setTimeout = (f, ms, ...x) => attendre(f, ms === 2000 ? 5 : ms, ...x);

const repondre = (url, opts) => {
  if (url.endsWith('/donnees')) { const d = projet.comptes(); if (parcours === 'autre') d.moi.proprietaire = false; return rendre(d); }
  if (url === '/traitements.json') return rendre(projet.traitements());
  if (url.endsWith('/connexions')) return rendre({ comptes });
  const suivi = /\/connexions\/(\w+)$/.exec(url);
  if (suivi) {
    const c = cours[suivi[1]] || null;
    if (c && c.etat === 'verifie') { c.etat = 'faite'; Object.assign(comptes[1], { connecte: true, offre: 'pro', qui: 'deux@example.org' }); }
    return rendre({ connexion: c });
  }
  if (url.endsWith('/connecter')) {
    const d = JSON.parse(opts.body);
    envois.push(d);
    cours[d.compte] = d.annuler ? null : connexion(d.compte, d.code ? 'verifie' : 'attente');
    return rendre({ connexion: cours[d.compte] && { ...cours[d.compte] } }, 202);
  }
  return rendre({});
};

finir(async () => {
  const { window, $, clic } = await ouvrir(page, repondre), { document } = window;
  const dit = (el) => (el ? el.textContent.replace(/[\s\u00a0\u202f]+/g, ' ').trim() : null), tous = (s) => [...document.querySelectorAll(s)];
  const rangs = () => tous('.raccord').map((r) => [dit(r.querySelector('b')), dit(r.querySelector('small')), dit(r.querySelector('.rang .btn'))]);
  if (parcours === 'autre') return { bouton: !$('#reglages').hidden };
  await clic('#reglages');
  await souffle(20);
  if (parcours === 'liste') return { rangs: rangs() };
  if (parcours === 'claude') {
    await clic('[data-connecter="second"]');
    await souffle(20);
    const a = $('.pas a'), lien = ['href', 'target', 'rel'].map((k) => a.getAttribute(k));
    $('#recolle').value = 'bon-code';
    await souffle(40);
    const garde = $('#recolle').value;
    await clic('[data-recoller]');
    await souffle(60);
    return { lien, garde, envois, toast: dit($('#toast')), rang: rangs()[1] };
  }
  await clic('[data-connecter="codex"]');
  const avant = dit($('.pas')), rien = envois.length;
  await clic('[data-confirmer]');
  await souffle(20);
  const code = dit($('.court b'));
  await clic('[data-abandonner]');
  await souffle(20);
  return { avant, rien, code, envois, apres: tous('.pas').length };
});
