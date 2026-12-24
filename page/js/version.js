// Le volet « Version » des réglages : celle d'Atboard qui tourne ici, toutes celles qui sont publiées avec leurs nouveautés à dérouler, se
// mettre à la dernière, et l'état des services de l'outil.
import { $, busy, esc, fail, num } from './base.js';
import { md } from './markdown.js';
import { depassee } from './outil.js';
import { attendre, recharger, refaire } from './parametres.js';
import { VERSION } from './reglages.js';
import { api, post } from './reseau.js';
import { dayMonth, hhmm, plural, rel } from './textes.js';

const SERVICES = { ok: ['', 'En marche'], arrete: ['gris', 'Arrêté'], echec: ['ko', 'En échec'], absent: ['gris', 'Pas installé'] };
const PUBLIEES = { en_service: '<span class="chip ok">En service</span>', nouvelle: '<span class="chip acc">Nouvelle</span>' };
const SUIVI = 3000; // ms entre deux regards sur une mise à jour
let lu = null, suivi = null, attendu = false; // attendu : une mise à jour partie d'ici, dont la fin recharge la page

const enCours = () => !!(lu && lu.geste && lu.geste.etat === 'en_cours');

// Sous la plus récente, si elle est plus récente que celle d'ici : s'y mettre, ou pourquoi ce n'est pas d'ici.
function installerHtml(x, v) {
  if (enCours() || depassee()) return '';
  if (x.par_le_projet) return '<p class="note">La version est fixée par le dépôt du projet : c\'est là qu\'elle se change.</p>';
  if (!x.installee) return '<p class="note">Cette page est à l\'essai : la mise à jour se fait depuis celle qui est installée.</p>';
  const rate = x.geste && x.geste.etat === 'echec' && x.geste.version === v.version ? x.geste.raison || 'échec' : '';
  return `${rate ? `<div class="pas refus" role="alert">Mise à jour ratée : ${esc(rate)}</div>` : ''}<div class="actions"><button class="btn" data-regler="version-installer" data-version="${esc(v.version)}">${rate ? 'Réessayer' : 'Mettre à jour'}</button></div>
    <p class="note">La page redémarre, puis se recharge sur cette version. Les agents continuent leur travail.</p>`;
}

function publieeHtml(x, v, i, ouverte) {
  const dit = [v.date && dayMonth(v.date), v.nombre && plural(num(v.nombre), 'nouveauté')].filter(Boolean).join(' · ');
  const sans = i === x.versions.length - 1 ? 'La première version publiée.' : "Cette version n'a pas de notes.";
  return `<details class="publiee" data-publiee="${esc(v.version)}"${ouverte ? ' open' : ''}><summary><b>${esc(v.version)}</b><small>${esc(dit)}</small>${PUBLIEES[v.etat] || ''}</summary>
    <div><div class="md">${v.notes ? md(v.notes) : `<p>${sans}</p>`}</div>${!i && v.etat === 'nouvelle' ? installerHtml(x, v) : ''}</div></details>`;
}

function serviceHtml(s) {
  const [point, mot] = SERVICES[s.etat] || ['gris', 'État inconnu'];
  return `<div class="raccord"><div class="rang"><span class="dot ${point}"></span><span class="grow"><b>${esc(s.nom)}</b><small class="${point === 'ko' ? 'ko' : ''}">${mot}${s.depuis ? ` depuis ${rel(s.depuis).replace('il y a ', '')}` : ''}</small></span></div></div>`;
}

function rendre() {
  const corps = $('#version'), x = lu;
  if (!corps) return;
  if (!x) { corps.innerHTML = `<section class="bloc"><h4>Atboard ${esc(VERSION)}</h4>${attendre('Lecture')}</section>`; return; }
  const pose = [x.commit, x.date && `installée le ${dayMonth(x.date)} à ${hhmm(x.date)}`].filter(Boolean).join(' · ');
  const la = [...corps.querySelectorAll('.publiee')], ouverte = (v, i) => (la.length ? la.some((d) => d.open && d.dataset.publiee === v.version) : !i); // d'abord la plus récente, puis ce qu'on a déroulé
  const geste = enCours() ? attendre(`Mise à jour vers la ${x.geste.version} : quelques minutes`)
    : depassee() ? '<div class="chips"><span class="chip acc">Mise à jour faite, cette page date d\'avant</span></div><div class="actions"><button class="btn" data-act="neuve">Recharger la page</button></div>' : '';
  const h = `<section class="bloc"><h4>Atboard ${esc(x.version)}<small>${esc(pose)}</small></h4>${geste}
    ${x.versions ? x.versions.map((v, i) => publieeHtml(x, v, i, ouverte(v, i))).join('') || '<p class="note">Aucune version publiée.</p>' : enCours() ? '' : '<p class="note">GitHub ne dit pas quelles versions sont publiées : rouvre ce volet dans un moment.</p>'}</section>
    <section class="bloc"><h4>État</h4>${(x.services || []).map(serviceHtml).join('') || '<div class="empty">Services illisibles d\'ici</div>'}</section>`;
  if (h !== rendre.html) refaire(corps, rendre.html = h);
}

async function lire() {
  clearTimeout(suivi);
  const r = await api('outil').catch(() => null);
  if (!$('#version')) return;
  if (r && r.ok) lu = { ...r.body, versions: r.body.versions || (lu && lu.versions) }; // pendant une mise à jour, la liste n'est pas redemandée
  else if (!attendu && !enCours()) return fail((r && r.body.erreur) || 'Service injoignable'); // la mise à jour redémarre le service : son silence est attendu
  if (attendu && r && r.ok && !enCours()) {
    attendu = false;
    if (lu.geste && lu.geste.etat === 'ok') return recharger('version');
  }
  rendre();
  if (attendu || enCours()) suivi = setTimeout(lire, SUIVI);
}

export function montrerVersion(el) {
  lu = null;
  rendre.html = '';
  el.innerHTML = '<div id="version"></div>';
  rendre();
  return lire();
}

export async function mettreAJour(btn) {
  const r = await busy(btn, 'Départ', () => post('mettre-a-jour', { version: btn.dataset.version }).catch(() => null));
  if (!r || !r.ok) return fail((r && r.body.erreur) || 'Service injoignable');
  attendu = true;
  return lire();
}
