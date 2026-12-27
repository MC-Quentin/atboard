// La page s'ouvre alors qu'un de ses fichiers est refusé (index.html, le secours). Ici, le chargement d'un navigateur : les fichiers viennent
// du vrai service, par sa socket ; un module n'est demandé qu'une fois par adresse, une adresse refusée le reste, et main.js ne démarre que si
// tous ses imports sont là. Lancé par test_page_secours.py : socket, {fichier: nombre de refus}. Les minuteries vont cent fois plus vite.
const VITE = 100, attendre = setTimeout;
globalThis.setTimeout = (f, ms = 0, ...a) => attendre(f, ms / VITE, ...a);
const http = require('http'), vm = require('vm'), { finir, navigateur, rendre } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const socketPath = process.argv[2], refus = JSON.parse(process.argv[3]), demandes = [], evalues = [], modules = new Map(), agent = new http.Agent({ keepAlive: false });
const pause = (ms) => new Promise((ok) => attendre(ok, ms)), fichier = (url) => url.split('/').pop();

const lire = (chemin) => new Promise((ok, non) => http.get({ socketPath, path: chemin, agent }, (r) => {
  let corps = '';
  r.setEncoding('utf8').on('data', (x) => { corps += x; }).on('end', () => ok({ status: r.statusCode, corps, garde: r.headers['cache-control'] }));
}).on('error', non));

async function demander(url) { // son texte, ou null
  const nom = fichier(url);
  demandes.push(url);
  if (refus[nom] > 0) { refus[nom] -= 1; return null; }
  const r = await lire(new URL(url).pathname);
  return r.status === 200 ? r.corps : null;
}
const module_ = (url) => { // une adresse, un module : celui-ci, ou null pour toujours
  if (!modules.has(url)) modules.set(url, demander(url).then((texte) => (texte === null ? null : new vm.SourceTextModule(`${texte}\n;globalThis.evalue(import.meta.url);`, { identifier: url, initializeImportMeta: (m) => { m.url = url; } }))));
  return modules.get(url);
};
async function graphe(url, vus = new Set()) { // tous les imports sont-ils là ?
  if (vus.has(url)) return true;
  vus.add(url);
  const m = await module_(url);
  if (!m) return false;
  return (await Promise.all((m.dependencySpecifiers ?? m.moduleRequests.map((x) => x.specifier)).map((x) => graphe(new URL(x, url).href, vus)))).every(Boolean);
}

finir(async () => {
  const html = (await lire('/')).corps, window = navigateur(html, undefined, true), { document } = window, $ = (s) => document.querySelector(s);
  const donnees = projet.donnees(), dire = (el, type) => el.dispatchEvent(new window.Event(type)), vus = new Set();
  let recharges = 0, encours = 0, calme = 0;
  donnees.page = /\/page\/([0-9a-f]{12})\//.exec(html)[1]; // la version que le service dit servir : celle de index.html
  donnees.outil = { etat: 'a_jour', date: Date.now() / 1000 };
  globalThis.evalue = (url) => evalues.push(url);
  globalThis.fetch = async (url) => rendre(url.endsWith('/donnees') ? donnees : {});
  window.location.reload = () => { recharges += 1; };
  vm.runInThisContext($('script:not([src])').textContent);
  const charger = async (el) => {
    if (el.localName === 'link') return dire(el, (el.getAttribute('rel') === 'stylesheet' ? await demander(el.href) : await module_(el.href)) === null ? 'error' : 'load');
    const url = new URL(el.src, window.location.href).href;
    if (!(await graphe(url))) return dire(el, 'error');
    const m = await module_(url);
    await m.link((x, de) => module_(new URL(x, de.identifier).href));
    await m.evaluate();
    return dire(el, 'load');
  };
  // Ce que la page ajoute se charge aussi ; fini quand plus rien ne vient, bien après le dernier essai du secours.
  for (; calme < 40; calme += 1) {
    for (const el of document.querySelectorAll('script[src],link[rel="stylesheet"],link[rel="modulepreload"]')) {
      if (vus.has(el)) continue;
      vus.add(el);
      encours += 1;
      charger(el).finally(() => { encours -= 1; });
    }
    if (encours) calme = 0;
    await pause(5);
  }
  const bouton = $('#state button'), noms = evalues.map(fichier);
  const vu = { etat: $('#state').textContent, contenu: !$('#content').hidden, essais: Object.fromEntries(Object.keys(refus).map((nom) => [nom, demandes.filter((url) => fichier(url) === nom)])),
    evalues: noms.length, doubles: noms.filter((nom, i) => noms.indexOf(nom) !== i), recharges, perimee: !!$('#outil [data-act="neuve"]'),
    feuilles: document.querySelectorAll('link[rel="stylesheet"]').map((el) => fichier(el.href)) };
  if (bouton) bouton.click();
  return { ...vu, touche: recharges };
});
