// Les cinq vues de la page et leur barre : sous le pouce sur un téléphone, dans l'en-tête sur un ordinateur. Chaque chose a sa vue, une seule
// (WIDGETS, dans grille.js) ; ce qui n'est à personne d'autre est dans « Plus ».
import { $ } from './base.js';
import { proprio } from './branches.js';
import { habitees, poserVue } from './grille.js';
import { ICON } from './icones.js';
import { BRANCHE, PROJET } from './reglages.js';
import { plural } from './textes.js';

export const VUES = { accueil: 'Accueil', travaux: 'Travaux', projet: 'Projet', versions: 'Versions', plus: 'Plus' };
export let vue = 'accueil'; // celle qu'on a demandée ; vide pour qui regarde, « Travaux » se montre à sa place

export function montrerVue(nom) {
  vue = nom;
  document.title = [nom === 'accueil' ? '' : VUES[nom], 'Atboard', PROJET].filter(Boolean).join(' · ');
  renderVues();
}

export function renderVues() { // à chaque lecture : une vue sans rien à montrer n'a pas son onglet
  const barre = $('#barre');
  barre.hidden = $('#content').hidden;
  if (barre.hidden) return;
  renderPortes();
  const la = habitees(), montree = la.has(vue) ? vue : 'travaux';
  poserVue(montree);
  const attendent = document.querySelectorAll('#accueil [data-reponse="decision"] li').length;
  const dits = { accueil: attendent ? `${plural(attendent, 'décision')} à prendre` : '', plus: $('#vues .agent.vps.ko') ? 'machine saturée' : $('#reglages').classList.contains('neuf') ? 'nouvelle version' : '' };
  for (const lien of barre.querySelectorAll('[data-aller]')) {
    const nom = lien.dataset.aller, dit = dits[nom] || '', point = $('i', lien);
    lien.hidden = !la.has(nom) && nom !== montree;
    if (nom === montree) lien.setAttribute('aria-current', 'page'); else lien.removeAttribute('aria-current');
    lien.setAttribute('aria-label', [VUES[nom], dit].filter(Boolean).join(', '));
    point.hidden = !dit;
    point.textContent = nom === 'accueil' && attendent ? attendent : '';
  }
}

// La vue « Projet » : ce qu'il contient, ce qu'il sait. Chaque porte ouvre la fenêtre au bon volet ; au propriétaire seul, comme elles.
const entree = (icone, nom, dit, geste) => `<button class="entree" ${geste}>${icone}<span class="grow"><b>${nom}</b><small>${dit}</small></span>${ICON.suite}</button>`;
function renderPortes() {
  const h = !proprio() ? '' : `<section><h2>Explorateur</h2>
    ${entree(ICON.dossier, 'Fichiers', `Ceux de ${BRANCHE}, ou d'une tâche`, 'data-explorer="ouvrir"')}
    ${entree(ICON.graphe, 'Composants', 'Qui utilise quoi', 'data-explorer="ouvrir" data-vue="composants"')}</section>
    <section><h2>Mémoire</h2>
    ${entree(ICON.fichier, 'Notes', 'Ce que le projet a écrit', 'id="memoire" data-memoire="accueil"')}
    ${entree(ICON.check, 'À vérifier', 'Ce qui a peut-être vieilli', 'data-memoire="accueil" data-onglet-memoire="verifier"')}
    ${entree(ICON.crayon, 'Propositions', 'Ce que les tâches veulent y changer', 'data-memoire="accueil" data-onglet-memoire="taches"')}</section>`;
  if (h !== renderPortes.html) $('#portes').innerHTML = renderPortes.html = h;
}
