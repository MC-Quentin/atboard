// « Livraison » : ce qui part dans une mise à jour du projet, ce qui restera à livrer, et la préparer. Le service essaie chaque choix
// pour de bon (atboard/livraison/) ; la page ne devine ni conflit, ni commit.
import { lienDe } from './adresse.js';
import { $, busy, esc, fail, num, toast, unfail } from './base.js';
import { mergeable, posable } from './branches.js';
import { controlesHtml, reservesDe } from './controles.js';
import { D } from './etat.js';
import { openSheet } from './fiche.js';
import { aller, remplacer } from './parcours.js';
import { BRANCHE, RISK, RISQUE } from './reglages.js';
import { api, post, schedule } from './reseau.js';
import { cap, dayMonth, parseSubj, plural, rel, short } from './textes.js';

let V = null; // la fenêtre ouverte : { etat, exclus, essai, relu, erreur, recap, sur : les composants à atteindre }
let demande = 0; // le dernier essai demandé : une réponse plus ancienne ne compte plus
let releve = null; // la prochaine relecture d'une livraison en route

const ouverte = () => !!(V && $('#livraison'));
const choisis = () => V.etat.elements.filter((e) => !V.exclus.has(e.cle));
const ecartes = () => V.etat.elements.filter((e) => V.exclus.has(e.cle));
const nomDe = (e) => (e.numero ? `#${num(e.numero)}` : 'les commits sans PR');
const titreDe = (e) => (e.numero ? cap(parseSubj(e.titre).text) : `${plural(e.sujets.length, 'commit')} sans PR`);
const liste = (noms) => (noms.length > 1 ? `${noms.slice(0, -1).join(', ')} et ${noms.at(-1)}` : noms[0] || '');

// L'entrée, dans le repère de l'historique (miseajour.js) : une livraison en route y passe avant le compte de ce qui attend. Vide quand
// c'est ce compte qui se dit.
const EN_TETE = { accord: ['wait', 'ton accord'], en_cours: ['acc', 'en cours'], partielle: ['wait', 'en partie'], echouee: ['ko', 'échouée'] };
const EN_TETE_RETOUR = { en_cours: ['acc', 'retour en cours'], echouee: ['ko', 'retour échoué'] };
export function livraisonHtml(x) {
  const { etat, genre } = x.operation || {}, [cls, mot] = (genre && EN_TETE_RETOUR[etat]) || EN_TETE[etat] || (x.attente == null ? ['wait', 'contenu inconnu'] : x.attente ? [] : ['', 'à jour']);
  if (!mot) return '';
  const entier = `Livraison, ${EN_TETE[etat] ? etatDe(etat, genre)[1].toLowerCase() : x.attente == null ? 'contenu de la production inconnu' : 'rien en attente'}`;
  return `<button class="chip ${cls}" data-livrer="ouvrir" title="${entier}" aria-label="${entier}">Livraison · ${mot}</button>`;
}

// Une branche `release/…`, en une ligne : où elle en est, et ce qu'elle porte. Vide pour toute autre branche.
export function livraisonDite(b) {
  if (b.type !== 'livraison') return '';
  const x = b.livraison || {}, prs = x.prs || [], autres = num(x.autres);
  const etat = { production: `en production${(x.composants || []).length ? ` (${liste(x.composants)})` : ''}`, preparee: 'livraison préparée', passee: 'ancienne livraison' }[x.etat] || 'livraison';
  const porte = [...prs.slice(0, 4).map((n) => `#${num(n)}`), ...(prs.length > 4 ? [`${prs.length - 4} PR de plus`] : []), ...(autres ? [`${plural(autres, 'commit')} sans PR`] : [])];
  return porte.length ? `${etat} : ${liste(porte)}` : etat;
}

export function ouvrirLivraison() {
  V = null;
  return aller(montrerLivraison, lienDe('livraison'));
}

const fenetre = () => openSheet('<div class="kicker">Production</div><h3 id="sheet-title">Livraison</h3>', '<div id="livraison"><p class="suivi"><span class="tourne"></span>Lecture de la production</p></div>');

