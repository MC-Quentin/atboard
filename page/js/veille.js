// Mettre une tâche en veille d'un geste : son agent s'arrête, sa session se ferme et rend sa mémoire ; un message la rouvre là où elle en était.
import { busy, fail, toast } from './base.js';
import { auTravail, branchByName, suivies } from './branches.js';
import { render } from './cartes.js';
import { D } from './etat.js';
import { F, renderFiche } from './fiche.js';
import { api, post, schedule } from './reseau.js';
import { rendre } from './saisie.js';

// Le bouton dit tout ce qu'il fait : un agent au travail y perd son tour en cours.
export const veilleButton = (b) => `<button class="btn sec" data-act="veille">${auTravail(b) ? 'Arrêter et mettre en veille' : 'Mettre en veille'}</button>`;

const mises = {}; // tâche → quand (l'heure du service) : des données calculées avant ce geste la disent encore ouverte
export function tenirVeille() {
  for (const { tache } of suivies()) {
    if (!tache || !(mises[tache.nom] >= D.genere)) continue;
    tache.session = false;
    if (tache.conversation) Object.assign(tache.conversation, { veille: true, etat: 'attend', detail: null });
  }
}

export async function mettreEnVeille(btn, malgre) { // malgre : il a lu ce que la session laisse tourner, et le veut quand même
  const b = F && branchByName(F.nom), f = F;
  if (!b || !b.tache) return;
  const r = await busy(btn, 'Mise en veille', () => post('veille', { tache: b.tache.nom, malgre: !!malgre }).catch(() => null));
  schedule(1500);
  if (!r || !r.ok) return dire(f, `Pas en veille : ${(r && r.body.erreur) || 'service injoignable'}`);
  if (r.body.etat === 'reste') {
    const n = r.body.programmes.length;
    return dire(f, `${n > 1 ? `${n} programmes tournent encore et s'arrêteraient` : "Un programme tourne encore et s'arrêterait"} avec elle : ${r.body.programmes.join(', ')}`, ['veille-malgre', 'Mettre en veille quand même']);
  }
  mises[b.tache.nom] = r.body.t;
  tenirVeille();
  if (r.body.arret === 'message') {
    if (!f.conv) f.conv = (await api(`conversation/${encodeURIComponent(b.tache.nom)}`).catch(() => ({}))).body || null; // parti d'un autre appareil : ses mots sont dans le journal
    rendre(b, f);
  }
  render();
  if (F === f) renderFiche(true);
  toast(r.body.arret === 'message' ? 'En veille, ton message est revenu' : 'En veille · un message la rouvre');
}

// Une autre fiche a pu s'ouvrir entre-temps : ce qui concerne celle-ci ne s'y écrit pas.
const dire = (f, texte, action) => (F === f ? fail(texte, action) : toast(texte));
