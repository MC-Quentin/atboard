// Un navigateur de papier pour la sonde du Lab (atboard/lab/sonde.js), partagé par lab_sonde.cjs et lab_profileur.cjs. Un vrai s'essaie à la main.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const LAB = path.join(__dirname, '../atboard/lab'), CODE = fs.readFileSync(path.join(LAB, 'sonde.js'), 'utf8');
// mesure.js, ses attentes en plus court.
let mesure = fs.readFileSync(path.join(LAB, 'mesure.js'), 'utf8');
for (const [vrai, court] of [['RYTHME = 5000', 'RYTHME = 120'], ['REBOURS = 5,', 'REBOURS = 0.15,'], ['JOUEUR = 10_000', 'JOUEUR = 300']]) {
  assert.ok(mesure.includes(vrai), vrai);
  mesure = mesure.replace(vrai, court);
}
mesure = mesure.replaceAll("import('./", `import('file://${LAB}/`);
const MESURE = `data:text/javascript;base64,${Buffer.from(mesure).toString('base64')}`;
const dormir = ms => new Promise(f => { setTimeout(f, ms); });
const MISSION = {id: 'm1', cible: "L'app", scenario: 'repos', titre: 'Au repos', consigne: "N'y touche pas.", sans_gestes: true, recharge: false, protocole: {chauffe: 0, duree: 0.1, passages: 2}};

class Noeud {
  constructor() { this.enfants = []; this.ecoute = {}; this.textContent = ''; }
  setAttribute() {}
  get isConnected() { return !!this.parent?.enfants.includes(this); }
  append(...l) { for (const x of l) { x.parent = this; this.enfants.push(x); } }
  remove() { if (this.parent) this.parent.enfants = this.parent.enfants.filter(x => x !== this); }
  attachShadow() { return this.ombre = new Noeud(); }
  addEventListener(type, f) { this.ecoute[type] = f; }
  tout() { return [this, ...this.enfants.flatMap(x => x.tout()), ...(this.ombre?.tout() ?? [])]; }
}

