// Le volet « Version » des réglages : celle d'Atboard qui tourne ici, s'y mettre quand une plus récente est publiée, l'état de ses
// services ; et, pour qui tient le dépôt de l'outil, en publier une avec les branches fusionnées depuis la dernière.
import { $, busy, esc, fail, num, toast } from './base.js';
import { depassee } from './outil.js';
import { attendre, recharger, refaire } from './parametres.js';
import { VERSION } from './reglages.js';
import { api, post } from './reseau.js';
import { cap, dayMonth, hhmm, plural, rel } from './textes.js';

const ETATS = { ok: ['', 'En marche'], arrete: ['gris', 'Arrêté'], echec: ['ko', 'En échec'], absent: ['gris', 'Pas installé'] };
const NIVEAUX = { corrective: 'Des corrections, rien de neuf à apprendre', classique: 'Des nouveautés, rien à refaire', principale: 'Un grand changement' };
const SUIVI = 3000, TESTS = 10000; // ms entre deux regards : sur une mise à jour ; sur les tests de main
let lu = null, niveau = '', suivi = null, attendu = false; // niveau : celui qui est choisi, vide tant que rien ne se publie ; attendu : une mise à jour partie d'ici, dont la fin recharge la page

const enCours = () => !!(lu && lu.geste && lu.geste.etat === 'en_cours');
const listeHtml = (titres, nombre) => {
  const reste = num(nombre) - (titres || []).length;
  return `<ul class="nouveautes">${(titres || []).map((t) => `<li>${esc(t)}</li>`).join('')}${reste > 0 ? `<li>et ${plural(reste, 'autre')}</li>` : ''}</ul>`;
};

function nouveauteHtml(x) {
  if (enCours()) return attendre(`Mise à jour vers la ${x.geste.version} : quelques minutes`);
  if (depassee()) return `<div class="chips"><span class="chip acc"><i class="pastille"></i>Mise à jour faite, cette page date d'avant</span></div>
    <div class="actions"><button class="btn" data-act="neuve">Recharger la page</button></div>`;
  if (x.etat === 'a_jour') return '<div class="chips"><span class="chip ok"><span class="dot"></span>À jour</span></div>';
  if (x.etat !== 'nouvelle') return '<div class="chips"><span class="chip">Impossible de savoir s\'il y en a une plus récente</span></div>';
  const rate = x.geste && x.geste.etat === 'echec' && x.geste.version === x.plus_recente ? x.geste.raison || 'échec' : '';
  return `<div class="chips"><span class="chip acc"><i class="pastille"></i>Nouvelle version : ${esc(x.plus_recente)}</span></div>${listeHtml(x.titres, x.nombre)}
    ${rate ? `<div class="pas refus" role="alert">Mise à jour ratée : ${esc(rate)}</div>` : ''}
    ${x.par_le_projet ? '<p class="note">La version est fixée par le dépôt du projet : c\'est là qu\'elle se change.</p>'
    : !x.installee ? '<p class="note">Cette page est à l\'essai : la mise à jour se fait depuis celle qui est installée.</p>'
      : `<div class="actions"><button class="btn" data-regler="version-installer">${rate ? 'Réessayer' : 'Mettre à jour'}</button></div>
    <p class="note">La page redémarre, puis se recharge sur la nouvelle version. Les agents continuent leur travail.</p>`}`;
}

function publicationHtml(p) {
  if (!p) return '';
  const branches = p.branches === p.nombre, quoi = plural(p.nombre, branches ? 'branche' : 'changement'), fait = branches ? ` fusionnée${p.nombre > 1 ? 's' : ''}` : '', tete = `<h4>Publier<small>Dernière version : ${esc(p.derniere)}</small></h4>`;
  if (!p.nombre) return `<section class="bloc">${tete}<p class="note">Tout ce qui est fusionné est dans la ${esc(p.derniere)}.</p></section>`;
  if (!niveau) return `<section class="bloc">${tete}<div class="actions"><button class="btn" id="v-monter" data-regler="version-monter">Monter une version · ${quoi}</button></div>
    <p class="note">${quoi}${fait} depuis la ${esc(p.derniere)}.</p></section>`;
  const tests = p.tests === 'echec' ? '<p class="note ko" role="alert">Les tests de main échouent : cette version ne se publie pas.</p>'
    : p.tests === 'en_cours' ? attendre('Les tests de main tournent encore') : '';
  return `<section class="bloc">${tete}<div class="pas"><fieldset class="niveaux"><legend>Quelle version ?</legend>${Object.entries(NIVEAUX).map(([k, dit]) =>
    `<label><input type="radio" name="niveau" id="n-${k}" value="${k}"${k === niveau ? ' checked' : ''}><span><b>${cap(k)}<i>${esc(p.choix[k])}</i></b><small>${dit}</small></span></label>`).join('')}</fieldset>
    ${listeHtml(p.titres, p.nombre)}${tests || '<p class="note">Tous ceux qui utilisent Atboard verront cette version et pourront s\'y mettre.</p>'}
    <div class="actions"><button class="btn" id="v-publier" data-regler="version-publier"${p.tests === 'verts' ? '' : ' disabled'}>Publier la ${esc(p.choix[niveau])}</button><button class="btn sec" data-regler="version-annuler">Annuler</button></div></div></section>`;
}

