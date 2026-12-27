// La sonde du Lab (atboard/lab/sonde.js) dans un navigateur de papier : ce qu'elle demande, ce qu'elle rend, quand elle s'arrête.
// node tests/lab_sonde.cjs   (lancé par tests/test_lab_page.py). Un vrai navigateur s'essaie à la main.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

let CODE = fs.readFileSync(path.join(__dirname, '../atboard/lab/sonde.js'), 'utf8');
for (const [vrai, court] of [['RYTHME = 5000', 'RYTHME = 120'], ['REBOURS = 5,', 'REBOURS = 0.15,'], ['JOUEUR = 10_000', 'JOUEUR = 300']]) { // ses attentes, en plus court
  assert.ok(CODE.includes(vrai), vrai);
  CODE = CODE.replace(vrai, court);
}
const dormir = ms => new Promise(f => { setTimeout(f, ms); });
const MISSION = {id: 'm1', cible: "L'app", scenario: 'repos', titre: 'Au repos', consigne: "N'y touche pas.", sans_gestes: true, recharge: false, protocole: {chauffe: 0, duree: 0.1, passages: 2}};

class Noeud {
  constructor() { this.enfants = []; this.ecoute = {}; this.textContent = ''; }
  setAttribute() {}
  append(...l) { for (const x of l) { x.parent = this; this.enfants.push(x); } }
  remove() { this.parent.enfants = this.parent.enfants.filter(x => x !== this); }
  attachShadow() { return this.ombre = new Noeud(); }
  addEventListener(type, f) { this.ecoute[type] = f; }
  tout() { return [this, ...this.enfants.flatMap(x => x.tout()), ...(this.ombre?.tout() ?? [])]; }
}

