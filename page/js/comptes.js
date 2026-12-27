// Le détail d'un compte, déroulé sous la bande : ses limites et ce qu'il a consommé ; la suite au chevron : modèle par modèle, et
// ce qu'il fait en ce moment.
import { renderAgents } from './bandeau.js';
import { $, esc, num } from './base.js';
import { agentDe, neeLe, sessionLive } from './branches.js';
import { coutTexte, marque, neufs, nomDuModele, sansCout } from './conso.js';
import { D } from './etat.js';
import { ICON } from './icones.js';
import { replierMachine, sessionsHorsTache, seul } from './machine.js';
import { ABONNEMENTS, estClaude, NOMS } from './reglages.js';
import { age, dayLabel, hhmm, jetons, rel, titleOf } from './textes.js';

let ouvert = null, suite = false; // le compte déroulé, et sa suite
export const compteOuvert = () => ouvert;
export const VIEUX = 7200; // un relevé de limites de plus de 2 h s'estompe et dit son âge
export const niveau = (v) => (v >= 95 ? 'ko' : v >= 80 ? 'wait' : '');

const DUREE = { fenetre: 5 * 3600, semaine: 7 * 86400 }, TOT = 10; // sous 10 % du temps, un rythme ne dit encore rien

const pct = (n) => `${Math.round(n)}\u202f%`;
const jourDe = (t) => { const j = dayLabel(t, true); return esc(j[0].toLowerCase() + j.slice(1)); };
const vers = (t, pas) => { const x = Math.round(t / pas) * pas; return `${jourDe(x)} vers ${pas === 3600 ? `${new Date(x * 1000).getHours()} h` : hhmm(x)}`; };

// Où l'on en est dans le temps d'une fenêtre, en pour cent, à l'heure du relevé ; et la barre qui le montre par un trait.
const tempsDe = (fin, genre, t) => (fin ? Math.min(100, Math.max(0, (100 * (t - fin + DUREE[genre])) / DUREE[genre])) : 0);
const jauge = (nom, p, fin, temps) => `<div class="jauge" role="meter" aria-label="${esc(nom)}" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${p}"><i style="width:${Math.min(100, p)}%"></i>${fin ? `<u style="left:${temps.toFixed(1)}%"></u>` : ''}</div>`;

// La tuile des limites dans la bande : ses deux fenêtres, sans leurs prévisions ; la toucher les déroule.
export function limitesTile(compte, q) {
  const l = [['5 h', 'fenetre'], ['Semaine', 'semaine']].filter(([, k]) => q && q[k] != null).map(([nom, k]) => [nom, Math.round(num(q[k])), q[`${k}_fin`], k]);
  const vieux = q && Date.now() / 1000 - q.releve > VIEUX, dit = l.map(([nom, p]) => `${nom} ${pct(p)}`).join(', ') || 'aucune relevée';
  return `<button class="agent long${vieux ? ' vieux' : ''}" data-compte="${esc(compte)}" aria-expanded="${compte === ouvert}" aria-controls="compte" aria-label="${esc(`Limites de ${NOMS[compte]} : ${dit}`)}"><span class="k">${marque(compte)}<span class="nom">Limites</span></span>` +
    `${l.length ? `<span class="fenetres">${l.map(([nom, p, fin, k]) => `<span class="${niveau(p)}"><span>${nom}</span>${jauge(nom, p, fin, tempsDe(fin, k, q.releve))}<b>${pct(p)}</b></span>`).join('')}</span>` : '<span class="s">Aucune limite relevée</span>'}</button>`;
}

