// La fiche qui monte du bas : celle d'un commit, celle d'une branche et ses onglets.
import { lienDe } from './adresse.js';
import { voirButton } from './apercu.js';
import { L, mise, quitterMise } from './arbre.js';
import { arriveeDePr, arriveeDuCommit, arriveeHtml } from './arrivee.js';
import { $, esc, num, unfail } from './base.js';
import { aFaire, apercuConseille, attentesDe, branchByName, canWrite, convOf, endormable, essayable, etatApercu, mergeable, openOf, pointsOf, posable, proprio, provisoires, sessionLive, tacheNommee, terminable, urlOf, warmChip } from './branches.js';
import { agentChip, branchChips, ficheMeta } from './cartes.js';
import { consoHtml } from './conso.js';
import { contexteHtml, finieButton, montrerContexte } from './contexte.js';
import { controlesHtml } from './controles.js';
import { convTimer, loadConv, renderConv } from './conversation.js';
import { D } from './etat.js';
import { ICON } from './icones.js';
import { capturesOf, renderCaptures } from './images.js';
import { modelChip } from './modele.js';
import { aller, refermee, remplacer, seMontre } from './parcours.js';
import { parcoursHtml } from './etapes.js';
import { renderPoints } from './points.js';
import { BRANCHE } from './reglages.js';
import { api } from './reseau.js';
import { renderComposer, renommer } from './saisie.js';
import { seuilFiche } from './seuils.js';
import { departDe, envoiDe, teteNeuve } from './taches.js';
import { dayMonth, descOf, fullDate, parseSubj, plural, short, titleOf, unwrap } from './textes.js';
import { veilleButton } from './veille.js';
import { lieuHtml } from './lieux.js';
import { testerHtml } from './tester.js';
import { detailsDiscussion } from './discussions.js'; // en dernier : les modules s'importent en rond

export let F = null; // la fiche de branche ouverte : { nom, tache, onglet, sel, cites, conv, envoi }
let backTo = null, closing = null, levee = false, figee = 0; // figee : où en était la page, que le clavier de l'iPhone fait parfois défiler

// Toujours depuis `aller` (parcours.js), qui sait la rouvrir : « Retour » y ramène.
export function openSheet(head, body) {
  F = null;
  delete $('.sheet').dataset.vue;
  clearTimeout(convTimer);
  showSheet(head, body, false);
}

function showSheet(head, body, large) {
  const root = $('#sheet-root'), opening = !levee;
  $('#sheet-head').innerHTML = head;
  $('#sheet-tabs').innerHTML = '';
  $('#sheet-foot').innerHTML = '';
  $('#sheet-body').innerHTML = body;
  $('.sheet').classList.toggle('large', large);
  $('.sheet').classList.remove('neuve', 'sous');
  unfail();
  clearTimeout(closing);
  root.hidden = false;
  levee = true;
  seMontre();
  requestAnimationFrame(() => requestAnimationFrame(() => root.classList.add('open')));
  $('#sheet-body').scrollTop = 0;
  if (!opening) return;
  backTo = document.activeElement;
  $('.sheet').focus({ preventScroll: true });
  figee = scrollY;
  document.documentElement.classList.add('fige');
}

export function closeSheet() {
  baisser();
  refermee();
}

export function baisser() { // l'historique du navigateur en est là où il doit (parcours.js)
  const root = $('#sheet-root');
  F = null;
  clearTimeout(convTimer);
  if (!levee) return;
  levee = false;
  root.classList.remove('open');
  closing = setTimeout(() => { root.hidden = true; }, 280);
  document.documentElement.classList.remove('fige');
  if (root.contains(document.activeElement)) document.activeElement.blur();
  if (matchMedia('(max-width:1023px)').matches && Math.abs(scrollY - figee) > 1) scrollTo(0, figee);
  if (backTo && backTo.isConnected) backTo.focus({ preventScroll: true });
  backTo = null;
}

