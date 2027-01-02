// La branche principale et les travaux. Le suivi déplié garde les étapes et toutes les actions de la tâche.
import { renderApercu, voirHtml } from './apercu.js';
import { renderGraph } from './arbre.js';
import { renderAgents } from './bandeau.js';
import { $, esc, num } from './base.js';
import { aFaire, agentDe, ailleurs, aLui, attentesDe, apercuConseille, auTravail, blockingOf, bloquants, canWrite, CONSEIL, contributeurs, convOf, creeeLe, decidable, essayable, finie, gesteDe, isPreviewed, mergeable, neeLe, openOf, parActivite, plusieurs, pointsOf, posable, proprio, rangee, resteLivre, sessionLive, terminable, urlOf, voitDe, warmChip } from './branches.js';
import { franc, GENRES } from './attente.js';
import { coutTexte, marque, neufs, sansCout } from './conso.js';
import { finiesHtml } from './contexte.js';
import { reservesDe } from './controles.js';
import { quotaChip } from './conseil.js';
import { D } from './etat.js';
import { refreshFiche } from './fiche.js';
import { merging } from './fusion.js';
import { ICON } from './icones.js';
import { toucheHtml } from './impact.js';
import { refusDit, refusHtml } from './lieux.js';
import { livraisonChip, livraisonDite, livraisonFinie } from './livraison.js';
import { renderMiseAJour } from './miseajour.js';
import { reelTexte } from './modele.js';
import { renderOutil } from './outil.js';
import { ouvertsHtml } from './ouverts.js';
import { archiveDite, etapeDite, parcoursHtml } from './etapes.js';
import { arriveeDePr, arriveeHtml } from './arrivee.js';
import { renderPastille } from './parametres.js';
import { APERCU, BRANCHE, cle, relecteur, RISK, RISQUE, TOUJOURS_PR } from './reglages.js';
import { seuilBouton, seuilCarte, seuilChip } from './seuils.js';
import { accountName, age, descOf, fullDate, hhmm, jetons, parseSubj, plural, rel, short, titleOf } from './textes.js';
import { productionHtml, renderAccueil } from './accueil.js'; // en dernier : les modules s'importent en rond, et l'ordre de ceux d'avant compte
import { chantierDit, chantiersHtml } from './chantiers.js';
import { discussionsHtml } from './discussions.js';
import { renderVues } from './vues.js';

export function render() {
  renderAvis();
  renderAccueil();
  renderAgents();
  renderApercu();
  renderMain();
  renderOutil();
  renderMiseAJour();
  renderPastille();
  renderGraph();
  renderBranches();
  renderVues(); // ce que chacune a à montrer est écrit
  refreshFiche();
}

// Ce que la page ne sait pas, elle le dit : GitHub muet, ou calcul qui ne passe plus.
function renderAvis() {
  const age = Date.now() / 1000 - D.genere, out = [];
  if (!D.github) out.push('GitHub injoignable : PR, CI et relectures inconnues');
  if (age > 180) out.push(`Données calculées ${rel(D.genere)}`);
  if (!proprio()) out.push('Lecture seule');
  $('#avis').innerHTML = out.length ? `<div class="chips" style="margin:0 0 12px">${out.map((x) => `<span class="chip wait">${esc(x)}</span>`).join('')}</div>` : '';
}

function renderMain() {
  const head = D.commits.find((c) => c.s === D.main.locale) || D.commits.find((c) => c.s === D.main.tete);
  const s = head ? parseSubj(head.m) : { text: '' };
  const late = D.main.locale !== D.main.tete;
  const here = APERCU && D.moi && D.moi.vue === 'main';
  $('#main-card').innerHTML = `<div class="card main-card">
    <div class="grow"><div class="title">${esc(BRANCHE)} <code>${esc((D.main.locale || '').slice(0, 7))}</code>${late ? ' <span class="chip wait" style="vertical-align:2px">synchro en cours</span>' : ''}</div>
    <div class="meta">${head ? rel(head.t) : ''}<span class="reste"> · ${esc(s.text)}${here ? ' · ouvert ici' : ''}</span></div></div>
    ${proprio() ? `<button class="btn sec" data-explorer="ouvrir">${ICON.dossier}Fichiers</button>` : ''}</div>${productionHtml()}`;
}

