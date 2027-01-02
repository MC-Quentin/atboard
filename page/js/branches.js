// Ce qu'on sait d'une branche : sa tâche, sa conversation, ses points, si elle peut se fusionner.
import { L } from './arbre.js';
import { num } from './base.js';
import { AP, D } from './etat.js';
import { ICON } from './icones.js';
import { APERCU, BRANCHE, GRAVITE, TOUJOURS_PR } from './reglages.js';
import { agentAuSeuil, coupe } from './seuils.js';
import { short } from './textes.js';

// { nom: branche } que le projet ne montre pas : un brouillon de nouvelle tâche (`neuve`, brouillons.js), une tâche qui démarre
// (taches.js). Des branches comme les autres pour la fiche et la saisie.
export const provisoires = {};
export const discussions = () => (D && D.discussions && D.discussions.ouvertes) || []; // au propriétaire seul : une tâche sans branche (discussions.js)
export const suivies = () => [...D.branches, ...discussions()];
export const branchByName = (n) => suivies().find((b) => b.nom === n) || provisoires[n];
export const tacheNommee = (nom) => suivies().find((b) => b.tache && b.tache.nom === nom);
export const sessionLive = (b) => !!(b.tache && b.tache.session);
export const proprio = () => !!(D && D.moi && D.moi.proprietaire);
export const convOf = (b) => (b && b.tache && b.tache.conversation) || null;
export const attentesDe = (b) => (convOf(b) || {}).attentes || []; // ce que Claude Code attend de lui : questions à choix, autorisations (attente.js)

// Écrire à l'agent : une session arrêtée se rouvre ; une session vivante doit être de celles que la machine peut joindre.
export const canWrite = (b) => !!(proprio() && b && b.tache && (!sessionLive(b) || (convOf(b) && convOf(b).joignable)));

export function urlOf(b) { // la conversation dans l'app Claude
  const c = convOf(b);
  if (c && c.url) return c.url;
  if (L) for (const r of L.rows) if (r.owner === b.nom && r.c.c) return r.c.c;
  return null;
}

// Où en est l'agent, dit à UN endroit : l'étape et la pastille d'une carte, la fiche, le détail d'un compte.
// [couleur, en un mot, en entier, précision]
export function agentDe(b) {
  const c = convOf(b), t = b.tache, vif = sessionLive(b);
  if (!t) return ['off', 'Ailleurs', 'Agent ailleurs', 'Branche sans worktree sur cette machine'];
  const seuil = agentAuSeuil(b);
  if (seuil) return seuil;
  if (!vif && c && c.veille) return ['off', 'En veille', 'En veille', "Sa session est fermée et a rendu sa mémoire : un message la rouvre là où elle en était"];
  if (!vif && !(t.cree && Date.now() / 1000 - t.cree < 180)) return ['off', 'Arrêté', 'Agent arrêté'];
  if (!vif || !c) return ['now', 'Démarre', 'Agent qui démarre'];
  const d = attentesDe(b)[0], genre = d ? d.genre : c.detail;
  if (genre === 'autorisation') return ['wait', 'Autorisation', 'Attend ton autorisation', d && d.repondable ? '' : "À donner dans l'app Claude"];
  if (genre === 'question' || c.question) return ['wait', 'Question', 'Attend ta réponse'];
  if (c.detail === 'sous_agents') return ['now', 'Délègue', 'Attend ses sous-agents'];
  if (c.detail === 'arriere_plan') return ['now', 'Patiente', 'Attend une commande', 'Une commande tourne encore : il reprendra seul'];
  return c.etat === 'attend' ? ['ok', 'Disponible', 'Agent disponible'] : ['now', 'Travaille', 'Agent au travail'];
}
// Depuis quand dure la conversation en cours : une autre a pu prendre le relais de celle du lancement.
export const neeLe = (b) => (convOf(b) || {}).debut || (b.tache || {}).cree;
// Sa dernière activité : son dernier message, son lancement ou son dernier commit, le plus récent des trois. Sans commit à elle, `date` est
// celle de la branche principale : elle ne dit rien de la tâche. Au travail, c'est maintenant : deux agents qui travaillent ne s'échangent
// pas leur place à chaque relecture.
function activiteDe(b) {
  const c = convOf(b) || {}, t = b.tache || {};
  if (sessionLive(b) && c.etat === 'travaille') return Infinity;
  return Math.max(num(c.dernier), num(t.cree), num(b.avance) ? num(b.date) : 0) || num(b.date);
}
export const creeeLe = (b) => num((b.tache || {}).cree) || num(b.date);
export const parActivite = (a, b) => activiteDe(b) - activiteDe(a) || creeeLe(b) - creeeLe(a); // deux au travail : NaN, la création départage
// Son tour n'est pas fini : il travaille, reprendra seul, ou reste au milieu, à attendre une autorisation, un choix, ou la suite de sa dépense.
export const auTravail = (b) => { const c = convOf(b); return coupe(b) || !!(sessionLive(b) && c && (c.etat === 'travaille' || c.detail)); };

