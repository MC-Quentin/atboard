// Finir une tâche sans PR : poser son petit changement sur main, ou la retirer quand elle a rendu sa réponse.
import { busy, esc, fail, num, toast } from './base.js';
import { branchByName, posable, rangee, terminable } from './branches.js';
import { branchMeta, render } from './cartes.js';
import { D } from './etat.js';
import { closeSheet, openBranch, openSheet } from './fiche.js';
import { ICON } from './icones.js';
import { BRANCHE } from './reglages.js';
import { post, schedule } from './reseau.js';
import { parseSubj, plural, titleOf } from './textes.js';

const siens = (b) => { // ses commits, du plus récent au plus ancien, sans ceux qu'elle a repris de main
  const par = new Map(D.commits.map((c) => [c.s, c])), main = new Set(), out = [];
  for (const pile = [D.main.tete]; pile.length;) { const c = par.get(pile.pop()); if (c && !main.has(c.s)) { main.add(c.s); pile.push(...c.p); } }
  for (const pile = [b.tete], vus = new Set(); pile.length;) { const c = par.get(pile.pop()); if (c && !main.has(c.s) && !vus.has(c.s)) { vus.add(c.s); if (c.p.length < 2) out.push(c); pile.push(...c.p); } }
  return out.sort((x, y) => y.t - x.t);
};

export function ouvrirPoser(nom, tete) {
  const b = branchByName(nom);
  if (!b) return;
  if (b.tete !== tete || !posable(b)) { openBranch(nom); return toast('La branche a changé : voici sa dernière version'); }
  const commits = siens(b);
  openSheet(`<div class="kicker">${branchMeta(b)} · ${esc(tete.slice(0, 7))}</div><h3 id="sheet-title">Poser sur ${BRANCHE}</h3>`, `<div class="msg" style="margin-top:6px">${esc(titleOf(b))}</div>
    <ul class="checks">${commits.map((c) => `<li><span>${esc(parseSubj(c.m).text)}</span><b>${esc(c.s.slice(0, 7))}</b></li>`).join('')}</ul>
    <div class="msg">${commits.length > 1 ? `${plural(commits.length, 'commit')}, réunis en un seul sur ${BRANCHE}. ` : ''}Aucune CI n'a vu ce changement : celle de ${BRANCHE} passera après.</div>
    <div class="actions"><button class="btn" id="p-go" data-nom="${esc(nom)}" data-tete="${esc(tete)}">${ICON.merge}Poser sur ${BRANCHE}</button>
    ${D.depot && b.poussee ? `<a class="btn sec" href="${esc(`${D.depot}/compare/${encodeURIComponent(BRANCHE)}...${encodeURIComponent(b.nom)}`)}" target="_blank" rel="noopener">Différences ${ICON.ext}</a>` : ''}</div>`);
}

export async function doPoser(btn) {
  const b = branchByName(btn.dataset.nom);
  if (!b || !b.tache) return;
  const r = await busy(btn, 'En cours', () => post('poser', { tache: b.tache.nom, tete: btn.dataset.tete }).catch(() => null));
  if (!r || !r.ok) return fail(`Pas posé : ${(r && r.body.erreur) || 'service injoignable'}`);
  closeSheet();
  toast(`Sur ${BRANCHE} · ${r.body.commit.slice(0, 7)}${r.body.conversation ? ' · conversation close' : ''}`);
  schedule(2500);
}

export function ouvrirTerminer(nom) {
  const b = branchByName(nom);
  if (!b || !terminable(b)) return;
  openSheet(`<div class="kicker">${branchMeta(b)}</div><h3 id="sheet-title">Terminer cette tâche</h3>`, `<div class="msg" style="margin-top:6px">${esc(titleOf(b))}</div>
    <div class="msg">Elle s'archive tout de suite. ${rangee(b) ? `Son travail est sur ${BRANCHE} (${esc(rangee(b).par)}), et ses échanges se relisent dans « Tâches finies ».`
    : "Ses échanges, sa fiche et ses fichiers joints restent dans « Tâches finies », où un message la rouvre. Rien n'est à livrer."} S'il restait une modification, elle ne partirait pas.</div>
    <div class="actions"><button class="btn" id="t-go" data-nom="${esc(nom)}">Terminer</button><button class="btn sec" data-onglet="conversation" data-nom="${esc(nom)}">${ICON.chat}Relire</button></div>`);
}

export async function doTerminer(btn) {
  const b = branchByName(btn.dataset.nom);
  if (!b || !b.tache) return;
  const r = await busy(btn, 'En cours', () => post('terminer', { tache: b.tache.nom }).catch(() => null));
  if (!r || !r.ok) return fail(`Pas terminée : ${(r && r.body.erreur) || 'service injoignable'}`);
  D.branches = D.branches.filter((x) => x !== b);
  closeSheet();
  render();
  toast(`Terminée${num((b.tache.jetons || {}).cout) ? ', son coût reste compté' : ''}`);
  schedule(1500);
}
