// La fenêtre du Lab (docs/lab.md) : se servir de l'app en enregistrant, voir ce que demandent les agents, lire ce qui est gardé. Choisir un parcours,
// une durée, un nombre de passages : au terminal, où les agents comparent deux versions. main.js ne charge ce fichier que si le
// Lab est allumé ; il pose lui-même ses styles et son bouton, et rien d'autre dans la page ne le connaît.
import { lienDe, nommer } from './adresse.js';
import { proposer, renderAgents } from './bandeau.js';
import { $, busy, esc, fail, toast } from './base.js';
import { proprio } from './branches.js';
import { openSheet } from './fiche.js';
import { ICON } from './icones.js';
import { montrerPoint } from './labcourbe.js';
import { enchainer, enFile, fileHtml, fini, installer, poserFile, pret, retirer, surChange, viser } from './labfile.js';
import { GESTES_PROFIL, IMPORTER, changer, chercher, direProfil, importer, ouvrirProfil } from './labprofil.js';
import { GESTES_SESSION, deplier, dire as direSession, enCoursHtml, glisser, heure as heureDe, lancerHtml, ouvrirSession, utiliser } from './labsession.js';
import { comparaisonHtml, quand, releveHtml } from './labreleve.js';
import { seul } from './machine.js';
import { attendre, refaire } from './parametres.js';
import { aller, remplacer } from './parcours.js';
import { BRANCHE } from './reglages.js';
import { api, post } from './reseau.js';

const FIOLE = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 3h6M10 3v6L4.6 18.4A1.8 1.8 0 0 0 6.2 21h11.6a1.8 1.8 0 0 0 1.6-2.6L14 9V3M7.5 15h9"/></svg>';
const GENRES = { service: 'service', conteneur: 'conteneur', processus: 'processus', commande: 'commande' };
const ACTIFS = ['attend', 'lancee', 'en_cours'];
const LISTE = 12; // ce qui est gardé, montré d'un coup
const RYTHME = 2000, GARDE = 60000; // la mesure en cours se redemande toutes les deux secondes, la tuile une fois par minute au plus
let E = null, R = null, relue = 0; // ce que dit le service ; le relevé ouvert ; quand il a été demandé
let combien = LISTE, minuteur = null, suivie = '', ouvertes = new Set(); // suivie : la mesure lancée d'ici, dont le relevé s'ouvrira seul

const ouverte = (id) => { const x = $(id); return x && !$('#sheet-root').hidden ? x : null; };
const actives = () => (E ? [E.mission, E.machine].filter((m) => m && ACTIFS.includes(m.etat) && !m.vise) : []); // celles qui visent une version : labfile.js
const titreCible = (nom) => (E.cibles.find((c) => c.nom === nom) || { titre: nom }).titre;
const titreScenario = (nom) => (E.scenarios[nom] || { titre: nom }).titre;
const accroche = (r) => [titreCible(r.cible), titreScenario(r.scenario).toLowerCase()].join(', ');
const titreProfil = (p) => (p.cible === 'import' ? 'Profil importé' : accroche(p));

// ── Lancer et suivre ──────────────────────────────────────────────────────────

function enCours(m) {
  const page = m === E.mission, c = E.cibles.find((x) => x.nom === m.cible), n = m.protocole.passages;
  if (m.session) return enCoursHtml(m, c && c.ouvrir);
  const dit = m.etat === 'attend' ? "Ouvre l'app sur l'appareil à mesurer, puis touche « Commencer »."
    : m.etat === 'lancee' ? 'Elle démarre.' : m.passage ? `Passage ${m.passage} sur ${n}.` : 'Chauffe : elle ne compte pas.';
  return `<div class="card mesurant" role="status"><div class="title">${m.profil ? 'Où part le temps : ' : ''}${esc(accroche(m))}</div><p class="note">${dit}</p>
    <progress max="${n + 1}" value="${m.etat === 'en_cours' ? m.passage || 0.5 : 0}" aria-label="Avancement"></progress>
    <div class="actions">${page && m.etat === 'attend' && c && c.ouvrir ? `<a class="btn" href="${esc(c.ouvrir)}" target="_blank" rel="noopener">Ouvrir l'app</a>` : ''}<button class="btn sec" data-lab="arreter">Arrêter</button></div></div>`;
}

