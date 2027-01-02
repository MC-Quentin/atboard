// La bande du haut : des visualisations côte à côte, qui défilent de côté ; la dernière case, « + », en ajoute.
//
// Ajouter une sorte de visualisation : sa ligne dans VUES, et ce qui écrit sa tuile. Une tuile fait 84 pixels de haut et se règle
// sur la largeur de SA case (`@container widget`). Ce qu'une tuile déroule s'ouvre sous la bande (js/grille.js, `derouler`).
// Un fichier chargé à la demande donne la sienne par `proposer`.
import { $, esc, num, toast } from './base.js';
import { proprio } from './branches.js';
import { chargeTile, refreshCharge, renderCharge } from './charge.js';
import { compteOuvert, limitesTile, niveau, renderCompte, replierCompte, VIEUX } from './comptes.js';
import { marque } from './conso.js';
import { D } from './etat.js';
import { closeSheet, openSheet } from './fiche.js';
import { caler } from './grille.js';
import { ICON } from './icones.js';
import { machineOuverte, machineTile, renderMachine, replierMachine, seul } from './machine.js';
import { aller } from './parcours.js';
import { COMPTES, connecteurDe, CONNECTEURS, estClaude, NOM_MACHINE, NOMS, PRETS, cle } from './reglages.js';
import { fullDate, rel } from './textes.js';
import { refreshUsage, usageTile } from './usage.js';

// Chaque visualisation : de qui elle parle (`qui` : son compte), ce qu'elle montre, ce que dit sa tuile, le compte qu'elle déroule
// (`ouvre`). `origine` : montrée tant qu'on ne l'a pas retirée ; les autres attendent derrière le « + ». `large` : deux cases.
// `reservee` : au propriétaire, comme les réglages d'où viennent ses chiffres. `relire` : demande ses chiffres, à son propre rythme.
const VUES = {
  ...Object.fromEntries(COMPTES.map((c) => [`compte-${c}`, { de: NOMS[c], qui: c, ouvre: c, nom: 'Sessions et limites', origine: true, tuile: () => compteTile(c) }])),
  machine: { de: NOM_MACHINE, nom: 'État du moment', origine: true, tuile: machineTile },
  charge: { de: NOM_MACHINE, nom: 'Charge sur 24 heures', origine: true, large: true, tuile: () => (seul() ? '' : chargeTile(machineOuverte())) },
  ...Object.fromEntries(COMPTES.flatMap((c) => [
    [`limites-${c}`, { de: NOMS[c], qui: c, ouvre: c, nom: 'Limites en jauges', large: true, tuile: () => (seul() ? '' : limitesTile(c, agents().quotas[c])) }],
    [`usage-${c}`, { de: NOMS[c], qui: c, nom: 'Consommation par jour', large: true, reservee: true, tuile: () => (seul() || !proprio() ? '' : usageTile(c)) }]
  ]))
};
const DE_LA_MACHINE = ['machine', 'charge'];

// ── Lesquelles, dans quel ordre : gardé dans ce navigateur, le même sur tous ses écrans ───────────────────────────────────────
function lire() {
  let garde = {};
  try { garde = JSON.parse(localStorage.getItem(cle('visualisations'))) || {}; } catch { /* abîmé : celles d'origine */ }
  const liste = (x) => (Array.isArray(x) ? x : []), retirees = liste(garde.retirees), noms = Object.keys(VUES);
  const vues = liste(garde.vues).filter((id, i, l) => Object.hasOwn(VUES, id) && l.indexOf(id) === i);
  noms.forEach((id, i) => { // celles d'origine, et un compte ajouté depuis : après celle qui les précède
    if (VUES[id].origine && !vues.includes(id) && !retirees.includes(id)) vues.splice(i ? vues.indexOf(noms[i - 1]) + 1 : 0, 0, id);
  });
  return vues;
}
let vues = lire();
export function proposer(id, vue) { // la place qu'elle avait dans la bande, si on l'y avait mise, lui revient
  VUES[id] = vue;
  vues = lire();
  renderAgents();
}
function garder() {
  localStorage.setItem(cle('visualisations'), JSON.stringify({ vues, retirees: Object.keys(VUES).filter((id) => VUES[id].origine && !vues.includes(id)) }));
}

// ── Les dessiner ──────────────────────────────────────────────────────────────────────────────────────────────────────────────
const agents = () => { const a = (!seul() && D.agents) || {}; return { comptes: a.comptes || {}, quotas: a.quotas || {} }; };