async function montrerLivraison() {
  fenetre();
  if (V && !V.partie) { dessiner(); return essayer(); } // revenu du récapitulatif : le choix est resté ; l'heure de l'accord repart de ce qui se relit
  V = null;
  const r = await api('livraison').catch(() => null);
  if (!$('#livraison')) return; // fermée entre-temps
  if (!r || !r.ok || !r.body.livraison) { $('#livraison').innerHTML = '<p class="note">La production ne se lit pas pour l\'instant.</p>'; return fail((r && r.body.erreur) || 'Service injoignable'); }
  V = { etat: r.body.livraison, exclus: new Set() };
  dessiner();
  essayer();
}

// Un retour en arrière vient de partir, ou n'est pas parti (retour.js) : la fenêtre prend la place de la sienne, et dit où il en est.
export function reprendreLivraison(etat, dit) {
  V = { etat, exclus: V ? V.exclus : new Set() };
  remplacer(montrerLivraison, lienDe('livraison'));
  if (dit) fail(cap(dit));
}

// Une livraison en route avance sans la page : ses cartes se relisent sur place, sans toucher au choix en cours ni à ce qui est déplié.
function suivre() {
  const vives = (V.etat.operations || []).map((o) => o.etat);
  clearTimeout(releve);
  if (vives.includes('en_cours') || vives.includes('preparation')) releve = setTimeout(relever, vives.includes('en_cours') ? 4000 : 15000);
}

async function relever() {
  const v = V;
  if (!ouverte() || v.recap || v.partie) return; // l'étape du choix, redessinée au retour, reprend le suivi
  if (document.hidden) { suivre(); return; }
  const r = await api('livraison').catch(() => null);
  const etat = r && r.ok && r.body.livraison, ici = $('#operations');
  if (v !== V || !ouverte() || v.recap || v.partie || !ici) return;
  if (etat && etat.marque !== v.etat.marque) { reprendre(etat); return; } // la production a changé : tout se relit
  if (etat) {
    v.etat = etat;
    const html = operationsHtml();
    if (html !== v.cartes) {
      const plis = [...ici.querySelectorAll('details')].map((d) => d.open);
      ici.innerHTML = v.cartes = html;
      const neufs = [...ici.querySelectorAll('details')];
      if (neufs.length === plis.length) neufs.forEach((d, i) => { d.open = plis[i]; });
    }
  }
  suivre();
}

// L'état a bougé : ce qui avait été écarté le reste, ce qui est arrivé depuis se montre coché, et tout se relit.
function reprendre(etat, dit) {
  V = { etat, exclus: new Set([...V.exclus].filter((c) => etat.elements.some((e) => e.cle === c && !e.impose))) };
  dessiner();
  essayer();
  if (dit) fail(cap(dit)); else unfail();
}

async function essayer() {
  const n = ++demande, choix = choisis().map((e) => e.cle);
  V.essai = null;
  V.erreur = '';
  pied();
  if (V.etat.connu && !choix.length) return;
  const r = await post('livraison-essai', { choix, marque: V.etat.marque }).catch(() => null);
  if (n !== demande || !ouverte()) return;
  if (r && r.status === 409 && r.body.livraison) return reprendre(r.body.livraison, r.body.erreur);
  if (r && r.ok) V.essai = r.body; else V.erreur = (r && r.body.erreur) || 'service injoignable';
  pied();
}

const risqueHtml = (e) => { const r = RISQUE && RISK[e.risque]; return r && e.risque !== 'faible' ? `<span class="chip ${r[0]}">${r[1]}</span>` : ''; };

function ligne(e, coche) {
  const partiel = V.etat.partiel, ou = e.manque.length < V.etat.production.length ? `pas encore sur ${esc(liste(e.manque))}` : '';
  const detail = [e.numero ? `#${num(e.numero)}` : esc(e.sujets.slice(-2).reverse().map((s) => cap(parseSubj(s).text)).join(' · ')), dayMonth(e.date), ou].filter(Boolean).join(' · ');
  return `<label class="part"><input type="checkbox" data-part="${esc(e.cle)}"${coche ? ' checked' : ''}${e.impose || !partiel ? ' disabled' : ''}>
    <span><b>${esc(titreDe(e))}</b><small>${detail}</small>${risqueHtml(e)}</span></label>`;
}

const groupe = (titre, elements, coche, vide) => `<h4>${titre}<small>${elements.length || ''}</small></h4>${elements.length ? `<div class="parts">${[...elements].reverse().map((e) => ligne(e, coche)).join('')}</div>` : `<p class="note">${vide}</p>`}`;