// Où en est une tâche, de son lancement à sa fusion. D'abord le travail (agent, commits, PR), puis la validation de la PR.
function workSteps(b) {
  const p = b.pr, n = num(b.avance), k = num(b.a_pousser), out = [], add = (nom, cls, texte, title) => out.push({ nom, cls, texte, title });
  const [cls, texte, , title] = agentDe(b);
  add('Agent', cls, texte, title);
  add('Commits', k ? 'wait' : n ? 'ok' : 'off', k ? `${k} à pousser` : n || 'Aucun');
  if (p) { add('PR', 'wait', 'Brouillon'); add('Fusion', 'off', 'Pas encore'); }
  else if (b.tache && b.tache.rejointe) add('PR', 'ok', `#${num(b.tache.rejointe)}`, "Elle contribue à la PR d'une autre tâche");
  else if (n && TOUJOURS_PR) add('PR', 'off', 'À ouvrir', "Ce projet passe toujours par une PR : c'est à l'agent d'ouvrir la sienne");
  else if (n) add(`Sur ${BRANCHE}`, posable(b) ? 'ok' : 'off', !D.github ? '—' : posable(b) ? 'À poser' : 'Pas encore', `Sans PR : son changement se pose sur ${BRANCHE} d'un geste`); // sans commit, rien n'est à livrer
  return out;
}

function stepsOf(b) {
  if (!b.pr || b.pr.brouillon && !b.a_essayer) return workSteps(b);
  const p = b.pr, r = p.relecture, q = p.relecture_demande, need = p.exige || {}, travaille = auTravail(b), out = [], add = (nom, cls, texte, title) => out.push({ nom, cls, texte, title });
  const ctl = p.controles || [], done = ctl.filter((c) => c.etat === 'ok').length, bad = (p.echecs || []).map((c) => c.nom).join(', ');
  const etapeCi = (sinon) => { // elle a pu tourner sur un brouillon aussi : c'est au projet de le dire
    const nom = ailleurs(p) ? 'Tests' : 'CI', accord = (mot) => (ailleurs(p) ? mot.replace(/e$/, 's') : mot);
    if (p.ci === 'ok') add(nom, 'ok', accord('Réussie'));
    else if (p.ci === 'echec') add(nom, travaille ? 'wait' : 'ko', travaille ? 'En correction' : 'En échec', bad);
    else if (p.ci === 'refusee') add(nom, 'wait', accord('Pas lancée'), refusDit(p));
    else if (p.ci === 'en_cours') add(nom, 'now', ailleurs(p) ? 'En cours' : `En cours ${done}/${ctl.length || 2}`, (ctl.find((c) => c.etat === 'en_cours') || {}).nom);
    else add(nom, ...sinon);
  };
  if (b.a_essayer) add('Essai', 'wait', 'À essayer', 'Essaie cette version, puis valide-la');
  else etapeCi(['now', 'En attente']);
  const left = openOf(b).filter((x) => x.ref), libres = left.filter((x) => !x.encours), ko = blockingOf(libres).length, who = q && relecteur(q.relecteur);
  if (q && q.etat === 'en_cours') add('Relecture', 'now', `${who} relit`, q.quand ? `depuis ${rel(q.quand).replace('il y a ', '')}` : '');
  else if (q && q.etat === 'demandee') add('Relecture', 'now', 'Demandée', who);
  else if (q && q.etat === 'attente') add('Relecture', 'wait', q.jusqu_a ? `Reprise ${hhmm(q.jusqu_a)}` : 'En attente', `Quota de ${who} épuisé`);
  else if (q && q.etat === 'echec') add('Relecture', 'ko', 'Ratée', q.erreur);
  else if (!r) add('Relecture', 'off', 'Facultative');
  else if (left.length && !libres.length) add('Relecture', 'now', 'En correction', plural(left.length, 'point'));
  else if (ko) add('Relecture', r.a_jour ? 'ko' : 'wait', `${ko} bloquant${ko > 1 ? 's' : ''}`, r.a_jour ? '' : 'Relevés sur une version précédente');
  else if (libres.length) add('Relecture', 'wait', plural(libres.length, 'point'));
  else if (!r.a_jour && !(r.remarques || []).length) add('Relecture', 'off', 'Ancienne', 'Relue sur une version précédente');
  else if ((r.remarques || []).length) add('Relecture', 'wait', 'À revérifier', "L'agent dit avoir tout corrigé : personne ne l'a relu");
  else add('Relecture', 'ok', 'Faite');
  if (b.a_essayer) { etapeCi(['off', 'Ensuite', "Si le projet en a une, elle passera une fois, quand tu l'auras validée"]); add('Fusion', 'off', 'Pas encore'); return out; }
  if (apercuConseille(b)) add('Aperçu', 'wait', 'Conseillé', CONSEIL); // un conseil : l'étape d'après ne l'attend pas
  else if (APERCU && need.essaye && !p.apercu_ouvert) add('Aperçu', 'ok', 'Ouvert', 'Avant de valider ; rien de ce qui se voit n\'a changé depuis');
  else if (APERCU) add('Aperçu', p.apercu_ouvert ? 'ok' : 'off', p.apercu_ouvert ? 'Ouvert' : p.exige ? 'Facultatif' : '—', need.site === false ? 'Rien du site ne change' : '');
  if (merging === p.numero) add('Fusion', 'now', 'En cours');
  else if (p.conflit) add('Fusion', travaille ? 'wait' : 'ko', travaille ? 'En correction' : 'Conflit', `Conflit avec ${BRANCHE}`);
  else if (mergeable(b) && num(b.a_pousser)) add('Fusion', 'wait', 'À pousser', `${plural(num(b.a_pousser), 'commit')} que GitHub n'a pas`);
  else if (mergeable(b) && travaille) add('Fusion', 'off', "Après l'agent", "Son tour n'est pas fini : cette version va peut-être changer");
  else if (mergeable(b)) add('Fusion', bloquants(b) ? 'wait' : 'ok', bloquants(b) ? 'À confirmer' : 'Prête', bloquants(b) ? 'Sa relecture a des points bloquants ouverts' : '');
  else add('Fusion', 'off', 'Pas encore');
  return out;
}
const stepsHtml = (b) => b.type === 'active' ? `<ol class="avance" aria-label="Avancement">${stepsOf(b).map((x) => `<li class="${x.cls}"${x.title ? ` title="${esc(x.title)}"` : ''}>${x.nom}<b>${esc(x.texte)}</b></li>`).join('')}</ol>` : '';

