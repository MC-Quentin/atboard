// Ce que touche une PR (atboard/impact/) : la ligne de sa carte et des fenêtres « Valider » et « Fusionner », le détail, et un fichier avec ce
// qui l'utilise. En lecture seule. Les noms de fichiers viennent du dépôt : tous passent par `esc`.
import { $, esc, num } from './base.js';
import { branchByName, proprio } from './branches.js';
import { D } from './etat.js';
import { openBranch, openSheet } from './fiche.js';
import { openMerge } from './fusion.js';
import { ICON } from './icones.js';
import { attendre } from './parametres.js';
import { BRANCHE } from './reglages.js';
import { api } from './reseau.js';
import { plural, titleOf } from './textes.js';
import { ouvrirValider } from './valider.js';

const PAUSE = 2000; // ms avant de redemander ce qui se calcule encore
const REESSAI = 60000; // ms avant de redemander ce qui n'a pas pu se lire
const sus = new Map(); // tête d'une PR → ses comptes, ou { rate: quand }
const voulues = new Set();
let demande = null; // la prochaine demande de comptes
let T = null, pile = [], tour = 0; // la PR ouverte : { nom, tete, de, vu } ; les vues d'avant ; la dernière chose demandée

// ── La ligne ──────────────────────────────────────────────────────────────────

// « 3 composants, dont 1 par dépendance » ; ce qui n'est que supposé se dit aussi.
function phrase(x) {
  if (!x) return '<b>Ce qu\'elle touche</b> <small>lecture…</small>';
  if (x.rate) return '<b>Ce qu\'elle touche</b> <small>pas lu</small>';
  const n = num(x.directs) + num(x.indirects), par = num(x.indirects), doute = num(x.supposes);
  if (!n) return '<b>Touche</b> aucun fichier';
  return `<b>Touche</b> ${plural(n, 'composant')}${par ? `, dont ${par} par dépendance${doute ? ` <small>(${plural(doute, 'supposé')})</small>` : ''}` : ''}`;
}

// `de` : la fenêtre où « Retour » ramène ; vide depuis une carte.
export function toucheHtml(b, de = '') {
  const p = b.pr;
  if (!proprio() || !p || p.etat !== 'OPEN' || !p.tete) return '';
  const x = sus.get(p.tete);
  if (!x || x.rate && Date.now() - x.rate > REESSAI) vouloir(p.tete);
  return `<button class="touche" data-impact="ouvrir" data-nom="${esc(b.nom)}" data-tete="${esc(p.tete)}" data-de="${de}"><span>${phrase(x)}</span>${ICON.suite}</button>`;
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
  for (const el of document.querySelectorAll('.touche')) if (el.dataset.tete === tete) el.firstElementChild.innerHTML = phrase(x);
}

// ── Le détail ─────────────────────────────────────────────────────────────────

const vue = () => ($('#sheet-root').hidden ? null : $('#impact-vue'));
const nomDe = (composant) => (composant ? esc(composant) : 'Racine du dépôt');
const GESTES_DITS = { ajoute: '<span class="chip ok">ajouté</span>', retire: '<span class="chip wait">retiré</span>' };
const SUPPOSE = '<span class="chip wait">supposé</span>';
// Pourquoi un lien n'est que supposé, ou de qui on le tient (atboard/impact/resoudre.py).
const DITS = {
  entree: "importe ce paquet ; son fichier d'entrée est déduit",
  paquet: 'importe ce paquet, sans qu\'on sache quel fichier',
  nom: 'trouvé par son nom seulement',
  manifeste: 'dit en dépendre, sans import lu',
  projet: 'dit par le projet'
};
const ditDe = (x) => esc([DITS[x.genre], x.raison].filter(Boolean).join(' : ')); // la raison vient du module du projet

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

function detailHtml(vu) {
  const { directs, indirects, resume } = vu;
  if (!directs.length) return '<p class="empty">Cette PR ne change aucun fichier</p>';
  const encore = vu.encore.map((x) => `<p class="tou-doute"><b>Retiré, mais encore importé</b><code>${esc(x.chemin)}</code>, par ${x.par.map((c) => `<code>${esc(c)}</code>`).join(', ')}${x.total > x.par.length ? ` et ${num(x.total - x.par.length)} de plus` : ''}</p>`);
  return `<p class="tou-dit">${phrase(resume)}</p>${encore.join('')}
    <section class="bloc"><h4>Changés par cette PR<small>${num(resume.directs)}</small></h4>${directs.map((x) => directHtml(x, directs.length === 1)).join('')}${reste(resume.directs, directs.length, 'composant')}</section>
    <section class="bloc"><h4>Touchés par dépendance<small>${num(resume.indirects)}</small></h4>${indirects.map(indirectHtml).join('') || '<p class="empty">Aucun autre composant ne s\'en sert</p>'}${reste(resume.indirects, indirects.length, 'composant')}</section>
    ${testsHtml(vu)}${aSavoir(vu)}`;
}