// Ce que la machine mesure seule : ses services, ses commandes. Rangé à part, avec le premier scénario de chacun.
function machineHtml() {
  const l = E.cibles.filter((c) => c.genre !== 'page');
  return l.length ? `<details class="repli" id="lab-machine"><summary><span>Mesurer la machine (${l.length})</span></summary><ul class="machines">${l.map((c) => `<li><span><b>${esc(c.titre)}</b><small>${esc(`${GENRES[c.genre] || c.genre}, ${titreScenario(c.scenarios[0]).toLowerCase()}`)}</small></span>
    <button class="btn sm" data-lab="mesurer" data-id="${esc(c.nom)}">Mesurer</button><button class="btn sm sec" data-lab="profiler" data-id="${esc(c.nom)}">Où part le temps</button></li>`).join('')}</ul></details>` : '';
}

const versionDe = ({ version: v }) => (v && v.commit ? `${v.vue === 'apercu' ? 'aperçu' : BRANCHE} ${v.commit.slice(0, 7)}` : '');

function ligneHtml(geste, x, [titre, detail], puces = '') {
  return `<li><button data-lab="${geste}" data-id="${esc(x.id)}"><b>${esc(titre)}</b><small>${esc(detail)}</small>${puces ? `<span class="chips">${puces}</span>` : ''}</button></li>`;
}

function releveLigne(r) {
  const avis = r.surveiller ? `<span class="chip wait">${r.surveiller} à surveiller</span>` : r.va ? '<span class="chip ok">va bien</span>' : '';
  return ligneHtml('ouvrir', r, [accroche(r), [quand(r.t), r.nom, versionDe(r), r.etiquette].filter(Boolean).join(' · ')], avis + (Object.values(E.references).includes(r.id) ? '<span class="chip acc">référence</span>' : ''));
}

// Tout ce qui est gardé, sessions, relevés et profils ensemble, le plus récent en tête. Un numéro commence par sa date.
function gardesHtml() {
  const tout = [...(E.sessions || []).map((s) => [s.id, () => ligneHtml('session', s, direSession(s))]), ...E.releves.map((r) => [r.id, () => releveLigne(r)]), ...(E.profils || []).map((p) => [p.id, () => ligneHtml('profil', p, direProfil(p, titreProfil(p)))])]
    .sort(([a], [b]) => (a < b ? 1 : -1)), reste = tout.length - combien;
  return `<section class="bloc"><h4>Ce qui est gardé</h4>${tout.length ? `<ul class="passees">${tout.slice(0, combien).map(([, ligne]) => ligne()).join('')}</ul>${reste > 0 ? `<button class="voir-suite" data-lab="plusDeGardes">Voir plus (${reste} de plus)</button>` : ''}` : '<p class="note">Rien pour l\'instant.</p>'}</section>`;
}

function placeHtml() {
  const p = E.place;
  return `<details class="repli" id="lab-place"><summary><span>Place et import${p ? ` : ${esc(p.dit)}` : ''}</span></summary>
    ${p ? `<p class="note">Au-delà, les plus vieux s'effacent seuls. Une référence reste toujours.</p>${p.effacables ? '<div class="actions"><button class="btn sec" data-lab="vider">Effacer ce qui a plus de 30 jours</button><button class="btn sec" data-lab="vider" data-tout="1">Tout effacer</button></div>' : ''}` : ''}${IMPORTER}</details>`;
}

function dessiner() {
  const corps = ouverte('#lab-accueil');
  if (!corps) return;
  const vives = actives(), rates = [E.mission, E.machine].filter((m) => m && m.erreur && !vives.includes(m) && cleDe(m) === suivie);
  const pages = E.cibles.filter((c) => c.genre === 'page'), file = pages.length ? fileHtml(vives.includes(E.mission) ? E.mission.id : '') : '', devant = enFile().some((d) => d.vise);
  const h = `${devant ? file : ''}${vives.map(enCours).join('')}${rates.map((m) => `<p class="prudence"><b>Pas de ${m.session ? 'session' : m.profil ? 'profil' : 'relevé'}</b> : ${esc(m.erreur)}.</p>`).join('')}
    ${vives.length ? '' : lancerHtml(pages, E.prevoir)}${E.cibles.length ? '' : '<p class="note">Rien à mesurer pour l\'instant : déclare une cible dans les réglages de l\'installation, section <code>[lab]</code>.</p>'}
    ${gardesHtml()}${devant ? '' : file}${vives.length ? '' : machineHtml()}${placeHtml()}`;
  if (h === dessiner.html) return;
  const deplies = [...corps.querySelectorAll('details')].filter((x) => x.open).map((x) => x.id);
  refaire(corps, dessiner.html = h);
  for (const id of deplies) if ($(`#${id}`)) $(`#${id}`).open = true;
}

