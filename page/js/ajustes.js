// Les réglages qui s'ajustent dans la page (atboard/socle/ajustes.py) : leur valeur, d'où elle vient, et le retour à celle d'en dessous. Un
// volet pose un bloc (`poserAjustes`) ; les champs, l'envoi et les refus sont les mêmes pour tous.
import { busy, esc, fail, toast, unfail } from './base.js';
import { recharger } from './parametres.js';
import { APERCU, APERCU_GRATUIT, BRANCHE, LOURDS, PAGE_INSTALLEE, PROJET } from './reglages.js';
import { api, post, schedule } from './reseau.js';

const vus = {}; // { clé: le réglage, tel que le service vient de le dire }
const AU_DEPART = ['pr.validation', 'lab.actif']; // la page les a lus en s'ouvrant (js/installation.js) : elle se relit
const SOURCES = { page: 'Réglé ici', fichier: 'Fichier de réglages', defaut: 'Par défaut' };
const ouiNon = (a) => typeof a.valeur === 'boolean';
const dite = (a, v) => (ouiNon(a) ? (v ? 'oui' : 'non') : a.eteint && !v ? 'éteint' : `${v}${a.unite ? `\u00a0${a.unite}` : ''}`);

function champHtml(a) {
  const id = esc(`ajuste-${a.cle}`), eteint = a.eteint && !a.valeur, geste = (nom, mot) => `<button data-regler="${nom}" data-cle="${esc(a.cle)}">${esc(mot)}</button>`;
  const porte = `id="${id}" data-cle="${esc(a.cle)}" aria-describedby="${id}-d"`;
  return `<div class="ajuste"><label for="${id}">${esc(a.nom)}</label>
    <span class="saisi">${ouiNon(a) ? `<select ${porte}><option value="1"${a.valeur ? ' selected' : ''}>Oui</option><option value="0"${a.valeur ? '' : ' selected'}>Non</option></select>`
    : `<input ${porte} inputmode="numeric" autocomplete="off" value="${eteint ? '' : esc(a.valeur)}" placeholder="${a.eteint ? 'Éteint' : ''}">${a.unite ? `<i>${esc(a.unite)}</i>` : ''}`}</span>
    <small id="${id}-d">${SOURCES[a.source] || ''}</small>${eteint && a.propose ? geste('ajuste-proposer', `Mettre ${dite(a, a.propose)}`) : ''}${
    a.retour ? geste('ajuste-rendre', a.eteint && !a.retour.valeur ? 'Éteindre' : `Revenir à ${dite(a, a.retour.valeur)}`) : ''}</div>`;
}

function dessiner(el) {
  const siens = Object.values(vus).filter((a) => a.cle.startsWith(`${el.dataset.ajustes}.`));
  el.innerHTML = `<div class="ajustes">${siens.map(champHtml).join('')}</div><div class="actions"><button class="btn" data-regler="ajuste-garder">Enregistrer</button></div>`;
}

export function poserAjustes(el, liste) { // `el` porte data-ajustes="<section>"
  for (const a of liste) vus[a.cle] = a;
  dessiner(el);
}

