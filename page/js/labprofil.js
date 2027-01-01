// « Où part le temps » : un profil dans la fenêtre du Lab. Le classement d'abord, le graphe en flammes d'un toucher, et l'écart avec
// un autre profil. Rien ne passe devant le classement que ce qui dit de quoi il parle : au téléphone, c'est la réponse cherchée.
// Chargé par lab.js, donc seulement si le Lab est allumé.
import { $, busy, esc, fail } from './base.js';
import { openSheet } from './fiche.js';
import { agrandir, poser, teintesDe } from './flammes.js';
import { GROUPES, TRIS, dire, part, postes, reste } from './labarbre.js';
import { quand } from './labreleve.js';
import { attendre } from './parametres.js';
import { aller, remplacer } from './parcours.js';
import { api, post } from './reseau.js';
import { plural } from './textes.js';

const DIX = 10, PLUS = 100;
const RESSOURCES = { processeur: 'Processeur', carte_graphique: 'Carte graphique', memoire: 'Mémoire', projet: 'Le projet' };
const VERDICTS = { mieux: ['ok', 'a maigri'], moins_bien: ['ko', 'a grossi'], pas_net: ['', 'pas net'], sans_avis: ['', 'sans avis'] };
const VUES = { classement: 'Classement', graphe: 'Graphe' };
let P = null; // { profil, autres, teintes, ressource, piste, par, tri, cherche, combien, contre, ecart, vue, pose, haut }