const cleDe = (m) => m.id || `${m.cible}/${m.scenario}`; // une page a un numéro ; la machine n'en mène qu'une à la fois

async function charger() {
  relue = Date.now();
  const r = await api('lab/etat').catch(() => null);
  if (r && r.ok) { E = r.body; poserFile(E); renderAgents(); }
  else if (ouverte('#lab-accueil')) fail(`Le Lab ne répond pas : ${(r && r.body.erreur) || 'service injoignable'}`);
  return !!(r && r.ok);
}

// Rien ne se demande si la fenêtre est fermée, ou si rien n'est en cours.
async function suivre() {
  clearTimeout(minuteur);
  minuteur = null;
  const enCause = () => [...actives().map(cleDe), ...enFile().map((d) => d.id)];
  if (!ouverte('#lab-accueil') || !enCause().length) return;
  minuteur = -1; // une seule boucle, même quand labfile.js apprend une demande pendant celle-ci
  const r = document.hidden ? null : await api('lab/suivi').catch(() => null);
  if (r && r.ok) {
    const avant = enCause();
    Object.assign(E, r.body);
    poserFile(r.body);
    if (avant.some((x) => !enCause().includes(x))) {
      const rendue = [E.mission, E.machine].find((m) => m && (m.releve || m.profil_rendu || m.session_rendue) && !ACTIFS.includes(m.etat) && cleDe(m) === suivie);
      await charger();
      if (rendue && ouverte('#lab-accueil')) { suivie = ''; minuteur = null; return rendue.session_rendue ? ouvrirSession(rendue.session_rendue) : rendue.profil_rendu ? profil(rendue.profil_rendu) : ouvrir(rendue.releve); }
    }
    dessiner();
  }
  minuteur = setTimeout(suivre, RYTHME);
}

const accueil = (comment = aller) => comment(montrerAccueil, lienDe('lab'));

async function montrerAccueil() {
  R = null;
  dessiner.html = '';
  openSheet('<h3 id="sheet-title">Lab</h3>', `<div id="lab-accueil">${attendre('Lecture des relevés')}</div>`);
  $('.sheet').classList.add('large');
  if (await charger()) { dessiner(); suivre(); }
}

const profil = (id, comment) => ouvrirProfil(id, titreProfil, comment);

async function mesurer(btn, quoi = 'mesurer') {
  const c = E.cibles.find((x) => x.nom === btn.dataset.id);
  const r = await busy(btn, 'Lancement', () => post(`lab/${quoi}`, { cible: c.nom, scenario: c.scenarios[0] }).catch(() => null));
  if (!r || !r.ok) return fail(`Pas lancée : ${(r && r.body.erreur) || 'service injoignable'}`);
  Object.assign(E, r.body.mission ? { mission: r.body.mission } : { machine: r.body.machine });
  suivie = cleDe(r.body.mission || r.body.machine);
  dessiner();
  suivre();
}

async function servir(btn) {
  const m = await utiliser(btn);
  if (!m) return;
  E.mission = m;
  suivie = cleDe(m);
  dessiner();
  suivre();
}

async function arreter(btn) {
  await busy(btn, 'Arrêt', () => post('lab/arreter').catch(() => null));
  if (await charger()) { dessiner(); suivre(); }
}

// ── Un relevé ─────────────────────────────────────────────────────────────────

async function ouvrir(id, comment = aller) {
  const r = await api(`lab/releve/${id}`).catch(() => null);
  if (!r || !r.ok) return fail(`Relevé illisible : ${(r && r.body.erreur) || 'service injoignable'}`);
  if (!R || R.releve.cible !== r.body.releve.cible) ouvertes = new Set();
  return comment(() => (r.body.efface ? false : montrerReleve(r.body)));
}

