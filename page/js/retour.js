// Revenir à la version d'avant d'un composant, et le journal technique d'une livraison (atboard/versions/revenir.py). La page montre ce que le service a trouvé :
// ce qui revient, ce que cela retire ; elle ne devine ni version, ni commit. Le journal est un texte écrit par des programmes : il passe par `esc`, rien
// n'en devient un lien ni un bouton.
import { $, busy, esc, fail, num, toast, unfail } from './base.js';
import { openSheet } from './fiche.js';
import { etatDe, reprendreLivraison } from './livraison.js';
import { attendre } from './parametres.js';
import { aller, refaire } from './parcours.js';
import { BRANCHE } from './reglages.js';
import { api, post, schedule } from './reseau.js';
import { cap, dayMonth, hhmm, parseSubj, poids } from './textes.js';

const SUIVI = 2000; // ms entre deux lectures d'un journal qui s'écrit encore
let R = null; // l'accord demandé : { composant, vu, t }
let tour = 0; // la dernière fenêtre ouverte ici : la réponse d'une autre ne compte plus

const tete = (titre) => `<div class="kicker">Production</div><h3 id="sheet-title">${titre}</h3>`;
const illisible = (raison) => `<p class="empty">${esc(cap(raison))}</p><div class="actions"><button class="btn sec" data-retour="refaire">Réessayer</button></div>`;

// ── L'accord ──────────────────────────────────────────────────────────────────

const nomDe = (x) => x.version || (x.livre || '').slice(0, 7);
const versionHtml = (x) => `<b>${esc(R.composant)} ${esc(nomDe(x))}</b>${x.livre && x.version && !x.livre.startsWith(x.version) ? ` (<code>${esc(x.livre.slice(0, 7))}</code>)` : ''}`;

function retireHtml(x) {
  if (!x) return '<h4>Sera retiré</h4><p class="note">Impossible à dire : ce qui tourne n\'est pas sûr.</p>';
  const lignes = [...x.prs.map((p) => `<i>#${num(p.numero)}</i>${esc(cap(parseSubj(p.titre).text))}`), ...x.sans.map((s) => esc(cap(parseSubj(s).text)))];
  return `<h4>Sera retiré de la production<small>${lignes.length || ''}</small></h4>${lignes.length ? `<ul class="noms">${lignes.slice(0, 30).map((l) => `<li>${l}</li>`).join('')}</ul>${lignes.length > 30 ? `<p class="note">Et ${lignes.length - 30} de plus.</p>` : ''}`
    : '<p class="note">Aucun changement de moins par rapport à ce qui tourne.</p>'}`;
}

function dessiner() {
  const { vu, composant } = R;
  unfail();
  $('#sheet-foot').innerHTML = '';
  if (vu.refus) {
    $('#revenir').innerHTML = `<p class="alerte"><b>Pas possible pour ${esc(composant)}</b> : ${esc(vu.refus)}.</p><p class="note">Rien n'a changé en production.</p>`;
    return;
  }
  const { vers, remplace } = vu;
  $('#revenir').innerHTML = `<h4>Revient</h4><p class="apres">${versionHtml(vers)}${vers.date ? `, en production le ${dayMonth(vers.date)}` : ''}</p>
    <h4>À la place de</h4><p class="apres">${remplace.livre ? versionHtml(remplace) : `Un contenu inconnu : ${esc(remplace.doute || '')}`}</p>
    ${retireHtml(vu.retire)}
    <h4>Ce qui va se passer</h4><p class="apres">Le module du projet remet cette version sur ${esc(composant)}, sans agent, puis dit ici si c'est réussi. ${esc(cap(BRANCHE))} ne change pas : ce qui est retiré reste à livrer. Les données déjà enregistrées ne reviennent pas en arrière. C'est ton accord.</p>`;
  $('#sheet-foot').innerHTML = `<div class="actions"><button class="btn ko" data-retour="accorder">Donner mon accord et revenir à ${esc(nomDe(vers))}</button></div>`;
}

