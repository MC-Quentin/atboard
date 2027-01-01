// Une session en direct (atboard/lab/direct.js) dans un navigateur de papier : ce qui s'enregistre d'un usage, d'une page à l'autre, et comment elle finit.
// node --experimental-vm-modules tests/lab_direct.cjs   (lancé par tests/test_sessions.py). Écrit ce que l'exemple du dépôt aurait envoyé.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {dormir, jouer, onglet} = require('./lab_onglet.cjs');

const session = (consignes = [], accord = true) => ({id: 's1', cible: "L'app", scenario: 'session', titre: "En me servant de l'app", consigne: '', sans_gestes: false, recharge: false, protocole: {chauffe: 0, duree: 0, passages: 1}, session: {consignes, accord}});
const occuper = ms => { const fin = performance.now() + ms; while (performance.now() < fin); };
const element = (tagName, plus = {}) => { const e = {tagName, id: '', textContent: 'SECRET', value: 'SECRET', getAttribute: k => plus[k] ?? null, closest: s => (s.includes('muet') ? (plus.muet ? e : null) : e), ...plus}; return e; };
const voir = {finir: true, voir: 'https://dev.example.org/#lab=session-x'};
const jusqua = async (vrai, ms = 9000) => { const fin = Date.now() + ms; while (!vrai()) { assert.ok(Date.now() < fin, `jamais : ${vrai}`); await dormir(5); } };
const moments = o => o.recus('direct').flatMap(c => c.moments);
const enregistre = o => jusqua(() => /enregistre|Étape/.test(o.bandeau()));
const finie = o => jusqua(() => /session enregistrée/.test(o.bandeau()));
const repondre = corps => (corps.raison ? voir : {finir: false});
let envoye = null;