const pistesDe = (r) => P.profil.pistes.filter((p) => p.ressource === r);
const pisteIci = () => P.profil.pistes.find((p) => p.id === P.piste);
const ecartIci = () => P.ecart && P.ecart.comparable && P.ecart.pistes.find((p) => p.id === P.piste);
const options = (l, choisi) => l.map(([v, dit]) => `<option value="${esc(v)}"${v === choisi ? ' selected' : ''}>${esc(dit)}</option>`).join('');
const texte = (x) => esc(x).replace(/`([^`]+)`/g, '<code>$1</code>'); // une raison cite parfois une commande
const versionDe = ({ version: v }) => (v && v.commit ? v.commit.slice(0, 7) : '');

// ── Le classement ─────────────────────────────────────────────────────────────

const ou = (x) => [x.famille, x.fichier && `${x.fichier}${x.ligne ? `:${x.ligne}` : ''}`].filter(Boolean).join(' · ');

function posteHtml(x, k, p, plus) {
  const { tri } = P, memoire = p.unite === 'octets', large = tri === 'total' ? x.partTotal : x.part;
  const valeur = tri === 'appels' ? `${Math.round(x.appels).toLocaleString('fr-FR')} ×` : tri === 'image' ? `${dire(x.image, p.unite)}` : part(large);
  const details = memoire ? [dire(x.propre, p.unite)] : [`propre ${dire(x.propre, p.unite)}`, `total ${dire(x.total, p.unite)}`, x.appels ? `${Math.round(x.appels).toLocaleString('fr-FR')} ×` : '', x.image && tri !== 'image' ? `${dire(x.image, p.unite)} par image` : ''];
  return `<li><button data-lab="poste" data-id="${x.noeud}"><span class="po-n">${k + 1}</span><span class="qui"><b>${esc(x.nom)}</b>${ou(x) ? `<small>${esc(ou(x))}</small>` : ''}</span><strong>${valeur}</strong>
    <span class="po-part"><i style="width:${(100 * Math.min(1, (x[tri] || 0) / (plus || 1))).toFixed(1)}%"></i></span><small class="dits">${details.filter(Boolean).join(' · ')}</small></button></li>`;
}

const suiteHtml = (reste) => (reste > 0 ? `<button class="voir-suite" data-lab="postes">Voir plus (${reste} de plus)</button>` : '');

function classementHtml(p) {
  const l = postes(P.profil, p, P), vus = l.slice(0, P.combien), plus = l.length ? l[0][P.tri] : 0;
  return `${vus.length ? `<ol class="postes">${vus.map((x, k) => posteHtml(x, k, p, plus)).join('')}</ol>` : `<p class="note">${P.cherche ? 'Aucun poste de ce nom.' : 'Rien n\'y est nommé.'}</p>`}
    ${suiteHtml(l.length - vus.length)}
    ${reste(P.profil, p).map((x) => `<p class="sans-nom"><span>${x.nom === '(au repos)' ? 'Au repos : ce fil n\'avait rien à faire' : 'Non attribué : du temps écoulé que rien ne nomme'}</span><b>${part(x.part)}</b><small>${dire(x.propre, p.unite)}</small></p>`).join('')}`;
}

// ── L'écart avec un autre ─────────────────────────────────────────────────────

function ecartsHtml(p, e) {
  const memoire = p.unite === 'octets', lire = (v) => (memoire ? dire(v, p.unite) : part(v)), mot = P.cherche.trim().toLowerCase();
  const total = P.tri === 'total', de = (x) => (total ? [x.avant_total, x.apres_total, x.verdict_total] : [x.avant, x.apres, x.verdict]), net = (x) => ['moins_bien', 'mieux'].includes(de(x)[2]);
  const l = e.lignes.filter((x) => !mot || `${x.nom} ${x.fichier}`.toLowerCase().includes(mot)).sort((a, b) => net(b) - net(a) || Math.abs(de(b)[1] - de(b)[0]) - Math.abs(de(a)[1] - de(a)[0])), vus = l.slice(0, P.combien);
  return `<ul class="ecarts">${vus.map((x) => {
    const [avant, apres, verdict] = de(x), [cls, dit] = VERDICTS[verdict], quoi = x.neuf ? 'nouveau' : x.disparu ? 'disparu' : '';
    return `<li class="ecart"><span>${esc(x.nom)}</span><span class="chip ${cls}">${dit}</span><small>${lire(avant)} → ${lire(apres)}${quoi ? ` · ${quoi}` : ''}${x.fichier ? ` · ${esc(x.fichier)}` : ''}</small></li>`;
  }).join('') || '<li class="note">Aucun poste de ce nom.</li>'}</ul>${suiteHtml(l.length - vus.length)}
    <p class="note">${memoire ? 'En octets.' : 'En part du temps écoulé.'} « Pas net » : l'écart ne dépasse pas le bruit des passages, ou il est trop petit.</p>`;
}

const reservesHtml = () => {
  const e = P.ecart;
  if (!e) return '';
  if (!e.comparable) return `<p class="prudence"><b>Ces deux profils ne se comparent pas</b> : ${esc(e.obstacles.join(', '))}.</p>`;
  return `${e.reserves.map((x) => `<p class="note">À garder en tête : ${esc(x)}.</p>`).join('')}${ecartIci() ? '' : '<p class="note">L\'autre profil n\'a pas cette piste.</p>'}`;
};

// ── La fenêtre ────────────────────────────────────────────────────────────────

const nomDuProfil = (a) => [quand(a.t), a.nom, versionDe(a), a.etiquette].filter(Boolean).join(' · ');

// Le fil, et ce qu'il faut savoir avant de lire ses chiffres.
function teteHtml(p) {
  const l = pistesDe(P.ressource), avis = [p.declare ? '<b>Déclaré par l\'app, pas mesuré ici.</b>' : '', p.cumule ? 'Plusieurs fils à la fois : leur somme n\'est pas du temps écoulé, les parts sont celles de ce qu\'ils ont pris.' : ''].filter(Boolean);
  return `${l.length > 1 ? `<select id="lab-piste" aria-label="Lequel">${options(l.map((x) => [x.id, x.titre]), p.id)}</select>` : `<h4 class="lequel">${esc(p.titre)}</h4>`}${avis.length ? `<p class="note">${avis.join(' ')}</p>` : ''}`;
}

