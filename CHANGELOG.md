# Journal des versions

Ce qui change d'une version à l'autre, la plus récente en tête. Le numéro est celui du fichier `VERSION`.

## À venir

- La page est une grille, sur toute la largeur de l'écran : quatre colonnes sur un téléphone, huit sur une tablette, douze sur
  un ordinateur. Chaque compte, la machine et chaque bloc y ont leur case, de petite à très grande. « Réglages », puis
  « Organiser », en change la taille et la place ; chaque sorte d'écran garde son rangement.
- Sur un ordinateur, les tâches en cours se lisent sur deux colonnes, et l'historique défile dans sa case.
- Plusieurs projets sur une page (`[page] chez`) : le nom du projet devient un menu, chaque projet garde son installation, et
  la commande d'une version installée trouve ses réglages quel que soit le dossier courant.
- « Réglages », en haut de la page : l'état de chaque compte Claude, ChatGPT et GitHub, et s'y connecter sans ouvrir de
  terminal. Le programme officiel de chacun fait la connexion ; l'outil n'en lit ni n'en garde l'identifiant.
- L'outil s'écrit « Atboard » partout où on le lit. La commande, le paquet, les dossiers et les réglages ne changent pas.
- `capacite = 0` : un compte sans serveur Remote Control pour ce projet.
- `[pr] controle` : une commande du projet lit ce que l'outil publie sur GitHub, et peut l'empêcher.
- Le suivi de `main` et l'installation constatent quand git, lancé dans l'arbre principal, travaille en fait dans un autre dossier
  (un `core.worktree` resté dans sa configuration) : ils le disent, avec le remède, et ne touchent à rien.
- L'outil et ses tests n'héritent plus d'un dépôt imposé par l'environnement (`GIT_DIR`, `GIT_WORK_TREE`…).

## 0.1.0 — 2026-12-21

Première version publique. L'outil est extrait d'un outil interne en service quotidien ; l'installation de cette
version n'a encore été jouée qu'à blanc et par ses tests (voir « État » dans [README.md](README.md)).

### La page

- Le bandeau : un carré par compte (part de la semaine, sessions, limite des 5 heures), un pour Codex, un pour la
  machine.
- Les cartes des tâches en cours, avec l'état de l'agent et celui de sa PR ; l'historique des commits, des branches
  et des fusions.
- La conversation de chaque tâche : les messages, ce que l'agent a fait, ses sous-agents ; écrire, joindre des
  fichiers, garder un brouillon, interrompre.
- Les questions et les demandes d'autorisation de Claude Code, répondues depuis la page.
- Les PR : leur CI contrôle par contrôle, leur niveau de risque, la fusion au geste du propriétaire.
- La relecture d'une PR à la demande, par Codex ou par Claude, et ses points confiés à l'agent.
- La consommation par compte et par tâche : jetons, et coût « équivalent API ».

### La commande `atboard`

- Les tâches : `tache`, `taches`, `ecrire`, `interrompre`, `clore`, `reprendre`, `decrire`, `se-voit`, `deps`.
- Les PR : `pr-attendre`, `relire`, `corrige`.
- L'entretien : `jetons`, `menage`, `sync-main`, `acces`, `installer`.
- `atboard aide` les dit toutes, avec les crochets de Claude Code et les commandes des modules du projet.

### L'installation

- `install.sh` : ce qu'il faut à la machine, un mode à blanc, tout ou rien, relançable pour mettre à jour ; les
  trois dernières versions sont gardées.
- Des unités systemd : la page, le relevé de la machine, un serveur Remote Control par compte, et les minuteurs
  (suivi de `main`, suivi des PR, consommation, ménage).
- nginx : la page à `https://dev.<domaine>`, servie aux seuls réseaux autorisés ; l'app du projet à une autre
  origine, si l'installation la sert.
- `essai.sh` : la page d'un dossier à l'essai, à côté de celle en service.
- Un fichier de réglages par installation (`/etc/atboard/<nom>.toml`), et un préfixe pour en poser plusieurs sur une
  machine.

### L'accès

- Deux modes : un mot de passe choisi par `atboard acces`, ou la session du projet, vérifiée par son serveur.
- Trois gardes à chaque demande : l'origine, la session, le propriétaire.

### Pour le projet

- Les modules : des commandes, des données pour la page, des routes, l'aperçu d'un commit et les captures d'une
  tâche, à écrire par le projet. Un exemple testé : `exemples/module_exemple/`.
- Une feuille de style de l'installation (`[page] style`).
- La commande qui prépare un worktree neuf (`[worktree] preparer`), dans une enveloppe de mémoire.
- Le verrou des traitements lourds : un protocole ouvert, que suivent les scripts du projet.
- Discord, facultatif : les annonces, le point quotidien, la consommation.

### Les limites connues

- Linux avec systemd et nginx ; tout tourne en root ; GitHub seulement, branche principale `main`.
- Claude Code piloté par son terminal : lié aux versions de `installation/COMPATIBILITE`.
- Codex relit des PR, il ne porte pas de tâche.
- Interface et documentation en français.
- Ni aperçu ni captures génériques, pas de désinstallation.
