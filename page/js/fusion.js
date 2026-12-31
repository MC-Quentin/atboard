// Fusionner une PR.
import { voirHtml } from './apercu.js';
import { busy, esc, fail, num, toast } from './base.js';
import { ailleurs, apercuConseille, bloquants, branchByName, canWrite, CONSEIL, mergeable, pointsOf, voitDe } from './branches.js';
import { branchMeta, render } from './cartes.js';
import { controlesHtml } from './controles.js';
import { D } from './etat.js';
import { closeSheet, openBranch, openSheet } from './fiche.js';
import { ICON } from './icones.js';
import { toucheHtml } from './impact.js';
import { confier } from './points.js';
import { APERCU, BRANCHE, OUTIL, RISK, RISQUE } from './reglages.js';
import { post, schedule } from './reseau.js';
import { cap, parseSubj, plural } from './textes.js';

export let merging = null;

export function openMerge(name, tete) {
  const b = branchByName(name);
  if (!b || !b.pr) return;
  const p = b.pr, risk = RISK[p.risque] || ['', 'Risque inconnu'];
  // La tête de la carte ou de la fiche d'où vient le geste : une version arrivée depuis se relit d'abord.
  if (p.tete !== tete || !mergeable(b)) { openBranch(name); return toast('La PR a changé : voici sa dernière version'); }
  // Une installation sans aperçu ne montre rien de lui. Ailleurs il se conseille, et le bouton reste à côté.
  const need = p.exige, prev = APERCU && !!p.apercu_ouvert, conseil = apercuConseille(b), voit = voitDe(p), geste = gestes(need, bloquants(b));
  const head = `<div class="kicker">${branchMeta(b)} · ${esc(p.tete.slice(0, 7))}</div><h3 id="sheet-title">Fusionner #${num(p.numero)} dans ${BRANCHE}</h3>`;
  openSheet(head, `<div class="msg" style="margin-top:6px">${esc(parseSubj(p.titre).text)}</div>
    <ul class="checks">
      ${controlesHtml(p.verifications)}
      ${need.essaye && p.validee && p.validee !== p.tete ? '<li>Ce qui se voit<b style="color:var(--ok)">inchangé depuis ton essai</b></li>' : ''}
      ${need.site || !APERCU ? '' : '<li>Site<b style="color:var(--muted)">inchangé</b></li>'}
      ${voit ? `<li><span>Se voit</span><b class="dit" style="color:var(--${voit.compte ? 'text' : 'wait'})">${esc(voit.texte)}</b></li>` : ''}
      ${APERCU && (need.rendu || prev) ? `<li>Aperçu ouvert<b style="color:${prev ? 'var(--ok)' : 'var(--wait)'}">${prev ? '✓' : 'pas encore'}</b></li>` : ''}
      ${b.non_poussee ? `<li>Commits non poussés<b style="color:var(--wait)">restent hors de ${BRANCHE}</b></li>` : ''}
      ${APERCU && (need.hors || []).length ? `<li>Hors de l'aperçu<b style="color:var(--wait)">${esc(need.hors.join(', '))}</b></li>` : ''}
      ${OUTIL && need.installe ? '<li>Atboard<b>installé après la fusion</b></li>' : ''}
      ${RISQUE || p.fichiers != null ? `<li>${RISQUE ? `<span class="chip ${risk[0]}">${risk[1]}</span>` : 'Changement'}<b>${p.fichiers != null ? plural(num(p.fichiers), 'fichier') : ''}</b></li>` : ''}
    </ul>${toucheHtml(b, 'fusion')}
    ${bloquants(b) ? '<div class="msg">Ses points encore ouverts restent dans « Points ouverts », pour être confiés plus tard.</div>' : ''}
    ${testsHtml(b)}${conseil ? `<div class="msg">${CONSEIL}.</div>` : ''}
    <div class="actions">${conseil ? voirHtml(b.tete, '', 'Voir') : ''}<button class="btn ${need.accord ? 'ko' : conseil ? 'sec' : ''} ${geste.length > 14 ? 'long' : ''}" id="m-go" data-pr="${num(p.numero)}" data-tete="${esc(p.tete)}" data-accord="${need.accord ? 1 : ''}" data-installer="${OUTIL && need.installe ? 1 : ''}" data-malgre="${bloquants(b) || ''}">${ICON.merge}${geste}</button>
    ${APERCU && b.avance && need.site && !prev && !conseil ? voirHtml(b.tete, 'sec', 'Voir') : ''}</div>`);
}

// Des tests passés hors de GitHub tiennent lieu de sa CI parce que le propriétaire l'a choisi : ce qu'ils ne disent pas se dit ici.
function testsHtml(b) {
  if (!ailleurs(b.pr)) return '';
  const dits = [num(b.retard) && `Ses tests ont tourné sur cette version, pas sur sa fusion avec ${BRANCHE}, qui a avancé depuis.`,
    RISQUE && !b.pr.risque && "Ses tests n'ont pas dit le niveau de risque, que ton projet attend de sa CI : à toi d'en juger."].filter(Boolean);
  return dits.map((x) => `<div class="msg">${esc(x)}</div>`).join('');
}

// Le bouton dit exactement ce que le propriétaire fait. Du rendu, il ne dit rien : la page sait qu'un aperçu a été ouvert, pas qu'il a été vérifié.
function gestes(need, malgre) {
  const faits = [need.accord && 'donner mon accord', malgre ? `fusionner malgré ${plural(malgre, 'point')} bloquant${malgre > 1 ? 's' : ''}` : 'fusionner', OUTIL && need.installe && 'installer'].filter(Boolean), fin = faits.pop();
  return cap(faits.length ? `${faits.join(', ')} et ${fin}` : fin);
}

export async function doMerge(btn) {
  merging = Number(btn.dataset.pr);
  const r = await busy(btn, 'Fusion en cours', () => post('fusionner', { pr: merging, tete: btn.dataset.tete, accord: !!btn.dataset.accord, installer: !!btn.dataset.installer, malgre: !!btn.dataset.malgre }).catch(() => null));
  merging = null;
  if (r && r.body.conflit) return direConflit(Number(btn.dataset.pr), r.body);
  if (!r || !r.ok) return fail(`Pas fusionnée : ${(r && r.body.erreur) || 'service injoignable'}`);
  closeSheet();
  const suite = { lancee: 'installation en cours', ratee: 'installation pas partie', attente: 'Atboard à installer' }[r.body.installation] || `${BRANCHE} se met à jour`;
  toast(`#${btn.dataset.pr} fusionnée · ${suite}${r.body.conversation ? ' · conversation close' : ''}`);
  schedule(2500);
}

// Le conflit se découvre au moment de fusionner : la page nomme les fichiers, et propose de le confier à l'agent. Rien ne part sans ce geste.
let enConflit = 0;
const deLaPr = (n) => D.branches.find((b) => b.pr && b.pr.numero === n);

function direConflit(n, { conflit, erreur }) {
  const b = deLaPr(n);
  enConflit = n;
  if (b) {
    Object.assign(b.pr, { conflit: true, conflits: conflit, fusionnable: false }); // sa carte le dit tout de suite
    b.a_decider = false;
    render();
  }
  fail(`Pas fusionnée : ${erreur}`, b && canWrite(b) ? ['regler-conflit', "Faire régler par l'agent"] : undefined);
  schedule(2500);
}

export function reglerConflit() {
  const b = deLaPr(enConflit), point = b && pointsOf(b).find((x) => x.id === 'conflit');
  if (!point) return toast('Ce conflit est déjà réglé');
  openBranch(b.nom, 'conversation');
  confier(b, [point]);
}
