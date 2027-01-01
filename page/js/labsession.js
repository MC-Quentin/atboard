// « Se servir de l'app » : une session en direct dans la fenêtre du Lab (docs/lab.md). La lancer, la suivre, puis la lire : le verdict, les problèmes,
// où est passé le temps, la ligne de temps, et le détail. Les phrases et les chiffres viennent du service, tout faits : le terminal dit les mêmes.
// Chargé par lab.js, donc seulement si le Lab est allumé.
import { $, busy, esc, fail, go, num } from './base.js';
import { openSheet } from './fiche.js';
import { ouvrirProfil } from './labprofil.js';
import { quand } from './labreleve.js';
import { lienDe } from './adresse.js';
import { aller, remplacer } from './parcours.js';
import { api, post } from './reseau.js';
import { plural } from './textes.js';

const CASES = 60, LONGUE = 50, CENT = 100; // la bande a soixante cases au plus ; ms : une image longue ; moments montrés d'un coup
const ETATS = { faite: ['ok', 'faite'], passee: ['', 'passée'], pas_faite: ['', 'pas faite'] };
let S = null, ici = 0, combien = CENT; // la session ouverte, le moment choisi (son rang), et combien la liste en montre

export const heure = (ms) => `${Math.floor(ms / 60000)}:${String(Math.floor(ms / 1000) % 60).padStart(2, '0')}`;
const versionDe = ({ version: v }) => (v && v.commit ? v.commit.slice(0, 7) : '');

// ── Dans l'accueil du Lab ─────────────────────────────────────────────────────

// `prevoir` : {app: ce que cet appareil et elle permettront d'expliquer}.
export function lancerHtml(pages, prevoir = {}) {
  if (!pages.length) return '';
  return `<section class="card servir"><p class="note">Sers-toi de l'app comme d'habitude : le Lab enregistre, puis te dit ce qui ralentit et pourquoi. Tu termines quand tu veux.</p>
    ${pages.length > 1 ? `<select id="lab-page" aria-label="Quelle app">${pages.map((c) => `<option value="${esc(c.nom)}">${esc(c.titre)}</option>`).join('')}</select>` : ''}
    <div class="actions"><button class="btn" data-lab="utiliser" data-id="${esc(pages[0].nom)}">Ouvrir l'app et enregistrer</button></div>
    ${prevoir[pages[0].nom] ? `<p class="note" id="lab-prevoir">${esc(prevoir[pages[0].nom])}</p>` : ''}</section>`;
}

export const etapeDe = ({ session: s }) => (!s.consignes.length ? 'Usage libre' : s.etape < s.consignes.length ? `Étape ${num(s.etape) + 1} sur ${s.consignes.length} : ${s.consignes[s.etape]}` : 'Toutes les étapes sont faites');

export function enCoursHtml(m, ouvrir) {
  const s = m.session, attend = m.etat === 'attend', n = s.consignes.length;
  const dit = attend ? "Elle commence dans l'app, sur l'appareil où elle s'ouvre." : `${esc(etapeDe(m))}. ${heure(s.duree)} enregistrées, ${plural(s.moments, 'moment')}.${s.cachee ? " L'app n'est pas à l'écran : rien ne s'enregistre." : ''}`;
  return `<div class="card mesurant" role="status"><div class="title">${attend ? 'Session prête' : 'Session en cours'}</div><p class="note">${dit}</p>
    ${n ? `<progress max="${n}" value="${num(s.etape)}" aria-label="Étapes faites"></progress>` : ''}
    <div class="actions">${attend && ouvrir ? `<a class="btn" href="${esc(ouvrir)}" target="_blank" rel="noopener">Ouvrir l'app</a>` : ''}<button class="btn sec" data-lab="arreter">${attend ? 'Annuler' : 'Terminer'}</button></div></div>`;
}

// Une session dans la liste de ce qui est gardé : [titre, détail].
export const dire = (s) => [s.etiquette || (s.etapes ? `Session, ${plural(s.etapes, 'étape')}` : 'Session dans l\'app'), [quand(s.t), s.nom, versionDe(s), heure(s.duree)].filter(Boolean).join(' · ')];

// La fenêtre s'ouvre pendant le toucher : après une attente, le navigateur la refuserait. Sans elle, l'app s'ouvre à la place de cette page.
export async function utiliser(btn) {
  const choix = $('#lab-page'), f = window.open ? window.open('', '_blank') : null;
  if (f) f.opener = null; // l'app n'a aucun droit sur cette page
  const r = await busy(btn, 'Ouverture', () => post('lab/utiliser', { cible: choix ? choix.value : btn.dataset.id }).catch(() => null));
  if (!r || !r.ok) { if (f) f.close(); fail(`Pas ouverte : ${(r && r.body.erreur) || 'service injoignable'}`); return null; }
  if (f) f.location.href = r.body.ouvrir; else go(r.body.ouvrir);
  return r.body.mission;
}

