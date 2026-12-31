// Le dessin des liens : quelques nœuds en étages et des traits entre eux, à la largeur d'un téléphone. En haut, ce qui utilise ; en bas, ce qui est
// utilisé. Aucune mesure de l'écran : une place est une part de la largeur, et les étages ont tous la même hauteur. Jamais tout un projet à la fois.
import { esc, num } from './base.js';

const NOEUDS = 12; // d'un dessin d'ensemble, au plus
export const VOISINS = 6; // de chaque côté d'un voisinage
const PAR_ETAGE = 3, TRAITS = 24, HAUT = 54, ECART = 36; // HAUT, ECART : ceux de explorateur.css, en pixels

export const SUPPOSE = '<span class="chip wait">supposé</span>';
// Pourquoi un lien n'est que supposé, ou de qui on le tient (atboard/impact/lieux.py).
const DITS = {
  entree: "importe ce paquet ; son fichier d'entrée est déduit",
  paquet: 'importe ce paquet, sans qu\'on sache quel fichier',
  nom: 'trouvé par son nom seulement',
  manifeste: 'dit en dépendre, sans import lu',
  graphe: 'dit par le graphe du projet, sans certitude',
  projet: 'dit par le projet'
};
export const sur = (genre) => genre === 'import' || genre === 'projet';
export const ditDe = (x) => esc([DITS[x.genre], x.raison].filter(Boolean).join(' : ')); // la raison vient du module du projet

const couper = (liste, n) => Array.from({ length: Math.ceil(liste.length / n) }, (_, i) => liste.slice(i * n, i * n + n));

// `etages` : [[{ id, nom, sous, geste, dit, ici }]] ; `traits` : [{ de, vers, doute, boucle }]. `nom` et `sous` sont déjà du HTML.
function tracer(etages, traits) {
  const places = new Map(), rangs = etages.flatMap((e) => couper(e, PAR_ETAGE)), haut = rangs.length * (HAUT + ECART) - ECART;
  rangs.forEach((rang, y) => rang.forEach((n, x) => places.set(n.id, { x: ((x + 0.5) / rang.length) * 100, y: y * (HAUT + ECART) })));
  const trait = ({ de, vers, doute, boucle }) => {
    const a = places.get(de), b = places.get(vers), descend = a.y < b.y, y1 = a.y + (descend ? HAUT : 0), y2 = b.y + (descend ? 0 : HAUT), milieu = (y1 + y2) / 2;
    return `<path${doute || boucle ? ` class="${[doute && 'doute', boucle && 'boucle'].filter(Boolean).join(' ')}"` : ''} d="M${a.x.toFixed(1)} ${y1}C${a.x.toFixed(1)} ${milieu} ${b.x.toFixed(1)} ${milieu} ${b.x.toFixed(1)} ${y2}"/>`;
  };
  const noeud = (n) => `<${n.geste ? 'button' : 'div'} class="ex-noeud${n.ici ? ' ici' : ''}"${n.geste || ''}${n.dit ? ` title="${esc(n.dit)}"` : ''}><b>${n.nom}</b>${n.sous ? `<small>${n.sous}</small>` : ''}</${n.geste ? 'button' : 'div'}>`;
  return `<div class="ex-dessin"><svg viewBox="0 0 100 ${haut}" preserveAspectRatio="none" style="height:${haut}px" aria-hidden="true">${traits.map(trait).join('')}</svg>
    ${rangs.map((rang) => `<div class="ex-etage">${rang.map(noeud).join('')}</div>`).join('')}</div>`;
}

const legende = (traits) => `<p class="note">En haut, ce qui utilise ; en bas, ce qui est utilisé.${traits.some((t) => t.doute) ? ' En pointillé : supposé, aucun import lu ne le montre en entier.' : ''}${traits.some((t) => t.boucle) ? ' En orange : un lien qui remonte, les deux s\'utilisent.' : ''}</p>`;

