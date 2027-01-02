// Les seuils de dépense dans la page : leur réglage, la carte, la fiche, la saisie (page_faux.cjs). Lancé par test_page_seuils.py : parcours.
const path = require('path'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3], envois = [], { A, B } = projet;
const ARRETE = { alerte: 50, limite: 100, atteint: true, tranche: 100, part: 42, arret: { t: 1, etat: 'arrete', raison: '', rendu: false } };
const CAS = {
  alerte: { alerte: 50, limite: 100, atteint: false, tranche: 100, part: 42, arret: null }, arrete: ARRETE, repart: ARRETE,
  rate: { ...ARRETE, arret: { ...ARRETE.arret, etat: 'rate', raison: "l'arrêt n'est pas <confirmé>" } }, demande: { ...ARRETE, arret: { ...ARRETE.arret, etat: 'demande' } },
  rendu: { ...ARRETE, arret: { ...ARRETE.arret, rendu: true } }, repos: { ...ARRETE, arret: null }, sansprix: { sans_prix: true }, rien: undefined, refus: ARRETE, points: ARRETE
};
const ajuste = (cle, nom, valeur, source, plus) => ({ cle, nom, minimum: 0, maximum: 10000, unite: '$', eteint: true, propose: 100, valeur, source, retour: null, ...plus });
// `ouinon` : un réglage qui se dit par oui ou non, que la liste ne porte pas encore.
let ajustes = parcours === 'ouinon' ? [ajuste('seuils.essai', 'À l\'essai', true, 'page', { unite: '', eteint: false, propose: 0, retour: { valeur: false, source: 'defaut' } })] : [ajuste('seuils.alerte', 'Alerte', 50, 'defaut'), ajuste('seuils.arret', 'Arrêt', 0, 'defaut')];

const donnees = () => {
  const d = projet.comptes(), a = d.branches[0];
  a.tache.jetons.cout = 104.2;
  d.branches[2].pr.brouillon = true; // prête, elle « t'attend » aussi (page_validation.cjs) : ici, ne compter que les seuils
  if (['alerte', 'repos'].includes(parcours)) a.tache.rejointe = 43; // pas de « Poser » qui attendrait aussi une décision
  a.tache.seuil = CAS[parcours];
  a.tache.conversation.detail = parcours === 'demande' ? 'autorisation' : null;
  if (parcours === 'points') { d.branches[1].tache.seuil = ARRETE; d.branches[1].tache.conversation.etat = 'attend'; }
  if (parcours === 'repart' || parcours === 'rate') a.tache.conversation.etat = 'travaille';
  return d;
};
const repondre = (url, opts) => {
  const corps = opts && opts.body ? JSON.parse(opts.body) : null, route = url.split('/').at(-1);
  if (corps) envois.push([route, corps]);
  if (route === 'donnees') return rendre(donnees());
  if (route === 'seuils') return parcours === 'muet' ? rendre({}, 500) : rendre({ ajustes, recentes: parcours === 'neuf' ? null : { jours: 30, combien: 24, mediane: 8.12, max: 74.3 } });
  if (route === 'usage') return rendre({ jour: '2026-01-12', releve: 1768200000, jours: {} });
  if (route === 'continuer') return parcours === 'refus' ? rendre({ erreur: 'un brouillon occupe déjà la saisie' }, 409) : rendre({ etat: 'envoye' });
  if (route === 'ajuster') {
    const v = corps.valeurs;
    if (v['seuils.arret'] && v['seuils.arret'] < v['seuils.alerte']) return rendre({ erreur: '« Arrêt » (20 $) ne peut pas être sous « Alerte » (50 $)' }, 400);
    ajustes = ajustes.map((a) => (!(a.cle in v) || v[a.cle] === a.valeur ? a : v[a.cle] === null || (a.retour && a.retour.valeur === v[a.cle]) ? { ...a, valeur: a.retour.valeur, source: 'defaut', retour: null } : { ...a, valeur: v[a.cle], source: 'page', retour: a.retour || { valeur: a.valeur, source: a.source } }));
    return rendre({ ajustes });
  }
  if (url.includes('/conversation/')) return rendre(projet.echanges());
  return rendre({});
};

