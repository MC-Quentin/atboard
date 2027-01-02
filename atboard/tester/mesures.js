// Tout ce qu'une page sait mesurer pendant que l'agent y joue, d'un coup : la fluidité de chaque geste, ce qui a fait attendre, les fonctions et les étapes
// nommées (lab/profileur.js), le réseau, la mémoire, les erreurs. Ce que ce navigateur ne donne pas n'y est pas : c'est le service qui dit pourquoi.
import * as profileur from '/__vue/lab/profileur.js';

const LONGUE = 50, ATTENTES = 12, CAUSES = 3, LENTES = 8, ERREURS = 20; // ms d'une image qui se voit ; combien on en rend
const TYPES = {script: 'script', link: 'style', css: 'style', img: 'image', image: 'image', fetch: 'donnees', xmlhttprequest: 'donnees'};
const arrondi = x => Math.round(x * 100) / 100;

export function brancher(o) {
  const {fenetre: f, heure, image, connues, memoires, noter, vierge} = o, {document, performance, location} = f;
  const memoire = () => performance.memory ? performance.memory.usedJSHeapSize / (1 << 20) : null;
  const a = e => e.startTime ?? 0, nous = nom => { try { return new URL(nom, location.href).pathname.startsWith('/__vue/'); } catch { return true; } };

  // Ouvre la mesure, une première image à l'écran : sans elle, l'attente du premier geste n'aurait pas de début. `cachee` : l'onglet a quitté l'écran ; `mains` : quelqu'un y a touché pour de vrai.
  async function ouvrir() {
    const p = {...vierge(), intervalles: [], entrees: {}, fermetures: []}, m = {p, images: [], cachee: false, mains: 0, avant: memoire(), depuis: p.depuis};
    o.poser(p); // ce que l'app nomme s'y note
    for (const type of ['measure', 'longtask', 'long-animation-frame', 'layout-shift', 'resource']) {
      if (!connues.includes(type)) continue;
      const liste = p.entrees[type] = [], vu = new f.PerformanceObserver(l => { liste.push(...l.getEntries()); });
      try { vu.observe({type, buffered: false}); } catch { delete p.entrees[type]; continue; }
      p.fermetures.push(() => { liste.push(...vu.takeRecords()); vu.disconnect(); });
    }
    let derniere = null;
    const tour = t => {
      if (o.ici() !== p) return;
      if (derniere !== null) m.images.push([t, t - derniere]);
      derniere = t;
      image(tour);
    };
    image(tour);
    const main = e => { if (e.isTrusted) m.mains++; }, cacher = () => { if (document.visibilityState !== 'visible') m.cachee = true; };
    cacher();
    for (const type of ['pointerdown', 'keydown', 'wheel']) f.addEventListener(type, main, {capture: true, passive: true});
    document.addEventListener('visibilitychange', cacher);
    p.fermetures.push(() => {
      for (const type of ['pointerdown', 'keydown', 'wheel']) f.removeEventListener(type, main, {capture: true});
      document.removeEventListener('visibilitychange', cacher);
    });
    profileur.ouvrir(p);
    await Promise.race([new Promise(r => { image(() => image(r)); }), new Promise(r => { o.plusTard(r, 1000); })]);
    return m;
  }

  function fermerTout(m) {
    for (const fermee of m.p.fermetures.splice(0)) fermee();
    m.p.fin = heure();
    o.poser(null);
  }
  const abandonner = m => { fermerTout(m); profileur.abandonner(m.p); };

  // ── Ce qui s'en lit ─────────────────────────────────────────────────────────────────────────

  function fluidite(m, de, fin) { // une image compte pour le geste pendant lequel elle s'est fait attendre : celui où elle paraît
    const l = m.images.filter(([t]) => t > de && t <= fin).map(x => x[1]).sort((x, y) => x - y);
    if (!l.length) return {};
    const dit = {images: l.length, cadence: arrondi(l.length * 1000 / l.reduce((x, y) => x + y, 0)), image_p95: arrondi(l[Math.floor(l.length * 0.95)]), pire: arrondi(l.at(-1)), longues: l.filter(x => x > LONGUE).length};
    if (m.p.entrees.longtask) dit.bloque = arrondi(m.p.entrees.longtask.reduce((x, e) => x + Math.max(0, Math.min(fin, a(e) + e.duration) - Math.max(de, a(e))), 0));
    return dit;
  }

  // Les moments où l'écran a attendu, les pires d'abord, et ce qui tournait alors : d'après Chrome (`long-animation-frame`), sinon d'après ce que l'app a nommé.
  function attentes(m, gestes) {
    const {p} = m, vues = p.entrees['long-animation-frame'];
    const nommes = () => {
      const table = new profileur.Table();
      return [...profileur.paires(p.marques, table, p.fin).map(([n, d, x]) => [table.noms[n][0], d / 1000, x / 1000]), ...(p.entrees.measure ?? []).map(e => [e.name, a(e), a(e) + e.duration])];
    };
    const noms = nommes();
    const causes = (de, fin, scripts = []) => {
      const l = scripts.map(s => ({nom: s.sourceFunctionName || s.invoker || '', fichier: s.sourceURL || '', duree: arrondi(s.duration)}));
      for (const [nom, d, x] of noms) { const ici = Math.min(fin, x) - Math.max(de, d); if (ici > 1) l.push({nom, fichier: '', duree: arrondi(ici)}); }
      return l.sort((x, y) => y.duree - x.duree).slice(0, CAUSES);
    };
    const l = vues ? vues.filter(e => a(e) + e.duration > p.depuis).map(e => [a(e), e.duration, e.scripts]) : m.images.filter(([, d]) => d > LONGUE).map(([t, d]) => [t - d, d]);
    return l.sort((x, y) => y[1] - x[1]).slice(0, ATTENTES).map(([de, duree, scripts]) => {
      const geste = gestes.findLastIndex(g => g.t0 <= de + duree);
      return {a: arrondi(Math.max(0, de - p.depuis)), duree: arrondi(duree), geste: geste < 0 ? null : geste, causes: causes(de, de + duree, [...scripts ?? []])};
    });
  }

  function reseau(l) {
    const dit = {requetes: 0, octets: 0, muettes: 0, echecs: 0, types: {}, lentes: []};
    for (const e of l) {
      if (nous(e.name)) continue;
      const u = new URL(e.name, location.href), octets = e.transferSize || 0, type = TYPES[e.initiatorType] ?? 'autre', rate = e.responseStatus >= 400;
      dit.requetes++;
      dit.octets += octets;
      dit.types[type] = (dit.types[type] ?? 0) + octets;
      if (rate) dit.echecs++;
      if (!octets && !e.encodedBodySize && u.origin !== location.origin) dit.muettes++;
      dit.lentes.push({chemin: u.pathname, ailleurs: u.origin !== location.origin, duree: arrondi(e.duration), octets, statut: e.responseStatus || null, rate});
    }
    dit.lentes = dit.lentes.sort((x, y) => y.rate - x.rate || y.duree - x.duree).slice(0, LENTES);
    return dit;
  }

  const texte = x => { try { return String(x?.stack && !String(x.stack).includes(x.message) ? `${x.message} ${x.stack}` : x?.stack || x?.message || x); } catch { return 'illisible'; } };
  function erreurs(depuis, masquer) {
    const l = o.erreurs.filter(([t]) => t >= depuis).map(([t, e]) => [t, e instanceof f.Event
      ? e.type === 'unhandledrejection' ? `promesse rejetée : ${texte(e.reason)}` : e.message ? texte(e.error ?? e.message) : `pas chargé : ${e.target?.localName ?? ''} ${(e.target?.src || e.target?.href || '').split('?')[0]}`
      : texte(e)]);
    return {nombre: l.length, dites: l.slice(0, ERREURS).map(([t, dit]) => ({a: arrondi(t - depuis), dit: masquer(dit).slice(0, 400)}))};
  }

  const decalages = l => l?.reduce((x, e) => x + (e.hadRecentInput ? 0 : e.value), 0);

  // Ferme la mesure. `gestes` : [{n, etat, raison, t0, t1, reponse}] de ce qui a été joué.
  async function fermer(m, gestes, masquer) {
    fermerTout(m);
    const {p} = m, duree = p.fin - p.depuis, apres = memoire(), tout = fluidite(m, p.depuis, p.fin), l = p.entrees.resource, res = l && reseau(l.filter(e => a(e) >= p.depuis)), minute = 60_000 / duree;
    const mesures = {cadence: tout.cadence, image_p95: tout.image_p95, images_longues: tout.longues === undefined ? undefined : tout.longues * minute, images_app: p.images * 1000 / duree, fil_bloque: tout.bloque === undefined ? undefined : Math.min(100, 100 * tout.bloque / duree),
      taches_longues: p.entrees.longtask && p.entrees.longtask.length * minute, cls: decalages(p.entrees['layout-shift']), memoire_js: apres, elements: document.getElementsByTagName('*').length - 1, requetes: res?.requetes, octets: res && res.octets / 1000};
    const reponses = gestes.map(g => g.reponse).filter(x => x !== undefined);
    if (reponses.length) mesures.reponse = Math.max(...reponses);
    const dit = {
      duree: arrondi(duree), cachee: m.cachee, mains: m.mains, mesures, reseau: res, memoire: {avant: m.avant, apres}, erreurs: erreurs(p.depuis, masquer), attentes: attentes(m, gestes),
      gestes: gestes.map(({n, etat, raison, t0, t1, reponse}, k) => ({n, etat, raison, duree: arrondi(t1 - t0), reponse, ...fluidite(m, t0, gestes[k + 1]?.t0 ?? p.fin)})),
    };
    dit.profil = await profileur.fermer(p, {memoires, noter, passages: 2}).catch(() => null);
    return dit;
  }

  // Une page qui vient de se charger, depuis le début de sa navigation : ce que le navigateur a retenu sans nous.
  async function chargement(masquer) {
    const tard = type => new Promise(r => {
      if (!connues.includes(type)) { r(undefined); return; }
      const l = [], vu = new f.PerformanceObserver(x => { l.push(...x.getEntries()); });
      try { vu.observe({type, buffered: true}); } catch { r(undefined); return; }
      o.plusTard(() => { l.push(...vu.takeRecords()); vu.disconnect(); r(l); }, 100);
    });
    const [grands, decales, longues] = await Promise.all(['largest-contentful-paint', 'layout-shift', 'longtask'].map(tard)), [nav] = performance.getEntriesByType('navigation'), res = reseau(performance.getEntriesByType('resource'));
    const duree = heure();
    if (nav) { res.requetes++; res.octets += nav.transferSize || 0; }
    return {
      duree: arrondi(duree), cachee: document.visibilityState !== 'visible', mains: 0, gestes: [], attentes: (longues ?? []).sort((x, y) => y.duration - x.duration).slice(0, ATTENTES).map(e => ({a: arrondi(a(e)), duree: arrondi(e.duration), geste: null, causes: []})),
      reseau: res, memoire: {avant: null, apres: memoire()}, erreurs: erreurs(0, masquer), profil: null,
      mesures: {ttfb: nav?.responseStart || undefined, fcp: performance.getEntriesByName('first-contentful-paint')[0]?.startTime, lcp: grands?.at(-1)?.startTime, cls: decalages(decales), fil_bloque: longues && Math.min(100, 100 * longues.reduce((x, e) => x + e.duration, 0) / duree), memoire_js: memoire(),
        elements: document.getElementsByTagName('*').length - 1, requetes: res.requetes, octets: res.octets / 1000},
    };
  }

  return {ouvrir, fermer, abandonner, chargement, erreurs};
}
