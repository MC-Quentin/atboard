// « + Tâche » : préparer, joindre, envoyer, suivre le départ, échouer, recharger ; les brouillons (page_faux.cjs). `garde` : ce
// qu'un parcours précédent a laissé, { local : ce navigateur, serveur : les brouillons du service }.
const path = require('path'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), [parcours, garde] = process.argv.slice(3);
const CONSIGNE = "Analyse ce journal d'erreurs.", JOINT = 'journal.log.gz', PROCHE = "L'export CSV de la liste oublie les filtres en cours sur mon téléphone.", lancees = [], rangees = [], ecrites = [];
const avant = JSON.parse(garde || '{}'), serveur = avant.serveur || {}; // { id: brouillon }, sous la règle de conversations/brouillons.py
let coupe = false, lent = false; // le réseau
const noms = (l) => l.map((nom) => ({ nom, origine: JOINT, taille: 3 << 20 }));
let suivante = 1 + Math.max(0, ...Object.values(serveur).map((x) => x.version)); // aucune version ne sert deux fois
const garderIci = ({ id, version, fichiers, ...x }) => {
  const ici = serveur[id], partie = x.cle && (avant.parties || []).concat(arrivees).includes(x.cle);
  if (partie) return rendre({ partie: 'analyse', titre: 'Analyse ce journal', t: Date.now() / 1000 });
  if (ici && ici.version !== version && ici.texte !== x.texte) return rendre({ erreur: 'modifié ailleurs', brouillon: ici }, 409);
  serveur[id] = { ...x, id, version: suivante++, maj: Date.now() / 1000, fichiers: noms(fichiers) };
  return rendre({ id, version: serveur[id].version, maj: serveur[id].maj });
};
const arrivees = []; // les clés des envois que le service a reçus, même si sa réponse s'est perdue
let tache = () => rendre({ etat: 'lancee', tache: 'analyse', titre: 'Analyse ce journal', t: Date.now() / 1000 }, 202), conversation = () => rendre({ erreur: 'aucune conversation' }, 404), joindre = () => rendre({ nom: `${String(rangees.length).padStart(16, '0')}.gz` });
const repondre = (url, opts) => {
  if (coupe) return Promise.reject(new Error('réseau'));
  if (url.endsWith('/brouillons')) return rendre({ brouillons: Object.values(serveur) });
  if (url.endsWith('/brouillon')) { const r = garderIci(JSON.parse(opts.body)); return lent ? souffle(200).then(() => r) : r; }
  if (url.endsWith('/brouillon-retirer')) {
    const { id, version } = JSON.parse(opts.body), ici = serveur[id];
    if (ici && ici.version !== version) return rendre({ erreur: 'modifié ailleurs', brouillon: ici }, 409);
    delete serveur[id];
    return rendre({ etat: 'retire' });
  }
  if (url.endsWith('/tache')) { lancees.push(JSON.parse(opts.body)); return tache(); }
  if (url.endsWith('/ecrire')) { ecrites.push(JSON.parse(opts.body)); return rendre({ etat: 'reprise', t: 1 }, 202); }
  if (url.includes('/joindre/')) { rangees.push([url.split('/joindre/')[1], decodeURIComponent(opts.headers['X-atboard-Nom'])]); return joindre(); }
  return url.includes('/conversation/') ? conversation() : null;
};
if (garde && parcours === 'recharger') conversation = () => rendre({ etat: 'echec', erreur: 'coupée', worktree: false, messages: [] });
const demarre = (etape) => rendre({ etat: 'demarre', etape, t: Date.now() / 1000, tache: 'analyse', messages: [] });

