// « Se servir de l'app » : une session en direct dans la fenêtre du Lab (docs/lab.md). La lancer, la suivre, puis lire sa ligne de temps : ce qui a
// fait attendre, quand, et pourquoi. Les phrases et les chiffres viennent du service, tout faits : le terminal dit les mêmes.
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

const heure = (ms) => `${Math.floor(ms / 60000)}:${String(Math.floor(ms / 1000) % 60).padStart(2, '0')}`;
const versionDe = ({ version: v }) => (v && v.commit ? v.commit.slice(0, 7) : '');

// ── Dans l'accueil du Lab ─────────────────────────────────────────────────────

export function lancerHtml(pages) {
  if (!pages.length) return '';
  return `<section class="card servir"><div class="title">Me servir de l'app</div><p class="note">Elle s'ouvre, tu t'en sers comme d'habitude, et le Lab enregistre ce que chaque geste coûte. Tu termines quand tu veux.</p>
    ${pages.length > 1 ? `<select id="lab-page" aria-label="Quelle app">${pages.map((c) => `<option value="${esc(c.nom)}">${esc(c.titre)}</option>`).join('')}</select>` : ''}
    <div class="actions"><button class="btn" data-lab="utiliser" data-id="${esc(pages[0].nom)}">Ouvrir l'app et enregistrer</button></div></section>`;
}

export const etapeDe = ({ session: s }) => (!s.consignes.length ? 'Usage libre' : s.etape < s.consignes.length ? `Étape ${num(s.etape) + 1} sur ${s.consignes.length} : ${s.consignes[s.etape]}` : 'Toutes les étapes sont faites');

export function enCoursHtml(m, ouvrir) {
  const s = m.session, attend = m.etat === 'attend', n = s.consignes.length;
  const dit = attend ? "Elle commence dans l'app, sur l'appareil où elle s'ouvre." : `${esc(etapeDe(m))}. ${heure(s.duree)} enregistrées, ${plural(s.moments, 'moment')}.${s.cachee ? " L'app n'est pas à l'écran : rien ne s'enregistre." : ''}`;
  return `<div class="card mesurant" role="status"><div class="title">${attend ? 'Session prête' : 'Session en cours'}</div><p class="note">${dit}</p>
    ${n ? `<progress max="${n}" value="${num(s.etape)}" aria-label="Étapes faites"></progress>` : ''}
    <div class="actions">${attend && ouvrir ? `<a class="btn" href="${esc(ouvrir)}" target="_blank" rel="noopener">Ouvrir l'app</a>` : ''}<button class="btn sec" data-lab="arreter">${attend ? 'Annuler' : 'Terminer'}</button></div></div>`;
}

export const sessionsHtml = (l) => (l.length ? `<section class="bloc"><h4>Sessions dans l'app</h4><ul class="passees">${l.map((s) =>
  `<li><button data-lab="session" data-id="${esc(s.id)}"><b>${esc(s.etiquette || (s.etapes ? plural(s.etapes, 'étape') : 'Usage libre'))}</b><small>${esc([quand(s.t), s.nom, versionDe(s), heure(s.duree), plural(s.moments, 'moment')].filter(Boolean).join(' · '))}</small></button></li>`).join('')}</ul></section>` : '');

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
  if (!S || S.id !== lue.id) { ici = Math.max(0, (lue.couteux[0] || 1) - 1); combien = CENT; }
  return comment(() => (lue.efface ? false : montrer(lue)), lienDe('lab', `session-${lue.id}`));
}

