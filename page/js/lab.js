// La fenêtre du Lab (docs/lab.md) : choisir ce qu'on mesure, lancer, suivre, lire, comparer. main.js ne charge ce fichier que si le
// Lab est allumé ; il pose lui-même ses styles et son bouton, et rien d'autre dans la page ne le connaît.
import { lienDe, nommer } from './adresse.js';
import { proposer, renderAgents } from './bandeau.js';
import { $, busy, esc, fail, toast } from './base.js';
import { proprio } from './branches.js';
import { openSheet } from './fiche.js';
import { ICON } from './icones.js';
import { montrerPoint } from './labcourbe.js';
import { enchainer, enFile, fileHtml, fini, installer, poserFile, pret, retirer, surChange, viser } from './labfile.js';
import { GESTES_PROFIL, changer, chercher, importer, ouvrirProfil, profilsHtml } from './labprofil.js';
import { GESTES_SESSION, deplier, enCoursHtml, glisser, lancerHtml, ouvrirSession, sessionsHtml, utiliser } from './labsession.js';
import { comparaisonHtml, quand, releveHtml } from './labreleve.js';
import { effacerTrace, importerTrace, tracesHtml } from './labtrace.js';
import { seul } from './machine.js';
import { attendre, refaire } from './parametres.js';
import { aller, remplacer } from './parcours.js';
import { BRANCHE } from './reglages.js';
import { api, post } from './reseau.js';

const FIOLE = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 3h6M10 3v6L4.6 18.4A1.8 1.8 0 0 0 6.2 21h11.6a1.8 1.8 0 0 0 1.6-2.6L14 9V3M7.5 15h9"/></svg>';
const GENRES = { page: 'Page web', service: 'Service', conteneur: 'Conteneur', processus: 'Processus', commande: 'Commande' };
const ACTIFS = ['attend', 'lancee', 'en_cours'];
const RYTHME = 2000, GARDE = 60000; // la mesure en cours se redemande toutes les deux secondes, la tuile une fois par minute au plus
let E = null, R = null, relue = 0; // ce que dit le service ; le relevé ouvert ; quand il a été demandé
let cible = '', scenario = '', minuteur = null, suivie = '', ouvertes = new Set(); // suivie : la mesure lancée d'ici, dont le relevé s'ouvrira seul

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

function choixHtml() {
  if (!E.cibles.length) return '<p class="note">Rien à mesurer pour l\'instant : déclare une cible dans les réglages de l\'installation, section <code>[lab]</code>.</p>';
  const c = E.cibles.find((x) => x.nom === cible) || E.cibles[0];
  cible = c.nom;
  if (!c.scenarios.includes(scenario)) [scenario] = c.scenarios;
  const { consigne, protocole: p } = E.scenarios[scenario];
  return `<div class="champs"><label>Quoi<select id="lab-cible">${E.cibles.map((x) => `<option value="${esc(x.nom)}"${x === c ? ' selected' : ''}>${esc(x.titre)} (${GENRES[x.genre].toLowerCase()})</option>`).join('')}</select></label>
    <label>Comment<select id="lab-scenario">${c.scenarios.map((s) => `<option value="${esc(s)}"${s === scenario ? ' selected' : ''}>${esc(titreScenario(s))}</option>`).join('')}</select></label></div>
    <p class="note">${esc(consigne)} ${p.chauffe && c.genre !== 'commande' ? `${p.chauffe} s de chauffe, puis ` : ''}${p.passages} × ${p.duree} s.</p>
    <div class="actions"><button class="btn" data-lab="mesurer">Mesurer</button><button class="btn sec" data-lab="profiler">Où part le temps</button></div>`;
}

const versionDe = ({ version: v }) => (v && v.commit ? `${v.vue === 'apercu' ? 'aperçu' : BRANCHE} ${v.commit.slice(0, 7)}` : '');

function passeeHtml(r) {
  const avis = r.surveiller ? `<span class="chip wait">${r.surveiller} à surveiller</span>` : r.va ? '<span class="chip ok">va bien</span>' : '';
  const reference = Object.values(E.references).includes(r.id) ? '<span class="chip acc">référence</span>' : '';
  return `<li><button data-lab="ouvrir" data-id="${esc(r.id)}"><b>${esc(accroche(r))}</b><small>${esc([quand(r.t), r.nom, versionDe(r), r.etiquette].filter(Boolean).join(' · '))}</small>${avis || reference ? `<span class="chips">${avis}${reference}</span>` : ''}</button></li>`;
}

