// « Tester » (docs/tester.md) : un toucher ouvre la version d'une tâche dans un onglet, et vaut accord pour que son agent s'y serve de l'app. Ce fichier tient
// le bouton et l'état du test ; l'onglet et ce qui s'y passe sont au service (atboard/tester/).
//
// C'est un vrai formulaire vers un nouvel onglet : il s'ouvre dans le geste même, sans quoi un téléphone le bloque.
import { esc, toast } from './base.js';
import { proprio } from './branches.js';
import { ICON } from './icones.js';
import { APERCU, APP, BRANCHE, LAB, vers } from './reglages.js';
import { api, post } from './reseau.js';
import { hhmm } from './textes.js';

const RYTHME = 5000, VITE = 1500, LONG = 20000; // ms entre deux lectures : un bouton à l'écran ; juste après un toucher, pendant ce temps-là
let E = { demandes: [], essais: [] }, vite = 0, tour = null;

// '' : la branche principale. Pour elle, le test en cours est celui de la tâche qui l'a demandée, ou de personne.
const demandeDe = (nom) => E.demandes.find((d) => (nom ? d.tache === nom && !d.main : d.main));
const essaiDe = (nom) => E.essais.find((e) => e.etat !== 'fini' && (nom ? e.tache === nom && !e.main : e.main));
const finiDe = (nom) => E.essais.findLast((e) => e.etat === 'fini' && (nom ? e.tache === nom && !e.main : e.main) && Date.now() / 1000 - e.maj < 120);

function interieur(nom) {
  const e = essaiDe(nom), d = demandeDe(nom), f = !e && finiDe(nom), classe = nom ? `btn${d ? '' : ' sec'}` : 'minutes';
  if (e) {
    const dit = { prepare: 'Le test se prépare', ouvert: 'Le test s\'ouvre', actif: `L'agent ${e.occupe ? 'agit' : 'peut agir'} jusqu'à ${hhmm(e.jusqu)}` }[e.etat];
    return `<button type="button" class="${nom ? 'btn sec' : classe}" data-tester="${esc(e.id)}">${esc(dit)} · Arrêter</button>`;
  }
  const quoi = nom ? 'Tester' : `Tester ${esc(BRANCHE)} dans un onglet`, dit = d ? ' · l\'agent attend' : f ? ` · ${esc(f.fin)}` : '';
  return `<form method="post" action="${esc(vers('/__versions/tester/ouvrir'))}" target="_blank" rel="noopener" style="display:contents">
    <input type="hidden" name="${nom ? 'tache' : 'main'}" value="${esc(nom || '1')}"><button class="${classe}" title="Son agent s'y servira de l'app avec ta session, une demi-heure au plus">${ICON.eye}${quoi}${dit}</button></form>`;
}

// Le bouton de cette tâche ; sans nom, celui de la branche principale. '' : rien à tester ici.
export const testerHtml = (nom = '') => (LAB && proprio() && (nom ? APERCU : APP) ? `<span data-test-de="${esc(nom)}" style="display:contents">${interieur(nom)}</span>` : '');

async function lire() {
  clearTimeout(tour);
  const lieux = [...document.querySelectorAll('[data-test-de]')];
  if (lieux.length && !document.hidden) {
    const r = await api('tester/etat').catch(() => null);
    if (r && r.ok && r.body.essais) {
      E = r.body;
      for (const lieu of lieux) { const h = interieur(lieu.dataset.testDe); if (lieu.vu !== h) lieu.innerHTML = lieu.vu = h; }
    }
  }
  tour = setTimeout(lire, Date.now() < vite ? VITE : RYTHME);
}

if (LAB) {
  document.addEventListener('submit', (e) => { if (e.target.closest('[data-test-de]')) { vite = Date.now() + LONG; setTimeout(lire, 500); } });
  document.addEventListener('click', async (e) => {
    const bouton = e.target.closest('[data-tester]');
    if (!bouton) return;
    const r = await post('tester/arreter', { id: bouton.dataset.tester }).catch(() => null);
    toast(r && r.ok ? 'Test arrêté' : (r && r.body.erreur) || 'Le service ne répond pas');
    lire();
  });
  tour = setTimeout(lire, 800);
}
