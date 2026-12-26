# Journal des versions

Ce qui change d'une version à l'autre, la plus récente en tête. Le numéro est celui de
l'étiquette `vX.Y.Z` que pose la publication d'une version ; le fichier `VERSION` ne sert qu'à un code pris sans git.

## À venir

- **Discord ne sonne plus que pour toi, et change de comportement sur toutes les installations.** Trois niveaux, un par genre de message
  (`[discord.niveaux]`). Sonnent : une PR prête à décider, la question ou l'autorisation d'un agent. Vont au prochain point du matin ou
  bilan du soir : une PR fusionnée ou fermée, une relecture rendue, une livraison. Ne se disent plus : une tâche lancée ou reprise, une PR
  ouverte, sa CI. Pour que ton téléphone sonne, règle `[discord] proprietaire` ; sans lui, ces messages partent en silence. Pour retrouver
  une annonce d'avant, mets son genre à `maintenant`. Les alertes ne changent pas.
- Discord : une PR a un seul message, tenu à jour de son ouverture à sa fusion, avec ce qui t'attend et des boutons vers la page et la PR.
  Celles déjà ouvertes à l'installation de cette version ne s'annoncent pas.
- Discord : la question d'un agent arrive entière, avec ses réponses possibles et le lien vers la conversation. Un rappel au bout d'une heure,
  puis elle ouvre les points du matin et du soir, avec depuis quand. Répondue, son message s'efface. Son texte part donc chez Discord :
  `question = "jamais"` l'évite.
- Le point du matin et le bilan du soir commencent par « Ce qui t'attend », écrit sans modèle de langage. Un module du projet peut y mettre ses
  lignes : `modules.brancher("brief", …)`, décrit dans `docs/modules.md`.
- `#tache=<texte encodé>`, au bout de l'adresse de la page, ouvre « + Tâche » avec ce texte. Rien ne part avant que tu n'envoies.
- `/traitements.json` dit ce qui t'attend (`a_decider`), le plus ancien d'abord, sans jamais le texte d'une question. Il se lit sans session.
  Une mise à jour simplement possible n'y est pas : une liste vide veut dire « rien à faire ».
- Le Lab, facultatif (`[lab] actif`) : de courtes mesures de ce que consomme une page de ton app, dans ton navigateur, ou un service, un
  conteneur, des processus, une commande de la machine. `atboard lab` mesure, compare deux relevés, et ne dit « mieux » ou « moins bien »
  que si l'écart dépasse le bruit. Une mesure qui manque s'écrit « absent », avec la raison. Dans la page, une fenêtre lance, suit, compare
  et montre l'évolution ; le « + » de la bande y ajoute le dernier relevé. Le guide : `docs/lab.md`.
- « Mettre à jour » marche aussi quand le dépôt du projet fixe la version d'Atboard : il y prépare une PR, avec les nouveautés des versions
  franchies, et le volet « Version » la suit jusqu'à l'installation. Si sa CI échoue, « Confier à un agent » la fait corriger sur place. À
  allumer : `[outil] fichier_version`.
- **Une PR s'essaie avant sa CI : le comportement change sur toutes les installations, sans rien régler.** L'agent ne passe plus sa PR en prête :
  il la laisse en brouillon, la carte dit « À essayer », et « Valider » passe en prête la version que tu as vue. Sa CI part alors, une fois ; «
  Fusionner » reste ton second geste. Un changement demandé ensuite remet la PR en brouillon ; une question, un conflit avec `main` ou une CI à
  corriger, non. En commande : `atboard valider`. Les brouillons déjà finis se proposent dès la mise à jour, sans faire sonner Discord. Dans la
  page, une PR à valider ou à fusionner passe devant et se compte « t'attend ». Un projet sans CI, ou dont la CI tourne aussi sur les brouillons,
  n'attend rien de plus. Rien n'est à relancer : l'outil met à jour le crochet `pre-push` qu'il a posé, et laisse le tien. Pour retrouver l'ordre
  d'avant : `[pr] validation = false`.
