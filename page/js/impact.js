// Ce que touche une PR (atboard/impact/) : la ligne de sa carte et des fenêtres « Valider » et « Fusionner », et le détail ; un de ses fichiers
// s'ouvre dans l'explorateur. Un seul geste y écrit : cocher un contrôle fait à la main (atboard/pr/a_la_main.py). Les noms de fichiers viennent du dépôt : tous passent par `esc`.
import { $, esc, fail, num, unfail } from './base.js';
import { branchByName, proprio } from './branches.js';
import { ouvrirFichier } from './explorateur.js';
import { openSheet } from './fiche.js';
import { ICON } from './icones.js';
import { SUPPOSE, ditDe } from './liens.js';
import { attendre } from './parametres.js';
import { aller, refaire } from './parcours.js';
import { BRANCHE } from './reglages.js';
import { api, post, schedule } from './reseau.js';
import { dayMonth, hhmm, plural, titleOf } from './textes.js';

const PAUSE = 2000; // ms avant de redemander ce qui se calcule encore
const REESSAI = 60000; // ms avant de redemander ce qui n'a pas pu se lire
const sus = new Map(); // tête d'une PR → ses comptes, ou { rate: quand }
const voulues = new Set();
let demande = null; // la prochaine demande de comptes
let T = null, tour = 0; // la PR ouverte : { nom, tete, vu } ; la dernière chose demandée

// ── La ligne ──────────────────────────────────────────────────────────────────

// « 3 composants, dont 1 par dépendance » ; ce qui n'est que supposé se dit aussi.
function phrase(x) {
  if (!x) return '<b>Ce qu\'elle touche</b> <small>lecture…</small>';
  if (x.rate) return '<b>Ce qu\'elle touche</b> <small>pas lu</small>';
  const n = num(x.directs) + num(x.indirects), par = num(x.indirects), doute = num(x.supposes);
  if (!n) return '<b>Touche</b> aucun fichier';
  return `<b>Touche</b> ${plural(n, 'composant')}${par ? `, dont ${par} par dépendance${doute ? ` <small>(${plural(doute, 'supposé')})</small>` : ''}` : ''}`;
}

// Ce que le projet demande de vérifier à la main et qui reste à faire, d'après la liste de contrôles de la PR.
function resteHtml(b) {
  const n = ((b && b.pr && b.pr.verifications) || []).filter((c) => c.cle.startsWith('main-') && c.etat !== 'reussi').length;
  return n ? ` <small>· ${plural(n, 'contrôle')} à la main</small>` : '';
}

// `de` : la fenêtre où « Retour » ramène ; vide depuis une carte.
export function toucheHtml(b) {
  const p = b.pr;
  if (!proprio() || !p || p.etat !== 'OPEN' || !p.tete) return '';
  const x = sus.get(p.tete);
  if (!x || x.rate && Date.now() - x.rate > REESSAI) vouloir(p.tete);
  return `<button class="touche" data-impact="ouvrir" data-nom="${esc(b.nom)}" data-tete="${esc(p.tete)}"><span>${phrase(x)}${resteHtml(b)}</span>${ICON.suite}</button>`;
}

function vouloir(tete, dans = 0) { // toutes les cartes d'un coup, une fois la page écrite
  voulues.add(tete);
  demande ||= setTimeout(demander, dans);
}

async function demander() {
  const tetes = [...voulues];
  voulues.clear();
  const r = await api(`impact/resumes?tetes=${tetes.join(',')}`).catch(() => null);
  demande = null;
  if (!r || !r.ok) return; // la page redemande toute seule quand elle se redessine
  for (const [tete, x] of Object.entries(r.body.resumes || {})) retenir(tete, x || { rate: Date.now() });
  if (!document.hidden) for (const tete of [...voulues, ...(r.body.attend || [])]) vouloir(tete, PAUSE); // une carte a pu en demander une autre entre-temps
}

function retenir(tete, x) { // sur place : ni la carte ni la fenêtre ouverte ne se redessinent
  sus.set(tete, x);
  for (const el of document.querySelectorAll('.touche')) if (el.dataset.tete === tete) el.firstElementChild.innerHTML = phrase(x) + resteHtml(branchByName(el.dataset.nom));
}

// ── Le détail ─────────────────────────────────────────────────────────────────

const vue = () => ($('#sheet-root').hidden ? null : $('#impact-vue'));
const nomDe = (composant) => (composant ? esc(composant) : 'Racine du dépôt');
const GESTES_DITS = { ajoute: '<span class="chip ok">ajouté</span>', retire: '<span class="chip wait">retiré</span>' };
function fichierHtml(chemin, plus = '') { // un dossier entier se nomme, il ne s'ouvre pas
  const coupe = chemin.lastIndexOf('/', chemin.length - 2) + 1, nom = `<b>${esc(chemin.slice(coupe))}</b>${coupe ? `<small>${esc(chemin.slice(0, coupe))}</small>` : ''}${plus}`;
  return chemin.endsWith('/') ? `<div class="tou-ligne">${nom}</div>` : `<button class="tou-ligne" data-impact="fichier" data-chemin="${esc(chemin)}">${nom}</button>`;
}
const liste = (lignes) => `<ul class="tou-liste">${lignes.map((x) => `<li>${x}</li>`).join('')}</ul>`;
const reste = (total, montres, mot) => (total > montres ? `<p class="note">Et ${plural(total - montres, mot)} de plus.</p>` : '');
const pliable = (tete, dit, corps, ouvert) => `<details class="tou-pli"${ouvert ? ' open' : ''}><summary><span class="grow"><b>${tete}</b>${dit ? `<small>${dit}</small>` : ''}</span></summary><div>${corps}</div></details>`;