// Un onglet. `mission` : ce qui attend ; `garde` : ce que l'onglet a retenu d'une page à l'autre ; `refus` : l'adresse à laquelle le service dit 409.
// `pret`, `ailleurs` : ce que le service dit de cet appareil et des autres versions ; `suivants` : les jetons des étapes suivantes d'une suite.
function onglet({pret = null, ailleurs = null, suivants = [], mission = null, garde = new Map(), refus = '', types = ['longtask', 'layout-shift', 'resource', 'event', 'largest-contentful-paint'], ressources = [], recherche = '?jeton=SECRET', visible = true} = {}) {
  const envois = [], ecoutes = {}, racine = new Noeud(), observateurs = [];
  const ecouter = (type, f) => { (ecoutes[type] ??= new Set()).add(f); }, taire = (type, f) => ecoutes[type]?.delete(f);
  const page = {envois, racine, garde, recharges: 0, allees: []};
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
    document, console: {error() {}}, URL, AbortController, setTimeout, clearTimeout, PerformanceObserver, innerWidth: 390, innerHeight: 844, devicePixelRatio: 3,
    PerformanceEventTiming: class { get interactionId() { return 0; } },
    performance: {now: () => performance.now(), getEntriesByType: t => ressources.filter(e => e.entryType === t), getEntriesByName: n => ressources.filter(e => e.name === n), setResourceTimingBufferSize() {}},
    navigator: {userAgent: 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.2 Mobile/15E148 Safari/604.1', maxTouchPoints: 5},
    location: {pathname: '/clients/42', href: `https://dev.example.org:8443/clients/42${recherche}`, origin: 'https://dev.example.org:8443', reload() { page.recharges++; }, assign(x) { page.allees.push(x); }},
    localStorage: memoire(new Map()), sessionStorage: memoire(garde), crypto: require('node:crypto').webcrypto,
    requestAnimationFrame: f => setTimeout(() => f(performance.now()), 4), addEventListener: ecouter, removeEventListener: taire,
    async fetch(adresse, {method = 'GET', body} = {}) {
      const quoi = adresse.replace('/__vue/lab/', ''), corps = body && JSON.parse(body);
      envois.push({quoi, method, corps});
      if (quoi === refus) return {ok: false, status: 409};
      return {ok: true, status: 200, json: async () => quoi.startsWith('mission') ? {mission: page.finie ? null : mission, pret: page.plus ? null : pret, ailleurs} : quoi === 'prendre' ? {jeton: 'J'.repeat(32)}
        : quoi === 'fini' ? (page.plus = true, {}) : quoi === 'releve' || quoi === 'renoncer' ? (page.finie = !suivants.length, {suivant: suivants.shift() ?? null}) : {}};
    },
  };
  contexte.window = contexte.top = contexte.globalThis = contexte;
  vm.runInNewContext(CODE, contexte);
  return Object.assign(page, {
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

const CAS = {
  async 'sans mesure demandée, elle ne pose qu’une question et ne montre rien'() {
    const o = onglet();
    await dormir(400);
    assert.deepEqual(o.envois.map(e => e.quoi), ['mission?suite=1&page=%2Fclients%2F42']);
    assert.equal(o.bandeau(), '');
    o.lab.mesure('temps_gpu', 3);
    let vue = null;
    o.contexte.requestAnimationFrame(t => { vue = t; });
    await dormir(20);
    assert.ok(vue > 0); // l'app dessine comme avant
    o.cacher(true); o.cacher(false);
    await dormir(10);
    assert.equal(o.envois.length, 2); // redevenue visible : la même question, une fois
  },
  async 'elle ne commence rien sans accord'() {
    const o = onglet({mission: MISSION});
    await dormir(300);
    assert.match(o.bandeau(), /Au repos|au repos/);
    assert.equal(o.recus('prendre').length, 0);
    o.toucher('Refuser');
    assert.deepEqual(o.recus('renoncer'), [{id: 'm1', raison: 'refus'}]);
    assert.equal(o.bandeau(), '');
  },
  async 'un relevé : des nombres, jamais une adresse entière ni un texte de la page'() {
    const o = await lance({mission: MISSION});
    await o.jusque('etape');
    for (let k = 0; k < 40 && !o.recus('releve').length; k++) {
      o.signaler('resource', {name: 'https://dev.example.org:8443/js/app.js?cle=SECRET', initiatorType: 'script', transferSize: 1000, encodedBodySize: 900}, {name: 'https://example.com/SECRET.png', initiatorType: 'img', transferSize: 0, encodedBodySize: 0},
        {name: 'https://dev.example.org:8443/__vue/lab/etape', initiatorType: 'fetch', transferSize: 500, encodedBodySize: 1});
      o.lab.mesure('temps_gpu', 4, {unite: 'ms', sens: 'moins'});
      o.contexte.requestAnimationFrame(() => {});
      await dormir(20);
    }
    const r = await o.jusque('releve'), [p] = r.passages;
    assert.equal(r.jeton, 'J'.repeat(32));
    assert.equal(r.passages.length, 2);
    assert.equal(p.mesures.octets, p.mesures.octets_script);
    assert.equal(p.mesures.octets, p.mesures.requetes / 2); // les siennes ne comptent pas
    assert.equal(p.muettes, p.mesures.requetes / 2);
    assert.ok(p.mesures.images_app > 0);
    assert.equal(p.mesures.elements, 41); // sans le bandeau
    assert.equal(p.mesures.cadence, undefined); // au repos, elle ne réveille pas la page pour compter
    assert.equal(p.absents.inp, 'aucun_geste');
    assert.deepEqual(r.ajoutees.temps_gpu, {unite: 'ms', sens: 'moins', valeurs: [4, 4]});
    assert.ok(r.cout >= 0);
    assert.deepEqual([r.conditions.systeme, r.conditions.navigateur, r.conditions.version, r.conditions.page], ['iphone', 'safari', 26, '/clients/42']);
    assert.doesNotMatch(JSON.stringify(o.envois), /SECRET/);
    await dormir(20);
    assert.match(o.bandeau(), /relevé rendu/);
  },
  async 'la fluidité et les gestes, quand on s’en sert'() {
    const o = await lance({mission: {...MISSION, scenario: 'usage', sans_gestes: false, protocole: {chauffe: 0, duree: 0.25, passages: 1}}});
    await o.jusque('etape');
    await dormir(40);
    o.evenement('pointerdown'); // permis ici
    o.signaler('event', {interactionId: 7, duration: 48}, {interactionId: 7, duration: 120}, {interactionId: 9, duration: 16}, {interactionId: 0, duration: 900});
    o.signaler('longtask', {duration: 60});
    o.signaler('layout-shift', {value: 0.1, hadRecentInput: false}, {value: 0.05, hadRecentInput: false}, {value: 9, hadRecentInput: true});
    const {mesures} = (await o.jusque('releve')).passages[0];
    assert.equal(mesures.inp, 120);
    assert.ok(Math.abs(mesures.cls - 0.15) < 1e-9);
    assert.ok(mesures.cadence > 20 && mesures.image_p95 > 0 && mesures.fil_bloque > 0);
  },
  async 'ce que le navigateur ne sait pas dire n’a pas de chiffre'() {
    const o = await lance({mission: {...MISSION, sans_gestes: false}, types: []});
    const {mesures} = (await o.jusque('releve')).passages[0];
    for (const nom of ['fil_bloque', 'taches_longues', 'inp', 'cls', 'memoire_js', 'octets', 'requetes', 'pression']) assert.ok(mesures[nom] === undefined || mesures[nom] === null, nom);
  },
  async 'touchée au repos, elle refait le passage trois fois puis renonce'() {
    const o = await lance({mission: MISSION});
    const tape = setInterval(() => o.evenement('pointerdown', {target: {}}), 20);
    try { assert.deepEqual(await o.jusque('renoncer'), {jeton: 'J'.repeat(32), raison: 'geste'}); } finally { clearInterval(tape); }
    assert.equal(o.recus('etape').length, 4);
    assert.equal(o.recus('releve').length, 0);
  },
  async 'cachée, elle attend de revenir et refait le passage'() {
    const o = await lance({mission: {...MISSION, protocole: {chauffe: 0, duree: 0.3, passages: 1}}});
    await o.jusque('etape');
    await dormir(30);
    o.cacher(true);
    await dormir(400);
    assert.equal(o.recus('etape').length, 1);
    o.cacher(false);
    assert.equal((await o.jusque('releve')).refaits, 1);
  },
  async 'arrêtée ailleurs, elle s’arrête sans rien rendre'() {
    const o = await lance({mission: MISSION, refus: 'etape'});
    await o.jusque('etape');
    await dormir(50);
    assert.match(o.bandeau(), /mesure arrêtée/);
    assert.equal(o.recus('releve').length + o.recus('renoncer').length, 0);
  },
  async 'Échap ou le bouton l’arrête en route'() {
    for (const arret of [o => o.evenement('keydown', {key: 'Escape'}), o => o.toucher('Arrêter')]) {
      const o = await lance({mission: {...MISSION, sans_gestes: false, protocole: {chauffe: 0, duree: 30, passages: 3}}});
      await o.jusque('etape');
      await dormir(20);
      arret(o);
      assert.equal((await o.jusque('renoncer')).raison, 'arret');
    }
  },
  async 'l’app joue son scénario, et son échec est celui de la mesure'() {
    const mission = {...MISSION, scenario: 'defilement', sans_gestes: false}, joues = [];
    const bon = onglet({mission}), casse = onglet({mission});
    bon.lab.scenario('defilement', async ({secondes, signal}) => { while (!signal.aborted) await dormir(5); joues.push(secondes); });
    casse.lab.scenario('defilement', async () => { throw new Error('SECRET'); });
    await dormir(10);
    bon.toucher('Commencer'); casse.toucher('Commencer');
    await bon.jusque('releve');
    assert.deepEqual(joues, [0, 0.1, 0.1]);
    assert.equal((await casse.jusque('renoncer')).raison, 'scenario');
    assert.doesNotMatch(JSON.stringify(casse.envois), /SECRET/);
  },
  async 'au chargement, elle recharge la page à chaque passage et se souvient d’où elle en est'() {
    const mission = {...MISSION, scenario: 'chargement', recharge: true, protocole: {chauffe: 5, duree: 1, passages: 2}}, garde = new Map();
    const ressources = [{entryType: 'navigation', name: 'https://dev.example.org:8443/', startTime: 0, responseStart: 120, transferSize: 3000, encodedBodySize: 2900}, {entryType: 'paint', name: 'first-contentful-paint', startTime: 300},
      {entryType: 'largest-contentful-paint', startTime: 400, element: null}, {entryType: 'largest-contentful-paint', startTime: 1e9, element: null}];
    let o = await lance({mission, garde, ressources}), pages = 0;
    for (; !o.recus('releve').length; pages++) {
      assert.ok(pages < 4);
      const fin = Date.now() + 6000;
      while (!o.recharges && !o.recus('releve').length) { assert.ok(Date.now() < fin, JSON.stringify(o.envois)); await dormir(5); }
      if (o.recharges) o = onglet({mission, garde, ressources});
    }
    assert.equal(pages, 4); // celle du bouton, celle qui remplit le cache, les deux passages
    const {passages} = o.recus('releve')[0];
    assert.equal(passages.length, 2);
    assert.deepEqual([passages[0].mesures.ttfb, passages[0].mesures.fcp, passages[0].mesures.lcp, passages[0].mesures.octets], [120, 300, 400, 3]);
    assert.equal(garde.size, 0); // rien ne reste dans l'onglet
  },
  async 'une suite : chaque étape part d’un chargement neuf, avec son jeton, et celle qui manque n’arrête pas les autres'() {
    const etape = (scenario, plus = {}) => ({scenario, titre: 'Au repos', consigne: '', sans_gestes: true, recharge: false, protocole: {chauffe: 0, duree: 0.05, passages: 1}, ...plus}), garde = new Map();
    const etapes = [etape('repos'), etape('inconnu', {sans_gestes: false}), etape('defilement', {sans_gestes: false})], suivants = ['DEUX', 'TROIS'];
    const mission = {id: 'm1', cible: "L'app", ...etapes[0], etapes, suite: true, chemin: '/', pour: 'tri (1a2b3c4d)', secondes: 100}, envois = [], arrivees = [];
    let o = onglet({mission, garde, suivants});
    await dormir(10);
    assert.match(o.bandeau(), /tri \(1a2b3c4d\), suite rapide/);
    o.toucher('Commencer');
    for (let tour = 0; tour < 3; tour++) {
      for (let k = 0; k < 400 && !o.allees.length; k++) await dormir(5);
      arrivees.push(...o.allees);
      envois.push(...o.envois);
      o = onglet({mission, garde, suivants});
      o.lab.scenario('defilement', async ({signal}) => { while (!signal.aborted) await dormir(5); });
    }
    await o.jusque('releve');
    await dormir(30);
    envois.push(...o.envois);
    assert.deepEqual(arrivees, ['/', '/', '/']);
    assert.deepEqual(envois.filter(e => ['prendre', 'releve', 'renoncer'].includes(e.quoi)).map(e => [e.quoi, e.corps.jeton, e.corps.raison]),
      [['prendre', undefined, undefined], ['releve', 'J'.repeat(32), undefined], ['renoncer', 'DEUX', 'sans_joueur'], ['releve', 'TROIS', undefined]]);
    assert.match(o.bandeau(), /relevé rendu/);
    assert.equal(garde.size, 0);
  },
  async 'un appareil prêt commence seul, redemande, et s’arrête d’un toucher'() {
    const o = onglet({mission: MISSION, pret: 4102444800});
    await dormir(40);
    assert.match(o.bandeau(), /Commence dans/);
    assert.equal(o.recus('prendre').length, 0); // le temps de dire non
    await o.jusque('releve');
    await dormir(1800);
    assert.match(o.bandeau(), /prêt à mesurer jusqu'à/);
    o.toucher('Arrêter');
    await dormir(200);
    assert.deepEqual([o.recus('fini').length, o.bandeau()], [1, '']);
    const avant = o.envois.length;
    await dormir(400);
    assert.equal(o.envois.length, avant); // plus rien ne se demande
  },
  async 'dire non pendant le compte à rebours : rien ne commence'() {
    const o = onglet({mission: MISSION, pret: 4102444800});
    await dormir(40);
    o.toucher('Arrêter');
    await dormir(400);
    assert.deepEqual([o.recus('prendre').length, o.recus('fini').length], [0, 1]);
    assert.match(o.bandeau(), /Commencer/); // la demande attend toujours, à la main
  },
  async 'un scénario qu’il faut jouer à la main ne commence pas seul'() {
    const o = onglet({mission: {...MISSION, scenario: 'usage', sans_gestes: false}, pret: 4102444800});
    await dormir(400);
    assert.equal(o.recus('prendre').length, 0);
    assert.match(o.bandeau(), /Commencer/);
  },
  async 'une autre version attend : un appareil prêt y va par la page d’Atboard, un autre n’en voit rien'() {
    const ailleurs = 'https://dev.example.org/#lab=suite', prete = onglet({pret: 4102444800, ailleurs}), libre = onglet({ailleurs});
    await dormir(40);
    assert.match(prete.bandeau(), /une autre version attend/);
    await dormir(400);
    assert.deepEqual([prete.allees, libre.allees, libre.bandeau()], [[ailleurs], [], '']);
  },
  async 'une mesure trop vieille ne se reprend pas'() {
    const garde = new Map([['atboard-lab', JSON.stringify({mission: MISSION, jeton: 'x', passages: [], refaits: 0, limite: Date.now() - 1})]]), o = onglet({garde});
    await dormir(20);
    assert.deepEqual(o.envois.map(e => e.method), ['GET']);
    assert.equal(garde.size, 0);
  },
};

(async () => {
  const faits = await Promise.allSettled(Object.values(CAS).map(f => f()));
  const rates = faits.flatMap((r, k) => r.status === 'rejected' ? [`✗ ${Object.keys(CAS)[k]}\n${r.reason.stack}`] : []);
  if (rates.length) { console.error(rates.join('\n\n')); process.exit(1); }
  console.log(`${faits.length} cas`);
  process.exit(0);
})();
