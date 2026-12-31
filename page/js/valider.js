// Valider une PR en brouillon que le propriétaire a essayée : elle passe en prête, et sa CI part (`[pr] validation`).
import { voirHtml } from './apercu.js';
import { busy, esc, fail, num, toast } from './base.js';
import { ailleurs, apercuConseille, branchByName, CONSEIL, essayable } from './branches.js';
import { branchMeta } from './cartes.js';
import { controlesHtml } from './controles.js';
import { closeSheet, openBranch, openSheet } from './fiche.js';
import { ICON } from './icones.js';
import { minutesDites, ouDit } from './lieux.js';
import { toucheHtml } from './impact.js';
import { APERCU, BRANCHE } from './reglages.js';
import { post, schedule } from './reseau.js';
import { parseSubj } from './textes.js';

// Ce que devient sa CI. Elle a pu tourner sur le brouillon, et un projet peut n'en avoir aucune : la fusion reste alors possible aussitôt.
function suiteCi(p) {
  if (ailleurs(p)) return p.ci === 'ok' ? 'ses tests ont déjà réussi' : p.ci === 'en_cours' ? 'ses tests tournent déjà' : p.ci === 'echec' ? "ses tests ont échoué, l'agent en sera averti" : `ses tests partent sur ${ouDit(p)}`;
  if (p.conflit) return 'sa CI partira une fois le conflit réglé';
  if (p.ci === 'ok') return 'sa CI a déjà réussi';
  if (p.ci === 'en_cours') return 'sa CI tourne déjà';
  if (p.ci === 'echec') return "sa CI a échoué, l'agent en sera averti";
  if (p.ci === 'refusee') return "GitHub n'a pas voulu lancer ses tests";
  return (p.controles || []).length ? 'sa CI part' : 'sa CI part, si le projet en a une';
}

export function ouvrirValider(nom, tete) {
  const b = branchByName(nom);
  if (!b || !b.pr) return;
  const p = b.pr, need = p.exige || {};
  // La tête de la carte ou de la fiche d'où vient le geste : une version arrivée depuis s'essaie d'abord.
  if (p.tete !== tete || !essayable(b)) { openBranch(nom); return toast('La PR a changé : voici sa dernière version'); }
  const vu = !!p.apercu_ouvert, conseil = apercuConseille(b);
  const ligne = (quoi, dit, cls) => `<li>${quoi}<b style="color:var(--${cls})">${esc(dit)}</b></li>`;
  openSheet(`<div class="kicker">${branchMeta(b)} · ${esc(tete.slice(0, 7))}</div><h3 id="sheet-title">Valider #${num(p.numero)}</h3>`, `<div class="msg" style="margin-top:6px">${esc(parseSubj(p.titre).text)}</div>
    <ul class="checks">
      ${APERCU && (need.rendu || vu) ? ligne('Aperçu ouvert', vu ? '✓' : 'pas encore', vu ? 'ok' : 'wait') : ''}
      ${APERCU && (need.hors || []).length ? ligne("Hors de l'aperçu", need.hors.join(', '), 'wait') : ''}
      ${controlesHtml(p.verifications, ['essai', 'ci'])}
      ${p.conflit ? ligne(`Conflit avec ${BRANCHE}`, "à régler par l'agent, avant sa CI", 'wait') : ''}
    </ul>${toucheHtml(b, 'validation')}
    <div class="msg">Cette version passe en prête : ${suiteCi(p)}. Il te restera à fusionner.</div>
    ${minutesDites() && !ailleurs(p) ? `<div class="msg">${esc(minutesDites())} : ses tests peuvent passer ailleurs, dans « Détails ».</div>` : ''}
    ${conseil ? `<div class="msg">${CONSEIL}.</div>` : ''}
    <div class="actions">${conseil ? voirHtml(b.tete, '', 'Voir') : ''}<button class="btn ${conseil ? 'sec' : ''}" id="v-go" data-pr="${num(p.numero)}" data-tete="${esc(tete)}" data-ensuite="${esc(suiteCi(p))}">${ICON.check}Valider</button></div>`);
}

export async function doValider(btn) {
  const n = Number(btn.dataset.pr);
  const r = await busy(btn, 'En cours', () => post('valider', { pr: n, tete: btn.dataset.tete }).catch(() => null));
  if (!r || !r.ok) return fail(`Pas validée : ${(r && r.body.erreur) || 'service injoignable'}`);
  closeSheet();
  toast(`#${n} validée · ${btn.dataset.ensuite}`);
  schedule(2500);
}
