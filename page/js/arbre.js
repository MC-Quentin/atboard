// L'historique : ses lignes et l'arbre des branches, une PR mise en avant, le repère collé en haut, la recherche.
import { $, esc, num, toast } from './base.js';
import { apercus, isPreviewed } from './branches.js';
import { coutTexte } from './conso.js';
import { D } from './etat.js';
import { closeSheet } from './fiche.js';
import { ICON } from './icones.js';
import { BRANCHE } from './reglages.js';
import { lastSeen } from './reseau.js';
import { cap, dayKey, dayLabel, dayMonth, hhmm, parseSubj, plural, short, titleOf } from './textes.js';
import { computeLayout, DAY, dessiner, etaler, graphWidth, nodeSvg, PAD, PLI, ROW, TRAIT, traitHtml, X } from './trace.js';

export let L = null; // l'arbre calculé (trace.js)
let rendered = 0, graphSig = '', query = '';
// Ce qui défile : la page, ou la case de l'historique quand la grille lui en donne une (grille.js).
const caseDe = () => $('.widget.boite .defile'), vue = () => caseDe() || document.documentElement;
export let mise = null; // { cle, set, titre, nom, couleur, ouverts, retour }

// Un commit, sous sa date et son passage de version s'ils changent ; où ils tombent, pour le repère.
let bas = 0, jours = [], traitsY = [], rangs = []; // rangs : [{ y, r }], chaque ligne dessinée
const apercuDans = (s) => isPreviewed(s) || (L.dedans.get(s) || []).some(isPreviewed); // l'aperçu d'un commit replié se lit sur sa ligne

function rowTags(r, flat) {
  const c = r.c, heads = L.lignes.has(c.s) ? [] : L.heads.get(c.s) || []; // la ligne d'une PR dit déjà son nom
  let tags = '';
  if (c.s === D.main.locale) tags += `<span class="tag ver">${BRANCHE}</span>`;
  else if (c.s === D.main.tete) tags += '<span class="tag ver">GitHub</span>';
  for (const h of heads) tags += h.cle ? `<button class="tag" data-mise="${esc(h.cle)}" style="--c:${h.c || 'var(--grey)'}">${esc(h.texte)}</button>` : `<span class="tag" style="--c:${h.c || 'var(--grey)'}">${esc(h.texte)}</span>`;
  if (apercuDans(c.s)) tags += '<span class="tag live">aperçu</span>';
  if (c.pr && !L.fusions.has(c.s)) tags += `<button class="tag" data-mise="pr:${num(c.pr)}">#${num(c.pr)}</button>`;
  const t = flat && L.traits.get(c.s); // dans l'arbre, les traits le disent déjà
  if (t) tags += t.prod.map((x) => `<span class="tag prod">${esc(x.texte)}</span>`).join('') + t.versions.map((v) => `<span class="tag ver">${esc(v)}</span>`).join('');
  return tags;
}

const enTete = (c) => (L.heads.get(c.s) || []).some((b) => b.type === 'active') || c.s === D.main.locale;
const estHors = (c) => !!mise && !mise.set.has(c.s);