// Une limite et l'heure qu'il est dans sa fenêtre : la barre au-delà du trait, elle sera épuisée avant sa remise à zéro si ce
// rythme (la moyenne depuis le début de la fenêtre) continue. Tout se lit à l'heure du relevé, `t`.
function limiteHtml(nom, v, fin, genre, t) {
  const p = Math.round(num(v)), debut = fin - DUREE[genre], temps = tempsDe(fin, genre, t);
  const ecart = p - Math.round(temps), bout = temps >= TOT ? (100 * v) / temps : 0;
  const suite = p >= 100 ? 'Épuisée' : bout > 100 ? `À ce rythme, épuisée ${vers(debut + ((t - debut) * 100) / v, genre === 'semaine' ? 3600 : 600)}` : bout ? `À ce rythme, ${pct(bout)} à la remise à zéro` : '';
  return `<div class="limite ${niveau(p)}"><span>${esc(nom)}</span><b>${pct(p)}</b>
    ${jauge(nom, p, fin, temps)}
    ${fin ? `<small>Remise à zéro ${jourDe(fin)} à ${hhmm(fin)}</small><small class="temps">temps ${pct(temps)}</small>` : '<small>Pas entamée</small>'}
    ${suite ? `<small class="${bout > 100 || p >= 100 ? 'alerte' : ''}">${suite}</small><small>${ecart < 0 ? '−' : '+'}${Math.abs(ecart)} pts</small>` : ''}</div>`;
}

function limitesHtml(q, compte) { // seulement celles que le compte a vraiment
  const l = [];
  if (q && q.fenetre != null) l.push(limiteHtml('5 heures', q.fenetre, q.fenetre_fin, 'fenetre', q.releve));
  if (q && q.semaine != null) l.push(limiteHtml('Semaine', q.semaine, q.semaine_fin, 'semaine', q.releve));
  for (const [m, x] of Object.entries((q && q.modeles) || {})) l.push(limiteHtml(`Semaine · ${m}`, x.semaine, x.semaine_fin, 'semaine', q.releve));
  const vieux = q && Date.now() / 1000 - q.releve > VIEUX;
  return `<section class="bloc${vieux ? ' vieux' : ''}"><h4>${esc(NOMS[compte] || 'Limites')}<small>${esc(ABONNEMENTS[compte] || '')}${vieux ? ` · relevées ${rel(q.releve)}` : ''}</small></h4>${l.join('') || '<div class="empty">Aucune limite relevée</div>'}</section>`;
}

const enTokens = (compte) => !estClaude(compte); // ailleurs, le prix n'est pas établi : les jetons seulement
const aussi = (x) => (sansCout(x) ? '' : `<small>${jetons(neufs(x))}</small>`); // les jetons neufs, sous leur coût ; déjà dits s'il manque

function totalHtml(c, compte) { // les deux totaux, d'un coup d'œil
  if (!c) return '';
  const un = (nom, x) => `<div><small>${nom}</small><b>${enTokens(compte) ? jetons(neufs(x)) : x.traites ? coutTexte(x) : '–'}</b>${enTokens(compte) || !x.traites ? '' : aussi(x)}</div>`;
  return `<section class="bloc"><h4>Consommation<small>${enTokens(compte) ? 'jetons neufs' : 'équivalent API'}</small></h4><div class="totaux">${un('24 h', c.jour)}${un('7 jours', c.semaine)}</div></section>`;
}

function modelesHtml(c, compte) {
  const modeles = (c && c.semaine.modeles) || [];
  if (!modeles.length) return '';
  const cellule = (x) => (!x || !x.traites ? '<td>–</td>' : enTokens(compte) ? `<td><b>${jetons(neufs(x))}</b></td>` : `<td><b>${coutTexte(x)}</b>${aussi(x)}</td>`);
  return `<section class="bloc"><h4>Par modèle</h4><table class="conso-table"><thead><tr><td></td><th scope="col">24 h</th><th scope="col">7 jours</th></tr></thead><tbody>${modeles.map((m) =>
    `<tr><th scope="row">${esc(nomDuModele(m.modele))}</th>${cellule((c.jour.modeles || []).find((x) => x.modele === m.modele))}${cellule(m)}</tr>`).join('')}</tbody></table></section>`;
}