const CAS = {
  async 'ouverte depuis la page d’Atboard, elle commence seule ; sinon elle demande'() {
    const libre = onglet({mission: session()}), demandee = onglet({mission: session(['Ouvre la carte'], false)});
    await enregistre(libre);
    assert.equal(libre.recus('prendre').length, 1);
    assert.equal(demandee.recus('prendre').length, 0);
    assert.match(demandee.bandeau(), /1 étape à suivre.*jamais un texte/);
    demandee.toucher('Commencer');
    await jusqua(() => /Ouvre la carte \| Étape 1 sur 1/.test(demandee.bandeau()));
  },
  async 'un geste, ce qu’il coûte, et la cause nommée ; rien de ce qui s’affiche ou se tape'() {
    const o = onglet({mission: session(), direct: repondre});
    await enregistre(o);
    await dormir(60);
    o.evenement('pointerdown', {pointerId: 1, target: element('BUTTON', {id: 'jouer'})});
    o.evenement('pointerup', {pointerId: 1});
    o.lab.suivre('calculer', () => occuper(150), 'moteur');
    o.contexte.location.pathname = '/partie/42';
    await dormir(60);
    o.signaler('event', {interactionId: 3, duration: 168, startTime: performance.now() - 50});
    o.evenement('keydown', {key: 'S', target: element('INPUT', {id: 'code-secret'})});
    o.evenement('keydown', {key: 'E', target: element('INPUT', {id: 'code-secret'})});
    await dormir(40);
    o.evenement('pointerdown', {pointerId: 2, clientX: 0, clientY: 0, target: element('CANVAS', {'data-atboard-nom': 'la carte'})});
    o.evenement('pointermove', {pointerId: 2, clientX: 40, clientY: 0});
    await dormir(40);
    o.evenement('pointerdown', {pointerId: 3, clientX: 0, clientY: 0, target: element('CANVAS', {'data-atboard-nom': 'la carte'})});
    await dormir(40);
    o.evenement('error', {message: 'SECRET'});
    o.evenement('pointerdown', {pointerId: 4, target: element('BUTTON', {id: 'SECRET', muet: true}), isTrusted: false}); // un geste simulé par l'app
    o.toucher('Terminer');
    await finie(o);
    const l = moments(o), [debut, toucher, saisir, pincer] = l;
    assert.deepEqual(l.map(x => x.genre), ['debut', 'toucher', 'saisir', 'pincer']);
    assert.deepEqual([toucher.sorte, toucher.id, toucher.vers], ['button', 'jouer', '/partie/42']);
    assert.ok(toucher.fluidite.pire >= 140, JSON.stringify(toucher.fluidite));
    assert.ok(toucher.fluidite.retard > 120 && toucher.fluidite.longues >= 1);
    assert.equal(toucher.causes.postes[0][0], 'calculer');
    assert.equal(toucher.reponse, 168);
    assert.equal(debut.reponse, null);
    assert.equal(saisir.fois, 1); // jamais le nombre de frappes
    assert.equal(pincer.nom, 'la carte');
    assert.equal(pincer.erreurs, 1);
    assert.equal(toucher.memoire, null); // Safari n'en dit rien
    assert.ok(l.every((x, k) => !k || x.debut >= l[k - 1].fin - 1));
    assert.doesNotMatch(JSON.stringify(o.envois), /SECRET|"key"|clientX/);
    assert.equal(o.recus('direct').at(-1).raison, 'arret');
    assert.equal(o.garde.size, 0);
    assert.match(o.bandeau(), /Voir/);
    assert.equal(o.lab.profil, false);
  },
  async 'les étapes, une à la fois, et leur avancement aussitôt'() {
    const o = onglet({mission: session(['Ouvre la carte', 'Zoome', 'Reviens']), direct: repondre});
    await enregistre(o);
    await dormir(30);
    o.toucher('Fait');
    assert.match(o.bandeau(), /Zoome \| Étape 2 sur 3/);
    await jusqua(() => o.recus('direct').some(c => c.etape === 1), 200);
    o.toucher('Passer');
    await dormir(30);
    o.toucher('Fait, terminer');
    await finie(o);
    const {etapes, raison} = o.recus('direct').at(-1);
    assert.deepEqual([etapes.map(x => x.slice(0, 2)), raison], [[[0, 'faite'], [1, 'passee'], [2, 'faite']], 'etapes']);
    assert.deepEqual([...new Set(moments(o).map(x => x.etape))], [0, 1, 2]);
  },
  async 'd’une page à l’autre de l’app, puis cachée : la même session continue'() {
    const garde = new Map(), une = onglet({mission: session(['Ouvre la carte', 'Zoome']), garde, direct: repondre});
    await enregistre(une);
    await dormir(40);
    une.toucher('Fait');
    une.evenement('pointerdown', {pointerId: 1, target: element('A', {id: 'suite'})});
    await dormir(20);
    une.evenement('pagehide');
    const dernier = une.recus('direct').at(-1);
    assert.ok(une.envois.at(-1).keepalive && JSON.stringify(dernier).length < 64_000);
    assert.equal(dernier.moments.at(-1).id, 'suite');
    const deux = onglet({garde, direct: repondre});
    deux.lab.suivre('préparer', () => occuper(5)); // pendant que direct.js se charge encore
    await jusqua(() => /Zoome/.test(deux.bandeau()));
    await dormir(40);
    deux.cacher(true);
    assert.equal(deux.recus('direct').at(-1).cachee, true);
    const combien = deux.envois.length;
    await dormir(700);
    assert.equal(deux.envois.length, combien); // cachée, elle ne fait plus rien
    deux.cacher(false);
    await dormir(40);
    deux.toucher('Fait, terminer');
    await finie(deux);
    const l = moments(deux);
    assert.deepEqual([l[0].genre, l.find(x => x.genre === 'retour') !== undefined], ['arrivee', true]);
    assert.ok(l[0].debut >= dernier.moments.at(-1).fin);
    assert.ok(JSON.stringify(l[0].profil.noms).includes('préparer'));
    assert.deepEqual([...new Set(deux.recus('direct').map(c => c.jeton))], ['J'.repeat(32)]);
    assert.equal(deux.recus('mission?suite=1&profil=1&session=1&page=%2Fclients%2F42').length <= 1, true);
  },
  async 'finie, puis cachée aussitôt : la fin part quand même'() {
    const o = onglet({mission: session(), direct: repondre});
    await enregistre(o);
    await dormir(40);
    o.toucher('Terminer');
    o.cacher(true);
    assert.equal(o.recus('direct').at(-1).raison, 'arret');
    assert.ok(moments(o).length >= 1);
    await finie(o);
    await dormir(600);
    assert.equal(o.recus('direct').filter(c => c.raison).length, 1);
  },
  async 'terminée depuis la page d’Atboard, ou plus attendue du service'() {
    const o = onglet({mission: session(['a', 'b']), direct: c => (c.raison ? voir : {finir: true})}), perdue = onglet({mission: session(['a', 'b']), direct: () => 409});
    await enregistre(o); await enregistre(perdue);
    await dormir(30);
    o.toucher('Fait'); perdue.toucher('Fait');
    await finie(o);
    assert.equal(o.recus('direct').at(-1).raison, 'page');
    await jusqua(() => /session arrêtée/.test(perdue.bandeau()));
    assert.equal(perdue.lab.profil, false);
  },
  async 'un envoi coupé repart tel quel'() {
    let coupes = 1;
    const o = onglet({mission: session(), direct: c => { if (coupes-- > 0) throw new Error('réseau'); return repondre(c); }});
    await enregistre(o);
    await dormir(30);
    o.toucher('Terminer');
    await finie(o);
    const [a, b] = o.recus('direct');
    assert.equal(a.morceau, b.morceau);
    assert.equal(o.recus('direct').at(-1).perdus, 0);
  },
  async 'sans geste, le calme est à part ; un long geste se coupe ; les morceaux partent à mesure'() {
    const o = onglet({mission: session(), direct: repondre});
    await enregistre(o);
    await dormir(30);
    o.evenement('wheel', {target: element('CANVAS', {id: 'scene'})});
    await jusqua(() => o.recus('direct').length, 16_000);
    o.toucher('Terminer');
    await finie(o);
    assert.deepEqual(moments(o).slice(0, 3).map(x => x.genre), ['debut', 'defiler', 'calme']);
    assert.ok(moments(o)[1].fin - moments(o)[1].debut < 2600);
  },
  async 'l’exemple du dépôt : secouer les billes, et voir ce que ça coûte'() {
    const o = onglet({mission: session(['Secoue les billes', 'Regarde-les retomber']), direct: repondre, memoireVue: {usedJSHeapSize: 30_000_000}}), ici = path.join(__dirname, '../exemples/module_lab/page'), clics = [];
    Object.assign(o.contexte, {Float32Array, Float64Array, Worker: class { postMessage() {} }});
    o.contexte.document.getElementById = id => ({getContext: () => ({clearRect() {}, fillRect() {}}), addEventListener: (_, f) => clics.push([id, f])});
    await enregistre(o);
    vm.runInContext(fs.readFileSync(path.join(ici, 'billes.js'), 'utf8'), o.contexte);
    await dormir(200);
    o.evenement('pointerdown', {pointerId: 1, target: element('BUTTON', {id: 'secouer'})});
    o.evenement('pointerup', {pointerId: 1});
    clics.find(([id]) => id === 'secouer')[1]();
    await dormir(150);
    o.toucher('Fait');
    await dormir(300);
    o.toucher('Fait, terminer');
    await finie(o);
    envoye = o.recus('direct');
  },
};

// Ceux qui chronomètrent passent seuls : tous les onglets partagent ce fil, et le calcul de l'un retarderait l'image de l'autre.
const SEULS = ['un geste', 'l’exemple'], seul = nom => SEULS.some(x => nom.startsWith(x));
const parmi = f => Object.fromEntries(Object.entries(CAS).filter(([nom]) => f(nom)));
(async () => {
  for (const nom of Object.keys(parmi(seul))) await jouer({[nom]: CAS[nom]});
  await jouer(parmi(nom => !seul(nom)));
})().then(() => { console.log(JSON.stringify(envoye)); process.exit(0); });
