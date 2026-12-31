// Les points relevés par une relecture : les lire, les faire corriger, en demander une.
import { $, busy, esc, fail, num } from './base.js';
import { aFaire, blockingOf, branchByName, canWrite, pointsOf, proprio } from './branches.js';
import { marque } from './conso.js';
import { D } from './etat.js';
import { F, renderFiche } from './fiche.js';
import { ICON } from './icones.js';
import { GRAVITE, relecteur, RELECTEURS } from './reglages.js';
import { fixMessage } from './reponses.js';
import { post, schedule } from './reseau.js';
import { envoyer } from './saisie.js';
import { accordHtml } from './seuils.js';
import { hhmm, plural, rel } from './textes.js';

function reviewersHtml(b) { // en haut : qui a relu cette version, qui relit, à qui le demander (les relecteurs de l'installation)
  const p = b.pr, seen = (p.relecture && p.relecture.relecteurs) || {}, q = p.relecture_demande, quotas = (D.agents || {}).quotas || {};
  if (!proprio() || p.etat !== 'OPEN' || p.brouillon && !b.a_essayer || !RELECTEURS.length) return '';
  const waiting = q && ['en_cours', 'demandee'].includes(q.etat), c = p.relecteur_conseille;
  const conseil = c && !waiting && RELECTEURS.includes(c.relecteur) && !(seen[c.relecteur] || {}).a_jour ? c : null; // déjà relue par lui : plus rien à conseiller
  const say = (k) => {
    const x = seen[k], mine = q && q.relecteur === k;
    if (mine && q.etat === 'en_cours') return `<small>${q.corriges ? 'vérifie' : 'relit'}${q.quand ? ` · ${rel(q.quand).replace('il y a ', '')}` : ''}</small>`;
    if (mine && q.etat === 'demandee') return '<small>demandée</small>';
    if (mine && q.etat === 'attente') return `<small>${q.jusqu_a ? `reprise ${hhmm(q.jusqu_a)}` : 'en attente'}</small>`;
    if (mine && q.etat === 'echec') return '<small style="color:var(--ko)">ratée</small>';
    if (x && x.a_jour) return `<small>relue ${rel(Date.parse(x.date) / 1000)}</small>`;
    if (conseil && conseil.relecteur === k) return '<small>conseillé</small>';
    if (x) return '<small>version d’avant</small>';
    return quotas[k] && quotas[k].semaine != null ? `<small>${Math.round(num(quotas[k].semaine))} % utilisés</small>` : '<small>—</small>';
  };
  const mark = (k) => q && q.relecteur === k && waiting ? '<span class="tourne"></span>' : seen[k] && seen[k].a_jour ? '<span class="ok" aria-label="Relue">✓</span>' : '';
  return `<div class="kicker" style="margin-top:10px">Relire avec</div><div class="seg${RELECTEURS.length > 3 ? ' rangees' : ''}" style="margin-top:6px" role="group" aria-label="Relire avec">${RELECTEURS.map((k) =>
    `<button data-relire="${esc(k)}" data-pr="${num(p.numero)}" ${conseil && conseil.relecteur === k ? 'class="conseille" ' : ''}${waiting ? 'disabled' : ''}><span class="qui">${RELECTEURS.length > 3 ? marque(k) : esc(relecteur(k))}${mark(k)}</span>${say(k)}</button>`).join('')}</div>` +
    (conseil ? `<p class="note">${esc(conseil.raison)}.</p>` : '') + (q && q.etat === 'echec' && q.erreur ? `<pre class="log">${esc(q.erreur)}</pre>` : '') + (waiting ? '' : verifierHtml(b));
}

function verifierHtml(b) { // après des corrections : ne faire relire qu'elles, par celui qui est conseillé, sinon par qui les avait demandées
  const r = b.pr.relecture, n = pointsOf(b).filter((x) => x.ref && x.fait).length;
  if (!r || !n) return '';
  const k = [(b.pr.relecteur_conseille || {}).relecteur, r.relecteur, RELECTEURS[0]].find((x) => RELECTEURS.includes(x));
  return `<div class="actions"><button class="btn sec" data-relire="${esc(k)}" data-pr="${num(b.pr.numero)}" data-corriges>${ICON.check}Vérifier ${n > 1 ? `les ${n} corrections` : 'la correction'}</button></div>
    <p class="note">Avec ${esc(relecteur(k))}. Seuls les points corrigés seront relus, pas toute la PR : bien moins de quota, et « déclaré » devient « vérifié », ou le point se rouvre.</p>`;
}
const CHECK = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M20 6 9 17l-5-5"/></svg>';