function directHtml(x, seul) {
  const dit = [x.paquet && x.paquet !== x.nom ? esc(x.paquet) : '', plural(num(x.total), 'fichier'), x.tests ? `${plural(num(x.tests), 'test')} y ${x.tests > 1 ? 'passent' : 'passe'}` : ''].filter(Boolean).join(' · ');
  // Un fichier retiré n'est plus dans cette version : il se nomme sans s'ouvrir.
  const ligne = (f) => (f.geste === 'retire' ? fichierHtml(f.chemin, GESTES_DITS.retire).replace('<button', '<button disabled') : fichierHtml(f.chemin, GESTES_DITS[f.geste]));
  return pliable(nomDe(x.nom), dit, liste(x.fichiers.map(ligne)) + reste(x.total, x.fichiers.length, 'fichier'), seul);
}

function indirectHtml(x) {
  const maillon = (m, i) => (m.saute ? `<p class="note">… ${plural(num(m.saute), 'fichier')} entre les deux …</p>` : fichierHtml(m.chemin, i ? `<em>${ditDe(m) || 'utilise le précédent'}</em>` : '<em>changé par cette PR</em>'));
  return pliable(`${nomDe(x.nom)}${x.sur ? '' : ` ${SUPPOSE}`}`, `par ${nomDe(x.depuis)} · ${plural(num(x.total), 'fichier')}`, liste(x.chemin.map(maillon)) + (x.total > 1 ? `<p class="note">${plural(num(x.total) - 1, 'autre')} de ses fichiers en ${x.total > 2 ? 'dépendent' : 'dépend'} aussi.</p>` : ''));
}

function aSavoir(vu) {
  const b = branchByName(T.nom), out = [], ici = vu.non_lus.filter((x) => x.ici), ailleurs = vu.non_lus.filter((x) => !x.ici && x.depot);
  const compter = (l, cle) => l.map((x) => `${esc(x.langue)} (${num(x[cle])})`).join(', ');
  if (ici.length) out.push(`Pas lu dans cette PR : ${compter(ici, 'ici')}. Ce que ces fichiers utilisent, et qui les utilise, n'est pas connu.`);
  if (ailleurs.length) out.push(`Pas lu dans le dépôt : ${compter(ailleurs, 'depot')}. Un lien qui y passe ne se voit pas ici.`);
  if (vu.calcules.length) out.push(`Du code se charge par un nom calculé, impossible à suivre, dans ${vu.calcules.map((x) => `<code>${esc(x)}</code>`).join(', ')}.`);
  if (vu.coupe) out.push('Ce dépôt est trop gros pour être lu en entier : des liens manquent.');
  if (b && num(b.retard)) out.push(`Sa branche a ${plural(num(b.retard), 'commit')} de retard : ce qui est arrivé depuis sur ${esc(BRANCHE)} n'est pas compté.`);
  if (vu.resume.supposes) out.push('« Supposé » : aucun import lu ne le montre en entier. Le chemin dit pourquoi.');
  return out.length ? `<section class="bloc"><h4>À savoir</h4>${out.map((x) => `<p class="note">${x}</p>`).join('')}</section>` : '';
}

function testsHtml(vu) {
  const sans = vu.directs.filter((x) => x.tests === 0).map((x) => nomDe(x.nom)), n = num(vu.resume.tests);
  if (!n && !sans.length) return '';
  const tests = vu.tests.map((x) => fichierHtml(x.chemin, vu.directs.length > 1 ? `<em>${x.composants.map(nomDe).join(', ')}</em>` : ''));
  return `<section class="bloc"><h4>Tests</h4>${n ? pliable(`${plural(n, 'fichier')} de tests`, 'les plus proches du changement d\'abord', liste(tests) + reste(n, vu.tests.length, 'fichier')) : ''}
    ${sans.length ? `<p class="note">Aucun test relié par un import : ${sans.join(', ')}.</p>` : ''}</section>`;
}

// Ce que le projet fait vérifier à la main quand un de ces composants change : à cocher pour cette version, sans rien bloquer.
const ouDit = (c) => [esc(c.composants.join(', ')), c.fait ? `fait le ${dayMonth(c.fait)} à ${hhmm(c.fait)}` : c.avant ? 'fait sur une version d\'avant, à refaire' : 'pas fait'].filter(Boolean).join(' · ');
function mainHtml(controles) {
  return `<h4>À vérifier à la main<small>${controles.filter((c) => !c.fait).length || ''}</small></h4><div class="parts">${controles.map((c) => `<label class="part"><input type="checkbox" data-controle="${esc(c.cle)}"${c.fait ? ' checked' : ''}><span><b>${esc(c.nom)}</b><small>${ouDit(c)}</small></span></label>`).join('')}</div>
    <p class="note">Le projet les demande pour ce que cette PR touche. Coche ce que tu as fait sur cette version ; un nouveau commit les remet à faire. Rien n'est bloqué.</p>`;
}