function serviceHtml(s) {
  const [point, mot] = ETATS[s.etat] || ['gris', 'État inconnu'];
  return `<div class="raccord"><div class="rang"><span class="dot ${point}"></span><span class="grow"><b>${esc(s.nom)}</b><small class="${point === 'ko' ? 'ko' : ''}">${mot}${s.depuis ? ` depuis ${rel(s.depuis).replace('il y a ', '')}` : ''}</small></span></div></div>`;
}

function rendre() {
  const corps = $('#version'), x = lu;
  if (!corps) return;
  const pose = x ? [x.commit, x.date && `installée le ${dayMonth(x.date)} à ${hhmm(x.date)}`].filter(Boolean).join(' · ') : '';
  const h = !x ? `<section class="bloc"><h4>Atboard ${esc(VERSION)}</h4>${attendre('Lecture')}</section>`
    : `<section class="bloc"><h4>Atboard ${esc(x.version)}<small>${esc(pose)}</small></h4>${nouveauteHtml(x)}</section>
    ${enCours() ? '' : publicationHtml(x.publication)}
    <section class="bloc"><h4>État</h4>${(x.services || []).map(serviceHtml).join('') || '<div class="empty">Services illisibles d\'ici</div>'}</section>`;
  if (h !== rendre.html) refaire(corps, rendre.html = h);
}

async function lire() {
  clearTimeout(suivi);
  const r = await api('outil').catch(() => null);
  if (!$('#version')) return;
  if (r && r.ok) lu = r.body;
  else if (!attendu && !enCours()) return fail((r && r.body.erreur) || 'Service injoignable'); // la mise à jour redémarre le service : son silence est attendu
  if (attendu && r && r.ok && !enCours()) {
    attendu = false;
    if (lu.geste && lu.geste.etat === 'ok') return recharger('version');
  }
  rendre();
  if (attendu || enCours()) suivi = setTimeout(lire, SUIVI);
  else if (niveau && lu.publication && lu.publication.tests === 'en_cours') suivi = setTimeout(lire, TESTS);
}

export function montrerVersion(el) {
  lu = null;
  niveau = rendre.html = '';
  el.innerHTML = '<div id="version"></div>';
  rendre();
  return lire();
}

export async function mettreAJour(btn) {
  const r = await busy(btn, 'Départ', () => post('mettre-a-jour', { version: lu.plus_recente }).catch(() => null));
  if (!r || !r.ok) return fail((r && r.body.erreur) || 'Service injoignable');
  attendu = true;
  return lire();
}

function choisir(k, vers) {
  niveau = k;
  rendre();
  $(vers)?.focus();
  if (k && lu.publication.tests === 'en_cours') { clearTimeout(suivi); suivi = setTimeout(lire, TESTS); }
}
export const monterVersion = () => choisir('classique', '#n-classique');
export const annulerVersion = () => choisir('', '#v-monter');

export async function publierVersion(btn) {
  const p = lu.publication;
  const r = await busy(btn, 'Publication', () => post('publier', { niveau, version: p.choix[niveau], commit: p.commit }).catch(() => null));
  if (!r || !r.ok) { await lire(); return fail((r && r.body.erreur) || 'Service injoignable'); } // ce qui a changé entre-temps se montre
  niveau = '';
  toast(`Version ${r.body.version} publiée`);
  return lire();
}

document.addEventListener('change', (e) => { if (e.target.name === 'niveau') choisir(e.target.value, `#n-${e.target.value}`); });
