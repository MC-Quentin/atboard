// Mettre Atboard à jour, depuis la page principale : la carte qui le propose dès qu'il y a du neuf. Pour qui tient le dépôt de l'outil, une
// PR fusionnée suffit : la fenêtre demande le numéro, publie la version, puis l'installe. Pour les autres, une version publiée.
import { $, busy, esc, fail, num, toast } from './base.js';
import { D } from './etat.js';
import { closeSheet, openSheet } from './fiche.js';
import { depassee } from './outil.js';
import { attendre, refaire } from './parametres.js';
import { OUTIL } from './reglages.js';
import { post, schedule } from './reseau.js';
import { cap, plural } from './textes.js';

const NIVEAUX = { corrective: 'Des corrections, rien de neuf à apprendre', classique: 'Des nouveautés, rien à refaire', principale: 'Un grand changement' };
const REDEMARRE = 'La page redémarre, puis se recharge sur la nouvelle version. Les agents continuent leur travail.';
let niveau = 'classique', attendue = ''; // attendue : la version partie d'ici, dont la fin recharge la page

const attend = () => (D.nouveaute && D.nouveaute.publication) || { nombre: 0 };
const quoi = (p) => (p.branches === p.nombre ? `${num(p.nombre)} PR` : plural(num(p.nombre), 'changement'));
const ici = (x) => x.installee && !x.par_le_projet; // une page à l'essai, ou une version que fixe le dépôt du projet : rien ne s'installe d'ici
// Publier suffit si ce qui tourne est déjà ce commit : installé depuis un clone de main.
const aInstaller = (x, p) => ici(x) && !!x.commit && !p.commit.startsWith(x.commit);

function listeHtml(titres, nombre) {
  const reste = num(nombre) - (titres || []).length;
  return `<ul class="nouveautes">${(titres || []).map((t) => `<li>${esc(t)}</li>`).join('')}${reste > 0 ? `<li>et ${plural(reste, 'autre')}</li>` : ''}</ul>`;
}

const carte = (dit, chips, suite = '') => `<div class="card outil"><div class="title">Mise à jour d'Atboard</div><div class="meta">${esc(dit)}</div><div class="chips">${chips}</div>${suite}</div>`;
const bouton = (geste, texte) => `<div class="actions"><button class="btn" data-maj="${geste}">${texte}</button></div>`;

function versionHtml(x) {
  const rate = x.geste && x.geste.etat === 'echec' && x.geste.version === x.plus_recente ? x.geste.raison || 'échec' : '';
  return carte(`${x.version} en service`, `<span class="chip acc">Version ${esc(x.plus_recente)}</span>${rate ? '<span class="chip ko">Mise à jour ratée</span>' : ''}`,
    `${listeHtml(x.titres, x.nombre)}${rate ? `<p class="note ko" role="alert">${esc(cap(rate))}</p>` : ''}
    ${ici(x) ? bouton('installer', rate ? 'Réessayer' : 'Mettre à jour')
    : `<p class="note">${x.par_le_projet ? "La version est fixée par le dépôt du projet : c'est là qu'elle se change." : "Cette page est à l'essai : la mise à jour se fait depuis celle qui est installée."}</p>`}`);
}

function fusionneesHtml(x, p) {
  const tests = { en_cours: '<span class="chip wait"><span class="tourne"></span>Tests de main en cours</span>', echec: '<span class="chip ko">Les tests de main échouent</span>' }[p.tests] || '';
  return carte(`${x.version} en service`, `<span class="chip acc">${quoi(p)} de plus que la ${esc(p.derniere)}</span>${tests}`, listeHtml(p.titres, p.nombre) + bouton('choisir', aInstaller(x, p) ? 'Mettre à jour' : 'Publier'));
}

// Vide : rien de neuf, ou ce n'est pas le propriétaire qui regarde. Une version déjà publiée passe d'abord, si elle s'installe d'ici.
export function miseAJourHtml() {
  const x = D.nouveaute, p = attend();
  if (D.mise_a_jour) return carte('Quelques minutes', `<span class="chip acc"><span class="tourne"></span>${x && x.geste ? `Vers la ${esc(x.geste.version)}` : 'En cours'}</span>`, `<p class="note">${REDEMARRE}</p>`);
  if (depassee() && !OUTIL) return carte("Cette page date d'avant.", '<span class="chip ok"><span class="dot"></span>Mise à jour faite</span>', '<div class="actions"><button class="btn" data-act="neuve">Recharger la page</button></div>');
  if (!x) return '';
  if (x.etat === 'nouvelle' && (ici(x) || !p.nombre)) return versionHtml(x);
  return p.nombre ? fusionneesHtml(x, p) : '';
}

