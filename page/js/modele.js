// Le modèle et la réflexion : ce que dit la dernière réponse de l'agent ; un choix les change au message suivant.
import { esc, num } from './base.js';
import { convOf } from './branches.js';
import { D } from './etat.js';
import { F } from './fiche.js';
import { ICON } from './icones.js';
import { COMPTE_DEFAUT, DEFAUTS, EFFORTS, MODELES, NOMS, PRETS, SIGLES } from './reglages.js';
import { cap, jetons } from './textes.js';

const famille = (id) => (/^claude-/.test(id || '') ? (/^claude-([a-z]+)/.exec(id) || [])[1] || '' : id || ''); // les autres n'ont pas d'alias : l'identifiant entier
const mots = (id) => id.split('-').map(cap).join(' ');
export const nomModele = (id) => String(id || '').replace(/^(?:gemini|mistral|devstral|codestral|magistral)-.+$/, mots).replace(/^gpt-([\d.]+)-?(.*)$/, (_, v, f) => `GPT-${v} ${cap(f)}`.trim()).replace(/^claude-([a-z]+)-(\d+)(?:-(\d{1,2}))?(?:-\d{8})?$/, (_, f, a, n) => `${cap(f)} ${a}${n ? '.' + n : ''}`);
export const reelTexte = (c) => (c && c.modele ? [nomModele(c.modele), EFFORTS[c.effort]].filter(Boolean).join(' · ') : '');
export const modelChip = (b) => (reelTexte(convOf(b)) ? `<span class="chip">${esc(reelTexte(convOf(b)))}</span>` : '');
export const compteDe = (b) => (convOf(b) || {}).compte || b.tache.compte || COMPTE_DEFAUT;
export const court = (m) => (m ? cap(nomModele(m)) : 'Modèle par défaut'); // ce qui se demande ; vide : celui que le programme prend de lui-même
export const modelesDe = (compte) => (D.modeles && D.modeles[compte]) || MODELES[compte] || [];
export const choix = {}; // { branche: { modele, effort, compte } } demandés, tant qu'une réponse ne les montre pas ; compte : un autre prendra la suite

// { branche: { modele, effort, t } } : le réglage que le service a confirmé avoir posé dans la session, à l'heure `t` (la
// sienne). Tant qu'aucune réponse ne le montre, c'est LUI que la session a, pas ce que dit la dernière réponse : revenir à
// l'ancien modèle se compare à lui, sinon le retour serait pris pour « rien à changer » et le message partirait avec le posé.
const poses = {};
export const doutes = new Set(); // un envoi avec réglage a échoué : la session l'a peut-être pris, le prochain le redit en entier
export const dite = (b) => (F && F.nom === b.nom && F.conv && F.conv.modele ? F.conv : convOf(b)) || {}; // la fiche ouverte est plus fraîche
export const montre = (b) => { const c = dite(b); return c.modele ? { modele: famille(c.modele), effort: c.effort } : DEFAUTS[compteDe(b)] || DEFAUTS[COMPTE_DEFAUT] || {}; }; // ce que dit la dernière réponse ; un compte sorti des réglages : celui par défaut

function poseDe(b) { // le réglage posé, s'il tient encore
  const p = poses[b.nom];
  if (!p) return null;
  const c = dite(b), m = montre(b), r = num(c.reponse);
  const oublier = () => { delete poses[b.nom]; return null; };
  if (c.modele && (!p.modele || m.modele === p.modele) && (!p.effort || m.effort === p.effort)) return oublier(); // une réponse le montre : plus rien à retenir
  if (r > p.t) { // une réponse d'après, qui ne le montre pas
    if (p.vue && r > p.vue) return oublier(); // une deuxième : la session a été réglée ailleurs depuis, elle fait foi
    p.vue = r; // la première pouvait être en route quand le réglage a été posé
  }
  return p;
}

export function reglageDe(b) { // { modele, effort, compte, neuf, demande } : ce avec quoi partira le prochain message
  const c = dite(b), p = poseDe(b), session = p || montre(b), connu = !!(c.modele || p) && !doutes.has(b.nom), x = choix[b.nom];
  if (x && x.compte) return { ...x, neuf: true, demande: { compte: x.compte, ...(x.modele ? { modele: x.modele } : {}), ...(x.effort ? { effort: x.effort } : {}) } };
  if (x && connu && x.modele === session.modele && x.effort === session.effort) delete choix[b.nom]; // c'est déjà le réglage de la session
  const pris = choix[b.nom] || session;
  return { modele: pris.modele, effort: pris.effort, neuf: !!(choix[b.nom] || p), // mis en avant tant qu'aucune réponse ne le montre
    demande: choix[b.nom] ? { ...(pris.modele !== session.modele || !connu ? { modele: pris.modele } : {}), ...(pris.effort ? { effort: pris.effort } : {}) } : {} };
}
export const aRegler = (x) => Object.keys(x.demande).length > 0;

