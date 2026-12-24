// Qui consomme quoi : la marque d'un compte, des jetons et leur coût équivalent API, leur répartition.
import { esc, num } from './base.js';
import { nomModele } from './modele.js';
import { NOMS as COMPTES, RANGS, SIGLES } from './reglages.js';
import { dollars, jetons, plural } from './textes.js';

const SORTES = [['cache', 'Cache relu'], ['nouveaux', 'Nouveaux'], ['ecrits', 'Écrits']];
const NOMS = { relecture: 'Relectures', inconnu: 'Modèle inconnu' }; // ce que les journaux ne disent pas

// Le sigle du compte, le même partout : les carrés du haut, les cartes, les fiches, la machine ; son nom au survol et pour un
// lecteur d'écran. Sa couleur tient au RANG du compte dans
// l'installation, jamais à son nom : six teintes (comptes.css), puis elles reviennent.
const teinte = (compte) => (RANGS[compte] ? `c${((RANGS[compte] - 1) % 6) + 1}` : compte === 'codex' ? 'codex' : '');
export const marque = (compte, plus = '') => (SIGLES[compte] ? `<span class="marque ${teinte(compte)} ${plus}" role="img" title="${esc(COMPTES[compte])}" aria-label="${esc(COMPTES[compte])}">${esc(SIGLES[compte])}</span>` : '');
export const nomDuModele = (id) => NOMS[id] || nomModele(id);
// Le coût ; sans aucun prix connu, les jetons à sa place. Une somme dont une part n'a pas de prix ne donne que son minimum.
export const sansCout = (j) => j.cout == null;
export const coutTexte = (j) => (sansCout(j) ? `${jetons(num(j.traites))} jetons` : (j.sans_prix || []).length ? `> ${dollars(j.cout)}` : dollars(j.cout));

export function usageHtml(j) { // une sorte compte selon son prix : le cache, 97 % des jetons, n'est qu'une part du coût
  const part = j.part_cout || Object.fromEntries(SORTES.map(([k]) => [k, Math.round((100 * j[k]) / Math.max(1, j.traites))]));
  const titre = j.part_cout ? 'Part du coût' : 'Part des jetons';
  return `<div class="usage"><p>${titre}</p><div class="barre" role="img" aria-label="${titre} : ${SORTES.map(([k, nom]) => `${nom} ${num(part[k])} %`).join(', ')}">${SORTES.map(([k]) => `<i style="--c:var(--j-${k});flex:${num(part[k])} 0 0"></i>`).join('')}</div>
    <ul>${SORTES.map(([k, nom]) => `<li style="--c:var(--j-${k})"><i></i>${nom}<b>${jetons(num(j[k]))} · ${num(part[k])}\u202f%</b></li>`).join('')}</ul></div>`;
}

// Tout ce qu'une tâche a consommé : le total, sa répartition, et qui l'a fait s'ils sont plusieurs.
export function consoHtml(j) {
  if (!j) return '';
  const lignes = j.lignes || [];
  return `<section class="bloc"><h4>Consommation<small>${sansCout(j) ? 'jetons' : 'équivalent API'}</small></h4>
    <div class="somme"><b>${coutTexte(j)}</b><span>${sansCout(j) ? '' : `${jetons(num(j.traites))} jetons · `}${plural(num(j.conversations), 'conversation')}</span></div>${usageHtml(j)}
    ${lignes.length > 1 ? `<table class="conso-table"><tbody>${lignes.map((x) => `<tr><th scope="row">${marque(x.compte)}${esc(nomDuModele(x.modele))}</th><td>${sansCout(x) ? '' : jetons(num(x.traites))}</td><td><b>${coutTexte(x)}</b></td></tr>`).join('')}</tbody></table>` : ''}</section>`;
}
