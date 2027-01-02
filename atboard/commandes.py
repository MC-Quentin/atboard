"""Atboard — les tâches des agents d'un projet : une tâche = un worktree = une branche ; une réponse, un commit ou une PR.

  atboard tache "<consigne>" [--titre T] [--description D] [--nom N] [--chantier C] [--compte C] [--modele M] [--effort E] [--joindre F]…
                                  lance un agent dans un worktree neuf, sur le compte choisi, ou celui par défaut ; celui d'un
                                  compte Claude se suit aussi dans l'app Claude, sous le nom de la tâche ; --joindre : un
                                  fichier de cette machine (image, PDF, texte, .gz, .zip ; 25 Mo), que l'agent lit par son
                                  chemin ; sans --modele ni --effort : ceux réglés par défaut pour ce compte ;
                                  --chantier : l'objectif plus grand dont elle fait partie, créé s'il n'existe pas
  atboard discuter "<question>" [mêmes options]
                                  ouvre une conversation sans branche ni worktree : l'agent lit la branche principale, son programme
                                  l'empêche d'écrire ; refusé si l'outil ne sait pas tenir ce compte en lecture seule.
                                  `reprendre`, `ecrire`, `clore`, `endormir` valent pour elle ; `terminer` l'archive
  atboard chantier ["<nom>"] [--tache N [--sortir]]
                                  le chantier de la tâche où l'on est : ce qu'il a retenu, ses tâches et leurs PR ; ailleurs, la liste
                                  de ceux en cours ; avec un nom, celui-là. --tache : y rattache cette tâche ; --sortir : l'en retire
  atboard decrire ["<titre>"] "<description>" [--titre T] [--tache N]
                                  (agents) ce que la tâche change, en clair (défaut : la tâche de ce worktree). Son titre se
                                  donne une fois, au lancement ou ici, et ne change plus ; --titre la renomme, si le
                                  propriétaire le demande
  atboard noter [<genre> "<phrase>"]… [--regler <réf>…] [--test <commande…>] [--tache N]
                                  (agents) garde dans la fiche de la tâche ce que devrait savoir l'agent qui prendrait la
                                  suite ; genres : objectif, decision, contrainte, probleme, verifie, reste, question, ref ;
                                  --regler retire un point ; --test lance ce test et note son issue ; seule, la montre
  atboard demander "<question>" [--tache N]
                                  (agents) pose cette question au propriétaire : la page et Discord la montrent jusqu'à sa
                                  réponse, dans la conversation ; une nouvelle remplace la précédente. L'accord d'une livraison
                                  se demande par `livraison noter <commit> accord`
  atboard se-voit non "<raison>" [--tache N]
                                  (agents) du code du site change, mais rien ne se voit : l'aperçu n'est plus conseillé
                                  au propriétaire, la page montre la raison. Vaut pour ce commit : à refaire si le code du site
                                  change ensuite ; sans effet si une capture montre un changement ; `oui` la reprend
  atboard apercu <tâche | PR | branche | commit> [--json] [--refaire]
                                  ouvre cette version à l'essai : rend son adresse sur cette machine si elle est déjà servie,
                                  sinon la prépare et le dit (relance la même commande pour savoir où elle en est) ; --json :
                                  {etat, adresse, sha, etape, libelle, message}, `etat` valant « pret », « preparation » ou
                                  « echec » ; --refaire : retente une préparation qui a échoué. Sans rien : les aperçus
                                  ouverts ; `stop <version>` en éteint un, `stop --tout` tous. Il faut un module du projet
  atboard taches [--json]         état de chaque tâche : branche, PR, CI, relecture, session, aperçu
  atboard reprendre <nom> [--compte …] [--consigne "…"] [--modele M] [--effort E]
                                  rouvre la dernière conversation de la tâche, visible dans l'app (avec un message pour
                                  l'agent si --consigne) ; compte : celui de la conversation la plus récente ; modèle et
                                  réflexion : ceux de sa dernière réponse ; un autre compte reprend la tâche, pas la
                                  conversation
  atboard ecrire <nom> [--consigne "…"] [--modele M] [--effort E] [--joindre F]…
                                  écrit à l'agent, que sa session tourne (message glissé dans sa saisie) ou non
                                  (conversation rouverte avec ce message) ; un autre modèle relit toute la conversation
                                  (cache perdu), une autre réflexion garde le cache
  atboard interrompre <nom>       arrête l'agent en plein travail, comme Échap ; s'il attend ses sous-agents, les arrête, eux
  atboard clore <nom> [--attendre <s>]
                                  ferme la conversation si l'agent attend (s'il travaille : réessaie pendant <s> secondes) ;
                                  worktree et journal restent, `reprendre` la rouvre ; ce que l'agent a laissé tourner s'arrête
  atboard endormir <nom> [--oui]  met la tâche en veille : arrête l'agent s'il travaille, puis ferme sa session, qui rend sa
                                  mémoire ; un message la rouvre là où elle en était. S'il a laissé tourner un programme, le dit
                                  et ne ferme rien ; --oui l'arrête avec elle
  atboard terminer <nom>          retire une tâche qui a rendu sa réponse : sa conversation se ferme, son worktree s'en va ;
                                  refusé tant qu'il y reste un commit non poussé, une modification ou une PR ouverte à elle ;
                                  une discussion s'archive
  atboard rouvrir <nom> --consigne "…" [--compte …]
                                  rouvre une tâche archivée, avec ce message : même nom, ses échanges, sa fiche et ses fichiers,
                                  dans un worktree neuf ; pas celle qu'une PR a finie
  atboard rejoindre <N° de PR> [--tache N]
                                  (agents) contribue à cette PR ouverte au lieu d'en ouvrir une autre : le worktree passe sur
                                  sa tête ; avant d'avoir rien changé seulement
  atboard veille [--oui]          (minuteur) ferme de même les sessions où rien ne se passe depuis `[machine] veille` heures (à
                                  blanc sans --oui) ; un message les rouvre
  atboard archiver [--oui]        (minuteur) range les tâches dont tout le travail est dans la branche principale, et archive les
                                  questions répondues depuis `[taches] menage` jours, si rien ne s'y perd (à blanc sans --oui)
  atboard apercu-seul [--oui]     (minuteur) prépare d'avance l'aperçu d'une PR que son agent a finie, si la machine est calme (à blanc
                                  sans --oui)
  atboard pr-attendre [N° de PR]  (agents) attend la CI de la PR, puis la résume avec la dernière relecture
  atboard valider <N° de PR> [<commit>]
                                  (le propriétaire) passe en prête la PR en brouillon qu'il a essayée, à ce commit exact ;
                                  sa CI part. Sans commit : dit lequel est à essayer
  atboard tests <N° de PR> [--lancer | --arreter | --journal]
                                  où passent ses tests, et ce qu'ils ont dit de sa version ; ailleurs que chez GitHub, si le
                                  propriétaire l'a choisi dans la page : les lance de nouveau, les arrête, montre leur journal
  atboard tests-passer <N° de PR> <commit>
                                  (l'unité que lance l'outil) fait passer les tests de ce commit, une fois
  atboard relire <N° de PR> [--avec <compte>] [--corriges]
                                  demande une relecture, sur le quota du compte choisi (sans --avec : celui des réglages) ;
                                  --corriges : seulement la vérification des points que l'agent dit corrigés
  atboard relecture-demandee <N° de PR>
                                  (l'unité que lance le suivi des PR) fait la relecture demandée de cette PR, une à la fois
  atboard avertir-ci <nom> <N° de PR> <commit> <message>
                                  (l'unité que lance le suivi des PR) dit à l'agent que la CI de sa PR validée a échoué
  atboard corrige <N° de PR> <réf>…
                                  (agents) marque des points de la relecture comme corrigés (R40 R41…) : la page les montre
                                  ainsi en attendant une relecture ; --en-cours en les commençant (la page le fait quand on
                                  y touche « Corriger ») ; --annuler les remet ouverts
  atboard jetons                  ce que chaque compte (24 h, 7 jours) et chaque tâche ont consommé, en jetons et en coût
                                  équivalent API ; relève d'abord ce qui s'est ajouté (minuteur, 2 min), puis prévient, ou
                                  arrête l'agent, quand une tâche passe un de ses seuils de dépense, et prévient quand un
                                  compte au travail arrive au bout de son quota
  atboard lourd [--quoi "tests : site"] [--memoire 1500] [--court] <commande…>
                                  fait passer cette commande à son tour : un build, des tests… autant à la fois que le veut
                                  `[charge] lourds`, si la mémoire les porte ; les autres attendent, et la page montre qui passe et qui
                                  attend ; --quoi : ce qu'elle en dit (« genre : précision »), sinon le genre de ce qui est lancé ;
                                  --memoire : les Mo qu'il lui faut (ou « 2G ») ; --court : elle n'attend pas derrière les longues
  atboard deps [nom]              refait la préparation du worktree (ses dépendances), après un changement de paquets
  atboard menage [--oui]          retire les worktrees dont la PR est fusionnée ou fermée, dont tout est dans la branche principale,
                                  ou qui n'ont rien à garder et se taisent depuis `[taches] menage` jours (à blanc sans --oui)
  atboard projet ajouter <compte/depot> [--nom N] [--dossier D]
                                  montre un dépôt GitHub de plus dans cette page : le clone s'il n'est pas là, écrit ses
                                  réglages, installe l'outil pour lui ; c'est ce que font les réglages de la page
  atboard projet retirer <préfixe>
                                  retire un projet ajouté ainsi ; son dépôt, ses worktrees et son état restent
  atboard livraison [verifier <commit> | noter <commit> <état> [--composant C]… | journal [<commit>] |
                     liste [--json] | ranger [--oui]]
                                  ce qui est en production et ce qui reste à livrer ; verifier : (agents) cette mise à jour
                                  préparée depuis la page vaut-elle encore ? refuse si le projet ou la production ont bougé ;
                                  noter : (agents, modules) où en est cette livraison, gardé hors du dépôt du projet (`noter -h` : accord,
                                  en-cours, reussie, echouee, retour, contrôles) ; journal : ses étapes et ce qu'ont écrit ses commandes, ou
                                  y ajouter (`journal -h`) ; liste : celles qui sont notées ; ranger : (minuteur)
                                  retire la tâche d'une livraison réussie, si rien ne s'y perdrait
  atboard lab <trace | mesurer | suite | comparer | profil | cibles | liste | voir | reference | arreter> [--json]
                                  si `[lab] actif` : trace fonctions | appels <fonction> | nommes : dans un profil entier de Chrome, les fonctions les
                                  plus lourdes, qui les appelle, sur quel fil et quand ; trace comparer : l'écart entre deux (docs/profileur.md). Le reste mesure vite ce que consomme une
                                  page ou un programme, et compare deux relevés (docs/lab.md). suite --comparer : (agents) la branche principale puis la version de
                                  la tâche, sur l'appareil du propriétaire, une fois le travail fini
  atboard tester [--main] [--page /x] [--comparer] <geste> + <geste>… | voir | detail [sujet] | etat | arreter
                                  (agents) se sert de l'app dans un onglet que le propriétaire ouvre en touchant « Tester », ou sur une
                                  machine jumelée : y toucher, glisser, pincer, saisir, la voir, et rend d'un coup la fluidité de chaque
                                  geste, ce qui a fait attendre, le plus lourd, le réseau, la mémoire et les erreurs ; --comparer : la
                                  branche principale, puis ta version ; attend l'accord, à lancer en tâche de fond (docs/tester.md)
  atboard navigateur <ouvrir | agir | voir | profiler | fermer> [--json]
                                  (agents) l'app dans un vrai navigateur, avec sa carte graphique, sur une machine que le propriétaire a
                                  jumelée : l'ouvrir, y toucher, glisser, pincer, défiler, saisir, la voir, et enregistrer un profil
                                  entier de ce que cela coûte ; profiler --comparer : sur la branche principale, puis sur ta version, et l'écart ;
                                  `agir -h` dit les gestes, `-h` les codes de sortie (docs/navigateur.md)
  atboard verifier                essaie pour de vrai ce que l'outil demande à cette machine (tmux, systemd, git, GitHub, les
                                  programmes d'agents), puis ses comptes, ses services et sa page ; ne change rien
  atboard sync-main               (minuteur) ramène le dépôt principal sur sa branche d'origin sans toucher au travail en cours
  atboard acces                   choisit le mot de passe de la page (mode d'accès « proprietaire ») ; rien n'en est gardé
                                  que son empreinte
  atboard installer [--pr N]      (la page seulement, au geste du propriétaire) met en service l'installation que décrit
                                  le dépôt du projet
  atboard mettre-a-jour <version>
                                  (la page seulement, au geste du propriétaire) installe cette version publiée de l'outil

Crochets de Claude Code (.claude/settings.json du dépôt principal) :
  atboard hook-create             WorktreeCreate : worktree de la tâche, branche tache/<nom> depuis la principale, fichiers
                                  locaux reliés, dépendances
  atboard hook-remove             WorktreeRemove : refuse s'il reste du travail non poussé
Crochet git du dépôt du projet (pre-push) :
  atboard hook-pousser <adresse> <ref> <commit d'avant> <commit neuf>
                                  un changement poussé sur une PR validée la remet d'abord en brouillon
Et dans les sessions qu'`atboard` lance (--settings) :
  atboard hook-demande <nom>      PermissionRequest : la question ou l'autorisation que Claude demande, tenue pour la page ;
                                  c'est elle qui y répond, au geste du propriétaire : aucune commande ne le fait

Et la session d'un agent autre que Claude, qu'`atboard` lance dans le même tmux caché :
  atboard session-agent <nom> <compte>
                                  attend un message, lance un tour du programme de ce compte, range ce qu'il dit

Sans commande, dans la page seulement : la mémoire du projet (ses notes), les tâches finies et leurs échanges.
Les modules du projet ajoutent leurs commandes (réglages : `[modules]`) ; elles sont listées à la suite.
Mode d'emploi : MODE_EMPLOI.md. Guide du code : README.md — ne pas éditer la copie installée.
"""

