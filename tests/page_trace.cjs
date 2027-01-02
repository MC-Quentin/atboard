// Les profils en tête du Lab (page/js/labtrace.js) : en enregistrer un sur une machine jumelée, en importer un, ouvrir ceux qui sont gardés, et ce qui se dit
// sur un appareil qui ne peut pas. Lancé par test_traces.py.
const path = require('path'), zlib = require('zlib'), { finir, ouvrir, rendre, souffle } = require('./page_faux.cjs');
const projet = require('./page_donnees.cjs'), page = path.resolve(process.argv[2]), parcours = process.argv[3], recus = [], envois = [], gardees = [];
let regards = 0;
const vite = globalThis.setTimeout;
globalThis.setTimeout = (f, ms, ...a) => vite(f, Math.min(ms || 0, 10), ...a);
const MAC = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/150.0.0.0 Safari/537.36', IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.2 Mobile/15E148 Safari/604.1';
const une = { id: 'a', nom: '<img src=x>', origine: 'import', octets: 3_200_000, t: 1_767_603_600, coupee: true, reference: false, version: 'main', conditions: ['version main (1a2b3c4d)', 'machine inconnue'], ouvrir: '/__versions/lab/afficheur/from-url/x/' };
const etat = { cibles: [], scenarios: {}, releves: [], references: {}, machine: {}, mission: {}, demandes: [], minutes: 60, traces: [], afficheur: '', choix: { versions: ['main', 'tri'], seule: '' }, anciens: { sessions: 2, profils: 1 } };
const deuxieme = { ...une, id: 'b', nom: 'autre', coupee: false, reference: true };
const enreg = { machines: [{ id: 'm', nom: 'Portable', manque: parcours === 'absente' ? 'elle est hors ligne' : '' }], duree: 60, passe: 0, etape: '', machine: 'Portable', version: '', erreur: '', trace: null, avertissements: [] };

async function repondre(url, opts) {
  const route = url.split('/__versions/')[1] || url;
  if (route === 'joindre/~lab-trace') { recus.push([route, opts.headers['X-atboard-Nom'], opts.headers['X-atboard-Version'], zlib.gunzipSync(Buffer.from(await opts.body.arrayBuffer())).toString()]); etat.traces = [une]; return rendre({ trace: une }); }
  if (url === '/traitements.json') return rendre(projet.traitements());
  if (route === 'donnees') return rendre(projet.comptes());
  if (route === 'lab/etat') return rendre(etat);
  if (route === 'lab/trace-reference') { gardees.push(JSON.parse(opts.body)); return rendre({ trace: une }); }
  if (route.startsWith('navigateur/')) {
    const geste = route.slice(11);
    if (geste !== 'etat') envois.push(geste === 'ouvrir' ? [geste, JSON.parse(opts.body).version] : geste);
    if (geste === 'ouvrir') { if (parcours === 'refus') return rendre({ erreur: 'un autre travail s\'en sert' }, 409); Object.assign(enreg, { etape: 'prepare', version: 'tri (1a2b3c4d)', apercu: 'construction' }); } else if (geste === 'commencer') enreg.etape = 'depart';
    else if (geste === 'arreter') enreg.etape = 'range';
    else if (enreg.etape === 'prepare') { if (++regards > 3) enreg.etape = 'ouvre'; } else if (enreg.etape === 'ouvre') enreg.etape = 'ouverte';
    else if (enreg.etape === 'depart') enreg.etape = 'enregistre';
    else if (enreg.etape === 'enregistre') enreg.passe += 1;
    else if (enreg.etape === 'range') { Object.assign(enreg, { etape: 'ouverte', trace: une, avertissements: ['sa fin manque'] }); etat.traces = [une, deuxieme]; }
    return rendre({ ...enreg });
  }
  return rendre({});
}