- **Regarder l'aperçu se conseille et ne s'exige plus, sur toutes les installations.** Une PR qui change ce qui se voit se fusionne sans l'avoir
  ouvert : la page écrit « Changements visibles : regarde l'aperçu », avec « Voir », et « Fusionner » reste à côté. Elle est donc comptée
  prête, et `/traitements.json` y ajoute `conseil`. Restent exigés : la CI verte, la version exacte, l'accord d'un risque élevé.
- Discord et le bilan du soir jugent la CI comme la page : ni « réussie » avant que les tests aient commencé, ni « en échec » pour un
  passage annulé puis relancé.
- Une relecture demandée tourne dans son propre service, une à la fois : le suivi des PR ne l'attend plus. Une demande coupée par un
  redémarrage reprend seule, sans se jouer deux fois.
- Atboard peut se mettre à jour seul : `[outil] automatique = true` installe chaque version dans le quart d'heure qui suit sa publication, et
  l'ancienne reprend si elle ne démarre pas. Éteint par défaut. Quand le dépôt du projet fixe la version, c'est la PR qui se prépare
  seule ; un projet qui a son propre installateur y reçoit la version à poser (`ATBOARD_SOURCE`).
- Un projet peut n'accepter que des PR : `[pr] toujours = true` retire « Poser sur main », de la page et du service, et la consigne des
  agents ne parle plus d'un commit sans PR.
- Les comptes et la machine tiennent dans une bande qui défile de côté, avec une dernière case « + » : elle ajoute une visualisation, en
  change l'ordre ou en retire une. Neuves : la charge de la machine sur 24 heures (processeur et mémoire), les limites d'un compte en jauges, sa
  consommation des quatorze derniers jours. « Organiser » place la bande entière ; un ordre donné aux anciens carrés est à refaire dans le « + ».
- Un projet, une adresse, une page : le nom du projet, dans l'en-tête, n'est plus un menu. Une page ne propose ni ne liste un projet qui a
  sa propre adresse, même avec une session ; `?projet=` répond la même chose qu'il existe ou non. Un projet montré dans la page d'un autre
  (`[page] chez`) s'ouvre depuis « Réglages », « Projets ».
- Un projet montré dans la page d'un autre peut avoir sa propre adresse sans rien perdre : tâches, conversations, historique et comptes le
  suivent. Les étapes : `MODE_EMPLOI.md`, « Donner son adresse à un projet ».
- La page de connexion dit d'abord de quel projet elle est, et à quelle adresse.
- Une tâche n'ouvre plus une PR à chaque fois. L'agent choisit le plus léger de ce qui convient, sauf si tu le dis : répondre sans rien
  changer, un commit sans PR, ou une PR. « Poser sur main » livre ce commit d'un geste ; « Terminer » (ou `atboard terminer`) ferme une
  tâche qui n'a rien à livrer.
- Plusieurs conversations peuvent travailler à une même PR : `atboard rejoindre <N°>`. Les cartes disent qui travaille à laquelle.
- « @ » dans la saisie cite une tâche, une PR (ouverte, fusionnée ou fermée) ou un commit.
- Une relecture avec des points bloquants n'empêche plus de fusionner : cela se confirme. « Points ouverts » réunit ce qui reste à traiter,
  PR fusionnées comprises, pour le confier ou l'écarter.
- Une tâche qui t'attend passe devant les autres et se voit à sa carte ; « Répondre » y ouvre la conversation, même pour une question
  posée en clair.
- La consommation compte les jetons neufs. Le cache relu, qui en faisait des millions, est à part et s'explique.
- Le ménage de la nuit compte les deux jours d'une tâche sans rien à livrer depuis le dernier message, plus depuis son lancement.
- Moins de calcul : la CI du dépôt passe une fois par version d'une PR prête, et non deux ; ni un brouillon ni une étiquette ne la lancent.
  La consigne demande à l'agent de n'essayer que ce qu'il touche, et la suite entière une fois.
