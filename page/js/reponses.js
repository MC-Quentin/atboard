// Les réponses rapides, et les messages qu'elles écrivent.
import { esc, num } from './base.js';
import { aFaire, attentesDe, blockingOf, branchByName, canWrite, convOf, sessionLive } from './branches.js';
import { fiches, noter } from './brouillons.js';
import { confier } from './points.js';
import { D } from './etat.js';
import { F, openBranch } from './fiche.js';
import { cotes, drafts, ecrireDans } from './saisie.js';
import { BRANCHE, COMMANDE, TOUJOURS_PR, VALIDATION } from './reglages.js';
import { departDe } from './taches.js';
import { plural } from './textes.js';
import { neufHtml } from './discussions.js'; // en dernier : les modules s'importent en rond

// Pour l'agent : le nom du point, où, quoi, et la référence dont `atboard corrige` a besoin.
export const pointLine = (x) => `${x.titre} (${x.g})${x.ou ? ` — ${x.ou}` : ''}${x.texte && x.texte !== x.titre ? ` : ${x.texte}` : ''}${x.url ? ` — ${x.url}` : ''}${x.ref ? ` [réf. ${x.ref}]` : ''}`;

// Une relecture se corrige avant la CI : la PR reste en brouillon, ou y revient. Une CI en échec, un conflit : sur la PR prête.
function suiteDe(b, pts) {
  const p = b.pr, n = num(p.numero), reste = "elle reste en brouillon, je l'essaie et je la valide avant sa CI";
  if (VALIDATION && p.brouillon) return `Pousse, sans passer la PR en prête (${reste})`;
  if (p.validee && pts.some((x) => x.ref)) return `J'avais validé cette PR : remets-la en brouillon (gh pr ready ${n} --undo) AVANT de pousser (${reste})`;
  return `Pousse, attends la CI (${COMMANDE} pr-attendre)`;
}

export function fixMessage(b, pts) {
  const r = b.pr.relecture || {}, old = pts.some((x) => x.vieux);
  return `Corrige ${pts.length > 1 ? `ces ${pts.length} points` : 'ce point'} de la PR #${num(b.pr.numero)}, UNE fois :\n\n${pts.map((x) => '- ' + pointLine(x)).join('\n')}\n\n` +
    (old ? `Ils ont été relevés sur une version précédente${r.sha ? ` (${r.sha.slice(0, 8)})` : ''} : vérifie d'abord lesquels sont déjà corrigés. ` : '') +
    (pts.some((x) => x.id === 'conflit') ? `Pour le conflit : fusionne origin/${BRANCHE} dans ta branche (pas de rebase) et règle-le sans rien perdre de ce que ${BRANCHE} apporte. ` : '') +
    (pts.some((x) => x.ref) ? `Marque chaque point réglé, ou qui l'était déjà : ${COMMANDE} corrige ${num(b.pr.numero)} <réf>… ` : '') +
    `${suiteDe(b, pts)}, puis résume-moi ce qui reste, en nommant les points par leur titre (jamais par leur référence). Ne demande pas de nouvelle relecture.`;
}
export const quoteMessage = (pts, text) => (pts.length ? pts.map((x) => '> ' + pointLine(x)).join('\n') + '\n\n' : '') + text;

// Réponses rapides : ce que l'état de CETTE tâche appelle, la plus utile d'abord. `fix` joint les points relevés.
// Chacune dit à l'agent ce qui est attendu et comment répondre ; elle se relit dans la saisie avant de partir.
const BILAN = "Termine par trois choses, en clair : ce que tu as changé, ce que je dois regarder (où, quels gestes) et ce que tu n'as pas pu vérifier.";
const RESTE = "Laisse la PR en brouillon et arrête-toi : je l'essaie, je la valide, et sa CI passera à ce moment-là.";

const DISCUTER = [ // en lecture seule, rien n'est à corriger ni à pousser : on tire l'idée au clair
  { label: 'Écris la consigne', text: "Écris la consigne complète de la tâche à lancer : le but, ce qui est décidé, ce qu'il ne faut pas toucher, où regarder, comment vérifier. La consigne seule, sans rien autour." },
  { label: 'Résume', text: "Résume où on en est : ce qui est décidé, ce qui reste ouvert, ce que tu me conseilles. Dix lignes au plus." },
  { label: 'Contredis-moi', text: "Cherche ce qui cloche dans cette idée : ce qu'elle casserait, ce qu'elle oublie, une façon plus simple. Vérifie dans le code avant de l'avancer." }
];

