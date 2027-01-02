// La sonde du Lab (atboard/lab/sonde.js) dans un navigateur de papier : ce qu'elle demande, ce qu'elle rend, quand elle s'arrête.
// node tests/lab_sonde.cjs   (lancé par tests/test_lab_page.py)
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {MISSION, dormir, jouer, lance, onglet} = require('./lab_onglet.cjs');

const CAS = {
  async 'au repos, elle ne pèse presque rien : ni minuteur, ni observateur, ni fichier de plus'() {
    assert.ok(fs.statSync(path.join(__dirname, '../atboard/lab/sonde.js')).size < 10_000); // avant compression ; c'est tout ce que l'app charge
    const o = onglet();
    await dormir(200);
    assert.deepEqual([o.charges, o.minuteurs, o.observateurs.length, o.ecoutes(), o.envois.length], [[], 0, 0, ['atboard-lab-marquer', 'focus', 'visibilitychange'], 1]);
    const f = () => {}, debut = performance.now();
    for (let k = 0; k < 200_000; k++) { o.lab.debut('image'); o.lab.fin('image'); }
    const unite = (performance.now() - debut) / 200_000; // ms pour un début et une fin
    assert.ok(unite < 0.002, `${unite} ms`); // mille noms par image n'en prendraient pas le dixième
    o.contexte.requestAnimationFrame(f);
    o.lab.ecran('Partie');
    assert.deepEqual([o.charges, o.minuteurs, o.envois.length, o.marqueurs], [[], 0, 1, []]); // rien ne s'écrit tant que personne n'enregistre
  },
  async 'pendant un profil de Chrome, ce que l’app nomme devient un marqueur, et cesse avec lui'() {
    const garde = new Map(), o = onglet({garde}), vus = () => o.marqueurs.splice(0).map(([nom, d, f]) => [nom, Math.round(f - d) >= 0]);
    garde.set('atboard-lab-marquer', '1');
    o.evenement('atboard-lab-marquer'); // ce que fait le navigateur piloté
    o.lab.debut('image'); o.lab.debut('physique'); o.lab.debut('oubliée'); o.lab.fin('physique'); o.lab.fin(); o.lab.fin('jamais ouverte');
    assert.deepEqual(vus().map(x => x[0]), ['oubliée', 'physique', 'image']); // ce que portait celui qui finit, finit avec lui
    assert.equal(o.lab.suivre('tri', () => 7), 7);
    o.lab.ecran('Partie'); o.lab.geste('Jouer');
    o.lab.intervalles({noms: ['a', 'b'], lot: [0, 5, 2, 1, -1, 3]}); // « b » n'a pas d'heure
    o.lab.intervalles({piste: 'gpu', noms: ['ombres'], lot: [0, 5, 2]}); // une autre horloge
    assert.deepEqual(vus().map(x => x[0]), ['tri', 'Écran : Partie', 'Geste : Jouer', 'a']);
    assert.equal(onglet({garde}).lab.suivre('après un rechargement', () => 1), 1);
    for (let k = 0; k < 100_010; k++) o.lab.suivre('x', () => 0);
    assert.match(o.marqueurs.at(-1)[0], /la suite manque/);
    assert.ok(o.marqueurs.length <= 100_001, String(o.marqueurs.length));
    o.marqueurs.length = 0;
    garde.clear();
    o.evenement('atboard-lab-marquer');
    o.lab.suivre('fini', () => 0);
    assert.deepEqual(o.marqueurs, []);
    o.lab.marquer(); // à la main, dans la console
    o.lab.suivre('tri', () => 0);
    o.lab.marquer(false);
    assert.deepEqual(vus().map(x => x[0]), ['tri']);
  },
  async 'sans mesure demandée, elle ne pose qu’une question et ne montre rien'() {
    const o = onglet();
    await dormir(400);
    assert.deepEqual(o.envois.map(e => e.quoi), ['mission?suite=1&profil=1&page=%2Fclients%2F42']);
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
    // L'app dessine une fois par passage. Son image arrive avant le prochain tour des minuteurs, même si la CI suspend le processus.
    const o = onglet({mission: MISSION, image: f => queueMicrotask(() => f(performance.now()))});
    o.lab.scenario(MISSION.scenario, ({secondes}) => {
      if (!secondes) return; // chauffe
      o.signaler('resource', {name: 'https://dev.example.org:8443/js/app.js?cle=SECRET', initiatorType: 'script', transferSize: 1000, encodedBodySize: 900}, {name: 'https://example.com/SECRET.png', initiatorType: 'img', transferSize: 0, encodedBodySize: 0},
        {name: 'https://dev.example.org:8443/__vue/lab/etape', initiatorType: 'fetch', transferSize: 500, encodedBodySize: 1});
      o.lab.mesure('temps_gpu', 4, {unite: 'ms', sens: 'moins'});
      o.contexte.requestAnimationFrame(() => {});
    });
    await dormir(10);
    o.toucher('Commencer');
    const r = await o.jusque('releve'), [p] = r.passages;
    assert.equal(r.jeton, 'J'.repeat(32));
    assert.equal(r.passages.length, 2);
    for (const {mesures, muettes} of r.passages) {
      assert.equal(mesures.requetes, 2); // celles de la sonde ne comptent pas
      assert.equal(mesures.octets, 1);
      assert.equal(mesures.octets_script, 1);
      assert.equal(muettes, 1);
      assert.ok(mesures.images_app > 0);
    }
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

jouer(CAS).then(() => { console.log(`${Object.keys(CAS).length} cas`); process.exit(0); });