export function poser(b, x, r) { // le service a confirmé ce réglage : inutile de le redemander, et c'est à lui que le prochain choix se compare
  if (!aRegler(x)) return;
  poses[b.nom] = { modele: x.modele, effort: x.effort, t: num(r.body.t) || Date.now() / 1000 };
  // Un autre compte a pris la suite : ce que disait la conversation de l'ancien ne vaut plus.
  if (x.compte) for (const c of [convOf(b), F && F.nom === b.nom && F.conv]) if (c) Object.assign(c, { compte: x.compte, modele: '', effort: '', contexte: 0, chaud_jusqua: 0 });
  doutes.delete(b.nom);
  delete choix[b.nom];
}

// Un autre modèle relit toute la conversation ; une autre réflexion garde le cache. Déjà froid : rien à perdre.
export function coutDe(b) {
  const c = dite(b), x = reglageDe(b);
  if (x.compte) return `<div class="cout wait">Nouvelle conversation avec ${esc(NOMS[x.compte])}${b.neuve ? '' : ' <button data-contexte="transmis">Voir ce qu\'il saura</button>'}</div>`;
  if (!x.neuf || !c.modele || !c.chaud_jusqua || c.chaud_jusqua < Date.now() / 1000) return '';
  return x.modele === famille(c.modele) ? '<div class="cout">Cache gardé</div>'
    : `<div class="cout wait">Cache perdu${num(c.contexte) ? ` · ${jetons(c.contexte)} jetons à relire` : ''}</div>`;
}

// Les listes : celle du système s'ouvre sur ce qui est écrit. Cache encore chaud : elle dit quels modèles le perdraient. `libre` :
// ce compte sait aussi choisir seul (tous, sauf ceux de Claude, et ceux dont le modèle par défaut est réglé).
export function optionsModele(offre, x, c, chaud, libre) {
  const ici = c.modele ? famille(c.modele) : '';
  const un = (m) => `<option value="${esc(m)}"${m === x.modele ? ' selected' : ''}>${esc(m === ici ? nomModele(c.modele) : court(m))}</option>`, seul = libre && (!ici || !x.modele);
  if (!chaud || !offre.includes(ici)) return (seul ? `<option value="defaut"${x.modele ? '' : ' selected'}>${court('')}</option>` : '') +
    (offre.includes(x.modele) || !x.modele && seul ? '' : `<option value="" selected disabled hidden>${esc(court(x.modele))}</option>`) + offre.map(un).join('');
  return un(ici) + `<optgroup label="${esc(`Cache perdu${num(c.contexte) ? ` · ${jetons(c.contexte)} à relire` : ''}`)}">${offre.filter((m) => m !== ici).map(un).join('')}</optgroup>`;
}

export const optionsEffort = (x) => (EFFORTS[x.effort] ? '' : '<option value="" selected disabled hidden>Réflexion</option>') +
  Object.entries(EFFORTS).map(([k, n]) => `<option value="${k}"${k === x.effort ? ' selected' : ''}>${n}</option>`).join('');

// À qui confier la suite : le compte de la conversation, ou un autre dont le programme est là. Le brouillon d'une tâche a ses onglets.
export const optionsCompte = (choisi, ici, offerts = PRETS) => [...new Set([ici, ...offerts])].filter((c) => NOMS[c]).map((c) =>
  `<option value="${esc(c)}"${c === choisi ? ' selected' : ''}>${esc(`${SIGLES[c]} · ${NOMS[c]}`)}</option>`).join('');

const DITS = { modele: 'Modèle', effort: 'Réflexion', compte: 'Compte' };
export const choisiHtml = (id, cle, nom, court, options, neuf) => `<label class="choisi${neuf ? ' neuf' : ''}"><span class="long">${esc(nom)}</span>${court && court !== nom ? `<span class="court">${esc(court)}</span>` : ''}${ICON.bas}` +
  `<select id="${id}" data-choix="${cle}" aria-label="${DITS[cle]}">${options}</select></label>`;

// La place prise dans le contexte : ce que relit la dernière réponse, sur la taille où Claude Code résume de lui-même.
export function anneau(c) {
  const n = num(c.contexte), f = num(c.fenetre);
  if (!n || !f) return null;
  const p = Math.min(1, n / f), r = 9, tour = 2 * Math.PI * r;
  return { p, dit: `Contexte : ${Math.round(p * 100)} %`, detail: `Contexte · ${jetons(n)} sur ${jetons(f)}`,
    html: `<svg viewBox="0 0 24 24" aria-hidden="true"><circle class="fond" cx="12" cy="12" r="${r}"/><circle class="plein" cx="12" cy="12" r="${r}" stroke-dasharray="${(p * tour).toFixed(1)} ${tour.toFixed(1)}"/></svg>` };
}
