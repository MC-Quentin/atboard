// Le volet « Version » des réglages : celle d'Atboard qui tourne ici, toutes celles qui sont publiées avec leurs nouveautés à dérouler, se
// mettre à la dernière (d'ici, ou par une PR si le dépôt du projet fixe la version), et l'état des services de l'outil.
import { $, busy, esc, fail, num, toast } from './base.js';
import { branchByName, mergeable } from './branches.js';
import { D } from './etat.js';
import { ICON } from './icones.js';
import { md } from './markdown.js';
import { depassee, installer } from './outil.js';
import { attendre, recharger, refaire } from './parametres.js';
import { VERSION } from './reglages.js';
import { api, post, schedule } from './reseau.js';
import { dayMonth, hhmm, plural, rel } from './textes.js';

const SERVICES = { ok: ['', 'En marche'], arrete: ['gris', 'Arrêté'], echec: ['ko', 'En échec'], absent: ['gris', 'Pas installé'] };
const PUBLIEES = { en_service: '<span class="chip ok">En service</span>', nouvelle: '<span class="chip acc">Nouvelle</span>' };
const SUIVI = 3000, VEILLE = 30000; // ms entre deux regards : sur une mise à jour ; sur une PR que la CI, un agent ou l'installation font avancer
let lu = null, suivi = null, attendu = false; // attendu : une mise à jour partie d'ici, dont la fin recharge la page

const enCours = () => !!(lu && lu.geste && lu.geste.etat === 'en_cours');
const parPr = () => (lu && lu.par_pr) || {}; // vide : le projet ne dit pas où sa version est fixée
const enPreparation = () => parPr().etat === 'preparation';
const avance = () => { const p = parPr(); return p.etat === 'tests' || p.etat === 'brouillon' || !!p.tache || !!p.installation; };

const refus = (texte) => `<div class="pas refus" role="alert">${esc(texte)}</div>`;
const chip = (cls, texte) => `<div class="chips"><span class="chip ${cls}">${esc(texte)}</span></div>`;
const actions = (...boutons) => `<div class="actions">${boutons.filter(Boolean).join('')}</div>`;

// Ce que main fixe déjà, et qui ne tourne pas encore ici.
function installationHtml(i) {
  if (i.etat === 'en_cours') return attendre('Installation en cours');
  const rate = i.etat === 'echec';
  return `${rate ? refus(`Installation ratée : ${i.raison || 'échec'}`) : chip('wait', 'Fusionnée, pas encore installée')}${actions(`<button class="btn" data-regler="version-poser">${rate ? 'Réessayer' : 'Installer'}</button>`)}`;
}

// Le dépôt du projet fixe la version : une PR la change. Où elle en est, et le seul geste qui la fait avancer.
function parPrHtml(p, v) {
  const pr = p.pr, b = pr && branchByName(pr.branche), posee = p.installation ? installationHtml(p.installation) : '';
  const preparer = (texte) => `<button class="btn" data-regler="version-installer" data-version="${esc(v.version)}" data-commit="${esc(v.commit)}">${texte}</button>`;
  if (p.etat === 'preparation') return ''; // dit en tête du volet
  if (p.etat === 'refus') return refus(p.raison);
  if (p.etat === 'inconnu') return `${posee}<p class="note">Où en est la mise à jour ne se lit pas pour l'instant : rouvre ce volet dans un moment.</p>`;
  if (p.etat === 'a_jour') return posee || '<p class="note">Le projet fixe déjà cette version, mais son installation ne se lit pas d\'ici.</p>';
  const seule = lu.automatique && !p.raison ? "Elle se prépare seule d'ici quelques minutes. " : '';
  if (!pr) return `${posee}${p.raison ? refus(`PR pas ouverte : ${p.raison}`) : ''}${actions(preparer(p.raison ? 'Réessayer' : 'Mettre à jour'))}
    <p class="note">${seule}Prépare une PR dans le dépôt du projet, qui fixe la version. Sa CI la teste, puis tu la fusionnes et tu l'installes.</p>`;
  const nom = `PR #${num(pr.numero)}`, retard = pr.version !== p.version;
  const voir = b ? `<button class="btn sec" data-branch="${esc(b.nom)}">Voir la ${nom}</button>` : `<a class="btn sec" href="${esc(pr.url)}" target="_blank" rel="noopener">Voir la ${nom} ${ICON.ext}</a>`;
  const agent = p.tache && branchByName(p.tache.branche) ? `<button class="btn sec" data-onglet="conversation" data-nom="${esc(p.tache.branche)}">${ICON.chat}Conversation</button>` : '';
  const vers = retard && pr.version ? `, vers la ${pr.version}` : '';
  const etat = p.etat === 'tests' && p.raison && !retard ? refus(`${nom} : ${p.raison}`) : p.etat === 'tests' ? chip('acc', `${nom}${vers} : tests en cours`) : p.etat === 'prete' ? chip('ok', `${nom}${vers} : prête à fusionner`)
    : p.etat === 'brouillon' ? chip('wait', `${nom}${vers} : encore en brouillon`) : refus(`${nom}${vers} : ${p.raison || 'échec'}`);
  const geste = retard && pr.notre ? preparer(`Passer la PR à la ${esc(p.version)}`)
    : p.etat === 'prete' && b && mergeable(b) ? `<button class="btn" data-merge="${esc(b.nom)}" data-tete="${esc(b.pr.tete)}">${ICON.merge}Fusionner</button>`
      : p.etat === 'echec' && !p.tache ? `<button class="btn" data-regler="version-corriger" data-pr="${num(pr.numero)}">${ICON.fix}Confier à un agent</button>` : '';
  const note = p.tache ? `Un agent y travaille : « ${p.tache.titre} ».` : retard && !pr.notre ? `Fusionne-la ou ferme-la avant de passer à la ${p.version}.` : '';
  return `${posee}${etat}${retard && p.raison && p.etat !== 'echec' ? refus(p.raison) : ''}${actions(geste, agent, voir)}${note ? `<p class="note">${esc(note)}</p>` : ''}`;
}

