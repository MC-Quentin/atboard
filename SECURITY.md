# Sécurité

Atboard lance des agents qui exécutent du code sur la machine où il est installé. Une faille y coûte cher : merci de
la signaler avant d'en parler en public.

## Signaler une faille

**En privé**, par l'onglet « Security » du dépôt sur GitHub, puis « Report a vulnerability ». N'ouvre pas de ticket
public et n'en parle pas dans une PR.

Dis, autant que tu le peux :

- la version (« Réglages », « Version ») et le mode d'accès de l'installation (`[acces] mode`) ;
- ce qu'il faut pour en profiter : être sur un réseau autorisé ou non, avoir une session ou non, être le propriétaire
  ou non ;
- les étapes pour la reproduire, et ce qu'elle permet.

Ne joins ni mot de passe, ni jeton, ni contenu d'un projet privé.

Seule la dernière version publiée reçoit des corrections.

## Ce qui compte comme une faille

- Lire des données du projet ou une conversation, ou déclencher une action, **sans session**.
- Atteindre la page ou ses données **depuis un réseau qui n'est pas autorisé** (`[page] reseaux`).
- En accès délégué, **agir sans être le propriétaire** : lancer une tâche, écrire à un agent, répondre à une demande,
  fusionner, installer, mettre à jour l'outil, en publier une version, ajouter un compte ou un projet.
- **Depuis un autre site** ouvert dans le même navigateur, ou depuis le code d'un commit servi à l'adresse de l'app :
  lire la page ou lui faire faire une action.
- Faire exécuter du code **hors de la session d'un agent** par un texte que l'outil reçoit : un nom de tâche, un
  titre, un message, un nom de fichier joint, le contenu d'une PR ou d'un journal.
- Faire exécuter du script **dans la page** par un texte qu'elle affiche (ce qu'écrit un agent, ce que renvoie
  GitHub).
- Écrire ou lire **hors des dossiers prévus** : par un fichier joint, un nom de tâche, une route.
- Un **identifiant ou un jeton de session** qui se retrouve dans un fichier, un journal ou une réponse.
- Contourner le mot de passe ou son frein aux essais répétés ; garder une session après un changement de mot de passe.
- **Fusionner, installer ou publier autre chose** que ce que la page a montré et vérifié.
- Par le Lab, s'il est allumé : lancer **autre chose qu'une cible déclarée** ; faire entrer dans un relevé un texte de la page mesurée, une
  adresse avec ses paramètres ou de quoi reconnaître quelqu'un ; rendre un relevé sans le jeton de sa mesure, ou deux fois ; faire entrer dans une session ce qui se
  tape ou s'affiche, ou l'ouvrir sans l'accord du propriétaire ; lire un relevé ou une session sans être le propriétaire.
- Par le jumelage, s'il est allumé : entrer sans la confirmation du propriétaire ; se servir d'un code expiré ou déjà utilisé, ou d'un jeton retiré ; lire
  avec un jeton autre chose que l'état de sa machine et le travail qui lui est donné ; **faire exécuter au compagnon autre chose que les gestes écrits dans son
  fichier**, ou ces gestes sans les deux accords. Éteint : atteindre l'une de ses adresses.
- Par le navigateur des agents : le faire aller hors des adresses acceptées sur la machine, sauf ce que dit [docs/navigateur.md](docs/navigateur.md), « Ce qui n'est pas
  tenu » ; y ouvrir la page d'Atboard ; lire ou toucher au profil personnel de la machine ; retrouver un texte saisi dans un journal ; en voir une image
  sans être le propriétaire ; le rouvrir après « Arrêter ».

## Ce qui n'en est pas une

Ces points sont voulus, et dits dans la documentation. Ils restent des limites à connaître :

- **Le propriétaire peut tout faire sur la machine** : c'est l'objet de l'outil. Un agent exécute ce qu'on lui
  demande, avec les droits du service.
- **Atboard tourne en root**, agents compris. Tourner sans root est prévu.
- **Sans session, depuis les réseaux autorisés**, se lisent : la page sans donnée, ses réglages d'affichage
  (`js/installation.js`) et ce qui tourne sur la machine (`/traitements.json`), sessions d'agents et traitements lourds des autres
  projets compris, par leur nom, avec la charge de la machine (processeur et mémoire) sur les dernières 24 heures. À part
  cela, une page ne dit rien d'un projet qui a sa propre adresse, même avec une session.
- **« Mettre à jour » exécute en root le code du dépôt de l'outil**, à l'étiquette de la version choisie, comme le ferait
  `git pull` puis `./install.sh`. Qui peut pousser dans ce dépôt peut donc publier ce que tu installeras. Avec
  `[outil] automatique = true` (éteint par défaut), ce code s'exécute une minute environ après sa publication, sans geste ni relecture de ta part.
- **Un module du projet** tourne avec les droits de l'outil : c'est du code que le propriétaire a choisi de brancher.
- **Une page mesurée par le Lab peut mentir sur ses propres chiffres** : c'est elle qui se mesure, et la sonde tourne dans la même page que
  son code. Elle ne peut fausser que son relevé, qui dit si c'était un aperçu et de quel commit, d'après nginx.
- **Une cible du Lab de genre « commande »** s'exécute avec les droits de l'outil, dans le worktree d'où un agent l'appelle : c'est une
  commande que le propriétaire a écrite dans ses réglages, sur un code qu'un agent a pu changer.
- **Le compagnon d'une machine jumelée vient d'Atboard** : qui tient le serveur peut changer le fichier que tu télécharges en jumelant. Il ne peut
  pas changer celui qui tourne déjà. Jumelage allumé, son programme se lit et un code s'essaie sans session, depuis les réseaux autorisés
  ([docs/jumelage.md](docs/jumelage.md)).
- **Dans le navigateur des agents, l'app voit la session que le propriétaire y a ouverte** : un agent y agit donc avec ses droits dans l'app, jamais dans la
  page d'Atboard.
- **Ce que fait un agent** dans son worktree (ce qu'il lit, écrit, pousse sur GitHub) relève de son programme, des autorisations que ce
  programme lui laisse et du compte connecté par `gh`, pas d'Atboard. Un agent que tu déclares a celles que tu écris dans ses arguments.

Une idée pour durcir l'un de ces points est la bienvenue, dans un ticket ordinaire.

## Pour ton installation

Les précautions à prendre sont dans [README.md](README.md), section « Sécurité » : des réseaux autorisés étroits, un
réseau privé de préférence, un mot de passe long, une machine dédiée.
