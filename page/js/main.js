// Le départ : un seul écouteur pour tous les boutons de la page, puis la première demande.
import { deroulerFaites, ouvrirSousAgent } from './activite.js';
import { reprendreAdresse } from './adresse.js';
import { arreter, montrerApercu, oublierVoir, ouvrirApercu, refaire, voir } from './apercu.js';
import { L, mettreEnAvant, quitterMise, unfold } from './arbre.js';
import { decider } from './attente.js';
import { gererBande } from './bandeau.js';
import { $, toast, unfail } from './base.js';
import { branchByName } from './branches.js';
import { annulerSuppression, confierBrouillon, ecarter, reprendre, reprendreBrouillons, supprimer } from './brouillons.js';
import { deroulerCompte, deroulerSuite } from './comptes.js';
import { abandonner, confirmer, copierCode, recoller, seConnecter } from './connexions.js';
import { contexte } from './contexte.js';
import { renderConv } from './conversation.js';
import { AP } from './etat.js';
import { gererExplorateur } from './explorateur.js';
import { F, openBranch, openCommit, renderFiche } from './fiche.js';
import { doPoser, doTerminer, ouvrirPoser, ouvrirTerminer } from './finir.js';
import { doMerge, openMerge, reglerConflit } from './fusion.js';
import { organiser, rangerFini, reprendreOrigine, tailler } from './grille.js';
import { ouvrirCapture } from './images.js';
import { gererImpact } from './impact.js';
import { livrer } from './livraison.js';
import { gererRetour } from './retour.js';
import { deroulerMachine, montrerJetons, refreshTraitements } from './machine.js';
import { gererMemoire } from './memoire.js';
import { majProjet } from './miseajour.js';
import { annulerClassement, classerPoint, reprendrePoints } from './ouverts.js';
import { ouvrirConsommation, ouvrirReglages, regler } from './parametres.js';
import { aller, allerVue, retour } from './parcours.js';
import { citer, corriger, doRelire, renderPointsFoot } from './points.js';
import { installer } from './outil.js';
import { retirer } from './jointes.js';
import { gererTests } from './lieux.js';
import { basculerDepart, quick } from './reponses.js';
import { doValider, ouvrirValider } from './valider.js';
import { ACCES, LAB, PROJET } from './reglages.js';
import { schedule, tick } from './reseau.js';
import { citerElement, ecrireDans, envoyerSansChanger, renderComposer, reprendreCote, toucherEnvoi } from './saisie.js';
import { continuer } from './seuils.js';
import { choisirCompte, openNewTask, reprendreDeparts } from './taches.js';
import { mettreEnVeille } from './veille.js';
import { gererChantier } from './chantiers.js';
import { gererDiscussion } from './discussions.js';

