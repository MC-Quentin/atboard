// Le Lab dans un worker de l'app (docs/modules.md) : le même `atboardLab` que dans la page, pour nommer ce qui prend du temps. À charger en
// développement, en tête du worker : `importScripts('/__vue/lab/ouvrier.js')`, ou `import '/__vue/lab/ouvrier.js'` dans un module.
//
// Hors d'un profil, il ne fait qu'attendre un message. Pendant, il écrit des heures ; à la fin, la page (profileur.js) lui demande ce qu'il a noté.
(() => {
  'use strict';
  if (globalThis.atboardLab || !globalThis.BroadcastChannel) return;
  const MARQUES_MAX = 600_000, heure = () => performance.now(), de = `${Date.now()}-${Math.random()}`, canal = new BroadcastChannel('atboard-lab');
  let p = null, nom = globalThis.name || '';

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
    if (x?.ouvrir && p?.passage !== x.passage) { p?.finir?.(); ouvrir(x.passage); }
    if (!p || x?.passage !== p.passage || !(x.fermer || x.ouvrir === false)) return;
    p.finir?.();
    const {passage, marques, lots, mesures, perdues, coupe} = p;
    p = null;
    if (x.fermer) canal.postMessage({passage, de, rendu: {nom, origine: performance.timeOrigin, marques, lots, mesures, perdues, coupe}});
  };

  const plein = () => { p.perdues++; p.coupe ??= heure(); };
  const debut = (quoi, famille = '') => { if (p) p.marques.length < MARQUES_MAX ? p.marques.push(quoi, famille, heure()) : plein(); };
  const fin = (quoi = null) => { if (p) p.marques.length < MARQUES_MAX ? p.marques.push(null, quoi, heure()) : plein(); };
  globalThis.atboardLab = Object.freeze({
    get profil() { return !!p; },
    debut, fin,
    suivre(quoi, f, famille = '') { debut(quoi, famille); try { return f(); } finally { fin(quoi); } },
    intervalles({piste = 'fil', noms, familles = [], origine = 0, lot}) {
      if (!p) return;
      if ((p.recus += lot.length) > MARQUES_MAX) { p.perdues++; return; }
      p.lots.push({piste: String(piste), noms: [...noms], familles: [...familles], origine, lot: Float64Array.from(lot), quand: heure()});
    },
    nommer(dit) { nom = String(dit); },
  });
  canal.postMessage({bonjour: true}); // un passage est peut-être déjà ouvert
})();
