// La conversation d'une tâche : la relire, la montrer.
import { enCoursHtml, faitesHtml, lireSousAgent, signature, suivreFaites, teteSousHtml } from './activite.js';
import { $, esc } from './base.js';
import { branchByName, convOf } from './branches.js';
import { brouillonsHtml } from './brouillons.js';
import { F, refreshFiche } from './fiche.js';
import { lotsOf } from './images.js';
import { adresse, piecesHtml } from './jointes.js';
import { md } from './markdown.js';
import { api, showState } from './reseau.js';
import { renderComposer } from './saisie.js';
import { constater, departDe, occupation } from './taches.js';
import { dayKey, dayMonth, hhmm, rel } from './textes.js';

export let convTimer = null;
const ETAPES = { worktree: 'worktree', dependances: 'dépendances', session: 'session' }; // celles d'un départ (taches/depart.py)

export async function loadConv() {
  clearTimeout(convTimer);
  const f = F, b = f && branchByName(f.nom);
  if (!b || !b.tache || f.onglet !== 'conversation') return;
  if (b.neuve) { f.conv = { messages: [], etat: 'neuve' }; return renderConv(); }
  const again = (ms) => { clearTimeout(convTimer); convTimer = setTimeout(loadConv, ms); };
  if (document.hidden) return again(5000);
  const r = await api('conversation/' + encodeURIComponent(b.tache.nom)).catch(() => null);
  if (F !== f || f.onglet !== 'conversation') return; // une autre fiche, un autre onglet
  if (r && r.status === 401) return showState(401);
  const depart = departDe(b);
  if (depart && constater(depart, r)) return; // il a manqué : la fiche montre déjà la suite
  if (r && r.ok) {
    f.conv = r.body;
    if (convOf(b) && !depart) { // plus fraîche que les données du projet : l'en-tête dit la même chose que la conversation
      const { etat, detail, question, attentes, nb_sous_agents } = r.body;
      Object.assign(convOf(b), { etat, detail, question, attentes, nb_sous_agents });
      refreshFiche();
    }
  }
  else if (r && r.status === 404 && !depart) f.conv = { messages: [], etat: 'arretee' };
  if (r && r.ok && !f.cmds && r.body.joignable && r.body.etat !== 'arretee') { // ce que « / » lance dans CETTE session : lu une fois
    f.cmds = [];
    api('commandes/' + encodeURIComponent(b.tache.nom)).then((x) => {
      if (F !== f || !x.ok || !(x.body.commandes || []).length) return;
      f.cmds = x.body.commandes;
      renderComposer(b);
    }).catch(() => {});
  }
  if (f.envoi && f.conv) { // le message envoyé est dans le journal : il n'est plus « en route »
    const k = norm(f.envoi.texte);
    if (f.conv.messages.some((m) => m.qui === 'moi' && !f.envoi.avant.has(m.id) && norm(m.texte) === k)) f.envoi = null;
  }
  if (f.sous) await lireSousAgent(f, b);
  if (F !== f || f.onglet !== 'conversation') return;
  renderConv();
  renderComposer(b);
  suivreFaites();
  again(f.envoi || (f.conv && (['travaille', 'demarre'].includes(f.conv.etat) || (f.conv.attentes || []).length || f.conv.nb_sous_agents)) ? 3000 : 12000);
}
const norm = (t) => String(t || '').replace(/\s+/g, ' ').trim().slice(0, 200);

