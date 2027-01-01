// La sonde du Lab (docs/lab.md) : elle mesure la page où elle est, dans le navigateur du propriétaire, quand il l'accepte.
//
//   <script src="/__vue/lab/sonde.js" defer></script>      en développement seulement, avant les scripts de l'app
//
// Hors d'une mesure, elle ne fait que deux choses : demander au service si une mesure attend, quand la page s'ouvre ou redevient
// visible, et se tenir entre l'app et requestAnimationFrame, sans rien y compter. Sur un appareil que son propriétaire a dit prêt à
// mesurer (depuis la page d'Atboard, jamais d'ici), elle redemande toutes les cinq secondes et commence seule. Elle ne lit ni texte, ni
// champ, ni adresse entière : ce qu'elle rend, ce sont des nombres, et le service refait son relevé clé par clé (lab/recevoir.py).
//
// Une session en direct, où l'on se sert de l'app pendant qu'elle enregistre, est dans direct.js : elle ne se charge qu'alors.
(() => {
  'use strict';
  if (globalThis.atboardLab || window !== window.top) return;

  const ICI = '/__vue/lab/', CLE = 'atboard-lab', CLE_DIRECT = 'atboard-lab-direct';
  const REFAITS_MAX = 3, IMAGE_LONGUE = 50, FENETRE_CLS = 5000, SILENCE_CLS = 1000, AJOUTEES_MAX = 20, VALEURS_MAX = 5000;
  const MARQUES_MAX = 600_000, POSTES_MAX = 200; // pendant un profil : trois cases par début ou fin ; les postes de mémoire que l'app déclare
  const RYTHME = 5000, REBOURS = 5, JOUEUR = 10_000; // entre deux demandes d'un appareil prêt ; avant de commencer seul ; ce qu'on laisse à l'app pour donner son scénario
  // Pris avant que l'app ne les remplace.
  const heure = () => performance.now(), demander = fetch.bind(window), image = requestAnimationFrame.bind(window), plusTard = setTimeout.bind(window);
  const connues = globalThis.PerformanceObserver?.supportedEntryTypes ?? [];
  const joues = new Map(); // les scénarios que joue l'app
  let passage = null; // celui en cours : tout ce qui se compte y va
  let mesure = null; // la mesure en cours : son jeton, ses passages finis
  const memoires = new Map(); // les postes de mémoire que l'app déclare
  let lieu = ''; // l'écran où l'app dit être
  let profileur = null; // profileur.js, chargé au premier profil : sans lui, la sonde ne sait que noter des heures

  // ── Ce que l'app voit ─────────────────────────────────────────────────────────────────────────

  requestAnimationFrame = f => image(passage ? t => {
    if (passage && t !== passage.derniere) { passage.derniere = t; passage.images++; }
    return f(t);
  } : f);

  // Hors d'un profil, nommer ne coûte qu'une question. Pendant, une heure s'écrit ; l'arbre se fait après le passage.
  const plein = () => { passage.perdues++; passage.coupe ??= heure(); };
  const debut = (nom, famille = '') => { const m = passage?.marques; if (m) m.length < MARQUES_MAX ? m.push(nom, famille, heure()) : plein(); };
  const fin = (nom = null) => { const m = passage?.marques; if (m) m.length < MARQUES_MAX ? m.push(null, nom, heure()) : plein(); };

  globalThis.atboardLab = Object.freeze({
    get profil() { return !!passage?.marques; },
    debut, fin,
    suivre(nom, f, famille = '') { debut(nom, famille); try { return f(); } finally { fin(nom); } },
    intervalles({piste = 'fil', noms, familles = [], origine = 0, lot}) {
      if (!passage?.lots) return;
      if ((passage.recus += lot.length) > MARQUES_MAX) { passage.perdues++; return; }
      passage.lots.push({piste: String(piste), noms: [...noms], familles: [...familles], origine, lot: Float64Array.from(lot), quand: heure()});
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

  // ── Parler au service ─────────────────────────────────────────────────────────────────────────

  class Fin extends Error {} // la mesure s'arrête : son message est la raison (lab/missions.py), vide si le service le sait déjà
  class Refaire extends Error {} // ce passage ne vaut rien : son message dit pourquoi

  async function poster(quoi, corps, reste = {}) {
    const r = await demander(ICI + quoi, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(corps), credentials: 'same-origin', ...reste});
    if (r.status === 409) throw new Fin('');
    if (!r.ok) throw new Error(`service : ${r.status}`);
    return r.json();
  }

  let demande = false, propose = '', finie = false, tour = 0; // finie : une mesure vient de finir ici
  async function chercher() {
    if (demande || mesure || document.visibilityState !== 'visible') return;
    demande = true;
    clearTimeout(tour);
    let pret = null;
    try {
      const r = await demander(`${ICI}mission?suite=1&profil=1&session=1&page=${encodeURIComponent(location.pathname)}`, {credentials: 'same-origin', cache: 'no-store'});
      const dit = r.ok ? await r.json() : {};
      if (mesure) return;
      pret = dit.pret ?? null;
      if (dit.mission) { if (dit.mission.id !== propose) (pret && !dit.mission.session ? rebours : proposer)(dit.mission); }
      else suite(pret, dit.ailleurs);
    } catch { /* le service ne répond pas : l'app n'a pas à le savoir */ } finally {
      demande = false;
      if (pret && !mesure) tour = plusTard(chercher, RYTHME);
      eveiller(!!pret);
    }
  }

  // Rien à mesurer ici : une autre version attend, ou l'appareil prêt patiente. Changer de version se fait dans la page d'Atboard, qui seule
  // en a le droit : l'app ne fait qu'y mener.
  let attente = ''; // ce que dit le bandeau d'un appareil prêt
  let depart = null; // le compte à rebours en cours : tout ce qui change ce qui est proposé l'annule
  async function patienter() {
    const moi = depart = {};
    await new Promise(f => { plusTard(f, REBOURS * 1000); });
    return depart === moi && !mesure;
  }

  function suite(pret, ailleurs) {
    if (pret && ailleurs) return partir(ailleurs);
    depart = null;
    const jusqu = pret ? new Date(pret * 1000).toLocaleTimeString('fr', {hour: '2-digit', minute: '2-digit'}) : '';
    if (pret && attente !== jusqu) {
      bandeau.dire(`Lab : prêt à mesurer jusqu'à ${jusqu}`, 'Laisse l\'app à l\'écran : la prochaine demande commence seule.', ['Arrêter', plusPret]);
      attente = jusqu;
    } else if (!pret && ailleurs && finie) {
      bandeau.dire('Lab : mesure rendue', 'Une autre version attend sa mesure.', ['Plus tard', () => bandeau.fermer()], ['La suivante', () => location.assign(ailleurs.replace(/=suite$/, '')), true]);
    } else if (!pret && (propose || attente)) bandeau.fermer(); // arrêtée depuis la page, ou prise par un autre appareil
    propose = '';
    if (!pret) attente = '';
    finie = false;
  }

  async function partir(ailleurs) {
    if (propose === ailleurs) return;
    propose = ailleurs;
    attente = '';
    if (!finie) { // quelqu'un se sert peut-être de l'app
      bandeau.dire('Lab : une autre version attend sa mesure', `Elle s'ouvre dans ${REBOURS} s.`, ['Arrêter', plusPret]);
      if (!(await patienter())) return;
    }
    location.assign(ailleurs);
  }

  function plusPret() {
    propose = attente = '';
    depart = null;
    bandeau.fermer();
    poster('fini', {}).catch(() => {}).finally(chercher);
  }

  // Un appareil prêt garde son écran allumé : éteint, il ne mesurerait plus.
  let veille = null;
  async function eveiller(oui) {
    if (!oui) { veille?.release().catch(() => {}); veille = null; }
    else if (!veille || veille.released) veille = await navigator.wakeLock?.request('screen').catch(() => null);
  }

  // ── Le bandeau ────────────────────────────────────────────────────────────────────────────────

  // Dans une ombre fermée : les styles de l'app ne l'atteignent pas, les siens non plus. Rien n'y bouge pendant un passage.
  const bandeau = {
    hote: null, depuis: Infinity,
    dire(titre, detail, ...boutons) {
      this.fermer();
      const faire = (type, style, texte = '') => Object.assign(document.createElement(type), {textContent: texte, style});
      const hote = faire('div', 'all:initial;position:fixed;z-index:2147483647;left:0;right:0;bottom:0;pointer-events:none');
      const boite = faire('div', 'box-sizing:border-box;max-width:460px;margin:0 auto calc(12px + env(safe-area-inset-bottom));padding:12px 14px;width:calc(100% - 24px);border-radius:12px;background:#17191d;color:#f3f4f6;'
        + 'border:1px solid #3a3f47;font:15px/1.4 system-ui,sans-serif;pointer-events:auto');
      boite.setAttribute('role', 'region');
      boite.setAttribute('aria-label', 'Lab');
      boite.setAttribute('aria-live', 'polite');
      boite.append(faire('div', 'font-weight:600', titre), faire('div', 'color:#c3c8d0;margin-top:2px', detail));
      const rang = faire('div', 'display:flex;gap:8px;margin-top:10px');
      for (const [texte, geste, premier] of boutons) {
        const b = faire('button', `flex:1;min-height:44px;border-radius:8px;border:1px solid ${premier ? '#f3f4f6' : '#4a505a'};background:${premier ? '#f3f4f6' : 'transparent'};color:${premier ? '#17191d' : '#f3f4f6'};font:600 15px system-ui,sans-serif;cursor:pointer`, texte);
        b.type = 'button';
        b.addEventListener('click', geste);
        rang.append(b);
      }
      if (boutons.length) boite.append(rang);
      hote.attachShadow({mode: 'closed'}).append(boite);
      document.documentElement.append(hote);
      this.hote = hote;
      this.depuis = heure();
    },
    fermer() { this.hote?.remove(); this.hote = null; },
  };

  const minuscule = titre => titre.charAt(0).toLowerCase() + titre.slice(1);
  const nommer = m => m.session ? `Lab : ${m.pour ?? m.cible}, sers-toi de l'app` : `Lab : ${m.pour ?? m.cible}, ${m.suite ? 'suite rapide' : minuscule(m.titre)}`;
  function detailler(m) {
    if (m.session) return `${m.session.consignes.length ? `${m.session.consignes.length} étape${m.session.consignes.length > 1 ? 's' : ''} à suivre` : 'Comme d\'habitude'} : il enregistre ce que chaque geste coûte, jamais un texte.`;
    if (!m.suite) return `${m.consigne} ${m.protocole.passages} × ${m.protocole.duree} s.`.trim();
    return `${m.etapes.map((e, k) => k ? minuscule(e.titre) : e.titre).join(', ')} : ${Math.max(1, Math.round(m.secondes / 60))} min environ. Ne touche plus à l'écran.`;
  }

  function proposer(mission) {
    propose = mission.id;
    attente = '';
    depart = null;
    if (mission.session?.accord) return commencer(mission); // ouverte d'un toucher depuis la page d'Atboard : c'était dire oui
    bandeau.dire(nommer(mission), detailler(mission),
      ['Refuser', () => { propose = ''; bandeau.fermer(); poster('renoncer', {id: mission.id, raison: 'refus'}).catch(() => {}).finally(chercher); }], ['Commencer', () => commencer(mission), true]);
  }

  // Sur un appareil prêt : elle commence seule, après le temps de dire non. Un scénario qu'il faut jouer à la main attend quelqu'un.
  async function rebours(mission) {
    propose = mission.id;
    attente = '';
    bandeau.dire(nommer(mission), `Commence dans ${REBOURS} s. ${detailler(mission)}`, ['Arrêter', plusPret]);
    if (!(await patienter())) return;
    if (!mission.suite && !mission.sans_gestes && !mission.recharge && !joues.has(mission.scenario)) proposer(mission);
    else if (document.visibilityState === 'visible') commencer(mission);
    else propose = '';
  }

  const etape = () => mesure.mission.etapes[mesure.rang];
  function enCours() {
    const {titre, consigne, protocole} = etape(), n = mesure.mission.etapes.length;
    bandeau.dire(n > 1 ? `Lab : ${minuscule(titre)}, ${mesure.rang + 1} sur ${n}` : 'Lab : mesure en cours', `${n > 1 ? 'Ne touche pas à l\'écran.' : consigne} Passage ${Math.min(mesure.passages.length + 1, protocole.passages)} sur ${protocole.passages}.`.trim(),
      ['Arrêter', () => arreter('arret')]);
  }

  // ── Compter ───────────────────────────────────────────────────────────────────────────────────

  const mediane = l => { const r = [...l].sort((a, b) => a - b), m = r.length >> 1; return r.length % 2 ? r[m] : (r[m - 1] + r[m]) / 2; };
  const TYPES = [['script', /\.(m?js|jsx|tsx?|vue|svelte|wasm)$/i], ['style', /\.(css|s[ac]ss|less)$/i], ['police', /\.(woff2?|ttf|otf)$/i],
    ['image', /\.(png|jpe?g|gif|webp|avif|svg|ico)$/i], ['donnees', /\.json$/i]];
  const DEMANDEURS = {script: 'script', img: 'image', image: 'image', fetch: 'donnees', xmlhttprequest: 'donnees'};

  function typer(entree, adresse) {
    if (entree.entryType === 'navigation') return 'autre';
    return TYPES.find(([, motif]) => motif.test(adresse.pathname))?.[0] ?? DEMANDEURS[entree.initiatorType] ?? 'autre';
  }

  // Tout ce que la sonde fait pendant un passage passe par ici : son temps s'ajoute à son coût.
  const compte = f => (...args) => { const t = heure(); try { return f(...args); } finally { if (passage) passage.cout += heure() - t; } };

  // Ouvre un passage. `depuis` : l'heure d'où il compte (0 : le début de la navigation, pour un chargement).
  function ouvrir({sansGestes, chargement}) {
    const profil = mesure?.mission.profil;
    const p = passage = {depuis: chargement ? 0 : heure(), images: 0, derniere: -1, intervalles: [], cout: 0, ajoutees: new Map(), entrees: {}, gestes: 0, pression: [], fermetures: [], gache: ''};
    const suivre = (type, options = {}) => {
      if (!connues.includes(type)) return;
      const liste = p.entrees[type] = [], o = new PerformanceObserver(compte(l => { liste.push(...l.getEntries()); }));
      try { o.observe({type, buffered: chargement, ...options}); } catch { delete p.entrees[type]; return; }
      p.fermetures.push(() => { liste.push(...o.takeRecords()); o.disconnect(); });
    };
    if (profil) { Object.assign(p, {marques: [], lots: [], recus: 0, perdues: 0}); suivre('measure'); }
    else {
      suivre('longtask'); suivre('layout-shift'); suivre('resource');
      if (chargement) suivre('largest-contentful-paint');
      else suivre('event', {durationThreshold: 16});
    }
    if (!sansGestes && !profil) {
      let avant = null;
      const tour = compte(t => {
        if (passage !== p) return;
        if (avant !== null) p.intervalles.push(t - avant);
        avant = t;
        image(tour);
      });
      image(tour);
    }
    const geste = e => { if (e.isTrusted && e.target !== bandeau.hote) { p.gestes++; if (sansGestes) p.gache ||= 'geste'; } };
    const cachee = () => { if (document.visibilityState !== 'visible') p.gache ||= 'arriere_plan'; };
    cachee();
    for (const type of ['pointerdown', 'keydown', 'wheel']) addEventListener(type, geste, {capture: true, passive: true});
    document.addEventListener('visibilitychange', cachee);
    p.fermetures.push(() => {
      for (const type of ['pointerdown', 'keydown', 'wheel']) removeEventListener(type, geste, {capture: true});
      document.removeEventListener('visibilitychange', cachee);
    });
    if (globalThis.PressureObserver?.knownSources?.includes('cpu')) {
      const o = new PressureObserver(l => { p.pression.push(...l.map(r => [heure(), r.state])); });
      Promise.resolve(o.observe('cpu', {sampleInterval: 1000})).catch(() => {});
      p.fermetures.push(() => o.disconnect());
    }
    return p;
  }

  function reactivite(p, absents) {
    if (!p.entrees.event || !('interactionId' in (globalThis.PerformanceEventTiming?.prototype ?? {}))) return null;
    const pires = new Map();
    for (const e of p.entrees.event) if (e.interactionId && e.startTime >= p.depuis) pires.set(e.interactionId, Math.max(e.duration, pires.get(e.interactionId) ?? 0));
    if (!pires.size) { absents.inp = p.gestes ? 'rapide' : 'aucun_geste'; return null; }
    const rang = [...pires.values()].sort((a, b) => b - a);
    return rang[Math.min(rang.length - 1, Math.floor(rang.length / 50))]; // le pire, moins un geste sur cinquante
  }

  // Le CLS : la pire salve de décalages, d'une seconde de silence à la suivante, sur cinq secondes au plus.
  function decalages(p) {
    if (!p.entrees['layout-shift']) return null;
    let pire = 0, salve = 0, debut = 0, dernier = -Infinity;
    for (const e of p.entrees['layout-shift']) {
      if (e.hadRecentInput || e.startTime < p.depuis) continue;
      if (e.startTime - dernier >= SILENCE_CLS || e.startTime - debut >= FENETRE_CLS) { salve = 0; debut = e.startTime; }
      dernier = e.startTime;
      pire = Math.max(pire, salve += e.value);
    }
    return pire;
  }

  function reseau(p, m) {
    let muettes = 0;
    if (!p.entrees.resource) return muettes;
    const vues = [...p.entrees.resource, ...(p.depuis ? [] : performance.getEntriesByType('navigation'))];
    const parType = {script: 0, style: 0, image: 0, police: 0, donnees: 0, autre: 0};
    let requetes = 0, tailles = true;
    for (const e of vues) {
      let adresse;
      try { adresse = new URL(e.name, location.href); } catch { continue; }
      if (e.startTime < p.depuis || adresse.pathname.startsWith(ICI) || !adresse.protocol.startsWith('http')) continue;
      requetes++;
      if (!('transferSize' in e)) tailles = false;
      else if (!e.transferSize && !e.encodedBodySize && adresse.origin !== location.origin) muettes++;
      parType[typer(e, adresse)] += e.transferSize || 0;
    }
    m.requetes = requetes;
    if (tailles) {
      for (const [type, octets] of Object.entries(parType)) m[`octets_${type}`] = octets / 1000;
      m.octets = Object.values(parType).reduce((a, b) => a + b, 0) / 1000;
    }
    return muettes;
  }

  function affichage(p, m, absents) {
    const [navigation] = performance.getEntriesByType('navigation');
    if (navigation?.responseStart > 0) m.ttfb = navigation.responseStart;
    m.fcp = performance.getEntriesByName('first-contentful-paint')[0]?.startTime;
    // Le bandeau est arrivé après : ce qu'il a pu ajouter n'est pas à l'app.
    const grands = p.entrees['largest-contentful-paint']?.filter(e => e.startTime < bandeau.depuis || e.element);
    if (grands) { m.lcp = grands.at(-1)?.startTime; if (!grands.length) absents.lcp = 'rien'; }
  }

  // Ferme le passage et rend ce qu'il a donné. Une mesure que le navigateur ne donne pas n'y est pas : c'est le service qui le dit.
  function fermer(p, chargement) {
    const debut = heure(), duree = debut - p.depuis;
    for (const f of p.fermetures) f();
    p.fin = debut;
    passage = null;
    if (p.gache) throw new Refaire(p.gache);
    const m = {images_app: p.images * 1000 / duree}, absents = {}, minute = 60_000 / duree;
    if (p.intervalles.length > 1) {
      const rang = [...p.intervalles].sort((a, b) => a - b), total = rang.reduce((a, b) => a + b, 0);
      m.cadence = rang.length * 1000 / total;
      m.image_p95 = rang[Math.floor(rang.length * 0.95)];
      m.images_longues = rang.filter(x => x > IMAGE_LONGUE).length * minute;
    }
    if (p.entrees.longtask) {
      const longues = p.entrees.longtask.filter(e => e.startTime + e.duration > p.depuis);
      m.fil_bloque = Math.min(100, longues.reduce((a, e) => a + e.duration, 0) * 100 / duree);
      m.taches_longues = longues.length * minute;
    }
    if (chargement) affichage(p, m, absents);
    else m.inp = reactivite(p, absents);
    m.cls = decalages(p);
    const muettes = reseau(p, m);
    m.animations = document.getAnimations?.().filter(a => a.playState === 'running').length;
    m.memoire_js = performance.memory ? performance.memory.usedJSHeapSize / (1 << 20) : null;
    m.elements = document.getElementsByTagName('*').length - (bandeau.hote ? 1 : 0);
    if (p.pression.length) {
      const [premier] = p.pression[0];
      const haute = p.pression.reduce((a, [t, etat], k) => a + (etat === 'serious' || etat === 'critical' ? (p.pression[k + 1]?.[0] ?? debut) - t : 0), 0);
      m.pression = debut > premier ? 100 * haute / (debut - premier) : null;
    } else if (globalThis.PressureObserver) absents.pression = 'rien';
    const ajoutees = {};
    for (const [nom, {unite, sens, valeurs}] of p.ajoutees) ajoutees[nom] = {unite, sens, valeur: mediane(valeurs)};
    return {mesures: m, absents, muettes, ajoutees, cout: 100 * (p.cout + heure() - debut) / duree};
  }

  async function charger() {
    try { profileur ??= await import(`${ICI}profileur.js`); } catch { throw new Fin('profileur'); }
  }
  // Le même passage, ou l'arbre de ce qui s'y est nommé.
  async function clore(p, chargement) {
    if (!p.marques) return fermer(p, chargement);
    try { fermer(p, chargement); } catch (e) { profileur.abandonner(p); throw e; }
    return profileur.fermer(p, {memoires, noter, passages: etape().protocole.passages});
  }
  function noter(n) { // ce que coûte de noter, sur cet appareil : un passage pour rire
    const avant = passage;
    passage = {marques: []};
    try { while (n--) debut('x', ''); } finally { passage = avant; }
  }

  // ── Mener la mesure ───────────────────────────────────────────────────────────────────────────

  // Attend ce temps, ou la fin de la mesure, ou un passage déjà gâché : inutile de le finir.
  async function attendre(ms, p) {
    const fin = heure() + ms;
    while (heure() < fin) {
      if (mesure?.arret.signal.aborted) throw new Fin(mesure.arret.signal.reason);
      if (p?.gache) return;
      await new Promise(f => { plusTard(f, Math.min(250, fin - heure())); });
    }
  }

  const visible = () => document.visibilityState === 'visible' ? null
    : new Promise(f => { document.addEventListener('visibilitychange', function vu() { if (document.visibilityState === 'visible') { document.removeEventListener('visibilitychange', vu); f(); } }); });

  // Joue le scénario de l'app, si elle en a donné un, le temps de `pendant`.
  async function jouer(secondes, pendant) {
    const f = joues.get(etape().scenario);
    if (!f) return pendant();
    const fini = new AbortController();
    let rate = null;
    const joue = Promise.resolve().then(() => f({secondes, signal: fini.signal})).catch(e => { if (!fini.signal.aborted) rate = e; });
    try { return await pendant(); } finally {
      fini.abort();
      await Promise.race([joue, new Promise(r => { plusTard(r, 2000); })]);
      if (rate) { console.error(rate); throw new Fin('scenario'); }
    }
  }

  function arreter(raison) { mesure?.arret.abort(raison); }
  const echap = e => { if (e.key === 'Escape' && e.isTrusted) arreter('arret'); };
  const partie = () => { if (mesure && !mesure.recharge) poster('renoncer', {jeton: mesure.jeton, raison: 'partie'}, {keepalive: true}).catch(() => {}); };

  function garder() {
    const {mission, rang, jeton, rendue, passages, refaits, chauffee, limite} = mesure;
    sessionStorage.setItem(CLE, JSON.stringify({mission, rang, jeton, rendue, passages, refaits, chauffee, limite}));
  }

  function reprendre() {
    let garde = null;
    try { garde = JSON.parse(sessionStorage.getItem(CLE)); sessionStorage.removeItem(CLE); } catch { /* pas de mémoire : rien à reprendre */ }
    return garde?.mission.etapes && Date.now() < garde.limite ? garde : null;
  }

  // Une étape de plus : son jeton, et rien de celle d'avant.
  function entamer(rang, jeton) {
    const {chauffe, duree, passages} = mesure.mission.etapes[rang].protocole;
    Object.assign(mesure, {rang, jeton, passages: [], refaits: 0, chauffee: false, limite: Date.now() + 1000 * (chauffe + (passages + REFAITS_MAX) * (duree + 10) + 60)});
  }

  async function commencer(mission) {
    if (mesure) return undefined;
    if (mission.session) return enDirect(mission);
    mesure = {mission: {...mission, etapes: mission.etapes ?? [mission]}};
    return mener(async () => {
      if (mission.profil) await charger();
      entamer(0, (await poster('prendre', {id: mission.id})).jeton);
      return ouvrirEtape();
    });
  }

  // Une version visée, ou une suite : chaque étape part d'un chargement neuf, à l'adresse de la cible. La page ouverte a pu l'être avant que ce
  // navigateur ne change de version, et l'étape d'avant y a laissé des traces.
  function ouvrirEtape() {
    if (mesure.mission.chemin) return quitter(() => location.assign(mesure.mission.chemin));
    return etape().recharge ? recharger() : derouler();
  }

  // L'étape est rendue, ou n'a pas pu se mesurer : la suivante, si le service en donne le jeton.
  function poursuite(suivant) {
    if (!suivant) return undefined;
    entamer(mesure.rang + 1, suivant);
    return ouvrirEtape();
  }

  // Un scénario dans la page telle qu'elle est.
  async function derouler() {
    const {scenario, sans_gestes, protocole: {chauffe, duree, passages}} = etape();
    enCours();
    if (mesure.mission.suite && !sans_gestes) { // personne ne le jouera à la main : l'app de cette version le connaît-elle ?
      for (const fin = heure() + JOUEUR; !joues.has(scenario);) {
        if (heure() > fin) throw new Fin('sans_joueur');
        await attendre(250);
      }
    }
    await jouer(chauffe, () => attendre(chauffe * 1000));
    while (mesure.passages.length < passages) {
      await visible();
      await poster('etape', {jeton: mesure.jeton, passage: mesure.passages.length + 1});
      enCours();
      await tenter(() => jouer(duree, async () => {
        const p = ouvrir({sansGestes: sans_gestes, chargement: false});
        if (p.marques) { await charger(); profileur.ouvrir(p); }
        await attendre(duree * 1000, p);
        return clore(p, false);
      }));
    }
    return rendre();
  }

  // Une page que la mesure vient de charger. Un chargement se mesure depuis le début de la navigation, puis se refait.
  async function poursuivre(garde) {
    mesure = garde;
    await mener(async () => {
      const {recharge, protocole: {duree, passages}} = etape(), p = recharge ? ouvrir({sansGestes: true, chargement: true}) : null;
      if (p?.marques) { await charger(); profileur.ouvrir(p); }
      if (document.readyState !== 'complete') await new Promise(f => { addEventListener('load', f, {once: true}); });
      if (!recharge) return derouler();
      await attendre(1000, p);
      enCours(); // seulement maintenant : affiché plus tôt, il compterait dans ce que la page affiche
      if (mesure.chauffee) await tenter(async () => { await attendre(duree * 1000 - heure(), p); return clore(p, true); });
      else { mesure.chauffee = true; for (const f of p.fermetures) f(); if (p.marques) profileur.abandonner(p); passage = null; } // le premier chargement remplit le cache
      return mesure.passages.length < passages ? recharger() : rendre();
    });
  }

  async function recharger() {
    await visible();
    await poster('etape', {jeton: mesure.jeton, passage: mesure.chauffee ? mesure.passages.length + 1 : 0});
    return quitter(() => location.reload());
  }

  function quitter(partir) {
    garder();
    mesure.recharge = true;
    partir();
    return new Promise(() => {}); // la suite est dans la page chargée
  }

  async function tenter(faire) {
    try { mesure.passages.push(await faire()); } catch (e) {
      if (!(e instanceof Refaire)) throw e;
      if (++mesure.refaits > REFAITS_MAX) throw new Fin(e.message);
    }
  }

  const RATEE = {arriere_plan: "L'app a quitté l'écran à chaque essai.", geste: "L'écran a été touché à chaque essai.", scenario: "Le scénario de l'app a échoué.", sans_joueur: "Cette version de l'app ne joue pas ce scénario.",
    profileur: 'La sonde n\'a pas pu charger de quoi profiler.', erreur: 'La sonde a rencontré une erreur.'};

  // Fait cela, puis tout ce qui suit : une étape qui n'a pas pu se mesurer n'arrête pas les autres.
  async function enchainer(faire) {
    for (;;) {
      try { return await faire(); } catch (e) {
        const raison = e instanceof Fin ? e.message : 'erreur';
        if (raison === 'erreur') console.error(e);
        for (const f of passage?.fermetures ?? []) f();
        if (passage?.marques && profileur) profileur.abandonner(passage);
        passage = null;
        const {suivant} = raison && mesure.jeton ? await poster('renoncer', {jeton: mesure.jeton, raison}).catch(() => ({})) : {};
        if (!suivant) return raison;
        faire = () => poursuite(suivant);
      }
    }
  }

  // Une mesure, de son accord à sa fin, quelle qu'elle soit : ce qu'elle a posé dans la page en repart.
  async function mener(faire) {
    mesure.arret = new AbortController();
    addEventListener('keydown', echap, true);
    addEventListener('pagehide', partie);
    try {
      await eveiller(true);
      const ratee = await enchainer(faire); // undefined : tout est rendu
      if (ratee === undefined || RATEE[ratee] && mesure.rendue) bandeau.dire('Lab : relevé rendu', ratee ? 'Une partie n\'a pas pu se mesurer.' : 'Tu le retrouves dans Atboard.', ['Fermer', () => bandeau.fermer()]);
      else bandeau.dire('Lab : mesure arrêtée', RATEE[ratee] ?? 'Rien n\'est gardé.', ['Fermer', () => bandeau.fermer()]);
      finie = ratee !== 'arret';
    } finally {
      mesure = null;
      propose = attente = '';
      eveiller(false);
      removeEventListener('keydown', echap, true);
      removeEventListener('pagehide', partie);
    }
    plusTard(chercher, 1500); // le temps de lire comment elle a fini
  }

  // Une session en direct : direct.js la mène, d'une page à l'autre de l'app. `garde` : ce que la page d'avant a laissé. Ce que celle-ci nomme en se
  // chargeant se note déjà.
  const vierge = () => ({marques: [], lots: [], recus: 0, perdues: 0, ajoutees: new Map(), images: 0, derniere: -1, cout: 0, depuis: heure()});
  async function enDirect(mission, garde = null) {
    mesure = {mission};
    bandeau.fermer();
    if (garde) passage = vierge();
    try {
      const {mener: suivre} = await import(`${ICI}direct.js`);
      await suivre({fenetre: window, cle: CLE_DIRECT, poster, heure, image, plusTard, memoires, noter, vierge, connues, Fin, lieu: () => lieu, ici: () => passage, poser: p => { passage = p; }}, mission, garde);
    } catch (e) { console.error(e); sessionStorage.removeItem(CLE_DIRECT); } finally { passage = mesure = null; propose = attente = ''; }
    plusTard(chercher, 1500);
  }

  // ── Rendre le relevé ──────────────────────────────────────────────────────────────────────────

  async function rendre() {
    const {jeton, passages, refaits, mission: {profil}} = mesure, ajoutees = {}, {conditions} = await import(`${ICI}appareil.js`);
    if (profil) {
      const {suivant} = await poster('profil', {jeton, conditions: conditions(window), passages, refaits});
      mesure.rendue = true;
      return poursuite(suivant);
    }
    passages.forEach((p, k) => {
      for (const [nom, {unite, sens, valeur}] of Object.entries(p.ajoutees)) (ajoutees[nom] ??= {unite, sens, valeurs: passages.map(() => null)}).valeurs[k] = valeur;
    });
    const {suivant} = await poster('releve', {jeton, conditions: conditions(window), passages: passages.map(({mesures, absents, muettes}) => ({mesures, absents, muettes})), ajoutees, refaits, cout: mediane(passages.map(p => p.cout))});
    mesure.rendue = true;
    return poursuite(suivant);
  }

  // ── Au chargement ─────────────────────────────────────────────────────────────────────────────

  performance.setResourceTimingBufferSize?.(2000); // 250 d'ordinaire : une app en développement en demande bien plus
  const garde = reprendre();
  let direct = null;
  try { direct = JSON.parse(sessionStorage.getItem(CLE_DIRECT)); } catch { /* rien à reprendre */ }
  if (direct) enDirect(null, direct);
  else if (garde) poursuivre(garde);
  else chercher();
  document.addEventListener('visibilitychange', chercher);
  addEventListener('focus', chercher);
})();
