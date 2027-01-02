// La sonde du Lab (docs/lab.md) : ce que l'app charge en développement, et la porte de tout le reste.
//
//   <script src="/__vue/lab/sonde.js" defer></script>      en développement seulement, avant les scripts de l'app
//
// Au repos, c'est tout ce qui est chargé, et elle ne fait que deux choses : demander au service si une mesure attend, quand la page s'ouvre ou
// redevient visible, et se tenir entre l'app et requestAnimationFrame, sans rien y compter. Aucun minuteur, aucun observateur. Le reste ne se
// charge que s'il sert : mesure.js (une mesure demandée, un appareil prêt), profileur.js (où part le temps).
//
// Pendant que Chrome enregistre un profil, ce que l'app nomme s'y écrit en marqueurs (docs/profileur.md). Une page ne sait pas qu'on l'enregistre : le
// navigateur piloté le lui dit ; à la main, c'est `atboardLab.marquer()` dans la console.
// Hors de « Tester » (docs/tester.md), elle ne lit ni texte, ni champ, ni adresse entière : elle rend des nombres, que le service refait un par un.
(() => {
  'use strict';
  if (globalThis.atboardLab || window !== window.top) return;

  const ICI = '/__vue/lab/', CLE = 'atboard-lab', MARQUER = 'atboard-lab-marquer';
  const AJOUTEES_MAX = 20, VALEURS_MAX = 5000, MARQUES_MAX = 600_000, POSTES_MAX = 200, MARQUEURS_MAX = 100_000; // trois cases par début ou fin ; postes de mémoire ; par profil
  // Pris avant que l'app ne les remplace.
  const heure = () => performance.now(), demander = fetch.bind(window), image = requestAnimationFrame.bind(window), plusTard = setTimeout.bind(window);
  const connues = globalThis.PerformanceObserver?.supportedEntryTypes ?? [];
  const joues = new Map(), memoires = new Map(); // les scénarios que joue l'app ; les postes de mémoire qu'elle déclare
  let passage = null; // celui en cours : tout ce qui se compte y va
  let marqueurs = null; // pendant un profil de Chrome : ce qui est ouvert, et combien sont partis

  // ── Ce que l'app voit ─────────────────────────────────────────────────────────────────────────

  requestAnimationFrame = f => image(passage || outils.apres ? t => {
    if (passage && t !== passage.derniere) { passage.derniere = t; passage.images++; }
    try { return f(t); } finally { outils.apres?.(); } // l'image vient d'être dessinée : c'est là qu'elle se lit
  } : f);

  // Hors d'un profil, nommer ne coûte qu'une question. Pendant, une heure s'écrit ; l'arbre se fait après le passage.
  const plein = () => { passage.perdues++; passage.coupe ??= heure(); };
  const debut = (nom, famille = '') => { const m = passage?.marques; if (m) m.length < MARQUES_MAX ? m.push(nom, famille, heure()) : plein(); else if (marqueurs) marqueurs.pile.push([nom, heure()]); };
  const fin = (nom = null) => { const m = passage?.marques; if (m) m.length < MARQUES_MAX ? m.push(null, nom, heure()) : plein(); else if (marqueurs) clore(nom); };
  // Dans la trace, et nulle part ailleurs : la page n'en garde rien.
  const marquer = (nom, de, a = heure()) => {
    if (marqueurs.faits++ >= MARQUEURS_MAX) { if (marqueurs.faits > MARQUEURS_MAX + 1) return; nom = 'Lab : trop de noms, la suite manque'; }
    try { performance.measure(nom, {start: de, end: a}); performance.clearMeasures(nom); } catch { /* un nom qui n'en est pas un */ }
  };
  const clore = nom => { // celui-ci, ou le dernier ouvert ; ceux qu'il portait finissent avec lui
    const {pile} = marqueurs, k = nom === null ? pile.length - 1 : pile.findLastIndex(x => x[0] === nom);
    if (k >= 0) for (const [n, de] of pile.splice(k).reverse()) marquer(String(n), de);
  };
  const dater = ({piste = 'fil', noms, origine = 0, lot}) => { // une autre horloge que celle d'un fil (la carte graphique) n'a pas de place dans la trace
    if (piste === 'fil' || piste.startsWith('worker:')) for (let k = 0; k + 2 < lot.length; k += 3) {
      const de = lot[k + 1] + (origine ? origine - performance.timeOrigin : 0);
      if (lot[k + 1] >= 0 && lot[k + 2] >= 0) marquer(piste === 'fil' ? noms[lot[k]] : `${piste.slice(7)} : ${noms[lot[k]]}`, de, de + lot[k + 2]);
    }
  };
  const intervalles = ({piste = 'fil', noms, familles = [], origine = 0, lot}) => {
    if (!passage?.lots) { if (marqueurs) dater({piste, noms, origine, lot}); return; }
    if ((passage.recus += lot.length) > MARQUES_MAX) { passage.perdues++; return; }
    passage.lots.push({piste: String(piste), noms: [...noms], familles: [...familles], origine, lot: Float64Array.from(lot), quand: heure()});
  };
  function ecouter(oui = lire(MARQUER) === 1) {
    if (oui === !!marqueurs) return;
    const canal = marqueurs?.canal ?? new BroadcastChannel(CLE); // les workers de l'app (ouvrier.js) font de même
    canal.onmessage = ({data}) => { if (data?.bonjour) canal.postMessage({marquer: true}); };
    canal.postMessage({marquer: oui});
    if (!oui) canal.close();
    marqueurs = oui ? {pile: [], faits: 0, canal} : null;
  }
  const lire = cle => { try { return JSON.parse(sessionStorage.getItem(cle)); } catch { return null; } };

  globalThis.atboardLab = Object.freeze({
    get profil() { return !!passage?.marques; },
    debut, fin, intervalles,
    suivre(nom, f, famille = '') { debut(nom, famille); try { return f(); } finally { fin(nom); } },
    memoire(nom, octets, famille = '') {
      if (octets === null) memoires.delete(nom);
      else if (memoires.has(nom) || memoires.size < POSTES_MAX) memoires.set(String(nom), {octets, famille});
    },
    mesure(nom, valeur, {unite = '', sens = ''} = {}) {
      if (!passage || !Number.isFinite(valeur)) return;
      const deja = passage.ajoutees.get(nom);
      if (deja) { if (deja.valeurs.length < VALEURS_MAX) deja.valeurs.push(valeur); }
      else if (passage.ajoutees.size < AJOUTEES_MAX) passage.ajoutees.set(String(nom).slice(0, 60), {unite, sens, valeurs: [valeur]});
    },
    scenario(nom, jouer) { joues.set(nom, jouer); },
    ecran(nom) { if (marqueurs) marquer(`Écran : ${nom}`, heure()); },
    geste(nom) { if (marqueurs) marquer(`Geste : ${nom}`, heure()); },
    marquer(oui = true) { ecouter(!!oui); return oui ? 'Ce que l\'app nomme s\'écrit dans la trace, jusqu\'au prochain chargement.' : ''; },
  });

  // ── Parler au service, et charger ce qu'il faut ───────────────────────────────────────────────

  class Fin extends Error {} // la mesure s'arrête : son message est la raison (lab/missions.py), vide si le service le sait déjà

  async function poster(quoi, corps, reste = {}) {
    const r = await demander(ICI + quoi, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: typeof corps === 'string' ? corps : JSON.stringify(corps), credentials: 'same-origin', ...reste});
    if (r.status === 409) throw new Fin('');
    if (!r.ok) throw new Error(`service : ${r.status}`);
    return r.json();
  }

  const vierge = () => ({marques: [], lots: [], recus: 0, perdues: 0, ajoutees: new Map(), images: 0, derniere: -1, cout: 0, depuis: heure()});
  function noter(n) { // ce que coûte de noter, sur cet appareil : un passage pour rire
    const avant = passage;
    passage = {marques: []};
    try { while (n--) debut('x', ''); } finally { passage = avant; }
  }
  const outils = {fenetre: window, ICI, CLE, Fin, poster, demander, heure, image, plusTard, connues, joues, memoires, noter, vierge, ici: () => passage, poser: p => { passage = p; }};
  let suite = null; // mesure.js, une fois chargé : c'est lui qui demande, à partir de là
  const charger = () => suite ??= import(`${ICI}mesure.js`).then(x => x.brancher(outils)).catch(e => { suite = null; throw e; });

  let demande = false;
  async function chercher() {
    if (suite) return (await suite).chercher();
    if (demande || document.visibilityState !== 'visible') return undefined;
    demande = true;
    try {
      const r = await demander(`${ICI}mission?suite=1&profil=1&page=${encodeURIComponent(location.pathname)}`, {credentials: 'same-origin', cache: 'no-store'});
      const dit = r.ok ? await r.json() : {};
      if (dit.mission || dit.pret) (await charger()).recevoir(dit);
    } catch { /* le service ne répond pas : l'app n'a pas à le savoir */ } finally { demande = false; }
    return undefined;
  }

  // ── Au chargement : la page d'avant a pu laisser une mesure en cours ──────────────────────────

  // « Tester » (docs/tester.md) : cet onglet-ci, ouvert par un toucher du propriétaire, a un jeton. Il quitte l'adresse avant les scripts de l'app.
  const TESTER = 'atboard-tester', donne = /^#atboard-tester=([\w-]{32,80})$/.exec(location.hash)?.[1];
  if (donne) { sessionStorage.setItem(TESTER, JSON.stringify(donne)); history.replaceState(history.state, '', location.pathname + location.search); }
  const jeton = !window.opener && lire(TESTER), garde = lire(CLE);
  if (jeton) {
    outils.apres = () => {};
    outils.erreurs = [];
    for (const type of ['error', 'unhandledrejection']) addEventListener(type, e => { if (outils.erreurs.length < 200) outils.erreurs.push([heure(), e]); }, true);
    import('/__vue/tester/pilote.js').then(x => x.brancher(outils, jeton)).catch(() => {});
  } else if (garde) {
    performance.setResourceTimingBufferSize?.(2000); // 250 d'ordinaire : une app en développement en demande bien plus
    passage = vierge(); // ce que l'app nomme en se chargeant se note déjà
    charger().then(x => x.reprendre(garde)).catch(() => { passage = null; });
  } else chercher();
  ecouter();
  document.addEventListener(MARQUER, () => ecouter());
  const demandez = () => { if (!jeton) chercher().catch(() => {}); };
  document.addEventListener('visibilitychange', demandez);
  addEventListener('focus', demandez);
})();