function compteTile(k) {
  const { comptes, quotas } = agents(), x = comptes[k], q = quotas[k];
  if (!x) return '';
  // Part de la semaine déjà utilisée ; le reste est dans le détail du compte.
  const semaine = () => {
    if (!q || q.semaine == null) return '';
    const v = Math.round(num(q.semaine)), end = q.semaine_fin ? ` · remise à zéro ${fullDate(q.semaine_fin)}` : '', stale = Date.now() / 1000 - q.releve > VIEUX;
    return `<span class="w ${niveau(v)}${stale ? ' vieux' : ''}" title="Semaine${esc(end)}${stale ? esc(` · relevé ${rel(q.releve)}`) : ''}">${v}\u202f%</span>`;
  };
  const five = q && q.fenetre != null ? `5 h : ${Math.round(num(q.fenetre))}\u202f%` : '', plein = !!q && (num(q.fenetre) >= 100 || num(q.semaine) >= 100), pret = PRETS.includes(k);
  const tile = (cls, vit, v, sub) => `<button class="agent ${cls}" data-compte="${k}" aria-expanded="${k === compteOuvert()}" aria-controls="compte"><span class="k">${marque(k, vit ? '' : 'eteinte')}${semaine()}</span><span class="v">${v}</span><span class="s"><span>${sub}</span>${ICON.bas}</span></button>`;
  return estClaude(k)
    ? tile('', x.serveur || !x.capacite, x.capacite ? `${num(x.sessions)}/${num(x.capacite)}` : num(x.sessions), five || 'sessions')
    // Les autres n'ont ni places ni serveur : ce qu'ils font, ou ce qui les en empêche.
    : tile(plein ? 'hot' : '', pret, num(x.sessions) || (x.occupe ? 'relit' : plein ? 'épuisé' : pret ? 'libre' : '—'), five || (num(x.sessions) ? 'sessions' : esc((CONNECTEURS[connecteurDe(k)] || {}).nom)));
}

const caseDe = (id) => [...$('#vues').children].find((x) => x.dataset.visu === id);
const montre = {}; // ce que chacune montre déjà
function poser(ids) { // une case par visualisation, dans l'ordre, le « + » au bout ; celles qui restent ne bougent pas du document
  const liste = $('#vues'), plus = liste.lastElementChild, la = [...liste.children].slice(0, -1);
  if (la.map((x) => x.dataset.visu).join(' ') === ids.join(' ')) return;
  for (const x of la) if (!ids.includes(x.dataset.visu)) { delete montre[x.dataset.visu]; x.remove(); }
  for (const id of ids) {
    if (!caseDe(id)) plus.insertAdjacentHTML('beforebegin', `<div class="visu${VUES[id].large ? ' large' : ''}" data-visu="${esc(id)}"></div>`);
    plus.before(caseDe(id));
  }
}

export function renderAgents() {
  // Sans les données, la machine se montre seule, même retirée de la bande : c'est elle qui dit pourquoi rien ne vient.
  const ids = seul() ? ['machine'] : vues, arrivent = $('#vues').lastElementChild.hidden && !seul();
  // Retirée, elle a pu être touchée pendant ce temps-là : son détail n'aurait plus de tuile pour le refermer.
  if (!seul() && machineOuverte() && !ids.some((id) => DE_LA_MACHINE.includes(id))) replierMachine();
  poser(ids);
  $('#vues').lastElementChild.hidden = seul();
  for (const id of ids) {
    const h = VUES[id].tuile(), el = caseDe(id);
    if (montre[id] === h) continue;
    const actif = el.contains(document.activeElement);
    el.innerHTML = montre[id] = h;
    if (actif) el.firstElementChild?.focus({ preventScroll: true });
  }
  if (arrivent) $('#vues').scrollTo({ left: 0, behavior: 'instant' }); // le navigateur resterait sur la machine, montrée la première
  renderCompte();
  renderCharge(machineOuverte());
  renderMachine();
  bords();
  caler(); // le détail se cale sous la bande
  if (!seul() && (ids.includes('charge') || machineOuverte())) refreshCharge();
  if (seul() || !proprio()) return;
  if (ids.some((id) => id.startsWith('usage-'))) refreshUsage();
  for (const id of ids) VUES[id].relire?.();
}

// ── Défiler : au doigt, au clavier d'une tuile à l'autre, et d'un bouton pour une souris ──────────────────────────────────────
function bords() { // un bouton de chaque côté où il reste à voir
  const l = $('#vues'), [avant, apres] = document.querySelectorAll('[data-bande="glisser"]');
  avant.hidden = l.scrollLeft < 4;
  apres.hidden = l.scrollLeft + l.clientWidth > l.scrollWidth - 4;
}
$('#vues').addEventListener('scroll', bords, { passive: true });
new ResizeObserver(bords).observe($('#vues')); // la fenêtre change de largeur, ou « Outils » se montre : cachée, la bande ne se mesure pas

