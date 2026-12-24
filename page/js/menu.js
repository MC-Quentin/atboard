// Le nom du projet, dans l'en-tête, est aussi le menu de ceux de la machine (socle/voisins.py). Chacun a son adresse, à garder ou à
// partager : une page de cette origine, ou d'une autre, et c'est alors une simple navigation. Ils viennent avec les données, donc à une
// session valide seulement : sans elle, la page n'en garde rien.
import { $, esc, go } from './base.js';
import { D } from './etat.js';
import { ICI } from './reglages.js';

export const projets = () => (D && D.projets) || []; // [{ id, nom, adresse }] ; vide : celui-ci est seul

export function renderMenu(session = true) {
  const h = session ? projets().map((p) => `<option value="${esc(p.id)}"${p.id === ICI ? ' selected' : ''}>${esc(p.nom)}</option>`).join('') : '';
  if (h !== renderMenu.html) $('#projets select').innerHTML = renderMenu.html = h;
  $('#projets').hidden = !h;
}

$('#projets select').addEventListener('change', (e) => {
  const p = projets().find((x) => x.id === e.target.value);
  if (p && p.id !== ICI) go(p.adresse);
});
window.addEventListener('pageshow', () => { $('#projets select').value = ICI; }); // revenu par « Précédent » : le navigateur garderait l'autre
