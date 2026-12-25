// Une adresse qui demande quelque chose à la page : `#tache=…`, `#ouvrir=…`. Chaque parcours dit ce qui se voit, ce qui reste dans
// l'adresse et dans l'onglet, et tout ce qui est parti au service.
const path = require('path'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3], partis = [];
const TEXTE = 'Trier la liste, « à l’envers »\n- sans <img src=x onerror=alert(1)>\n- 100 % & plus', lien = (texte, cle = 'tache') => `https://dev.example.org/?projet=x#${cle}=${encodeURIComponent(texte)}`;
let session = parcours !== 'connexion', donnees = projet.donnees();
if (parcours === 'lecteur') donnees.moi = { proprietaire: false };
const adresse = {
  long: lien('é'.repeat(12001)), illisible: 'https://dev.example.org/#tache=%E9', vide: lien(' \u200b '), cache: lien('Ajoute\u202e un \u200bfiltre\r\nici\u{e0041}'), plus: 'https://dev.example.org/#tache=Trier+la+liste',
  ouvrir: lien(projet.A, 'ouvrir'), ouvrir_absente: lien('partie', 'ouvrir'), autre: 'https://dev.example.org/#ailleurs', deja: lien(TEXTE)
}[parcours] || lien(TEXTE);

const repondre = (url, opts) => {
  partis.push(`${url} ${(opts && opts.body) || ''}`);
  if (url.includes('/donnees')) return session ? rendre(donnees) : rendre({ erreur: 'session' }, 401);
  if (url.includes('/conversation/')) return rendre(projet.echanges());
  return url.includes('/brouillons') ? rendre({ brouillons: [] }) : null;
};

finir(async () => {
  const garde = parcours === 'deja' ? { garde: { 'atboard-versions-brouillons': JSON.stringify({ aa: { id: 'aa', version: 0, texte: 'Mon texte à moi', titre: '', compte: 'principal', reglages: {}, fichiers: [], maj: 1 } }) } } : {};
  const { window, $, module } = await ouvrir(page, repondre, { donnees, adresse, ...garde });
  await souffle(30);
  const { F } = await module('fiche'), vu = {};
  const voir = () => ({ saisie: $('#c-msg') && $('#c-msg').value, adresse: window.location.href, onglet: Object.values(window.sessionStorage), toast: $('#toast').textContent, images: window.document.querySelectorAll('img[src="x"]').length });
  vu.avant = voir();
  if (parcours === 'connexion') { // revenue de la porte : la même page, le même onglet, l'adresse nue
    session = true;
    (await module('adresse')).reprendreAdresse();
    (await module('reseau')).schedule(0);
    await souffle(30);
    vu.apres = voir();
  }
  if (parcours === 'touche') { // un second lien, la page ouverte ; puis il écrit : le brouillon s'enregistre comme un autre
    window.location.hash = '#tache=Un%20second%20lien';
    window.dispatchEvent(new window.Event('hashchange'));
    await souffle(30);
    vu.apres = voir();
  }
  const brouillons = await module('brouillons');
  return { ...vu, fiche: F && F.nom, textes: Object.keys(brouillons.fiches).length, fuites: partis.filter((x) => /Trier|onerror|second|tache=|filtre/.test(decodeURIComponent(x))), attendu: TEXTE };
});
