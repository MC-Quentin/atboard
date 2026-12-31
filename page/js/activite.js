// Ce que fait l'agent : son étape ou son action en cours, celles d'avant chaque message, ses sous-agents et leur conversation, ses commandes
// d'arrière-plan. Lu dans les journaux (conversations/fil.py, sous_agents.py, avancement.py) ; ce que son programme ne dit pas ne se montre pas.
import { $, esc, num } from './base.js';
import { branchByName } from './branches.js';
import { loadConv, renderConv } from './conversation.js';
import { F, renderFiche } from './fiche.js';
import { ICON } from './icones.js';
import { md } from './markdown.js';
import { api } from './reseau.js';
import { duree, jetons, plural, short } from './textes.js';

const depuis = (t) => (t ? duree(Math.max(60, Date.now() / 1000 - t)) : ''); // à la minute : la conversation ne se redessine pas à chaque seconde
const ETATS = { travaille: 'au travail', fini: 'fini', rate: 'en échec', arrete: 'arrêté' };
const derniere = (s) => (s.actions || [])[(s.actions || []).length - 1] || ''; // son action du moment
const temps = (s) => (s.etat === 'travaille' ? depuis(s.t) : s.duree ? duree(s.duree) : '');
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

// ── Un lot de sous-agents, là où l'agent les a lancés ─────────────────────────────────────────

const vifs = (lot) => lot.filter((s) => s.etat === 'travaille');

function resumeLot(lot) { // « 3 sous-agents · 2 finis · 4 min » : du premier départ à la dernière fin
  const combien = (etat) => lot.filter((s) => s.etat === etat).length, dit = (etat, n) => (etat === 'rate' ? `${n} en échec` : plural(n, ETATS[etat]));
  const sorts = lot.length === 1 ? [ETATS[lot[0].etat]] : ['fini', 'rate', 'arrete'].filter(combien).map((etat) => dit(etat, combien(etat)));
  const debut = Math.min(...lot.map((s) => s.t || Infinity)), fin = Math.max(...lot.map((s) => (s.duree ? s.t + s.duree : 0)));
  const long = vifs(lot).length ? depuis(debut) : lot.length === 1 ? temps(lot[0]) : fin > debut ? duree(fin - debut) : '';
  return [plural(lot.length, 'sous-agent'), ...(sorts.length || !vifs(lot).length ? sorts : [ETATS.travaille]), long].filter(Boolean).join(' · ');
}

function confieHtml(s) { // sa mission et sa conclusion ; la toucher ouvre sa conversation, si elle se garde encore
  const meta = [s.type, ETATS[s.etat], temps(s), s.jetons ? `${jetons(s.jetons)} jetons` : ''].filter(Boolean).join(' · ');
  const tete = `<i></i><span><b>${esc(s.nom || 'Sous-agent')}</b>${meta ? `<small>${esc(meta)}</small>` : ''}</span>`, ouvre = s.ouvre && !(F && F.sous);
  const faites = s.etat === 'travaille' && (s.actions || []).length ? `<div class="faites">${s.actions.map((a) => `<div><span>${esc(a)}</span></div>`).join('')}</div>` : '';
  return `<div class="confie">${ouvre ? `<button class="sous-agent ${esc(s.etat)}" data-sous-agent="${esc(s.id)}">${tete}${ICON.suite}</button>` : `<div class="sous-agent ${esc(s.etat)}">${tete}</div>`}${faites}${s.resultat ? `<div class="md">${md(s.resultat)}</div>` : ''}</div>`;
}

export function lotHtml(lot) {
  if (!(lot || []).length) return '';
  const cle = lot[0].id; // un pli du navigateur : il s'ouvre aussi là où rien ne se redessine (une tâche finie)
  return `<details class="lot" data-lot="${esc(cle)}"${F && F.lots && F.lots.has(cle) ? ' open' : ''}><summary class="compte-faites">${esc(resumeLot(lot))}${ICON.bas}</summary>${lot.map(confieHtml).join('')}</details>`;
}