document.addEventListener('click', (e) => {
  const t = e.target;
  const pick = (sel) => t.closest(sel);
  let el;
  if ((el = pick('[data-aller]')) && !e.ctrlKey && !e.metaKey && !e.shiftKey) { e.preventDefault(); return allerVue(el.dataset.aller); }
  if (pick('[data-act="retour"]')) return retour();
  if ((el = pick('[data-voir]'))) { e.preventDefault(); e.stopPropagation(); return voir(el.dataset.voir); }
  if ((el = pick('[data-refaire]'))) return refaire(el.dataset.refaire);
  if ((el = pick('[data-ouvrir]'))) { e.stopPropagation(); return ouvrirApercu(el.dataset.ouvrir); }
  if ((el = pick('[data-merge]'))) { e.stopPropagation(); const { merge, tete } = el.dataset; return aller(() => openMerge(merge, tete)); }
  if ((el = pick('[data-valider]'))) { const { valider, tete } = el.dataset; return aller(() => ouvrirValider(valider, tete)); }
  if ((el = pick('[data-poser]'))) { const { poser, tete } = el.dataset; return aller(() => ouvrirPoser(poser, tete)); }
  if ((el = pick('[data-terminer]'))) { const { terminer } = el.dataset; return aller(() => ouvrirTerminer(terminer)); }
  if ((el = pick('[data-reprendre]'))) return reprendrePoints(el.dataset.reprendre);
  if ((el = pick('[data-classer]'))) return classerPoint(el.dataset.classer);
  if ((el = pick('[data-livrer]'))) return livrer(el);
  if ((el = pick('[data-retour]'))) return gererRetour(el);
  if ((el = pick('[data-maj]'))) return majProjet(el);
  if ((el = pick('[data-memoire]')) && !(el.localName === 'a' && (e.ctrlKey || e.metaKey || e.shiftKey))) { e.preventDefault(); return gererMemoire(el); }
  if ((el = pick('[data-impact]'))) return gererImpact(el);
  if ((el = pick('[data-tests]'))) return gererTests(el);
  if ((el = pick('[data-explorer]'))) return gererExplorateur(el);
  if ((el = pick('[data-capture]'))) return ouvrirCapture(el.dataset.nom, el.dataset.capture, el.dataset.mode, el.dataset.etat);
  if ((el = pick('[data-continuer]'))) return continuer(el);
  if ((el = pick('[data-quick]'))) return quick(el.dataset.nom, +el.dataset.quick);
  if ((el = pick('[data-onglet]'))) {
    if (el.dataset.nom) return openBranch(el.dataset.nom, el.dataset.onglet);
    if (F && F.onglet !== el.dataset.onglet) { F.onglet = el.dataset.onglet; renderFiche(); $('#sheet-tabs [aria-pressed="true"]')?.focus(); }
    return;
  }
  if ((el = pick('[data-contexte]'))) return contexte(el);
  if ((el = pick('[data-chantier]'))) return gererChantier(el);
  if ((el = pick('[data-discussion]'))) return gererDiscussion(el);
  if ((el = pick('[data-corriger]'))) return corriger(el.dataset.corriger);
  if ((el = pick('[data-citer]'))) return citer(el.dataset.citer);
  if ((el = pick('[data-decite]'))) { F.cites.delete(el.dataset.decite); return renderComposer(branchByName(F.nom)); }
  if ((el = pick('[data-suite]'))) { F.deplie.add(el.dataset.suite); return renderConv(); }
  if ((el = pick('[data-relire]'))) return doRelire(el);
  if ((el = pick('[data-point],[data-cocher]')) && !pick('a')) {
    const id = el.dataset.point || el.dataset.cocher;
    if (F.sel.has(id)) F.sel.delete(id); else F.sel.add(id);
    document.querySelectorAll('[data-point]').forEach((x) => { x.checked = F.sel.has(x.dataset.point); });
    return renderPointsFoot(branchByName(F.nom));
  }
  if ((el = pick('[data-account]'))) return choisirCompte(el.dataset.account);
  if ((el = pick('#m-go'))) return doMerge(el);
  if ((el = pick('#v-go'))) return doValider(el);
  if ((el = pick('#p-go'))) return doPoser(el);
  if ((el = pick('#t-go'))) return doTerminer(el);
  if ((el = pick('[data-decide]'))) return decider(el, el.dataset.decide);
  if ((el = pick('#c-send'))) return toucherEnvoi(el);
  if ((el = pick('[data-faites]'))) return deroulerFaites(el.dataset.faites);
  if ((el = pick('[data-sous-agent]'))) return ouvrirSousAgent(el.dataset.sousAgent);
  if ((el = pick('#c-ctx'))) return toast(el.dataset.dit);
  if ((el = pick('[data-cite]'))) return citerElement(+el.dataset.cite);
  if ((el = pick('[data-cmd]'))) return ecrireDans(`/${el.dataset.cmd} `);
  if (pick('[data-slash]')) return ecrireDans('/');
  if (pick('[data-reprend]')) return reprendreCote();
  if ((el = pick('[data-brouillon]'))) return reprendre(el.dataset.brouillon);
  if ((el = pick('[data-jeter]'))) return supprimer(el.dataset.jeter);
  if ((el = pick('[data-confier]'))) return confierBrouillon(el.dataset.confier);
  if ((el = pick('[data-ecarter]'))) return ecarter(el.dataset.ecarter);
  if ((el = pick('[data-depart]'))) return basculerDepart(+el.dataset.depart);
  if ((el = pick('[data-retire]'))) return retirer(el.dataset.retire);
  if ((el = pick('[data-agrandir]'))) {
    const cle = el.dataset.agrandir;
    if (F.grandes.has(cle)) F.grandes.delete(cle); else F.grandes.add(cle);
    return el.classList.toggle('grande', F.grandes.has(cle));
  }
  if ((el = pick('#new-task')) || (el = pick('[data-act="task"]'))) return openNewTask();
  if (pick('#reglages')) return ouvrirReglages();
  if ((el = pick('[data-regler]'))) return regler(el);
  if (pick('[data-act="organiser"]')) return organiser();
  if ((el = pick('[data-vers]'))) return tailler(el.dataset.de, el.dataset.vers);
  if (pick('[data-act="origine"]')) return reprendreOrigine();
  if (pick('[data-act="range"]')) return rangerFini();
  if ((el = pick('[data-connecter]'))) return seConnecter(el.dataset.connecter, el);
  if ((el = pick('[data-confirmer]'))) return confirmer(el.dataset.confirmer);
  if ((el = pick('[data-abandonner]'))) return abandonner(el.dataset.abandonner);
  if ((el = pick('[data-copier]'))) return copierCode(el.dataset.copier);
  if ((el = pick('[data-recoller]'))) return recoller(el.dataset.recoller, el);
  if ((el = pick('[data-bande]'))) return gererBande(el);
  if (pick('[data-act="usage"]')) return ouvrirConsommation();
  if ((el = pick('[data-compte]'))) return deroulerCompte(el.dataset.compte);
  if (pick('[data-act="suite"]')) return deroulerSuite();
  if (pick('[data-act="machine"]')) return deroulerMachine();
  if ((el = pick('[data-jetons]'))) return montrerJetons(el.dataset.jetons);
  if (pick('[data-act="recharger"]')) return schedule(0);
  if ((el = pick('[data-fermer]'))) { e.stopPropagation(); return arreter(el.dataset.fermer); }
  if ((el = pick('[data-act="stop"]'))) return arreter();
  if (pick('[data-act="annonce-fini"]')) return oublierVoir();
  if (pick('[data-act="annonce-apercu"]')) return montrerApercu();
  if (pick('[data-act="regler-conflit"]')) return reglerConflit();
  if ((el = pick('[data-act="installer"]'))) return installer(el);
  if (pick('[data-act="neuve"]')) return location.reload();
  if ((el = pick('[data-act="err"]'))) return unfail();
  if ((el = pick('[data-act="veille"],[data-act="veille-malgre"]'))) return mettreEnVeille(el, el.dataset.act === 'veille-malgre');
  if (pick('[data-act="annuler-classement"]')) return annulerClassement();
  if (pick('[data-act="annuler-brouillon"]')) return annulerSuppression();
  if (pick('[data-act="sans-reglage"]')) return envoyerSansChanger();
  if ((el = pick('[data-act="mise"]'))) return quitterMise();
  if ((el = pick('[data-mise]'))) return mettreEnAvant(el.dataset.mise, el.matches('.row') ? el : null);
  if ((el = pick('[data-fiche]'))) { const i = L.rows.findIndex((x) => x.c.s === el.dataset.fiche); return i < 0 ? undefined : openCommit(i); } // la fusion d'une PR dépliée
  if ((el = pick('[data-pli]'))) return unfold(el.dataset.pli);
  if ((el = pick('[data-act="retry"]'))) return voir(AP.sha.slice(0, 12));
  if (pick('a, .ligne-tache summary')) return;
  if ((el = pick('.row[data-i],.trait[data-i]'))) return openCommit(+el.dataset.i);
  if ((el = pick('[data-branch]'))) return openBranch(el.dataset.branch);
});

document.addEventListener('keydown', (e) => {
  const row = e.target.closest && e.target.closest('.row[data-i],.trait[data-i]');
  if (row && e.target === row && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); if (row.dataset.mise) mettreEnAvant(row.dataset.mise, row, true); else openCommit(+row.dataset.i); }
});

// L'en-tête porte le nom du projet ; l'onglet aussi, avec celui de la vue (vues.js). Sortir (le formulaire de « Outils ») ne se propose que si la
// page a sa propre porte : aucun écouteur ne s'en mêle, c'est une navigation.
$('#projet').textContent = PROJET ? `.${PROJET}` : '';
$('.brand').setAttribute('aria-label', `DEV ${PROJET}`.trim());
$('#pied').hidden = ACCES.mode !== 'proprietaire';

// Le Lab se charge à la demande : éteint, ni son code ni ses styles ne viennent. À côté de ce fichier : l'adresse des modules porte leur
// empreinte (versions/page.py), et le même module à une autre adresse en serait un second.
if (LAB) document.head.append(Object.assign(document.createElement('script'), { type: 'module', src: new URL('./lab.js', import.meta.url) }));

reprendreBrouillons();
reprendreAdresse();
reprendreDeparts();
refreshTraitements();
tick();
