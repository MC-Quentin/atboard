// « Mise à jour », sur la page principale : main a au moins une PR de plus que ce que le projet a livré ou publié. Un module du projet dit
// ses livraisons : la carte mène à leur fenêtre (livraison.js). Sinon, le projet publie des versions : celle d'ici choisit le numéro et
// publie la suivante (atboard/versions/publication.py). Rien à voir avec les versions de l'outil, qui sont dans les réglages (version.js).
import { $, busy, esc, fail, num, toast } from './base.js';
import { proprio } from './branches.js';
import { D } from './etat.js';
import { closeSheet, openSheet } from './fiche.js';
import { attendre, refaire } from './parametres.js';
import { post, schedule } from './reseau.js';
import { cap, parseSubj, plural } from './textes.js';

const NIVEAUX = { corrective: 'Des corrections, rien de neuf à apprendre', classique: 'Des nouveautés, rien à refaire', principale: 'Un grand changement' };
let niveau = 'classique', faite = ''; // faite : le commit publié d'ici, que des données d'avant montreraient encore en attente

const aPublier = () => (D.publication && D.publication.nombre && D.publication.commit !== faite ? D.publication : null);
const quoi = (nombre, prs) => (prs === nombre ? `${num(nombre)} PR` : plural(num(nombre), 'changement')); // un commit sans PR compte aussi

function listeHtml(titres, nombre) {
  const reste = num(nombre) - (titres || []).length;
  return `<ul class="nouveautes">${(titres || []).map((t) => `<li>${esc(cap(parseSubj(t).text))}</li>`).join('')}${reste > 0 ? `<li>et ${plural(reste, 'autre')}</li>` : ''}</ul>`;
}

const carte = (ou, nombre, prs, titres, geste, chip = '') => `<div class="card outil"><div class="title">Mise à jour</div><div class="meta">${esc(ou)}</div>
  <div class="chips"><span class="chip acc">${quoi(nombre, prs)} de plus sur main</span>${chip}</div>${listeHtml(titres, nombre)}<div class="actions"><button class="btn" ${geste}>Mettre à jour</button></div></div>`;

function carteHtml() {
  const l = D.livraison, p = aPublier();
  if (!proprio()) return '';
  if (l) return l.attente ? carte(`En production : ${(l.production || []).join(', ')}`, l.attente, l.prs, l.titres, 'data-livrer="ouvrir"') : '';
  const tests = p && { en_cours: '<span class="chip wait"><span class="tourne"></span>Tests de main en cours</span>', echec: '<span class="chip ko">Les tests de main échouent</span>' }[p.tests];
  return p ? carte(`Dernière version : ${p.derniere}`, p.nombre, p.branches, p.titres, 'data-maj="choisir"', tests || '') : '';
}

export function renderMiseAJour() {
  const h = carteHtml();
  if (h !== renderMiseAJour.html) $('#maj').innerHTML = renderMiseAJour.html = h;
  dessiner(); // la fenêtre ouverte suit : les tests de main qui finissent, une PR de plus
}

function dessiner() {
  const corps = $('#montee'), p = aPublier();
  if (!corps) return;
  const tests = p && p.tests === 'echec' ? '<p class="note ko" role="alert">Les tests de main échouent : cette version ne se publie pas.</p>'
    : p && p.tests === 'en_cours' ? attendre('Les tests de main tournent encore') : '';
  const h = !p ? '<p class="note">Tout ce qui est fusionné est dans la dernière version.</p>' : `${listeHtml(p.titres, p.nombre)}
    <fieldset class="niveaux"><legend>Quelle version ?</legend>${Object.entries(NIVEAUX).map(([k, dit]) =>
    `<label><input type="radio" name="niveau" id="n-${k}" value="${k}"${k === niveau ? ' checked' : ''}><span><b>${cap(k)}<i>${esc(p.choix[k])}</i></b><small>${dit}</small></span></label>`).join('')}</fieldset>
    ${tests || '<p class="note">La version se publie sur GitHub, avec cette liste pour notes. Rien n\'est ajouté à main.</p>'}
    <div class="actions"><button class="btn" id="v-publier" data-maj="publier"${p.tests === 'verts' ? '' : ' disabled'}>Publier la ${esc(p.choix[niveau])}</button></div>`;
  if (h !== dessiner.html) refaire(corps, dessiner.html = h);
}

export async function majProjet(btn) {
  const p = aPublier();
  if (!p) return schedule(0);
  if (btn.dataset.maj === 'choisir') {
    niveau = 'classique';
    dessiner.html = '';
    openSheet(`<div class="kicker">Dernière version : ${esc(p.derniere)}</div><h3 id="sheet-title">Mise à jour</h3>`, '<div id="montee"></div>');
    return dessiner();
  }
  const r = await busy(btn, 'Publication', () => post('publier', { niveau, version: p.choix[niveau], commit: p.commit }).catch(() => null));
  schedule(0); // publiée ou refusée, ce que montre la page a changé
  if (!r || !r.ok) return fail(`Pas publiée : ${(r && r.body.erreur) || 'service injoignable'}`);
  faite = p.commit;
  closeSheet();
  renderMiseAJour();
  toast(`Version ${r.body.version} publiée`);
}

document.addEventListener('change', (e) => { if (e.target.name === 'niveau') { niveau = e.target.value; dessiner(); } });