export function retenirLots(box) { // avant de redessiner : ceux qu'il a ouverts le restent
  F.lots = F.lots || new Set();
  for (const pli of box.querySelectorAll('[data-lot]')) F.lots[pli.hasAttribute('open') ? 'add' : 'delete'](pli.dataset.lot);
}

// ── En ce moment ──────────────────────────────────────────────────────────────────────────────

const sousHtml = (s) => `<button class="sous-agent ${s.etat}" data-sous-agent="${esc(s.id)}"><i></i><span><b>${esc(s.nom)}</b><small>${esc([derniere(s) || 'commence', temps(s)].filter(Boolean).join(' · '))}</small></span>${ICON.suite}</button>`;

export function enCoursHtml(c, mien) { // `mien` : l'heure de son dernier message, d'où se compte le tour
  const n = num(c.actions_en_cours), e = c.avancee, dernier = (c.messages || [])[(c.messages || []).length - 1];
  let h = lotHtml(c.lot);
  if (c.etat === 'travaille') {
    const dit = (e && e.texte) || (c.detail === 'sous_agents' ? 'Attend ses sous-agents' : (c.action && c.action.texte) || derniere(c));
    const suite = [e && e.total ? `étape ${e.rang} sur ${e.total}` : '', n ? plural(n, 'action') : '', mien ? `depuis ${depuis(mien)}` : ''].filter(Boolean).join(' · ');
    const redit = dernier && dernier.qui === 'agent' && dernier.texte.length <= 200, raison = e || !dit || redit ? '' : c.pourquoi; // son message, juste au-dessus, le dit déjà
    const dedans = `<span class="trois-points"><i></i><i></i><i></i></span><span>${dit ? `<b>${esc(dit)}</b>` : ''}${raison ? `<small class="pourquoi">${esc(raison)}</small>` : ''}<small>${suite}</small></span>`;
    h += n ? `${listeHtml('fin')}<button class="travail" data-faites="fin" aria-expanded="${!!((F.faites || {})[cleDe('fin')] || {}).ouvert}">${dedans}${ICON.bas}</button>` : `<div class="travail" role="status" aria-label="L'agent travaille">${dedans}</div>`;
  } else h += faitesHtml(n, 'fin');
  if ((c.sous_agents || []).length) h += `<div class="annexes">${c.sous_agents.map(sousHtml).join('')}</div>`;
  if ((c.fonds || []).length) h += `<div class="annexes">${c.fonds.map((x) => `<div class="sous-agent travaille"><i></i><span><b>${esc(x.nom)}</b><small>En arrière-plan · ${depuis(x.t)}</small></span></div>`).join('')}</div>`;
  return h;
}

// Ce qui, là-dedans, change l'écran : à comparer d'une lecture à l'autre.
const suivis = (lot) => (lot || []).map((s) => [s.id, s.nom, s.etat, s.actions, (s.resultat || '').length, temps(s)]);
export const signature = (c) => JSON.stringify([c.detail, c.action, c.avancee, c.pourquoi, c.actions_en_cours, c.fonds, suivis(c.sous_agents), suivis(c.lot), (c.messages || []).filter((m) => m.lot).map((m) => suivis(m.lot)),
  Object.entries(F.faites || {}).map(([cle, x]) => [cle, x.ouvert, x.liste && x.liste.length, x.liste && x.liste.filter((a) => a.etat === 'cours').length]), F.sous && F.sous.id]);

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
  const c = F.sous.conv || {}, meta = [c.type, ETATS[c.etat], temps(c), c.jetons ? `${jetons(c.jetons)} jetons` : ''].filter(Boolean).join(' · ');
  return `<div class="tete-sous"><button data-sous-agent="" aria-label="Revenir à la conversation de ${esc(short(b.nom))}">${ICON.retour}</button><div><b>${esc(c.nom || 'Sous-agent')}</b><small>${esc(meta)}</small></div></div>`;
}