// Sa session peut se fermer d'un geste (veille.js) : ouverte, et de celles que la machine peut joindre.
export const endormable = (b) => !!(sessionLive(b) && canWrite(b));

// Il attend le propriétaire : une question, à choix ou en clair, une autorisation, ou la suite d'une tâche arrêtée par son seuil.
export const attendMoi = (b) => agentDe(b)[0] === 'wait';

// Les deux règles d'une PR, faites par le service : Discord et traitements.json disent les mêmes. Elle peut se fusionner
// (atboard/pr/regles.py) ; elle n'attend plus que le propriétaire, son agent ayant fini et tout poussé (atboard/pr/decider.py).
export const ailleurs = (p) => !!(p && p.tests && p.tests.lieu !== 'github'); // ses tests passent hors de GitHub (lieux.js)
export const mergeable = (b) => !!(proprio() && b.pr && b.pr.fusionnable);
export const decidable = (b) => !!(proprio() && b.a_decider);
// Un brouillon dont l'agent a fini : il s'essaie, puis se valide (valider.js), et sa CI part. La règle est au même endroit.
export const essayable = (b) => !!(proprio() && b.a_essayer);
// L'aperçu se conseille quand la PR change ce qui se voit et que CETTE version n'a pas été ouverte (`exige.rendu` : atboard/pr/regles.py).
// Un conseil : « Voir » passe devant, « Valider » ou « Fusionner » reste à côté.
export const CONSEIL = "Changements visibles : regarde l'aperçu";
export const apercuConseille = (b) => !!(APERCU && b.pr && (b.pr.exige || {}).rendu && !b.pr.apercu_ouvert && b.avance && !b.perimee);
// Le geste que son parcours attend du propriétaire (atboard/taches/parcours.py) : « À toi », sur sa carte.
export const gesteDe = (b) => (proprio() && b.parcours && b.parcours.geste) || '';
// Ce qui passe devant et se compte « t'attend » : tout ce qui dit « À toi ».
export const aLui = (b) => proprio() && (attendMoi(b) || essayable(b) || decidable(b) || posable(b) || !!gesteDe(b));
// Les points bloquants d'une relecture de CETTE version, ou de ses corrections sur cette version : fusionner quand même se dit, et ils restent dans les points ouverts.
export const bloquants = (b) => { const r = b.pr && b.pr.relecture; return r ? num(r.a_jour ? r.bloquantes : r.bloquantes_ici) : 0; };

// Sans PR à elle : ce que sa tâche a rendu se pose sur main d'un geste (finir.js), ou n'a rien à livrer.
const seule = (b) => !!(proprio() && D.github && b.tache && b.type === 'active' && !b.pr && !b.neuve && !auTravail(b));
export const posable = (b) => !TOUJOURS_PR && seule(b) && !b.tache.rejointe && num(b.avance) > 0 && !!b.tete;
const inacheve = (b) => !!(b.parcours && b.parcours.genre && b.parcours.genre !== 'question'); // rien de commité, mais des fichiers changés (etapes.js)
// Tout son travail est dans la branche principale (atboard/taches/finies.py) : { par, pourquoi : ce qui la retient, quoi : comment la libérer, geste }.
export const rangee = (b) => (proprio() && b.tache && b.tache.finie) || null;
export const terminable = (b) => (rangee(b) || {}).geste === 'terminer' || seule(b) && !num(b.avance) && !!convOf(b) && !attendMoi(b) && !inacheve(b);
// Finie, et encore là : elle a rendu sa réponse sans rien à livrer, tout son travail est dans la branche principale, ou sa livraison est faite. Elle
// quitte « En cours » (cartes.js) ; un message l'y ramène. Une livraison échouée ou revenue en arrière demande encore qu'on la regarde.
export const finie = (b) => {
  const l = (b.tache && b.tache.livraison) || {};
  if (l.etat) return !!(proprio() && ['reussie', 'abandonnee'].includes(l.etat) && !auTravail(b) && !attendMoi(b) && !decidable(b) && !essayable(b));
  return !!(rangee(b) || b.type === 'active' && terminable(b));
};
// Ce qu'il reste d'une livraison faite, en quelques mots : ses notes, que la branche principale n'a pas, ou ce que le registre dit la retenir. Vide : rien.
export const resteLivre = (b) => {
  const l = (b.tache && b.tache.livraison) || {}, quoi = l.etat && b.type === 'active' && finie(b) ? (posable(b) ? 'notes à poser' : (l.reste || {}).pourquoi) : '';
  return quoi ? `${l.etat === 'reussie' ? 'Livrée' : 'Livraison abandonnée'}, ${quoi}` : '';
};
export const contributeurs = (p) => D.branches.filter((x) => p && x.tache && x.tache.rejointe === p.numero); // les autres conversations qui travaillent à cette PR