// Le clavier de l'iPhone ne redimensionne pas la page : tant qu'un champ a le focus, la fiche suit la partie visible. Sans
// champ actif, rien n'est mesuré : elle reprend tout l'écran, quoi que Safari ait gardé du clavier.
if (window.visualViewport) {
  const vue = window.visualViewport, root = $('#sheet-root');
  const fit = () => {
    const a = document.activeElement, suit = root.contains(a) && a.matches('textarea,input:not([type="checkbox"])') && vue.scale < 1.02;
    if (suit) {
      root.style.setProperty('--vue-h', `${Math.round(vue.height)}px`);
      root.style.setProperty('--vue-t', `${Math.round(vue.offsetTop)}px`);
    } else { root.style.removeProperty('--vue-h'); root.style.removeProperty('--vue-t'); }
    // Un clavier, pas la petite barre d'un clavier physique.
    root.classList.toggle('clavier', suit && document.documentElement.clientHeight - vue.height > 120);
  };
  for (const quoi of ['resize', 'scroll']) vue.addEventListener(quoi, fit);
  root.addEventListener('focusin', fit);
  root.addEventListener('focusout', () => setTimeout(fit, 120)); // après le toucher en cours : son bouton ne doit pas bouger dessous
}

// Toucher un bouton de la saisie n'en sort pas : le clavier reste ouvert.
$('#sheet-foot').addEventListener('mousedown', (e) => { if (e.target.closest('button') && document.activeElement === $('#c-msg')) e.preventDefault(); });

// La conversation lue à sa fin y reste quand la place change (clavier, message qui s'allonge).
let colle = true, haute = 0; // haute : un défilement annoncé après un changement de hauteur n'est pas un geste du lecteur

$('#sheet-body').addEventListener('scroll', () => { const x = $('#sheet-body'); if (x.clientHeight === haute) colle = x.scrollHeight - x.scrollTop - x.clientHeight < 90; }, { passive: true });

export const place = new ResizeObserver((vus) => {
  for (const { target: x } of vus) {
    if (x.id === 'c-msg' ? x.selectionStart === x.value.length : colle && F && F.onglet === 'conversation' && !$('.sheet').classList.contains('neuve')) x.scrollTop = x.scrollHeight;
    if (x.id === 'sheet-body') haute = x.clientHeight;
  }
});

place.observe($('#sheet-body'));

document.addEventListener('keydown', (e) => {
  if (e.key !== 'Escape' || e.defaultPrevented) return; // Échap a déjà servi à fermer une liste (saisie.js)
  if (mise && $('#sheet-root').hidden) quitterMise(); else closeSheet();
});

$('#sheet-root').addEventListener('click', (e) => { if (e.target.closest('[data-close]')) closeSheet(); });
const extLink = (href, label, icon) => `<a class="btn sec" href="${esc(href)}" target="_blank" rel="noopener">${icon || ''}${label} ${icon ? '' : ICON.ext}</a>`;

export function openCommit(i) {
  const { s } = L.rows[i].c;
  return aller(() => { const la = L.rows.findIndex((x) => x.c.s === s); return la < 0 ? false : montrerCommit(la); });
}

