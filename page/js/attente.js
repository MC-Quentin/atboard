// Ce que Claude Code attend du propriétaire, au-dessus de la saisie : une question et ses choix, ou une autorisation et tout ce
// qu'elle ferait. Une réponse vise la demande AFFICHÉE (son identifiant et l'empreinte de son contenu), jamais « celle en cours ».
import { $, busy, esc, fail, toast, unfail } from './base.js';
import { branchByName, urlOf } from './branches.js';
import { loadConv } from './conversation.js';
import { F } from './fiche.js';
import { ICON } from './icones.js';
import { post, schedule } from './reseau.js';
import { drafts, renderComposer } from './saisie.js';
import { cap, plural } from './textes.js';

export const GENRES = { question: 'Question', autorisation: 'Autorisation' };
const prepares = {}; // par demande : { questions: [{ choix, libre, autre }], mot }, ce qui est touché ou écrit et pas envoyé
let montree = null, depuis = 0; // la demande à l'écran, et depuis quand

// Ce qui se lirait autrement que ce qui s'exécute : caractères de commande, sens d'écriture inversé, largeur nulle.
export const CACHES = /[\u0000-\u0008\u000b-\u001f\u007f-\u009f\u00ad\u061c\u115f\u1160\u180e\u200b-\u200f\u2028-\u202e\u2060-\u206f\u3164\ufeff\uffa0]|[\u{e0000}-\u{e007f}]/gu;
export const franc = (s) => esc(s).replace(CACHES, (c) => `<i class="cache">U+${c.codePointAt(0).toString(16).toUpperCase().padStart(4, '0')}</i>`);

const vierge = (d) => ({ questions: (d.questions || []).map(() => ({ choix: [], libre: false, autre: '' })), mot: '' });
const prepare = (d) => (d.repondable ? prepares[d.id] = prepares[d.id] || vierge(d) : vierge(d)); // sans réponse d'ici, pas d'identifiant : rien à garder

function questionHtml(q, k, x, repondable) {
  const genre = q.plusieurs ? 'checkbox' : 'radio';
  const entree = (rang, mis) => (repondable ? `<input type="${genre}" name="d-q${k}" data-choix-de="${k}" value="${rang}"${mis ? ' checked' : ''}>` : '');
  return `<fieldset><legend>${franc(q.question).replace(/ ([?!:;»])/g, '\u00a0$1')}</legend>${q.choix.map((o, i) =>
    `<label class="opt">${entree(i, x.choix.includes(i))}<span><b>${franc(o.nom)}</b>${o.description ? `<small>${franc(o.description)}</small>` : ''}${o.apercu ? `<pre>${franc(o.apercu)}</pre>` : ''}</span></label>`).join('')}` +
    (repondable ? `<label class="opt">${entree('autre', x.libre)}<textarea rows="1" maxlength="4000" data-autre-de="${k}" placeholder="Autre" aria-label="Autre réponse">${esc(x.autre)}</textarea></label>` : '') + '</fieldset>';
}

function partieHtml(p) {
  if (p.dit) return `<p>${franc(p.texte)}</p>`;
  const corps = p.lignes ? `<pre class="diff">${p.lignes.map(([s, t]) => `<span class="${{ '+': 'plus', '-': 'moins', '…': 'saut' }[s] || ''}"><i>${s === '-' ? '−' : s}</i>${franc(t) || ' '}</span>`).join('')}</pre>` : `<pre>${franc(p.texte)}</pre>`;
  return (p.nom || p.note ? `<div class="kicker">${esc(p.nom || cap(p.note))}</div>` : '') + corps;
}

const lignesDe = (d) => (d.parties || []).filter((p) => !p.dit).reduce((n, p) => n + (p.lignes ? p.lignes.length : p.texte.split('\n').length), 0);

function demandeHtml(b, d, n) {
  const x = prepare(d), question = d.genre === 'question', url = urlOf(b), longue = question ? 0 : lignesDe(d);
  const tete = [question ? '' : d.nom, d.outil && !question && d.nom !== d.outil ? d.outil : '', d.agent != null ? `sous-agent ${d.agent}`.trim() : '', longue > 12 ? plural(longue, 'ligne') : '', n > 1 ? `1 sur ${n}` : ''].filter(Boolean).join(' · ');
  const corps = question ? (d.questions || []).map((q, k) => questionHtml(q, k, x.questions[k], d.repondable)).join('') : (d.parties || []).map(partieHtml).join('');
  // Les boutons viennent APRÈS le contenu, jamais épinglés : pour autoriser, il a fallu tout faire défiler.
  const suite = !d.repondable ? (url ? `<a class="btn" href="${esc(url)}" target="_blank" rel="noopener">${ICON.chat}Répondre dans l'app Claude</a>` : '')
    : question ? '<button class="btn" data-decide="choix">Répondre</button>'
      : '<button class="btn sec" data-decide="non">Refuser</button><button class="btn" data-decide="oui">Autoriser une fois</button>';
  return `<section class="demande" aria-label="${GENRES[d.genre]}"><div class="tete"><b>${GENRES[d.genre]}</b><span>${esc(tete)}</span></div>${corps}` +
    (d.repondable && !question ? `<textarea rows="1" maxlength="4000" id="d-mot" placeholder="Un mot pour l'agent" aria-label="Un mot pour l'agent, facultatif">${esc(x.mot)}</textarea>` : '') +
    `<div class="actions">${suite}</div></section>`;
}