import importlib
import re
import sys

from atboard.socle import commun, modules, reglages

# Chaque commande → la fonction qui la fait, chargée à l'usage : `atboard taches` ne lit pas le code des captures.
COMMANDES = {
    "tache": "taches.lancement:cmd_tache",
    "discuter": "taches.lancement:cmd_discuter",
    "chantier": "taches.chantier:cmd_chantier",
    "reprendre": "taches.lancement:cmd_reprendre",
    "ecrire": "taches.lancement:cmd_ecrire",
    "interrompre": "taches.lancement:cmd_interrompre",
    "clore": "taches.lancement:cmd_clore",
    "endormir": "taches.veille:cmd_endormir",
    "terminer": "taches.terminer:cmd_terminer",
    "rouvrir": "taches.rouvrir:cmd_rouvrir",
    "archiver": "taches.repondues:cmd_archiver",
    "apercu-seul": "taches.apercus_seuls:cmd_apercu_seul",
    "rejoindre": "taches.rejoindre:cmd_rejoindre",
    "veille": "taches.veille:cmd_veille",
    "apercu": "apercu.commande:cmd_apercu",
    "taches": "taches.liste:cmd_taches",
    "decrire": "taches.liste:cmd_decrire",
    "noter": "taches.noter:cmd_noter",
    "demander": "taches.noter:cmd_demander",
    "se-voit": "taches.liste:cmd_se_voit",
    "jetons": "seuils.veiller:cmd_jetons",
    "lourd": "machine.passage:cmd_lourd",
    "deps": "taches.worktrees:cmd_deps",
    "menage": "taches.menage:cmd_menage",
    "sync-main": "taches.synchro:cmd_sync_main",
    "verifier": "outil.verifier:cmd_verifier",
    "installer": "outil.installer:cmd_installer",
    "livraison": "versions.livrer:cmd_livraison",
    "lab": "lab.commande:cmd_lab",
    "navigateur": "navigateur.commande:cmd_navigateur",
    "tester": "tester.commande:cmd_tester",
    "acces": "versions.mot_de_passe:cmd_acces",
    "projet": "outil.projets:cmd_projet",
    "mettre-a-jour": "outil.miseajour:cmd_mettre_a_jour",
    "hook-create": "taches.worktrees:cmd_hook_create",
    "hook-remove": "taches.worktrees:cmd_hook_remove",
    "hook-demande": "taches.attente:cmd_hook_demande",
    "hook-pousser": "pr.pousser:cmd_hook_pousser",
    "session-agent": "moteurs.tour:cmd_session_agent",
    "pr-attendre": "pr.attendre:cmd_pr_attendre",
    "valider": "versions.valider:cmd_valider",
    "tests": "pr.tests:cmd_tests",
    "tests-passer": "pr.tests:cmd_tests_passer",
    "relire": "relecture.commandes:cmd_relire",
    "relecture-demandee": "relecture.demandes:cmd_relecture_demandee",
    "avertir-ci": "taches.lancement:cmd_avertir_ci",
    "corrige": "relecture.commandes:cmd_corrige",
}
ACCENTS = {"décrire": "decrire", "écrire": "ecrire", "aperçu": "apercu", "ménage": "menage"}


