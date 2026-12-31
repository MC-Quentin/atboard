// Discuter : une conversation avec un agent sans branche ni worktree, en lecture seule. Ce qui l'ouvre, dans la saisie d'une nouvelle tâche ; ce
// que la page en dit ; « Transformer en tâche », qui remplit une saisie et n'envoie rien ; l'archive. Pour le reste, la fiche, la conversation et
// la saisie d'une tâche lui vont telles quelles : elle a la forme d'une branche qui n'aurait que sa tâche (versions/chantiers.py).
import { $, busy, esc, fail, toast } from './base.js';
import { agentDe, branchByName, discussions, endormable, urlOf } from './branches.js';
import { D } from './etat.js';
import { closeSheet, F, openSheet, renderFiche } from './fiche.js';
import { ICON } from './icones.js';
import { compteDe, reglageDe } from './modele.js';
import { aller } from './parcours.js';
import { api, post, schedule } from './reseau.js';
import { departDe } from './taches.js';
import { cap, rel, titleOf } from './textes.js';
import { consoHtml } from './conso.js';
import { seuilFiche } from './seuils.js';
import { veilleButton } from './veille.js';
import { fiches, noter, ouvrirNeuf } from './brouillons.js';
import { render } from './cartes.js';
import { chantierDe, choixNeuf, nommerNeuf } from './chantiers.js';
import { contexteHtml, finieLue, montrerContexte } from './contexte.js';
import { sansDepart } from './reponses.js';
import { drafts } from './saisie.js';

// ── La lecture seule, telle que l'outil la tient pour ce compte (atboard/moteurs/lecture.py) ─────

const lecture = (compte) => ((D && D.discussions && D.discussions.lecture) || {})[compte] || { tenue: '', dit: '' };
export const refusDe = (compte) => { const x = lecture(compte); return x.tenue ? '' : `${x.dit || 'Lecture seule pas garantie'}. Choisis un autre compte pour discuter.`; };
function lectureHtml(compte) { // ce qui est promis, et ce que ça vaut : jamais supposé
  const { tenue, dit } = lecture(compte), refus = refusDe(compte);
  if (refus) return `<p class="lecture ko" role="alert">${esc(refus)}</p>`;
  return `<p class="lecture${tenue === 'essayee' ? '' : ' wait'}">Lecture seule : ${esc(dit)}${tenue === 'essayee' ? '' : ", d'après sa documentation ; Atboard ne l'a pas encore vérifié"}.</p>`;
}

// ── Dans la saisie ─────────────────────────────────────────────────────────────────────────────

const GENRES = { objectif: 'Objectif', decision: 'Décision', contrainte: 'Contrainte', probleme: 'Problème', reste: 'À vérifier', ref: 'Référence' };

export const neufHtml = (nom) => `<button data-discussion="basculer" aria-pressed="${!!fiches[nom].discuter}">Discuter</button>${choixNeuf(nom)}`; // en tête des départs rapides (reponses.js)

export function enPlusHtml(b) { // au-dessus d'elles : ce qui partira avec la consigne, et ce que l'agent ne pourra pas faire
  if (b.discussion) return departDe(b) ? '' : lectureHtml(reglageDe(b).compte || compteDe(b));
  const f = b.neuve && fiches[b.nom];
  if (!f) return '';
  return (f.points.length ? `<div class="cites" aria-label="Sa fiche">${f.points.map((p, k) => `<div><span><b>${esc(GENRES[p.genre] || p.genre)}</b> ${esc(p.texte)}</span><button data-discussion="sans-point" data-k="${k}" aria-label="Retirer">×</button></div>`).join('')}</div>` : '') +
    nommerNeuf(b.nom) + (f.discuter ? lectureHtml(b.tache.compte) : '');
}

function basculer() { // discuter ou lancer une tâche : les mêmes mots, rien n'est parti
  const { nom } = F, f = fiches[nom];
  f.discuter = !f.discuter;
  if (f.discuter) drafts[nom] = sansDepart(drafts[nom]); // « Plan d'abord », « Avec une PR » : pour une tâche
  noter(nom);
  renderFiche(true);
}

// ── Dans la page ───────────────────────────────────────────────────────────────────────────────

export const discussionsHtml = () => {
  const ici = discussions();
  return ici.length ? `<h2>Discussions <small>${ici.length}</small></h2><div class="card finies-ici">${ici.map((b) => `<div class="finie-ici"><button class="grow" data-onglet="conversation" data-nom="${esc(b.nom)}"><b>${esc(titleOf(b))}</b>
    <small>${esc([agentDe(b)[2], b.date && rel(b.date)].filter(Boolean).join(' · '))}</small></button><button class="btn sec sm" data-discussion="archiver" data-nom="${esc(b.nom)}">Archiver</button></div>`).join('')}</div>` : '';
};

export function detailsDiscussion(b) { // ses « Détails » : ni commit, ni PR, ni aperçu
  const url = urlOf(b);
  $('#sheet-body').innerHTML = `<div class="actions"><button class="btn" data-discussion="transformer" data-nom="${esc(b.nom)}">Transformer en tâche</button><button class="btn sec" data-discussion="archiver" data-nom="${esc(b.nom)}">Archiver</button>
    ${url ? `<a class="btn sec" href="${esc(url)}" target="_blank" rel="noopener">${ICON.chat}App Claude ${ICON.ext}</a>` : ''}${endormable(b) && !departDe(b) ? veilleButton(b) : ''}</div>
    ${lectureHtml(compteDe(b))}${consoHtml(b.tache.jetons)}${seuilFiche(b)}${contexteHtml(b)}`;
  $('#sheet-foot').innerHTML = '';
  montrerContexte();
}