const RELIT = { en_cours: 'Relit', demandee: 'Relecture demandée', attente: 'Relecture en attente' };

function enCoursHtml(compte, c) {
  const rang = (vif, titre, dit, fin, nom) => {
    const corps = `<span class="dot ${vif}"></span><span class="grow"><b>${esc(titre)}</b><small>${esc(dit)}</small></span><span class="fin">${fin}</span>`;
    return nom ? `<button class="rang" data-branch="${esc(nom)}">${corps}</button>` : `<div class="rang">${corps}</div>`;
  };
  const dit = (b) => (b.tache ? [agentDe(b)[2], neeLe(b) && age(neeLe(b))] : [b.pr && `#${num(b.pr.numero)}`, `commit ${rel(b.date)}`]).filter(Boolean).join(' · '); // sans worktree ici, on n'en sait pas plus
  const siennes = D.branches.filter((b) => b.type === 'active' && b.compte === compte).sort((a, b) => sessionLive(b) - sessionLive(a) || b.date - a.date);
  const relues = D.branches.filter((b) => { const r = b.pr && b.pr.relecture_demande; return r && RELIT[r.etat] && (r.relecteur || 'codex') === compte; });
  const out = [...relues.map((b) => rang(b.pr.relecture_demande.etat === 'en_cours' ? 'now' : '', titleOf(b), `${RELIT[b.pr.relecture_demande.etat]} · #${num(b.pr.numero)}`, '', b.nom)),
    ...siennes.map((b) => rang(b.tache ? agentDe(b)[0] : '', titleOf(b), dit(b), b.tache && b.tache.jetons ? `<b>${coutTexte(b.tache.jetons)}</b>${aussi(b.tache.jetons)}` : '', b.nom)),
    ...sessionsHorsTache(compte).map((g) => rang(g.agent === 'travaille' ? 'now' : '', g.titre || g.groupe, [g.agent === 'travaille' ? 'Travaille' : 'Disponible', age(g.depuis)].join(' · '), g.jetons ? `<small>${jetons(neufs(g.jetons))}</small>` : ''))];
  const places = c.capacite ? `<small>${num(c.sessions)}/${num(c.capacite)} sessions${c.serveur ? '' : ' · serveur arrêté'}</small>` : '';
  return `<section class="bloc"><h4>En cours${places}</h4>${out.join('') || '<div class="empty">Rien en cours</div>'}</section>`;
}

export function renderCompte() { // les données neuves arrivent toutes les 30 s : ce qui est déroulé le reste
  const el = $('#compte'), a = (!seul() && D && D.agents) || {}, c = (a.comptes || {})[ouvert];
  const h = !c ? '' : `${limitesHtml((a.quotas || {})[ouvert], ouvert)}${totalHtml(c.conso, ouvert)}${suite ? modelesHtml(c.conso, ouvert) + enCoursHtml(ouvert, c) : ''}` +
    `<button class="suite" data-act="suite" aria-expanded="${suite}" aria-label="${suite ? 'Replier' : 'Afficher la suite'}">${ICON.bas}</button>`;
  if (h === renderCompte.html) return;
  const actif = el.contains(document.activeElement) ? document.activeElement.dataset : {}, cle = actif.act ? '[data-act]' : actif.branch ? `[data-branch="${CSS.escape(actif.branch)}"]` : '';
  el.innerHTML = renderCompte.html = h;
  if (cle) $(cle, el)?.focus({ preventScroll: true });
}

export function deroulerCompte(compte) { // un seul panneau à la fois sous la bande ; retoucher le carré le referme
  ouvert = ouvert === compte ? null : compte;
  suite = false;
  if (ouvert) replierMachine();
  renderAgents();
}
export const replierCompte = () => { ouvert = null; };

export function deroulerSuite() {
  suite = !suite;
  renderCompte();
}