- « Réglages », « Version » liste toutes les versions publiées d'Atboard ; chacune se déroule sur ses nouveautés, avec le lien de chaque PR.
  Celle qui est en service est marquée, comme celles qui sont plus récentes.
- « Mise à jour · 2 PR », au-dessus de la liste des commits et des PR, à côté de la version de ce qu'on lit : elle paraît dès que `main` a une
  PR de plus que ce que ton projet a en production, ou que sa dernière version, et mène à la livraison ou à la publication de la suivante.
- « Monter une version » quitte les réglages pour cette place, et vaut maintenant pour tout projet qui publie des versions `vX.Y.Z`,
  plus seulement pour celui de l'outil.

## 0.3.1 — 2026-12-24

- Une tâche reçoit un vrai nom à son lancement, et le garde. Sans titre, un petit modèle (Haiku) la nomme d'après sa consigne, en deux ou
  trois secondes ; sa branche, son worktree et sa session en découlent. L'ouverture de la PR ne change plus le nom de la carte, et
  `atboard decrire` ne change plus que la description (`--titre` renomme).
- La mise en veille : une session où rien ne se passe depuis douze heures se ferme et rend ses 150 à 250 Mo. Sa carte dit « En veille »,
  garde la question qui l'attendait, et un message la rouvre. Réglage neuf : `[machine] veille`, en heures (`0` : jamais) ; `atboard
  veille` montre lesquelles.
- Fermer une session arrête aussi les programmes que l'agent y avait détachés ; ils lui survivaient, avec leur mémoire.
- La page lit une conversation par petits morceaux : ouvrir plusieurs gros journaux à la fois lui prenait plus de 200 Mo sur les 300 de son
  service, contre une quarantaine maintenant. Ce que les services gardent en mémoire a une borne.
- Les prix d'Opus 5.6 et de Sonnet 5.6 : leur coût revient, y compris pour ce qui est déjà fait. Un modèle dont l'outil n'a pas le prix montre
  ses jetons à la place de « coût inconnu ».
- Le modèle et la réflexion par défaut de chaque compte se choisissent dans « Réglages », « Comptes » (le crayon). `atboard tache` et
  `atboard reprendre --compte` les prennent aussi : jusqu'ici, sans `--modele` ni `--effort`, le programme prenait les siens.
- Sur un ordinateur, la page a trois colonnes égales, qui commencent à la même hauteur et défilent chacune dans sa case : les tâches
  en cours, l'arbre des branches, la liste des PR et des commits. L'arbre et la liste défilent ensemble, un commit à la même hauteur
  des deux côtés ; survoler ou toucher l'un vaut pour l'autre. Un rangement déjà choisi garde son ordre et fait sa place à l'arbre.
- Sur une tablette et un téléphone, l'arbre est à gauche de la liste, dans la même case, et la liste garde sa largeur quel que soit le
  nombre de branches. Un téléphone en montre quatre et glisse de côté pour les autres ; « +3 › » dit combien il en reste.

## 0.3.0 — 2026-12-24

- « Livraison », dans l'en-tête de l'historique : ce qui est en production, ce qui n'y est pas encore, et cocher ce qui part dans la
  prochaine mise à jour. Une PR qui ne s'applique pas sans une autre se dit avant de confirmer. Ce qui n'est pas parti reste dans la
  liste. L'outil prépare et pousse le commit exact, puis passe la main au module du projet (`modules.livraison`) ou à une tâche d'agent,
  qui demande un accord avant la bascule. Il faut un module qui dise ses `livraisons`, avec le commit réel (`livre`).
- Une branche `release/…` dit si elle est en production, préparée ou remplacée, et les PR qu'elle porte.
- `atboard livraison` dit ce qui attend ; `atboard livraison verifier <commit>` refuse une mise à jour préparée si `main` ou la production
  ont bougé depuis.
- Plusieurs aperçus ouverts à la fois, un par commit, chacun à son adresse : en ouvrir un n'éteint plus celui que quelqu'un regarde.
  Au-delà de `[apercu] max` (3), celui qui n'a pas été regardé depuis le plus longtemps cède sa place. Il faut un module qui suive le
  nouveau protocole (`modules.apercus`, exemple dans `exemples/module_apercu/`) ; un module écrit pour l'ancien marche sans changement.
- `atboard apercu <tâche | PR | branche | commit>` : le même geste pour la page, une personne et un agent, avec `--json`. Une version
  déjà servie se rend tout de suite ; demandée deux fois, elle ne se prépare qu'une.
- « Voir » dit avant le clic où en est la version : prête, en construction, construite d'avance, ou à construire. Les aperçus ouverts
  se lisent et se ferment depuis la page.
- L'historique a deux colonnes : l'arbre des branches, et la liste des PR et des commits, qui garde sa largeur quel que soit leur
  nombre. Sur un téléphone, l'arbre montre quatre branches et glisse de côté pour les autres ; « +3 › » dit combien il en reste.
  Sur un ordinateur, il montre au bout de chaque branche la conversation qui la porte et où en est son agent.
- Les réponses rapides (« Que regarder ? », « Faire le point »…) ne sont plus sur les cartes, seulement dans la conversation.

## 0.2.0 — 2026-12-22

- Quatre connecteurs d'agents : Claude (Claude Code), ChatGPT (Codex), Mistral (Vibe) et Gemini (Antigravity), avec autant de
  comptes que l'on veut par connecteur. Chaque compte lance une tâche, y écrit, la reprend, et relit une PR. Vibe et Antigravity
  n'ont été essayés que devant de faux programmes, d'après leur documentation.
- Un sigle de trois caractères au plus par compte, montré partout où son nom ne tient pas.
- Une tâche passe d'un compte à un autre depuis la page (ou `atboard reprendre --compte`) : une conversation neuve, sur le même travail.
- « Réglages » a quatre volets. **Comptes** : en ajouter, les nommer, les connecter, les retirer. **Utilisation** : ce que chaque
  compte a consommé jour par jour, sur 7, 30 ou 90 jours, par les tâches, par les relectures, et hors de l'outil. **Projets** :
  en ajouter un par son dépôt GitHub, en retirer un (`atboard projet`). **Version** : celle qui tourne, si elle est à jour, et
  l'état de ses services ; une pastille sur le bouton annonce une version plus récente.
- « Mettre à jour », dans ce volet, installe la dernière version publiée et recharge la page dessus ; un échec laisse l'ancienne en
  service et dit pourquoi. Ce qui est proposé est une version publiée, plus l'état de `main`.
- « Monter une version », pour qui tient le dépôt de l'outil : le bouton compte les branches fusionnées depuis la dernière, puis la version
  se publie, corrective, classique ou principale.
- L'installation note vraiment d'où elle vient : la réponse de git se perdait, et la page n'aurait jamais su dire si une version plus récente
  existe.
- Le compte par défaut est le premier écrit dans les réglages, quel que soit son connecteur.
- Réglages neufs : `[comptes.<nom>] connecteur`, `sigle` et `autonomie`, `[codex] modeles` et `autonomie`, `[outils] vibe` et `agy`,
  `[outil] depot`.
- La page nomme « ChatGPT » le compte que tient Codex, jusqu'ici « Codex ».
- La page est une grille, sur toute la largeur de l'écran : quatre colonnes sur un téléphone, huit sur une tablette, douze sur
  un ordinateur. Chaque compte, la machine et chaque bloc y ont leur case, de petite à très grande. « Réglages », puis
  « Organiser », en change la taille et la place ; chaque sorte d'écran garde son rangement.
- Sur un ordinateur, les tâches en cours se lisent sur deux colonnes, et l'historique défile dans sa case.
- Plusieurs projets sur une page (`[page] chez`) : le nom du projet devient un menu, chaque projet garde son installation, et
  la commande d'une version installée trouve ses réglages quel que soit le dossier courant.
- « Réglages », en haut de la page : l'état de chaque compte et de GitHub, et s'y connecter sans ouvrir de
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
