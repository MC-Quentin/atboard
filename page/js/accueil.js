// L'accueil, en tête de la page : ce qui attend ta décision, ce qui est en cours, ce que tu peux essayer, ce qui est prêt à livrer, ce qui
// tourne en production. Une ligne par réponse, et la toucher mène au geste ; le détail reste dans les cases d'en dessous.
// Rien n'est jugé ici : les règles sont dans branches.js et dans le service (atboard/pr/decider.py, atboard/livraison/).
import { $, esc, num } from './base.js';
import { agentDe, apercuConseille, attendMoi, attentesDe, auTravail, convOf, decidable, essayable, finie, gesteDe, posable, proprio, resteLivre } from './branches.js';
import { reservesDe } from './controles.js';
import { D } from './etat.js';
import { etapeDite } from './etapes.js';
import { ICON } from './icones.js';
import { minutesDites } from './lieux.js';
import { etatDe } from './livraison.js';
import { APERCU, BRANCHE, VALIDATION } from './reglages.js';
import { age, cap, dayMonth, parseSubj, plural, titleOf } from './textes.js';

const MONTREES = 3; // lignes d'une réponse avant « et N de plus » ; ce qui attend sa décision se montre en entier
const APRES = ['essai', 'ci']; // d'un brouillon à essayer : l'essai est ce qu'on lui propose, la CI passe ensuite

// { titre, dit, geste : les attributs que main.js connaît, mot : ce que fait le toucher, cls : la couleur du point }
const attributs = (geste) => Object.entries(geste).map(([k, v]) => `data-${k}="${esc(v)}"`).join(' ');
const ligneHtml = (x) => `<li>${x.geste ? `<button class="rep" ${attributs(x.geste)}>` : '<div class="rep">'}<span class="dot ${x.cls || ''}"></span>
  <span class="grow"><b>${esc(x.titre)}</b>${x.dit ? `<small>${esc(x.dit)}</small>` : ''}</span>${x.mot ? `<span class="mot">${esc(x.mot)}</span>` : x.geste ? ICON.suite : ''}${x.geste ? '</button>' : '</div>'}</li>`;

function sectionHtml({ cle, nom, lignes, vide, entiere, appelle }) {
  const tot = entiere ? lignes : lignes.slice(0, MONTREES), reste = lignes.slice(tot.length);
  return `<section class="reponse${appelle && lignes.length ? ' appelle' : ''}" data-reponse="${cle}"><h2>${nom}${lignes.length && cle !== 'production' ? ` <small>${lignes.length}</small>` : ''}</h2>
    ${lignes.length ? `<ul>${tot.map(ligneHtml).join('')}</ul>` : `<p class="note">${vide}</p>`}
    ${reste.length ? `<details data-garde="${cle}"><summary>et ${reste.length} de plus</summary><ul>${reste.map(ligneHtml).join('')}</ul></details>` : ''}</section>`;
}

const reserves = (liste) => (liste.length ? `Réserves : ${liste.join(', ')}` : '');
const numero = (b) => (b.pr ? `#${num(b.pr.numero)}` : '');

// Ce qui attend sa décision : une demande de l'agent, un accord de livraison, une PR à fusionner, un petit changement à poser.
function aDecider(actives) {
  const op = (D.livraison || {}).operation || {}, out = [], accord = (b) => op.etat === 'accord' && ((b.tache || {}).livraison || {}).id === op.id;
  let dite = false; // l'accord que sa tâche demande déjà : une seule ligne
  for (const b of actives) {
    if (attendMoi(b)) {
      const [, , quoi] = agentDe(b), d = attentesDe(b)[0] || {}, sien = accord(b);
      dite ||= sien;
      out.push({ titre: titleOf(b), dit: [sien ? 'Livraison prête, attend ton accord' : quoi, d.genre === 'autorisation' ? d.nom : d.extrait || convOf(b).question, sien && reserves(op.reserves || [])].filter(Boolean).join(' · '),
        geste: { onglet: 'conversation', nom: b.nom }, mot: d.genre === 'autorisation' ? 'Lire' : 'Répondre', cls: 'wait' });
    } else if (decidable(b)) out.push({ titre: titleOf(b), dit: [numero(b), reserves(reservesDe(b.pr.verifications))].filter(Boolean).join(' · '), geste: { merge: b.nom, tete: b.pr.tete }, mot: 'Fusionner', cls: 'wait' });
    else if (posable(b)) out.push({ titre: titleOf(b), dit: `${plural(num(b.avance), 'commit')}, sans PR`, geste: { poser: b.nom, tete: b.tete }, mot: 'Poser', cls: 'wait' });
    else if (gesteDe(b) && !essayable(b)) out.push({ titre: titleOf(b), dit: [numero(b), gesteDe(b)].filter(Boolean).join(' · '), geste: { branch: b.nom }, mot: 'Voir', cls: 'wait' }); // « À toi », sur sa carte
  }
  for (const b of D.branches) { // une livraison faite dont le travail n'est pas tout entier sur la branche principale : elle n'est plus « en cours », et rien ne s'y pose sans lui
    const reste = resteLivre(b);
    if (reste) out.push({ titre: titleOf(b), dit: reste, geste: posable(b) ? { poser: b.nom, tete: b.tete } : { onglet: 'conversation', nom: b.nom }, mot: posable(b) ? 'Poser' : 'Voir', cls: 'wait' });
  }
  if (op.etat === 'accord' && !dite) out.unshift({ titre: 'Livraison prête', dit: ['Attend ton accord', reserves(op.reserves || [])].filter(Boolean).join(' · '), geste: { livrer: 'ouvrir' }, mot: 'Lire', cls: 'wait' });
  if (minutesDites() && proprio()) out.push({ titre: minutesDites(), dit: `Remises à zéro le ${dayMonth(D.tests.minutes.remise)} ; les tests peuvent passer ailleurs`, geste: { tests: 'ouvrir' }, mot: 'Voir', cls: 'wait' });
  return out;
}

