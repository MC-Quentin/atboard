// Le graphe en flammes : la racine en haut, ce qu'elle appelle dessous, chaque bloc large comme ce qu'il prend. Un toucher agrandit un bloc et
// dit tout de lui ; ceux d'où il vient restent au-dessus, un toucher y revient. Au clavier : les flèches vont d'un bloc à l'autre.
import { $, esc } from './base.js';
import { ancetres, blocs, dire, mesure, nomDe, part, voisins } from './labarbre.js';
import { plural } from './textes.js';

const TEINTES = 6; // styles/lab.css : --f1 à --f6 ; au-delà, gris
const ECRIT = 44; // en points : son bord, ses marges et trois lettres. Plus étroit, un bloc ne montre que sa couleur
let G = null; // { el, profil, piste, z, avant, vide, teintes, ecarts, pire, vus }

// La couleur suit la famille, pas son rang du moment : la même dans toutes les pistes d'un profil. Sans famille : la bibliothèque, puis le fichier.
export function teintesDe(profil) {
  const poids = new Map(), sorte = (n) => n[1] || n[4] || '';
  for (const p of profil.pistes) {
    if (p.unite === 'octets') continue;
    p.noms.forEach((n, k) => { if (k) { const s = sorte(profil.noms[n]); if (s) poids.set(s, (poids.get(s) || 0) + p.propre.reduce((t, x) => t + x[k], 0)); } });
  }
  const gros = [...poids].sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1)).slice(0, TEINTES).map(([nom]) => nom);
  return { de: (n) => gros.indexOf(sorte(n)) + 1, noms: gros };
}

function bloc(b) {
  const { profil, piste: p } = G, muet = b.l * G.largeur < ECRIT, place = `left:${(100 * b.x).toFixed(3)}%;width:${(100 * b.l).toFixed(3)}%;--r:${b.rang}`;
  if (b.k === -1) return `<span class="fl fin" style="${place}" title="${plural(b.combien, 'poste')} trop fin${b.combien > 1 ? 's' : ''}"></span>`;
  if (b.k === -2) return `<span class="fl rien${muet ? ' muet' : ''}" style="${place}" title="Non attribué">${muet ? '' : '(non attribué)'}</span>`;
  const n = nomDe(profil, p, b.k), m = mesure(p, b.k), e = G.ecarts && G.ecarts[b.k];
  // L'écart se dit aussi en texte : la couleur n'est jamais seule.
  const force = e ? Math.round(100 * Math.min(1, Math.abs(e[0]) / G.pire)) : 0, cls = e ? (force < 5 ? 'egal' : e[0] > 0 ? 'grossi' : 'maigri') : `f${G.teintes.de(n)}`;
  return `<button class="fl ${cls}${muet ? ' muet' : ''}" style="${place}${e ? `;--e:${force}%` : ''}" data-k="${b.k}" tabindex="-1" aria-label="${esc(`${n[0]}, ${part(m.partTotal)}${e ? `, ${ecartDe(e, p)}` : ''}`)}">${muet ? '' : esc(n[0])}</button>`;
}

const ecartDe = ([ecart, avant], p) => {
  const dit = p.unite === 'octets' ? dire(Math.abs(ecart), p.unite) : `${part(Math.abs(ecart))} du temps`;
  return !avant ? 'nouveau' : Math.abs(ecart) < 1e-6 ? 'inchangé' : `${ecart > 0 ? '+' : '−'}\u00a0${dit}`;
};

function detail(k) {
  const { profil, piste: p } = G, memoire = p.unite === 'octets';
  if (!k) return `<b>${memoire ? 'Tout ce qui est compté' : 'Le passage entier'}</b><small>Touche un bloc pour l'agrandir. Sa largeur est ce qu'il prend, avec tout ce qu'il appelle.</small>`;
  const n = nomDe(profil, p, k), m = mesure(p, k), e = G.ecarts && G.ecarts[k], ou = [n[1], n[2] && `${n[2]}${n[3] ? `:${n[3]}` : ''}`, n[4]].filter(Boolean).join(' · ');
  return `<b>${esc(n[0])}</b>${ou ? `<small>${esc(ou)}</small>` : ''}<dl><div><dt>${memoire ? 'En tout' : 'Temps total'}</dt><dd>${dire(m.total, p.unite)} <i>${part(m.partTotal)}</i></dd></div>
    <div><dt>${memoire ? 'À lui seul' : 'Temps propre'}</dt><dd>${dire(m.propre, p.unite)} <i>${part(m.part)}</i></dd></div>${m.appels ? `<div><dt>Appels</dt><dd>${Math.round(m.appels).toLocaleString('fr-FR')}</dd></div>` : ''}${e ? `<div><dt>Écart</dt><dd>${ecartDe(e, p)}</dd></div>` : ''}</dl>`;
}