// ── La fenêtre : quel numéro, puis publier et installer ───────────────────────────────────────────────────────────────────────
function dessiner() {
  const corps = $('#montee'), p = attend();
  if (!corps) return;
  const installe = aInstaller(D.nouveaute || {}, p.nombre ? p : { commit: '' });
  const tests = p.tests === 'echec' ? '<p class="note ko" role="alert">Les tests de main échouent : cette version ne se publie pas.</p>'
    : p.tests === 'en_cours' ? attendre('Les tests de main tournent encore') : '';
  const h = !p.nombre ? '<p class="note">Tout ce qui est fusionné est déjà dans une version.</p>' : `${listeHtml(p.titres, p.nombre)}
    <fieldset class="niveaux"><legend>Quelle version ?</legend>${Object.entries(NIVEAUX).map(([k, dit]) =>
    `<label><input type="radio" name="niveau" id="n-${k}" value="${k}"${k === niveau ? ' checked' : ''}><span><b>${cap(k)}<i>${esc(p.choix[k])}</i></b><small>${dit}</small></span></label>`).join('')}</fieldset>
    ${tests || `<p class="note">Tous ceux qui utilisent Atboard verront cette version et pourront s'y mettre.${installe ? ` ${REDEMARRE}` : ''}</p>`}
    <div class="actions"><button class="btn" id="v-publier" data-maj="publier"${p.tests === 'verts' ? '' : ' disabled'}>Publier la ${esc(p.choix[niveau])}${installe ? ' et mettre à jour' : ''}</button></div>`;
  if (h !== dessiner.html) refaire(corps, dessiner.html = h);
}

function choisir() {
  const p = attend();
  if (!p.nombre) return schedule(0);
  niveau = 'classique';
  dessiner.html = '';
  openSheet(`<div class="kicker">${quoi(p)} de plus que la ${esc(p.derniere)}</div><h3 id="sheet-title">${aInstaller(D.nouveaute, p) ? 'Mettre à jour Atboard' : 'Publier une version'}</h3>`, '<div id="montee"></div>');
  dessiner();
}

const demander = (route, corps) => post(route, corps).catch(() => null);
const raison = (r) => (r && r.body.erreur) || 'service injoignable';

async function installer(version) {
  const r = await demander('mettre-a-jour', { version });
  if (r && r.ok) attendue = version;
  schedule(0);
  return r && r.ok ? '' : raison(r);
}

async function publier(btn) {
  const p = attend(), voulu = niveau, version = p.choix[voulu], installe = aInstaller(D.nouveaute, p);
  await busy(btn, 'Publication', async () => {
    const r = await demander('publier', { niveau: voulu, version, commit: p.commit });
    if (!r || !r.ok) { schedule(0); return fail(`Pas publiée : ${raison(r)}`); } // ce qui a changé entre-temps se montre
    const err = installe && await installer(version);
    closeSheet();
    toast(err ? `Version ${version} publiée, mais pas installée : ${err}` : installe ? `Version ${version} publiée, mise à jour en cours` : `Version ${version} publiée`);
    if (!installe) schedule(0);
  });
}

export async function mettreAJour(el) {
  const geste = el.dataset.maj;
  if (geste === 'choisir') return choisir();
  if (geste === 'publier') return publier(el);
  const err = await busy(el, 'Départ', () => installer(D.nouveaute.plus_recente));
  if (err) fail(`Pas mise à jour : ${err}`);
}

// À chaque lecture des données : la fenêtre ouverte suit (les tests de main qui finissent), et la mise à jour partie d'ici se termine.
export function suivreMiseAJour() {
  const g = (D.nouveaute && D.nouveaute.geste) || {};
  dessiner();
  if (!attendue || D.mise_a_jour || g.version !== attendue) return;
  attendue = '';
  if (g.etat === 'ok') location.reload();
}

document.addEventListener('change', (e) => { if (e.target.name === 'niveau') { niveau = e.target.value; dessiner(); } });