function enCours(actives) {
  return actives.filter((b) => !attendMoi(b) && !decidable(b) && !essayable(b) && !posable(b) && !gesteDe(b)).sort((a, b) => auTravail(b) - auTravail(a) || b.date - a.date).map((b) => {
    const [cls, , quoi] = agentDe(b), depuis = b.tache && b.tache.cree;
    return { titre: titleOf(b), dit: [numero(b), etapeDite(b), quoi, depuis && age(depuis)].filter(Boolean).join(' · '), geste: { branch: b.nom }, cls: cls === 'now' ? 'now' : '' };
  });
}

function aEssayer(actives) {
  const out = actives.filter(essayable).map((b) => ({ titre: titleOf(b), dit: [numero(b), reserves(reservesDe(b.pr.verifications, APRES))].filter(Boolean).join(' · '), geste: { valider: b.nom, tete: b.pr.tete }, mot: 'Essayer', cls: 'wait' }));
  for (const b of actives.filter((x) => decidable(x) && apercuConseille(x))) out.push({ titre: titleOf(b), dit: `${numero(b)} · Changements visibles, aperçu pas encore ouvert`, geste: { voir: b.tete }, mot: 'Voir' });
  return out;
}

// Ce que main a de plus que la production, ou que la dernière version publiée ; et la livraison en route, si elle n'attend pas son accord.
function aLivrer() {
  const l = D.livraison, p = D.publication, out = [], titres = (x) => (x.titres || []).slice(0, 3).map((t) => cap(parseSubj(t).text)).join(' · ');
  const op = (l || {}).operation;
  if (op && op.etat !== 'accord') { const [cls, dit] = etatDe(op.etat, op.genre); out.push({ titre: `Livraison : ${dit.toLowerCase()}`, dit: '', geste: { livrer: 'ouvrir' }, cls: cls === 'acc' ? 'now' : cls }); }
  if (l && l.attente == null) out.push({ titre: 'Contenu de la production inconnu', dit: `Ce que ${BRANCHE} a de plus ne peut pas être compté`, geste: { livrer: 'ouvrir' }, cls: 'wait' });
  else if (l && l.attente) out.push({ titre: `${plural(num(l.attente), 'changement')} sur ${BRANCHE}`, dit: titres(l), geste: { livrer: 'ouvrir' }, mot: 'Livrer', cls: 'ok' });
  else if (!l && p && p.nombre) out.push({ titre: `${plural(num(p.nombre), 'changement')} depuis la ${p.derniere}`, dit: p.tests === 'echec' ? `Les tests de ${BRANCHE} échouent` : p.tests === 'en_cours' ? `Tests de ${BRANCHE} en cours` : titres(p), geste: { maj: 'choisir' }, mot: 'Publier', cls: { echec: 'ko', en_cours: 'now' }[p.tests] || 'ok' });
  return out;
}

function enProduction() {
  const l = D.livraison, p = D.publication;
  if (l) return (l.tourne || []).map((x) => ({ titre: `${x.composant} ${x.doute ? '' : x.version || ''}`.trim(), dit: x.doute ? `Contenu inconnu : ${x.doute}` : x.date ? `Depuis le ${dayMonth(x.date)}` : '', geste: { livrer: 'ouvrir' }, cls: x.doute ? 'wait' : 'ok' }));
  return p && p.derniere ? [{ titre: p.derniere, dit: 'Dernière version publiée', cls: 'ok' }] : [];
}

function accueilHtml() {
  const actives = D.branches.filter((b) => b.type === 'active' && !finie(b)), connue = D.livraison || D.publication;
  const sections = [
    { cle: 'decision', nom: 'Ta décision', lignes: aDecider(actives), vide: "Rien ne t'attend.", entiere: true, appelle: true },
    { cle: 'encours', nom: 'En cours', lignes: enCours(actives), vide: 'Aucune tâche en route.' },
    ...(VALIDATION || APERCU ? [{ cle: 'essai', nom: 'À essayer', lignes: aEssayer(actives), vide: 'Rien à essayer.', appelle: true }] : []),
    { cle: 'livrer', nom: 'Prêt à livrer', lignes: aLivrer(), vide: connue ? 'Tout est livré.' : 'Aucune version ni livraison connue.' },
    { cle: 'production', nom: 'En production', lignes: enProduction(), vide: 'Le projet ne dit pas ce qui tourne.' }
  ];
  return `<div class="reponses">${sections.map(sectionHtml).join('')}</div>`;
}

export function renderAccueil() { // au propriétaire seul : ce sont ses décisions
  const h = proprio() ? accueilHtml() : '', el = $('#accueil');
  if (h === renderAccueil.html) return; // rien de neuf : ce qu'on touche ou lit ne saute pas
  const ouverts = [...el.querySelectorAll('details[data-garde]')].filter((x) => x.open).map((x) => x.dataset.garde);
  el.innerHTML = renderAccueil.html = h;
  for (const x of el.querySelectorAll('details[data-garde]')) x.open = ouverts.includes(x.dataset.garde);
}