function montrerReleve(lu) {
  R = lu;
  const x = R.releve;
  openSheet(`<div class="kicker">${esc([titreCible(x.cible), titreScenario(x.scenario).toLowerCase(), x.etiquette].filter(Boolean).join(' · '))}</div><h3 id="sheet-title">Relevé du ${esc(quand(x.t))}</h3>`, `<div id="lab-releve">${releveHtml(R, ouvertes)}</div>`);
  $('.sheet').classList.add('large');
  const autres = E.releves.filter((a) => a.id !== x.id && a.cible === x.cible && a.scenario === x.scenario);
  $('#lab-contre').innerHTML = autres.length ? `<div class="champs"><label>Avec<select id="lab-avec">${autres.map((a) =>
    `<option value="${esc(a.id)}"${R.comparaison && a.id === R.comparaison.avant ? ' selected' : ''}>${esc([quand(a.t), a.nom, a.etiquette, Object.values(E.references).includes(a.id) ? 'référence' : ''].filter(Boolean).join(' · '))}</option>`).join('')}</select></label></div>` : '';
  if (autres.length && !R.comparaison) comparer(); // d'autres existent, aucun du même appareil : le dire
  else $('#lab-ecart').innerHTML = comparaisonHtml(R.comparaison);
  $('#sheet-foot').innerHTML = `<div class="actions"><button class="btn sec" data-lab="accueil">Retour au Lab</button></div>`;
  $('#lab-releve [data-lab="reference"]').textContent = R.reference ? 'Ne plus le prendre pour référence' : 'Le prendre pour référence';
}

async function comparer() {
  const { id } = R.releve, r = await api(`lab/comparer/${$('#lab-avec').value}/${id}`).catch(() => null);
  if (!R || R.releve.id !== id || !ouverte('#lab-ecart')) return;
  $('#lab-ecart').innerHTML = r && r.ok ? comparaisonHtml(r.body.comparaison) : '<p class="note">Comparaison impossible : service injoignable.</p>';
}

async function reference(btn) {
  const retirer = R.reference, r = await busy(btn, 'Un instant', () => post('lab/reference', { releve: R.releve.id, retirer }).catch(() => null));
  if (!r || !r.ok) return fail('La référence n\'a pas changé : service injoignable');
  E.references = r.body.references;
  toast(retirer ? 'Référence retirée' : 'Les suivants se compareront à ce relevé');
  return ouvrir(R.releve.id, remplacer);
}

async function effacer(btn) {
  if (!btn.dataset.sur) { btn.dataset.sur = '1'; btn.textContent = 'Effacer pour de bon'; return undefined; }
  const r = await busy(btn, 'Un instant', () => post('lab/effacer', { releve: R.releve.id }).catch(() => null));
  if (!r || !r.ok) return fail('Pas effacé : service injoignable');
  R.efface = true; // « Retour » passe par-dessus
  return accueil(remplacer);
}

async function vider(btn) {
  if (!btn.dataset.sur) { btn.dataset.sur = '1'; btn.textContent = btn.dataset.tout ? 'Tout effacer pour de bon' : 'Effacer pour de bon'; return; }
  const r = await busy(btn, 'Un instant', () => post('lab/vider', { tout: !!btn.dataset.tout }).catch(() => null));
  if (!r || !r.ok) { fail('Pas effacé : service injoignable'); return; }
  toast(r.body.effaces ? `Effacés : ${r.body.effaces}` : 'Rien d\'aussi vieux');
  if (await charger()) dessiner();
}

// ── La tuile de la bande : le dernier relevé, ou la mesure en cours ───────────

function relire() {
  if (document.hidden || Date.now() - relue < GARDE) return;
  charger();
}