function rowHtml(r, i, flat) { // `flat` : un résultat de recherche, qui porte son rond quand l'arbre n'est pas là pour le montrer
  const c = r.c, sj = parseSubj(c.m), head = enTete(c);
  const kind = [sj.type, sj.scope].filter(Boolean).join(' · ');
  const svg = flat && !aPart() ? `<svg width="${PAD * 2}" height="${ROW}" aria-hidden="true">${nodeSvg(r, PAD, ROW / 2, head, apercuDans(c.s))}</svg>` : '';
  const fresh = (lastSeen && c.t > lastSeen ? ' nouveau' : '') + (!flat && estHors(c) ? ' hors' : ''), f = L.fusions.get(c.s), q = f || L.lignes.get(c.s);
  if (q) { // la ligne d'une PR passée ; dans l'arbre, la toucher montre ses commits, la retoucher les range
    const cle = 'pr:' + num(q.numero), pli = !flat && num(q.commits) > 0, quoi = `#${num(q.numero)} ${f ? `fusionnée<span class="dans"> dans ${BRANCHE}</span>` : q.etat === 'MERGED' ? 'fusionnée' : 'fermée'}`;
    return `<div class="row fusion${fresh}" style="--c:${L.color[cle] || 'var(--grey)'}" role="listitem" tabindex="0" data-i="${i}"${pli ? ` data-mise="${cle}" aria-expanded="${!!mise && mise.cle === cle}"` : ''}>${svg}
    <div class="txt"><div class="subj">${esc(parseSubj(q.titre).text)}</div>
    <div class="meta2"><span>${flat ? dayMonth(c.t) + ' ' : ''}${hhmm(c.t)}</span>${pli ? `<span class="quoi">${quoi}</span>` : `<button class="quoi" data-mise="${cle}">${quoi}</button>`}<span class="nb">${plural(num(q.commits), 'commit')}${q.jetons ? ` · ${coutTexte(q.jetons)}` : ''}${pli ? ICON.bas : ''}</span>${rowTags(r, flat)}</div></div></div>`;
  }
  return `<div class="row${head ? ' head' : ''}${fresh}" role="listitem" tabindex="0" data-i="${i}">${svg}
    <div class="txt"><div class="subj">${esc(sj.text)}</div>
    <div class="meta2"><span>${flat ? new Date(c.t * 1000).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' }) + ' ' : ''}${hhmm(c.t)}</span>${kind ? `<span>${esc(kind)}</span>` : ''}${rowTags(r, flat)}<span class="sha">${c.s.slice(0, 7)}</span></div></div></div>`;
}

export function renderGraph(force) {
  const sig = D.commits.length + ':' + (D.commits[0] || {}).s + ':' + D.main.locale + ':' + (D.livraisons || []).map((x) => x.composant + x.version + x.sha).join(',') + ':' + (D.passees || []).map((q) => q.numero + q.tete + (q.jetons ? coutTexte(q.jetons) : '')).join(',') +
    ':' + D.branches.map((b) => b.nom + b.tete + b.type).join(',') +
    ':' + apercus().filter((x) => x.etat === 'pret').map((x) => x.sha).join(',');
  compter();
  if (sig === graphSig && !force) return;
  graphSig = sig;
  L = computeLayout(!query && !mise);
  if (mise) { // la même PR, sur les données neuves
    const neuve = miseDe(mise.cle);
    if (neuve) mise = { ...neuve, ouverts: mise.ouverts, retour: mise.retour };
    else { rendered = mise.retour.n; mise = null; }
  }
  drawGraph(Math.max(160, rendered));
}

function compter() { // combien de commits : dans la tête de l'arbre quand il a la sienne
  const fresh = lastSeen ? D.commits.filter((c) => c.t > lastSeen).length : 0, first = D.commits[D.commits.length - 1];
  const neufs = fresh ? `<span class="new">${fresh > 1 ? `${fresh} nouveaux` : '1 nouveau'}</span>` : '';
  const depuis = first ? `${D.commits.length.toLocaleString('fr-FR')} commits depuis le ${new Date(first.t * 1000).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' })}` : '';
  $('#arbre-count').textContent = depuis;
  $('#hist-count').innerHTML = [neufs, aPart() ? '' : depuis].filter(Boolean).join(' · ');
}

function drawGraph(n = 160) {
  if (L.plie !== (!query && !mise)) L = computeLayout(!query && !mise); // la recherche et une mise en avant lisent l'arbre entier
  etaler(aPart() ? $('#arbre').clientWidth : 0);
  meneur = null;
  viser(null);
  $('#graph').style.minHeight = '';
  $('#graph').innerHTML = $('#arbre .dessin').innerHTML = '';
  rendered = bas = 0;
  jours = []; traitsY = []; rangs = [];
  if (query) renderSearch();
  else if (mise) renderMise();
  else renderMore(n);
  renderRepere();
}

function dayHtml(r, dessin, t) {
  jours.push({ y: bas, t });
  dessin.passe(r.before, r.bc, bas, DAY);
  bas += DAY;
  return `<div class="day"><span>${dayLabel(t)}</span></div>`;
}

