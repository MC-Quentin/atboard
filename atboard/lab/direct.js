// Une session en direct (docs/lab.md, « Se servir de l'app ») : on se sert de l'app, et ce que chaque geste coûte s'enregistre à mesure. Chargé
// par la sonde quand une session commence, et par chaque page de l'app tant qu'elle dure.
//
// L'enregistrement est une suite de moments : un geste et ce qui le suit, un changement d'écran, une étape, ou rien. Chacun a ses chiffres, seconde
// par seconde, et son arbre (profileur.js). Ils partent par morceaux, toutes les quelques secondes, et quand personne ne touche l'écran : une app qui
// se ferme n'en perd que le dernier, et l'envoi ne tombe pas au milieu d'un geste. D'un geste, rien
// ne se lit que sa sorte et le nom que le code de l'app donne à l'élément : ni texte, ni touche, ni position, ni nombre de frappes.
import { conditions } from './appareil.js';
import { dans, veiller } from './fil.js';
import { abandonner, arbresDe, calibrer, declaree, desIntervalles, desPiles, ouvrir, plier, ranger, recolter, us } from './profileur.js';

const MOMENT = 10_000, CALME = 2000, SUITE = 1000; // ms : un moment au plus ; sans geste, il finit ; le même geste repris avant ne fait qu'un
const MORCEAU = 5000, TARD = 300; // ms : un morceau part à la fin du moment qui passe cet âge ; ce que le navigateur met à signaler ce qui vient d'avoir lieu
const PATIENCE = 4000, REPIT = 400, TRANCHE = 1000; // ms : ce qu'un morceau attend au plus la fin d'un geste ; sans rien toucher, elle est là ; le pas de la trame
const BORNE = 30 * 60_000; // ms : au-delà, la session s'arrête d'elle-même
const LONGUE = 50, LENTE = 25, ECRAN = 1000 / 60; // ms : une image longue ; une image en retard ; ce qu'elle aurait pris à 60 par seconde
const NOEUDS = 250, NOEUDS_VITE = 60, VITE = 40_000; // par moment ; quand la page s'en va, où un envoi est borné par le navigateur
const ESSAIS = 4, EN_ATTENTE = 6, CAUSES = 3, GLISSE = 10;
const MOI = 'La sonde du Lab', CONTINUS = ['toucher', 'defiler', 'glisser', 'pincer', 'saisir', 'clavier'];
const DOIGTS = ['toucher', 'defiler', 'glisser', 'pincer']; // sur le même élément, ce sont les temps d'un même geste

const somme = l => l.reduce((a, b) => a + b, 0);

// De l'élément touché, ce que le code de l'app en dit, et rien de ce qu'il affiche. `data-atboard-muet` : rien du tout.
function designer(cible) {
  const connu = cible?.closest?.('button,a,input,select,textarea,summary,label,canvas,[role],[data-atboard-nom]'), e = connu ?? cible;
  if (!e?.tagName || e.closest?.('[data-atboard-muet]')) return {sorte: '', id: '', nom: ''};
  return {sorte: connu ? (e.getAttribute?.('role') || e.tagName).toLowerCase().slice(0, 40) : '', // « div » ne dit rien à personne
     id: String(e.id ?? '').slice(0, 60), nom: (e.getAttribute?.('data-atboard-nom') ?? '').slice(0, 80)};
}

// ── Le bandeau : il reste petit, se déplace, et ne bouge pas de lui-même ──────────────────────

