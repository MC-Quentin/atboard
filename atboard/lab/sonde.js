// La sonde du Lab (docs/lab.md) : ce que l'app charge en développement, et la porte de tout le reste.
//
//   <script src="/__vue/lab/sonde.js" defer></script>      en développement seulement, avant les scripts de l'app
//
// Au repos, c'est tout ce qui est chargé, et elle ne fait que deux choses : demander au service si une mesure attend, quand la page s'ouvre ou
// redevient visible, et se tenir entre l'app et requestAnimationFrame, sans rien y compter. Aucun minuteur, aucun observateur. Le reste ne se
// charge que s'il sert : mesure.js (une mesure demandée, un appareil prêt), direct.js (se servir de l'app), profileur.js et fil.js (où part le temps).
// Elle ne lit ni texte, ni champ, ni adresse entière : ce qu'elle rend, ce sont des nombres, et le service les refait un par un.
(() => {
  'use strict';
  if (globalThis.atboardLab || window !== window.top) return;

  const ICI = '/__vue/lab/', CLE = 'atboard-lab', CLE_DIRECT = 'atboard-lab-direct';
  const AJOUTEES_MAX = 20, VALEURS_MAX = 5000, MARQUES_MAX = 600_000, POSTES_MAX = 200, ATTENTES_MAX = 500; // trois cases par début ou fin ; postes de mémoire ; attentes ouvertes
  // Pris avant que l'app ne les remplace.
  const heure = () => performance.now(), demander = fetch.bind(window), image = requestAnimationFrame.bind(window), plusTard = setTimeout.bind(window);
  const connues = globalThis.PerformanceObserver?.supportedEntryTypes ?? [];
  const joues = new Map(), memoires = new Map(), attentes = new Set(); // les scénarios que joue l'app ; les postes de mémoire qu'elle déclare ; ce qu'elle attend
  let passage = null; // celui en cours : tout ce qui se compte y va
  let lieu = ''; // l'écran où l'app dit être

  // ── Ce que l'app voit ─────────────────────────────────────────────────────────────────────────

  requestAnimationFrame = f => image(passage ? t => {
    if (passage && t !== passage.derniere) { passage.derniere = t; passage.images++; passage.veille?.entrer(); }
    return f(t);
  } : f);

  // Hors d'un profil, nommer ne coûte qu'une question. Pendant, une heure s'écrit ; l'arbre se fait après le passage.
  const plein = () => { passage.perdues++; passage.coupe ??= heure(); };
  const debut = (nom, famille = '') => { const m = passage?.marques; if (m) m.length < MARQUES_MAX ? m.push(nom, famille, heure()) : plein(); };
  const fin = (nom = null) => { const m = passage?.marques; if (m) m.length < MARQUES_MAX ? m.push(null, nom, heure()) : plein(); };
  const intervalles = ({piste = 'fil', noms, familles = [], origine = 0, lot}) => {
    if (!passage?.lots) return;
    if ((passage.recus += lot.length) > MARQUES_MAX) { passage.perdues++; return; }
    passage.lots.push({piste: String(piste), noms: [...noms], familles: [...familles], origine, lot: Float64Array.from(lot), quand: heure()});
  };
  const rien = () => {};

  globalThis.atboardLab = Object.freeze({
    get profil() { return !!passage?.marques; },
    debut, fin, intervalles,
    suivre(nom, f, famille = '') { debut(nom, famille); try { return f(); } finally { fin(nom); } },
    // Ce qu'on attend n'occupe pas le fil : sa piste est à part. Encore ouverte quand le passage finit, elle compte jusque-là (profileur.js).
    attente(nom, famille = '') {
      if (!passage?.lots || attentes.size >= ATTENTES_MAX) return rien;
      const x = {nom: String(nom), famille, debut: heure()};
      attentes.add(x);
      return () => { if (!attentes.delete(x) || !passage?.lots) return; const d = Math.max(x.debut, passage.depuis); intervalles({piste: 'attente', noms: [x.nom], familles: [famille], lot: [0, d, heure() - d]}); };
    },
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
    ecran(nom) { lieu = String(nom).slice(0, 80); passage?.dire?.('ecran', lieu); },
    geste(nom) { passage?.dire?.('geste', String(nom).slice(0, 80)); },
  });

  // ── Parler au service, et charger ce qu'il faut ───────────────────────────────────────────────

  class Fin extends Error {} // la mesure s'arrête : son message est la raison (lab/missions.py), vide si le service le sait déjà

  async function poster(quoi, corps, reste = {}) {
    const r = await demander(ICI + quoi, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: typeof corps === 'string' ? corps : JSON.stringify(corps), credentials: 'same-origin', ...reste});
    if (r.status === 409) throw new Fin('');
    if (!r.ok) throw new Error(`service : ${r.status}`);
    return r.json();
  }

  const vierge = () => ({marques: [], lots: [], recus: 0, perdues: 0, ajoutees: new Map(), images: 0, derniere: -1, cout: 0, depuis: heure(), attentes});
  function noter(n) { // ce que coûte de noter, sur cet appareil : un passage pour rire
    const avant = passage;
    passage = {marques: []};
    try { while (n--) debut('x', ''); } finally { passage = avant; }
  }
  const outils = {fenetre: window, ICI, CLE, cle: CLE_DIRECT, Fin, poster, demander, heure, image, plusTard, connues, joues, memoires, noter, vierge, lieu: () => lieu, ici: () => passage, poser: p => { passage = p; }};
  let suite = null; // mesure.js, une fois chargé : c'est lui qui demande, à partir de là
  const charger = () => suite ??= import(`${ICI}mesure.js`).then(x => x.brancher(outils)).catch(e => { suite = null; throw e; });

  let demande = false;
  async function chercher() {
    if (suite) return (await suite).chercher();
    if (demande || document.visibilityState !== 'visible') return undefined;
    demande = true;
    try {
      const r = await demander(`${ICI}mission?suite=1&profil=1&session=1&page=${encodeURIComponent(location.pathname)}`, {credentials: 'same-origin', cache: 'no-store'});
      const dit = r.ok ? await r.json() : {};
      if (dit.mission || dit.pret) (await charger()).recevoir(dit);
    } catch { /* le service ne répond pas : l'app n'a pas à le savoir */ } finally { demande = false; }
    return undefined;
  }

  // ── Au chargement : la page d'avant a pu laisser une mesure en cours ──────────────────────────

  const lire = cle => { try { return JSON.parse(sessionStorage.getItem(cle)); } catch { return null; } };
  const direct = lire(CLE_DIRECT), garde = lire(CLE);
  if (direct || garde) {
    performance.setResourceTimingBufferSize?.(2000); // 250 d'ordinaire : une app en développement en demande bien plus
    passage = vierge(); // ce que l'app nomme en se chargeant se note déjà
    charger().then(x => x.reprendre(direct, garde)).catch(() => { passage = null; });
  } else chercher();
  const demandez = () => { chercher().catch(() => {}); };
  document.addEventListener('visibilitychange', demandez);
  addEventListener('focus', demandez);
})();