finir(async () => {
  const { window, $, clic, ecrire } = await ouvrir(page, repondre), { document } = window;
  const dit = (el) => (el ? el.textContent.replace(/[\s\u00a0\u202f]+/g, ' ').trim() : null), tous = (s, el = document) => [...el.querySelectorAll(s)];
  if (['reglage', 'neuf', 'muet', 'ouinon'].includes(parcours)) {
    await clic('#conso');
    await souffle(20);
    if (parcours === 'ouinon') {
      const choix = $('.ajuste select'), vu = [tous('option', choix).map(dit), choix.value, dit($('[data-regler="ajuste-rendre"]'))];
      ecrire('.ajuste select', '0', 'change');
      await clic('[data-regler="ajuste-garder"]');
      return [...vu, envois.at(-1)];
    }
    const champs = () => tous('.ajuste').map((x) => [dit(x.querySelector('label')), x.querySelector('input').value, dit(x.querySelector('small')), tous('button', x).map(dit)]);
    const erreur = () => ($('#sheet-err').hidden ? null : dit($('#sheet-err span')));
    const vu = { champs: champs(), notes: tous('#seuils .note').map(dit), graphes: !!$('#usage') };
    if (parcours !== 'reglage') return vu;
    const arret = '[id="ajuste-seuils.arret"]', alerte = '[id="ajuste-seuils.alerte"]';
    await clic('[data-regler="ajuste-proposer"]');
    vu.propose = [$(arret).value, envois.length];
    ecrire(arret, '20');
    await clic('[data-regler="ajuste-garder"]');
    vu.sous = [erreur(), $(arret).value]; // refusé par le service : ce qui est tapé reste
    ecrire(arret, 'cent');
    await clic('[data-regler="ajuste-garder"]');
    vu.mot = [erreur(), envois.length];
    ecrire(alerte, ' 60 $');
    ecrire(arret, '1 200');
    await clic('[data-regler="ajuste-garder"]');
    vu.garde = [envois.at(-1), champs(), erreur(), dit($('#toast'))];
    await clic('[data-regler="ajuste-rendre"][data-cle="seuils.alerte"]');
    vu.rendu = [envois.at(-1), champs()[0], dit($('#toast'))];
    ecrire(arret, '');
    await clic('[data-regler="ajuste-garder"]');
    vu.eteint = [envois.at(-1), champs()[1]];
    return vu;
  }
  if (parcours === 'points') { // « Corriger » écrit à l'agent sans passer par la saisie
    await clic(`.card[data-branch="tache/${B}"] [data-onglet="points"]`);
    return { pied: [dit($('#sheet-foot .accord p')), dit($('#sheet-foot [data-corriger]'))], bouton: tous(`.card[data-branch="tache/${B}"] .actions .btn`).map(dit) };
  }
  const carte = () => $(`.card[data-branch="tache/${A}"]`);
  const vu = { chips: tous('.chips > *', carte()).map(dit).filter((x) => /Alerte|Arrêté|Seuil|autorisation|Attend/.test(x)), carte: tous('.ask', carte()).map(dit), boutons: tous('.actions .btn', carte()).map((x) => [dit(x), x.classList.contains('sec')]),
    attend: dit($('#encours .attend')), contour: carte().classList.contains('attend') };
  await clic(`[data-branch="tache/${A}"]`);
  await clic('#sheet-tabs [data-onglet="details"]');
  await souffle(10);
  vu.fiche = tous('#sheet-body .bloc').filter((x) => /Seuils/.test(dit(x))).map(dit);
  vu.note = tous('#sheet-body .note').map(dit).filter((x) => /Seuils/.test(x));
  await clic('#sheet-tabs [data-onglet="conversation"]');
  await souffle(20);
  vu.saisie = tous('#c-haut .accord').map(dit);
  if (parcours === 'arrete' || parcours === 'refus') {
    await clic('#c-haut [data-continuer]');
    vu.envoi = envois.find((x) => x[0] === 'continuer');
    vu.apres = [tous('.ask', carte()).map(dit), $('#sheet-err').hidden ? null : dit($('#sheet-err span')), dit($('#toast'))];
  }
  return vu;
});