finir(async () => {
  const jumelee = !['seul', 'iphone'].includes(parcours);
  const { window, $, clic, module } = await ouvrir(page, repondre, { installation: (I) => { I.modules.lab = true; I.modules.jumelage = jumelee; } });
  window.navigator = { userAgent: parcours === 'iphone' ? IPHONE : MAC, maxTouchPoints: 0 };
  const texte = (s) => { const el = $(s); return el ? el.textContent.replace(/[\s\u00a0\u202f]+/g, ' ').trim() : ''; };
  const jusqua = async (vrai) => { for (let i = 0; i < 600 && !vrai(); i++) await souffle(); if (!vrai()) throw new Error(`jamais : ${vrai}\n${texte('#lab-accueil')}`); };
  await jusqua(() => !$('#content').hidden);
  await module('lab');
  [...window.document.head.querySelectorAll('link')].at(-1).dispatchEvent(new window.Event('load'));
  await clic('#lab');
  await jusqua(() => $('.enregistrer') && $('#lab-traces'));
  await souffle(30);
  const vu = { tete: texte('.enregistrer'), liste: texte('#lab-traces'), rapide: [$('#lab-rapide').open === true, texte('#lab-rapide')] };
  if (parcours === 'iphone') { await clic('[data-lab="rapide"]'); return { ...vu, ouverte: $('#lab-rapide').open === true }; }
  if (parcours === 'absente') return { ...vu, dit: texte('#lab-accueil') };
  if (parcours === 'refus') { await clic('[data-geste="ouvrir"]'); await jusqua(() => $('.prudence')); return { ...vu, dit: texte('.prudence') }; }
  const choisir = (s, v) => { const el = $(s); el.value = v; el.dispatchEvent(new window.Event('change', { bubbles: true })); };
  const options = (s) => [...$(s).querySelectorAll('option')].map((o) => o.getAttribute('value'));
  if (parcours === 'seul') {
    vu.choix = options('#lab-version-import');
    const brut = Buffer.from('{"traceEvents":[]}');
    for (const [nom, octets] of [['é.json', brut], ['b.json.gz', zlib.gzipSync(brut)]]) {
      if (nom !== 'é.json') choisir('#lab-version-import', 'tri');
      const champ = $('#lab-trace');
      Object.defineProperty(champ, 'files', { value: [Object.assign(new Blob([octets]), { name: nom })], configurable: true });
      Object.defineProperty(champ, 'value', { value: '', writable: true, configurable: true });
      champ.dispatchEvent(new window.Event('change', { bubbles: true }));
      await jusqua(() => recus.length === (nom === 'é.json' ? 1 : 2));
      await souffle(30);
    }
    const a = $('.profil a');
    Object.assign(vu, { recus, lien: a.getAttribute('href'), images: window.document.querySelectorAll('#lab-accueil img').length, garde: texte('#lab-traces') });
    etat.afficheur = 'pas là';
    await clic('[data-lab="effacerTrace"]');
    vu.demande = texte('[data-lab="effacerTrace"]');
    return vu;
  }
  const etapes = [];
  vu.choix = options('#lab-version');
  choisir('#lab-version', 'tri');
  await clic('[data-geste="ouvrir"]');
  await jusqua(() => /se prépare/.test(texte('.enregistrer')));
  vu.prepare = texte('.enregistrer');
  await jusqua(() => $('[data-geste="commencer"]'));
  etapes.push(texte('.enregistrer'));
  await clic('[data-geste="commencer"]');
  await jusqua(() => /Enregistre : [2-9] s/.test(texte('.enregistrer')));
  etapes.push(texte('.enregistrer'));
  await clic('[data-geste="arreter"]');
  await jusqua(() => $('.profil'));
  await jusqua(() => $('#lab-avant'));
  const paire = () => [...window.document.querySelectorAll('#lab-traces a')].map((a) => a.getAttribute('href')).filter((x) => x.includes('trace-comparer'));
  const paires = [paire()[0]];
  choisir('#lab-apres', 'b');
  await souffle(30);
  paires.push(paire()[0]);
  await clic('[data-lab="garderTrace"]');
  await jusqua(() => gardees.length);
  return { ...vu, paires, gardees, etapes, envois, fin: texte('.enregistrer'), attention: texte('.prudence'), garde: texte('#lab-traces') };
});
