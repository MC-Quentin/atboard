// Le navigateur du propriétaire, de papier (docs/tester.md) : un onglet qui touche « Tester », patiente, charge l'app, et où le vrai pilote joue les vrais gestes
// contre le vrai service. Lancé par test_tester_bout.py : socket du service, parcours. Il rend en JSON ce que l'app a reçu et ce que l'onglet a montré.
//
// Ce qu'il ne prouve pas : ni mise en page, ni carte graphique, ni image réelle. Un vrai navigateur s'essaie à la main.
const assert = require('node:assert/strict'), http = require('node:http'), vm = require('node:vm');
const { navigateur } = require('./page_faux.cjs');

const [, , SOCKET, parcours = 'agent', SECRET = ''] = process.argv, PAGE = 'https://dev.example.org', APP = 'https://dev.example.org:8443', TEMOIN = '__Host-atboard_vue';
const COURTS = [['ANNONCE = 2000', 'ANNONCE = 60'], ['CALME = 1000', 'CALME = 40'], ['SUITE = 400', 'SUITE = 60'], ['GUET = 1500', 'GUET = 400'], ['BATTRE = 8000', 'BATTRE = 100'], ['CACHE = 60_000', 'CACHE = 300']];
const bocal = new Map([['sid', 'proprietaire-0123456789'], [TEMOIN, 'main']]), garde = new Map(), journal = { charges: [], recu: [], images: [], bandeaux: [], dits: [], adresses: [] };
const dormir = (ms) => new Promise((f) => { setTimeout(f, ms); });
const local = new Map(), retenue = { getItem: (k) => local.get(k) ?? null, setItem: (k, v) => local.set(k, String(v)) };
let page = null;

// ── Le réseau, et ce que nginx y ajoute ─────────────────────────────────────────────────────────

function demander(origine, chemin, { method = 'GET', headers = {}, body } = {}) {
  const entetes = { Cookie: [...bocal].map(([k, v]) => `${k}=${v}`).join('; '), ...headers, ...(method === 'POST' ? { Origin: origine } : { 'Sec-Fetch-Site': 'same-origin' }), ...(origine === APP ? { 'X-Atboard-Vue': bocal.get(TEMOIN) } : {}) };
  if (body !== undefined) entetes['Content-Length'] = Buffer.byteLength(body);
  return new Promise((ok, non) => {
    const r = http.request({ socketPath: SOCKET, path: chemin, method, headers: entetes, agent: false }, (rep) => {
      const lot = [];
      rep.on('data', (x) => lot.push(x));
      rep.on('end', () => {
        for (const c of rep.headers['set-cookie'] ?? []) { const [k, v] = c.split(';')[0].split('='); bocal.set(k, v); }
        const texte = Buffer.concat(lot).toString();
        ok({ status: rep.statusCode, ok: rep.statusCode < 300, text: async () => texte, json: async () => JSON.parse(texte) });
      });
    });
    r.on('error', non);
    r.end(body);
  });
}

// ── L'app : une carte, un bouton, un champ. La version de la tâche est plus lente, et se trompe. ─────

const HTML = `<html><head></head><body data-boite="0,0,390,844"><h1>Mon projet</h1><p id="dit">Au départ</p><canvas id="carte" data-boite="0,100,390,500"></canvas><button id="jouer" data-boite="20,620,120,44">Jouer</button>
  <input name="nom" type="text" data-boite="20,680,200,40"><input name="secret" type="password" value="motdepasse-tape" data-boite="20,730,200,40"><p id="echo"></p></body></html>`;
