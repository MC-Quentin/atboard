// Les fichiers joints au prochain message : choisis, collés ou déposés ; rangés par le service dès qu'ils sont là, nommés à
// l'agent par leur chemin. Une image est réduite ici ; le reste part tel quel.
import { $, esc, fail } from './base.js';
import { branchByName, canWrite } from './branches.js';
import { noter } from './brouillons.js';
import { F } from './fiche.js';
import { ICON } from './icones.js';
import { vers } from './reglages.js';
import { api } from './reseau.js';
import { renderComposer } from './saisie.js';
import { poids } from './textes.js';

const PLAFOND = 25 * 1024 * 1024, PAR_MESSAGE = 4; // comme conversations/jointes.py : images, et autant d'autres fichiers
const jointes = {}; // par branche : [{ id, nom, url, origine, taille }] ; nom vide tant que le fichier n'est pas rangé, url : une image
let dernier = 0;

export const jointesDe = (nom) => (jointes[nom] = jointes[nom] || []); // toujours le MÊME tableau : un transfert en cours y écrit
const placeDe = (b) => (b.neuve ? '~' : b.tache.nom); // une tâche pas encore lancée range les siens en brouillon
export const adresse = (place, nom) => vers(`/__versions/jointe/${encodeURIComponent(place)}/${encodeURIComponent(nom)}`);
const estImage = (nom) => /\.(jpg|png|webp|gif)$/.test(nom);

// Un fichier déjà rangé, retrouvé après un rechargement ou rendu par un envoi manqué.
export const dejaRange = (place, { nom, origine, taille }) => ({ id: ++dernier, nom, origine, taille, url: estImage(nom) ? adresse(place, nom) : '' });
export const enPieces = (liste) => ({ images: liste.filter((x) => x.url).map((x) => x.url), fichiers: liste.filter((x) => !x.url).map((x) => ({ origine: x.origine, taille: poids(x.taille) })) });

async function reduire(fichier) { // ce que l'agent verra : 2 576 points au plus, en JPEG (une image animée reste telle quelle)
  if (fichier.type === 'image/gif') return fichier;
  const url = URL.createObjectURL(fichier), img = new Image();
  try {
    img.src = url;
    await img.decode();
    const k = Math.min(1, 2576 / Math.max(img.naturalWidth, img.naturalHeight)), cv = document.createElement('canvas');
    cv.width = Math.max(1, Math.round(img.naturalWidth * k));
    cv.height = Math.max(1, Math.round(img.naturalHeight * k));
    const g = cv.getContext('2d');
    g.fillStyle = '#fff'; // sans fond, la transparence d'une capture deviendrait noire
    g.fillRect(0, 0, cv.width, cv.height);
    g.drawImage(img, 0, 0, cv.width, cv.height);
    return await new Promise((ok) => cv.toBlob(ok, 'image/jpeg', 0.9));
  } catch { return null; } finally { URL.revokeObjectURL(url); }
}

async function ranger(b, item, fichier) { // rend pourquoi il n'est pas rangé, ou rien
  const corps = item.url ? await reduire(fichier) : fichier;
  if (!corps) return 'image illisible';
  if (item.arret.signal.aborted) return '';
  const r = await api('joindre/' + encodeURIComponent(placeDe(b)), { method: 'POST', signal: item.arret.signal, body: corps,
    headers: { 'Content-Type': item.url ? corps.type || 'image/jpeg' : 'application/octet-stream', 'X-atboard-Nom': encodeURIComponent(item.origine) } }).catch(() => null);
  if (r && r.ok && r.body.nom) { item.nom = r.body.nom; return ''; }
  return (r && (r.body.erreur || (r.status === 413 && '25 Mo au plus'))) || 'service injoignable';
}