async function montrerRetour(composant) {
  const n = ++tour;
  R = null;
  openSheet(tete('Revenir en arrière ?'), `<div id="revenir">${attendre('Lecture de la version d\'avant')}</div>`);
  const r = await api(`livraison/retour?composant=${encodeURIComponent(composant)}`).catch(() => null);
  if (n !== tour || !$('#revenir')) return;
  if (!r || !r.ok) { $('#revenir').innerHTML = illisible((r && r.body.erreur) || 'service injoignable'); return; }
  R = { composant, vu: r.body.retour, t: r.body.t };
  dessiner();
}

async function accorder(btn) {
  const { composant, vu, t } = R;
  const r = await busy(btn, 'Envoi', () => post('livraison/revenir', { composant, de: vu.remplace.livre || null, vers: vu.vers.livre, t, accord: true }).catch(() => null));
  const erreur = (r && r.body.erreur) || 'service injoignable';
  schedule(1500);
  if (!$('#revenir')) return toast(r && r.ok ? 'Retour en arrière lancé' : `Pas de retour en arrière : ${erreur}`);
  if (r && r.body.livraison) { // parti, ou refusé par le module : la fenêtre « Livraison » dit où il en est
    if (r.ok) toast(r.body.dit || 'Retour en arrière lancé');
    return reprendreLivraison(r.body.livraison, r.ok ? '' : erreur);
  }
  if (r && r.body.retour) { R = { composant, vu: r.body.retour, t: r.body.t }; dessiner(); }
  return fail(r && r.status < 500 ? cap(erreur) : `Pas de réponse sûre : ${erreur}. Rouvre la fenêtre pour voir où il en est.`);
}

// ── Le journal ────────────────────────────────────────────────────────────────

const entreeHtml = (x) => (x.etape ? `<h4>${esc(x.etape)}<small>${hhmm(x.t)}</small></h4>` : x.coupe ? `<p class="note">… ${poids(num(x.coupe))} retirés ici : ce journal était trop long …</p>` : `<pre class="log">${esc(x.texte || '')}</pre>`);

async function montrerJournal(id) {
  const n = ++tour, corps = $('#sheet-body');
  let ou = { tour: 0, depuis: 0 }, vide = true;
  openSheet(tete('Journal de la livraison'), `<div id="journal-livraison"><div class="note" id="journal-dit">${attendre('Lecture du journal')}</div><div id="journal-lignes"></div></div>`);
  for (;;) {
    const r = await api(`livraison/journal?id=${encodeURIComponent(id)}&tour=${ou.tour}&depuis=${ou.depuis}`).catch(() => null);
    const lignes = $('#journal-lignes');
    if (n !== tour || !lignes) return;
    if (r && r.status === 404) { $('#journal-livraison').innerHTML = '<p class="empty">Cette livraison n\'est plus gardée</p>'; return; }
    if (r && r.ok) {
      const { journal, vivante, etat, genre } = r.body, [cls, dit] = etatDe(etat, genre), bas = corps.scrollTop + corps.clientHeight >= corps.scrollHeight - 40;
      if (journal) {
        if (journal.entier) lignes.innerHTML = '';
        lignes.insertAdjacentHTML('beforeend', journal.entrees.map(entreeHtml).join(''));
        ou = journal;
        vide = !lignes.children.length;
      }
      $('#journal-dit').innerHTML = `<span class="chip ${cls}">${dit}</span> ${vivante ? `<span class="tourne"></span>${vide ? "Rien d'écrit pour l'instant" : 'Se suit en direct'}` : vide ? 'Rien dans son journal' : ''}`;
      if (bas && vivante) corps.scrollTop = corps.scrollHeight; // il suit la fin, sauf si on remonte lire
      if (!vivante) return;
    } else if (vide) { $('#journal-livraison').innerHTML = illisible((r && r.body.erreur) || 'service injoignable'); return; }
    do await new Promise((suite) => { setTimeout(suite, SUIVI); }); while (document.hidden && n === tour);
    if (n !== tour || !$('#journal-lignes')) return;
  }
}

const GESTES = {
  voir: ({ dataset: { composant } }) => aller(() => montrerRetour(composant)),
  accorder,
  journal: ({ dataset: { op } }) => aller(() => { montrerJournal(op); }), // il se suit tant qu'il s'écrit : l'étape n'attend pas sa fin
  refaire: () => refaire()
};
export const gererRetour = (el) => GESTES[el.dataset.retour](el);