function dessiner() {
  const corps = ouverte('#lab-accueil');
  if (!corps) return;
  const vives = actives(), rates = [E.mission, E.machine].filter((m) => m && m.erreur && !vives.includes(m) && cleDe(m) === suivie);
  const file = E.cibles.some((c) => c.genre === 'page') ? fileHtml(vives.includes(E.mission) ? E.mission.id : '') : '', devant = enFile().some((d) => d.vise);
  const h = `${devant ? file : ''}${vives.map(enCours).join('')}${rates.map((m) => `<p class="prudence"><b>Pas de ${m.session ? 'session' : m.profil ? 'profil' : 'relevé'}</b> : ${esc(m.erreur)}.</p>`).join('')}${vives.length ? '' : `${lancerHtml(E.cibles.filter((c) => c.genre === 'page'))}${choixHtml()}`}${devant ? '' : file}${tracesHtml(E)}${sessionsHtml(E.sessions || [])}
    <section class="bloc"><h4>Relevés</h4>${E.releves.length ? `<ul class="passees">${E.releves.map(passeeHtml).join('')}</ul>` : '<p class="note">Aucun pour l\'instant.</p>'}</section>${profilsHtml(E.profils || [], titreProfil)}`;
  if (h !== dessiner.html) refaire(corps, dessiner.html = h);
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

const relireAccueil = () => charger().then((lu) => { if (lu && ouverte('#lab-accueil')) dessiner(); });
const profil = (id, comment) => ouvrirProfil(id, titreProfil, comment);

async function mesurer(btn, quoi = 'mesurer') {
  const r = await busy(btn, 'Lancement', () => post(`lab/${quoi}`, { cible, scenario }).catch(() => null));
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
  $('#sheet-foot').innerHTML = `<div class="actions"><button class="btn sec" data-lab="accueil">Tous les relevés</button></div>`;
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

// ── La tuile de la bande : le dernier relevé, ou la mesure en cours ───────────

function relire() {
  if (document.hidden || Date.now() - relue < GARDE) return;
  charger();
}

function tuile() {
  if (seul() || !proprio()) return '';
  const [r] = E ? E.releves : [], [m] = actives(), x = m || r;
  const dit = m ? 'En cours' : !r ? '—' : r.surveiller ? `${r.surveiller} à surveiller` : r.va ? 'Va bien' : 'Sans avis';
  const sous = m ? 'mesure' : r ? [quand(r.t), r.etiquette || r.nom].filter(Boolean).join(' · ') : E ? 'aucun relevé' : 'lecture';
  return `<button class="agent" data-lab="${m || !r ? 'accueil' : 'ouvrir'}"${m || !r ? '' : ` data-id="${esc(r.id)}"`}><span class="k"><span class="nom">${esc(x ? accroche(x) : 'Lab')}</span></span><span class="v">${dit}</span><span class="s"><span>${esc(sous)}</span></span></button>`;
}

// ── Dans la page ──────────────────────────────────────────────────────────────

const GESTES = { viser, retirer, pret, fini, ...GESTES_PROFIL, ...GESTES_SESSION, utiliser: servir, effacerSession: (b) => GESTES_SESSION.effacerSession(b, accueil), effacerTrace: (b) => effacerTrace(b, relireAccueil), effacerProfil: (b) => GESTES_PROFIL.effacerProfil(b, accueil), accueil: () => accueil(), mesurer: (b) => mesurer(b), profiler: (b) => mesurer(b, 'profiler'), profil: (b) => profil(b.dataset.id), arreter, reference, effacer, ouvrir: (b) => ouvrir(b.dataset.id), point: montrerPoint };
document.addEventListener('click', (e) => {
  const b = e.target.closest('[data-lab]');
  if (b) GESTES[b.dataset.lab](b);
});
for (const type of ['mouseover', 'focusin']) document.addEventListener(type, (e) => { if (e.target.dataset && e.target.dataset.lab === 'point') montrerPoint(e.target); });
document.addEventListener('change', (e) => {
  if (e.target.id === 'lab-cible') { cible = e.target.value; dessiner(); }
  if (e.target.id === 'lab-scenario') { scenario = e.target.value; dessiner(); }
  if (e.target.id === 'lab-avec') comparer();
  if (e.target.id === 'lab-fichier') importer(e.target).then((id) => { if (id) charger().then(() => profil(id)); });
  if (e.target.id === 'lab-trace') importerTrace(e.target).then((faite) => faite && relireAccueil());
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
styles.addEventListener('load', () => $('#conso').insertAdjacentHTML('afterend', `<button class="entree" id="lab" data-lab="accueil">${FIOLE}<span class="grow"><b>Lab</b><small>Mesurer ce que consomme le projet</small></span>${ICON.suite}</button>`));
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
proposer('lab', { de: 'Lab', nom: 'Dernier relevé', large: true, reservee: true, icone: FIOLE, tuile, relire });