function pastille(f) {
  const d = f.document, faire = (type, style, texte = '') => Object.assign(d.createElement(type), {textContent: texte, style});
  const hote = faire('div', ''), ombre = hote.attachShadow({mode: 'closed'});
  let boite = null, haut = false;
  const placer = () => { hote.style = `all:initial;position:fixed;z-index:2147483647;left:0;right:0;${haut ? 'top' : 'bottom'}:0;pointer-events:none`; };
  return {
    hote,
    get haut() { return haut; },
    dire({titre, detail = '', boutons = [], enHaut = haut}) {
      boite?.remove();
      haut = enHaut;
      placer();
      boite = faire('div', 'box-sizing:border-box;width:fit-content;max-width:min(460px,calc(100% - 16px));margin:calc(8px + env(safe-area-inset-top)) auto calc(8px + env(safe-area-inset-bottom));padding:6px 6px 6px 14px;'
        + 'border-radius:14px;background:#17191d;color:#f3f4f6;border:1px solid #3a3f47;font:15px/1.35 system-ui,sans-serif;pointer-events:auto;display:flex;flex-wrap:wrap;align-items:center;gap:6px 10px');
      for (const [nom, x] of [['role', 'region'], ['aria-label', 'Lab'], ['aria-live', 'polite']]) boite.setAttribute(nom, x);
      const dit = faire('div', 'flex:1 1 auto;min-width:0;padding:4px 0;overflow-wrap:anywhere');
      dit.append(faire('div', 'font-weight:600', titre));
      if (detail) dit.append(faire('div', 'color:#c3c8d0;font-size:13px', detail));
      const rang = faire('div', 'display:flex;gap:6px;flex:0 1 auto');
      const poser = ([texte, geste, premier, nom]) => {
        const b = faire('button', `min-height:44px;min-width:44px;padding:0 12px;border-radius:10px;border:1px solid ${premier ? '#f3f4f6' : '#4a505a'};background:${premier ? '#f3f4f6' : 'transparent'};color:${premier ? '#17191d' : '#f3f4f6'};font:600 15px system-ui,sans-serif;cursor:pointer`, texte);
        b.type = 'button';
        if (nom) b.setAttribute('aria-label', nom);
        b.addEventListener('click', geste);
        rang.append(b);
      };
      boutons.forEach(poser);
      boite.append(dit, rang);
      ombre.append(boite);
      if (!hote.isConnected) d.documentElement.append(hote);
    },
    fermer() { hote.remove(); },
  };
}

// ── La session ────────────────────────────────────────────────────────────────────────────────