finir(async () => {
  const { window, donnees, $, clic, ecrire, module } = await ouvrir(page, repondre, { donnees: projet.donnees(), garde: avant.local || {} });
  const { loadConv } = await module('conversation'), { closeSheet, openBranch, refreshFiche } = await module('fiche'), relire = async () => { await loadConv(); await souffle(); };
  const texte = (s) => ($(s) ? $(s).textContent.replace(/\s+/g, ' ').trim() : null), stocke = () => ({ local: { ...window.localStorage }, serveur });
  const deposer = async (...noms) => { // des fichiers lâchés sur la fiche
    const e = new window.Event('drop', { bubbles: true, cancelable: true });
    e.dataTransfer = { types: ['Files'], files: noms.map((name) => ({ name, type: '', size: 3 << 20 })) };
    $('.sheet').dispatchEvent(e);
    await souffle();
  };
  const vu = () => ({ titre: $('#t-titre') ? $('#t-titre').value : texte('#sheet-title'), onglets: texte('#sheet-tabs'), compte: texte('#sheet-head .kicker'), corps: texte('#sheet-body'), saisie: $('#c-msg') && $('#c-msg').value,
    envoyer: $('#c-send') && !$('#c-send').disabled, jointes: [...window.document.querySelectorAll('.jointes .fichier b')].map((x) => x.textContent), reglage: $('#c-modele') && [$('#c-modele').value, $('#c-effort').value],
    liste: [...window.document.querySelectorAll('.brouillon button:first-child')].map((x) => [x.children[0].textContent, x.children[1].textContent.replace(/^[^·]*· /, '')]), sujet: texte('.sujet'), toast: texte('#toast'),
    departs: [...window.document.querySelectorAll('[data-depart][aria-pressed="true"]')].map((x) => x.textContent), erreur: $('#sheet-err').hidden ? '' : texte('#sheet-err span'), ouverte: $('#sheet-root').classList.contains('open') || !$('#sheet-root').hidden });
  const preparer = async () => { await clic('#new-task'); ecrire('#c-msg', CONSIGNE); await deposer(JOINT); };
  const etapes = {};
  await ({
    lancer: async () => {
      await clic('#new-task');
      etapes.vide = vu();
      ecrire('[data-choix="effort"]', 'low', 'change');
      await clic('[data-account="second"]');
      ecrire('[data-choix="modele"]', 'sonnet', 'change');
      ecrire('#c-msg', CONSIGNE);
      await deposer(JOINT);
      etapes.pret = vu();
      let repondu;
      const vraie = tache();
      tache = () => new Promise((ok) => { repondu = () => ok(vraie); });
      conversation = () => demarre('worktree');
      await clic('#c-send');
      etapes.parti = vu();
      repondu();
      await souffle();
      conversation = () => demarre('dependances');
      await relire();
      etapes.demarre = vu();
      donnees.branches.push({ nom: 'tache/analyse', type: 'active', tete: 'abcdef012345', date: Date.now() / 1000, avance: 0, retard: 0, pr: null, tache: { nom: 'analyse', titre: "Journal d'erreurs lu", compte: 'second', session: true, conversation: { joignable: true, etat: 'travaille' } } });
      conversation = () => rendre({ etat: 'travaille', tache: 'analyse', joignable: true, compte: 'second', actions_en_cours: 2, messages: [
        { id: 'a', qui: 'moi', t: Date.now() / 1000, texte: CONSIGNE, actions: 0, fichiers: [{ nom: '0000000000000001.gz', origine: JOINT, taille: '3,0 Mo' }] }, { id: 'b', qui: 'agent', t: Date.now() / 1000, texte: 'Je regarde.', actions: 0 }] });
      const { poserD } = await module('etat');
      poserD(donnees);
      await relire();
      refreshFiche();
      etapes.repond = { ...vu(), lien: $('.bulle .piece').getAttribute('href'), telecharge: $('.bulle .piece').getAttribute('download') };
      closeSheet();
      await clic('#new-task');
      etapes.suivante = vu();
    },
    reste: async () => { // ce que montrent les deux boutons, relevé par relevé
      const frais = Date.now() / 1000, { teteNeuve } = await module('taches'), { provisoires } = await module('branches');
      donnees.agents.quotas = {};
      (await module('etat')).poserD(donnees);
      await clic('#new-task');
      for (const [nom, q] of Object.entries({ semaine: { semaine: 78, fenetre: 12 }, cinq_heures: { semaine: 78, fenetre: 91.6 }, orange: { semaine: 80 }, rouge: { fenetre: 95 }, epuise: { semaine: 103, fenetre: 100 },
        neuf: { semaine: 0, fenetre: 0 }, vieux: { semaine: 40, releve: frais - 7300 }, sans_limite: {}, inconnu: null })) {
        donnees.agents.quotas.principal = q && { releve: frais, ...q };
        teteNeuve(provisoires[(await module('fiche')).F.nom]);
        const x = $('[data-account="principal"] small');
        etapes[nom] = x && [x.textContent, x.className.trim()];
      }
    },
    refusee: async () => {
      await preparer();
      ecrire('#t-titre', 'Journal');
      tache = () => rendre({ erreur: 'refusé par la machine' }, 400);
      await clic('#c-send');
      etapes.refus = vu();
      tache = () => { throw new Error('réseau'); };
      globalThis.fetch = ((vrai) => (url, opts) => { try { return vrai(url, opts); } catch (e) { return Promise.reject(e); } })(globalThis.fetch);
      await clic('#c-send');
      await clic('#c-send');
      etapes.sans_reseau = vu();
      ecrire('#c-msg', `${CONSIGNE} Vite.`);
      await clic('#c-send');
    },
    manquee: async () => { // le lancement échoue après coup, avant son worktree
      await preparer();
      conversation = () => demarre('worktree');
      await clic('#c-send');
      conversation = () => rendre({ etat: 'echec', erreur: 'la session s\'est arrêtée', worktree: false, messages: [] });
      await relire();
      etapes.echec = vu();
    },
    version: async () => { // lancé pendant qu'un enregistrement attend sa réponse : c'est cette version-là qui part
      await clic('#new-task');
      lent = true;
      ecrire('#c-msg', CONSIGNE);
      await souffle(1250);
      await clic('#c-send');
      etapes.attend = lancees.length;
      await souffle(250);
    },
    muette: async () => { // un journal, mais pas un message : le départ n'est pas fini
      await preparer();
      conversation = () => demarre('session');
      await clic('#c-send');
      conversation = () => rendre({ etat: 'travaille', tache: 'analyse', joignable: true, messages: [] });
      await relire();
      etapes.muette = vu();
      conversation = () => rendre({ etat: 'echec', erreur: 'session fermée', worktree: true, messages: [] });
      await relire();
      etapes.echec = vu();
    },
    retouche_apres: async () => { // confié à une tâche, puis retouché dans la liste, avant l'envoi de la première version
      await clic('#new-task');
      ecrire('#c-msg', PROCHE);
      await souffle(1700);
      conversation = () => rendre({ etat: 'attend', tache: projet.A, joignable: true, messages: [] });
      await clic('[data-confier]');
      await clic('#new-task');
      await clic('[data-brouillon]');
      ecrire('#c-msg', `${PROCHE} Ni sur la tablette.`);
      openBranch(`tache/${projet.A}`, 'conversation');
      await clic('#c-send');
      await souffle(1300);
      etapes.reste = Object.values(serveur).map((x) => x.texte);
    },
    renvoi: async () => { // la réponse du lancement s'est perdue ; renvoyé d'une page rechargée, ou d'un autre appareil
      await clic('#new-task');
      if (garde) await clic('[data-brouillon]'); else { ecrire('#c-msg', CONSIGNE); tache = () => Promise.reject(new Error('réseau')); }
      await clic('#c-send');
      await souffle(20);
    },
    rouvrir_arretee: async () => { // la page rechargée après un départ arrêté
      openBranch('tache/analyse', 'conversation');
      await souffle();
      etapes.rouverte = vu();
      conversation = () => rendre({ etat: 'travaille', tache: 'analyse', joignable: true, messages: [{ id: 'a', qui: 'moi', t: 1, texte: CONSIGNE, actions: 0 }] });
      await clic('#c-send');
      await souffle(20);
    },
    arretee: async () => { // son worktree existe : la suite s'écrit dans cette tâche
      await preparer();
      conversation = () => demarre('dependances');
      await clic('#c-send');
      ecrire('#c-msg', 'Et aussi la mémoire.'); // déjà la suite
      conversation = () => rendre({ etat: 'echec', erreur: 'session fermée', worktree: true, messages: [] });
      await relire();
      etapes.echec = vu();
      etapes.garde = structuredClone(stocke());
      conversation = () => demarre('session'); // renvoyée : le départ recommence
      await clic('#c-send');
      await souffle(20);
      etapes.recommence = vu();
      if (parcours === 'arretee_deux_fois') {
        conversation = () => rendre({ etat: 'echec', erreur: 'refermée', worktree: true, messages: [] });
        await relire();
        etapes.encore = vu();
        etapes.garde = structuredClone(stocke());
      } else {
        conversation = () => rendre({ etat: 'travaille', tache: 'analyse', joignable: true, messages: [{ id: 'a', qui: 'moi', t: 1, texte: ecrites[0].message, actions: 0 }] });
        await relire();
      }
    },
    perdue: async () => { // le lancement est arrivé, sa réponse non : la page le découvre en regardant son brouillon
      await clic('#new-task');
      ecrire('#c-msg', CONSIGNE);
      tache = () => { arrivees.push(lancees[0].cle); return Promise.reject(new Error('réseau')); };
      conversation = () => demarre('session');
      await clic('#c-send');
      await souffle(40);
      etapes.suivie = vu();
    },
    annuler_perdue: async () => { // … ou après l'avoir supprimé puis rétabli
      await clic('#new-task');
      ecrire('#c-msg', CONSIGNE);
      tache = () => Promise.reject(new Error('réseau'));
      await clic('#c-send');
      await clic('#new-task');
      await clic('[data-jeter]');
      await clic('[data-act="annuler-brouillon"]');
      await clic('[data-brouillon]');
      tache = () => rendre({ etat: 'lancee', tache: 'analyse', titre: 'Analyse ce journal', t: 1 }, 202);
      await clic('#c-send');
    },
    fermee: async () => { // la fiche se ferme pendant le départ, qui échoue ; un autre texte est déjà commencé
      await preparer();
      conversation = () => demarre('worktree');
      await clic('#c-send');
      closeSheet();
      await clic('#new-task');
      ecrire('#c-msg', 'Autre chose.');
      await souffle(80); // la fiche monte : avant, une erreur se dit en bas de l'écran
      conversation = () => rendre({ etat: 'echec', erreur: 'coupée', worktree: false, messages: [] });
      window.document.dispatchEvent(new window.Event('visibilitychange')); // le téléphone rallumé
      await souffle(20);
      etapes.echec = vu();
    },
    brouillon: async () => { // sans garde : préparer, fermer, attendre ; avec : un autre appareil, ou le même rechargé
      if (!garde) {
        await preparer();
        ecrire('#t-titre', 'Journal');
        await clic('[data-account="second"]');
        ecrire('[data-choix="effort"]', 'max', 'change');
        closeSheet();
      }
      await clic('#new-task');
      etapes.neuf = vu();
      await clic('[data-brouillon]');
      etapes.repris = vu();
      if (!garde) await souffle(1300); // le temps qu'il s'enregistre
    },
    hors_ligne: async () => {
      if (garde) return souffle(30);
      await clic('#new-task');
      coupe = true;
      ecrire('#c-msg', CONSIGNE);
      await souffle(1300);
    },
    deux_appareils: async () => {
      await clic('#new-task');
      await clic('[data-brouillon]');
      Object.assign(Object.values(serveur)[0], { version: 90, texte: "Écrit sur l'ordinateur." });
      ecrire('#c-msg', 'Écrit sur le téléphone.');
      await souffle(1300);
      etapes.conflit = vu();
      await souffle(1300);
      etapes.textes = Object.values(serveur).map((x) => x.texte).sort();
    },
    supprimer: async () => {
      await clic('#new-task');
      await clic('[data-jeter]');
      etapes.supprime = { ...vu(), reste: Object.keys(serveur).length };
      await clic('[data-act="annuler-brouillon"]');
      await souffle(1300);
      etapes.annule = { ...vu(), reste: Object.values(serveur).map((x) => [x.texte, x.titre, x.compte, x.fichiers.length]) };
    },
    confier: async () => { // le même sujet qu'une tâche en cours : le texte et son fichier passent dans sa conversation
      await clic('#new-task');
      await deposer(JOINT);
      ecrire('#c-msg', PROCHE);
      await souffle(1700);
      etapes.proche = { ...vu(), reste: Object.keys(serveur).length };
      conversation = () => rendre({ etat: 'attend', tache: projet.A, joignable: true, messages: [] });
      await clic('[data-confier]');
      etapes.confie = { ...vu(), reste: Object.keys(serveur).length };
      await clic('#c-send');
      await souffle(20);
      etapes.envoye = { reste: Object.keys(serveur).length };
    },
    ecarter: async () => {
      await clic('#new-task');
      ecrire('#c-msg', PROCHE);
      await souffle(450);
      etapes.proche = vu();
      await clic('[data-ecarter]');
      etapes.ecarte = vu();
    },
    departs: async () => {
      await clic('#new-task');
      await clic('[data-depart="0"]');
      etapes.seul = { ...vu(), curseur: $('#c-msg').selectionStart };
      await clic('#c-send');
      etapes.vide = vu();
      ecrire('#c-msg', `Corrige le tri${$('#c-msg').value}`);
      await clic('[data-depart="1"]');
      etapes.autre = vu();
      await clic('[data-depart="1"]');
      etapes.retire = vu();
      await clic('[data-depart="2"]');
      ecrire('#c-msg', `${$('#c-msg').value}\nEt l'export.`); // écrit après la phrase : elle repasse à la fin
      await clic('#c-send');
    },
    recharger: async () => { // la page se recharge pendant le départ
      if (!garde) { conversation = () => demarre('worktree'); await preparer(); await clic('#c-send'); } else {
        etapes.toast = texte('#toast');
        await clic('#new-task');
        await clic('[data-brouillon]');
        etapes.rouvert = vu();
      }
    },
    refus_fichiers: async () => {
      await clic('#new-task');
      await souffle(80); // la fiche monte : avant, une erreur se dit en bas de l'écran
      joindre = () => rendre({ erreur: 'image, PDF, texte seulement' }, 400);
      await deposer('film.mov');
      etapes.refuse = vu();
      joindre = () => rendre({ nom: `${String(rangees.length).padStart(16, '0')}.gz` });
      await deposer('a.gz', 'b.gz', 'c.gz', 'd.gz', 'e.gz');
      etapes.cinq = vu();
      await clic('[data-retire]');
      etapes.retire = vu();
      ecrire('#c-msg', 'court');
      await clic('#c-send');
      etapes.court = vu();
    }
  })[parcours === 'arretee_deux_fois' ? 'arretee' : parcours]();
  return { etapes, lancees, rangees, ecrites, stocke: stocke() };
});
