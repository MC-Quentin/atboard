// La page reste vivante pendant qu'un aperçu se prépare, met une tâche en veille, et fait régler un conflit (page_faux.cjs). Ses minuteries
// vont cent fois plus vite que les vraies. Lancé par test_page_vivante.py : parcours.
const VITE = 100, attendre = setTimeout;
globalThis.setTimeout = (f, ms = 0, ...a) => attendre(f, ms / VITE, ...a);
const path = require('path'), { finir, ouvrir, rendre } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3], A = `tache/${projet.A}`, B = `tache/${projet.B}`;
const donnees = projet.donnees(), [a, b] = donnees.branches, appels = [], envois = [], pause = (ms) => new Promise((ok) => attendre(ok, ms));
const tete = b.pr.tete, iso = (il_y_a) => new Date(Date.now() - il_y_a * 1000).toISOString();
let apercu = { etat: 'aucun' }, lente = 0, quand = 0; // lente : ce que mettent les données à venir, en ms ; quand : l'heure de leur calcul, sinon à l'instant
const refus = {}; // route → [réponse, code]
const prepare = (plus) => ({ etat: 'preparation', etape: 'construction', sha: tete, libelle: 'Tri', branche: B, debut: iso(40), ...plus });
if (parcours === 'revenir') apercu = prepare({});
if (parcours === 'veille') quand = Math.floor(Date.now() / 1000); // calculées avant le geste, comme celles du service : jamais datées d'après lui
const repondre = (url, opts) => {
  const route = url.replace('/__versions/', '');
  appels.push(route);
  if (opts && opts.method === 'POST') {
    envois.push([route, JSON.parse(opts.body)]);
    if (refus[route]) return rendre(...refus[route]);
    if (route === 'voir') { apercu = apercu.apercus ? { ...apercu, apercus: [prepare({ debut: iso(0) })] } : prepare({ debut: iso(0) }); return rendre({ etat: 'preparation', sha: tete }, 202); }
    if (route === 'arreter') { apercu = apercu.apercus ? { ...apercu, apercus: [] } : { etat: 'aucun' }; return rendre({ etat: 'aucun' }); }
    return rendre({ etat: 'envoye', t: Date.now() / 1000 });
  }
  if (route === 'etat') return rendre(apercu);
  if (route === 'donnees') { const dit = rendre({ ...donnees, apercu, genere: quand || Date.now() / 1000 + 1 }); return lente ? new Promise((ok) => attendre(() => ok(dit), lente)) : dit; }
  return url.includes('/conversation/') ? rendre({ ...projet.echanges(), messages: projet.echanges().messages.slice(0, 1), tache: route.split('/').pop() }) : null;
};

