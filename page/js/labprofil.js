// « Où part le temps » : un profil dans la fenêtre du Lab. Le classement d'abord, le graphe en flammes ensuite, et l'écart avec un autre profil.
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
let P = null; // { profil, autres, teintes, ressource, piste, par, tri, cherche, combien, contre, ecart, titre }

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

function classementHtml(p) {
  const l = postes(P.profil, p, P), vus = l.slice(0, P.combien), plus = l.length ? l[0][P.tri] : 0;
  return `${vus.length ? `<ol class="postes">${vus.map((x, k) => posteHtml(x, k, p, plus)).join('')}</ol>` : `<p class="note">${P.cherche ? 'Aucun poste de ce nom.' : 'Rien n\'y est nommé.'}</p>`}
    ${l.length > vus.length ? `<button class="retirer" data-lab="postes">Voir plus (${l.length - vus.length} de plus)</button>` : ''}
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
  }).join('') || '<li class="note">Aucun poste de ce nom.</li>'}</ul>${l.length > vus.length ? `<button class="retirer" data-lab="postes">Voir plus (${l.length - vus.length} de plus)</button>` : ''}
    <p class="note">${memoire ? 'En octets.' : 'En part du temps écoulé.'} « Pas net » : l'écart ne dépasse pas le bruit des passages, ou il est trop petit.</p>`;
}

const reservesHtml = () => {
  const e = P.ecart;
  if (!e) return '';
  if (!e.comparable) return `<p class="prudence"><b>Ces deux profils ne se comparent pas</b> : ${esc(e.obstacles.join(', '))}.</p>`;
  return `${e.reserves.map((x) => `<p class="note">À garder en tête : ${esc(x)}.</p>`).join('')}${ecartIci() ? '' : '<p class="note">L\'autre profil n\'a pas cette piste.</p>'}`;
};

// ── La fenêtre ────────────────────────────────────────────────────────────────

function pisteHtml() {
  const p = pisteIci(), absents = P.profil.absents.filter((x) => x.ressource === P.ressource).map((x) => `<p class="absente"><b>${esc(x.titre)} : absent</b><small>${texte(x.raison)}.</small></p>`).join('');
  if (!p) return absents || '<p class="absente"><b>Absent</b><small>Rien dans ce profil n\'en parle.</small></p>';
  const l = pistesDe(P.ressource), memoire = p.unite === 'octets', tris = Object.entries(TRIS).filter(([t]) => (t !== 'appels' || p.appels) && (t !== 'image' || p.images)), e = ecartIci();
  const duree = p.unite === 'µs' ? `${dire(p.durees.reduce((s, x) => s + x, 0) / p.durees.length, p.unite)} par passage` : '';
  return `${l.length > 1 ? `<label class="lequel">Lequel<select id="lab-piste">${options(l.map((x) => [x.id, x.titre]), p.id)}</select></label>` : `<h4 class="lequel">${esc(p.titre)}</h4>`}
    <p class="note">${p.declare ? '<b>Déclaré par l\'app, pas mesuré ici.</b> ' : ''}${esc([p.declare ? '' : p.source, duree].filter(Boolean).join(' · '))}${p.declare && !duree ? '' : '.'}${p.cumule ? ' Plusieurs fils à la fois : leur somme n\'est pas du temps écoulé, les parts sont celles de ce qu\'ils ont pris.' : ''}</p>
    <div class="champs trier">${memoire ? '' : `<label>Classer par<select id="lab-tri">${options(e ? tris.slice(0, 2) : tris, P.tri)}</select></label>`}<label>Regrouper<select id="lab-par">${options(Object.entries(GROUPES), P.par)}</select></label></div>
    <input id="lab-cherche" type="search" placeholder="Chercher un nom" aria-label="Chercher un nom" value="${esc(P.cherche)}" autocomplete="off">
    <div id="lab-classement"></div><h4 class="titre-graphe">${e ? 'Ce qui a changé, en flammes' : 'Le graphe en flammes'}</h4><div id="lab-flammes"></div>${absents}`;
}

