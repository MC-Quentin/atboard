// « Tester », dans l'app (docs/tester.md) : ce que la sonde du Lab charge dans l'onglet que le propriétaire vient d'ouvrir, et dans aucun autre.
//
// Il dit qui agit et de quoi l'arrêter, demande un travail au service, le fait, le rend. Un travail est « aller » (charger une page), « jouer » (des gestes, sous
// mesure) ou « voir ». La liste des gestes est dans gestes.js, celle des lectures dans regards.js ; rien de ce qui arrive ici n'est jamais exécuté.
import {brancher as gestes} from './gestes.js';
import {brancher as images} from './image.js';
import {brancher as mesures} from './mesures.js';
import {carte, lire} from './regards.js';
import {conditions} from '/__vue/lab/appareil.js';

const ICI = '/__vue/tester/', CLE = 'atboard-tester', EN_ROUTE = 'atboard-tester-route'; // le jeton ; le travail qu'une page laisse à la suivante
const ANNONCE = 2000, BATTRE = 8000, REPRISE = 2000, CACHE = 60_000; // ms : le bandeau avant le premier geste ; un signe de vie ; entre deux essais ; l'onglet en arrière-plan
const CALME = 1000, PATIENCE = 15_000, SUITE = 400; // ms sans rien de neuf pour dire une page chargée, au plus ; après le dernier geste
const TEXTE = 4000, TOUCHER = 60, OCTETS = 900_000;

class Arret extends Error {}