function voitHtml(p) {
  const v = voitDe(p);
  return v ? `<div class="voit ${v.compte ? '' : 'wait'}"><b>Se voit</b> ${esc(v.texte)}</div>` : '';
}

function riskChip(p) { // un risque que rien n'étiquette ne se dit pas
  const m = RISQUE && RISK[p.risque];
  return m ? `<span class="chip ${m[0]}">${m[1]}</span>` : '';
}

export function agentChip(b) {
  const [cls, , texte, title] = agentDe(b);
  return b.tache ? `<span class="chip ${{ now: 'ok live', wait: 'wait' }[cls] || ''}"${title ? ` title="${esc(title)}"` : ''}><span class="dot"></span>${texte}</span>` : '';
}

export function branchChips(b) {
  const p = b.pr, open = p && p.etat === 'OPEN';
  let h = b.type === 'active' && (!open || p.brouillon && !b.a_essayer) ? '' : agentChip(b); // avant, l'étape « Agent » le dit
  const sous = sessionLive(b) ? num((convOf(b) || {}).nb_sous_agents) : 0;
  if (sous) h += `<span class="chip ok live"><span class="dot"></span>${plural(sous, 'sous-agent')}</span>`;
  if (p && p.fork) h += '<span class="chip ko">Fork</span>';
  if (open) h += riskChip(p) + (!p.validee || !p.tete ? '' : p.validee === p.tete ? '<span class="chip ok">Validée</span>' : '<span class="chip wait">Validée à une autre version</span>');
  else if (p) h += `<span class="chip">PR ${p.etat === 'MERGED' ? 'fusionnée' : 'fermée'}</span>` + arriveeHtml(arriveeDePr(p.numero));
  if (b.non_poussee && open && !p.brouillon) h += `<span class="chip wait">${plural(num(b.a_pousser) || 1, 'commit')} à pousser</span>`; // avant, l'étape « Commits » le dit
  const autres = open ? contributeurs(p) : [], cible = b.tache && b.tache.rejointe && D.branches.find((x) => x.pr && x.pr.numero === b.tache.rejointe);
  if (autres.length) h += `<button class="chip" data-branch="${esc(autres[0].nom)}">${plural(autres.length + 1, 'conversation')}</button>`;
  if (cible) h += `<button class="chip acc" data-branch="${esc(cible.nom)}">Pour la PR #${num(cible.pr.numero)}</button>`;
  if (isPreviewed(b.tete) && !plusieurs()) h += '<span class="chip ko">En aperçu</span>';
  h += livraisonChip(b) + seuilChip(b) + quotaChip(b) + warmChip(b);
  return h;
}
const auteurDe = (b) => (b.pr && b.pr.auteur && b.compte !== 'codex' && b.pr.auteur !== (D.depot || '').split('/')[3] ? b.pr.auteur : ''); // le propriétaire du dépôt : ne dit rien
export const ficheMeta = (b) => marque(b.compte) + [b.pr && '#' + num(b.pr.numero), rel(b.date), b.discussion ? 'Discussion' : short(b.nom), livraisonDite(b), auteurDe(b)].filter(Boolean).map(esc).join(' · ');

