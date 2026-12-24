// Les points restés ouverts, toutes PR réunies : livrer avec un point ouvert est permis, l'oublier non.
import { esc, fail, num, toast } from './base.js';
import { branchByName, canWrite } from './branches.js';
import { noter } from './brouillons.js';
import { render } from './cartes.js';
import { D } from './etat.js';
import { F, openBranch } from './fiche.js';
import { ICON } from './icones.js';
import { COMMANDE, GRAVITE } from './reglages.js';
import { pointLine } from './reponses.js';
import { post, schedule } from './reseau.js';
import { ecrireDans } from './saisie.js';
import { openNewTask } from './taches.js';
import { parseSubj, plural } from './textes.js';

const titreDe = (x) => parseSubj(x.titre).text;
const libres = (x) => x.points.filter((p) => !p.corrige);

export function ouvertsHtml() {
  const prs = (D && D.points) || [], n = prs.reduce((s, x) => s + libres(x).length, 0), dits = prs.reduce((s, x) => s + x.points.length, 0) - n;
  if (!n && !dits) return '';
  const point = (x, p) => `<li${p.corrige ? ' class="fait"' : ''}><div class="grow"><span class="chip ${p.corrige ? '' : GRAVITE[p.gravite] ? GRAVITE[p.gravite][0] : ''}">${esc((GRAVITE[p.gravite] || ['', 'Mineur'])[1])}</span>${p.corrige ? ' <span class="chip">Dit corrigé, pas relu</span>' : ''}
    <div class="nom">${esc(p.titre)}</div>${p.ou ? `<div class="where">${esc(p.ou)}</div>` : ''}${p.texte && p.texte !== p.titre ? `<div class="dit">${esc(p.texte)}</div>` : ''}
    <div class="mini">${p.corrige ? '' : `<button class="btn sec sm" data-reprendre="${num(x.pr)}:${esc(p.id)}">${ICON.fix}Confier</button>`}<button class="btn sec sm" data-classer="${num(x.pr)}:${esc(p.id)}">Écarter</button></div></div></li>`;
  const une = (x) => `<div class="kicker">#${num(x.pr)} · ${esc(titreDe(x))} · ${x.etat === 'MERGED' ? 'fusionnée' : 'ouverte'}</div>
    <ul class="points">${[...libres(x), ...x.points.filter((p) => p.corrige)].map((p) => point(x, p)).join('')}</ul>
    ${libres(x).length > 1 ? `<div class="actions"><button class="btn sec" data-reprendre="${num(x.pr)}:">${ICON.fix}Tout confier · ${libres(x).length}</button></div>` : ''}`;
  return `<details class="others" data-garde="ouverts"><summary>${[n ? `Points ouverts (${n})` : 'Points de relecture', dits ? `${dits} dit${dits > 1 ? 's' : ''} corrigé${dits > 1 ? 's' : ''}, à vérifier` : ''].filter(Boolean).join(' · ')}</summary>${prs.map((x) => `<div class="card">${une(x)}</div>`).join('')}</details>`;
}

const lire = (cle) => { const [pr, id] = cle.split(':'); return { x: ((D && D.points) || []).find((y) => String(y.pr) === pr), id }; };

export function reprendrePoints(cle) { // à l'agent de la PR s'il est là, sinon à une tâche neuve, dont la consigne se relit avant de partir
  const { x, id } = lire(cle), b = x && D.branches.find((y) => y.pr && y.pr.numero === x.pr && y.pr.etat === 'OPEN');
  if (!x) return;
  if (b && canWrite(b)) return openBranch(b.nom, 'points');
  const pts = libres(x).filter((p) => !id || p.id === id);
  openNewTask();
  if (!F || !(branchByName(F.nom) || {}).neuve) return;
  ecrireDans(`Corrige ${pts.length > 1 ? `ces ${pts.length} points restés ouverts` : 'ce point resté ouvert'} de la PR #${num(x.pr)} (« ${titreDe(x)} », ${x.etat === 'MERGED' ? 'fusionnée' : 'ouverte'}) :\n\n` +
    `${pts.map((p) => '- ' + pointLine({ ...p, g: p.gravite, ref: p.id })).join('\n')}\n\nVérifie d'abord lesquels sont déjà réglés. Marque chaque point réglé, ou qui l'était : ${COMMANDE} corrige ${num(x.pr)} <réf>…`);
  noter(F.nom);
}

let classe = null; // le dernier point classé, le temps d'« Annuler »

export async function classerPoint(cle) {
  const { x, id } = lire(cle), point = x && x.points.find((p) => p.id === id);
  if (!point) return;
  const r = await post('classer', { pr: x.pr, points: [id] }).catch(() => null);
  if (!r || !r.ok) return fail(`Pas écarté : ${(r && r.body.erreur) || 'service injoignable'}`);
  x.points = x.points.filter((p) => p !== point);
  classe = { x, id, point };
  render();
  toast('Écarté : rien à y faire', ['annuler-classement', 'Annuler']);
  schedule(4000);
}

export async function annulerClassement() {
  if (!classe) return;
  const { x, id, point } = classe;
  classe = null;
  const r = await post('classer', { pr: x.pr, points: [id], annuler: true }).catch(() => null);
  if (!r || !r.ok) return fail('Pas rouvert : service injoignable');
  x.points.push(point);
  render();
  toast(`${plural(1, 'point')} rouvert`);
  schedule(4000);
}