finir(async () => {
  Object.assign(a.tache, { session: true }, { conversation: { etat: parcours === 'veille' ? 'travaille' : 'attend', joignable: true } });
  Object.assign(b.tache, { session: true }, { conversation: { etat: 'attend', joignable: true } });
  b.pr.exige = { ...b.pr.exige, rendu: false };
  const { window, $, clic: toucher, module } = await ouvrir(page, repondre, { garde: parcours === 'revenir' ? { 'atboard-voir': tete.slice(0, 12) } : {}, installation: (I) => { I.modules.apercu = true; } });
  const clic = async (s) => { if ($(s)) $(s).dispatchEvent(new window.Event('pointerdown', { bubbles: true })); await toucher(s); await pause(5); };
  const dit = (s) => { const el = typeof s === 'string' ? $(s) : s; return el ? el.textContent.replace(/[\s\u00a0\u202f]+/g, ' ').trim() : null; }, tous = (s) => [...window.document.querySelectorAll(s)].map(dit);
  const combien = (route) => appels.filter((x) => x === route).length, avis = () => ($('#annonce').hidden ? null : dit('#annonce')), erreur = () => ($('#sheet-err').hidden ? null : tous('#sheet-err span, #sheet-err .btn'));
  const ouverte = async (nom, onglet) => { (await module('fiche')).openBranch(nom, onglet); while (!$('#sheet-root').classList.contains('open')) await pause(5); };
  const voir = `.card[data-branch="${B}"] [data-voir]`, retenu = () => window.localStorage.getItem('atboard-voir');
  await pause(20);
  return {
    veille: async () => { // au travail : le bouton le dit ; un programme laissé en route se dit, et se confirme ; le message arrêté avant d'être lu revient
      await ouverte(A, 'details');
      const vu = { travail: dit('[data-act="veille"]'), carte: tous(`.card[data-branch="${A}"] .avance li`)[0] };
      refus.veille = [{ erreur: 'un brouillon attend dans sa saisie' }, 409];
      await clic('[data-act="veille"]');
      vu.refusee = erreur();
      refus.veille = [{ etat: 'reste', programmes: ['node serveur.js', 'Attendre la CI'] }];
      await clic('[data-act="veille"]');
      vu.reste = erreur();
      refus.veille = [{ etat: 'veille', arret: 'message', t: (quand = Math.floor(Date.now() / 1000)) }];
      await clic('[data-act="veille-malgre"]');
      Object.assign(vu, { toast: dit('#toast'), apres: [!!$('[data-act="veille"]'), tous(`.card[data-branch="${A}"] .avance li`)[0], erreur()], envois: envois.splice(0) });
      await clic('#sheet-tabs [data-onglet="conversation"]');
      vu.revenu = $('#c-msg').value;
      quand += 5; // des données d'après : elles seules font foi
      await toucher('#refresh');
      return { ...vu, ensuite: tous(`.card[data-branch="${A}"] .avance li`)[0] };
    },
    rythme: async () => { // les données gardent leur rythme pendant une préparation, et l'aperçu le sien pendant que des données tardent
      await toucher(voir);
      const debut = [combien('etat'), combien('donnees')];
      await pause(1000); // cent secondes de la page
      const pendant = [combien('etat') - debut[0], combien('donnees') - debut[1]];
      lente = 400;
      await toucher('#refresh');
      const avant = combien('etat');
      await pause(300);
      const tardent = combien('etat') - avant;
      donnees.a_relire = true;
      lente = 0;
      apercu = { etat: 'aucun' };
      await pause(300);
      const calme = [combien('etat'), combien('donnees')];
      await pause(500);
      return { pendant, tardent, relire: combien('donnees') - calme[1], calme: combien('etat') - calme[0] };
    },
    croisees: async () => { // des données demandées avant, arrivées après : l'aperçu ne revient pas en arrière
      await toucher(voir);
      await pause(5);
      apercu = prepare({ etape: 'version' });
      lente = 60;
      await toucher('#refresh');
      await pause(5); // elles sont parties
      apercu = prepare({ etape: 'demarrage' });
      const etapes = [];
      for (let k = 0; k < 40; k++) { await pause(3); etapes.push(dit('#apercu .step-label').split(' · ')[0]); }
      return { etapes: etapes.filter((x, k) => x !== etapes[k - 1]) };
    },
    ouvrir: async () => { // il attend devant : elle s'ouvre seule. Un second « Voir » ne relance rien
      await toucher(voir);
      const carte = tous('#apercu .step-label');
      await toucher(voir);
      const demandes = envois.length;
      apercu = { etat: 'pret', sha: tete, libelle: 'Tri', branche: B, adresse: '1.2.3', servi: true };
      await pause(100);
      return { carte, demandes, envois: envois.map((x) => x[0]), avis: avis(), retenu: retenu() };
    },
    davance: async () => { // préparée sans qu'il la demande : aucun avis, rien ne s'ouvre. « Voir » dit au service qu'il l'attend, et elle ne cède plus sa place
      const seul = { seul: true, adresse: '1.2.3', servi: true };
      const montrer = async (x) => { apercu = { apercus: [x], construits: [], max: 3 }; await toucher('#refresh'); await pause(15); };
      await montrer(prepare({ ...seul, servi: false }));
      const avant = [avis(), retenu(), envois.length];
      await montrer({ etat: 'pret', sha: tete, libelle: 'Tri', branche: B, ...seul });
      const prete = [avis(), dit('#apercu .m'), dit(voir), envois.length];
      await montrer(prepare({ ...seul, servi: false }));
      await toucher(voir);
      return { avant, prete, envois: envois.map((x) => x[0]), retenu: !!retenu() };
    },
    prevenir: async () => { // il fait autre chose : la page ne lui est pas prise, un avis le dit et reste
      await toucher(voir);
      await ouverte(A, 'conversation');
      $('#c-msg').dispatchEvent(new window.Event('pointerdown', { bubbles: true }));
      apercu = { etat: 'pret', sha: tete, libelle: 'Tri', branche: B, adresse: '1.2.3', servi: true };
      await pause(100);
      const vu = { avis: avis(), envois: envois.map((x) => x[0]), fiche: $('#sheet-root').classList.contains('open'), retenu: retenu() };
      await clic('#annonce [data-ouvrir]');
      return { ...vu, apres: [envois.at(-1), avis(), retenu()] };
    },
    revenir: async () => { // demandée avant de quitter la page ; manquée depuis
      const encore = [avis(), retenu(), envois.length];
      apercu = { etat: 'echec', sha: tete, libelle: 'Tri', branche: B, message: 'npm : 1' };
      await pause(60);
      const manquee = avis();
      await clic('[data-act="annonce-apercu"]');
      return { encore, manquee, apres: [avis(), retenu()] };
    },
    duree: async () => { // mesurée, dépassée ; un ou plusieurs aperçus
      const montrer = async (x) => { apercu = x; await toucher('#refresh'); await pause(15); return tous('#apercu .step-label, #apercu .m, #apercu .tard span, #apercu .btn:not(.more)'); };
      const vu = { habituelle: await montrer(prepare({ habituel: 118 })), sans: await montrer(prepare({})), tard: await montrer(prepare({ habituel: 60, debut: iso(200) })), sans_fin: await montrer(prepare({ debut: iso(700) })) };
      vu.plusieurs = await montrer({ apercus: [prepare({ habituel: 60, debut: iso(200) })], construits: [], max: 3 });
      await clic('[data-refaire]');
      await pause(20);
      return { ...vu, envois };
    },
    conflit: async () => { // découvert en fusionnant : les fichiers, et l'agent s'en charge d'un geste
      donnees.branches[1].pr.relecture = null;
      await clic(`[data-merge="${B}"]`);
      while (!$('#sheet-root').classList.contains('open')) await pause(5);
      refus.fusionner = [{ erreur: 'elle est en conflit avec main (liste.ts, tri.ts)', conflit: ['liste.ts', 'tri.ts'] }, 400];
      lente = 5000; // sa carte le dit sans attendre les données d'après
      await clic('#m-go');
      const vu = { dit: erreur(), envois: envois.splice(0).map((x) => x[0]), carte: tous(`.card[data-branch="${B}"] .avance li`).at(-1), fusionner: !!$(`.card[data-branch="${B}"] [data-merge]`) };
      await clic('[data-act="regler-conflit"]');
      await pause(20);
      return { ...vu, parti: envois[0], onglet: $('.sheet').dataset.vue };
    }
  }[parcours]();
});