// Une livraison du registre : où elle en est, ce qui part, chaque composant à part, et ce que tu peux y faire.
const ETATS = { preparation: ['acc', 'En préparation'], accord: ['wait', 'Attend ton accord'], en_cours: ['acc', 'En cours'], reussie: ['ok', 'Réussie'], partielle: ['wait', 'En partie livrée'], echouee: ['ko', 'Échouée'], retour: ['wait', 'Revenue en arrière'], abandonnee: ['', 'Abandonnée'] };
const FINIES = ['reussie', 'echouee', 'retour', 'abandonnee'];
const ETATS_RETOUR = { en_cours: ['acc', 'Retour en cours'], reussie: ['ok', 'Retour réussi'], echouee: ['ko', 'Retour échoué'], retour: ['wait', 'Retour annulé'] };
export const etatDe = (x, genre) => (genre === 'retour' && ETATS_RETOUR[x]) || ETATS[x] || ['', String(x)];
// Ce qui a été vérifié d'elle et de chaque PR qu'elle porte ; ouvert quand elle attend l'accord, replié ensuite.
function verifieHtml(o) {
  const liste = o.verifications || [], manque = reservesDe(liste);
  return liste.length ? `<details class="verifie"${o.etat === 'accord' ? ' open' : ''}><summary>${manque.length ? `Réserves : ${esc(manque.join(', '))}` : o.genre ? 'Ce qui a été vérifié' : 'Tout est vérifié'}</summary><ul class="checks">${controlesHtml(liste)}</ul></details>` : '';
}

function contenuDe(o) {
  if (o.genre === 'retour') return `${liste(o.composants.map((c) => c.nom))} revient à ${(o.vers || {}).version || o.commit.slice(0, 7)}`;
  const dits = o.part.map((e) => (e.numero ? `#${num(e.numero)}` : 'des commits sans PR'));
  return o.tout ? `Tout ${BRANCHE}` : dits.length ? cap(liste(dits.slice(0, 6))) + (dits.length > 6 ? ` et ${dits.length - 6} de plus` : '') : 'Livraison faite sans passer par la page';
}

const identiteHtml = (x) => (x && x.identite ? `<small>Identité : <code>${esc(x.identite)}</code></small>` : '');
const apresEchec = (c) => (c.intacte ? ', production intacte' : ', ce qui tourne n\'est pas sûr');
function revenuHtml(c) { // le composant d'un retour en arrière demandé depuis la page
  const r = c.retour || {}, dit = { reussie: 'tourne de nouveau', echouee: `n'est pas revenu${apresEchec(c)}`, retour: `n'est pas revenu : ${esc(r.version || (r.vers || '').slice(0, 7) || 'la version en place')} tourne toujours` }[c.etat];
  return `<b>${esc(c.nom)}${c.etat === 'reussie' && c.version ? ` ${esc(c.version)}` : ''}</b> ${dit || etatDe(c.etat, 'retour')[1].toLowerCase()}`;
}

function composantHtml(c, genre) {
  const [cls, dit] = etatDe(c.etat), r = c.retour, fin = `${c.message ? `<small>${esc(cap(c.message))}</small>` : ''}${identiteHtml(c.etat === 'retour' ? r : c.etat === 'reussie' ? c : null)}</span></li>`;
  if (genre === 'retour') return `<li class="${cls}"><span class="dot"></span><span>${revenuHtml(c)}${fin}`;
  const plus = c.etat === 'retour' && r ? ` : ${esc(r.version || (r.vers ? r.vers.slice(0, 7) : 'version inconnue'))} tourne de nouveau` : c.etat === 'echouee' ? apresEchec(c) : '';
  return `<li class="${cls}"><span class="dot"></span><span><b>${esc(c.nom)}${c.version && c.etat === 'reussie' ? ` ${esc(c.version)}` : ''}</b> ${dit.toLowerCase()}${plus}${fin}`;
}

function gestesDe(o) {
  const b = D.branches.find((x) => o.tache && x.tache && x.tache.nom === o.tache), h = [];
  if (o.a_basculer && !o.depassee) h.push(`<button class="btn" data-livrer="accord" data-op="${esc(o.id)}">Mettre en production</button>`);
  if (b && o.reste && o.reste.geste === 'poser' && posable(b)) h.push(`<button class="btn sm" data-poser="${esc(b.nom)}" data-tete="${esc(b.tete)}">Poser sur ${BRANCHE}</button>`);
  if (b) h.push(`<button class="btn sec sm" data-branch="${esc(b.nom)}">Voir la tâche</button>`);
  if (o.journal) h.push(`<button class="btn sec sm" data-retour="journal" data-op="${esc(o.id)}">Journal</button>`);
  return h.length ? `<div class="actions">${h.join('')}</div>` : '';
}

