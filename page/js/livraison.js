// « Livraison » : ce qui part dans une mise à jour du projet, ce qui restera à livrer, et la préparer. Le service essaie chaque choix
// pour de bon (atboard/livraison/) ; la page ne devine ni conflit, ni commit.
import { $, busy, esc, fail, num, toast, unfail } from './base.js';
import { mergeable, proprio } from './branches.js';
import { D } from './etat.js';
import { openSheet } from './fiche.js';
import { BRANCHE, RISK, RISQUE } from './reglages.js';
import { api, post, schedule } from './reseau.js';
import { cap, dayMonth, parseSubj, plural, short } from './textes.js';

let V = null; // la fenêtre ouverte : { etat, exclus, essai, relu, erreur, recap }
let demande = 0; // le dernier essai demandé : une réponse plus ancienne ne compte plus

const ouverte = () => !!(V && $('#livraison'));
const choisis = () => V.etat.elements.filter((e) => !V.exclus.has(e.cle));
const ecartes = () => V.etat.elements.filter((e) => V.exclus.has(e.cle));
const nomDe = (e) => (e.numero ? `#${num(e.numero)}` : 'les commits sans PR');
const titreDe = (e) => (e.numero ? cap(parseSubj(e.titre).text) : `${plural(e.sujets.length, 'commit')} sans PR`);
const liste = (noms) => (noms.length > 1 ? `${noms.slice(0, -1).join(', ')} et ${noms.at(-1)}` : noms[0] || '');

// L'entrée, dans l'en-tête de l'historique : absente si aucun module du projet ne dit ses livraisons.
export function renderLivraison() {
  const b = $('#livrer'), x = D.livraison;
  b.hidden = !(x && proprio());
  if (b.hidden) return;
  b.innerHTML = `Livraison${x.attente ? ` <b>${num(x.attente)}</b>` : ''}`;
  b.setAttribute('aria-label', x.attente == null ? 'Livraison, contenu de la production inconnu' : `Livraison, ${x.attente ? plural(num(x.attente), 'élément') + ' en attente' : 'rien en attente'}`);
}

// Une branche `release/…`, en une ligne : où elle en est, et ce qu'elle porte. Vide pour toute autre branche.
export function livraisonDite(b) {
  if (b.type !== 'livraison') return '';
  const x = b.livraison || {}, prs = x.prs || [], autres = num(x.autres);
  const etat = { production: `en production${(x.composants || []).length ? ` (${liste(x.composants)})` : ''}`, preparee: 'livraison préparée', passee: 'ancienne livraison' }[x.etat] || 'livraison';
  const porte = [...prs.slice(0, 4).map((n) => `#${num(n)}`), ...(prs.length > 4 ? [`${prs.length - 4} PR de plus`] : []), ...(autres ? [`${plural(autres, 'commit')} sans PR`] : [])];
  return porte.length ? `${etat} : ${liste(porte)}` : etat;
}

async function ouvrir() {
  V = null;
  openSheet('<div class="kicker">Production</div><h3 id="sheet-title">Livraison</h3>', '<div id="livraison"><p class="suivi"><span class="tourne"></span>Lecture de la production</p></div>');
  const r = await api('livraison').catch(() => null);
  if (!$('#livraison')) return; // fermée entre-temps
  if (!r || !r.ok || !r.body.livraison) { $('#livraison').innerHTML = '<p class="note">La production ne se lit pas pour l\'instant.</p>'; return fail((r && r.body.erreur) || 'Service injoignable'); }
  V = { etat: r.body.livraison, exclus: new Set() };
  dessiner();
  essayer();
}