// ── La fiche du « + » : ce qui s'ajoute, et ce que la bande montre déjà ───────────────────────────────────────────────────────
const offertes = () => [...COMPTES, undefined].flatMap((c) => Object.keys(VUES).filter((id) => VUES[id].qui === c && (!VUES[id].reservee || proprio()))); // compte par compte, puis la machine
const nomDe = (id) => `${VUES[id].de}, ${VUES[id].nom.toLowerCase()}`;
const bouton = (geste, id, icone, mot, inactif) => `<button class="icon-btn" data-bande="${geste}" data-id="${esc(id)}" aria-label="${esc(`${mot} : ${nomDe(id)}`)}" title="${mot}"${inactif ? ' disabled' : ''}>${icone}</button>`;
const FLECHE = (vers) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${vers < 0 ? 'm6 15 6-6 6 6' : 'm6 9 6 6 6-6'}"/></svg>`;
const POULS = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 12h4l3-8 4 16 3-8h4"/></svg>'; // la machine, qui n'a pas de sigle
const CROIX = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M18 6 6 18"/><path d="m6 6 12 12"/></svg>';

function ficheHtml() {
  const libres = offertes().filter((id) => !vues.includes(id)), ici = vues.filter((id) => offertes().includes(id));
  const texte = (id) => `<span class="qui-visu">${VUES[id].icone || marque(VUES[id].qui) || POULS}</span><span class="grow"><b>${esc(VUES[id].nom)}</b><small>${esc(VUES[id].de)}</small></span>`;
  return `<section class="bloc"><h4>Ajouter</h4>${libres.map((id) => `<button class="rang" data-bande="ajouter" data-id="${esc(id)}">${texte(id)}<span class="fin">${ICON.plus}</span></button>`).join('') || '<div class="empty">Tout est déjà dans la bande</div>'}</section>
    <section class="bloc"><h4>Dans la bande</h4>${ici.map((id, i) => `<div class="rang">${texte(id)}<span class="gestes">${bouton('monter', id, FLECHE(-1), 'Avancer', !i)}${bouton('descendre', id, FLECHE(1), 'Reculer', i === ici.length - 1)}${bouton('retirer', id, CROIX, 'Retirer')}</span></div>`).join('') || '<div class="empty">Rien pour le moment</div>'}</section>`;
}

function changer(geste, id) { // la fiche se redessine, et le bouton qu'on vient de toucher garde le clavier
  garder();
  renderAgents();
  $('#sheet-body').innerHTML = ficheHtml();
  const memes = [...document.querySelectorAll('#sheet-body [data-id]')].filter((x) => x.dataset.id === id && !x.disabled);
  (memes.find((x) => x.dataset.bande === geste) || memes[0])?.focus({ preventScroll: true });
}

function deplacer(id, pas) { // par-dessus celles que cette session ne voit pas
  const ici = vues.filter((x) => offertes().includes(x)), autre = ici[ici.indexOf(id) + pas];
  if (!autre) return;
  vues = vues.map((x) => (x === id ? autre : x === autre ? id : x));
  changer(pas < 0 ? 'monter' : 'descendre', id);
}

const GESTES = {
  ouvrir: () => aller(() => openSheet('<h3 id="sheet-title">Visualisations</h3>', ficheHtml())),
  glisser: (id, el) => $('#vues').scrollBy({ left: num(el.dataset.sens) * $('#vues').clientWidth * 0.8 }),
  ajouter: (id) => {
    vues = [...vues, id];
    garder();
    renderAgents();
    closeSheet();
    caseDe(id).scrollIntoView({ block: 'nearest', inline: 'center' });
    toast(`${nomDe(id)} : ajoutée`);
  },
  retirer: (id) => { // le détail d'un compte part avec la dernière tuile qui l'ouvre ; celui de la machine : `renderAgents`
    vues = vues.filter((x) => x !== id);
    if (compteOuvert() && !vues.some((x) => VUES[x].ouvre === compteOuvert())) replierCompte();
    changer('retirer', id);
  },
  monter: (id) => deplacer(id, -1),
  descendre: (id) => deplacer(id, 1)
};
export const gererBande = (el) => GESTES[el.dataset.bande](el.dataset.id, el);