function ouvrirVue(petit, titre, corps, lien = '') {
  openSheet(`<div class="kicker">${petit}</div><h3 id="sheet-title">${titre}</h3>`, `<div id="impact-vue">${corps}</div>`);
  $('.sheet').classList.add('large'); // la même hauteur d'une vue à l'autre
  $('#sheet-foot').innerHTML = `<div class="actions"><button class="btn sec" data-impact="retour">${ICON.retour}Retour</button>${lien}</div>`;
}
const illisible = (raison) => `<p class="empty">${raison}</p><div class="actions"><button class="btn sec" data-impact="refaire">Réessayer</button></div>`;

async function montrerDetail() {
  const n = ++tour, b = branchByName(T.nom), ici = T;
  ouvrirVue(b ? `${b.pr ? `#${num(b.pr.numero)} · ` : ''}${esc(titleOf(b))}` : esc(T.nom), 'Ce que touche cette PR', T.vu ? detailHtml(T.vu) : attendre('Lecture du dépôt'));
  if (T.vu) return;
  let r;
  do {
    if (r) await new Promise((suite) => { setTimeout(suite, PAUSE); }); // 202 : pas encore prêt
    if (n !== tour || !vue()) return;
    r = await api(`impact/detail?tete=${ici.tete}`).catch(() => null);
  } while (r && r.status === 202);
  if (n !== tour || !vue()) return;
  if (!r || !r.ok) { vue().innerHTML = illisible(esc((r && r.body.erreur) || 'Service injoignable')); return; }
  ici.vu = r.body;
  retenir(ici.tete, r.body.resume);
  vue().innerHTML = detailHtml(r.body);
}

// ── Un fichier ────────────────────────────────────────────────────────────────

function fichierOuvert(x) {
  const lien = (l) => fichierHtml(l.chemin, ditDe(l) ? `<em>${l.genre === 'projet' ? '' : `${SUPPOSE} `}${ditDe(l)}</em>` : '');
  const bloc = (titre, l, total, vide) => `<section class="bloc"><h4>${titre}<small>${num(total)}</small></h4>${l.length ? liste(l.map(lien)) + reste(total, l.length, 'fichier') : `<p class="empty">${vide}</p>`}</section>`;
  const chips = [x.langue, x.test && 'test'].filter(Boolean).map((c) => `<span class="chip">${esc(c)}</span>`).join('');
  const muet = x.langue && !x.lue ? `<p class="note">${esc(x.langue)} ne se lit pas ici, ou ce fichier est trop long : ce qu'il utilise n'est pas connu.</p>` : x.calcule ? '<p class="note">Il charge aussi du code par un nom calculé, impossible à suivre.</p>' : '';
  return `${chips ? `<div class="chips">${chips}</div>` : ''}${muet}${bloc('Utilisé par', x.utilise_par, x.utilise_par_total, 'Aucun import lu ne mène à ce fichier')}${x.langue && !x.lue ? '' : bloc('Utilise', x.utilise, x.utilise_total, 'Aucun autre fichier du dépôt')}<div class="fullsha">${esc(x.chemin)}</div>`;
}

async function montrerFichier(chemin) {
  const n = ++tour, nom = chemin.split('/').pop();
  const lien = D.depot ? `<a class="btn sec" href="${esc(`${D.depot}/blob/${T.tete}/${chemin.split('/').map(encodeURIComponent).join('/')}`)}" target="_blank" rel="noopener">GitHub ${ICON.ext}</a>` : '';
  ouvrirVue(esc(chemin.slice(0, -nom.length - 1)) || 'Racine du dépôt', esc(nom), attendre('Lecture du fichier'), lien);
  const r = await api(`impact/fichier?tete=${T.tete}&chemin=${encodeURIComponent(chemin)}`).catch(() => null);
  if (n !== tour || !vue()) return;
  vue().innerHTML = r && r.ok ? fichierOuvert(r.body) : illisible(esc(r && r.status === 404 ? "Ce fichier n'est pas dans cette version" : (r && r.body.erreur) || 'Service injoignable'));
}

// ── Les gestes ────────────────────────────────────────────────────────────────

const VERS = { fusion: openMerge, validation: ouvrirValider };

function retour() { // d'où l'on vient : la vue d'avant là où elle en était, sinon la fenêtre ou la fiche de la PR
  pile.pop();
  const avant = pile.at(-1);
  if (!avant) { tour++; return (VERS[T.de] || ((nom) => openBranch(nom, 'details')))(T.nom, T.tete); }
  avant.montrer();
  for (const x of document.querySelectorAll('.tou-pli')) if (avant.ouverts?.includes(x.querySelector('b').textContent)) x.open = true;
  $('#sheet-body').scrollTop = avant.haut || 0;
}

function aller(montrer) {
  const ici = pile.at(-1);
  if (ici) Object.assign(ici, { haut: $('#sheet-body').scrollTop, ouverts: [...document.querySelectorAll('.tou-pli')].filter((x) => x.open).map((x) => x.querySelector('b').textContent) });
  pile.push({ montrer });
  return montrer();
}

const GESTES = {
  ouvrir: ({ nom, tete, de }) => { T = { nom, tete, de, vu: null }; pile = []; return aller(montrerDetail); },
  fichier: ({ chemin }) => aller(() => montrerFichier(chemin)),
  refaire: () => pile.at(-1).montrer(),
  retour
};
export const gererImpact = (el) => GESTES[el.dataset.impact](el.dataset);