function repliesFor(b) {
  const p = b.pr, c = convOf(b) || {}, out = [], live = c.etat === 'travaille', open = p && p.etat === 'OPEN';
  if (b.discussion) return live ? [] : DISCUTER;
  const pts = aFaire(b), ko = blockingOf(pts), add = (label, text, fix) => out.push({ label, text, fix });
  if (c.question) {
    add('Oui, vas-y', 'Oui, vas-y.');
    add('Non', "Non, ne le fais pas. Propose-moi autre chose en deux phrases, sans rien modifier.");
    add('Choisis pour moi', "Prends l'option que tu recommandes et continue. Dis-moi en une ligne laquelle, et pourquoi.");
    add('Explique-moi', "Avant que je décide : explique-moi simplement ce que ça change pour moi, ce que ça risque et ce que tu me conseilles. Cinq lignes au plus, sans rien modifier.");
  }
  if (open && ko.length) add(ko.length > 1 ? `Corriger les ${ko.length} bloquants` : `Corriger ${ko[0].id.startsWith('ci:') ? (ko[0].texte ? 'les tests' : 'la CI') : ko[0].id === 'conflit' ? 'le conflit' : 'le bloquant'}`, '', ko);
  else if (open && pts.length) add(`Corriger ${plural(pts.length, 'point')}`, '', pts);
  if (b.avance && !p && !b.tache.rejointe && D.github) add('Ouvrir la PR', `Pousse ta branche et ouvre la PR en brouillon. Si le travail est fini, vérifie-le${VALIDATION ? `. ${RESTE}` : ', passe-la en prête et attends la CI.'} ${BILAN}`);
  if (open && p.brouillon && !b.a_essayer) add('Terminer', `Finis la tâche : termine ce qui reste, vérifie-le (les vérifications du projet, les tests des fichiers touchés), reprends ${BRANCHE} si ta branche a du retard, pousse${VALIDATION ? `. ${RESTE}` : `, passe la PR en prête et attends la CI (${COMMANDE} pr-attendre), que tu corriges si elle échoue.`} ${BILAN}`);
  if (b.non_poussee && !live) add('Pousser', "Pousse tes commits, puis dis-moi en deux phrases ce qu'ils changent.");
  if (open && !p.conflit && num(b.retard) >= 20) add(`Reprendre ${BRANCHE}`, `Ta branche a du retard sur ${BRANCHE} : fusionne origin/${BRANCHE} dedans (pas de rebase), règle les conflits, relance les vérifications des fichiers touchés et pousse. Dis-moi ensuite ce que ${BRANCHE} change pour ta tâche, s'il y a quelque chose.`);
  if (open && (b.a_essayer || !p.brouillon && p.ci === 'ok') && !pts.length) {
    add('Que regarder ?', `Avant que je ${b.a_essayer ? 'valide' : 'fusionne'} : dis-moi quoi regarder, où (l'adresse ou l'écran) et avec quels gestes, puis ce que tu n'as pas pu vérifier. Dix lignes au plus.`);
    if (!p.validee) add('Relis-toi', `Relis ton diff contre ${BRANCHE} comme un relecteur exigeant : bugs, cas limites, règles du dépôt. Sans sous-agent. Corrige ce qui est sûr, pousse, ${b.a_essayer ? 'laisse la PR en brouillon' : 'attends la CI'}, puis liste-moi ce que tu as corrigé et ce qui reste à décider.`);
  }
  // Le contexte se remplit : le résumer maintenant, plutôt qu'au milieu d'une action.
  if (sessionLive(b) && c.joignable && num(c.fenetre) && num(c.contexte) / c.fenetre >= 0.75) add('Résumer', '/compact');
  if (live) {
    add('Où en es-tu ?', "Où en es-tu ? Trois lignes : ce qui est fait, ce que tu fais, ce qui reste. Puis continue.");
    add('Arrête-toi', "Arrête-toi dès que l'action en cours est finie, sans rien lancer d'autre. Dis-moi où tu en es et ce qui reste.");
  } else if (!c.question) {
    if (c.etat === 'arretee' && (!p || (open && p.brouillon && !b.a_essayer))) add('Reprendre', "Reprends la tâche où elle s'est arrêtée : dis-moi en deux lignes où tu en étais, puis continue jusqu'au bout.");
    add('Faire le point', "Fais le point sans rien modifier : ce qui est fait, ce qui reste, ce qui bloque et ce que tu attends de moi. Dix lignes au plus.");
  }
  return out.slice(0, 5);
}