async function montrerCommit(i) {
  const r = L.rows[i], c = r.c, sj = parseSubj(c.m);
  const old = L.passees.get(r.owner);
  const q = L.fusions.get(c.s);
  const where = q ? `Fusion de #${num(q.numero)} ${short(q.nom)} dans ${BRANCHE}` : old ? `#${num(old.numero)} ${short(old.nom)} · ${old.etat === 'MERGED' ? 'fusionnée' : 'fermée'}` : r.owner && r.owner !== 'main' ? short(r.owner) : BRANCHE;
  const head = `<div class="kicker">${esc(where)} · ${esc(fullDate(c.t))}</div><h3 id="sheet-title">${esc(sj.text)}</h3>`;
  const tags = [];
  const t = L.traits.get(c.s);
  if (t) tags.push(...t.prod.map((x) => `<span class="chip ${x.service ? 'ok' : ''}">${esc(x.texte)} · en production ${esc(dayMonth(x.date))}</span>`), ...t.versions.map((v) => `<span class="chip acc">${esc(v)}</span>`));
  const merged = c.pr && D.fusions && D.fusions[c.pr];
  if (merged) tags.push(`<span class="chip">PR #${num(merged.numero)} · +${num(merged.ajouts)} −${num(merged.retraits)} · ${plural(num(merged.fichiers), 'fichier')}</span>`);
  const sienne = q || merged || old, a = sienne ? arriveeDePr(num(sienne.numero)) : arriveeDuCommit(c.s);
  if (a && !(a.etat === 'oui' && t && t.prod.length)) tags.unshift(arriveeHtml(a)); // livré à ce commit même : c'est déjà dit, avec sa date
  const acts = [voirButton(c.s)];
  if (c.c) acts.push(extLink(c.c, 'Conversation', ICON.chat));
  acts.push(finieButton(num((q || merged || {}).numero), c.s));
  const n = num((merged || old || {}).numero), open = branchByName(r.owner);
  if (n || (open && open.pr)) acts.push(`<button class="btn sec" data-mise="pr:${n || num(open.pr.numero)}">${ICON.graphe}Commits de #${n || num(open.pr.numero)}</button>`);
  if (merged || old) acts.push(extLink((merged || old).url, 'PR'));
  if (D.depot) acts.push(extLink(`${D.depot}/commit/${c.s}`, 'GitHub'));
  openSheet(head, `${tags.length ? `<div class="chips">${tags.join('')}</div>` : ''}<div class="actions">${acts.join('')}</div>${consoHtml((q || L.lignes.get(c.s) || {}).jetons)}<div id="detail" data-sha="${esc(c.s)}"></div>`);
  const d = await api('commit/' + c.s).catch(() => null);
  const box = $('#detail');
  if (!d || !d.ok || !box || box.dataset.sha !== c.s) return; // une autre fiche a été ouverte entre-temps
  const x = d.body;
  const files = (x.fichiers || []).map((f) => `<li><span>${esc(f.chemin)}</span><span class="plus">+${esc(f.plus)}</span><span class="moins">−${esc(f.moins)}</span></li>`).join('');
  box.innerHTML = `${x.message ? `<div class="msg">${esc(unwrap(x.message))}</div>` : ''}
    <details style="margin-top:14px"><summary style="cursor:pointer;color:var(--muted);font-size:14px;min-height:44px;display:flex;align-items:center">${plural(num(x.nb_fichiers), 'fichier')}${x.claude ? ' · écrit par une session Claude' : ''}</summary>
    <ul class="files">${files}</ul></details><div class="fullsha">${esc(x.sha)}</div>`;
}

function tabsOf(b) {
  if (b === provisoires[b.nom]) return [['conversation', 'Conversation', '']]; // ni commit ni PR encore
  const tabs = [], pts = openOf(b).length, p = b.pr;
  if (proprio() && b.tache) tabs.push(['conversation', 'Conversation', '']);
  if (p && p.etat === 'OPEN' && (!p.brouillon || p.relecture || b.a_essayer) || pointsOf(b).length) tabs.push(['points', 'Points', pts || '']);
  if (capturesOf(b).length) tabs.push(['images', 'Images', capturesOf(b).length]);
  tabs.push(['details', 'Détails', '']);
  return tabs;
}

export function openBranch(name, onglet, comment = aller) {
  const b = branchByName(name);
  if (!b) return false;
  const tabs = tabsOf(b).map((t) => t[0]), c = convOf(b);
  if (!onglet) onglet = [c && (c.question || attentesDe(b).length) ? 'conversation' : '', aFaire(b).length ? 'points' : '', 'conversation'].find((x) => tabs.includes(x));
  const x = { nom: name, tache: b.tache && b.tache.nom, onglet: tabs.includes(onglet) ? onglet : 'details', sel: new Set(), cites: new Set(), conv: null, sig: '', cmds: null, grandes: new Set() };
  const adresse = () => (branchByName(x.nom) === provisoires[x.nom] ? '' : lienDe('ouvrir', x.tache || x.nom));
  return (F && F.nom === name ? remplacer : comment)(() => rouvrir(x), adresse); // un autre onglet de la même : pas une étape de plus
}