// Un onglet. `mission` : ce qui attend ; `garde` : ce que l'onglet a retenu d'une page à l'autre ; `refus` : l'adresse à laquelle le service dit 409.
// `direct` : ce que répond le service à un morceau de session (`corps`, son rang) ; une erreur lancée est un réseau coupé.
// `pret`, `ailleurs` : ce que le service dit de cet appareil et des autres versions ; `suivants` : les jetons des étapes suivantes d'une suite.
function onglet({image = null, direct = () => ({finir: false}), pret = null, ailleurs = null, suivants = [], mission = null, garde = new Map(), refus = '', types = ['longtask', 'layout-shift', 'resource', 'event', 'largest-contentful-paint'], ressources = [], recherche = '?jeton=SECRET', memoireVue = undefined, visible = true} = {}) {
  const envois = [], ecoutes = {}, racine = new Noeud(), observateurs = [];
  const ecouter = (type, f) => { (ecoutes[type] ??= new Set()).add(f); }, taire = (type, f) => ecoutes[type]?.delete(f);
  const page = {envois, racine, garde, recharges: 0, allees: [], charges: [], marqueurs: [], cadence: 4, minuteurs: 0};
  class PerformanceObserver {
    static supportedEntryTypes = types;
    constructor(f) { this.f = f; }
    observe({type, buffered}) { this.type = type; observateurs.push(this); if (buffered) this.donner(ressources.filter(e => e.entryType === type)); }
    donner(l) { if (l.length) this.f({getEntries: () => l}); }
    takeRecords() { return []; }
    disconnect() { observateurs.splice(observateurs.indexOf(this), 1); }
  }
  const memoire = m => ({getItem: k => m.get(k) ?? null, setItem: (k, v) => m.set(k, String(v)), removeItem: k => m.delete(k)});
  const document = {visibilityState: visible ? 'visible' : 'hidden', readyState: 'complete', title: 'SECRET', documentElement: racine, addEventListener: ecouter, removeEventListener: taire, getAnimations: () => [],
    createElement: () => new Noeud(), getElementsByTagName: () => ({length: 42})};
  const contexte = {
    document, console: {error() {}}, URL, AbortController, setTimeout: (...a) => { page.minuteurs++; return setTimeout(...a); }, clearTimeout, PerformanceObserver, innerWidth: 390, innerHeight: 844, devicePixelRatio: 3,
    PerformanceEventTiming: class { get interactionId() { return 0; } },
    BroadcastChannel,
    performance: {memory: memoireVue, timeOrigin: performance.timeOrigin, now: () => performance.now(), measure(nom, {start, end}) { page.marqueurs.push([nom, start, end]); }, clearMeasures() {}, getEntriesByType: t => ressources.filter(e => e.entryType === t), getEntriesByName: n => ressources.filter(e => e.name === n), setResourceTimingBufferSize() {}},
    navigator: {userAgent: 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.2 Mobile/15E148 Safari/604.1', maxTouchPoints: 5},
    location: {pathname: '/clients/42', href: `https://dev.example.org:8443/clients/42${recherche}`, origin: 'https://dev.example.org:8443', reload() { page.recharges++; }, assign(x) { page.allees.push(x); }},
    localStorage: memoire(new Map()), sessionStorage: memoire(garde), crypto: require('node:crypto').webcrypto,
    requestAnimationFrame: image ?? (f => setTimeout(() => f(performance.now()), page.cadence)), addEventListener: ecouter, removeEventListener: taire,
    async fetch(adresse, {method = 'GET', body, keepalive = false} = {}) {
      const quoi = adresse.replace('/__vue/lab/', ''), corps = body && JSON.parse(body);
      envois.push({quoi, method, corps, keepalive});
      if (quoi === 'direct') { const dit = direct(corps, page.recus('direct').length - 1); return dit === 409 ? {ok: false, status: 409} : {ok: true, status: 200, json: async () => dit}; }
      if (quoi === refus) return {ok: false, status: 409};
      return {ok: true, status: 200, json: async () => quoi.startsWith('mission') ? {mission: page.finie ? null : mission, pret: page.plus ? null : pret, ailleurs} : quoi === 'prendre' ? {jeton: 'J'.repeat(32)}
        : quoi === 'fini' ? (page.plus = true, {}) : ['releve', 'profil', 'renoncer'].includes(quoi) ? (page.finie = !suivants.length, {suivant: suivants.shift() ?? null}) : {}};
    },
  };
  contexte.window = contexte.top = contexte.globalThis = contexte;
  vm.runInNewContext(CODE, contexte, {importModuleDynamically: adresse => { page.charges.push(path.basename(adresse)); return path.basename(adresse) === 'mesure.js' ? import(MESURE) : import(path.join(LAB, path.basename(adresse))); }});
  return Object.assign(page, {
    ecoutes: () => Object.keys(ecoutes).filter(type => ecoutes[type].size).sort(), observateurs,
    contexte, lab: contexte.atboardLab,
    evenement(type, e = {}) { for (const f of ecoutes[type] ?? []) f({type, isTrusted: true, ...e}); },
    cacher(oui) { document.visibilityState = oui ? 'hidden' : 'visible'; page.evenement('visibilitychange'); },
    signaler(type, ...l) { for (const o of observateurs.filter(x => x.type === type)) o.donner(l.map(e => ({entryType: type, startTime: performance.now(), duration: 0, ...e}))); },
    bandeau: () => racine.tout().map(x => x.textContent).filter(Boolean).join(' | '),
    toucher(texte) { const b = racine.tout().find(x => x.textContent === texte && x.ecoute.click); assert.ok(b, `pas de bouton « ${texte} » : ${page.bandeau()}`); b.ecoute.click(); },
    recus: quoi => envois.filter(e => e.quoi === quoi).map(e => e.corps),
    async jusque(quoi, ms = 8000) { const fin = Date.now() + ms; while (!envois.some(e => e.quoi === quoi)) { assert.ok(Date.now() < fin, `jamais de « ${quoi} » : ${JSON.stringify(envois)}`); await dormir(5); } return page.recus(quoi)[0]; },
  });
}

async function lance(options) { const o = onglet(options); await dormir(10); o.toucher('Commencer'); return o; }

// Tous à la fois : chacun a son onglet, et le plus long donne la durée.
async function jouer(cas) {
  const faits = await Promise.allSettled(Object.values(cas).map(f => f()));
  const rates = faits.flatMap((r, k) => r.status === 'rejected' ? [`✗ ${Object.keys(cas)[k]}\n${r.reason.stack}`] : []);
  if (rates.length) { console.error(rates.join('\n\n')); process.exit(1); }
}

module.exports = {MISSION, dormir, jouer, lance, onglet};