// `[outil] automatique` : ce qui va se passer si personne ne touche à rien (versions/automatique.py).
function delleMeme(x, v, rate) {
  if (!x.automatique || (x.geste && x.geste.etat === 'ok' && x.geste.version === v.version)) return ''; // posée puis quittée à la main : elle ne revient pas
  if (rate) return 'Nouvel essai sans toi demain. ';
  if (D && D.outil && !['a_jour', 'non_suivie'].includes(D.outil.etat)) return "Elle s'installera seule une fois les changements du projet installés. ";
  return "Elle s'installe seule d'ici quelques minutes. ";
}

// Sous la plus récente, si elle est plus récente que celle d'ici : s'y mettre, ou pourquoi ce n'est pas d'ici.
function installerHtml(x, v) {
  if (enCours() || depassee()) return '';
  if (x.par_le_projet && !x.par_pr) return '<p class="note">La version est fixée par le dépôt du projet : c\'est là qu\'elle se change.</p>';
  if (!x.installee) return '<p class="note">Cette page est à l\'essai : la mise à jour se fait depuis celle qui est installée.</p>';
  if (x.par_pr) return parPrHtml(x.par_pr, v);
  const rate = x.geste && x.geste.etat === 'echec' && x.geste.version === v.version ? x.geste.raison || 'échec' : '';
  return `${rate ? `<div class="pas refus" role="alert">Mise à jour ratée : ${esc(rate)}</div>` : ''}<div class="actions"><button class="btn" data-regler="version-installer" data-version="${esc(v.version)}">${rate ? 'Réessayer' : 'Mettre à jour'}</button></div>
    <p class="note">${delleMeme(x, v, rate)}La page redémarre, puis se recharge sur cette version. Les agents continuent leur travail.</p>`;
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
  const geste = enCours() ? attendre(`Mise à jour vers la ${x.geste.version} : quelques minutes`) : enPreparation() ? attendre(`PR en préparation, vers la ${parPr().version}`)
    : depassee() ? '<div class="chips"><span class="chip acc">Mise à jour faite, cette page date d\'avant</span></div><div class="actions"><button class="btn" data-act="neuve">Recharger la page</button></div>' : '';
  const h = `<section class="bloc"><h4>Atboard ${esc(x.version)}<small>${esc(pose)}</small></h4>${geste}
    ${x.versions ? x.versions.map((v, i) => publieeHtml(x, v, i, ouverte(v, i))).join('') || '<p class="note">Aucune version publiée.</p>' : enCours() || enPreparation() ? '' : '<p class="note">GitHub ne dit pas quelles versions sont publiées : rouvre ce volet dans un moment.</p>'}</section>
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
  if (attendu || enCours() || enPreparation()) suivi = setTimeout(lire, SUIVI);
  else if (avance()) suivi = setTimeout(veiller, VEILLE);
}

// Une CI dure : le volet se relit de loin en loin, tant qu'il est sous les yeux.
function veiller() {
  if (!$('#version') || $('#sheet-root').hidden) return;
  if (document.hidden) suivi = setTimeout(veiller, VEILLE); else lire();
}

export function montrerVersion(el) {
  lu = null;
  rendre.html = '';
  el.innerHTML = '<div id="version"></div>';
  rendre();
  return lire();
}

export async function mettreAJour(btn) {
  const pr = !!parPr().etat, r = await busy(btn, pr ? 'Préparation' : 'Départ', () => post('mettre-a-jour', { version: btn.dataset.version, commit: btn.dataset.commit }).catch(() => null));
  if (!r || !r.ok) fail((r && r.body.erreur) || 'Service injoignable');
  if (pr) { schedule(0); return lire(); } // rien ne redémarre : la PR a sa carte, et le volet dit où elle en est
  if (!r || !r.ok) return undefined;
  attendu = true;
  return lire();
}

export async function corrigerMiseAJour(btn) {
  const r = await busy(btn, 'Départ', () => post('corriger-mise-a-jour', { pr: +btn.dataset.pr }).catch(() => null));
  if (!r || !r.ok) return fail((r && r.body.erreur) || 'Service injoignable');
  toast(`Confiée à un agent : « ${r.body.titre} »`);
  schedule(0);
  return lire();
}

export const poserVersion = async (btn) => { await installer(btn); return lire(); };