function app(f) {
  const { document, atboardLab } = f, $ = (s) => document.querySelector(s), neuve = bocal.get(TEMOIN) !== 'main';
  const noter = (quoi) => journal.recu.push(quoi), occuper = (ms) => { const fin = performance.now() + ms; while (performance.now() < fin); if (ms >= 50) f.longue(ms); };
  const dessiner = () => f.requestAnimationFrame(() => { $('#carte').dessin = 'carte'; setTimeout(() => { $('#carte').dessin = null; }, 0); }); // WebGL : lisible le temps de l'image
  f.addEventListener('resize', dessiner);
  dessiner();
  $('#jouer').addEventListener('click', (e) => {
    noter(['click', e.isTrusted === true]);
    atboardLab.suivre('construireCarte', () => occuper(neuve ? 180 : 4), 'carte');
    $('#dit').textContent = 'Partie lancée';
    if (neuve) f.signaler('error', { message: 'carte illisible', error: Object.assign(new Error('carte illisible'), { stack: 'Error: carte illisible\n at construireCarte' }) });
  });
  for (const type of ['pointerdown', 'pointermove', 'pointerup', 'wheel']) $('#carte').addEventListener(type, (e) => { if (type === 'pointerdown') $('#carte').setPointerCapture(e.pointerId); noter([type, Math.round(e.clientX), e.ctrlKey ? 'ctrl' : '']); });
  document.addEventListener('input', () => { $('#echo').textContent = `Bonjour ${$('[name=nom]').value}`; });
}

// ── Une page chargée ────────────────────────────────────────────────────────────────────────────

const boite = (e) => { const [x, y, l, h] = (e.getAttribute('data-boite') ?? '0,0,0,0').split(',').map(Number); return { x, y, left: x, top: y, right: x + l, bottom: y + h, width: l, height: h }; };
function toile(e) { // de quoi copier, dire si c'est uni, et sortir un « JPEG » qui n'en a que l'en-tête
  e.getContext = (sorte) => (sorte !== '2d' ? null : { setTransform() {}, fillRect() {}, drawImage(de) { e.dessin = de.dessin ?? e.dessin; },
    getImageData: () => ({ data: Uint8ClampedArray.from({ length: 24 * 24 * 4 }, (_, k) => (e.dessin ? (k * 7) % 251 : 0)) }) });
  for (const [k, v] of [['width', 300], ['height', 150]]) Object.defineProperty(e, k, { value: v, writable: true });
  e.toDataURL = (type = 'image/png') => `data:${type};base64,${Buffer.from([255, 216, 255, ...Buffer.from(String(e.dessin))]).toString('base64')}`;
  return e;
}