function trierHtml(p) {
  const tris = Object.entries(TRIS).filter(([t]) => (t !== 'appels' || p.appels) && (t !== 'image' || p.images));
  return `${p.unite === 'octets' ? '' : `<label>Classer par<select id="lab-tri">${options(ecartIci() ? tris.slice(0, 2) : tris, P.tri)}</select></label>`}<label>Regrouper<select id="lab-par">${options(Object.entries(GROUPES), P.par)}</select></label>`;
}

const absentsHtml = () => P.profil.absents.filter((x) => x.ressource === P.ressource).map((x) => `<p class="absente"><b>${esc(x.titre)} : absent</b><small>${texte(x.raison)}.</small></p>`).join('');

function sourceHtml(p) {
  const duree = p.unite === 'µs' ? `${dire(p.durees.reduce((s, x) => s + x, 0) / p.durees.length, p.unite)} par passage` : '', dits = [p.declare ? '' : p.source, duree].filter(Boolean);
  return dits.length ? `<p class="note">${esc(dits.join(' · '))}.</p>` : '';
}

// Replié, il dit encore ce qui change la lecture : une comparaison ou une recherche en cours ne s'oublie pas.
function direPlus() {
  const { contre, cherche, autres, vue } = P, autre = autres.find((a) => a.id === contre), graphe = vue === 'graphe', cherchant = cherche.trim() && !graphe;
  const faits = [autre ? `Comparé avec ${nomDuProfil(autre)}` : '', cherchant ? `« ${cherche.trim()} »` : ''].filter(Boolean);
  $('#lab-plus summary span').textContent = faits.join(' · ') || (!autres.length ? 'Chercher un nom' : graphe ? 'Comparer' : 'Comparer, chercher');
  $('#lab-plus').hidden = graphe && !autres.length;
  $('#lab-cherche').hidden = graphe; // elle ne trie que le classement
}

function dessinerClassement() {
  const p = pisteIci(), e = ecartIci();
  if (p) $('#lab-classement').innerHTML = e ? ecartsHtml(p, e) : classementHtml(p);
  direPlus();
}

// Une vue à la fois. Le graphe ne se calcule qu'en s'ouvrant, et garde son bloc agrandi tant que le fil et la comparaison restent les mêmes.
function dessinerVue() {
  const p = pisteIci(), graphe = P.vue === 'graphe', e = ecartIci();
  for (const b of $('#lab-vues').children) b.setAttribute('aria-pressed', b.dataset.id === P.vue);
  $('#lab-trier').hidden = graphe;
  $('#lab-classement').hidden = graphe;
  $('#lab-flammes').hidden = !graphe;
  direPlus();
  if (!p || !graphe || P.pose) return;
  P.pose = true;
  poser($('#lab-flammes'), { profil: P.profil, piste: p, teintes: P.teintes, ecarts: e ? e.noeuds : null, oisif: reste(P.profil, p).reduce((s, x) => s + x.part, 0) });
}

// Du graphe, on retrouve le classement où on l'avait laissé.
function voir(vue) {
  if (vue === P.vue) return;
  const corps = $('.sheet-body');
  if (vue === 'graphe') P.haut = corps.scrollTop;
  P.vue = vue;
  dessinerVue();
  if (vue === 'classement') corps.scrollTop = P.haut;
  else $('#lab-vues').scrollIntoView({ block: 'nearest' });
}