export function renderConv() {
  if (!F || F.onglet !== 'conversation') return; // une réponse du service arrivée après un changement d'onglet
  const c = F.sous ? F.sous.conv : F.conv, box = $('#sheet-body'), b = branchByName(F.nom);
  if (!c) { box.innerHTML = `${F.sous ? teteSousHtml(b) : ''}<div class="conv"><div class="note">Chargement…</div></div>`; return; }
  const msgs = c.messages || [], last = msgs[msgs.length - 1];
  const lots = F.sous ? [] : lotsOf(b).filter((x) => !msgs.length || x.t >= msgs[0].t);
  const neuve = c.etat === 'neuve' && !F.envoi ? brouillonsHtml() + occupation() : ''; // rien d'envoyé encore : les autres brouillons
  const vu = [neuve, lots.map((x) => x.html).join(), msgs.length, last && last.id, last && last.texte.length, last && last.actions, c.etat, c.etape, c.etat === 'demarre' && rel(c.t), signature(c), F.envoi && F.envoi.t, F.deplie && F.deplie.size].join(':');
  const vues = (cle, adresses) => (adresses.length ? `<div class="vues">${adresses.map((a, k) => `<button class="vue${F.grandes.has(`${cle}:${k}`) ? ' grande' : ''}" data-agrandir="${esc(cle)}:${k}" aria-label="Agrandir l'image"><img src="${esc(a)}" alt="" loading="lazy"></button>`).join('')}</div>` : '');
  if (vu === F.vu) return;
  const first = !F.vu, bottom = first || box.scrollHeight - box.scrollTop - box.clientHeight < 90, top = box.scrollTop;
  F.vu = vu;
  F.deplie = F.deplie || new Set();
  let h = '', prev = 0;
  const captures = (avant) => { while (lots.length && lots[0].t < avant) { const x = lots.shift(); h += `<div class="vignettes ${x.moi ? 'moi' : ''}">${x.html}</div>`; } };
  msgs.forEach((m, k) => {
    captures(m.t);
    if (m.t - prev > 1800) h += `<div class="when">${dayKey(m.t) === dayKey(Date.now() / 1000) ? hhmm(m.t) : `${esc(dayMonth(m.t))} ${hhmm(m.t)}`}</div>`;
    prev = m.t;
    h += faitesHtml(m.actions, m.id);
    if (m.reponses) { h += `<div class="bulle moi reponse">${m.reponses.map(([q, r]) => `<div><small>${esc(q)}</small>${r ? `<p>${esc(r)}</p>` : ''}</div>`).join('')}</div>`; return; }
    if (m.qui === 'note') { h += `<div class="note">${esc(m.texte)}</div>`; return; }
    const images = c.tache ? m.images || [] : [], fichiers = m.fichiers || [];
    if (!m.texte && !images.length && !fichiers.length) return;
    const fold = k < msgs.length - 1 && m.texte.length > 700 && !F.deplie.has(m.id); // le dernier message reste entier
    h += `<div class="bulle ${['moi', 'consigne'].includes(m.qui) ? m.qui : 'agent'}${fold ? ' repli' : ''}">${vues(m.id, images.map((n) => adresse(c.tache, n)))}${piecesHtml(fichiers, c.tache)}${m.texte ? `<div class="md">${md(m.texte)}</div>` : ''}${fold ? `<button class="suite" data-suite="${esc(m.id)}">Tout afficher</button>` : ''}</div>`;
  });
  if (!msgs.length && (F.sous || !F.envoi)) h += c.etat === 'neuve' ? neuve : `<div class="note">${esc(c.erreur || 'Aucun message')}</div>`;
  captures(Infinity);
  if (F.envoi && !F.sous) h += `<div class="bulle moi${c.etat === 'demarre' ? '' : ' envoi'}">${vues('envoi', F.envoi.images)}${piecesHtml(F.envoi.fichiers)}${F.envoi.texte ? `<div class="md">${md(F.envoi.texte)}</div>` : ''}</div>`;
  if (c.etat === 'demarre') {
    h += `<div class="travail" role="status"><i></i><i></i><i></i><span class="kicker">Démarrage · ${ETAPES[c.etape]}${Date.now() / 1000 - c.t < 60 ? '' : ` · ${rel(c.t).replace('il y a ', 'depuis ')}`}</span></div>`;
  }
  const mien = msgs.filter((m) => m.qui !== 'agent' && m.qui !== 'note').pop();
  if (c.etat !== 'demarre' && !(F.envoi && !F.sous && c.etat !== 'travaille')) h += enCoursHtml(c, mien && mien.t);
  box.innerHTML = `${F.sous ? teteSousHtml(b) : ''}<div class="conv">${h}</div>`;
  box.scrollTop = bottom && !neuve ? box.scrollHeight : top;
}
