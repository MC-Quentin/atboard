// Ce qui tourne sur la machine : son carré, et ce qu'il déroule.
import { renderAgents } from './bandeau.js';
import { $, esc, num } from './base.js';
import { apercus, branchByName, plusieurs } from './branches.js';
import { replierCompte } from './comptes.js';
import { marque, neufs, usageHtml } from './conso.js';
import { ICON } from './icones.js';
import { APERCU, NOM_MACHINE, cle, vers } from './reglages.js';
import { duree, jetons, rel, taille, titleOf, virgule } from './textes.js';

// Un service à part (traitements.py), lu sans attendre le reste : pendant une saturation, il répond quand l'arbre tarde.
const MACHINE = { calme: ['ok', 'Calme'], chargee: ['wait', 'Chargée'], saturee: ['ko', 'Saturée'] };
const CAUSE = { plafond_agents: 'Agents au plafond', memoire: 'Mémoire', processeur: 'Processeur' };
const RESULTAT = { ok: ['ok', '✓', 'Réussi'], echec: ['ko', '✗', 'En échec'], memoire: ['ko', '✗', 'Arrêté, mémoire insuffisante'], coupe: ['', '–', 'Interrompu'], vide: ['', '–', 'Aucun test lancé'] };
const SOUS_VERROU = ['build', 'types', 'tests', 'lint']; // ce qui devrait passer l'un après l'autre
let T = null, manques = 0, tTimer = null, deroule = localStorage.getItem(cle('versions-machine')) === '1';
export const seul = () => $('#content').hidden; // l'arbre n'est pas là : la machine s'affiche seule, déroulée
export const machineOuverte = () => deroule || seul();
let jetonsDe = null; // la tâche dont la barre est ouverte

export async function refreshTraitements() {
  clearTimeout(tTimer);
  if (document.hidden) return;
  if (T && vieux()) renderAgents(); // retour sur la page : un état ancien ne passe pas pour celui de maintenant
  const r = await fetch(vers('/traitements.json'), { cache: 'no-store', signal: AbortSignal.timeout(8000) }).then((x) => (x.ok ? x.json() : null)).catch(() => null);
  if (r && r.v === 1) { T = { ...r, recu: Date.now() }; manques = 0; } else if (++manques > 1) T = null;
  renderAgents();
  clearTimeout(tTimer);
  tTimer = setTimeout(refreshTraitements, deroule || seul() || manques ? 3000 : !T || T.machine.etat !== 'calme' ? 5000 : 10000);
}

// L'heure de la machine, sans celle de l'appareil : l'âge d'une réponse se compte depuis son arrivée.
const ageReponse = () => (Date.now() - T.recu) / 1000;
const maintenant = () => T.t + ageReponse();
const vieux = () => ageReponse() > 30;

export function machineTile() {
  const open = machineOuverte(), fleche = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg>';
  const m = T && !vieux() && T.machine, [cls, nom] = (m && MACHINE[m.etat]) || ['', '—'];
  if (!T && !manques) return ''; // pas encore lue
  const w = m ? `<span class="w">${Math.round(100 * (1 - m.dispo_mo / m.memoire_mo))}\u202f%</span>` : '';
  const s = m && m.agents_mo ? `${virgule(m.agents_mo / 1024)}/${Math.round((m.agents_frein_mo || 0) / 1024)} Go` : m ? 'mémoire' : 'inconnue';
  return `<button class="agent vps ${cls}" data-act="machine" aria-expanded="${open}" aria-controls="machine"><span class="k"><span class="dot"></span><span class="nom">${esc(NOM_MACHINE)}</span>${w}</span><span class="v">${nom}</span><span class="s">${s}${fleche}</span></button>`;
}

function ligneHtml(x, now, fini) {
  const tag = x.verrou === false && SOUS_VERROU.includes(x.genre) ? '<span class="tag ver">hors verrou</span>' : '';
  const [c, signe, dit] = RESULTAT[x.resultat] || ['', '·', 'Terminé'];
  const nom = fini ? `<span class="res ${c}" title="${dit}" aria-label="${dit}">${signe}</span>${esc(x.nom)}${x.resultat === 'vide' ? ' · aucun test' : ''}${x.pr ? ` · #${num(x.pr)}` : ''}` : esc(x.nom) + (x.ou === 'github' ? ' · GitHub' : '') + tag;
  const etat = { attend: 'attend', attend_memoire: 'mémoire ?' }[x.etat];
  const temps = fini ? duree(x.duree_s) : x.depuis ? duree(now - x.depuis) : '';
  const corps = `<span class="d${x.long ? ' long' : ''}"${x.long ? ` title="d'habitude ${duree(x.habitude_s)}"` : ''}>${temps}</span><span class="l">${nom}</span><span class="x m">${fini ? '' : etat || taille(x.mo)}</span><span class="x k">${fini ? rel(x.fin).replace('il y a ', '') : ''}</span>`;
  const cls = `pr ligne ${x.etat === 'attend' || x.etat === 'attend_memoire' ? 'file' : ''}`;
  return x.url ? `<a class="${cls}" href="${esc(x.url)}" target="_blank" rel="noopener">${corps}</a>` : `<div class="${cls}">${corps}</div>`;
}