export function rouvrir(x, sous = null) { // telle qu'on l'avait laissée : son onglet, ce qui y était cité ou coché
  const la = x.tache && tacheNommee(x.tache); // l'agent a pu renommer sa branche
  if (la) x.nom = la.nom;
  const b = branchByName(x.nom);
  if (!b) return false;
  F = Object.assign(x, { envoi: envoiDe(b), sous });
  showSheet('', '', true);
  return renderFiche();
}

const A_ESSAYER = '<span class="chip wait">À essayer</span>';
const DEMARRE = '<span class="chip ok live"><span class="dot"></span>Démarre</span>';

export function renderFiche(refresh) {
  const b = F && branchByName(F.nom);
  if (!b) return closeSheet();
  const p = b.pr, tabs = tabsOf(b);
  if (!tabs.some((t) => t[0] === F.onglet)) F.onglet = 'details';
  $('.sheet').dataset.vue = F.onglet;
  $('.sheet').classList.toggle('neuve', !!b.neuve);
  $('.sheet').classList.toggle('sous', !!F.sous && F.onglet === 'conversation');
  if (b.neuve) teteNeuve(b);
  else $('#sheet-head').innerHTML = `<div class="kicker">${ficheMeta(b)}</div><h3 id="sheet-title">${esc(titleOf(b))}</h3><div class="chips">${b.a_essayer ? A_ESSAYER : ''}${departDe(b) ? DEMARRE : F.onglet === 'conversation' ? agentChip(b) + warmChip(b) + (canWrite(b) ? '' : modelChip(b)) : branchChips(b) + (b.type === 'active' ? modelChip(b) : '')}</div>`;
  if (!b.neuve) $('#sheet-tabs').innerHTML = tabs.length < 2 ? '' : `<div class="seg" role="group" aria-label="Fiche">${tabs.map(([id, label, n]) =>
    `<button aria-pressed="${id === F.onglet}" data-onglet="${id}">${label}${n ? `<small>${n}</small>` : ''}</button>`).join('')}</div>`;
  F.sig = ficheSig(b);
  if (F.onglet === 'conversation') {
    if (!refresh) { F.vu = ''; renderConv(); } // au rafraîchissement, la lecture reste où elle en est
    renderComposer(b);
    if (!refresh) loadConv();
  }
  else if (F.onglet === 'points') renderPoints(b);
  else if (F.onglet === 'images') renderCaptures(b);
  else renderDetails(b);
}

// Les données se rafraîchissent toutes les 30 s : la fiche ouverte ne se redessine que si elle change.
const ficheSig = (b) => JSON.stringify([b.tete, b.pr, b.a_essayer, sessionLive(b), canWrite(b), convOf(b) && [convOf(b).etat, convOf(b).detail, convOf(b).question, convOf(b).nb_sous_agents, attentesDe(b).map((x) => [x.id, x.genre])], F.onglet, tabsOf(b), capturesOf(b), F.onglet === 'details' && [b.tache && b.tache.jetons, b.parcours], b.tache && b.tache.seuil, !!departDe(b), b.neuve && D.agents, etatApercu(b.tete || '-')]);