const archiver = (nom) => aller(() => demander(nom));

function demander(nom) {
  const b = branchByName(nom);
  if (!b) return;
  openSheet(`<div class="kicker">Discussion</div><h3 id="sheet-title">Archiver cette discussion</h3>`, `<div class="msg" style="margin-top:6px">${esc(titleOf(b))}</div>
    <div class="msg">Elle quitte la page. Ses échanges et sa fiche se relisent ensuite dans « Tâches finies », où un message la rouvre, et d'où elle peut encore devenir une tâche. Ses fichiers joints restent avec elle.</div>
    <div class="actions"><button class="btn" data-discussion="archiver-oui" data-nom="${esc(nom)}">Archiver</button><button class="btn sec" data-onglet="conversation" data-nom="${esc(nom)}">${ICON.chat}Relire</button></div>`);
}

async function archiverOui(btn) {
  const b = branchByName(btn.dataset.nom);
  if (!b) return;
  const r = await busy(btn, 'En cours', () => post('terminer', { tache: b.tache.nom }).catch(() => null));
  if (!r || !r.ok) return fail(`Pas archivée : ${(r && r.body.erreur) || 'service injoignable'}`);
  if (D.discussions) D.discussions.ouvertes = D.discussions.ouvertes.filter((x) => x !== b);
  closeSheet();
  render();
  toast('Archivée');
  schedule(1500);
}

// ── Transformer en tâche ───────────────────────────────────────────────────────────────────────

const MOTS = 11000, REPONSE = 8000; // caractères : une consigne en a 12 000 au plus, et il y ajoutera les siens
const coupe = (t, n) => (t.length > n ? `${t.slice(0, n).trimEnd()}\n[…]` : t);

function consigneDe(messages, titre) { // toute la discussion : ses demandes à lui, les dernières d'abord si tout ne tient pas, puis où l'on en est
  const siens = messages.filter((m) => m.texte && (m.qui === 'moi' || m.qui === 'consigne')), dernier = messages.filter((m) => m.texte && m.qui === 'agent').pop();
  const fin = dernier ? `\n\nOù on en est arrivés :\n${coupe(dernier.texte, REPONSE)}` : '', dits = [];
  let reste = MOTS - fin.length - 200;
  for (const m of siens.reverse()) {
    const dit = `- ${coupe(m.texte, 2000).replace(/\n/g, '\n  ')}`;
    if (dit.length > reste) { dits.unshift('- […]'); break; }
    reste -= dit.length + 1;
    dits.unshift(dit);
  }
  return `Suite de la discussion « ${titre} ».${dits.length ? `\n\nCe que j'y ai demandé :\n${dits.join('\n')}` : ''}${fin}`;
}

async function transformer(btn, id) { // un message, tel quel ; ou toute la discussion. La saisie s'ouvre remplie : rien ne part
  const b = F && F.tache ? branchByName(F.nom) : branchByName(btn.dataset.nom), lue = b ? null : finieLue(), nom = b ? b.tache.nom : lue && lue.nom;
  if (!nom) return;
  const titre = b ? titleOf(b) : cap(lue.titre || nom);
  let messages = b ? F && F.nom === b.nom && F.conv && F.conv.messages : lue.messages;
  const [conv, fiche] = await busy(btn, '', () => Promise.all([messages && messages.length ? null : api('conversation/' + encodeURIComponent(nom)).catch(() => null), api('contexte/fiche/' + encodeURIComponent(nom)).catch(() => null)]));
  if (conv) messages = conv.ok ? conv.body.messages : null;
  const un = id && (messages || []).find((m) => m.id === id);
  if (!messages || !messages.length || id && !un) return fail('Discussion pas lue : réessaie');
  const points = !fiche || !fiche.ok ? [] : fiche.body.points.filter((p) => !p.regle && GENRES[p.genre]).map(({ genre, texte }) => ({ genre, texte }));
  const c = chantierDe(nom);
  closeSheet();
  ouvrirNeuf(un ? coupe(un.texte, MOTS) : consigneDe(messages, titre), { points: [...points.slice(0, 40), { genre: 'ref', texte: `Vient de la discussion « ${titre} »`.slice(0, 400) }], chantier: c ? c.nom : '' });
  if (F && fiches[F.nom]) noter(F.nom);
  const joints = messages.some((m) => (m.fichiers || []).length || (m.images || []).length);
  toast(`Relis avant d'envoyer : rien n'est parti${!fiche || !fiche.ok ? '. Sa fiche n\'a pas pu être lue' : joints ? '. Ses fichiers joints ne suivent pas' : ''}`);
}

export const versTache = (m) => (m.texte && m.qui !== 'note' ? `<button class="vers-tache" data-discussion="message" data-id="${esc(m.id)}">Transformer en tâche</button>` : ''); // sous chaque message

const GESTES = {
  basculer, archiver: (el) => archiver(el.dataset.nom), 'archiver-oui': archiverOui, transformer: (el) => transformer(el, ''), message: (el) => transformer(el, el.dataset.id),
  'sans-point': (el) => { fiches[F.nom].points.splice(+el.dataset.k, 1); noter(F.nom); renderFiche(true); }
};
export const gererDiscussion = (el) => GESTES[el.dataset.discussion](el);