// Un nœud entre ceux qui l'utilisent et ceux qu'il utilise. Le même des deux côtés s'y voit deux fois.
export function voisinage(ici, dessus, dessous) {
  if (!dessus.length && !dessous.length) return '';
  const cote = (liste, ou) => liste.slice(0, VOISINS).map((n) => ({ ...n, id: `${ou} ${n.id}` })), a = cote(dessus, 'a'), b = cote(dessous, 'b'), centre = { ...ici, id: 'ici', ici: true };
  const traits = [...a.map((n) => ({ de: n.id, vers: 'ici', doute: n.doute })), ...b.map((n) => ({ de: 'ici', vers: n.id, doute: n.doute }))];
  const reste = [[dessus, 'au-dessus'], [dessous, 'en dessous']].filter(([l]) => l.length > VOISINS).map(([l, ou]) => `${l.length - VOISINS} de plus ${ou}`);
  return tracer([a, [centre], b].filter((e) => e.length), traits) + (reste.length ? `<p class="note">Non dessinés : ${reste.join(', ')}. La liste les donne.</p>` : '') + legende(traits);
}

// L'étage de chacun : sous tous ceux qui l'utilisent. Un lien qui ferme une boucle ne compte pas, et se dessine à part.
function etager(noms, traits) {
  const sortants = new Map(noms.map((n) => [n, []])), etat = new Map(), etage = new Map(noms.map((n) => [n, 0])), ordre = [];
  for (const t of traits) sortants.get(t.de).push(t);
  const suivre = (n) => { // douze nœuds au plus : la récursion ne va pas loin
    etat.set(n, 1);
    for (const t of sortants.get(n)) if (etat.get(t.vers) === 1) t.boucle = true; else if (!etat.has(t.vers)) suivre(t.vers);
    etat.set(n, 2);
    ordre.unshift(n);
  };
  const vises = new Set(traits.map((t) => t.vers));
  for (const n of [...noms.filter((x) => !vises.has(x)), ...noms]) if (!etat.has(n)) suivre(n);
  for (const n of ordre) for (const t of sortants.get(n)) if (!t.boucle) etage.set(t.vers, Math.max(etage.get(t.vers), etage.get(n) + 1));
  const out = [];
  for (const n of noms) (out[etage.get(n)] ||= []).push(n);
  return out.filter(Boolean);
}

// Les composants les plus reliés d'abord : `noeuds` : [{ id, nom, sous, geste }], `liens` : [{ de, vers, surs, supposes }].
export function ensemble(noeuds, liens) {
  const poids = (l) => num(l.surs) + num(l.supposes), relies = new Set(liens.flatMap((l) => [l.de, l.vers])), gardes = noeuds.filter((n) => relies.has(n.id)).slice(0, NOEUDS), la = new Set(gardes.map((n) => n.id));
  let traits = liens.filter((l) => la.has(l.de) && la.has(l.vers)).sort((a, b) => poids(b) - poids(a)).map((l) => ({ de: l.de, vers: l.vers, doute: !num(l.surs) }));
  if (!traits.length) return '';
  const tous = traits.length;
  traits = traits.slice(0, TRAITS);
  const dessines = new Set(traits.flatMap((t) => [t.de, t.vers])), restent = gardes.filter((n) => dessines.has(n.id)), par = new Map(restent.map((n) => [n.id, n]));
  const reste = [relies.size > restent.length && `les ${restent.length} composants les plus reliés, sur ${relies.size}`, tous > TRAITS && `les ${TRAITS} liens les plus forts, sur ${tous}`].filter(Boolean);
  return tracer(etager(restent.map((n) => n.id), traits).map((e) => e.map((id) => par.get(id))), traits) + (reste.length ? `<p class="note">Seulement ${reste.join(', et ')}. Touche un composant pour voir les siens.</p>` : '') + legende(traits);
}