def trouver(nom):
    """La fonction de cette commande : une de l'outil, sinon une d'un module du projet (un chemin « paquet.module:fonction » entier)."""
    nom = ACCENTS.get(nom, nom)
    chemin = COMMANDES.get(nom)
    if chemin:
        module, _, fonction = chemin.partition(":")
        return getattr(importlib.import_module(f"atboard.{module}"), fonction)
    ajoutee = modules.commandes().get(nom)
    if not ajoutee:
        return None
    module, _, fonction = ajoutee[0].partition(":")
    return getattr(importlib.import_module(module), fonction)


def aide():
    """L'aide de l'outil, suivie des commandes qu'ajoutent les modules du projet."""
    ajoutees = modules.commandes()
    if not ajoutees:
        return _au_nom(__doc__)
    lignes = [f"  atboard {nom:<25}{texte}" for nom, (_, texte) in sorted(ajoutees.items())]
    return _au_nom(__doc__ + "\nCommandes des modules du projet :\n" + "\n".join(lignes) + "\n")


def _au_nom(texte):
    """Cette aide, la commande dite par son nom sur cette installation, ses colonnes gardées : un nom plus court ou plus long
    que « atboard » décalerait la description de chaque commande par rapport aux lignes qui la continuent."""
    ecart = len("atboard") - len(reglages.NOM)
    return commun.nommer(re.sub(r"(?m)^(  atboard (?:\S| (?! ))+)( {2,})(?=\S)", lambda m: m.group(1) + " " * max(2, len(m.group(2)) + ecart), texte))


def main():
    argv = sys.argv[1:]
    try:
        commande = trouver(argv[0]) if argv else None
    except (ImportError, AttributeError) as exc:  # la commande d'un module du projet, déclarée sous un chemin qui ne mène à rien
        commun.die(f"la commande « {argv[0]} » ne se charge pas : {type(exc).__name__} : {exc}", 1)
    if not commande:
        print(aide())
        return 0 if not argv or argv[0] in ("-h", "--help", "aide") else 2
    try:
        return commande(argv[1:]) or 0
    except KeyboardInterrupt:
        return 130
    except RuntimeError as exc:
        commun.die(str(exc), 1)