// Qui la porte, depuis quand et sur quel modèle ; ce qu'elle a consommé (le toucher : la répartition).
function porteHtml(b) {
  const ne = neeLe(b), j = (b.tache || {}).jetons, qui = [ne && age(ne), reelTexte(convOf(b))].filter(Boolean).join(' · ');
  if (!b.compte && !j) return '';
  return `<div class="porte">${marque(b.compte)}<span class="qui"${ne ? ` title="Ouverte ${esc(fullDate(ne))}"` : ''}>${esc(qui)}</span>` +
    (j ? `<button class="conso" data-onglet="details" data-nom="${esc(b.nom)}" title="Jetons neufs : lus une première fois, ou écrits. Le cache relu est à part." aria-label="Consommation : ${sansCout(j) ? '' : `${jetons(neufs(j))} jetons neufs, `}${coutTexte(j)}">${sansCout(j) ? '' : `${jetons(neufs(j))} · `}<b>${coutTexte(j)}</b></button>` : '') + '</div>';
}

export const branchMeta = (b) => [b.pr && '#' + num(b.pr.numero), auteurDe(b), num(b.avance) ? `${plural(num(b.avance), 'commit')}, ${num(b.avance) > 1 ? 'dernier ' : ''}${rel(b.date)}` : 'Aucun commit'].filter(Boolean).map(esc).join(' · ');

// Les erreurs relevées sur la PR (CI, conflit, relecture) : à corriger, en correction, dites corrigées par l'agent, vérifiées (la CI est
// repassée, le relecteur a relu). Le toucher : la liste.
function bilanHtml(b) {
  const libres = aFaire(b), cours = openOf(b).length - libres.length, relus = ((b.pr && b.pr.relecture && b.pr.relecture.resolues) || []).length, faits = pointsOf(b).filter((x) => x.fait), dits = faits.filter((x) => x.ref).length, surs = faits.length - dits + relus;
  const part = (n, cls, mot, title = '') => (n ? `<span class="${cls}"${title ? ` title="${title}"` : ''}>${mot(n)}</span>` : '');
  const h = part(libres.length, blockingOf(libres).length ? 'ko' : 'wait', (n) => `${n} à corriger`) + part(cours, 'now', (n) => `${n} en correction`) +
    part(dits, 'wait', (n) => `${n} dit${n > 1 ? 's' : ''} corrigé${n > 1 ? 's' : ''}`, "Par l'agent : personne ne l'a relu") + part(surs, 'ok', (n) => `${n} corrigé${n > 1 ? 's' : ''}`, 'Vérifié : la CI est repassée, ou le relecteur a relu');
  return h && b.pr.etat === 'OPEN' ? `<button class="bilan" data-onglet="points" data-nom="${esc(b.nom)}">${h}${ICON.suite}</button>` : '';
}

// Au moment de valider ou de fusionner : ce que personne n'a vérifié. Le toucher : la liste entière.
function reservesHtml(b) {
  const manque = decidable(b) || essayable(b) ? reservesDe(b.pr.verifications, essayable(b) ? ['essai', 'ci'] : []) : [];
  return manque.length ? `<button class="reserves" data-onglet="details" data-nom="${esc(b.nom)}"><span><b>Réserves</b> ${esc(manque.join(' · '))}</span>${ICON.suite}</button>` : '';
}