function dessiner(viser) {
  const { el, piste: p, profil, z } = G, scene = $('.fl-scene', el), largeur = scene.clientWidth || 328, d = blocs(profil, p, z, largeur, G.vide), haut = z ? ancetres(p, z) : [];
  G.largeur = largeur;
  $('.fl-detail', el).innerHTML = detail(z);
  $('.fl-tetes', el).innerHTML = haut.map((k) => `<button class="fl-tete" data-k="${k}">${k ? esc(nomDe(profil, p, k)[0]) : 'Tout'}</button>`).join('') + `<button class="fl-tete ici" data-k="${z}" aria-current="true">${z ? esc(nomDe(profil, p, z)[0]) : 'Tout'}</button>`;
  scene.style.setProperty('--n', d.rangs);
  scene.innerHTML = d.blocs.map(bloc).join('');
  $('.fl-coupe', el).textContent = d.coupe ? 'La suite se montre en agrandissant un bloc.' : d.blocs.some((b) => b.k === -1) ? 'Les traits hachurés : des postes trop fins pour se toucher. Agrandis celui du dessus pour les voir.' : '';
  $('[data-fl="retour"]', el).disabled = !G.avant.length;
  const premier = scene.querySelector('button');
  if (premier) premier.setAttribute('tabindex', 0);
  if (viser) $('.fl-tete.ici', el).focus({ preventScroll: true });
}

export function agrandir(k, viser = false) {
  if (!G || k === G.z) return;
  G.avant.push(G.z);
  G.z = k;
  dessiner(viser);
}

function auClavier(e) {
  const ici = e.target.closest('.fl-scene [data-k]'), sens = { ArrowUp: 'parent', ArrowDown: 'enfant', ArrowLeft: -1, ArrowRight: 1 }[e.key];
  if (!ici || !sens) return;
  e.preventDefault();
  const v = voisins(G.piste, Number(ici.dataset.k)), k = typeof sens === 'string' ? v[sens] : v.freres[v.freres.indexOf(Number(ici.dataset.k)) + sens], la = k === undefined ? null : $(`.fl-scene [data-k="${k}"]`, G.el);
  if (la) { ici.setAttribute('tabindex', -1); la.setAttribute('tabindex', 0); la.focus(); }
}

function toucher(e) {
  const b = e.target.closest('[data-k]'), geste = e.target.closest('[data-fl]');
  if (b) return agrandir(Number(b.dataset.k), true);
  if (!geste) return undefined;
  if (geste.dataset.fl === 'retour' && G.avant.length) { G.z = G.avant.pop(); dessiner(true); }
  if (geste.dataset.fl === 'vide') { G.vide = !G.vide; geste.setAttribute('aria-pressed', G.vide); dessiner(); }
  return undefined;
}

const taille = new ResizeObserver(() => { // l'appareil tourne : d'autres blocs se touchent
  if (G && G.el.isConnected && Math.abs($('.fl-scene', G.el).clientWidth - G.largeur) > 8) dessiner();
});

// `ecarts` : [[écart, avant]] par nœud, quand deux profils se comparent. `oisif` : la part de ce qui n'est à aucun poste.
export function poser(el, { profil, piste, teintes, ecarts = null, oisif = 0 }) {
  G = { el, profil, piste, z: 0, avant: [], vide: oisif <= 0.5, teintes, ecarts, pire: Math.max(1e-9, ...(ecarts || []).slice(1).map((e) => Math.abs(e[0]))), largeur: 0 };
  const memoire = piste.unite === 'octets';
  const legende = ecarts ? '<span class="maigri">a maigri</span><span class="egal">pareil</span><span class="grossi">a grossi</span>'
    : [...teintes.noms.map((nom, k) => [nom, k + 1]), ['le reste', 0]].filter(([, k]) => piste.noms.some((n, i) => i && teintes.de(profil.noms[n]) === k)).map(([nom, k]) => `<span class="f${k}">${esc(nom)}</span>`).join('');
  el.innerHTML = `<div class="fl-gestes"><button class="btn sec sm" data-fl="retour" disabled>Revenir</button>${oisif > 0 && !memoire ? `<button class="btn sec sm" data-fl="vide" aria-pressed="${G.vide}">Avec le temps sans nom</button>` : ''}</div>
    <div class="fl-detail" role="status"></div><div class="fl-tetes"></div><div class="fl-scene" role="group" aria-label="Graphe en flammes"></div><p class="note fl-coupe"></p><p class="fl-legende">${legende}</p>`;
  el.onclick = toucher;
  el.onkeydown = auClavier;
  dessiner();
  taille.disconnect();
  taille.observe(el);
}