// Ce que l'agent a déclaré du rendu : « Se voit : non », et pourquoi ; ou pourquoi sa déclaration ne compte pas.
export function voitDe(p) {
  const x = (APERCU && p && p.etat === 'OPEN' && p.exige) || {}; // sans aperçu, rien ne demande à être vu
  return x.invisible ? { compte: true, texte: `Non, ${x.invisible}` } : x.ecartee ? { compte: false, texte: `«\u00a0Non\u00a0» écarté : ${x.ecartee}` } : null;
}

// Ce qui a été relevé sur une PR ouverte : contrôles en échec, conflit, remarques de la relecture. `fait` : corrigé. `encours` :
// l'agent y travaille. La CI et le conflit sont à lui dès qu'il travaille (sa règle) ; une remarque, quand elle lui est confiée.
export function pointsOf(b) {
  const p = b && b.pr, out = [];
  if (!p || p.etat !== 'OPEN') return out;
  const travaille = auTravail(b);
  for (const c of p.echecs || []) out.push({ id: 'ci:' + c.nom, g: 'bloquant', titre: `${c.dit ? 'En échec' : 'CI en échec'} : ${c.nom}`, texte: c.dit, url: c.url, encours: travaille });
  for (const c of p.echecs_passes || []) out.push({ id: 'ci:' + c.nom, g: 'bloquant', titre: `CI en échec : ${c.nom}`, fait: c.corrige, encours: !c.corrige });
  if (p.conflit) out.push({ id: 'conflit', g: 'bloquant', titre: `La branche est en conflit avec ${BRANCHE}`, ou: (p.conflits || []).join(', '), encours: travaille });
  const r = p.relecture;
  ((r && r.remarques) || []).forEach((m, k) => out.push({ id: String(m.id || 'r' + k), g: GRAVITE[m.gravite] ? m.gravite : 'mineur', ref: m.id, titre: m.titre || m.texte || '', ou: m.ou || '', texte: m.texte || '', vieux: !r.a_jour, fait: !!m.corrige, encours: !!m.en_cours && travaille }));
  return out;
}
export const openOf = (b) => pointsOf(b).filter((x) => !x.fait); // ceux que l'agent n'a pas encore marqués corrigés
export const aFaire = (b) => openOf(b).filter((x) => !x.encours); // ceux que personne n'a en main
export const blockingOf = (pts) => pts.filter((x) => x.g === 'bloquant');

// L'aperçu : un module du projet en sert plusieurs à la fois (AP.apercus), ou un seul (AP lui-même). Tout le reste de la page passe ici.
export const plusieurs = () => !!(APERCU && AP && AP.apercus);
export const apercus = () => (!APERCU || !AP ? [] : AP.apercus || [AP]);
export const apercuDe = (sha) => apercus().find((x) => x.sha && x.sha.startsWith(sha));
export const isPreviewed = (sha) => (apercuDe(sha) || {}).etat === 'pret';
export const enPreparation = () => apercus().some((x) => x.etat === 'preparation');
// Avant le clic : « pret », « preparation », « construit » (d'avance, pas encore servi) ou « absent ».
export function etatApercu(sha) {
  const { etat } = apercuDe(sha) || {};
  return etat === 'pret' || etat === 'preparation' ? etat : ((AP && AP.construits) || []).some((x) => x.startsWith(sha)) ? 'construit' : 'absent';
}

export function labelOf(sha) {
  const b = D.branches.find((x) => x.tete === sha && x.type !== 'dans_main');
  if (b) return (b.pr ? `#${num(b.pr.numero)} · ` : '') + short(b.nom);
  return sha.slice(0, 7);
}

// Cache encore chaud : reprendre maintenant relit la conversation à un dixième du prix.
export function warmChip(b) {
  const c = convOf(b), left = c && c.etat !== 'travaille' && c.chaud_jusqua ? c.chaud_jusqua - Date.now() / 1000 : 0;
  return left > 0 ? `<span class="chip chaud" data-chaud="${num(c.chaud_jusqua)}" title="Cache de la conversation encore chaud">${ICON.flame}<span>${Math.ceil(left / 60)} min</span></span>` : '';
}

setInterval(() => document.querySelectorAll('[data-chaud]').forEach((el) => {
  const left = el.dataset.chaud - Date.now() / 1000;
  if (left <= 0) el.remove();
  else el.lastElementChild.textContent = `${Math.ceil(left / 60)} min`;
}), 10000);