// Ce qu'il attend, par son nom : une question ou une autorisation de Claude Code, à défaut la question qui finit son message.
function demandeHtml(b) {
  const c = convOf(b) || {}, [d, ...autres] = attentesDe(b);
  if (!d) return c.question ? `<div class="ask"><b>Attend ta réponse</b>${esc(c.question)}</div>` : '';
  const quoi = d.genre === 'question' ? esc(d.extrait || c.question) : `<code>${franc(d.extrait)}</code>`;
  return `<div class="ask"><b>${[GENRES[d.genre], d.genre === 'question' ? '' : d.nom, autres.length ? `1 sur ${autres.length + 1}` : ''].filter(Boolean).map(esc).join(' · ')}</b>${d.extrait || c.question ? quoi : ''}</div>`;
}

function cardActions(b) {
  const name = esc(b.nom), pts = aFaire(b), url = urlOf(b), btns = [], d = proprio() && attentesDe(b)[0];
  // Une demande se lit en entier avant qu'on y réponde : la carte mène à elle, elle n'autorise rien.
  if (d && (d.id || d.genre === 'question')) btns.push(`<button class="btn" data-onglet="conversation" data-nom="${name}">${d.genre === 'question' ? 'Répondre' : 'Lire la demande'}</button>`);
  else if ((convOf(b) || {}).detail === 'autorisation' && url) btns.push(`<a class="btn" href="${esc(url)}" target="_blank" rel="noopener">Autoriser ${ICON.ext}</a>`);
  else if ((convOf(b) || {}).question && canWrite(b)) btns.push(`<button class="btn" data-onglet="conversation" data-nom="${name}">Répondre</button>`);
  const suite = seuilBouton(b, btns.length ? 'sec' : ''); // après sa réponse, s'il en attend une
  if (suite) btns.push(suite);
  const fusion = decidable(b), dabord = apercuConseille(b) && (essayable(b) || fusion);
  if (dabord) btns.push(voirHtml(b.tete, btns.length ? 'sec' : ''));
  if (essayable(b)) btns.push(`<button class="btn ${btns.length ? 'sec' : ''}" data-valider="${name}" data-tete="${esc(b.pr.tete)}">${ICON.check}Valider</button>`);
  const bouton = () => btns.push(`<button class="btn ${btns.length ? 'sec' : ''}" data-merge="${name}" data-tete="${esc(b.pr.tete)}">${ICON.merge}Fusionner</button>`);
  if (fusion && !bloquants(b)) bouton();
  if (posable(b)) btns.push(`<button class="btn ${btns.length ? 'sec' : ''}" data-poser="${name}" data-tete="${esc(b.tete)}">${ICON.merge}Poser sur ${BRANCHE}</button>`);
  if (terminable(b)) btns.push(`<button class="btn sec" data-terminer="${name}">Terminer</button>`);
  if (pts.length && canWrite(b)) btns.push(`<button class="btn ${btns.length ? 'sec' : ''}" data-onglet="points" data-nom="${name}">${ICON.fix}Corriger · ${pts.length}</button>`);
  if (fusion && bloquants(b)) bouton(); // après « Corriger » : possible, pas conseillé
  if (APERCU && b.avance && !b.perimee && !dabord) btns.push(voirHtml(b.tete, btns.length ? 'sec' : ''));
  // La conversation est toujours à un geste ; le reste de la fiche s'ouvre en touchant la carte.
  btns.push(proprio() && b.tache ? `<button class="btn sec more" data-onglet="conversation" data-nom="${name}" aria-label="Conversation">${ICON.chat}</button>`
    : `<button class="btn sec more" data-onglet="details" data-nom="${name}" aria-label="Détails">${ICON.dots}</button>`);
  return btns.join('');
}