function block(i, dessin, prev) { // le texte d'une ligne ; son dessin va dans la colonne de l'arbre, à la même hauteur
  const r = L.rows[i], trait = traitHtml(r, i);
  let h = '';
  if (prev === null || dayKey(L.rows[prev].c.t) !== dayKey(r.c.t)) {
    h += dayHtml(r, dessin, r.c.t);
  }
  if (trait) { traitsY.push({ y: bas, i }); dessin.passe(r.before, r.bc, bas, TRAIT); bas += TRAIT; }
  rangs.push({ y: bas, r });
  dessin.ligne(r, bas, enTete(r.c), apercuDans(r.c.s), estHors(r.c));
  bas += ROW;
  return h + trait + rowHtml(r, i);
}

function renderMore(n = 160) {
  if (!L || query || mise || (rendered && rendered >= L.rows.length)) return;
  const dessin = dessiner(bas), end = Math.min(rendered + n, L.rows.length), suite = rendered > 0;
  let h = '';
  for (let i = rendered; i < end; i++) h += block(i, dessin, i ? i - 1 : null);
  $('#graph').insertAdjacentHTML('beforeend', h);
  $('#arbre .dessin').insertAdjacentHTML('beforeend', dessin.svg(bas));
  rendered = end;
  if (suite) cadrer();
}

function reach(start, stop) {
  const seen = new Set(), todo = [start];
  while (todo.length) {
    const c = L.commit.get(todo.pop());
    if (!c || seen.has(c.s) || stop.has(c.s)) continue;
    seen.add(c.s);
    todo.push(...c.p);
  }
  return seen;
}

function miseDe(cle) { // « pr:<n°> » ou « branche:<nom> »
  const n = cle.startsWith('pr:') ? Number(cle.slice(3)) : 0;
  const b = D.branches.find((x) => (n ? x.pr && x.pr.numero === n && x.pr.etat === 'OPEN' : 'branche:' + x.nom === cle));
  const q = n && !b ? (D.passees || []).find((x) => x.numero === n) : null;
  const tip = b ? b.tete : q && q.tete, main = reach(D.main.tete, new Set());
  // Vraie fusion : la tête est dans main ; on s'arrête à ce que main avait avant elle.
  const stop = q && q.fusion && main.has(tip) ? reach((L.commit.get(q.fusion) || { p: [] }).p[0], new Set()) : main;
  const set = tip ? reach(tip, stop) : new Set(), own = set.size;
  for (const c of D.commits) if (n && (c.pr === n || (q && q.fusion === c.s))) set.add(c.s); // le commit de fusion
  if (!set.size) return null;
  const f = n && D.fusions && D.fusions[n];
  return { cle, set, nombre: own || set.size, nom: n ? '#' + n : short(b.nom), titre: b ? titleOf(b) : cap(parseSubj((q || f || {}).titre || '').text),
    couleur: b ? L.color[b.nom] : L.color[cle] || 'var(--grey)', branche: b ? b.nom : '', fusion: q && q.fusion && L.commit.has(q.fusion) ? q.fusion : '' };
}

export function mettreEnAvant(cle, ligne, clavier) { // ligne : la ligne d'une PR touchée dans l'arbre, qui reste où elle est à l'écran
  const ancre = ligne && L.rows[+ligne.dataset.i] ? { s: L.rows[+ligne.dataset.i].c.s, y: ligne.getBoundingClientRect().top, clavier } : null;
  if (mise && mise.cle === cle) return quitterMise(ancre);
  const m = miseDe(cle);
  if (!m) return toast('Commits introuvables');
  const retour = mise ? mise.retour : { y: vue().scrollTop, x: $('#arbre').scrollLeft, n: query ? 160 : rendered };
  closeSheet();
  if (query) { query = $('#q').value = ''; $('#q-clear').hidden = true; }
  mise = { ...m, ouverts: new Set(), retour };
  drawGraph();
  montrerVoie(Math.max(0, ...rangs.filter(({ r }) => mise.set.has(r.c.s)).map(({ r }) => r.col)));
  if (!caler(ancre)) scrollToGraph();
}

export function quitterMise(ancre) {
  const { x, y, n } = mise.retour;
  mise = null;
  drawGraph(Math.max(160, n));
  $('#arbre').scrollLeft = x;
  if (!caler(ancre)) vue().scrollTo({ top: y });
}