// Ceux du projet, au bas du volet « Projets ». Les seuils de dépense ont leur bloc, dans « Consommation » (seuils.js).
export async function montrerAjustes(el) {
  if (PAGE_INSTALLEE) {
    el.innerHTML = `<section class="bloc"><h4>Réglages du projet</h4><p class="note">Cette page est à l’essai. Pour modifier le Lab ou les autres réglages, utilise la page installée.</p>
      <a class="relier" href="${esc(PAGE_INSTALLEE)}#reglages=projets" target="_blank" rel="noopener">Ouvrir les réglages du projet</a></section>`;
    return;
  }
  const r = await api('ajustes').catch(() => null);
  if (!r || !r.ok || !r.body.ajustes || !el.isConnected) return;
  el.innerHTML = `<section class="bloc"><h4>PR de ${esc(PROJET)}</h4>
    <p class="note">Oui : une PR finie reste en brouillon, tu l'essaies, et « Valider » lance sa CI. Non : l'agent la passe prête lui-même.</p>
    <div data-ajustes="pr"></div></section>
    <section class="bloc"><h4>Tâches de ${esc(PROJET)}</h4>
    <p class="note">Une question à laquelle l'agent a répondu quitte « En cours », puis s'archive seule après ce délai. Rien ne se perd : elle se relit dans « Tâches finies », où un message la rouvre.</p>
    <div data-ajustes="taches"></div></section>${APERCU ? `
    <section class="bloc"><h4>Aperçus de ${esc(PROJET)}</h4>
    <p class="note">${APERCU_GRATUIT ? 'Oui : quand un agent a fini une PR qui change ce qui se voit, son aperçu se prépare seul, une fois par version, si la machine est calme. Il cède sa place à ceux que tu demandes.'
      : 'Aucun ne part seul pour l\'instant : le module d\'aperçu de ton projet ne déclare pas qu\'il ne passe par aucun service payant ou limité.'}</p>
    <p class="note">Un agent est borné, car chaque aperçu neuf peut coûter une construction. Ton geste et ${BRANCHE} ne le sont jamais ; un aperçu déjà ouvert ne compte pas.</p>
    <div data-ajustes="apercu"></div></section>` : ''}${LOURDS > 1 ? `
    <section class="bloc"><h4>Travaux lourds</h4>
    <p class="note">Build, tests… : le premier passe toujours. Un autre ne le rejoint que s'il reste cette mémoire sur la machine ; sinon il attend son tour. Éteint : elle ne se regarde pas.</p>
    <div data-ajustes="charge"></div></section>` : ''}
    <section class="bloc"><h4>Lab de ${esc(PROJET)}</h4>
    <p class="note">Il mesure ce que consomme une page ou un programme du projet. Un appareil dit prêt enchaîne les mesures sans rien redemander, le temps choisi ici.</p>
    <div data-ajustes="lab"></div></section>`;
  el.querySelectorAll('[data-ajustes]').forEach((x) => poserAjustes(x, r.body.ajustes));
}

async function envoyer(btn, valeurs, mot) {
  const r = await busy(btn, btn.textContent, () => post('ajuster', { valeurs }).catch(() => null));
  if (!r || !r.ok) return fail(`Pas enregistré : ${(r && r.body.erreur) || 'service injoignable'}`);
  if (AU_DEPART.some((c) => c in valeurs)) return recharger('projets');
  for (const a of r.body.ajustes) vus[a.cle] = a;
  document.querySelectorAll('[data-ajustes]').forEach(dessiner);
  toast(mot);
  schedule(0);
}

export function garderAjustes(btn) {
  const valeurs = {};
  unfail();
  for (const x of btn.closest('[data-ajustes]').querySelectorAll('[data-cle]:not(button)')) {
    const a = vus[x.dataset.cle], ecrit = x.value.replace(/\s/g, '').replace(a.unite, '');
    if (!/^\d+$/.test(ecrit) && !(a.eteint && !ecrit)) return fail(`« ${a.nom} » veut un nombre entier${a.eteint ? ', ou rien pour l\'éteindre' : ''}`);
    valeurs[a.cle] = ouiNon(a) ? ecrit === '1' : Number(ecrit);
  }
  return envoyer(btn, valeurs, 'Enregistré');
}

export const rendreAjuste = (btn) => envoyer(btn, { [btn.dataset.cle]: null }, `${vus[btn.dataset.cle].nom} : ${dite(vus[btn.dataset.cle], vus[btn.dataset.cle].retour.valeur)}`);

export function proposerAjuste(btn) { // dans le champ seulement : « Enregistrer » le garde
  const x = btn.closest('.ajuste').querySelector('input');
  x.value = vus[btn.dataset.cle].propose;
  x.focus();
}