// Finie, mais encore là, en une ligne : pourquoi elle l'est, ce qui la retient, et le geste qui la libère.
function finieHtml(b) {
  const r = rangee(b), reste = resteLivre(b), nom = esc(b.nom);
  const dit = r ? [r.par, r.pourquoi ? `gardée : ${r.pourquoi}` : 'se range seule', r.quoi] : [reste || livraisonFinie(b) || (b.parcours && b.parcours.nom) || 'Rien à livrer', archiveDite(b) || rel(b.date)];
  const geste = posable(b) ? `<button class="btn sm" data-poser="${nom}" data-tete="${esc(b.tete)}">Poser</button>` : r && r.geste === 'voir' || reste ? `<button class="btn sec sm" data-onglet="conversation" data-nom="${nom}">Voir</button>` : terminable(b) ? `<button class="btn sec sm" data-terminer="${nom}">Terminer</button>` : '';
  return `<div class="finie-ici"${reste ? ' data-reste' : ''}><button class="grow" data-onglet="conversation" data-nom="${nom}"><b>${esc(titleOf(b))}</b>
    <small>${esc(dit.filter(Boolean).join(' · '))}</small></button>${geste}</div>`;
}

// Ce que dit une ligne repliée. La question et les réserves restent visibles avant de décider.
function resume(b) {
  const [cls, mot, entier] = agentDe(b), c = convOf(b) || {}, d = attentesDe(b)[0];
  if (cls === 'wait') return [cls, mot === 'Arrêté' ? entier : mot, d && d.genre === 'autorisation' ? d.nom : d && d.extrait || c.question];
  if (essayable(b)) return ['wait', 'À essayer'];
  if (decidable(b)) return [bloquants(b) ? 'ko' : 'ok', bloquants(b) ? 'Points bloquants' : 'À fusionner'];
  if (posable(b)) return ['ok', 'À poser'];
  if (gesteDe(b)) return ['wait', 'À traiter', gesteDe(b)];
  const p = b.pr;
  if (p && (p.conflit || p.ci === 'echec')) return ['ko', p.conflit ? 'Conflit' : 'Tests en échec'];
  if (p && p.ci === 'refusee') return ['wait', 'Tests non lancés'];
  return [cls, etapeDite(b) || mot];
}

function travailHtml(b) {
  const [cls, etat, demande] = resume(b), titre = esc(titleOf(b)), nom = esc(b.nom), chips = branchChips(b);
  const compte = b.compte || (b.tache || {}).compte;
  const index = [b.nom, titleOf(b), compte, accountName(compte), b.pr && '#' + b.pr.numero, etat].filter(Boolean).join(' ');
  return `<div class="card tap ligne-tache${aLui(b) ? ' attend' : ''}" data-branch="${nom}" data-index="${esc(index)}">
    <button class="intitule"><span class="title">${titre}</span>
      <span class="meta">${branchMeta(b)}${chantierDit(b)}</span>${demande ? `<span class="extrait-demande">${esc(demande)}</span>` : ''}</button>
    <div class="etat-travail"><span class="dot ${cls}"></span>${esc(etat)}</div>
    <span class="attribue" title="${esc(accountName(compte))}">${esc(accountName(compte) || compte || '—')}</span>
    ${reservesHtml(b)}
    <details class="progression" data-garde="suivi-${nom}"><summary aria-label="Suivi de ${titre}" title="Avancement et actions">${ICON.suite}</summary>
      ${porteHtml(b)}${descOf(b) ? `<div class="desc">${esc(descOf(b))}</div>` : ''}
      ${chips ? `<div class="chips">${chips}</div>` : ''}
      ${parcoursHtml(b, true)}${stepsHtml(b)}${refusHtml(b)}${bilanHtml(b)}${voitHtml(b.pr)}${toucheHtml(b)}
      ${seuilCarte(b)}${demandeHtml(b)}
    </details>
    <div class="actions">${cardActions(b)}</div></div>`;
}

const normaliser = (s) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
function filtrer() {
  const mots = normaliser($('#chercher-travail').value || '').split(/\s+/), limite = proprio() && $('#a-traiter').getAttribute('aria-pressed') === 'true';
  const lignes = document.querySelectorAll('#encours .ligne-tache');
  $('#a-traiter').hidden = !proprio();
  let vus = 0;
  for (const x of lignes) {
    const texte = normaliser(x.dataset.index + ' ' + ($('.du-chantier', x)?.textContent || ''));
    x.hidden = (limite && !x.classList.contains('attend')) || !mots.every((m) => texte.includes(m));
    if (!x.hidden) vus++;
  }
  $('#tri-travaux').hidden = !lignes.length;
  $('#resultats').textContent = !lignes.length || !limite && !mots[0] ? '' : vus ? plural(vus, 'résultat') : 'Aucune tâche ne correspond.';
}
$('#chercher-travail').addEventListener('input', filtrer);
$('#a-traiter').addEventListener('click', () => {
  const bouton = $('#a-traiter');
  bouton.setAttribute('aria-pressed', bouton.getAttribute('aria-pressed') !== 'true');
  filtrer();
});