function caler(ancre) { // d'un dessin de l'arbre au suivant, la ligne touchée ne bouge pas à l'écran
  const el = ancre && document.querySelector(`#graph .row[data-i="${L.rows.findIndex((r) => r.c.s === ancre.s)}"]`);
  if (!el) return false;
  const v = vue(), manque = v.scrollTop + el.getBoundingClientRect().top - ancre.y - (v.scrollHeight - (caseDe() ? v.clientHeight : window.innerHeight));
  if (manque > 0) { // l'arbre replié autour d'une PR est court : la page garde de quoi défiler
    $('#graph').style.minHeight = `${$('#graph').offsetHeight + manque}px`;
    cadrer();
  }
  v.scrollBy(0, el.getBoundingClientRect().top - ancre.y);
  if (ancre.clavier) el.focus({ preventScroll: true });
  return true;
}

// Le haut du graphe juste sous le repère collé (sa place au repos se déduit du graphe : collé, il ne la dit plus).
function scrollToGraph() {
  const bar = $('#repere'), v = vue();
  if (caseDe()) $('[data-widget="historique"]').scrollIntoView({ block: 'nearest' });
  v.scrollTo({ top: v.scrollTop - (caseDe() ? v.getBoundingClientRect().top : 0) + $('#graph').getBoundingClientRect().top + DAY - bar.offsetHeight - (parseFloat(getComputedStyle(bar).top) || 0) });
}
const UNFOLD = 60; // commits dépliés d'un geste

function renderMise() {
  const dessin = dessiner(0), rows = L.rows;
  let h = '', prev = null, from = -1;
  const first = rows.findIndex((r) => mise.set.has(r.c.s) || mise.ouverts.has(r.c.s));
  if (first > 0) { h = dayHtml(rows[0], dessin, rows[first].c.t); prev = first; } // sa date au-dessus du premier repli, que le repère couvrirait
  for (let i = 0; i <= rows.length; i++) {
    const r = rows[i];
    if (r && !mise.set.has(r.c.s) && !mise.ouverts.has(r.c.s)) { if (from < 0) from = i; continue; }
    if (from >= 0) { h += foldHtml(from, i, dessin); from = -1; }
    if (r) { h += block(i, dessin, prev); prev = i; }
  }
  $('#graph').innerHTML = h;
  $('#arbre .dessin').innerHTML = dessin.svg(bas);
  rendered = rows.length;
}

function foldHtml(a, b, dessin) { // les commits a…b-1, en une ligne
  const top = L.rows[a], last = L.rows[b - 1], mid = PLI / 2, versions = [], tirets = ' stroke-dasharray="3 3"';
  dessin.passe(top.before, top.bc, bas, mid, tirets);
  dessin.passe(last.after, last.ac, bas + mid, mid, tirets);
  for (let i = a; i < b; i++) { const t = L.traits.get(L.rows[i].c.s); if (t) versions.push(...t.prod.map((x) => x.texte), ...t.versions); }
  traitsY.push({ y: bas, i: b - 1 });
  bas += PLI;
  const passes = [...new Set(versions)];
  return `<button class="pli" data-pli="${a}:${b}"><span>${(b - a).toLocaleString('fr-FR')} commit${b - a > 1 ? 's' : ''}${passes.length ? `<small>${passes.length > 2 ? `${passes.length} versions` : passes.map(esc).join(' · ')}</small>` : ''}</span></button>`;
}

export function unfold(range) {
  const [a, b] = range.split(':').map(Number), from = a ? a : Math.max(a, b - UNFOLD); // au plus près de la PR
  for (let i = from; i < Math.min(b, from + UNFOLD); i++) mise.ouverts.add(L.rows[i].c.s);
  const anchor = L.rows[a ? a - 1 : b] || L.rows[b - 1], y = rowTop(anchor);
  drawGraph();
  vue().scrollBy(0, rowTop(anchor) - y);
}
const rowTop = (r) => { const el = document.querySelector(`.row[data-i="${L.rows.indexOf(r)}"]`); return el ? el.getBoundingClientRect().top : 0; };

