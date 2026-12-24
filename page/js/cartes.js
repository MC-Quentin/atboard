// Les cartes : les comptes, main, une par branche, et où en est chacune.
import { renderApercu, voirHtml } from './apercu.js';
import { L, renderGraph } from './arbre.js';
import { $, esc, num } from './base.js';
import { aFaire, agentDe, attendMoi, attentesDe, auTravail, blockingOf, bloquants, canWrite, contributeurs, convOf, isPreviewed, mergeable, neeLe, openOf, plusieurs, pointsOf, posable, proprio, sessionLive, terminable, urlOf, voitDe, warmChip } from './branches.js';
import { franc, GENRES } from './attente.js';
import { compteOuvert, niveau, renderCompte, VIEUX } from './comptes.js';
import { coutTexte, marque, neufs, sansCout } from './conso.js';
import { D } from './etat.js';
import { refreshFiche } from './fiche.js';
import { merging } from './fusion.js';
import { caler } from './grille.js';
import { ICON } from './icones.js';
import { livraisonDite } from './livraison.js';
import { machineTile, renderMachine, seul } from './machine.js';
import { renderMiseAJour } from './miseajour.js';
import { reelTexte } from './modele.js';
import { renderOutil } from './outil.js';
import { ouvertsHtml } from './ouverts.js';
import { renderPastille } from './parametres.js';
import { APERCU, APP, COMPTES, connecteurDe, CONNECTEURS, estClaude, PRETS, relecteur, RISK, RISQUE } from './reglages.js';
import { age, descOf, fullDate, hhmm, jetons, parseSubj, plural, rel, short, titleOf } from './textes.js';