async function charger(adresse) {
  const avant = page, f = navigateur(HTML, adresse, true), { document } = f, E = document.createElement('div').constructor, zero = performance.now(), observateurs = [];
  if (avant) avant.partie = true;
  page = f;
  const vivant = (x) => (...a) => { if (!f.partie) x(...a); };
  const aller = (x) => { if (f.partie) return; f.dispatchEvent(new f.Event('pagehide')); f.partie = true; journal.adresses.push(String(x)); setTimeout(() => charger(String(x)).catch(rater), 5); };
  Object.assign(f.location, { reload: () => aller(f.location.href), replace: aller, assign: aller });
  Object.defineProperties(E.prototype, {
    getBoundingClientRect: { value() { return boite(this); }, configurable: true }, getClientRects: { value() { return boite(this).width ? [1] : []; }, configurable: true }, attributes: { get() { return [...this.attrs].map(([name, value]) => ({ name, value })); }, configurable: true },
    innerText: { get() { return this.childNodes.map((n) => (n.nodeType === 3 ? n.data : ['input', 'style'].includes(n.localName) ? '' : n.innerText)).join('\n'); }, configurable: true },
    attachShadow: { value() { return (this.ombre = document.createElement('div')); }, configurable: true }, insertBefore: { value(x, y) { this.pose([x], y); }, configurable: true }, clientWidth: { get() { return boite(this).width; }, configurable: true }, clientHeight: { get() { return boite(this).height; }, configurable: true },
  });
  f.HTMLInputElement = f.HTMLTextAreaElement = f.Element = E;
  const sous = (x, y) => document.dedans().filter((e) => { const b = boite(e); return b.width && x >= b.left && x < b.right && y >= b.top && y < b.bottom; }).reverse();
  const creer = document.createElement.bind(document);
  Object.assign(document, { readyState: 'complete', styleSheets: [], elementsFromPoint: sous, elementFromPoint: (x, y) => sous(x, y)[0] ?? null, createElement: (b) => (b === 'canvas' ? toile(creer(b)) : creer(b)), createElementNS: (_, b) => creer(b), getElementsByTagName: () => document.dedans() });
  toile(document.querySelector('#carte'));
  class PerformanceObserver {
    static supportedEntryTypes = ['longtask', 'resource', 'layout-shift'];
    constructor(g) { this.g = g; }
    observe({ type }) { this.type = type; observateurs.push(this); }
    takeRecords() { return []; }
    disconnect() { observateurs.splice(observateurs.indexOf(this), 1); }
  }
  f.longue = (ms) => { const fin = performance.now() - zero; setTimeout(() => { for (const o of observateurs.filter((x) => x.type === 'longtask')) o.g({ getEntries: () => [{ startTime: fin - ms, duration: ms }] }); }, 0); };
  const minuteur = (g, ms, ...a) => setTimeout(vivant(g), ms, ...a);
  f.signaler = (type, e) => f.dispatchEvent(Object.assign(new f.Event(type), e));
  const resources = [{ name: `${APP}/donnees.json?cle=SECRET`, startTime: 12, duration: 40, transferSize: 5000, responseStatus: 200, initiatorType: 'fetch' }];
  for (const nom of ['addEventListener', 'removeEventListener', 'dispatchEvent']) f[nom] = f[nom].bind(f); // un script les appelle sans dire sur quoi
  Object.assign(f, {
    top: f, PerformanceObserver, URL, structuredClone, BroadcastChannel: undefined, setTimeout: minuteur, clearTimeout, setInterval: (g, ms) => setInterval(vivant(g), ms), clearInterval, console, Uint8Array, devicePixelRatio: 2, scrollX: 0, crypto: require('node:crypto').webcrypto,
    localStorage: retenue, sessionStorage: { getItem: (k) => garde.get(k) ?? null, setItem: (k, v) => garde.set(k, String(v)), removeItem: (k) => garde.delete(k) }, getSelection: () => ({ selectAllChildren() {} }),
    PointerEvent: f.Event, WheelEvent: f.Event, InputEvent: f.Event, requestAnimationFrame: (g) => minuteur(() => g(performance.now() - zero), 8), performance: { now: () => performance.now() - zero, timeOrigin: performance.timeOrigin + zero, memory: { usedJSHeapSize: 40 << 20 }, measure() {}, clearMeasures() {}, setResourceTimingBufferSize() {},
      getEntriesByType: (t) => (t === 'resource' ? resources : t === 'navigation' ? [{ responseStart: 20, transferSize: 900 }] : []), getEntriesByName: () => [{ startTime: 90 }] },
    navigator: { userAgent: 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36', maxTouchPoints: 0, hardwareConcurrency: 8 },
    Image: class { set src(x) { journal.images.push(decodeURIComponent(x.slice(x.indexOf(',') + 1))); this.dessin = 'page'; minuteur(() => this.onload(), 1); } }, XMLSerializer: class { serializeToString(n) { return n.outerHTML; } },
    fetch: async (x, o) => { if (f.partie && !o?.keepalive) return new Promise(() => {}); const r = await demander(APP, new URL(x, APP).pathname, o); return f.partie ? new Promise(() => {}) : r; },
  });
  document.visibilityState = parcours === 'cache' ? 'hidden' : 'visible';
  document.execCommand = () => false;
  vm.createContext(f);

  const modules = new Map();
  const lier = (chemin) => { // chaque script vient du service, comme pour de vrai
    if (!modules.has(chemin)) modules.set(chemin, (async () => {
      const r = await demander(APP, chemin), de = (x) => new URL(x, APP + chemin).pathname;
      assert.equal(r.status, 200, chemin);
      let code = await r.text();
      if (chemin.startsWith('/__vue/tester/')) for (const [vrai, court] of COURTS) code = code.replace(vrai, court);
      return new vm.SourceTextModule(code, { context: f, identifier: chemin, importModuleDynamically: (x) => entier(de(x)) });
    })());
    return modules.get(chemin);
  };
  const entier = async (chemin) => { const m = await lier(chemin); if (m.status === 'unlinked') await m.link((x, de) => lier(new URL(x, APP + de.identifier).pathname)); if (m.status === 'linked') await m.evaluate(); return m; };
  const sonde = await demander(APP, '/__vue/lab/sonde.js');
  vm.runInContext(await sonde.text(), f, { importModuleDynamically: (x) => entier(x).catch(rater) });
  journal.charges.push([new URL(f.location.href).pathname, bocal.get(TEMOIN), f.location.href.includes('atboard-tester')]);
  app(f);
}

// ── Le propriétaire ─────────────────────────────────────────────────────────────────────────────

const ombre = () => page?.document.dedans().find((e) => e.ombre)?.ombre, bandeau = () => ombre()?.textContent ?? '';
const rater = (e) => { console.error(e); process.exit(1); };
async function jusque(quoi, dire) { for (const fin = Date.now() + 15_000; ; await dormir(15)) { const vu = await quoi(); if (vu) return vu; assert.ok(Date.now() < fin, `jamais : ${dire} ; ${JSON.stringify(journal)}`); } }

async function parcourir() {
  const sujet = parcours === 'main' ? 'main=1' : 'tache=ma-tache';
  if (parcours !== 'presse') await jusque(async () => (await (await demander(PAGE, '/__versions/tester/etat')).json()).demandes?.length, 'une demande');
  const r = await demander(PAGE, '/__versions/tester/ouvrir', { method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' }, body: sujet }), html = await r.text();
  const donnees = Object.fromEntries([...html.matchAll(/data-(\w+)="([^"]*)"/g)].map((m) => [m[1], m[2]])), ou = { set textContent(t) { journal.dits.push(t); } };
  journal.attente = html;
  const ouvert = await new Promise((ok) => { // la page d'attente, son vrai script
    demander(PAGE, '/__versions/tester/attente.js').then((x) => x.text()).then((code) => vm.runInNewContext(code.replace('PAS = 2000', 'PAS = 30'), {
      document: { currentScript: { dataset: donnees }, getElementById: () => ou }, setTimeout, location: { replace: ok }, fetch: (x, o) => demander(PAGE, x, o) }));
  });
  await charger(ouvert);
  await jusque(bandeau, 'le bandeau');
  if (parcours === 'arreter') {
    await jusque(() => journal.recu.length, 'un geste');
    ombre().querySelector('button').click();
  }
  if (parcours === 'fermer') { await jusque(() => journal.recu.length, 'un geste'); page.dispatchEvent(new page.Event('pagehide')); page.partie = true; await dormir(300); } // le temps que sa dernière demande parte
  const suivre = setInterval(() => { const b = bandeau(); if (b && journal.bandeaux.at(-1) !== b) journal.bandeaux.push(b); }, 5);
  if (parcours !== 'fermer') await jusque(() => bandeau().startsWith('Test fini'), 'la fin');
  clearInterval(suivre);
  if (bandeau() && journal.bandeaux.at(-1) !== bandeau()) journal.bandeaux.push(bandeau()); // le dernier, que le minuteur a pu manquer
  journal.garde = [...garde.values()].join();
  journal.saisi = JSON.stringify([...garde]).includes(SECRET || '\0');
  console.log(JSON.stringify(journal));
  process.exit(0);
}
parcourir().catch(rater);