// Départs rapides d'une nouvelle tâche : une phrase au bout de la consigne, qui se relit avant de partir. Une à la fois.
const DEPARTS = [
  ["Plan d'abord", "Avant d'écrire du code, propose-moi un plan : ce que tu changes, où, ce que ça risque. Quinze lignes au plus, puis attends mon accord."],
  ['Enquête', "Enquête seulement : ne modifie rien, n'ouvre pas de PR. Dis-moi la cause, ce qui le prouve et ce que tu proposes."],
  ['Simple commit', "C'est un petit changement : un seul commit sur ta branche, poussé, sans PR et sans élargir le sujet."],
  ['Avec une PR', VALIDATION ? "Ouvre une PR pour ce travail et laisse-la en brouillon : je l'essaie et je la valide avant sa CI." : "Ouvre une PR pour ce travail : en brouillon tant que ce n'est pas fini, prête ensuite."]
];
const SANS_PR = 2; // « Simple commit », que ne propose pas un projet qui passe toujours par une PR
export const sansDepart = (texte) => DEPARTS.reduce((t, [, phrase]) => t.replace(phrase, ''), texte || '').replace(/\n{3,}/g, '\n\n').trim(); // les mots du propriétaire

const GENRES = ['', 'reponse', 'commit', 'pr']; // ce que rend une tâche partie ainsi (atboard/versions/quotas.py) ; un plan ne le dit pas encore
export const genreDe = (texte) => GENRES[DEPARTS.findIndex(([, p]) => (texte || '').includes(p))] || '';

export function avecDepart(texte) { // la phrase toujours à la fin : le titre et le nom de la tâche se tirent du début
  const [, phrase] = DEPARTS.find(([, p]) => (texte || '').includes(p)) || [];
  return phrase ? `${sansDepart(texte)}\n\n${phrase}` : (texte || '').trim();
}

export function basculerDepart(k) {
  const nom = F.nom, reste = sansDepart(drafts[nom]), phrase = DEPARTS[k][1], mis = (drafts[nom] || '').includes(phrase);
  ecrireDans(mis ? reste : `${reste}\n\n${phrase}`, reste.length); // le curseur reste au bout de ses mots à lui
  noter(nom);
}

export function quickHtml(b) { // au-dessus de la saisie ; après elles, ce qui se lance par « / »
  if (!canWrite(b) || departDe(b) || attentesDe(b).length) return ''; // pas encore parlé ; ou une demande ouverte, qui prendrait le message
  if (b.neuve) return `<div class="quick">${fiches[b.nom] ? neufHtml(b.nom) : ''}${fiches[b.nom] && fiches[b.nom].discuter ? '' : DEPARTS.map(([nom, texte], k) => (k === SANS_PR && TOUJOURS_PR ? '' : `<button data-depart="${k}" aria-pressed="${(drafts[b.nom] || '').includes(texte)}">${nom}</button>`)).join('')}</div>`;
  return `<div class="quick">${b.discussion ? `<button data-discussion="transformer" data-nom="${esc(b.nom)}">Transformer en tâche</button>` : ''}${repliesFor(b).map((r, k) => `<button data-quick="${k}" data-nom="${esc(b.nom)}">${esc(r.label)}</button>`).join('')}${F && (F.cmds || []).length ? '<button class="autre" data-slash>Commandes</button>' : ''}</div>`;
}

// Une réponse rapide remplit la saisie (elle se relit avant de partir) ; « Corriger … » joint les points et part.
export function quick(nom, k) {
  const b = branchByName(nom), r = b && repliesFor(b)[k];
  if (!r) return;
  if (!F || F.nom !== nom || F.onglet !== 'conversation') openBranch(nom, r.fix ? 'points' : 'conversation');
  if (r.fix) return confier(b, r.fix);
  if (r.text.startsWith('/')) return ecrireDans(r.text); // une commande part seule : le message en préparation est mis de côté
  const d = (drafts[nom] || '').trim(), commande = d.startsWith('/'), avant = commande ? (cotes[nom] || '').trim() : d;
  if (commande) delete cotes[nom]; // la réponse prend la place de la commande en préparation, à la suite du message gardé
  ecrireDans(avant ? `${avant}\n${r.text}` : r.text);
}