export async function brancher(o, jeton) {
  const {fenetre: f, heure, image, plusTard, demander} = o, {document, sessionStorage, location} = f;
  const saisis = []; // en mémoire, et nulle part ailleurs : de quoi ne pas le redire
  const masquer = t => saisis.reduce((x, s) => x.replaceAll(s, '•••'), String(t));
  let onglet = '', fini = '', montre = 0, pose = null, regarde = 0;

  const pause = ms => new Promise(r => { plusTard(r, ms); });
  const retenu = cle => { try { return JSON.parse(sessionStorage.getItem(cle)); } catch { return null; } };
  const retenir = (cle, x) => { if (x === null) sessionStorage.removeItem(cle); else sessionStorage.setItem(cle, JSON.stringify(x)); };

  async function poster(quoi, corps = {}, reste = {}) {
    const r = await demander(ICI + quoi, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({jeton, onglet, ...corps}), credentials: 'same-origin', ...reste});
    const dit = await r.json().catch(() => ({}));
    if (r.status === 409) { finir(dit.erreur ?? 'le test est fini'); throw new Arret(); }
    if (!r.ok) throw new Error(`service : ${r.status}`);
    return dit;
  }

  // ── Le bandeau ──────────────────────────────────────────────────────────────────────────────

  // Dans une ombre fermée, au-dessus de tout : les styles de l'app ne l'atteignent pas, et aucun geste de l'agent ne le touche.
  const hote = document.createElement('atboard-tester'), ombre = hote.attachShadow({mode: 'closed'}), texte = document.createElement('span'), bouton = document.createElement('button');
  hote.style.cssText = 'all:initial;position:fixed;z-index:2147483647;left:max(8px,env(safe-area-inset-left));bottom:max(8px,env(safe-area-inset-bottom));max-width:min(430px,calc(100vw - 16px))';
  const boite = document.createElement('div');
  boite.setAttribute('role', 'status');
  boite.style.cssText = 'display:flex;gap:10px;align-items:center;padding:6px 6px 6px 12px;border-radius:12px;background:#1d2530;color:#fff;font:13px/1.35 system-ui,sans-serif;box-shadow:0 4px 18px #0006';
  bouton.style.cssText = 'font:600 14px system-ui,sans-serif;min-height:44px;padding:0 14px;border:0;border-radius:9px;background:#fff;color:#1d2530;cursor:pointer;flex:none';
  bouton.type = 'button';
  bouton.textContent = 'Arrêter';
  bouton.addEventListener('click', e => { if (fini) hote.remove(); else if (e.isTrusted !== false) poster('arreter').then(() => finir('arrêté')).catch(() => finir('arrêté')); });
  boite.append(texte, bouton);
  ombre.append(boite);
  const dire = t => { if (!fini) texte.textContent = t; };

  function finir(raison) {
    if (fini) return;
    dire(`Test fini : ${raison}. L'agent n'agit plus ici.`);
    fini = raison;
    retenir(CLE, null);
    retenir(EN_ROUTE, null);
    veille?.release?.().catch?.(() => {});
    bouton.textContent = 'Fermer';
  }
  let veille = null; // un téléphone qui s'éteint arrête tout
  const eveiller = async () => { if (!fini) veille = await f.navigator.wakeLock?.request('screen').catch(() => null); };

  const suivi = {hote: () => hote, masquer, pose: () => { pose = heure(); }, arret: () => { if (fini) throw new Arret(); }};
  const faire = gestes(o, suivi), mesure = mesures(o), photo = images(o, suivi);

  // ── Un travail ──────────────────────────────────────────────────────────────────────────────

  async function visible() {
    for (const fin = heure() + CACHE; document.visibilityState !== 'visible'; await pause(300)) {
      suivi.arret();
      if (heure() > fin) throw new Error('l\'onglet est en arrière-plan : un navigateur n\'y dessine plus. Le propriétaire doit le remettre à l\'écran');
    }
    await pause(Math.max(0, ANNONCE - (heure() - montre)));
    suivi.arret();
  }

  async function calme() { // chargée, et plus rien de neuf depuis une seconde
    let n = -1, depuis = heure();
    for (const fin = heure() + PATIENCE; heure() < fin; await pause(200)) {
      suivi.arret();
      const vus = f.performance.getEntriesByType('resource').length + document.getElementsByTagName('*').length;
      if (vus !== n || document.readyState !== 'complete') { n = vus; depuis = heure(); } else if (heure() - depuis >= CALME) return true;
    }
    return false;
  }

  async function regarder(n, avecImage) {
    const vu = lire(TEXTE, TOUCHER);
    for (const x of vu.a_toucher) x.nom = masquer(x.nom);
    const dit = {...vu, titre: masquer(vu.titre), texte: masquer(vu.texte), carte: await carte().catch(() => null), image: null, erreurs: mesure.erreurs(regarde, masquer)};
    regarde = heure();
    if (!avecImage) return dit;
    try {
      const prise = await photo.prendre();
      dit.image = prise.dit;
      if (prise.octets) await poster('image', {n, octets: prise.octets});
    } catch (e) {
      suivi.arret();
      dit.image = {fait: false, raison: `l'image n'a pas pu se prendre (${String(e.message).slice(0, 120)})`};
    }
    return dit;
  }

  async function jouer(t) {
    const faits = [], m = await mesure.ouvrir();
    try {
      for (const [k, g] of t.suite.entries()) {
        suivi.arret();
        if (g.texte) saisis.push(g.texte);
        dire(`${k + 1} / ${t.suite.length} : ${g.sorte}`);
        const fait = {n: k, etat: 'fait', raison: '', t0: heure(), t1: 0, reponse: undefined};
        faits.push(fait);
        retenir(EN_ROUTE, {n: t.n, sorte: 'jouer', faits: k});
        pose = null;
        try {
          await faire(g);
          const de = pose;
          await Promise.race([new Promise(r => { image(r); }), pause(1000)]); // ce qu'il a fait attendre est à lui, pas au suivant
          if (de !== null && (g.sorte === 'toucher' || g.sorte === 'touche')) fait.reponse = heure() - de;
        } catch (e) {
          if (e instanceof Arret) throw e;
          Object.assign(fait, {etat: 'manque', raison: masquer(e.message)});
        }
        fait.t1 = heure();
        if (fait.etat === 'manque') break; // la suite comptait sur lui
      }
      await pause(SUITE);
      suivi.arret();
    } catch (e) { mesure.abandonner(m); throw e; }
    const dit = await mesure.fermer(m, faits, masquer);
    retenir(EN_ROUTE, null); // si la page s'en va maintenant, ce qui suit est perdu, pas rejoué
    return dit;
  }

  async function travailler(t) {
    const bat = t.sorte === 'aller' ? null : f.setInterval(() => { poster('battre').catch(() => {}); }, BATTRE); // en changeant de version, il se dédirait
    const dit = {n: t.n, erreur: '', coupe: null, mesure: null, chargement: null, vu: null};
    try {
      await visible();
      if (t.sorte === 'aller') return await aller(t);
      if (t.sorte === 'arrivee') { dit.calme = await calme(); dit.chargement = await mesure.chargement(masquer); }
      if (t.sorte === 'coupe') { await calme(); dit.coupe = t.faits; }
      if (t.sorte === 'jouer') dit.mesure = await jouer(t);
      if (t.voir) dit.vu = await regarder(t.n, t.image);
    } catch (e) {
      if (fini) return undefined;
      dit.erreur = masquer(e.message);
    } finally { f.clearInterval(bat); }
    dit.conditions = conditions(f);
    if (JSON.stringify(dit).length > OCTETS && dit.mesure) dit.mesure.profil = null;
    await poster('rendu', dit).catch(e => { if (!fini) return poster('rendu', {n: t.n, erreur: `le service a refusé ce rendu (${e.message})`, conditions: dit.conditions}); return undefined; });
    dire(`${qui} : en attente`);
    return undefined;
  }

  // Charge cette page de l'app, sur l'une des deux versions de l'accord ; celle qui arrive rend le travail.
  async function aller(t) {
    const la = new URL(t.page ?? location.pathname + location.search, location.origin);
    if (la.origin !== location.origin || /^\/__/.test(la.pathname)) throw new Error('cette page n\'est pas à l\'app');
    if (t.cote) await poster('version', {cote: t.cote});
    retenir(EN_ROUTE, {n: t.n, sorte: 'aller', voir: t.voir, image: t.image});
    if (la.pathname === location.pathname && la.search === location.search) { f.history.replaceState(null, '', la); location.reload(); } else location.replace(la.href);
    await pause(30_000); // la page s'en va
    retenir(EN_ROUTE, null);
    throw new Error('la page ne s\'est pas rechargée');
  }

  // ── La boucle ───────────────────────────────────────────────────────────────────────────────

  let qui = 'Test';
  async function commencer() {
    onglet = [...f.crypto.getRandomValues(new Uint8Array(8))].map(x => x.toString(16).padStart(2, '0')).join('');
    const dit = await insister(() => poster('arriver')), laisse = retenu(EN_ROUTE);
    retenir(EN_ROUTE, null);
    if (!hote.isConnected) document.documentElement.append(hote);
    qui = `${dit.tache ? `L'agent de « ${dit.tache} »` : 'L\'agent'} agit avec ta session, version ${dit.version}, jusqu'à ${new Date(dit.jusqu * 1000).toLocaleTimeString('fr', {hour: '2-digit', minute: '2-digit'})}`;
    dire(qui);
    montre = heure();
    eveiller();
    if (dit.en_cours !== null) { // la page d'avant n'a pas rendu ce travail : elle est partie pour lui, ou pendant lui
      const sien = laisse?.n === dit.en_cours ? laisse : null;
      await travailler(sien?.sorte === 'aller' ? {n: dit.en_cours, sorte: 'arrivee', voir: sien.voir, image: sien.image} : {n: dit.en_cours, sorte: 'coupe', faits: sien?.faits ?? 0, voir: true, image: false});
    }
    while (!fini) {
      const {travail} = await insister(() => poster('suite'));
      if (travail) await travailler(travail);
    }
  }
  async function insister(fait) { // le service peut redémarrer ; le test, lui, dure
    for (;;) {
      try { return await fait(); } catch (e) { if (e instanceof Arret || fini) throw new Arret(); await pause(REPRISE); }
    }
  }
  const partir = () => commencer().catch(e => { if (!(e instanceof Arret)) finir(`le pilote s'est arrêté (${e.message})`); });

  f.addEventListener('pagehide', () => { if (!fini && onglet) poster('partie', {}, {keepalive: true}).catch(() => {}); });
  f.addEventListener('pageshow', e => { if (e.persisted && !fini) location.reload(); }); // revenue de la mémoire du navigateur, avec ce qu'elle faisait
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') eveiller(); });
  return partir();
}