// ── L'arbre, à côté de sa liste ou dans sa case ───────────────────────────────────────────────
// Sur un ordinateur, l'arbre a sa case (grille.js) et la liste la sienne : mêmes hauteurs, un seul défilement. Ailleurs la place
// manque : il tient devant la marge gauche des lignes. Sur un téléphone, quatre branches au plus, main comprise ; sur une tablette,
// toutes, tant que la liste garde la moitié de la case. Le reste se fait glisser : c'est l'arbre entier qui défile, d'un seul tenant.
const VOIES = 4;
const auTelephone = () => $('#grille').dataset.ecran === 'telephone';
const aPart = () => !$('#frise').contains($('#colonne'));
let cadre = 0;

export function logerArbre(ou) { // ou : le corps de sa case, ou rien
  const colonne = $('#colonne'), la = ou || $('#frise');
  if (colonne.parentNode === la) return;
  la.prepend(colonne);
  if (ou) $('.tete', colonne).append($('#cote')); else $('#mise').after($('#cote'));
  $('.hist').classList.toggle('seule', !!ou);
  if (!L) return;
  compter();
  drawGraph(Math.max(160, rendered));
}

function cadrer() {
  if (!L) return;
  const arbre = $('#arbre'), liste = $('.defile'), dessin = $('#arbre .dessin'), large = aPart(), entier = query && !large ? 0 : graphWidth();
  cadre = large ? arbre.clientWidth : Math.min(entier, auTelephone() ? graphWidth(VOIES) : Math.max(graphWidth(VOIES), Math.round($('.hist').clientWidth / 2)));
  $('.hist').style.setProperty('--arbre', `${large ? 10 : cadre}px`); // la marge des lignes ; à part, celle de leur titre
  $('#frise').style.setProperty('--haut', `${bas}px`);
  dessin.style.width = `${entier}px`;
  dessin.style.marginTop = large ? `${$('#mise').offsetHeight}px` : ''; // la PR mise en avant pousse la liste d'autant
  dessin.style.height = large ? `${liste.scrollHeight - liste.clientHeight + arbre.clientHeight - $('#mise').offsetHeight}px` : ''; // les deux finissent ensemble
  $('#grille').style.setProperty('--tete', `${$('.hist .tete').offsetHeight}px`); // les titres des trois colonnes, sur une ligne
  $('#grille').style.setProperty('--titre', `${$('.hist h2').offsetTop}px`);
  accorder();
}

// Un seul défilement pour deux cases : celle qu'on touche mène, l'autre suit.
let meneur = null;
function accorder() {
  if (!aPart()) return;
  const arbre = $('#arbre'), liste = $('.defile'), [de, vers] = meneur === arbre ? [arbre, liste] : [liste, arbre];
  if (Math.abs(de.scrollTop - vers.scrollTop) >= 1) vers.scrollTop = de.scrollTop;
}
for (const el of [$('#arbre'), $('.defile')]) for (const geste of ['wheel', 'touchstart', 'pointerdown', 'keydown', 'focusin']) el.addEventListener(geste, () => { meneur = el; }, { passive: true });

function montrerVoie(i) { // la branche mise en avant entre dans le cadre ; déjà vue, rien ne bouge
  const el = $('#arbre'), x = X(i);
  if (x + PAD > el.scrollLeft + cadre) el.scrollLeft = x + PAD - cadre;
  else if (x - PAD < el.scrollLeft) el.scrollLeft = x - PAD;
}

