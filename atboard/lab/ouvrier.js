// Le Lab dans un worker de l'app (docs/modules.md) : le même `atboardLab` que dans la page, pour nommer ce qui prend du temps. À charger en
// développement, en tête du worker : `importScripts('/__vue/lab/ouvrier.js')`, ou `import '/__vue/lab/ouvrier.js'` dans un module.
//
// Hors d'un profil, il ne fait qu'attendre un message. Pendant, il écrit des heures ; à la fin, la page (profileur.js) lui demande ce qu'il a noté.
(() => {
  'use strict';
  if (globalThis.atboardLab || !globalThis.BroadcastChannel) return;
  const MARQUES_MAX = 600_000, POSTES_MAX = 200, ATTENTES_MAX = 500, heure = () => performance.now(), de = `${Date.now()}-${Math.random()}`, canal = new BroadcastChannel('atboard-lab');
  const memoires = new Map(), attentes = new Set(); // ce que ce worker déclare retenir ; ce qu'il attend
  let p = null, nom = globalThis.name || '';

  function ouvrir(passage) {
    p = {passage, marques: [], lots: [], mesures: [], perdues: 0, recus: 0, depuis: heure()};
    if (globalThis.PerformanceObserver?.supportedEntryTypes?.includes('measure')) {
      const garder = l => { for (const e of l) p?.mesures.push([e.name, e.startTime, e.startTime + e.duration, typeof e.detail?.piste === 'string' ? e.detail.piste : '']); };
      p.observateur = new PerformanceObserver(l => garder(l.getEntries()));
      p.observateur.observe({type: 'measure'});
      p.finir = () => { garder(p.observateur.takeRecords()); p.observateur.disconnect(); };
    }
    canal.postMessage({passage, de});
  }

  canal.onmessage = ({data: x}) => {
    if (x?.ouvrir && p?.passage !== x.passage) { p?.finir?.(); ouvrir(x.passage); }
    if (!p || x?.passage !== p.passage || !(x.fermer || x.ouvrir === false)) return;
    p.finir?.();
    for (const {nom: quoi, famille, debut: d} of attentes) attendu(quoi, famille, d);
    const {passage, marques, lots, mesures, perdues, coupe} = p;
    p = null;
    if (x.fermer) canal.postMessage({passage, de, rendu: {nom, origine: performance.timeOrigin, marques, lots, mesures, perdues, coupe, memoires: [...memoires].flatMap(([n, {octets, famille}]) => { try { return [[n, typeof octets === 'function' ? octets() : octets, famille]]; } catch { return []; } })}});
  };

  const plein = () => { p.perdues++; p.coupe ??= heure(); };
  const debut = (quoi, famille = '') => { if (p) p.marques.length < MARQUES_MAX ? p.marques.push(quoi, famille, heure()) : plein(); };
  const fin = (quoi = null) => { if (p) p.marques.length < MARQUES_MAX ? p.marques.push(null, quoi, heure()) : plein(); };
  const intervalles = ({piste = 'fil', noms, familles = [], origine = 0, lot}) => {
    if (!p) return;
    if ((p.recus += lot.length) > MARQUES_MAX) { p.perdues++; return; }
    p.lots.push({piste: String(piste), noms: [...noms], familles: [...familles], origine, lot: Float64Array.from(lot), quand: heure()});
  };
  const attendu = (quoi, famille, d) => { const de_ = Math.max(d, p.depuis); intervalles({piste: 'attente', noms: [quoi], familles: [famille], lot: [0, de_, heure() - de_]}); };
  globalThis.atboardLab = Object.freeze({
    get profil() { return !!p; },
    debut, fin,
    suivre(quoi, f, famille = '') { debut(quoi, famille); try { return f(); } finally { fin(quoi); } },
    intervalles,
    attente(quoi, famille = '') { // comme dans la page : ce qu'on attend n'occupe pas le fil
      if (!p || attentes.size >= ATTENTES_MAX) return () => {};
      const x = {nom: String(quoi), famille, debut: heure()};
      attentes.add(x);
      return () => { if (attentes.delete(x) && p) attendu(x.nom, famille, x.debut); };
    },
    memoire(quoi, octets, famille = '') {
      if (octets === null) memoires.delete(quoi);
      else if (memoires.has(quoi) || memoires.size < POSTES_MAX) memoires.set(String(quoi), {octets, famille});
    },
    nommer(dit) { nom = String(dit); },
  });
  canal.postMessage({bonjour: true}); // un passage est peut-être déjà ouvert
})();