export function render() {
  renderAvis();
  renderAgents();
  renderApercu();
  renderMain();
  renderOutil();
  renderMiseAJour();
  renderPastille();
  renderGraph();
  renderBranches();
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

const carres = {}; // ce que chacun montre déjà
function montrerCarre(id, h) {
  if (carres[id] === h) return;
  const el = $(`[data-widget="${id}"] .corps`), actif = el.contains(document.activeElement);
  el.innerHTML = carres[id] = h;
  if (actif) el.firstElementChild?.focus({ preventScroll: true });
}

export function renderAgents() {
  const a = (!seul() && D.agents) || {}, c = a.comptes || {}, q = a.quotas || {}, now = Date.now() / 1000;
  // Part de la semaine déjà utilisée ; le reste est dans le détail du compte.
  const week = (k) => {
    const x = q[k];
    if (!x || x.semaine == null) return '';
    const v = Math.round(num(x.semaine)), end = x.semaine_fin ? ` · remise à zéro ${fullDate(x.semaine_fin)}` : '';
    const stale = now - x.releve > VIEUX;
    return `<span class="w ${niveau(v)}${stale ? ' vieux' : ''}" title="Semaine${esc(end)}${stale ? esc(` · relevé ${rel(x.releve)}`) : ''}">${v}\u202f%</span>`;
  };
  const five = (k) => (q[k] && q[k].fenetre != null ? `5 h : ${Math.round(num(q[k].fenetre))}\u202f%` : '');
  const tile = (cls, k, vit, v, sub) => `<button class="agent ${cls}" data-compte="${k}" aria-expanded="${k === compteOuvert()}" aria-controls="compte"><span class="k">${marque(k, vit ? '' : 'eteinte')}${week(k)}</span><span class="v">${v}</span><span class="s"><span>${sub}</span>${ICON.bas}</span></button>`;
  for (const acc of COMPTES) { // ceux de l'installation, dans son ordre
    const x = c[acc], limites = q[acc], plein = !!limites && (num(limites.fenetre) >= 100 || num(limites.semaine) >= 100), pret = PRETS.includes(acc);
    montrerCarre(`compte-${acc}`, !x ? '' : estClaude(acc)
      ? tile('', acc, x.serveur || !x.capacite, x.capacite ? `${num(x.sessions)}/${num(x.capacite)}` : num(x.sessions), five(acc) || 'sessions')
      // Les autres n'ont ni places ni serveur : ce qu'ils font, ou ce qui les en empêche.
      : tile(plein ? 'hot' : '', acc, pret, num(x.sessions) || (x.occupe ? 'relit' : plein ? 'épuisé' : pret ? 'libre' : '—'), five(acc) || (num(x.sessions) ? 'sessions' : esc((CONNECTEURS[connecteurDe(acc)] || {}).nom))));
  }
  montrerCarre('machine', machineTile());
  renderCompte();
  renderMachine();
  caler(); // le détail passe sous le carré qu'on vient de toucher
}

function renderMain() {
  const head = D.commits.find((c) => c.s === D.main.locale) || D.commits.find((c) => c.s === D.main.tete);
  const s = head ? parseSubj(head.m) : { text: '' };
  const late = D.main.locale !== D.main.tete;
  const here = APERCU && D.moi && D.moi.vue === 'main';
  $('#main-card').innerHTML = `<div class="card main-card lane" style="--lane:var(--accent)">
    <div class="grow"><div class="title">main${late ? ' <span class="chip wait" style="vertical-align:2px">synchro en cours</span>' : ''}</div>
    <div class="meta">${head ? rel(head.t) : ''}<span class="reste"> · ${esc(s.text)}${here ? ' · ouvert ici' : ''}</span></div></div>
    ${APP ? `<a class="btn" href="${esc(APP)}/__vue/main">Ouvrir</a>` : ''}</div>`;
}

// Où en est une tâche, de son lancement à sa fusion. D'abord le travail (agent, commits, PR), puis la validation de la PR.
function workSteps(b) {
  const p = b.pr, n = num(b.avance), k = num(b.a_pousser), out = [], add = (nom, cls, texte, title) => out.push({ nom, cls, texte, title });
  const [cls, texte, , title] = agentDe(b);
  add('Agent', cls, texte, title);
  add('Commits', k ? 'wait' : n ? 'ok' : 'off', k ? `${k} à pousser` : n || 'Aucun');
  if (p) { add('PR', 'wait', 'Brouillon'); add('Fusion', 'off', 'Pas encore'); }
  else if (b.tache && b.tache.rejointe) add('PR', 'ok', `#${num(b.tache.rejointe)}`, "Elle contribue à la PR d'une autre tâche");
  else if (n) add('Sur main', posable(b) ? 'ok' : 'off', !D.github ? '—' : posable(b) ? 'À poser' : 'Pas encore', "Sans PR : son changement se pose sur main d'un geste"); // sans commit, rien n'est à livrer
  return out;
}

function stepsOf(b) {
  if (!b.pr || b.pr.brouillon) return workSteps(b);
  const p = b.pr, r = p.relecture, q = p.relecture_demande, need = p.exige || {}, travaille = auTravail(b), out = [], add = (nom, cls, texte, title) => out.push({ nom, cls, texte, title });
  const ctl = p.controles || [], done = ctl.filter((c) => c.etat === 'ok').length, bad = (p.echecs || []).map((c) => c.nom).join(', ');
  if (p.ci === 'ok') add('CI', 'ok', 'Réussie');
  else if (p.ci === 'echec') add('CI', travaille ? 'wait' : 'ko', travaille ? 'En correction' : 'En échec', bad);
  else if (p.ci === 'en_cours') add('CI', 'now', `En cours ${done}/${ctl.length || 2}`, (ctl.find((c) => c.etat === 'en_cours') || {}).nom);
  else add('CI', 'now', 'En attente');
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
  else add('Relecture', 'ok', (r.remarques || []).length ? 'Corrigée' : 'Faite');
  const apres = APERCU && need.rendu && !p.apercu_ouvert; // une installation sans aperçu : ni l'étape, ni rien à regarder avant de fusionner
  if (APERCU && need.rendu) add('Aperçu', p.apercu_ouvert ? 'ok' : 'wait', p.apercu_ouvert ? 'Ouvert' : 'À regarder');
  else if (APERCU) add('Aperçu', p.apercu_ouvert ? 'ok' : 'off', p.apercu_ouvert ? 'Ouvert' : need.invisible ? 'Facultatif' : p.exige ? 'Pas requis' : '—', need.site === false ? 'Rien du site ne change' : '');
  if (merging === p.numero) add('Fusion', 'now', 'En cours');
  else if (p.conflit) add('Fusion', travaille ? 'wait' : 'ko', travaille ? 'En correction' : 'Conflit', 'Conflit avec main');
  else if (mergeable(b) && num(b.a_pousser)) add('Fusion', 'wait', 'À pousser', `${plural(num(b.a_pousser), 'commit')} que GitHub n'a pas`);
  else if (mergeable(b) && travaille) add('Fusion', 'off', "Après l'agent", "Son tour n'est pas fini : cette version va peut-être changer");
  else if (mergeable(b)) add('Fusion', apres ? 'off' : bloquants(b) ? 'wait' : 'ok', apres ? 'Après aperçu' : bloquants(b) ? 'À confirmer' : 'Prête', bloquants(b) ? 'Sa relecture a des points bloquants ouverts' : '');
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
  let h = b.type === 'active' && (!open || p.brouillon) ? '' : agentChip(b); // avant, l'étape « Agent » le dit
  const sous = sessionLive(b) ? num((convOf(b) || {}).nb_sous_agents) : 0;
  if (sous) h += `<span class="chip ok live"><span class="dot"></span>${plural(sous, 'sous-agent')}</span>`;
  if (p && p.fork) h += '<span class="chip ko">Fork</span>';
  if (open) h += riskChip(p);
  else if (p) h += `<span class="chip">PR ${p.etat === 'MERGED' ? 'fusionnée' : 'fermée'}</span>`;
  if (b.non_poussee && open && !p.brouillon) h += `<span class="chip wait">${plural(num(b.a_pousser) || 1, 'commit')} à pousser</span>`; // avant, l'étape « Commits » le dit
  const autres = open ? contributeurs(p) : [], cible = b.tache && b.tache.rejointe && D.branches.find((x) => x.pr && x.pr.numero === b.tache.rejointe);
  if (autres.length) h += `<button class="chip" data-branch="${esc(autres[0].nom)}">${plural(autres.length + 1, 'conversation')}</button>`;
  if (cible) h += `<button class="chip acc" data-branch="${esc(cible.nom)}">Pour la PR #${num(cible.pr.numero)}</button>`;
  if (isPreviewed(b.tete) && !plusieurs()) h += '<span class="chip ko">En aperçu</span>';
  h += warmChip(b);
  return h;
}
const auteurDe = (b) => (b.pr && b.pr.auteur && b.compte !== 'codex' && b.pr.auteur !== (D.depot || '').split('/')[3] ? b.pr.auteur : ''); // le propriétaire du dépôt : ne dit rien
export const ficheMeta = (b) => marque(b.compte) + [b.pr && '#' + num(b.pr.numero), rel(b.date), short(b.nom), livraisonDite(b), auteurDe(b)].filter(Boolean).map(esc).join(' · ');

// Qui la porte, depuis quand et sur quel modèle ; ce qu'elle a consommé (le toucher : la répartition).
function porteHtml(b) {
  const ne = neeLe(b), j = (b.tache || {}).jetons, qui = [ne && age(ne), reelTexte(convOf(b))].filter(Boolean).join(' · ');
  if (!b.compte && !j) return '';
  return `<div class="porte">${marque(b.compte)}<span class="qui"${ne ? ` title="Ouverte ${esc(fullDate(ne))}"` : ''}>${esc(qui)}</span>` +
    (j ? `<button class="conso" data-onglet="details" data-nom="${esc(b.nom)}" title="Jetons neufs : lus une première fois, ou écrits. Le cache relu est à part." aria-label="Consommation : ${sansCout(j) ? '' : `${jetons(neufs(j))} jetons neufs, `}${coutTexte(j)}">${sansCout(j) ? '' : `${jetons(neufs(j))} · `}<b>${coutTexte(j)}</b></button>` : '') + '</div>';
}

export const branchMeta = (b) => [b.pr && '#' + num(b.pr.numero), auteurDe(b), num(b.avance) ? `${plural(num(b.avance), 'commit')}, ${num(b.avance) > 1 ? 'dernier ' : ''}${rel(b.date)}` : 'Aucun commit'].filter(Boolean).map(esc).join(' · ');

// Les erreurs relevées sur la PR (CI, conflit, relecture) : à corriger, en correction, corrigées. Le toucher : la liste.
function bilanHtml(b) {
  const libres = aFaire(b), cours = openOf(b).length - libres.length, relus = ((b.pr && b.pr.relecture && b.pr.relecture.resolues) || []).length, faits = pointsOf(b).filter((x) => x.fait).length + relus;
  const part = (n, cls, mot, title = '') => (n ? `<span class="${cls}"${title ? ` title="${title}"` : ''}>${mot(n)}</span>` : '');
  const h = part(libres.length, blockingOf(libres).length ? 'ko' : 'wait', (n) => `${n} à corriger`) + part(cours, 'now', (n) => `${n} en correction`) +
    part(faits, 'ok', (n) => `${n} corrigé${n > 1 ? 's' : ''}`, relus ? `dont ${relus} relu${relus > 1 ? 's' : ''}` : '');
  return h && b.pr.etat === 'OPEN' ? `<button class="bilan" data-onglet="points" data-nom="${esc(b.nom)}">${h}${ICON.suite}</button>` : '';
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
  const fusion = mergeable(b) && !auTravail(b) && !num(b.a_pousser), bouton = () => btns.push(`<button class="btn ${btns.length ? 'sec' : ''}" data-merge="${name}" data-tete="${esc(b.pr.tete)}">${ICON.merge}Fusionner</button>`);
  if (fusion && !bloquants(b)) bouton();
  if (posable(b)) btns.push(`<button class="btn ${btns.length ? 'sec' : ''}" data-poser="${name}" data-tete="${esc(b.tete)}">${ICON.merge}Poser sur main</button>`);
  if (terminable(b)) btns.push(`<button class="btn sec" data-terminer="${name}">Terminer</button>`);
  if (pts.length && canWrite(b)) btns.push(`<button class="btn ${btns.length ? 'sec' : ''}" data-onglet="points" data-nom="${name}">${ICON.fix}Corriger · ${pts.length}</button>`);
  if (fusion && bloquants(b)) bouton(); // après « Corriger » : possible, pas conseillé
  if (APERCU && b.avance && !b.perimee) btns.push(voirHtml(b.tete, btns.length ? 'sec' : ''));
  // La conversation est toujours à un geste ; le reste de la fiche s'ouvre en touchant la carte.
  btns.push(proprio() && b.tache ? `<button class="btn sec more" data-onglet="conversation" data-nom="${name}" aria-label="Conversation">${ICON.chat}</button>`
    : `<button class="btn sec more" data-onglet="details" data-nom="${name}" aria-label="Détails">${ICON.dots}</button>`);
  return btns.join('');
}

function renderBranches() {
  const active = D.branches.filter((b) => b.type === 'active')
    .sort((a, b) => attendMoi(b) - attendMoi(a) || (b.pr && b.pr.etat === 'OPEN') - (a.pr && a.pr.etat === 'OPEN') || b.date - a.date); // ce qui attend le propriétaire d'abord
  const attendent = active.filter(attendMoi).length;
  const others = D.branches.filter((b) => ['dormante', 'livraison', 'fermee'].includes(b.type));
  let h = `<h2>En cours <small>${active.length || ''}${attendent ? ` · <span class="attend">${attendent > 1 ? `${attendent} t'attendent` : "1 t'attend"}</span>` : ''}</small></h2>`;
  if (!active.length) h += '<div class="card"><div class="empty">Aucune branche en cours</div><div class="actions"><button class="btn" data-act="task">Nouvelle tâche</button></div></div>';
  for (const b of active) {
    h += `<div class="card tap lane${attendMoi(b) ? ' attend' : ''}" style="--lane:${L ? L.color[b.nom] || 'var(--grey)' : 'var(--grey)'}" data-branch="${esc(b.nom)}">
      ${porteHtml(b)}<div class="title">${esc(titleOf(b))}</div>
      <div class="meta">${branchMeta(b)}</div>
      ${descOf(b) ? `<div class="desc">${esc(descOf(b))}</div>` : ''}
      ${branchChips(b) ? `<div class="chips">${branchChips(b)}</div>` : ''}
      ${stepsHtml(b)}${bilanHtml(b)}${voitHtml(b.pr)}
      ${demandeHtml(b)}
      <div class="actions">${cardActions(b)}</div></div>`;
  }
  if (others.length) {
    const kind = { dormante: 'dormante', fermee: 'PR fermée' };
    h += `<details class="others" data-garde="branches"><summary>Autres branches (${others.length})</summary><div class="card" style="padding:0">` +
      others.map((b) => `<div class="line-item" data-branch="${esc(b.nom)}"><div class="grow"><div class="n">${esc(titleOf(b))}</div>
        <div class="m">${b.tache && b.tache.titre || b.pr ? esc(short(b.nom)) + ' · ' : ''}${esc(livraisonDite(b) || kind[b.type])} · ${rel(b.date)}${b.type === 'livraison' ? '' : ` · ${plural(num(b.avance), 'commit')} hors de main`}</div></div>
        ${APERCU ? voirHtml(b.tete, 'sec sm', 'Voir', false) : ''}</div>`).join('') + '</div></details>';
  }
  h += ouvertsHtml();
  const el = $('#encours');
  if (h === renderBranches.html) return; // rien de neuf : ce qu'on touche ou lit ne saute pas
  renderBranches.html = h;
  const ouverts = [...el.querySelectorAll('details[data-garde]')].filter((x) => x.open).map((x) => x.dataset.garde);
  el.innerHTML = h;
  for (const x of el.querySelectorAll('details[data-garde]')) x.open = ouverts.includes(x.dataset.garde);
}