export function renderDemande(b) { // refaite seulement si la demande change : ni le clavier, ni la lecture n'y perdent leur place
  const box = $('#c-demande'), liste = (F && F.conv && F.conv.attentes) || [], d = liste.find((x) => x.repondable) || liste[0] || null;
  if (!box) return;
  const vue = d ? JSON.stringify([b.nom, d.id, d.empreinte, d.repondable, liste.length, d.id ? '' : d.questions, urlOf(b)]) : '';
  if ((box.dataset.vue || '') === vue) return;
  if (!montree || !d || montree.id !== d.id) depuis = Date.now();
  montree = d;
  box.dataset.vue = vue;
  box.innerHTML = d ? demandeHtml(b, d, liste.length) : '';
  box.querySelectorAll('textarea').forEach(ajuster);
  $('#sheet-foot').scrollTop = 0;
  compter();
}

function ajuster(t) {
  t.style.height = 'auto';
  t.style.height = `${t.scrollHeight}px`;
}

const repondue = (q) => (q.libre ? !!q.autre.trim() : q.choix.length > 0);

function compter() { // « Répondre » attend une réponse à chaque question
  const btn = $('#c-demande [data-decide="choix"]');
  if (btn) btn.disabled = !prepare(montree).questions.every(repondue);
}

document.addEventListener('change', (e) => {
  const k = e.target.dataset && e.target.dataset.choixDe;
  if (k === undefined || !montree) return;
  const q = prepare(montree).questions[k], mis = [...document.querySelectorAll(`#c-demande [data-choix-de="${k}"]:checked`)].map((x) => x.value);
  q.choix = mis.filter((v) => v !== 'autre').map(Number);
  q.libre = mis.includes('autre');
  if (e.target.value === 'autre' && q.libre) $(`#c-demande [data-autre-de="${k}"]`).focus();
  compter();
});

document.addEventListener('input', (e) => {
  const t = e.target, k = t.dataset && t.dataset.autreDe;
  if (!montree || !(t.id === 'd-mot' || k !== undefined)) return;
  ajuster(t);
  if (t.id === 'd-mot') { prepare(montree).mot = t.value; return; }
  const q = prepare(montree).questions[k], case_ = $(`#c-demande [data-choix-de="${k}"][value="autre"]`);
  q.autre = t.value;
  if (case_.checked !== !!t.value.trim()) { case_.checked = !!t.value.trim(); case_.dispatchEvent(new Event('change', { bubbles: true })); }
  compter();
});

const DITS = { oui: 'Autorisé', non: 'Refusé', choix: 'Réponse envoyée' };

export async function decider(btn, quoi) {
  const b = F && branchByName(F.nom), d = montree, f = F;
  if (!b || !d || !d.repondable || Date.now() - depuis < 600) return; // apparue sous le doigt : elle n'est pas encore lue
  const x = prepare(d), corps = quoi === 'choix' ? { reponses: x.questions.map((q) => ({ choix: q.choix, autre: q.libre ? q.autre : '' })) } : { decision: quoi, mot: x.mot.trim() };
  const boutons = [...$('#c-demande').querySelectorAll('[data-decide]')].filter((y) => y !== btn);
  unfail();
  boutons.forEach((y) => { y.disabled = true; });
  const r = await busy(btn, btn.textContent, () => post('repondre', { tache: b.tache.nom, id: d.id, empreinte: d.empreinte, ...corps }).catch(() => null));
  boutons.forEach((y) => { y.disabled = false; });
  if (!r || !r.ok) fail(r ? cap(r.body.erreur || 'réponse pas prise') : "Service injoignable : vérifie dans l'app Claude");
  else {
    delete prepares[d.id];
    toast(DITS[quoi]);
    if (F === f && f.conv) f.conv.attentes = (f.conv.attentes || []).filter((y) => y.id !== d.id);
    if (r.body.mot_pas_parti) { // il revient dans la saisie
      drafts[b.nom] = [corps.mot, drafts[b.nom]].filter(Boolean).join('\n');
      fail(`Autorisé, mais ton mot n'est pas parti : ${r.body.mot_pas_parti}`);
    }
    if (F === f) renderComposer(b);
  }
  if (F === f) loadConv();
  schedule(5000);
}