function tuile() {
  if (seul() || !proprio()) return '';
  const [dernier] = E ? E.releves : [], [s] = (E && E.sessions) || [], [m] = actives();
  if (!m && s && (!dernier || s.id > dernier.id)) return tuileHtml('session', s.id, 'Dernière session', heureDe(s.duree), [quand(s.t), s.etiquette || s.nom].filter(Boolean).join(' · '));
  const r = dernier, x = m || r;
  const dit = m ? 'En cours' : !r ? '—' : r.surveiller ? `${r.surveiller} à surveiller` : r.va ? 'Va bien' : 'Sans avis';
  const sous = m ? 'mesure' : r ? [quand(r.t), r.etiquette || r.nom].filter(Boolean).join(' · ') : E ? 'aucun relevé' : 'lecture';
  return tuileHtml(m || !r ? 'accueil' : 'ouvrir', m || !r ? '' : r.id, x ? accroche(x) : 'Lab', dit, sous);
}
const tuileHtml = (geste, id, titre, dit, sous) => `<button class="agent" data-lab="${geste}"${id ? ` data-id="${esc(id)}"` : ''}><span class="k"><span class="nom">${esc(titre)}</span></span><span class="v">${dit}</span><span class="s"><span>${esc(sous)}</span></span></button>`;

// ── Dans la page ──────────────────────────────────────────────────────────────

const GESTES = { viser, retirer, pret, fini, ...GESTES_PROFIL, ...GESTES_SESSION, utiliser: servir, effacerSession: (b) => GESTES_SESSION.effacerSession(b, accueil), effacerProfil: (b) => GESTES_PROFIL.effacerProfil(b, accueil), accueil: () => accueil(), plusDeGardes: () => { combien += 5 * LISTE; dessiner(); }, vider, mesurer: (b) => mesurer(b), profiler: (b) => mesurer(b, 'profiler'), profil: (b) => profil(b.dataset.id), arreter, reference, effacer, ouvrir: (b) => ouvrir(b.dataset.id), point: montrerPoint };
document.addEventListener('click', (e) => {
  const b = e.target.closest('[data-lab]');
  if (b) GESTES[b.dataset.lab](b);
});
for (const type of ['mouseover', 'focusin']) document.addEventListener(type, (e) => { if (e.target.dataset && e.target.dataset.lab === 'point') montrerPoint(e.target); });
document.addEventListener('change', (e) => {
  if (e.target.id === 'lab-page' && $('#lab-prevoir')) $('#lab-prevoir').textContent = (E.prevoir || {})[e.target.value] || '';
  if (e.target.id === 'lab-avec') comparer();
  if (e.target.id === 'lab-fichier') importer(e.target).then((id) => { if (id) charger().then(() => profil(id)); });
  changer(e.target);
});
document.addEventListener('input', (e) => { chercher(e.target); glisser(e.target); });
document.addEventListener('toggle', (e) => {
  deplier(e.target);
  const { mesure } = e.target.dataset || {};
  if (mesure) { if (e.target.open) ouvertes.add(mesure); else ouvertes.delete(mesure); }
}, true);
document.addEventListener('visibilitychange', () => { if (!document.hidden) suivre(); }); // on revient de l'app : le relevé est peut-être là

// Sa ligne vient avec les styles, dans « Plus », sous la consommation : comme elle, au propriétaire seul (styles/lab.css).
const styles = Object.assign(document.createElement('link'), { rel: 'stylesheet', href: new URL('../styles/lab.css', import.meta.url) });
styles.addEventListener('load', () => $('#conso').insertAdjacentHTML('afterend', `<button class="entree" id="lab" data-lab="accueil">${FIOLE}<span class="grow"><b>Lab</b><small>Ce qui ralentit l'app, et pourquoi</small></span>${ICON.suite}</button>`));
document.head.append(styles);

installer();
surChange(() => { if (E && ouverte('#lab-accueil')) { dessiner(); if (!minuteur) suivre(); } });

// `#lab` ouvre la fenêtre : l'adresse que donne un agent. `#lab=suite` : un appareil prêt revient de l'app, la demande suivante
// s'ouvre. `#lab=session-…` : la session qui vient de finir dans l'app.
nommer('lab', async (suite) => {
  await accueil();
  const [, session] = /^session-([\w-]+)$/.exec(suite || '') || [];
  if (session) ouvrirSession(session);
  else if (suite) enchainer();
});
proposer('lab', { de: 'Lab', nom: 'Dernière mesure', large: true, reservee: true, icone: FIOLE, tuile, relire });