function dessinerClassement() {
  const p = pisteIci(), e = ecartIci();
  if (p) $('#lab-classement').innerHTML = e ? ecartsHtml(p, e) : classementHtml(p);
}

function dessiner() {
  const corps = $('#lab-piste-corps'), p = pisteIci();
  if (p && ((P.tri === 'appels' && !p.appels) || (P.tri === 'image' && !p.images) || (ecartIci() && !['propre', 'total'].includes(P.tri)))) P.tri = 'propre';
  corps.innerHTML = pisteHtml();
  $('#lab-reserves').innerHTML = reservesHtml();
  for (const b of $('#lab-ressources').children) b.setAttribute('aria-pressed', b.dataset.id === P.ressource);
  if (!p) return;
  dessinerClassement();
  const e = ecartIci();
  poser($('#lab-flammes'), { profil: P.profil, piste: p, teintes: P.teintes, ecarts: e ? e.noeuds : null, oisif: reste(P.profil, p).reduce((s, x) => s + x.part, 0) });
}

function montrer(lu, titre) {
  const { profil: x, autres } = lu, [premiere] = x.pistes;
  // Ce qui dit le plus d'abord : ce que l'app nomme, sinon ce que le navigateur a vu.
  P = { profil: x, autres, teintes: teintesDe(x), ressource: premiere.ressource, piste: premiere.id, par: 'nom', tri: 'propre', cherche: '', combien: DIX, contre: '', ecart: null };
  openSheet(`<div class="kicker">${esc([titre(x), x.etiquette].filter(Boolean).join(' · '))}</div><h3 id="sheet-title">Où part le temps</h3>`, `<div id="lab-profil">
    <p class="note">${esc([quand(x.t), x.conditions.nom, versionDe(x), x.protocole.duree ? `${x.protocole.passages} × ${x.protocole.duree} s` : ''].filter(Boolean).join(' · '))}</p>
    <div class="ressources" id="lab-ressources" role="group" aria-label="Ressource">${Object.entries(RESSOURCES).map(([r, dit]) => `<button data-lab="ressource" data-id="${r}" aria-pressed="false"${pistesDe(r).length ? '' : ' class="vide"'}>${dit}</button>`).join('')}</div>
    ${autres.length ? `<label class="lequel">Comparer avec<select id="lab-autre">${options([['', 'Rien : ce profil seul'], ...autres.map((a) => [a.id, [quand(a.t), a.nom, versionDe(a), a.etiquette].filter(Boolean).join(' · ')])], '')}</select></label>` : ''}
    <div id="lab-reserves"></div><div id="lab-piste-corps"></div>
    ${x.avertissements.map((a) => `<p class="prudence"><b>Attention</b> : ${esc(a)}.</p>`).join('')}
    <p class="note">${x.cout ? `Profiler a coûté ${esc(String(x.cout.valeur).replace('.', ','))} ${esc(x.cout.unite)}. ` : ''}Un profil ralentit ce qu'il regarde : il dit où part le temps, pas à quelle vitesse va le logiciel.</p>
    <button class="retirer" data-lab="effacerProfil">Effacer ce profil</button></div>`);
  $('.sheet').classList.add('large');
  $('#sheet-foot').innerHTML = '<div class="actions"><button class="btn sec" data-lab="accueil">Tous les profils</button></div>';
  dessiner();
}

// `titre` : ce que lab.js sait dire de la cible et du scénario.
export async function ouvrirProfil(id, titre, comment = aller) {
  const r = await api(`lab/profil/${id}`).catch(() => null);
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
  poste: (b) => { agrandir(Number(b.dataset.id)); $('#lab-flammes').scrollIntoView({ block: 'start', behavior: 'smooth' }); },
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