export function refreshFiche() {
  for (const [nom, p] of Object.entries(provisoires)) if (!p.neuve && tacheNommee(p.tache.nom)) delete provisoires[nom];
  if (!F) return;
  const la = F.tache && tacheNommee(F.tache); // l'agent a pu renommer sa branche
  if (la && la.nom !== F.nom) { renommer(F.nom, la.nom); F.nom = la.nom; }
  const b = branchByName(F.nom);
  if (!b) return closeSheet();
  if (F.sig === ficheSig(b) || document.activeElement?.closest('.recrire,.choisir')) return; // il écrit dans la fiche de contexte, ou choisit un chantier : plus tard
  const top = $('#sheet-body').scrollTop, typing = document.activeElement === $('#c-msg'), caret = typing && $('#c-msg').selectionStart;
  const pts = pointsOf(b), garde = (set, ids) => { for (const id of set) if (!ids.has(id)) set.delete(id); };
  garde(F.cites, new Set(pts.map((x) => x.id)));
  garde(F.sel, new Set(pts.filter((x) => !x.fait).map((x) => x.id))); // corrigé entre-temps : sa case n'est plus là
  const before = F.onglet;
  renderFiche(tabsOf(b).some((t) => t[0] === before));
  if (F && F.onglet !== 'conversation') $('#sheet-body').scrollTop = top;
  if (typing && $('#c-msg') && document.activeElement !== $('#c-msg')) { $('#c-msg').focus({ preventScroll: true }); $('#c-msg').setSelectionRange(caret, caret); }
}

function renderDetails(b) {
  if (b.discussion) return detailsDiscussion(b);
  const p = b.pr, url = urlOf(b), acts = [], dabord = apercuConseille(b) ? 'sec' : '';
  if (mergeable(b)) acts.push(`<button class="btn ${dabord}" data-merge="${esc(b.nom)}" data-tete="${esc(p.tete)}">${ICON.merge}Fusionner</button>`);
  if (essayable(b)) acts.push(`<button class="btn ${dabord}" data-valider="${esc(b.nom)}" data-tete="${esc(p.tete)}">${ICON.check}Valider</button>`);
  if (posable(b)) acts.push(`<button class="btn" data-poser="${esc(b.nom)}" data-tete="${esc(b.tete)}">${ICON.merge}Poser sur ${BRANCHE}</button>`);
  if (terminable(b)) acts.push(`<button class="btn sec" data-terminer="${esc(b.nom)}">Terminer</button>`);
  if (b.avance && !b.perimee) acts.push((mergeable(b) || essayable(b)) && !dabord ? voirButton(b.tete, 'Voir').replace('class="btn"', 'class="btn sec"') : voirButton(b.tete, 'Voir'));
  if (b.tache && b.tache.nom) acts.push(testerHtml(b.tache.nom));
  if (url) acts.push(extLink(url, 'App Claude', ICON.chat));
  if (b.avance) acts.push(`<button class="btn sec" data-mise="${esc(p && p.etat === 'OPEN' ? 'pr:' + num(p.numero) : 'branche:' + b.nom)}">${ICON.graphe}Commits</button>`);
  if (p) acts.push(extLink(p.url, 'PR'), extLink(p.url + '/files', 'Différences'));
  else if (D.depot && b.avance) acts.push(extLink(`${D.depot}/compare/${encodeURIComponent(BRANCHE)}...${encodeURIComponent(b.nom)}`, 'Différences'));
  if (p && (p.echecs || []).some((c) => c.url)) acts.push(extLink(p.url + '/checks', 'CI'));
  if (endormable(b) && !departDe(b)) acts.push(veilleButton(b));
  $('#sheet-body').innerHTML = (descOf(b) ? `<div class="msg" style="margin-top:10px">${esc(descOf(b))}</div>` : '') + parcoursHtml(b) + `<div class="actions">${acts.join('')}</div>` +
    (p && (p.verifications || []).length ? `<ul class="checks" aria-label="Ce qui a été vérifié">${controlesHtml(p.verifications)}</ul>` : '') + lieuHtml(b) +
    consoHtml(b.tache && b.tache.jetons) + seuilFiche(b) +
    (p && p.relecture && p.relecture.resume ? `<div class="msg">${esc(unwrap(p.relecture.resume))}</div>` : '') +
    `<div class="fullsha">${p && p.ajouts != null ? `+${num(p.ajouts)} −${num(p.retraits)} · ${plural(num(p.fichiers), 'fichier')} · ` : ''}${num(b.retard) ? `${plural(num(b.retard), 'commit')} de retard sur ${BRANCHE} · ` : ''}${esc(b.nom)} · ${esc(b.tete)}</div>` + contexteHtml(b);
  $('#sheet-foot').innerHTML = '';
  montrerContexte();
}