// La pire image de chaque tranche de temps : une seule grandeur, une seule teinte. Le moment choisi s'y voit en dessous, pas par une autre couleur.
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
    <dl>${m.chiffres.map(([titre, valeur]) => `<div><dt>${esc(titre)}</dt><dd>${esc(valeur)}</dd></div>`).join('')}</dl>
    ${m.pourquoi ? `<p class="pourquoi"><b>L'image la plus longue</b> : ${esc(m.pourquoi)}.</p>` : ''}
    ${m.postes.length ? `<ul class="faits">${m.postes.map(([nom, famille, valeur, part]) => `<li>${esc(nom)}${famille ? ` <small>${esc(famille)}</small>` : ''}<b>${esc(valeur)}</b><small>${esc(part)}</small></li>`).join('')}</ul>` : ''}
    <div class="actions"><button class="btn sec" data-lab="precedent"${ici ? '' : ' disabled'} aria-label="Moment précédent">‹</button><button class="btn sec" data-lab="suivant"${ici < S.moments.length - 1 ? '' : ' disabled'} aria-label="Moment suivant">›</button>${m.arbre ? `<button class="btn" data-lab="arbre" data-id="${m.n}">Où part le temps</button>` : ''}</div>`;
}

const ligneHtml = (m) => `<li><button data-lab="moment" data-id="${m.n}"${m.n === ici + 1 ? ' aria-current="true"' : ''}><span class="h">${m.heure}</span><span class="qui"><b>${esc(m.dit)}</b><small>${esc(m.ou)}</small></span><strong>${m.pire === null ? 'absent' : `${Math.round(m.pire)} ms`}</strong></button></li>`;

function listeHtml() {
  const reste = S.moments.length - combien;
  return `<ol class="moments">${S.moments.slice(0, combien).map(ligneHtml).join('')}</ol>${reste > 0 ? `<button class="voir-suite" data-lab="moments">Voir plus (${reste} de plus)</button>` : ''}`;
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
  const couteux = S.couteux.map((n) => S.moments[n - 1]), titre = S.etiquette || (S.consignes.length ? 'Étapes demandées' : 'Usage libre');
  openSheet(`<div class="kicker">${esc([quand(S.t), S.conditions.nom, versionDe(S)].filter(Boolean).join(' · '))}</div><h3 id="sheet-title">${esc(titre)}</h3>`, `<div id="lab-session">
    ${S.avertissements.map((a) => `<p class="prudence"><b>Attention</b> : ${esc(a)}.</p>`).join('')}
    <section class="bloc"><h4>Ce qui a fait attendre</h4>${couteux.length ? `<ol class="moments">${couteux.map(ligneHtml).join('')}</ol>` : '<p class="note">Rien : aucun moment n\'a fait attendre l\'écran.</p>'}</section>
    ${bandeHtml()}
    <section class="card moment" id="lab-moment" aria-live="polite"></section>
    ${S.consignes.length ? `<section class="bloc"><h4>Étapes</h4><ol class="consignes">${S.consignes.map((c) => `<li><span>${esc(c.texte)}</span><span class="chip ${ETATS[c.etat][0]}">${ETATS[c.etat][1]}${c.duree === null ? '' : ` en ${heure(c.duree)}`}</span></li>`).join('')}</ol></section>` : ''}
    <details class="repli" id="lab-tous"><summary><span>Tout ce qui a été fait (${S.moments.length})</span></summary><div id="lab-liste"></div></details>
    ${S.manque.length ? `<details class="repli"><summary><span>Ce que l'appareil n'a pas donné (${S.manque.length})</span></summary>${S.manque.map(([quoi, raison]) => `<p class="absente"><b>${esc(quoi)} : absent</b><small>${esc(raison).replace(/`([^`]+)`/g, '<code>$1</code>')}.</small></p>`).join('')}</details>` : ''}
    <p class="note">${esc([`Durée : ${heure(S.duree)}`, S.finie || "l'app s'est fermée", S.cout === null ? '' : `enregistrer a pris ${String(S.cout).replace('.', ',')} % du temps`].filter(Boolean).join(' · '))}. Une session ne se compare pas à une autre : pour dire avant ou après, « Mesurer ».</p>
    <button class="retirer" data-lab="effacerSession">Effacer cette session</button></div>`);
  $('.sheet').classList.add('large');
  $('#sheet-foot').innerHTML = `<div class="actions"><button class="btn sec" data-lab="accueil">Retour au Lab</button><button class="btn sec" data-lab="arbre" data-id="0">Toute la session</button></div>`;
  choisir(ici);
}

export const GESTES_SESSION = {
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