// L'ordre des tâches en cours, au choix de chacun et gardé sur son appareil. D'origine : ce qui attend le propriétaire, puis les PR ouvertes.
const TRIS = {
  priorite: (a, b) => aLui(b) - aLui(a) || (b.pr && b.pr.etat === 'OPEN') - (a.pr && a.pr.etat === 'OPEN') || parActivite(a, b),
  activite: (a, b) => parActivite(a, b), // appelée, jamais lue au chargement : les modules s'importent en rond
  recentes: (a, b) => creeeLe(b) - creeeLe(a),
  anciennes: (a, b) => creeeLe(a) - creeeLe(b),
  nom: (a, b) => titleOf(a).localeCompare(titleOf(b), 'fr', { numeric: true, sensitivity: 'base' })
};
const TRI = cle('tri-travaux'), garde = localStorage.getItem(TRI);
let tri = Object.hasOwn(TRIS, garde || '') ? garde : 'priorite';
$('#trier').value = tri;
$('#trier').addEventListener('change', () => {
  tri = $('#trier').value;
  localStorage.setItem(TRI, tri);
  renderBranches();
});

function renderBranches() {
  const finies = D.branches.filter(finie), active = D.branches.filter((b) => b.type === 'active' && !finies.includes(b)).sort(TRIS[tri]);
  const attendent = active.filter(aLui).length;
  const others = D.branches.filter((b) => ['dormante', 'livraison', 'fermee'].includes(b.type));
  let h = `<div class="entete-travaux"><h2>En cours <small>${active.length || ''}${attendent ? ` · <span class="attend">${attendent > 1 ? `${attendent} t'attendent` : "1 t'attend"}</span>` : ''}</small></h2>
    ${active.length ? '<span>État</span><span>Compte</span>' : ''}</div>`;
  if (!active.length) h += `<div class="empty">Aucune tâche en cours.${proprio() ? ' Utilise « Nouvelle tâche » pour commencer.' : ''}</div>`;
  h += active.map(travailHtml).join('');
  // Finies, mais encore là : en une ligne chacune, sous celles qui avancent.
  if (finies.length) h += `<h2>Finies <small>${finies.length}</small></h2><div class="card finies-ici">${finies.map(finieHtml).join('')}</div>`;
  if (others.length) {
    const kind = { dormante: 'dormante', fermee: 'PR fermée' };
    h += `<details class="others" data-garde="branches"><summary>Autres branches (${others.length})</summary><div class="card" style="padding:0">` +
      others.map((b) => `<div class="line-item" data-branch="${esc(b.nom)}"><div class="grow"><div class="n">${esc(titleOf(b))}</div>
        <div class="m">${b.tache && b.tache.titre || b.pr ? esc(short(b.nom)) + ' · ' : ''}${esc(livraisonDite(b) || kind[b.type])} · ${rel(b.date)}${b.type === 'livraison' ? '' : ` · ${plural(num(b.avance), 'commit')} hors de ${BRANCHE}`}</div></div>
        ${APERCU ? voirHtml(b.tete, 'sec sm', 'Voir', false) : ''}</div>`).join('') + '</div></details>';
  }
  h += discussionsHtml() + chantiersHtml() + ouvertsHtml() + finiesHtml();
  const el = $('#encours');
  if (h === renderBranches.html) return; // rien de neuf : ce qu'on touche ou lit ne saute pas
  renderBranches.html = h;
  const ouverts = [...el.querySelectorAll('details[data-garde]')].filter((x) => x.open).map((x) => x.dataset.garde);
  el.innerHTML = h;
  for (const x of el.querySelectorAll('details[data-garde]')) x.open = ouverts.includes(x.dataset.garde);
  filtrer();
}