function dessiner() {
  const p = pisteIci();
  if (p && ((P.tri === 'appels' && !p.appels) || (P.tri === 'image' && !p.images) || (ecartIci() && !['propre', 'total'].includes(P.tri)))) P.tri = 'propre';
  for (const b of $('#lab-ressources').children) b.setAttribute('aria-pressed', b.dataset.id === P.ressource);
  $('#lab-tete').innerHTML = p ? teteHtml(p) : absentsHtml() || '<p class="absente"><b>Absent</b><small>Rien dans ce profil n\'en parle.</small></p>';
  $('#lab-lecture').hidden = !p;
  if (!p) return;
  $('#lab-trier').innerHTML = trierHtml(p);
  $('#lab-reserves').innerHTML = reservesHtml();
  $('#lab-source').innerHTML = `${sourceHtml(p)}${absentsHtml()}`;
  P.pose = false;
  dessinerClassement();
  dessinerVue();
}

function montrer(lu, titre) {
  const { profil: x, autres } = lu, [premiere] = x.pistes;
  // Ce qui dit le plus d'abord : ce que l'app nomme, sinon ce que le navigateur a vu.
  P = { profil: x, autres, teintes: teintesDe(x), ressource: premiere.ressource, piste: premiere.id, par: 'nom', tri: 'propre', cherche: '', combien: DIX, contre: '', ecart: null, vue: 'classement', pose: false, haut: 0 };
  openSheet(`<div class="kicker">${esc([titre(x), x.etiquette].filter(Boolean).join(' · '))}</div><h3 id="sheet-title">Où part le temps</h3>`, `<div id="lab-profil">
    <div class="ressources" id="lab-ressources" role="group" aria-label="Ressource">${Object.entries(RESSOURCES).map(([r, dit]) => `<button data-lab="ressource" data-id="${r}" aria-pressed="false"${pistesDe(r).length ? '' : ' class="vide"'}>${dit}</button>`).join('')}</div>
    <div id="lab-tete"></div>
    <div id="lab-lecture"><div class="seg" id="lab-vues" role="group" aria-label="Montrer">${Object.entries(VUES).map(([v, dit]) => `<button data-lab="vue" data-id="${v}" aria-pressed="false">${dit}</button>`).join('')}</div>
      <div class="champs trier" id="lab-trier"></div>
      <details class="repli" id="lab-plus"><summary><span></span></summary>
        ${autres.length ? `<select id="lab-autre" aria-label="Comparer avec">${options([['', 'Comparer avec un autre profil'], ...autres.map((a) => [a.id, nomDuProfil(a)])], '')}</select>` : ''}
        <input id="lab-cherche" type="search" placeholder="Chercher un nom" aria-label="Chercher un nom" autocomplete="off"></details>
      <div id="lab-reserves"></div><div id="lab-classement"></div><div id="lab-flammes"></div><div id="lab-source"></div></div>
    ${x.avertissements.map((a) => `<p class="prudence"><b>Attention</b> : ${esc(a)}.</p>`).join('')}
    <p class="note">${esc([quand(x.t), x.conditions.nom, versionDe(x), x.protocole.duree ? `${x.protocole.passages} × ${x.protocole.duree} s` : ''].filter(Boolean).join(' · '))}</p>
    <p class="note">${x.cout ? `Profiler a coûté ${esc(String(x.cout.valeur).replace('.', ','))} ${esc(x.cout.unite)}. ` : ''}Un profil ralentit ce qu'il regarde : il dit où part le temps, pas à quelle vitesse va le logiciel.</p>
    ${x.session ? '' : '<button class="retirer" data-lab="effacerProfil">Effacer ce profil</button>'}</div>`);
  $('.sheet').classList.add('large');
  $('#sheet-foot').innerHTML = `<div class="actions"><button class="btn sec" ${x.session ? `data-lab="session" data-id="${esc(x.session)}">Retour à la session` : 'data-lab="accueil">Tous les profils'}</button></div>`;
  dessiner();
}

// `titre` : ce que lab.js sait dire de la cible et du scénario. `quoi` : `session`, pour un moment d'une session (labsession.js).
export async function ouvrirProfil(id, titre, comment = aller, quoi = 'profil') {
  const r = await api(`lab/${quoi}/${id}`).catch(() => null);
  if (!r || !r.ok) return fail(`Profil illisible : ${(r && r.body.erreur) || 'service injoignable'}`);
  return comment(() => (r.body.efface ? false : montrer(r.body, titre)));
}