// Rend la main quand la session est finie. `o` : ce que la sonde prête (sonde.js, `enDirect`) ; `garde` : la session commencée dans une autre page.
export async function mener(o, mission, garde) {
  const {fenetre: f, heure, connues} = o, d = f.document, relatif = t => Math.max(0, Math.round(performance.timeOrigin + t - s.depart));
  const pause = ms => new Promise(x => { o.plusTard(x, ms); }), visible = () => d.visibilityState === 'visible', banniere = pastille(f);
  let s = garde; // {jeton, depart, consignes, etape, etapes, haut} : tout ce qui passe d'une page à l'autre
  const retenir = () => { try { f.sessionStorage.setItem(o.cle, JSON.stringify({...s, haut: banniere.haut})); } catch { /* changer de page finira la session */ } };
  const oublier = () => { try { f.sessionStorage.removeItem(o.cle); } catch { /* de même */ } };
  if (!s) {
    const {jeton} = await o.poster('prendre', {id: mission.id}).catch(e => { if (e instanceof o.Fin) return {}; throw e; });
    if (!jeton) return;
    s = {jeton, depart: performance.timeOrigin + heure(), consignes: mission.session.consignes, etape: 0, etapes: [], haut: false};
    retenir();
    if (mission.chemin) { f.location.assign(mission.chemin); return new Promise(() => {}); } // une version visée : la page ouverte a pu l'être avant elle
  }

  let p = null, m = null, activite = 0, touche = -Infinity, avant = null, fini = '', conclue = false, endormie = false, page = '', lieu = o.lieu(), conclure = null, perdus = 0, veille = null;
  const entrees = {event: [], longtask: [], resource: [], measure: [], 'long-animation-frame': []}, observes = new Set(), observateurs = [], travail = [];
  const pointeurs = new Map(), enRoute = new Set(), aEnvoyer = []; // enRoute : les morceaux qui se calculent ; aEnvoyer : ceux que le service n'a pas encore pris
  const fin = new Promise(x => { conclure = x; });

  // Ce que la sonde prend elle-même se nomme, et ne compte pas dans le retard d'une image.
  function travailler(faire) {
    const t = heure();
    p?.marques.push(MOI, 'Lab', t);
    try { return faire(); } finally { const u = heure(); p?.marques.push(null, MOI, u); travail.push([t, u]); if (travail.length > 200) travail.shift(); }
  }
  const sansMoi = (a, b) => b - a - somme(travail.map(([x, y]) => Math.max(0, Math.min(y, b) - Math.max(x, a))));

  // ── Les moments ──

  const ouCela = () => f.location.pathname + (f.location.hash?.startsWith('#/') ? f.location.hash.slice(1).split('?')[0] : '');
  function commencer(t, genre, ou = {}, plus = {}) {
    activite = t;
    page = ouCela();
    m = {t, genre, ...ou, page, lieu, etape: s.etape < s.consignes.length ? s.etape : null, fois: 1, images: [], quand: [], pire: null, demandees: p.images, erreurs: 0, vers: '', dit: '', ...plus};
  }
  function couper(t, genre, ou, plus) {
    if (!m) return;
    m.fin = t;
    m.demandees = p.images - m.demandees;
    m.tas = f.performance.memory?.usedJSHeapSize ?? null;
    m.ajoutees = [...p.ajoutees].map(([nom, x]) => [nom, {...x}]);
    p.ajoutees.clear();
    m.declaree = new Map([...o.memoires].map(([nom, {octets, famille}]) => { // lue maintenant : plus tard, l'app l'aura rendue
      try { return [nom, {octets: typeof octets === 'function' ? octets() : octets, famille}]; } catch { return [nom, {octets: NaN, famille}]; }
    }));
    p.moments.push(m);
    if (genre === null) { m = null; return; }
    if (t - p.depuis > MORCEAU || p.marques.length > 200_000 || p.recus > 200_000) tourner(t);
    commencer(t, genre, ou, plus);
  }

  const meme = (genre, ou, t) => t - activite < SUITE && (m.genre === genre || DOIGTS.includes(genre) && DOIGTS.includes(m.genre)) && (genre === 'pincer' || m.sorte === ou.sorte && m.id === ou.id && m.nom === ou.nom);
  const devenir = genre => { m.genre = genre; m.fois = 1; };
  function geste(genre, e) {
    if (!m || !e.isTrusted || e.target === banniere.hote) return;
    const t = heure(), ou = designer(e.target);
    p.veille.entrer();
    if (!meme(genre, ou, t)) couper(t, genre, ou);
    else if (genre === 'pincer') devenir('pincer');
    else if (genre === 'toucher' && m.genre === 'toucher') m.fois++;
    activite = t;
  }
  // Ce que l'app dit d'elle-même, et un changement de page : la suite du geste qui vient d'avoir lieu, sinon un moment à part.
  const suiteDuGeste = () => CONTINUS.includes(m.genre) && heure() - activite < CALME;
  function dire(quoi, nom) {
    if (quoi === 'ecran') lieu = nom;
    if (!m) return;
    if (quoi === 'ecran' ? suiteDuGeste() : suiteDuGeste() && !m.dit) m[quoi === 'ecran' ? 'vers' : 'dit'] = nom;
    else couper(heure(), quoi, {}, quoi === 'geste' ? {dit: nom} : {});
  }

  function verifier(t) { // à chaque image
    if (ouCela() !== page) { if (suiteDuGeste()) { page = ouCela(); m.vers ||= page; } else couper(t, 'ecran'); }
    else if (t - s.depart + performance.timeOrigin > BORNE) terminer('borne');
    else if (CONTINUS.includes(m.genre) && t - activite > CALME) couper(t, 'calme');
    else if (t - m.t > MOMENT) { const {sorte, id, nom, genre} = m, quand = activite; couper(t, CONTINUS.includes(genre) ? genre : 'calme', {sorte, id, nom}, {suite: true}); activite = quand; }
  }
  function tour(t) {
    if (!m) return;
    const ici = heure(), sien = p;
    p.veille.entrer();
    if (avant !== null && t > avant) {
      const duree = sansMoi(avant, t);
      m.images.push(duree);
      m.quand.push(t);
      if (!m.pire || duree > m.pire.duree) m.pire = {duree, de: avant, a: t};
    }
    avant = t;
    verifier(ici);
    o.image(tour);
    sien.cout += heure() - ici;
  }

  // ── Les morceaux ──

  function neuf(t) {
    p = Object.assign(o.vierge(), {depuis: t, moments: [], entrees: {measure: []}, dire});
    ouvrir(p, veille ??= veiller({heure, plusTard: o.plusTard}));
    o.poser(p);
  }
  function lacher() { if (p) abandonner(p); o.poser(p = veille = null); }
  // Ce qui s'est noté part, et un autre morceau s'ouvre aussitôt. Ce qui était ouvert (une attente, d'ordinaire) le reste dans le suivant.
  function tourner(t) {
    const ancien = p, ouverts = [];
    ancien.fin = t;
    for (let k = 0; k < ancien.marques.length; k += 3) {
      if (ancien.marques[k] !== null) ouverts.push([ancien.marques[k], ancien.marques[k + 1]]);
      else { const i = ancien.marques[k + 1] === null ? ouverts.length - 1 : ouverts.findLastIndex(([nom]) => nom === ancien.marques[k + 1]); if (i >= 0) ouverts.length = i; }
    }
    ancien.recolte = recolter(ancien);
    neuf(t);
    for (const [nom, famille] of ouverts) p.marques.push(nom, famille, t);
    traiter(ancien).catch(e => { console.error(e); enRoute.delete(ancien); perdus += ancien.moments.length; });
  }

  function relever() { for (const o_ of observateurs) entrees[o_.type].push(...o_.o.takeRecords()); }
  const entre = (type, a, b) => entrees[type].filter(e => e.startTime < b && e.startTime + e.duration > a);

  // Ce qui a pris le plus dans cette image, d'après la source qui en nomme au moins la moitié : ce que l'app nomme, les piles, puis les scripts des
  // images longues. Sinon, celle qui en dit le plus ; `nomme` dit combien.
  function causesDe({de, a, duree}, r) {
    const dites = [], fil = r.lots.get('fil')?.filter(([, d1, f1]) => f1 > us(de) && d1 < us(a)) ?? [];
    const peser = (source, l) => { const sommes = new Map(); for (const [n, v] of l) if (v > 0 && n?.[0] !== MOI) sommes.set(n, (sommes.get(n) ?? 0) + v); dites.push({source, sommes, nomme: somme([...sommes.values()])}); };
    const del = arbre => arbre.parents.map((_, k) => [r.table.noms[arbre.noms[k]], k ? arbre.propre[k] : 0]);
    peser('noms', del(desIntervalles(fil, us(de), us(a))[0]));
    if (r.trace) peser('piles', del(desPiles(r.trace, r.table, de, a)));
    peser('scripts', entre('long-animation-frame', de, a).flatMap(e => [...e.scripts ?? []]).map(x => {
      let fichier = '';
      try { fichier = new URL(x.sourceURL).pathname; } catch { /* un script sans adresse */ }
      return [[x.sourceFunctionName || x.invokerType || '', '', fichier, 0], us(x.duration)];
    }));
    const {source, sommes, nomme} = dites.find(x => x.nomme >= us(duree) / 2) ?? dites.reduce((x, y) => (y.nomme > x.nomme ? y : x));
    return {source, nomme, postes: [...sommes].sort((x, y) => y[1] - x[1]).slice(0, CAUSES).map(([[nom, famille, fichier], v]) => [nom, famille, fichier, v])};
  }

  // Ce que le navigateur montre de lui-même sur le fil principal, en plus de ce que l'app nomme : il y était pris, à coup sûr.
  const prouves = () => [...entrees.longtask, ...entrees['long-animation-frame'].flatMap(e => [...e.scripts ?? []])].map(e => [e.startTime, e.startTime + e.duration])
    .concat(entrees.event.filter(e => e.processingEnd > e.processingStart).map(e => [e.processingStart, e.processingEnd]));
  const filDe = (r, a, b) => [dans(r.occupation.pris, us(a), us(b)), dans(r.occupation.libre, us(a), us(b))].map(v => Math.round(v / 1000));

  // Seconde par seconde, à plat : [images, la plus longue, leur retard, fil occupé, fil libre, …], en ms. Une baisse de plusieurs secondes se lit
  // là, quels que soient les gestes qui la coupent.
  function tramer(x, r) {
    const faite = [];
    for (let a = x.t; a < x.fin; a += TRANCHE) faite.push([0, 0, 0, ...filDe(r, a, Math.min(a + TRANCHE, x.fin))]);
    x.images.forEach((duree, k) => {
      const ici = faite[Math.min(faite.length - 1, Math.max(0, Math.floor((x.quand[k] - x.t) / TRANCHE)))];
      if (!ici) return;
      ici[0]++;
      ici[1] = Math.max(ici[1], Math.round(duree));
      if (duree > LENTE) ici[2] += duree - ECRAN;
    });
    return faite.flatMap(l => l.map(Math.round));
  }

  // Un moment tel qu'il part : ses chiffres, et son arbre en `limite` nœuds. Ce que ce navigateur ne donne pas est `null`.
  function resumer(x, r, ancien, limite) {
    const {t: a, fin: b} = x, rang = [...x.images].sort((u, v) => u - v), retard = somme(rang.filter(v => v > LENTE).map(v => v - ECRAN));
    const reponses = entrees.event.filter(e => e.interactionId && e.startTime >= a && e.startTime < b).map(e => e.duration);
    const requetes = entrees.resource.filter(e => e.startTime >= a && e.startTime < b && !new URL(e.name, f.location.href).pathname.startsWith('/__vue/lab/'));
    const [arbres, chevauches] = arbresDe(r, a, b, true), dite = declaree(new Map([...x.declaree, ...r.memoires]), r.table);
    if (x.tas !== null) arbres.push(['memoire', declaree(new Map([["JavaScript, et ce qu'il retient", {octets: x.tas, famille: ''}]]), r.table)]);
    if (dite) arbres.push(['memoire-app', dite]);
    return {
      debut: relatif(a), fin: relatif(b), genre: x.genre, sorte: x.sorte ?? '', id: x.id ?? '', nom: x.nom ?? '', dit: x.dit, vers: x.vers, page: x.page, lieu: x.lieu, etape: x.etape, fois: x.fois, suite: !!x.suite,
      fluidite: rang.length ? {nombre: rang.length, duree: somme(rang), p95: rang[Math.floor(rang.length * 0.95)], pire: x.pire.duree, longues: rang.filter(v => v > LONGUE).length, retard} : null,
      causes: x.pire?.duree > LENTE ? causesDe(x.pire, r) : null, pire_fil: x.pire ? filDe(r, x.pire.de, x.pire.a) : null, trame: tramer(x, r), demandees: x.demandees, erreurs: x.erreurs,
      reponse: reponses.length ? Math.max(...reponses) : null, signale: observes.has('event') && 'interactionId' in (f.PerformanceEventTiming?.prototype ?? {}),
      bloque: observes.has('longtask') ? somme(entre('longtask', a, b).map(e => Math.min(b, e.startTime + e.duration) - Math.max(a, e.startTime))) : null,
      memoire: x.tas, memoire_app: dite ? somme(dite.propre) : null, requetes: observes.has('resource') ? requetes.length : null,
      octets: observes.has('resource') && requetes.every(e => 'transferSize' in e) ? somme(requetes.map(e => e.transferSize)) : null,
      ajoutees: Object.fromEntries(x.ajoutees.map(([nom, {unite, sens, valeurs}]) => [nom, {unite, sens, valeurs: [[...valeurs].sort((u, v) => u - v)[valeurs.length >> 1]]}])),
      profil: {duree: us(b) - us(a), images: x.demandees, ...plier(r, arbres, limite), absents: {...ancien.absents, ...(x.tas === null ? {memoire: 'navigateur'} : {})}, chevauches, perdues: r.coupees, muets: r.muets},
    };
  }

  const corpsDe = (moments, plus = {}) => ({jeton: s.jeton, morceau: `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`, conditions: conditions(f), moments, etapes: s.etapes, etape: s.etape, perdus, ...plus});

  async function traiter(ancien) {
    enRoute.add(ancien);
    const [brut] = await Promise.all([ancien.recolte, pause(TARD)]);
    for (const bout = heure() + PATIENCE; !fini && enRoute.has(ancien) && heure() < bout && (pointeurs.size || heure() - touche < REPIT);) await pause(100);
    if (!enRoute.has(ancien)) return; // la page s'en est allée : il est déjà parti, en plus court
    relever();
    ancien.entrees.measure = entrees.measure;
    const r = travailler(() => ranger(ancien, brut, prouves())), faits = [], notes = ancien.marques.length / 3;
    for (const x of ancien.moments) {
      faits.push(travailler(() => resumer(x, r, ancien, NOEUDS)));
      await pause(0); // l'app passe entre deux
      if (!enRoute.has(ancien)) return;
    }
    enRoute.delete(ancien);
    const cout = 100 * (calibrer(o.noter) * notes + ancien.cout + ancien.veille.cout() + somme(travail.filter(([t]) => t >= ancien.fin).map(([a, b]) => b - a))) / Math.max(1, ancien.fin - ancien.depuis);
    for (const type of Object.keys(entrees)) entrees[type] = entrees[type].filter(e => e.startTime + e.duration >= ancien.fin); // le suivant en a sa part
    deposer(corpsDe(faits, {cout}));
  }

  function deposer(corps) {
    aEnvoyer.push(corps);
    if (aEnvoyer.length > EN_ATTENTE) perdus += aEnvoyer.splice(1, 1)[0].moments.length; // le premier est peut-être en route
    vider();
  }
  let occupe = null;
  const vider = () => (aEnvoyer.length ? occupe ??= envoyer() : occupe); // sans rien à envoyer, `envoyer` finirait avant d'être retenu, et `occupe` resterait pris
  async function envoyer() {
    for (let essai = 1; aEnvoyer.length;) {
      const [corps] = aEnvoyer;
      try {
        const {finir} = await o.poster('direct', corps);
        if (finir && !fini) terminer('page');
      } catch (e) {
        if (e instanceof o.Fin) { aEnvoyer.length = 0; arretee(); break; }
        if (essai++ < ESSAIS && !endormie) { await pause(1000 * essai); continue; }
        if (endormie) break; // il repart au réveil
        perdus += corps.moments.length;
      }
      essai = 1;
      if (aEnvoyer[0] === corps) aEnvoyer.shift();
    }
    occupe = null;
  }

  // ── La page s'en va, ou se cache : ce qui reste part d'un coup, sans attendre personne ──

  function endormir() {
    if (endormie || conclue) return;
    endormie = true;
    if (!fini) { couper(heure(), null); p.fin = heure(); enRoute.add(p); retenir(); }
    relever();
    for (const ancien of enRoute) {
      ancien.entrees.measure = entrees.measure;
      if (!ancien.moments.length) continue;
      const r = ranger(ancien, {}, prouves()), faits = ancien.moments.map(x => resumer(x, r, ancien, NOEUDS_VITE));
      aEnvoyer.push(corpsDe(faits, {vite: true}));
    }
    enRoute.clear();
    lacher();
    if (!aEnvoyer.length || fini) aEnvoyer.push(corpsDe([], fini ? {raison: fini} : {}));
    conclue = !!fini;
    const place = VITE / aEnvoyer.length;
    for (const corps of aEnvoyer) {
      corps.cachee = true;
      for (const x of [...corps.moments].sort((a, b) => JSON.stringify(b.profil).length - JSON.stringify(a.profil).length)) if (JSON.stringify(corps).length > place) x.profil = null;
      o.poster('direct', corps, {keepalive: true}).then(({voir}) => { if (corps.raison) cloturer(voir); const k = aEnvoyer.indexOf(corps); if (k >= 0) aEnvoyer.splice(k, 1); }).catch(() => {}); // le service reconnaît un morceau reçu deux fois
    }
  }
  function reveiller(genre = 'retour') {
    if (!endormie || conclue || !visible()) return;
    endormie = false;
    try { s = {...s, ...JSON.parse(f.sessionStorage.getItem(o.cle) ?? 'null')}; } catch { /* elle continue d'ici */ }
    avant = null;
    neuf(heure());
    commencer(heure(), genre);
    montrer();
    o.image(tour);
    vider();
  }

  // ── Les étapes, et la fin ──

  function montrer() {
    const n = s.consignes.length, ici = s.consignes[s.etape], deplacer = ['↕', () => { banniere.dire({...vue, enHaut: !banniere.haut}); retenir(); }, false, 'Déplacer ce bandeau'];
    const derniere = s.etape === n - 1, vue = ici === undefined
      ? {titre: 'Lab : enregistre', detail: 'Sers-toi de l\'app.', boutons: [['Terminer', () => terminer('arret'), true], deplacer]}
      : {titre: ici, detail: `Étape ${s.etape + 1} sur ${n}`, boutons: [[derniere ? 'Fait, terminer' : 'Fait', () => avancer('faite'), true], ['Passer', () => avancer('passee')], ['Arrêter', () => terminer('arret')], deplacer]};
    banniere.dire(vue);
  }
  function avancer(etat) {
    if (fini) return;
    s.etapes.push([s.etape, etat, relatif(heure())]);
    s.etape++;
    retenir();
    if (s.etape >= s.consignes.length) { terminer('etapes'); return; }
    couper(heure(), 'etape');
    montrer();
    deposer(corpsDe([])); // l'avancement se voit tout de suite de l'autre côté
  }
  async function terminer(raison) {
    if (fini) return;
    fini = raison;
    oublier();
    banniere.dire({titre: 'Lab : enregistre la fin'});
    const t = heure();
    couper(t, null);
    tourner(t);
    lacher();
    while (enRoute.size) await pause(50);
    await vider();
    if (conclue) return; // la page s'est cachée entre-temps : la fin est déjà partie
    conclue = true;
    cloturer((await o.poster('direct', corpsDe([], {raison})).catch(() => ({}))).voir);
  }
  function cloturer(voir) {
    banniere.dire({titre: voir ? 'Lab : session enregistrée' : 'Lab : la fin n\'a pas pu s\'envoyer', detail: !voir ? 'Ce qui est parti avant est gardé.' : fini === 'borne' ? 'Elle s\'arrête d\'elle-même à 30 minutes.' : '',
      boutons: [['Fermer', () => banniere.fermer()], ...(voir ? [['Voir', () => f.location.assign(voir), true]] : [])]});
    conclure();
  }
  function arretee() { // le service ne l'attend plus : arrêtée depuis la page, ou trop longtemps sans nouvelles
    if (conclue) return;
    conclue = true;
    fini ||= 'ailleurs';
    oublier();
    m = null;
    lacher();
    enRoute.clear();
    banniere.dire({titre: 'Lab : session arrêtée', detail: 'Ce qui était enregistré est gardé.', boutons: [['Fermer', () => banniere.fermer()]]});
    conclure();
  }

  // ── Écouter ──

  const ecoutes = [];
  const ecouter = (ou, type, faire) => { const options = {capture: true, passive: true}; ou.addEventListener(type, faire, options); ecoutes.push(() => ou.removeEventListener(type, faire, options)); };
  ecouter(f, 'pointerdown', e => { if (e.target === banniere.hote) return; touche = heure(); pointeurs.set(e.pointerId, [e.clientX, e.clientY]); geste(pointeurs.size > 1 ? 'pincer' : 'toucher', e); });
  ecouter(f, 'pointermove', e => {
    const vu = pointeurs.get(e.pointerId);
    if (!vu || !m) return;
    touche = heure();
    if (m.genre === 'toucher' && Math.hypot(e.clientX - vu[0], e.clientY - vu[1]) > GLISSE) devenir('glisser');
    if (['glisser', 'pincer'].includes(m.genre)) activite = heure();
  });
  let lache = -Infinity; // quand le navigateur a pris le doigt pour faire défiler
  ecouter(f, 'pointerup', e => { pointeurs.delete(e.pointerId); touche = heure(); });
  ecouter(f, 'pointercancel', e => { pointeurs.delete(e.pointerId); lache = heure(); });
  ecouter(f, 'scroll', () => {
    if (m && ['toucher', 'glisser'].includes(m.genre) && lache >= m.t) devenir('defiler');
    touche = heure();
    if (m?.genre === 'defiler' && heure() - activite < SUITE) activite = heure();
  });
  ecouter(f, 'wheel', e => geste('defiler', e));
  ecouter(f, 'keydown', e => geste(/^(input|textarea|select)$/i.test(e.target?.tagName ?? '') || e.target?.isContentEditable ? 'saisir' : 'clavier', e));
  for (const type of ['error', 'unhandledrejection']) ecouter(f, type, e => { if (m && (type !== 'error' || e.message !== undefined)) m.erreurs++; });
  ecouter(f, 'pagehide', endormir);
  ecouter(f, 'pageshow', e => { if (e.persisted) reveiller('arrivee'); });
  ecouter(d, 'visibilitychange', () => (visible() ? reveiller() : endormir()));
  for (const type of Object.keys(entrees)) {
    if (!connues.includes(type)) continue;
    const un = {type, o: new f.PerformanceObserver(l => { entrees[type].push(...l.getEntries()); })};
    try { un.o.observe({type, ...(type === 'event' ? {durationThreshold: 16} : {})}); observateurs.push(un); observes.add(type); } catch { /* il ne le donne pas */ }
  }

  const deja = garde && o.ici(), debut = deja ? deja.depuis : heure(); // ce que l'app a nommé en se chargeant, avant que ce fichier n'arrive
  neuf(debut);
  for (const quoi of deja ? ['marques', 'lots'] : []) for (const x of deja[quoi]) p[quoi].push(x);
  commencer(debut, garde ? 'arrivee' : 'debut');
  banniere.dire({titre: 'Lab', enHaut: !!s.haut});
  montrer();
  if (visible()) o.image(tour); else endormir();
  await fin;
  for (const taire of ecoutes) taire();
  for (const un of observateurs) un.o.disconnect();
}