export function renderMachine() {
  const el = $('#machine'), now = T ? maintenant() : 0;
  if (!T || !machineOuverte()) { el.innerHTML = renderMachine.html = ''; return; }
  const m = T.machine, cause = [CAUSE[m.cause], m.etat === 'saturee' ? `bloquée ${num(m.attente_memoire_pct)}\u202f% du temps` : '', !T.releve ? 'Liste en attente' : now - T.releve > 20 ? `Liste d'il y a ${duree(now - T.releve)}` : ''].filter(Boolean).join(' · ');
  const lignes = [...T.en_cours, ...T.attente];
  let h = `${cause ? `<div class="cause ${m.etat === 'saturee' ? '' : 'wait'}">${esc(cause)}</div>` : ''}<div class="pr tete"><span class="d">Durée</span><span class="x m">Mémoire</span><span class="x k">Jetons</span></div>`;
  for (const g of T.taches) {
    const b = !seul() && g.branche && branchByName(g.branche), siennes = lignes.filter((x) => x.groupe === g.groupe), court = !g.tache && !g.pr;
    const ouvert = siennes.find((x) => x.genre === 'apercu'), build = siennes.some((x) => x.genre === 'build' && x.ou === 'machine' && x.etat === 'tourne');
    const pret = apercus().find((x) => x.etat === 'pret' && (!plusieurs() || x.branche === g.branche));
    const oeil = !APERCU || !ouvert ? '' : pret ? `<button class="signe oeil" data-ouvrir="${esc(pret.sha)}" title="Ouvrir l'aperçu" aria-label="Ouvrir l'aperçu">${ICON.eye}</button>` : `<span class="signe oeil" role="img" aria-label="Aperçu chargé">${ICON.eye}</span>`;
    const signes = oeil + (build ? `<span class="signe roue" role="img" title="Build en cours" aria-label="Build en cours">${ICON.roue}</span>` : '');
    const titre = esc(b ? titleOf(b) : g.titre || g.groupe), deplie = g.jetons && jetonsDe === g.groupe;
    h += `<div class="pr tache ${court ? 'court' : ''}"${b ? ` data-branch="${esc(g.branche)}"` : ''}><span class="d"><span class="dot ${g.agent === 'travaille' ? 'vif' : ''}"></span>${g.agent ? duree(now - g.depuis) : ''}</span>` +
      (b ? `<button class="t">${titre}</button>` : `<div class="t">${titre}${court ? signes : ''}</div>`) +
      (court ? '' : `<span class="l">${g.pr ? '#' + num(g.pr) : ''}${marque(g.compte)}${signes}</span>`) +
      `<span class="x m">${taille(g.mo)}</span><span class="x k">${g.jetons ? `<button class="j" data-jetons="${esc(g.groupe)}" aria-expanded="${!!deplie}" aria-label="Jetons neufs : ${jetons(neufs(g.jetons))}">${jetons(neufs(g.jetons))}</button>` : ''}</span></div>` +
      (deplie ? usageHtml(g.jetons) : '') + siennes.map((x) => ligneHtml(x, now)).join('');
  }
  if (T.termines.length) h += `<details><summary>Derniers finis</summary>${T.termines.map((x) => ligneHtml(x, now, true)).join('')}</details>`;
  if (h === renderMachine.html) return;
  const ou = [...el.querySelectorAll('button,a,summary')].indexOf(document.activeElement), open = el.querySelector('details')?.open, haut = el.scrollTop;
  el.innerHTML = renderMachine.html = h;
  if (open) el.querySelector('details').open = true;
  el.scrollTop = haut;
  // Réécrites toutes les 3 s : la roue reprend où elle en était au lieu de sauter.
  el.querySelectorAll('.roue svg,.dot.vif').forEach((x) => { x.style.animationDelay = `-${(performance.now() / 1000) % (x.matches('.dot') ? 1.6 : 4)}s`; });
  if (ou >= 0) el.querySelectorAll('button,a,summary')[ou]?.focus({ preventScroll: true });
}

// Les sessions ouvertes qui ne sont à aucune branche de la page (ouvertes à la main, dans l'arbre principal par exemple).
export const sessionsHorsTache = (compte) => (T && !vieux() ? T.taches.filter((g) => g.agent && g.compte === compte && !(g.branche && branchByName(g.branche))) : []);

export function deroulerMachine() {
  deroule = !deroule;
  localStorage.setItem(cle('versions-machine'), deroule ? '1' : '');
  if (deroule) replierCompte();
  renderAgents();
  if (deroule) refreshTraitements();
}

export function replierMachine() { // un compte prend la place
  deroule = false;
  localStorage.setItem(cle('versions-machine'), '');
}

export function montrerJetons(cle) { // la retoucher la referme
  jetonsDe = jetonsDe === cle ? null : cle;
  renderMachine();
}
