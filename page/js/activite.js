// Ce que fait l'agent : son action en cours, celles d'avant chaque message, ses sous-agents et leur conversation, ses commandes
// d'arrière-plan. Lu dans les journaux de Claude Code (conversations/fil.py, conversations/sous_agents.py).
import { $, esc, num } from './base.js';
import { branchByName } from './branches.js';
import { loadConv, renderConv } from './conversation.js';
import { F, renderFiche } from './fiche.js';
import { ICON } from './icones.js';
import { api } from './reseau.js';
import { duree, plural, short } from './textes.js';

const depuis = (t) => (t ? duree(Math.max(60, Date.now() / 1000 - t)) : ''); // à la minute : la conversation ne se redessine pas à chaque seconde
const ETATS = { travaille: 'au travail', fini: 'fini', arrete: 'arrêté' };
const cleDe = (message) => `${F.sous ? F.sous.id : ''}/${message}`;

// ── Les actions ───────────────────────────────────────────────────────────────────────────────

const ligneHtml = (a) => {
  const dit = `<i class="${a.etat}"></i><span>${esc(a.texte)}</span>`;
  return a.sous_agent && !F.sous ? `<button data-sous-agent="${esc(a.sous_agent)}">${dit}${ICON.suite}</button>` : `<div>${dit}</div>`;
};

function listeHtml(message) {
  const x = F.faites && F.faites[cleDe(message)];
  return x && x.ouvert ? `<div class="faites">${x.liste ? x.liste.map(ligneHtml).join('') || '<div><span>Rien</span></div>' : '<div><span>Chargement…</span></div>'}</div>` : '';
}

export function faitesHtml(n, message) { // « 12 actions », avant un message : le toucher les déroule
  const ouvert = !!(F.faites && F.faites[cleDe(message)] || {}).ouvert;
  return n ? `<button class="compte-faites" data-faites="${esc(message)}" aria-expanded="${ouvert}">${plural(n, 'action')}${ICON.bas}</button>${listeHtml(message)}` : '';
}

async function lireFaites(message) {
  const f = F, b = f && branchByName(f.nom), cle = cleDe(message), x = f.faites[cle], sous = f.sous ? `/${encodeURIComponent(f.sous.id)}` : '';
  if (!b || !x) return;
  const r = await api(`actions/${encodeURIComponent(b.tache.nom)}/${encodeURIComponent(message)}${sous}`).catch(() => null);
  if (r && r.ok) x.liste = r.body.actions; else if (!x.liste) x.ouvert = false;
  if (F === f) renderConv();
}

export function deroulerFaites(message) {
  const cle = cleDe(message), x = ((F.faites = F.faites || {})[cle] = F.faites[cle] || { liste: null, ouvert: false });
  x.ouvert = !x.ouvert;
  renderConv();
  if (x.ouvert) lireFaites(message);
}

export function suivreFaites() { // la liste ouverte de ce qui se fait maintenant s'allonge avec lui
  const x = F && F.faites && F.faites[cleDe('fin')];
  if (x && x.ouvert) lireFaites('fin');
}

// ── En ce moment ──────────────────────────────────────────────────────────────────────────────

const sousHtml = (s) => `<button class="sous-agent ${s.etat}" data-sous-agent="${esc(s.id)}"><i></i><span><b>${esc(s.nom)}</b><small>${esc([s.etat === 'travaille' ? s.action || 'commence' : ETATS[s.etat], s.etat === 'travaille' ? depuis(s.t) : ''].filter(Boolean).join(' · '))}</small></span>${ICON.suite}</button>`;

export function enCoursHtml(c, mien) { // `mien` : l'heure de son dernier message, d'où se compte le tour
  const n = num(c.actions_en_cours), vifs = (c.sous_agents || []).filter((s) => s.etat === 'travaille'), finis = (c.sous_agents || []).filter((s) => s.etat !== 'travaille');
  let h = '';
  if (c.etat === 'travaille') {
    const dit = c.detail === 'sous_agents' ? 'Attend ses sous-agents' : (c.action && c.action.texte) || c.action || '', suite = [n ? plural(n, 'action') : '', mien ? `depuis ${depuis(mien)}` : ''].filter(Boolean).join(' · ');
    const dedans = `<span class="trois-points"><i></i><i></i><i></i></span><span>${dit ? `<b>${esc(dit)}</b>` : ''}<small>${suite}</small></span>`;
    h += n ? `${listeHtml('fin')}<button class="travail" data-faites="fin" aria-expanded="${!!((F.faites || {})[cleDe('fin')] || {}).ouvert}">${dedans}${ICON.bas}</button>` : `<div class="travail" role="status" aria-label="L'agent travaille">${dedans}</div>`;
  } else h += faitesHtml(n, 'fin');
  if (vifs.length || finis.length) {
    h += `<div class="annexes">${vifs.map(sousHtml).join('')}${finis.length ? `<button class="compte-faites" data-finis aria-expanded="${!!F.finis}">${plural(finis.length, 'sous-agent')} ${finis.length > 1 ? 'terminés' : 'terminé'}${ICON.bas}</button>${F.finis ? finis.map(sousHtml).join('') : ''}` : ''}</div>`;
  }
  if ((c.fonds || []).length) h += `<div class="annexes">${c.fonds.map((x) => `<div class="sous-agent travaille"><i></i><span><b>${esc(x.nom)}</b><small>En arrière-plan · ${depuis(x.t)}</small></span></div>`).join('')}</div>`;
  return h;
}

// Ce qui, là-dedans, change l'écran : à comparer d'une lecture à l'autre.
export const signature = (c) => JSON.stringify([c.detail, c.action, c.actions_en_cours, c.fonds, F.finis, (c.sous_agents || []).map((s) => [s.id, s.etat, s.action, s.etat === 'travaille' && depuis(s.t)]),
  Object.entries(F.faites || {}).map(([cle, x]) => [cle, x.ouvert, x.liste && x.liste.length, x.liste && x.liste.filter((a) => a.etat === 'cours').length]), F.sous && F.sous.id]);

export function deroulerFinis() {
  F.finis = !F.finis;
  renderConv();
}

// ── La conversation d'un sous-agent ───────────────────────────────────────────────────────────

export function ouvrirSousAgent(id) { // '' : retour à celle de l'agent
  if (!F) return;
  F.sous = id ? { id, conv: null } : null;
  renderFiche();
  if (!id) $('#sheet-body').scrollTop = $('#sheet-body').scrollHeight;
  loadConv();
}

export async function lireSousAgent(f, b) {
  const s = f.sous, r = s && await api(`conversation/${encodeURIComponent(b.tache.nom)}/${encodeURIComponent(s.id)}`).catch(() => null);
  if (r && r.ok && f.sous === s) s.conv = r.body;
}

export function teteSousHtml(b) {
  const c = F.sous.conv || {}, meta = [c.type, ETATS[c.etat], c.etat === 'travaille' ? depuis(c.t) : ''].filter(Boolean).join(' · ');
  return `<div class="tete-sous"><button data-sous-agent="" aria-label="Revenir à la conversation de ${esc(short(b.nom))}">${ICON.retour}</button><div><b>${esc(c.nom || 'Sous-agent')}</b><small>${esc(meta)}</small></div></div>`;
}