// ── Une session ───────────────────────────────────────────────────────────────

export async function ouvrirSession(id, comment = aller) {
  const r = await api(`lab/session/${id}`).catch(() => null);
  if (!r || !r.ok) return fail(`Session illisible : ${(r && r.body.erreur) || 'service injoignable'}`);
  const lue = r.body.session;
  if (!S || S.id !== lue.id) { ici = (((lue.synthese.problemes[0] || {}).pire) || 1) - 1; combien = CENT; }
  return comment(() => (lue.efface ? false : montrer(lue)), lienDe('lab', `session-${lue.id}`));
}

// Le code que cite une phrase du service, entre accents graves.
const enCode = (t) => esc(t).replace(/`([^`]+)`/g, '<code>$1</code>');

// ── Ce qu'elle apprend : le verdict, les problèmes, les postes de dépense ─────

function problemeHtml(p, k) {
  return `<li class="probleme"><button data-lab="probleme" data-id="${k}"><b>${esc(p.titre)}</b><strong>${esc(p.perdu_dit)}</strong><small>${esc([p.quand, p.pendant].filter(Boolean).join(' · '))}</small></button>
    <p>${p.cause_dit ? `<b>Cause : ${esc(p.cause_dit)}.</b> ` : `<b>Cause probable : ${esc(p.nature_dit)}.</b> `}${esc(p.appui)}${p.indice ? ` ${esc(p.indice)}` : ''}</p>
    ${p.manque ? `<details class="repli"><summary><span>Pour savoir : ${esc(p.manque)}</span></summary><p class="note">${enCode(p.comment.charAt(0).toUpperCase() + p.comment.slice(1))}.</p></details>` : ''}</li>`;
}

const problemesHtml = ({ problemes: l, autres }) => (l.length ? `<section class="bloc"><h4>Ce qui a fait attendre</h4><ol class="problemes">${l.map(problemeHtml).join('')}</ol>${autres ? `<p class="note">Et ${plural(autres, 'autre')}, plus ${autres > 1 ? 'petits' : 'petit'}.</p>` : ''}</section>` : '');

// Le fil principal en trois parts, qui font toujours la durée entière ; puis ce que l'app nomme, piste par piste.
function depensesHtml({ fil, pistes }) {
  const parts = fil ? `<div class="occupation" aria-hidden="true">${fil.parts.map(([, part], k) => `<i class="p${k}" style="width:${(100 * num(part)).toFixed(1)}%"></i>`).join('')}</div>
    <ul class="occupation-dite">${fil.parts.map(([titre, , dit], k) => `<li class="p${k}">${esc(titre)} <b>${esc(dit)}</b></li>`).join('')}</ul>
    ${fil.expliquee_dit ? `<p class="note">Expliqué : ${esc(fil.expliquee_dit)} de ce qui n'est pas libre.</p>` : ''}` : '<p class="note">Cette session est d\'une version d\'avant : elle ne dit pas si le fil principal était pris.</p>';
  return `<section class="bloc"><h4>Où est passé le temps</h4>${parts}${pistes.map((p) => `<h5>${esc(p.titre)}${p.declare ? ', d\'après l\'app' : ''}</h5><ul class="depenses">${p.postes.map((x) => `<li><span>${esc(x.nom)}${x.famille ? ` <small>${esc(x.famille)}</small>` : ''}</span><b>${esc(x.dit)}</b><small>${esc(x.part)}</small></li>`).join('')}</ul>`).join('')}
    ${pistes.length ? '<div class="actions"><button class="btn sec" data-lab="arbre" data-id="0">Voir le graphe</button></div>' : '<p class="note">L\'app ne nomme rien : aucun calcul ne peut être désigné.</p>'}</section>`;
}

// La pire image de chaque tranche de temps : une seule grandeur, une seule teinte. Les problèmes et le moment choisi s'y voient en dessous, pas par une
// autre couleur.
function bandeHtml() {
  const n = Math.min(CASES, Math.max(12, Math.ceil(S.duree / 1000))), pas = S.duree / n || 1, cases = Array(n).fill(0);
  for (const m of S.moments) if (m.pire !== null) for (let k = Math.floor(m.debut / pas); k < n && k * pas < m.fin; k++) cases[k] = Math.max(cases[k], m.pire);
  const max = Math.max(2 * LONGUE, ...cases), y = (v) => (60 * v) / max;
  return `<figure class="bande"><figcaption>Image la plus longue, au fil de la session</figcaption>
    <div class="bd-trace"><span class="bd-haut">${Math.round(max)} ms</span><svg viewBox="0 0 ${n * 10} 60" preserveAspectRatio="none" aria-hidden="true">${cases.map((v, k) => (v ? `<rect x="${k * 10 + 1}" width="8" y="${60 - y(v)}" height="${y(v)}"/>` : '')).join('')}
      <line x1="0" x2="${n * 10}" y1="${60 - y(LONGUE)}" y2="${60 - y(LONGUE)}"/></svg><i id="lab-ici"></i></div>
    <input type="range" id="lab-temps" min="0" max="${Math.round(S.duree)}" step="100" aria-label="Moment de la session">
    <div class="axe"><span>0:00</span><span>Trait : 50 ms, une saccade se voit</span><span>${heure(S.duree)}</span></div></figure>${memoireHtml()}`;
}

function memoireHtml() {
  const l = S.moments.filter((m) => m.memoire !== null);
  if (l.length < 2) return '';
  const max = Math.max(...l.map((m) => m.memoire)) * 1.1 || 1, mo = (v) => `${Math.round(v)} Mo`;
  return `<figure class="bande"><figcaption>Mémoire : ${mo(l[0].memoire)} au début, ${mo(l[l.length - 1].memoire)} à la fin, ${mo(max / 1.1)} au plus</figcaption>
    <div class="bd-trace basse"><svg viewBox="0 0 100 30" preserveAspectRatio="none" aria-hidden="true"><polyline points="${l.map((m) => `${((100 * m.fin) / (S.duree || 1)).toFixed(2)},${(30 - (30 * m.memoire) / max).toFixed(2)}`).join(' ')}"/></svg></div></figure>`;
}

function momentHtml(m) {
  const etape = m.etape === null ? '' : ` · étape ${m.etape + 1}`;
  return `<h4>${esc(m.dit)}</h4><p class="note">${esc(`${m.heure}, pendant ${((m.fin - m.debut) / 1000).toFixed(1).replace('.', ',')} s · ${m.ou}${etape}`)}</p>
    ${m.fil ? `<p class="note">Fil principal : ${esc(m.fil.parts.map(([titre, , dit]) => `${titre.toLowerCase()} ${dit}`).join(', '))}${m.fil.expliquee_dit ? ` ; expliqué : ${esc(m.fil.expliquee_dit)}` : ''}.</p>` : ''}
    <dl>${m.chiffres.map(([titre, valeur]) => `<div><dt>${esc(titre)}</dt><dd>${esc(valeur)}</dd></div>`).join('')}</dl>
    ${m.pourquoi ? `<p class="pourquoi"><b>L'image la plus longue</b> : ${esc(m.pourquoi)}.</p>` : ''}
    ${m.postes.length ? `<ul class="faits">${m.postes.map(([nom, famille, valeur, part]) => `<li>${esc(nom)}${famille ? ` <small>${esc(famille)}</small>` : ''}<b>${esc(valeur)}</b><small>${esc(part)}</small></li>`).join('')}</ul>` : ''}
    <div class="actions"><button class="btn sec" data-lab="precedent"${ici ? '' : ' disabled'} aria-label="Moment précédent">‹</button><button class="btn sec" data-lab="suivant"${ici < S.moments.length - 1 ? '' : ' disabled'} aria-label="Moment suivant">›</button>${m.arbre ? `<button class="btn" data-lab="arbre" data-id="${m.n}">Où part le temps</button>` : ''}</div>`;
}

// Ce qui a été fait : les gestes réunis. Un toucher mène au pire moment de ce geste.
function gesteHtml(g) {
  const pire = g.moments.reduce((a, n) => (num(S.moments[n - 1].pire) > num(S.moments[a - 1].pire) ? n : a), g.moments[0]);
  return `<li><button data-lab="moment" data-id="${pire}"${g.moments.includes(ici + 1) ? ' aria-current="true"' : ''}><span class="h">${g.heure}</span><span class="qui"><b>${esc(g.dit)}</b><small>${esc(g.ou)}</small></span><strong>${g.pire === null ? 'absent' : `${Math.round(g.pire)} ms`}</strong></button></li>`;
}

function listeHtml() {
  const reste = S.gestes.length - combien;
  return `<ol class="moments">${S.gestes.slice(0, combien).map(gesteHtml).join('')}</ol>${reste > 0 ? `<button class="voir-suite" data-lab="moments">Voir plus (${reste} de plus)</button>` : ''}`;
}

function choisir(k, glisse) {
  ici = Math.max(0, Math.min(S.moments.length - 1, k));
  const m = S.moments[ici], part = (t) => `${((100 * t) / (S.duree || 1)).toFixed(2)}%`;
  $('#lab-moment').innerHTML = momentHtml(m);
  $('#lab-ici').setAttribute('style', `left:${part(m.debut)};width:${part(m.fin - m.debut)}`);
  if (!glisse) $('#lab-temps').value = String(Math.round((m.debut + m.fin) / 2));
  $('#lab-temps').setAttribute('aria-valuetext', `${m.heure}, ${m.dit}`);
}

function montrer(lue) {
  S = lue;
  const titre = S.etiquette || (S.consignes.length ? 'Étapes demandées' : 'Usage libre');
  openSheet(`<div class="kicker">${esc([quand(S.t), S.conditions.nom, versionDe(S)].filter(Boolean).join(' · '))}</div><h3 id="sheet-title">${esc(titre)}</h3>`, `<div id="lab-session">
    ${S.avertissements.map((a) => `<p class="prudence"><b>Attention</b> : ${esc(a)}.</p>`).join('')}
    <p class="verdict">${esc(S.synthese.verdict)}</p>
    ${problemesHtml(S.synthese)}
    ${depensesHtml(S.synthese.depenses)}
    <section class="bloc"><h4>Au fil du temps</h4>${bandeHtml()}</section>
    <section class="card moment" id="lab-moment" aria-live="polite"></section>
    ${S.consignes.length ? `<section class="bloc"><h4>Étapes</h4><ol class="consignes">${S.consignes.map((c) => `<li><span>${esc(c.texte)}</span><span class="chip ${ETATS[c.etat][0]}">${ETATS[c.etat][1]}${c.duree === null ? '' : ` en ${heure(c.duree)}`}</span></li>`).join('')}</ol></section>` : ''}
    <details class="repli" id="lab-tous"><summary><span>Ce qui a été fait (${S.gestes.length})</span></summary><div id="lab-liste"></div></details>
    ${S.manque.length ? `<details class="repli"><summary><span>Ce que l'appareil n'a pas donné (${S.manque.length})</span></summary>${S.manque.map(([quoi, raison]) => `<p class="absente"><b>${esc(quoi)} : absent</b><small>${enCode(raison)}.</small></p>`).join('')}</details>` : ''}
    <p class="note">${esc([`Durée : ${heure(S.duree)}`, S.finie || "l'app s'est fermée", S.cout === null ? '' : `enregistrer a pris ${String(S.cout).replace('.', ',')} % du temps`].filter(Boolean).join(' · '))}. Une session ne se compare pas à une autre : deux usages ne sont jamais les mêmes.</p>
    <button class="retirer" data-lab="effacerSession">Effacer cette session</button></div>`);
  $('.sheet').classList.add('large');
  $('#sheet-foot').innerHTML = `<div class="actions"><button class="btn sec" data-lab="accueil">Retour au Lab</button></div>`;
  choisir(ici);
}

export const GESTES_SESSION = {
  probleme: (b) => { choisir(S.synthese.problemes[Number(b.dataset.id)].pire - 1); $('#lab-moment').scrollIntoView({ block: 'center' }); },
  session: (b) => ouvrirSession(b.dataset.id),
  moment: (b) => { choisir(Number(b.dataset.id) - 1); $('#lab-moment').scrollIntoView({ block: 'nearest' }); },
  precedent: () => choisir(ici - 1),
  suivant: () => choisir(ici + 1),
  moments: () => { combien += CENT; $('#lab-liste').innerHTML = listeHtml(); },
  arbre: (b) => { const n = Number(b.dataset.id); return ouvrirProfil(`${S.id}/${n}`, () => (n ? `À ${S.moments[n - 1].heure}` : 'Session'), aller, 'session'); },
  effacerSession: async (b, fin) => {
    if (!b.dataset.sur) { b.dataset.sur = '1'; b.textContent = 'Effacer pour de bon'; return undefined; }
    const r = await busy(b, 'Un instant', () => post('lab/session-effacer', { session: S.id }).catch(() => null));
    if (!r || !r.ok) return fail('Pas effacée : service injoignable');
    S.efface = true; // « Retour » passe par-dessus
    return fin(remplacer);
  },
};

export function glisser({ id, value }) {
  if (id !== 'lab-temps') return;
  const t = Number(value), k = S.moments.findLastIndex((m) => m.debut <= t);
  choisir(k < 0 ? 0 : k, true);
}
export function deplier({ id, open }) { if (id === 'lab-tous' && open) $('#lab-liste').innerHTML = listeHtml(); }