async function comparer() {
  const { id } = P.profil, avant = P.contre, { par } = P;
  if (!avant) { P.ecart = null; return dessiner(); }
  $('#lab-reserves').innerHTML = attendre('Comparaison');
  const r = await api(`lab/profil-comparer/${avant}/${id}?par=${par}`).catch(() => null);
  if (!P || P.profil.id !== id || P.contre !== avant || P.par !== par || !$('#lab-profil')) return undefined;
  if (!r || !r.ok) { P.ecart = null; dessiner(); return fail('Comparaison impossible : service injoignable'); }
  P.ecart = r.body.comparaison;
  return dessiner();
}

// ── Les gestes ────────────────────────────────────────────────────────────────

export const GESTES_PROFIL = {
  ressource: (b) => { P.ressource = b.dataset.id; const [p] = pistesDe(P.ressource); P.piste = p ? p.id : ''; P.combien = DIX; dessiner(); },
  postes: () => { P.combien += PLUS; dessinerClassement(); },
  vue: (b) => voir(b.dataset.id),
  poste: (b) => { voir('graphe'); agrandir(Number(b.dataset.id), true); },
  effacerProfil: async (b, fin) => {
    if (!b.dataset.sur) { b.dataset.sur = '1'; b.textContent = 'Effacer pour de bon'; return undefined; }
    const r = await busy(b, 'Un instant', () => post('lab/profil-effacer', { profil: P.profil.id }).catch(() => null));
    return r && r.ok ? fin(remplacer) : fail('Pas effacé : service injoignable');
  },
};

export function changer({ id, value }) {
  if (id === 'lab-piste') { P.piste = value; P.combien = DIX; dessiner(); }
  if (id === 'lab-tri') { P.tri = value; dessinerClassement(); }
  if (id === 'lab-par') { P.par = value; P.combien = DIX; if (P.contre) comparer(); else dessinerClassement(); }
  if (id === 'lab-autre') { P.contre = value; P.combien = DIX; comparer(); }
}
export function chercher({ id, value }) { if (id === 'lab-cherche') { P.cherche = value; dessinerClassement(); } }

// ── Dans l'accueil du Lab ─────────────────────────────────────────────────────

export const profilsHtml = (l, titre) => `<section class="bloc"><h4>Où part le temps</h4>${l.length ? `<ul class="passees">${l.map((p) =>
  `<li><button data-lab="profil" data-id="${esc(p.id)}"><b>${esc(titre(p))}</b><small>${esc([quand(p.t), p.nom, versionDe(p), p.etiquette, plural(p.pistes.length, 'piste')].filter(Boolean).join(' · '))}</small></button></li>`).join('')}</ul>` : '<p class="note">Aucun profil pour l\'instant.</p>'}
  <label class="importer">Importer un profil enregistré ailleurs<input type="file" id="lab-fichier"></label><p class="note">Chrome (trace, .cpuprofile), Firefox Profiler, perf, piles repliées ; compressé ou non, 24 Mo au plus.</p></section>`;

// L'identifiant du profil, ou rien : la page a dit pourquoi.
export async function importer(champ) {
  const [f] = champ.files;
  champ.value = '';
  if (!f) return '';
  const place = champ.closest('.importer');
  place.classList.add('occupe');
  const r = await api('joindre/~lab-profil', { method: 'POST', headers: { 'Content-Type': 'application/octet-stream', 'X-atboard-Nom': encodeURIComponent(f.name.slice(0, 60)) }, body: f }).catch(() => null);
  place.classList.remove('occupe');
  if (r && r.ok) return r.body.profil;
  fail(`Pas importé : ${(r && r.body.erreur) || 'service injoignable'}`);
  return '';
}