document.addEventListener('change', async (e) => {
  const { controle } = e.target.dataset || {}, ici = T, ou = $('#impact-main'), p = ici && (branchByName(ici.nom) || {}).pr;
  if (!controle || !ou || !ici.vu) return;
  e.target.disabled = true;
  const r = await post('impact/cocher', { pr: p ? num(p.numero) : 0, tete: ici.tete, cle: controle, fait: e.target.checked }).catch(() => null);
  if (r && r.ok) { ici.vu.controles = r.body.controles; schedule(300); }
  if (T !== ici || $('#impact-main') !== ou) return;
  ou.innerHTML = mainHtml(ici.vu.controles); // refusé, la case dit de nouveau ce qui est vrai
  const x = [...ou.querySelectorAll('[data-controle]')].find((c) => c.dataset.controle === controle);
  if (x) x.focus({ preventScroll: true });
  if (r && r.ok) unfail(); else fail((r && r.body.erreur) || 'Service injoignable');
});

function detailHtml(vu) {
  const { directs, indirects, resume } = vu;
  if (!directs.length) return '<p class="empty">Cette PR ne change aucun fichier</p>';
  const encore = vu.encore.map((x) => `<p class="tou-doute"><b>Retiré, mais encore importé</b><code>${esc(x.chemin)}</code>, par ${x.par.map((c) => `<code>${esc(c)}</code>`).join(', ')}${x.total > x.par.length ? ` et ${num(x.total - x.par.length)} de plus` : ''}</p>`);
  return `<p class="tou-dit">${phrase(resume)}</p>${encore.join('')}
    ${(vu.controles || []).length ? `<section class="bloc" id="impact-main">${mainHtml(vu.controles)}</section>` : ''}
    <section class="bloc"><h4>Changés par cette PR<small>${num(resume.directs)}</small></h4>${directs.map((x) => directHtml(x, directs.length === 1)).join('')}${reste(resume.directs, directs.length, 'composant')}</section>
    <section class="bloc"><h4>Touchés par dépendance<small>${num(resume.indirects)}</small></h4>${indirects.map(indirectHtml).join('') || '<p class="empty">Aucun autre composant ne s\'en sert</p>'}${reste(resume.indirects, indirects.length, 'composant')}</section>
    ${testsHtml(vu)}${aSavoir(vu)}`;
}

function ouvrirVue(petit, titre, corps, lien = '') {
  openSheet(`<div class="kicker">${petit}</div><h3 id="sheet-title">${titre}</h3>`, `<div id="impact-vue">${corps}</div>`);
  $('.sheet').classList.add('large'); // la même hauteur d'une vue à l'autre
  if (lien) $('#sheet-foot').innerHTML = `<div class="actions">${lien}</div>`;
}
const illisible = (raison) => `<p class="empty">${raison}</p><div class="actions"><button class="btn sec" data-impact="refaire">Réessayer</button></div>`;

async function montrerDetail() {
  const n = ++tour, b = branchByName(T.nom), ici = T;
  ouvrirVue(b ? `${b.pr ? `#${num(b.pr.numero)} · ` : ''}${esc(titleOf(b))}` : esc(T.nom), 'Ce que touche cette PR', T.vu ? detailHtml(T.vu) : attendre('Lecture du dépôt'), b ? `<button class="btn sec" data-explorer="ouvrir" data-branche="${esc(T.nom)}">Explorer</button>` : '');
  if (T.vu) return;
  let r;
  do {
    if (r) await new Promise((suite) => { setTimeout(suite, PAUSE); }); // 202 : pas encore prêt
    if (n !== tour || !vue()) return;
    r = await api(`impact/detail?tete=${ici.tete}${b && b.pr ? `&pr=${num(b.pr.numero)}` : ''}`).catch(() => null);
  } while (r && r.status === 202);
  if (n !== tour || !vue()) return;
  if (!r || !r.ok) { vue().innerHTML = illisible(esc((r && r.body.erreur) || 'Service injoignable')); return; }
  ici.vu = r.body;
  retenir(ici.tete, r.body.resume);
  vue().innerHTML = detailHtml(r.body);
}

// ── Les gestes ────────────────────────────────────────────────────────────────

const GESTES = {
  ouvrir: ({ nom, tete }) => { const elle = { nom, tete, vu: null }; return aller(() => { T = elle; return montrerDetail(); }); }, // chaque étape garde sa PR
  fichier: ({ chemin }) => ouvrirFichier({ branche: T.nom, tete: T.tete, chemin }),
  refaire: () => refaire()
};
export const gererImpact = (el) => GESTES[el.dataset.impact](el.dataset);