async function joindre(fichiers) {
  const f = F, b = f && branchByName(f.nom);
  if (!b || !canWrite(b) || f.onglet !== 'conversation') return;
  const liste = jointesDe(b.nom), refus = [], montrer = () => { if (b.neuve) noter(b.nom); if (F && F.nom === b.nom) renderComposer(b); };
  await Promise.all(fichiers.map(async (fichier) => {
    const image = fichier.type.startsWith('image/'), dit = image ? 'Image' : `« ${fichier.name} »`;
    if (liste.filter((x) => !!x.url === image).length >= PAR_MESSAGE) return refus.push(`${PAR_MESSAGE} ${image ? 'images' : 'fichiers'} au plus par message`);
    if (!image && fichier.size > PLAFOND) return refus.push(`${dit} pas joint : 25 Mo au plus`);
    const item = { id: ++dernier, nom: '', url: image ? URL.createObjectURL(fichier) : '', origine: fichier.name || '', taille: fichier.size, arret: new AbortController() };
    liste.push(item);
    montrer();
    const erreur = await ranger(b, item, fichier);
    if (erreur && liste.includes(item)) { // retiré entre-temps : rien à dire
      liste.splice(liste.indexOf(item), 1);
      refus.push(`${dit} pas ${image ? 'jointe' : 'joint'} : ${erreur}`);
    }
    montrer();
  }));
  if (refus.length) fail([...new Set(refus)].join(' · '));
}

export function retirer(id) {
  const b = branchByName(F.nom), liste = jointesDe(b.nom), k = liste.findIndex((i) => String(i.id) === id);
  if (k < 0) return;
  const [item] = liste.splice(k, 1); // sur place : les fichiers encore en route rejoignent la même liste
  if (item.arret) item.arret.abort();
  if (b.neuve) noter(b.nom);
  renderComposer(b);
}

// Trop long, un nom se coupe au milieu : sa fin porte l'extension.
const nomHtml = (nom) => `<b title="${esc(nom)}"><span>${esc(nom.slice(0, -12))}</span><span>${esc(nom.slice(-12))}</span></b>`;

export function jointesHtml(nom) { // au-dessus de la saisie
  const liste = jointesDe(nom);
  if (!liste.length) return '';
  return `<div class="jointes">${liste.map((x) => `<div class="${x.url ? '' : 'fichier'}${x.nom ? '' : ' attente'}">${x.url ? `<img src="${esc(x.url)}" alt="">`
    : `${ICON.fichier}<div>${nomHtml(x.origine)}<small>${x.nom ? '' : '<i class="tourne"></i>'}${poids(x.taille)}</small></div>`}<button data-retire="${x.id}" aria-label="Retirer ${x.url ? "l'image" : esc(x.origine)}"></button></div>`).join('')}</div>`;
}

// Dans la conversation : le nom et la taille ; toucher le télécharge, une fois rangé avec sa tâche.
export const piecesHtml = (fichiers, place) => (fichiers.length ? `<div class="pieces">${fichiers.map((x) => {
  const dedans = `${ICON.fichier}${nomHtml(x.origine)}<small>${esc(x.taille)}</small>`;
  return place && x.nom ? `<a class="piece" href="${esc(adresse(place, x.nom))}" download="${esc(x.origine)}">${dedans}</a>` : `<span class="piece">${dedans}</span>`;
}).join('')}</div>` : '');

document.addEventListener('change', (e) => {
  if (e.target.id !== 'c-fichier') return;
  joindre([...e.target.files]);
  e.target.value = '';
});

document.addEventListener('paste', (e) => { // un fichier ou une image collés dans la saisie se joignent
  const fichiers = e.target.id === 'c-msg' && e.clipboardData ? [...e.clipboardData.files] : [];
  if (fichiers.length) { e.preventDefault(); joindre(fichiers); }
});

// Déposer un fichier n'importe où sur la fiche le joint ; à côté, le navigateur quitterait la page pour l'ouvrir.
const porte = (e) => !!(F && $('#c-msg') && e.dataTransfer && [...e.dataTransfer.types].includes('Files'));

document.addEventListener('dragover', (e) => {
  if (!porte(e)) return;
  e.preventDefault();
  e.dataTransfer.dropEffect = 'copy';
  $('.sheet').classList.add('depose');
});

document.addEventListener('dragleave', (e) => { if (!e.relatedTarget) $('.sheet').classList.remove('depose'); });

document.addEventListener('drop', (e) => {
  $('.sheet').classList.remove('depose');
  if (!porte(e)) return;
  e.preventDefault();
  joindre([...e.dataTransfer.files]);
});
