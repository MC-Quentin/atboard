// « Mise à jour », dans le repère collé au-dessus de l'historique, à côté des versions de ce qu'on lit : main a au moins une PR de plus que
// ce que le projet a livré ou publié. Un module du projet dit ses livraisons : la toucher ouvre leur fenêtre, dont c'est la seule entrée, là
// même quand rien n'attend (livraison.js). Sinon, le
// projet publie des versions : celle d'ici choisit le numéro et publie la suivante (atboard/versions/publication.py). Rien à voir avec les
// versions de l'outil, qui sont dans les réglages (version.js).
import { $, busy, esc, fail, num, toast } from './base.js';
import { proprio } from './branches.js';
import { D } from './etat.js';
import { closeSheet, openSheet } from './fiche.js';
import { livraisonHtml } from './livraison.js';
import { attendre, refaire } from './parametres.js';
import { aller } from './parcours.js';
import { BRANCHE } from './reglages.js';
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

const TESTS = { en_cours: ['wait', `tests de ${BRANCHE} en cours`, '<span class="tourne"></span>'], echec: ['ko', `les tests de ${BRANCHE} échouent`, ''] };
function indication(nombre, prs, que, geste, [cls, dit, signe] = ['acc', '', '']) { // en entier au survol et pour un lecteur d'écran
  const entier = esc(`Mise à jour possible : ${quoi(nombre, prs)} de plus ${que}${dit ? `, ${dit}` : ''}`);
  return `<button class="chip ${cls}" ${geste} title="${entier}" aria-label="${entier}">${signe}Mise à jour · ${quoi(nombre, prs)}</button>`;
}

function indicationHtml() {
  const l = D.livraison, p = aPublier();
  if (!proprio()) return '';
  if (l) return livraisonHtml(l) || indication(l.attente, l.prs, `qu'en production${(l.production || []).length ? ` (${l.production.join(', ')})` : ''}`, 'data-livrer="ouvrir"');
  return p ? indication(p.nombre, p.branches, `que la ${p.derniere}`, 'data-maj="choisir"', TESTS[p.tests]) : '';
}

export function renderMiseAJour() {
  const h = indicationHtml();
  if (h !== renderMiseAJour.html) $('#maj').innerHTML = renderMiseAJour.html = h;
  dessiner(); // la fenêtre ouverte suit : les tests de main qui finissent, une PR de plus
}

function dessiner() {
  const corps = $('#montee'), p = aPublier();
  if (!corps) return;
  const tests = p && p.tests === 'echec' ? `<p class="note ko" role="alert">Les tests de ${BRANCHE} échouent : cette version ne se publie pas.</p>`
    : p && p.tests === 'en_cours' ? attendre(`Les tests de ${BRANCHE} tournent encore`) : '';
  const h = !p ? '<p class="note">Tout ce qui est fusionné est dans la dernière version.</p>' : `${listeHtml(p.titres, p.nombre)}
    <fieldset class="niveaux"><legend>Quelle version ?</legend>${Object.entries(NIVEAUX).map(([k, dit]) =>
    `<label><input type="radio" name="niveau" id="n-${k}" value="${k}"${k === niveau ? ' checked' : ''}><span><b>${cap(k)}<i>${esc(p.choix[k])}</i></b><small>${dit}</small></span></label>`).join('')}</fieldset>
    ${tests || `<p class="note">La version se publie sur GitHub, avec cette liste pour notes. Rien n'est ajouté à ${BRANCHE}.</p>`}
    <div class="actions"><button class="btn" id="v-publier" data-maj="publier"${p.tests === 'verts' ? '' : ' disabled'}>Publier la ${esc(p.choix[niveau])}</button></div>`;
  if (h !== dessiner.html) refaire(corps, dessiner.html = h);
}

function ouvrir() {
  const p = aPublier();
  if (!p) return false;
  dessiner.html = '';
  openSheet(`<div class="kicker">Dernière version : ${esc(p.derniere)}</div><h3 id="sheet-title">Mise à jour</h3>`, '<div id="montee"></div>');
  return dessiner();
}

export async function majProjet(btn) {
  const p = aPublier();
  if (!p) return schedule(0);
  if (btn.dataset.maj === 'choisir') {
    niveau = 'classique';
    return aller(ouvrir);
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
