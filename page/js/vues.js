// « Accueil » et « Travaux » partagent la liste. Les anciennes adresses et l'historique restent lisibles.
import { $, esc } from './base.js';
import { agentDe, finie, proprio, suivies } from './branches.js';
import { habitees, poserVue } from './grille.js';
import { ICON } from './icones.js';
import { BRANCHE, PROJET } from './reglages.js';
import { plural, titleOf } from './textes.js';

export const VUES = { accueil: 'Accueil', travaux: 'Travaux', projet: 'Projet', versions: 'Versions', plus: 'Outils' };
export let vue = 'accueil';

export function montrerVue(nom) {
  vue = nom;
  document.title = [nom === 'accueil' ? '' : VUES[nom], 'Atboard', PROJET].filter(Boolean).join(' · ');
  renderVues();
}

export function renderVues() { // à chaque lecture : une vue sans rien à montrer n'a pas son onglet
  const barre = $('#barre');
  barre.hidden = $('#content').hidden;
  $('#branche').hidden = $('#vue-titre').hidden = barre.hidden;
  if (barre.hidden) return;
  raccourcis();
  renderPortes();
  const la = habitees(), montree = la.has(vue) ? vue : 'travaux';
  poserVue(montree);
  $('#vue-titre').textContent = VUES[montree];
  const attendent = document.querySelectorAll('#encours .ligne-tache.attend, #encours .finie-ici[data-reste], #accueil [data-accord]').length;
  const dits = { travaux: attendent ? `${plural(attendent, 'décision')} à prendre` : '', plus: $('#vues .agent.vps.ko') ? 'machine saturée' : $('#reglages').classList.contains('neuf') ? 'nouvelle version' : '' };
  for (const lien of barre.querySelectorAll('[data-aller]')) {
    const nom = lien.dataset.aller, dit = dits[nom] || '', point = $('i', lien);
    lien.hidden = !la.has(nom) && nom !== montree;
    if (nom === montree) lien.setAttribute('aria-current', 'page'); else lien.removeAttribute('aria-current');
    lien.setAttribute('aria-label', [VUES[nom], dit].filter(Boolean).join(', '));
    point.hidden = !dit;
    point.textContent = nom === 'travaux' && attendent ? attendent : '';
  }
}

// Depuis toute vue, retrouver les dernières conversations sans passer par le détail de la branche.
function raccourcis() {
  const bouts = proprio() ? suivies().filter((b) => b.tache && (b.discussion || b.type === 'active' && !finie(b)))
    .sort((a, b) => (b.tache.activite || b.date) - (a.tache.activite || a.date)).slice(0, 10) : [];
  const h = bouts.length ? `<h2>Conversations</h2>${bouts.map((b) => {
    const [cls, , etat] = agentDe(b), titre = esc(titleOf(b));
    return `<button data-onglet="conversation" data-nom="${esc(b.nom)}" title="${titre} · ${esc(etat)}"><span class="dot ${cls}"></span><span>${titre}</span></button>`;
  }).join('')}` : '';
  if (h !== raccourcis.html) $('#raccourcis').innerHTML = raccourcis.html = h;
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