// Des branches hors du cadre, à la hauteur qu'on lit : leur nombre et de quel côté, dans le repère, et un bord estompé.
function direCote() {
  const v = caseDe(), haut = $('#repere').getBoundingClientRect().bottom - $('#graph').getBoundingClientRect().top;
  const fond = haut + (v ? v.clientHeight : window.innerHeight), x = $('#arbre').scrollLeft, voies = new Set();
  for (let k = Math.max(0, combien(rangs, haut) - 1); k < rangs.length && rangs[k].y < fond; k++) {
    voies.add(rangs[k].r.col);
    rangs[k].r.before.forEach((sha, i) => { if (sha) voies.add(i); });
  }
  const nombre = (f) => [...voies].filter((i) => f(X(i))).length;
  const droite = nombre((a) => a > x + cadre - 4), gauche = nombre((a) => a < x + 4), el = $('#cote'), n = droite || gauche;
  $('#colonne').classList.toggle('a-droite', !!droite);
  $('#colonne').classList.toggle('a-gauche', !!gauche);
  if (el.hidden !== !n) el.hidden = !n;
  if (!n || el.dataset.vu === `${droite}:${gauche}`) return;
  el.dataset.vu = `${droite}:${gauche}`;
  el.textContent = droite ? `+${n} ›` : `‹ +${n}`;
  el.setAttribute('aria-label', `Arbre : ${plural(n, 'branche')} à ${droite ? 'droite' : 'gauche'}, hors du cadre`);
}
$('#cote').addEventListener('click', () => { // sans doigt ni pavé tactile : un cadre plus loin, puis retour à main
  const el = $('#arbre'), pas = Math.max(cadre - PAD * 2, PAD);
  el.scrollTo({ left: $('#colonne').classList.contains('a-droite') ? el.scrollLeft + pas : 0, behavior: 'smooth' });
});
// Chaque hauteur de l'arbre est celle d'une ligne de la liste : l'y toucher, c'est toucher la ligne ; la survoler, la montrer des deux côtés.
function ligneA(e) {
  const l = $('#graph').children, y = e.clientY - $('#arbre .dessin').getBoundingClientRect().top;
  let a = 0, b = l.length;
  while (a < b) { const m = (a + b) >> 1; if (l[m].offsetTop <= y) a = m + 1; else b = m; }
  const el = l[a - 1];
  return el && y < el.offsetTop + el.offsetHeight && el.matches('[data-i],[data-pli]') ? el : null;
}
let visee = null;
function viser(el) {
  if (el === visee) return;
  visee?.classList.remove('visee');
  visee = el;
  el?.classList.add('visee');
  const bande = $('#arbre .bande');
  bande.hidden = !el || !aPart();
  if (el) Object.assign(bande.style, { top: `${el.offsetTop + (aPart() ? $('#mise').offsetHeight : 0)}px`, height: `${el.offsetHeight}px` });
}
$('#arbre').addEventListener('click', (e) => { e.stopPropagation(); ligneA(e)?.click(); });
$('#arbre').addEventListener('pointermove', (e) => { if (e.pointerType === 'mouse') viser(ligneA(e)); });
$('#graph').addEventListener('pointerover', (e) => { if (e.pointerType === 'mouse') viser(e.target.closest('[data-i],[data-pli]')); });
for (const el of [$('#arbre'), $('#graph')]) el.addEventListener('pointerleave', () => viser(null));

let largeurs = '';
const veille = new ResizeObserver(() => { // une case change de largeur, ou la page d'écran : le cadre suit ; l'arbre dans sa case se redessine
  const vues = [$('.hist').clientWidth, $('#arbre').clientWidth].join(':'), change = aPart() && L && vues !== largeurs;
  largeurs = vues;
  if (change) drawGraph(Math.max(160, rendered)); else cadrer();
  repereFrame = repereFrame || requestAnimationFrame(moveRepere);
});
for (const el of [$('.hist'), $('.hist .tete'), $('#colonne')]) veille.observe(el);

function renderRepere() {
  const bar = $('#repere');
  bar.hidden = !!query || !L || !L.rows.length;
  $('#mise').innerHTML = !mise ? '' : `<div class="mise" style="--c:${mise.couleur}"><span class="swatch" style="background:var(--c)"></span>
    <${mise.branche ? `button data-branch="${esc(mise.branche)}"` : mise.fusion ? `button data-fiche="${esc(mise.fusion)}"` : 'div'} class="nom"><b>${esc(mise.nom)}</b><span>${esc(mise.titre)}</span><small>${plural(mise.nombre, 'commit')}</small></${mise.branche || mise.fusion ? 'button' : 'div'}>
    <button class="icon-btn" data-act="mise" aria-label="Tout l'historique"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M18 6 6 18"/><path d="m6 6 12 12"/></svg></button></div>`;
  repereVu = '';
  cadrer(); // la PR mise en avant compte dans les hauteurs
  moveRepere();
}

const combien = (list, y) => { // les marques au-dessus de y (listes triées)
  let a = 0, b = list.length;
  while (a < b) { const m = (a + b) >> 1; if (list[m].y <= y) a = m + 1; else b = m; }
  return a;
};
const lastAbove = (list, y) => list[combien(list, y) - 1]; // la dernière
let repereVu = '', repereFrame = 0;

