// « Envoyer sans changer » reprend l'envoi refusé, et lui seul : le service répond quand on le lui dit (page_faux.cjs).
const path = require('path'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3];
const A = `tache/${projet.A}`, B = `tache/${projet.B}`, envois = [], bouton = '[data-act="sans-reglage"]';
const repondre = (url, opts) => {
  if (url.includes('/conversation/')) return rendre(projet.echanges());
  return url.endsWith('/ecrire') ? new Promise((ok) => envois.push({ ...JSON.parse(opts.body), repondre: ok })) : null;
};
const refuser = async () => { envois.at(-1).repondre(rendre({ erreur: 'réglage refusé', sans_reglage: true }, 400)); await souffle(); };

finir(async () => {
  const { $, clic, ecrire, module } = await ouvrir(page, repondre, { donnees: projet.donnees() }), { openBranch } = await module('fiche');
  const aller = async (nom) => { openBranch(nom, 'conversation'); await souffle(); };
  await aller(A);
  ecrire('[data-choix="modele"]', 'sonnet', 'change');
  ecrire('#c-msg', 'Message de A');
  await clic('#c-send');
  await ({
    sur_place: async () => { await refuser(); await clic(bouton); },
    retouche: async () => { await refuser(); ecrire('#c-msg', 'Message de A, retouché'); await clic(bouton); },
    autre_texte: async () => { ecrire('#c-msg', 'La suite, pas finie'); await refuser(); await clic(bouton); },
    autre_fiche: async () => { await aller(B); ecrire('#c-msg', 'Brouillon de B'); await refuser(); },
    rouverte: async () => { await aller(B); await aller(A); await refuser(); await clic(bouton); }
  })[parcours]();
  return { envois: envois.map(({ tache, message, modele }) => [tache, message, modele || null]), saisie: $('#c-msg').value, bouton: !!$(bouton) && !$('#sheet-err').hidden, erreur: $('#sheet-err').hidden ? '' : $('#sheet-err span').textContent };
});