// L'état a bougé : ce qui avait été écarté le reste, ce qui est arrivé depuis se montre coché, et tout se relit.
function reprendre(etat, dit) {
  V = { etat, exclus: new Set([...V.exclus].filter((c) => etat.elements.some((e) => e.cle === c && !e.impose))) };
  dessiner();
  essayer();
  fail(cap(dit));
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

function prepareeHtml() {
  const p = V.etat.preparee;
  if (!p || p.livree) return '';
  const s = p.suite || {}, noms = p.part.map(nomDe), suite = s.erreur ? cap(s.erreur) : s.tache ? '' : s.dit || '';
  return `<div class="prep"><b>${p.perimee ? 'Mise à jour préparée, dépassée depuis' : 'Mise à jour préparée, pas encore en production'}</b>
    <small>${p.tout ? `Tout ${BRANCHE}` : esc(cap(liste(noms.slice(0, 6))) + (noms.length > 6 ? ` et ${noms.length - 6} de plus` : ''))} · ${esc(p.commit.slice(0, 7))}</small>
    ${p.perimee ? `<small>${BRANCHE} ou la production ont bougé : elle est à refaire.</small>` : ''}${suite ? `<small>${esc(suite)}</small>` : ''}
    ${s.tache && D.branches.some((b) => b.nom === `tache/${s.tache}`) ? `<button class="btn sec sm" data-branch="tache/${esc(s.tache)}">Voir la tâche</button>` : ''}</div>`;
}

const correctifsHtml = (perdus) => { const c = V.etat.correctifs; return c.length ? `<p class="alerte">${perdus ? 'Sera retiré de la production' : `En production, mais pas dans ${BRANCHE}`} : ${c.slice(0, 5).map((x) => esc(cap(parseSubj(x.sujet).text))).join(' · ')}${c.length > 5 ? ` et ${c.length - 5} de plus` : ''}.${perdus ? ` ${BRANCHE} ne le contient pas.` : ` Livrer tout ${BRANCHE} le retirerait.`}</p>` : ''; };

const POURQUOI = { diverge: `Les composants en production ont divergé : seul tout ${BRANCHE} peut partir.`, git: `Choisir demande git 2.38 sur la machine : ici, seul tout ${BRANCHE} peut partir.` };

function dessiner() {
  const { etat } = V, foyer = (document.activeElement && document.activeElement.dataset.part) || '';
  V.recap = false;
  $('#sheet-title').textContent = 'Livraison';
  const prod = etat.production.map((x) => `<li><span class="dot"></span><b>${esc(x.composant)} ${esc(x.version)}</b> en production depuis le ${dayMonth(x.date)}${x.livre ? '' : ' · contenu inconnu'}</li>`).join('');
  const pretes = D.branches.filter(mergeable);
  $('#livraison').innerHTML = `<ul class="enprod">${prod}</ul>${prepareeHtml()}${etat.pourquoi && POURQUOI[etat.pourquoi] ? `<p class="note">${POURQUOI[etat.pourquoi]}</p>` : ''}
    ${!etat.connu ? `<p class="alerte">Contenu inconnu : la dernière livraison ne dit pas quel commit est vraiment parti. Impossible de lister ce qui reste ; seul tout ${BRANCHE} peut se préparer.</p>`
    : !etat.elements.length ? `<p class="note">Tout ${BRANCHE} est en production.</p>${correctifsHtml(false)}`
      : `${correctifsHtml(false)}${groupe('Part dans cette mise à jour', choisis(), true, 'Rien : coche au moins un élément.')}${groupe('Restera à livrer', ecartes(), false, 'Rien ne reste de côté.')}`}
    ${pretes.length ? `<h4>À fusionner d'abord<small>${pretes.length}</small></h4><div class="parts">${pretes.map((b) => `<button class="part" data-branch="${esc(b.nom)}"><span><b>${esc(cap(parseSubj(b.pr.titre).text))}</b><small>#${num(b.pr.numero)} · ${esc(short(b.nom))} · prête, pas dans ${BRANCHE}</small></span></button>`).join('')}</div>` : ''}`;
  if (foyer) document.querySelectorAll('[data-part]').forEach((x) => { if (x.dataset.part === foyer) x.focus({ preventScroll: true }); });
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

const noms = (elements) => `<ul class="noms">${[...elements].reverse().map((e) => `<li>${e.numero ? `<i>#${num(e.numero)}</i>` : ''}${esc(titreDe(e))}</li>`).join('')}</ul>`;

function recapituler() {
  const { etat, essai } = V, part = choisis(), reste = ecartes(), haut = part.filter((e) => e.risque === 'eleve'), { suite } = etat;
  V.recap = true;
  unfail();
  $('#sheet-title').textContent = suite.bascule ? 'Mettre en production ?' : 'Préparer la mise à jour ?';
  const commit = `<code>${esc(essai.commit.slice(0, 7))}</code>`, quoi = essai.tout ? `la tête de ${BRANCHE} (${commit})` : `la production actuelle plus ce choix (${commit}), poussée sur une branche release/`;
  const apres = suite.bascule ? "Le module du projet met ensuite ce commit en production. C'est ton accord."
    : suite.module ? 'Le module du projet prend ensuite la suite. Rien ne part en production à ce geste.'
      : `Une tâche part ensuite sur ${esc(suite.compte || 'le compte par défaut')} : l'agent prépare tout, puis te demande ton accord juste avant la bascule. Rien ne part en production à ce geste.`;
  $('#livraison').innerHTML = `${!etat.connu ? `<h4>Part</h4><p class="note">Tout ${BRANCHE}. Le contenu actuel de la production est inconnu : la liste de ce qui change ne peut pas être dite.</p>`
    : `<h4>Part<small>${part.length}</small></h4>${noms(part)}<h4>Restera à livrer<small>${reste.length || ''}</small></h4>${reste.length ? noms(reste) : '<p class="note">Rien.</p>'}`}
    ${haut.length ? `<p class="alerte ko"><b>Risque élevé</b> : ${haut.map((e) => `${esc(cap(nomDe(e)))} ${esc(titreDe(e))}`).join(' · ')}</p>` : ''}
    ${essai.tout ? correctifsHtml(true) : ''}
    <h4>Ce qui va se passer</h4><p class="apres">Atboard prépare ${quoi}. ${apres}</p>`;
  $('#sheet-body').scrollTop = 0;
  const geste = suite.bascule ? 'Mettre en production' : 'Préparer la mise à jour';
  $('#sheet-foot').innerHTML = `<div class="actions"><button class="btn sec" data-livrer="retour">Modifier</button><button class="btn${haut.length || suite.bascule ? ' ko' : ''}" data-livrer="preparer">${haut.length ? `Donner mon accord et ${geste[0].toLowerCase()}${geste.slice(1)}` : geste}</button></div>`;
}

async function preparer(btn) {
  const { etat, essai } = V, choix = choisis(), accord = choix.some((e) => e.risque === 'eleve');
  const r = await busy(btn, 'Préparation', () => post('livraison-preparer', { choix: choix.map((e) => e.cle), marque: etat.marque, commit: essai.commit, t: essai.t, accord }).catch(() => null));
  if (!ouverte()) return r && r.ok ? toast('Mise à jour préparée') : toast(`Pas préparée : ${(r && r.body.erreur) || 'service injoignable'}`);
  if (r && r.status === 409 && r.body.livraison) return reprendre(r.body.livraison, r.body.erreur);
  if (!r || !r.ok) return fail(`Pas préparée : ${(r && r.body.erreur) || 'service injoignable'}`);
  const s = r.body.suite || {};
  $('#sheet-title').textContent = 'Mise à jour préparée';
  $('#livraison').innerHTML = `<ul class="checks"><li>Commit<b>${esc(r.body.commit.slice(0, 7))}</b></li>${r.body.branche ? `<li>Branche<b>${esc(r.body.branche)}</b></li>` : ''}</ul>
    <p class="${s.erreur ? 'alerte ko' : 'apres'}">${s.erreur ? esc(cap(s.erreur)) : s.tache ? "Une tâche s'en occupe. Elle te demandera ton accord avant la bascule." : esc(s.dit || 'Le module du projet a pris la suite.')}</p>`;
  $('#sheet-foot').innerHTML = `<div class="actions">${s.erreur ? '<button class="btn" data-livrer="preparer">Réessayer</button>' : '<button class="btn" data-close>Terminé</button>'}</div>`;
  schedule(1500);
}

export function livrer(el) {
  const geste = el.dataset.livrer;
  if (geste === 'ouvrir') return ouvrir();
  if (!ouverte()) return;
  if (geste === 'recap') return recapituler();
  if (geste === 'preparer') return preparer(el);
  if (geste === 'essayer') return essayer();
  if (geste === 'inclure') V.essai.conflit.inclure.forEach((c) => V.exclus.delete(c));
  if (geste === 'ecarter') V.exclus.add(V.essai.conflit.cle);
  dessiner();
  essayer(); // « Modifier » aussi : l'heure de l'accord repart de ce qui se relit
}

document.addEventListener('change', (e) => {
  const cle = e.target.dataset && e.target.dataset.part;
  if (!cle || !ouverte()) return;
  if (e.target.checked) V.exclus.delete(cle); else V.exclus.add(cle);
  dessiner();
  essayer();
});