function moveRepere() {
  repereFrame = 0;
  const bar = $('#repere');
  const v = caseDe();
  if (v && v.scrollHeight - v.scrollTop - v.clientHeight < 1200) renderMore(); // la marge de l'observateur, plus bas, ne vaut que pour la page
  if (bar.hidden) return;
  direCote();
  const here = $('#repere .ici'), y = here.getBoundingClientRect().top - $('#graph').getBoundingClientRect().top;
  bar.classList.toggle('colle', y > 1);
  const etroit = $('.hist').clientWidth < 600, day = lastAbove(jours, y + DAY / 2) || jours[0], trait = lastAbove(traitsY, y + DAY - TRAIT);
  const seen = `${day ? dayKey(day.t) : ''}:${trait ? trait.i : -1}:${etroit}`;
  if (seen === repereVu) return;
  repereVu = seen;
  here.innerHTML = `<b>${day ? dayLabel(day.t, etroit) : ''}</b><span class="passages">${trait ? passagesAt(trait.i).map((x) =>
    `<span class="${x.prod ? 'prod' : ''}"><i></i>${esc(x.texte)}</span>`).join('') : ''}</span>`;
}

// Dans quelles versions est le commit i : le dernier passage de chaque composant au-dessus de lui, le plus proche d'abord ;
// `prod` : cette version-là est partie en production (une plus récente ne compte pas).
function passagesAt(i) {
  return [...L.passages].map(([, list]) => {
    const past = list.filter((x) => x.i <= i), last = past[past.length - 1];
    return last ? { ...last, prod: past.some((x) => x.prod && x.texte === last.texte) } : null;
  }).filter(Boolean).sort((a, b) => b.i - a.i || b.texte.localeCompare(a.texte)); // à égalité : par nom, à rebours
}

// `capture` : ce qui défile dans une case ne remonte pas jusqu'à la fenêtre.
window.addEventListener('scroll', () => { accorder(); repereFrame = repereFrame || requestAnimationFrame(moveRepere); }, { passive: true, capture: true });
window.addEventListener('resize', () => { repereFrame = repereFrame || requestAnimationFrame(moveRepere); });

function haystack(r) {
  if (r.hay === null) {
    const t = L.traits.get(r.c.s), q = L.passees.get(r.owner);
    r.hay = [r.c.m, r.c.s, q ? `#${q.numero} ${q.nom}` : r.owner, ...(t ? t.versions.concat(t.prod.map((x) => x.texte), t.prod.length ? 'production' : []) : []), r.c.pr ? '#' + r.c.pr : ''].join(' ').toLowerCase();
  }
  return r.hay;
}

function renderSearch() {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const hits = [];
  L.rows.forEach((r, i) => { if (words.every((w) => haystack(r).includes(w))) hits.push(i); });
  const vus = hits.slice(0, 300);
  if (aPart()) { // l'arbre garde de chacun son rond, sur sa branche
    const dessin = dessiner(0);
    for (const i of vus) { const r = L.rows[i]; dessin.noeud(r, bas, enTete(r.c), apercuDans(r.c.s)); bas += ROW; }
    $('#arbre .dessin').innerHTML = dessin.svg(bas);
  }
  $('#graph').innerHTML = hits.length
    ? vus.map((i) => rowHtml(L.rows[i], i, true)).join('')
    : '<div class="row" style="cursor:default;padding-left:16px"><span class="empty">Aucun commit</span></div>';
}
let qTimer = null;

$('#q').addEventListener('input', (e) => {
  clearTimeout(qTimer);
  qTimer = setTimeout(() => {
    query = e.target.value.trim();
    $('#q-clear').hidden = !query;
    if (!L) return;
    if (query && mise) { rendered = mise.retour.n; mise = null; }
    drawGraph();
  }, 120);
});

$('#q-clear').addEventListener('click', () => { const q = $('#q'); q.value = ''; q.dispatchEvent(new Event('input')); q.focus(); });
new IntersectionObserver((entries) => { if (entries[0].isIntersecting && L && !query && rendered < L.rows.length) renderMore(); }, { rootMargin: '1200px' }).observe($('#more'));