function operationHtml(o) {
  const [cls, dit] = etatDe(o.etat, o.genre), finie = FINIES.includes(o.etat);
  const accord = o.accord ? `accord : ${esc(o.accord.par)}, ${rel(o.accord.t)}` : ['preparation', 'accord'].includes(o.etat) ? '' : 'accord non noté';
  return `<div class="op"><div class="haut"><span class="chip ${cls}">${dit}</span><small>${rel(o.maj)}</small></div>
    <b>${esc(contenuDe(o))}</b><small>${[`<code>${esc(o.commit.slice(0, 7))}</code>`, accord].filter(Boolean).join(' · ')}</small>
    <ul class="composants">${o.composants.map((c) => composantHtml(c, o.genre)).join('')}</ul>
    ${verifieHtml(o)}
    ${o.dit && !finie ? `<small${o.refus ? ' class="ko"' : ''}>${esc(cap(o.dit))}</small>` : ''}
    ${o.depassee ? `<small>${esc(cap(o.depassee))} depuis : elle est à refaire.</small>` : ''}
    ${o.reste ? `<small>Sa tâche reste ouverte : ${esc(o.reste.pourquoi)}.</small>` : ''}${gestesDe(o)}</div>`;
}

function operationsHtml() {
  const { operations: ops = [], illisible } = V.etat, vives = ops.filter((o) => !FINIES.includes(o.etat) || o.reste || o === ops[0] && o.etat !== 'reussie'), passees = ops.filter((o) => !vives.includes(o));
  return `${illisible ? `<p class="alerte ko">${esc(cap(illisible))}. Rien n'y est écrit tant qu'il n'est pas réparé.</p>` : ''}${vives.map(operationHtml).join('')}
    ${passees.length ? `<details class="others"><summary>Dernières livraisons (${passees.length})</summary>${passees.map(operationHtml).join('')}</details>` : ''}`;
}

// Sur la carte de sa tâche : où en est la livraison, et ce qui empêche de ranger la tâche.
export function livraisonChip(b) {
  const x = (b.tache && b.tache.livraison) || {};
  if (!x.etat) return '';
  const [cls, dit] = etatDe(x.etat);
  return `<button class="chip ${cls}" data-livrer="ouvrir">Livraison · ${dit.toLowerCase()}</button>${x.reste ? `<span class="chip wait">${esc(cap(x.reste.pourquoi))}</span>` : ''}`;
}

// La même, dite sur une ligne quand sa tâche est finie (cartes.js).
export function livraisonFinie(b) {
  const x = (b.tache && b.tache.livraison) || {};
  return x.etat ? `Livraison ${etatDe(x.etat)[1].toLowerCase()}` : '';
}

const correctifsHtml = (perdus) => { const c = V.etat.correctifs; return c.length ? `<p class="alerte">${perdus ? 'Sera retiré de la production' : `En production, mais pas dans ${BRANCHE}`} : ${c.slice(0, 5).map((x) => esc(cap(parseSubj(x.sujet).text))).join(' · ')}${c.length > 5 ? ` et ${c.length - 5} de plus` : ''}.${perdus ? ` ${BRANCHE} ne le contient pas.` : ` Livrer tout ${BRANCHE} le retirerait.`}</p>` : ''; };

const POURQUOI = { diverge: `Les composants en production ont divergé : seul tout ${BRANCHE} peut partir.`, git: `Choisir demande git 2.38 sur la machine : ici, seul tout ${BRANCHE} peut partir.` };

function dessiner() {
  const { etat } = V, foyer = (document.activeElement && document.activeElement.dataset.part) || '';
  V.recap = false;
  $('#sheet-title').textContent = 'Livraison';
  const revenir = (x) => (etat.suite.retour ? `<button class="btn sec sm" data-retour="voir" data-composant="${esc(x.composant)}" aria-label="Revenir en arrière : ${esc(x.composant)}">Revenir en arrière</button>` : '');
  const prod = etat.production.map((x) => `<li>${x.doute ? `<span class="dot doute"></span><span><b>${esc(x.composant)}</b> · contenu inconnu</span>`
    : `<span class="dot"></span><span><b>${esc(x.composant)} ${esc(x.version)}</b> en production depuis le ${dayMonth(x.date)}${x.livre ? '' : ' · contenu inconnu'}</span>`}${revenir(x)}</li>`).join('');
  const doutes = etat.production.filter((x) => x.doute);
  const pretes = D.branches.filter(mergeable);
  $('#livraison').innerHTML = `<ul class="enprod">${prod}</ul><div id="operations">${V.cartes = operationsHtml()}</div>${etat.pourquoi && POURQUOI[etat.pourquoi] ? `<p class="note">${POURQUOI[etat.pourquoi]}</p>` : ''}
    ${!etat.connu ? `<p class="alerte">Contenu inconnu : ${doutes.length ? `${doutes.map((x) => `${esc(x.composant)}, ${esc(x.doute)}`).join(' ; ')}. Noter ce qui tourne vraiment le règle (atboard livraison noter)` : 'la dernière livraison ne dit pas quel commit est vraiment parti'}. Impossible de lister ce qui reste ; seul tout ${BRANCHE} peut se préparer.</p>`
    : !etat.elements.length ? `<p class="note">Tout ${BRANCHE} est en production.</p>${correctifsHtml(false)}`
      : `${correctifsHtml(false)}${groupe('Part dans cette mise à jour', choisis(), true, 'Rien : coche au moins un élément.')}${groupe('Restera à livrer', ecartes(), false, 'Rien ne reste de côté.')}`}
    ${pretes.length ? `<h4>À fusionner d'abord<small>${pretes.length}</small></h4><div class="parts">${pretes.map((b) => `<button class="part" data-branch="${esc(b.nom)}"><span><b>${esc(cap(parseSubj(b.pr.titre).text))}</b><small>#${num(b.pr.numero)} · ${esc(short(b.nom))} · prête, pas dans ${BRANCHE}</small></span></button>`).join('')}</div>` : ''}`;
  if (foyer) document.querySelectorAll('[data-part]').forEach((x) => { if (x.dataset.part === foyer) x.focus({ preventScroll: true }); });
  suivre();
  pied();
}

function conflitHtml(c) {
  const de = V.etat.elements.find((e) => e.cle === c.cle), avec = c.inclure.map((k) => V.etat.elements.find((e) => e.cle === k));
  return `<div class="bloque" role="alert"><b>${esc(cap(nomDe(de)))} ne s'applique pas ${avec.length ? `sans ${esc(liste(avec.map(nomDe)))}` : 'sur la production actuelle'}</b>
    <small>Conflit dans ${esc(liste(c.fichiers.slice(0, 2)))}${c.fichiers.length > 2 ? '…' : ''}</small>
    <div class="actions">${avec.length ? `<button class="btn" data-livrer="inclure">Inclure aussi ${esc(avec.length > 3 ? plural(avec.length, 'élément') : liste(avec.map(nomDe)))}</button>` : ''}<button class="btn sec" data-livrer="ecarter">Laisser ${esc(nomDe(de))} de côté</button></div></div>`;
}

function pied() {
  if (!ouverte() || V.recap) return;
  const { etat, essai } = V, rien = etat.connu && !etat.elements.length, n = choisis().length;
  if (rien) { $('#sheet-foot').innerHTML = ''; return; }
  if (essai && essai.conflit) { $('#sheet-foot').innerHTML = conflitHtml(essai.conflit); return; }
  const texte = !etat.connu ? `Continuer avec tout ${BRANCHE}` : n === etat.elements.length ? `Continuer avec tout (${n})` : `Continuer avec ${n} sur ${etat.elements.length}`;
  $('#sheet-foot').innerHTML = `<div class="actions">${V.erreur ? `<p class="note">${esc(cap(V.erreur))}</p><button class="btn" data-livrer="essayer">Réessayer</button>`
    : `<button class="btn" data-livrer="recap"${essai ? '' : ' disabled'}>${!essai && (n || !etat.connu) ? `<span class="tourne"></span>Vérification` : texte}</button>`}</div>`;
}

// Les composants que cette mise à jour doit atteindre : ceux à qui manque quelque chose de ce qui part ; le propriétaire peut en laisser un.
function viser() {
  const tous = V.etat.production.map((x) => x.composant), manquent = tous.filter((c) => !V.etat.connu || choisis().some((e) => e.manque.includes(c)));
  V.sur ??= new Set(manquent.length ? manquent : tous);
  return tous;
}

const surHtml = (tous) => `<h4>Sur quels composants</h4><div class="parts">${tous.map((c) => `<label class="part"><input type="checkbox" data-sur="${esc(c)}"${V.sur.has(c) ? ' checked' : ''}><span><b>${esc(c)}</b></span></label>`).join('')}</div>`;

const noms = (elements) => `<ul class="noms">${[...elements].reverse().map((e) => `<li>${e.numero ? `<i>#${num(e.numero)}</i>` : ''}${esc(titreDe(e))}</li>`).join('')}</ul>`;

// Une étape de plus dans la même fenêtre : « Retour » rend le choix tel qu'on l'avait laissé.
const etape = (dessinerLa) => aller(() => { if (!V || V.partie) return false; fenetre(); return dessinerLa(); });

function recapituler() {
  if (!V.essai) return false; // il se refait : à la fenêtre du choix de le dire
  const { etat, essai } = V, part = choisis(), reste = ecartes(), haut = part.filter((e) => e.risque === 'eleve'), { suite } = etat, tous = viser();
  V.recap = true;
  unfail();
  $('#sheet-title').textContent = suite.bascule ? 'Mettre en production ?' : 'Préparer la mise à jour ?';
  const commit = `<code>${esc(essai.commit.slice(0, 7))}</code>`, quoi = essai.tout ? `la tête de ${BRANCHE} (${commit})` : `la production actuelle plus ce choix (${commit}), poussée sur une branche release/`;
  const apres = suite.bascule ? "Le module du projet met ensuite ce commit en production. C'est ton accord."
    : suite.accord ? 'Le module du projet construit et contrôle ce commit, sans agent. La page te demandera ton accord quand il sera prêt : rien ne part en production à ce geste.'
    : suite.module ? 'Le module du projet prend ensuite la suite. Rien ne part en production à ce geste.'
      : `Une tâche part ensuite sur ${esc(suite.compte || 'le compte par défaut')} : l'agent prépare tout, puis te demande ton accord juste avant la bascule. Rien ne part en production à ce geste.`;
  $('#livraison').innerHTML = `${!etat.connu ? `<h4>Part</h4><p class="note">Tout ${BRANCHE}. Le contenu actuel de la production est inconnu : la liste de ce qui change ne peut pas être dite.</p>`
    : `<h4>Part<small>${part.length}</small></h4>${noms(part)}<h4>Restera à livrer<small>${reste.length || ''}</small></h4>${reste.length ? noms(reste) : '<p class="note">Rien.</p>'}`}
    ${haut.length ? `<p class="alerte ko"><b>Risque élevé</b> : ${haut.map((e) => `${esc(cap(nomDe(e)))} ${esc(titreDe(e))}`).join(' · ')}</p>` : ''}
    ${essai.tout ? correctifsHtml(true) : ''}
    ${tous.length > 1 ? surHtml(tous) : ''}
    <h4>Ce qui va se passer</h4><p class="apres">Atboard prépare ${quoi}. ${apres}</p>`;
  $('#sheet-body').scrollTop = 0;
  const geste = suite.bascule ? 'Mettre en production' : 'Préparer la mise à jour';
  $('#sheet-foot').innerHTML = `<div class="actions"><button class="btn${haut.length || suite.bascule ? ' ko' : ''}" data-livrer="preparer"${V.sur.size ? '' : ' disabled'}>${haut.length ? `Donner mon accord et ${geste[0].toLowerCase()}${geste.slice(1)}` : geste}</button></div>`;
}

async function preparer(btn) {
  const { etat, essai } = V, choix = choisis(), accord = choix.some((e) => e.risque === 'eleve');
  const r = await busy(btn, 'Préparation', () => post('livraison-preparer', { choix: choix.map((e) => e.cle), marque: etat.marque, commit: essai.commit, t: essai.t, accord, ...(etat.production.length > 1 ? { composants: [...V.sur] } : {}) }).catch(() => null));
  if (!ouverte()) return r && r.ok ? toast('Mise à jour préparée') : toast(`Pas préparée : ${(r && r.body.erreur) || 'service injoignable'}`);
  if (r && r.status === 409 && r.body.livraison) return reprendre(r.body.livraison, r.body.erreur);
  if (!r || !r.ok) return fail(`Pas préparée : ${(r && r.body.erreur) || 'service injoignable'}`);
  const s = r.body.suite || {};
  V.partie = !s.erreur;
  $('#sheet-title').textContent = 'Mise à jour préparée';
  $('#livraison').innerHTML = `<ul class="checks"><li>Commit<b>${esc(r.body.commit.slice(0, 7))}</b></li>${r.body.branche ? `<li>Branche<b>${esc(r.body.branche)}</b></li>` : ''}</ul>
    <p class="${s.erreur ? 'alerte ko' : 'apres'}">${s.erreur ? esc(cap(s.erreur)) : s.tache ? "Une tâche s'en occupe. Elle te demandera ton accord avant la bascule." : esc(s.dit || 'Le module du projet a pris la suite.')}${!s.erreur && etat.suite.accord ? ' La page te demandera ton accord avant la mise en production.' : ''}</p>`;
  $('#sheet-foot').innerHTML = `<div class="actions">${s.erreur ? '<button class="btn" data-livrer="preparer">Réessayer</button>' : '<button class="btn" data-close>Terminé</button>'}</div>`;
  schedule(1500);
}

// « Mettre en production » : ce que le module du projet a préparé et contrôlé, relu une dernière fois avant l'accord.
function relire(id) {
  const o = V.etat.operations.find((x) => x.id === id), rates = o ? o.controles.filter((c) => !c.ok) : [];
  if (!o) return;
  V.recap = true;
  unfail();
  $('#sheet-title').textContent = 'Mettre en production ?';
  $('#livraison').innerHTML = `<h4>Part</h4><p class="apres">${esc(contenuDe(o))} (<code>${esc(o.commit.slice(0, 7))}</code>)</p><h4>Sur</h4><p class="apres">${esc(liste(o.prets))}</p>
    <h4>Ce qui a été vérifié</h4><ul class="checks">${controlesHtml(o.verifications, ['accord'])}</ul>
    ${rates.length ? `<p class="alerte ko">${plural(rates.length, 'contrôle')} en échec.</p>` : ''}
    <h4>Ce qui va se passer</h4><p class="apres">Le module du projet met ce commit en production, sans agent, puis dit ici si c'est réussi. C'est ton accord.</p>`;
  $('#sheet-body').scrollTop = 0;
  $('#sheet-foot').innerHTML = `<div class="actions"><button class="btn ko" data-livrer="accorder" data-op="${esc(o.id)}">Donner mon accord et mettre en production</button></div>`;
}

async function accorder(btn) {
  const o = V.etat.operations.find((x) => x.id === btn.dataset.op);
  const r = await busy(btn, 'Envoi', () => post('livraison-accord', { id: o.id, maj: o.maj, t: V.etat.t, accord: true }).catch(() => null));
  schedule(1500);
  if (!ouverte()) return toast(r && r.ok ? 'Mise en production lancée' : `Rien n'est parti : ${(r && r.body.erreur) || 'service injoignable'}`);
  if (r && r.body.livraison) { reprendre(r.body.livraison, r.ok ? '' : r.body.erreur); return r.ok ? toast(r.body.dit || 'Mise en production lancée') : undefined; }
  return fail(`Pas de réponse sûre : ${(r && r.body.erreur) || 'service injoignable'}. Rouvre la fenêtre pour voir où elle en est.`);
}

export function livrer(el) {
  const geste = el.dataset.livrer;
  if (geste === 'ouvrir') return ouvrirLivraison();
  if (!ouverte()) return;
  if (geste === 'recap') return etape(recapituler);
  if (geste === 'preparer') return preparer(el);
  if (geste === 'accord') { const { op } = el.dataset; return etape(() => relire(op)); }
  if (geste === 'accorder') return accorder(el);
  if (geste === 'essayer') return essayer();
  if (geste === 'inclure') V.essai.conflit.inclure.forEach((c) => V.exclus.delete(c));
  if (geste === 'ecarter') V.exclus.add(V.essai.conflit.cle);
  dessiner();
  essayer();
}

document.addEventListener('change', (e) => {
  const { part: cle, sur } = e.target.dataset || {};
  if (!(cle || sur) || !ouverte()) return;
  if (sur) {
    if (e.target.checked) V.sur.add(sur); else V.sur.delete(sur);
    $('[data-livrer="preparer"]').disabled = !V.sur.size;
    return;
  }
  V.sur = null; // ce qui part change : les composants à atteindre aussi
  if (e.target.checked) V.exclus.delete(cle); else V.exclus.add(cle);
  dessiner();
  essayer();
});
