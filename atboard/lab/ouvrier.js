// Le Lab dans un worker de l'app (docs/modules.md) : le même `atboardLab` que dans la page, pour nommer ce qui prend du temps. À charger en
// développement, en tête du worker : `importScripts('/__vue/lab/ouvrier.js')`, ou `import '/__vue/lab/ouvrier.js'` dans un module.
//
// Hors d'un profil, il ne fait qu'attendre un message. Pendant que Chrome en enregistre un, ce qui est nommé s'y écrit en marqueurs, comme dans la page.
// Pendant, il écrit des heures ; à la fin, la page (profileur.js) lui demande ce qu'il a noté.
(() => {
  'use strict';
  if (globalThis.atboardLab || !globalThis.BroadcastChannel) return;
  const MARQUES_MAX = 600_000, MARQUEURS_MAX = 100_000, heure = () => performance.now(), de = `${Date.now()}-${Math.random()}`, canal = new BroadcastChannel('atboard-lab');
  let p = null, marqueurs = null, nom = globalThis.name || ''; // le passage mesuré ; le profil de Chrome

  function ouvrir(passage) {
    p = {passage, marques: [], lots: [], mesures: [], perdues: 0, recus: 0};
    if (globalThis.PerformanceObserver?.supportedEntryTypes?.includes('measure')) {
      const garder = l => { for (const e of l) p?.mesures.push([e.name, e.startTime, e.startTime + e.duration, typeof e.detail?.piste === 'string' ? e.detail.piste : '']); };
      p.observateur = new PerformanceObserver(l => garder(l.getEntries()));
      p.observateur.observe({type: 'measure'});
      p.finir = () => { garder(p.observateur.takeRecords()); p.observateur.disconnect(); };
    }
    canal.postMessage({passage, de});
  }

  canal.onmessage = ({data: x}) => {
    if (typeof x?.marquer === 'boolean' && x.marquer !== !!marqueurs) marqueurs = x.marquer ? {pile: [], faits: 0} : null;
    if (x?.ouvrir && p?.passage !== x.passage) { p?.finir?.(); ouvrir(x.passage); }
    if (!p || x?.passage !== p.passage || !(x.fermer || x.ouvrir === false)) return;
    p.finir?.();
    const {passage, marques, lots, mesures, perdues, coupe} = p;
    p = null;
    if (x.fermer) canal.postMessage({passage, de, rendu: {nom, origine: performance.timeOrigin, marques, lots, mesures, perdues, coupe}});
  };

  // Les mêmes que dans sonde.js, qui dit pourquoi.
  const marquer = (quoi, de, a = heure()) => {
    if (marqueurs.faits++ >= MARQUEURS_MAX) { if (marqueurs.faits > MARQUEURS_MAX + 1) return; quoi = 'Lab : trop de noms, la suite manque'; }
    try { performance.measure(quoi, {start: de, end: a}); performance.clearMeasures(quoi); } catch { /* un nom qui n'en est pas un */ }
  };
  const clore = quoi => {
    const {pile} = marqueurs, k = quoi === null ? pile.length - 1 : pile.findLastIndex(x => x[0] === quoi);
    if (k >= 0) for (const [n, de] of pile.splice(k).reverse()) marquer(String(n), de);
  };
  const dater = ({piste = 'fil', noms, origine = 0, lot}) => {
    if (piste === 'fil') for (let k = 0; k + 2 < lot.length; k += 3) {
      const de = lot[k + 1] + (origine ? origine - performance.timeOrigin : 0);
      if (lot[k + 1] >= 0 && lot[k + 2] >= 0) marquer(noms[lot[k]], de, de + lot[k + 2]);
    }
  };
  const plein = () => { p.perdues++; p.coupe ??= heure(); };
  const debut = (quoi, famille = '') => { if (p) p.marques.length < MARQUES_MAX ? p.marques.push(quoi, famille, heure()) : plein(); else if (marqueurs) marqueurs.pile.push([quoi, heure()]); };
  const fin = (quoi = null) => { if (p) p.marques.length < MARQUES_MAX ? p.marques.push(null, quoi, heure()) : plein(); else if (marqueurs) clore(quoi); };
  globalThis.atboardLab = Object.freeze({
    get profil() { return !!p; },
    debut, fin,
    suivre(quoi, f, famille = '') { debut(quoi, famille); try { return f(); } finally { fin(quoi); } },
    intervalles({piste = 'fil', noms, familles = [], origine = 0, lot}) {
      if (!p) { if (marqueurs) dater({piste, noms, origine, lot}); return; }
      if ((p.recus += lot.length) > MARQUES_MAX) { p.perdues++; return; }
      p.lots.push({piste: String(piste), noms: [...noms], familles: [...familles], origine, lot: Float64Array.from(lot), quand: heure()});
    },
    nommer(dit) { nom = String(dit); },
  });
  canal.postMessage({bonjour: true}); // un passage est peut-être déjà ouvert, ou un profil en route
})();