export function renderPoints(b) {
  const pts = pointsOf(b), write = canWrite(b), p = b.pr, r = p.relecture, done = pts.filter((x) => x.fait).length;
  const item = (x) => {
    const g = GRAVITE[x.g], id = esc(x.id), pick = write && !x.fait;
    return `<li class="${x.fait ? 'fait' : ''}">${x.fait ? `<span class="coche" aria-hidden="true">${CHECK}</span>` : pick ? `<input type="checkbox" data-point="${id}" aria-label="${esc(x.titre)}" ${F.sel.has(x.id) ? 'checked' : ''}>` : ''}
      <div class="grow" ${pick ? `data-cocher="${id}"` : ''}><span class="chip ${x.fait ? '' : g[0]}">${g[1]}</span>${x.fait ? ' <span class="chip ok">Corrigé</span>' : x.encours ? ' <span class="chip acc live"><span class="dot"></span>En correction</span>' : ''}
      <div class="nom">${esc(x.titre)}</div>${x.ou ? `<div class="where">${esc(x.ou)}</div>` : ''}${x.texte && x.texte !== x.titre ? `<div class="dit">${esc(x.texte)}</div>` : ''}
      ${write || x.url ? `<div class="mini">${pick ? `<button class="btn sec sm" data-corriger="${id}">${ICON.fix}Corriger</button>` : ''}${write ? `<button class="btn sec sm" data-citer="${id}">${ICON.reply}Citer</button>` : ''}${x.url ? `<a class="btn sec sm" href="${esc(x.url)}" target="_blank" rel="noopener">Journal ${ICON.ext}</a>` : ''}</div>` : ''}</div></li>`;
  };
  const old = (r && r.resolues) || [], opened = F.vieux || $('#sheet-body details.others')?.open;
  const from = r ? `${esc(relecteur(r.relecteur))}${r.date ? `, ${rel(Date.parse(r.date) / 1000)}` : ''}${r.a_jour ? '' : ', sur une version précédente'}${r.verifiee ? ` ; corrections vérifiées par ${esc(relecteur(r.verifiee.relecteur))}, ${rel(Date.parse(r.verifiee.date) / 1000)}` : ''}` : '';
  $('#sheet-body').innerHTML = reviewersHtml(b) +
    (pts.length && done ? `<div class="progres" role="progressbar" aria-valuemin="0" aria-valuemax="${pts.length}" aria-valuenow="${done}"><i style="width:${Math.round((100 * done) / pts.length)}%"></i></div>` : '') +
    (r || pts.length ? `<div class="kicker" style="margin-top:${done ? 0 : 14}px">${[done ? `${done} corrigé${done > 1 ? 's' : ''} sur ${pts.length}` : pts.length ? plural(pts.length, 'point') : 'Aucun point ouvert', from].filter(Boolean).join(' · ')}</div>` : '<div class="empty" style="padding:18px 0">Aucun point relevé</div>') +
    (pts.length ? `<ul class="points">${[...pts].sort((x, y) => (x.fait ? 2 : x.encours ? 1 : 0) - (y.fait ? 2 : y.encours ? 1 : 0)).map(item).join('')}</ul>` : '') +
    (old.length ? `<details class="others" ${opened ? 'open' : ''}><summary>Corrigés et relus (${old.length})</summary><ul class="points">${old.map((m) => `<li class="fait"><span class="coche" aria-hidden="true">${CHECK}</span><div class="grow"><div class="nom" style="margin-top:2px">${esc(m.titre)}</div>${m.ou ? `<div class="where">${esc(m.ou)}</div>` : ''}</div></li>`).join('')}</ul></details>` : '');
  renderPointsFoot(b);
}

export function renderPointsFoot(b) {
  const pts = aFaire(b), ko = blockingOf(pts).length, n = F.sel.size;
  if (!canWrite(b) || !(pts.length || n)) { $('#sheet-foot').innerHTML = ''; return; }
  $('#sheet-foot').innerHTML = `${accordHtml(b)}<div class="actions">${n
    ? `<button class="btn" data-corriger="sel">${ICON.fix}Corriger · ${n}</button><button class="btn sec" data-citer="sel">${ICON.reply}Citer · ${n}</button>`
    : `<button class="btn" data-corriger="tout">${ICON.fix}Tout corriger · ${pts.length}</button>${ko && ko < pts.length ? `<button class="btn sec" data-corriger="bloquants">Bloquants · ${ko}</button>` : ''}`}</div>`;
}

function pickPoints(b, which) {
  const pts = aFaire(b);
  return which === 'tout' ? pts : which === 'bloquants' ? blockingOf(pts) : which === 'sel' ? pointsOf(b).filter((x) => F.sel.has(x.id) && !x.fait) : pointsOf(b).filter((x) => x.id === which);
}

export function corriger(which) {
  const b = F && branchByName(F.nom), pts = b ? pickPoints(b, which) : [];
  if (pts.length) confier(b, pts);
}

export async function confier(b, pts) { // le message part ; les remarques passent « en correction » (les contrôles et le conflit le sont dès que l'agent travaille)
  const f = F, refs = pts.filter((x) => x.ref).map((x) => x.ref);
  if (!f || f.envoi) return;
  await envoyer(b, fixMessage(b, pts));
  if (!f.envoi || !refs.length) return; // pas parti : il est revenu dans la saisie
  await post('corriger', { pr: num(b.pr.numero), points: refs }).catch(() => null);
  schedule(3000);
}

export function citer(which) {
  const b = F && branchByName(F.nom);
  if (!b) return;
  for (const x of pickPoints(b, which)) F.cites.add(x.id);
  F.sel.clear();
  F.onglet = 'conversation';
  renderFiche();
  if ($('#c-msg')) $('#c-msg').focus();
}

export async function doRelire(btn) {
  const k = btn.dataset.relire, b = F && branchByName(F.nom), corriges = 'corriges' in btn.dataset;
  const r = await busy(btn, corriges ? 'Demande' : esc(relecteur(k)), () => post('relire', { pr: Number(btn.dataset.pr), relecteur: k, ...(corriges ? { corriges } : {}) }).catch(() => null));
  if (!r || !r.ok) return fail(`${corriges ? 'Vérification' : 'Relecture'} pas demandée : ${(r && r.body.erreur) || 'service injoignable'}`);
  if (b && b.pr) { b.pr.relecture_demande = { etat: 'demandee', relecteur: k, quand: Date.now() / 1000, corriges }; if (F && F.onglet === 'points') renderFiche(true); }
  schedule(6000);
}
