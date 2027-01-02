# Mode d'emploi

L'usage d'Atboard au quotidien, geste par geste. L'installation est dans le [README](README.md) ; les réglages, dans
[docs/reglages.md](docs/reglages.md).

Presque tout se fait depuis la page, `https://dev.<domaine>` (ou l'adresse que tu as donnée dans `[page] hote`). La commande `atboard`
fait les mêmes gestes depuis un terminal de la machine ; `atboard aide` les liste. Elle se lance en root. Les noms d'unités et de
dossiers sont écrits ici pour le préfixe par défaut, `atboard`, et la branche principale s'y appelle `main` : la tienne peut avoir un autre
nom (`[projet] branche`).

Un seul agent suffit, et tout ce guide vaut pour lui, quel qu'il soit. Ce qui n'existe qu'avec Claude Code est dit au passage, et
[réuni plus bas](#avec-un-autre-agent-que-claude-code).

La règle qui tient tout : **une tâche = une conversation = un worktree = une branche**. Une PR n'est pas obligatoire :
[l'agent va jusqu'où le travail le demande](#jusquoù-va-une-tâche).

Avec l'accès par mot de passe, la page demande celui que tu as choisi par `atboard acces`. Une session dure trente
jours sur cet appareil (`[acces] jours`) ; « Se déconnecter » est au bas de « Outils ».

## Se déplacer dans la page

La page s'ouvre sur « Travaux ». La navigation reste en bas sur téléphone et tablette. Sur ordinateur, elle est à gauche,
avec les dix conversations les plus récentes des tâches actives et des discussions ouvertes.

| Vue | Ce qui y est |
| --- | --- |
| « Travaux » | les tâches, les chantiers, les discussions, les aperçus et la production |
| « Projet » | l'explorateur et la mémoire |
| « Versions » | la branche principale, l'historique, les PR, les livraisons |
| « Outils » | les comptes et la machine, les réglages, la consommation, le Lab, et « Se déconnecter » |

- Un nombre sur « Travaux » compte les décisions qui t'attendent ; un point sur « Outils » annonce une machine saturée ou une nouvelle version
  d'Atboard.
- **« Retour »**, celui du navigateur ou de ton téléphone, ramène d'où tu viens, à la même hauteur. Une fenêtre ouverte depuis une autre a aussi
  son bouton « Retour » ; la croix, elle, ferme tout.
- **Une adresse se partage** : `#travaux`, `#projet`, `#versions`, `#plus`, et celle d'une fenêtre, comme `#ouvrir=<tâche>`, `#memoire=<note>`,
  `#explorateur=<branche>:<fichier>`, `#livraison`, `#consommation` ou `#reglages=version`. Il faut toujours se connecter pour l'ouvrir.

## Connecter ses comptes

« Outils », « Réglages » (au propriétaire seul) s'ouvre sur « Comptes » : les tiens, rangés par
connecteur (Claude, ChatGPT, Mistral, Gemini, et ceux que tes réglages déclarent), et GitHub. « Ajouter un compte » en relie un de plus, autant que tu en as par
connecteur. Un compte a un nom et un **sigle** de trois lettres ou chiffres au plus (« Compte perso 1 », « Cp1 ») : c'est le sigle que
montrent les carrés, les cartes et les fiches. Le crayon les change, ou retire un compte que la page a ajouté ; son dossier
reste sur la machine.

Le crayon règle aussi le **modèle** et la **réflexion par défaut** du compte : ceux d'une tâche lancée sans en choisir, de la
page ou d'un terminal, et d'une tâche dont ce compte prend la suite. Une conversation déjà commencée garde les siens. Pour
ChatGPT, Mistral et Gemini, « Codex choisit » (ou Vibe, ou Antigravity) laisse le programme décider. Mistral et Gemini n'annoncent
pas leurs modèles : il faut les écrire dans les réglages (`modeles`) pour en choisir un.

« Connecter » lance le programme officiel de ce compte sur la machine ; la page montre ce qu'il demande.

- **Claude** : ouvre le lien, connecte-toi, puis colle sur la page le code qu'il te donne. Le compte connecté est celui
  que ton navigateur a ouvert : avec deux abonnements, vérifie lequel.
- **Gemini** : de même, le lien puis le code à coller.
- **Mistral** : Vibe ne se connecte que dans un terminal ; la page donne la commande à y lancer. Un agent déclaré, de même.
- **ChatGPT et GitHub** : copie le code court, ouvre le lien, donne-le. La page voit seule que c'est fait.

Le lien vaut un quart d'heure. Abandonner ne change rien, sauf pour ChatGPT : Codex efface sa connexion dès
qu'on en demande une autre, et la page le dit avant. Si ChatGPT refuse le code, autorise la connexion par code dans les
réglages de sécurité de ton compte ChatGPT.

## Lancer une tâche

**Depuis la page.** Le bouton « Nouvelle tâche », en haut (« + » sur un téléphone), ouvre une fiche :

- le titre est facultatif. Sans lui, la tâche reçoit [son nom](#le-nom-dune-tâche) : d'un petit modèle (Haiku) qui lit la consigne, en
  deux ou trois secondes et pour une fraction de centime, si le compte choisi est chez Claude ; sinon, de la consigne elle-même ;
- avec plusieurs comptes, tu choisis celui qui travaille, quel que soit son connecteur ; la fiche dit ce qu'il lui reste de quota, et
  t'en [propose un autre](#quel-compte-prendre) quand il y a une raison ;
- le message est la consigne (de 10 à 12 000 caractères) ; tu peux y joindre des fichiers ;
- le modèle et l'effort de réflexion se choisissent sous le message ; sans choix, ceux du compte, ou ceux que
  son programme prend de lui-même ;
- trois départs rapides ajoutent une phrase à la consigne : « Plan d'abord », « Enquête », « Retouches » ;
- devant eux, « Discuter » ouvre [une discussion](#discuter-sans-créer-de-branche) au lieu d'une tâche, et une liste choisit son
  [chantier](#mener-un-objectif-plus-grand-quune-tâche), si elle en a un.

Si ce que tu écris ressemble à une tâche ou à une PR déjà ouverte, la fiche propose de lui écrire plutôt. Une fiche
commencée est gardée en brouillon sur la machine : tu la retrouves depuis un autre appareil.

**Depuis un terminal.**

```bash
atboard tache "Corrige le tri de la liste des clients" --titre "Tri de la liste des clients"
```

Les options : `--titre`, `--description`, `--nom`, `--chantier`, `--compte`, `--modele`, `--effort`, et `--joindre <fichier>`, qui se
répète.

### Préparer une tâche depuis un lien

`https://dev.example.org/#tache=<texte encodé>` ouvre « Nouvelle tâche » avec ce texte : de quoi faire un favori, un raccourci de téléphone ou un
bouton dans l'app de ton projet. En JavaScript : `'#tache=' + encodeURIComponent(texte)`.

- Rien ne part sans toi : tu relis, puis tu envoies. Le texte vient peut-être de quelqu'un d'autre.
- Une saisie déjà commencée n'est pas perdue : elle reste dans « Brouillons », et la page le dit.
- Le texte ne va à aucun serveur avant l'envoi, et quitte l'adresse aussitôt lu. Sans session, il attend dans l'onglet que tu te connectes.
- 12 000 caractères au plus, comme une consigne.

`#ouvrir=<tâche>` ouvre de même la conversation d'une tâche : c'est là que mènent les boutons de Discord.

### Le nom d'une tâche

Il se donne une fois, au lancement, et reste le même jusqu'au bout : sur sa ligne, dans la fiche, dans `atboard taches`, et dans le
nom de sa branche, de son worktree et de sa session. L'ouverture d'une PR n'y change rien, et l'agent apprend ce nom pour le
donner aussi à sa PR, si elle en a une.

Si aucun modèle ne peut le donner (un compte qui n'est pas chez Claude, un quota épuisé, une réponse trop lente), la branche se
nomme d'après la consigne, sans ses formules (« Peux-tu », « Est-ce qu'on peut »), et l'agent donne le titre, une seule fois. Pour
renommer une tâche : `atboard decrire --titre "Le nouveau titre" --tache <nom>` ; sa branche garde son nom.

**Depuis l'app Claude.** Chaque compte Claude a sur la machine un serveur Remote Control de Claude Code : dans l'app Claude de
ce compte, tu ouvres une session sur la machine. Elle part elle aussi dans son propre worktree, et la page la montre.
Elle ne se pilote pas depuis la page, et ce serveur peut s'éteindre : voir « Les sessions ouvertes depuis l'app Claude ».

**Ce qui se passe alors.** Atboard crée un worktree dans le dossier des worktrees, sur une branche `tache/<nom>` partie
d'`origin/main`, y relie les fichiers de `[worktree] liens`, lance la commande de `[worktree] preparer`, et y ouvre l'agent dans un
terminal caché. À ta consigne, l'outil ajoute un paragraphe qui dit à l'agent ses règles : travailler sur sa branche, jamais sur `main` ; choisir le plus léger de ce qui convient (répondre, un
commit, une PR) ; ne lancer pendant le travail que les tests de ce qu'il touche, et la suite entière une fois, à la fin ; te
laisser fusionner ; dire d'abord en une phrase ce qu'il change par `atboard decrire`. Les règles que ton projet se donne
passent avant celles-là. Pour dire autrement jusqu'où aller et quoi essayer, écris-le dans `[taches] consignes`.

## Jusqu'où va une tâche

Dis-le dans ta consigne si tu y tiens (« sans PR », « ouvre une PR ») ; sinon l'agent en juge. Pour le dire une fois pour toutes, avec tes
mots : `[taches] consignes`.

| Ce que tu demandes | Ce que fait l'agent | Comment cela finit |
| --- | --- | --- |
| une question, une analyse, un avis | il répond dans la conversation, sans commit ni PR | elle s'archive seule, ou « Terminer » |
| un petit changement sûr | un commit poussé sur sa branche, sans PR | « Poser sur main » |
| un changement plus gros, ou risqué | une PR, avec sa CI et son aperçu | « Fusionner » |
| la suite d'une PR déjà ouverte | il rejoint cette PR et y pousse ses commits | « Fusionner », une fois pour tous |

Le suivi déplié dit lequel de ces parcours suit la tâche, l'étape où elle en est, la suivante, et ce qui est attendu de toi.

**« Poser sur main »** est ton geste, comme la fusion. L'outil fait de la branche **un** commit sur la version actuelle de `main` et le
pousse, sans toucher à ton dossier ; la branche de GitHub part avec. Un seul commit garde son message et son auteur ; plusieurs
prennent le nom de la tâche. Rien ne part s'il y a un conflit, une modification pas commitée, une PR ouverte, ou si la branche a
changé depuis que tu regardes ; ni si GitHub protège `main` : il faut alors une PR. Aucune CI n'a vu ce commit avant : celle de `main`
passe après.

**Toujours une PR.** Avec `[pr] toujours = true`, « Poser sur main » disparaît et le service le refuse : du code, même un petit
changement, passe par une PR, et l'agent le sait. Une question se répond toujours sans commit.

**« Terminer »** ferme la conversation d'une tâche qui n'a rien à livrer et retire son worktree. Il refuse s'il y reste une
modification ou un commit à elle. Sans ce geste, une question à laquelle il a répondu s'archive seule deux jours après le dernier message ; ce délai
se règle dans « Réglages », « Projets ». Rien ne se perd : elle se relit dans « Tâches finies », et **un message la rouvre**, avec ses fichiers joints.

**Plusieurs conversations pour une PR.** L'agent lance `atboard rejoindre <N° de PR>` avant de rien changer : son worktree part de la
tête de cette PR, et il pousse sur sa branche. Sa ligne dépliée dit « Pour la PR #12 », et la ligne de la PR combien de conversations y
travaillent. Dis-le dans ta consigne en [citant la PR](#lui-écrire) avec « @ ».

```bash
atboard terminer tri-de-la-liste   # la même chose que le bouton
atboard rouvrir tri-de-la-liste --consigne "Et par nom ?"
atboard rejoindre 12               # par l'agent, dans son worktree neuf
```

## La suivre

Dans **Travaux**, les tâches qui attendent une action passent en tête. « À traiter » les isole. Touche à nouveau ce bouton
pour revoir toute la liste. La recherche porte sur les tâches en cours. Tu peux saisir des mots du titre, une branche, un numéro
de PR, un compte ou un chantier. Les accents et les majuscules ne comptent pas.

« Tri » range les tâches en cours par priorité, par activité récente, par date de création ou par nom. « Priorité » est l'ordre
d'origine : ce qui t'attend, puis les PR ouvertes, puis l'activité la plus récente. L'activité compte les messages autant que les commits,
et une tâche dont l'agent travaille passe devant. Ton choix reste sur cet appareil.

- **Le titre** ouvre la fiche. La bulle ouvre directement la conversation.
- **Le chevron** déplie le suivi, avec les étapes, les contrôles et les autres actions. Le suivi reste ouvert quand les données changent.
- **Voir main** ouvre l'application sur la branche principale. Si le projet ne sert aucune application, le propriétaire peut ouvrir
  les fichiers de cette branche et un lecteur peut consulter son historique.
- **Production** indique ce qui tourne pour chaque composant et combien de changements restent à livrer depuis la branche principale.
  Touche la ligne pour ouvrir la livraison. Un projet qui publie des versions sans déploiement suivi indique « Version publiée ».
  « Non renseignée » signifie que le projet ne donne aucune information de production.

Une tâche finie quitte « En cours » et rejoint « Finies » sous la liste,
avec « Terminer » et sa conversation. Lui écrire l'y ramène. **Quand tout son travail est dans `main`, elle se range seule**, quelques minutes après son dernier
mot, où que sa PR ait été fusionnée, et même si l'agent a changé de branche. Si quelque chose la retient, un fichier pas commité par exemple, rien n'est retiré :
sa ligne dit quoi, et le geste qui la libère.

| Ce que dit le suivi | Ce que cela veut dire |
| --- | --- |
| « Agent qui démarre » | la session se lance, son worktree se prépare |
| « Agent au travail » | il travaille |
| « Attend ses sous-agents », « Attend une commande » | il attend la fin de ce qu'il a lancé |
| « Attend ta réponse », « Attend ton autorisation » | il t'attend : la ligne montre sa demande, et « Répondre » ouvre la conversation |
| « Arrêté : seuil atteint » | la tâche a coûté le montant que tu as choisi : « Continuer » accorde la suite (« Les seuils de dépense ») |
| « Agent disponible » | il a fini son tour : sa session reste ouverte, prête à te lire |
| « À essayer » | sa PR t'attend en brouillon, [à essayer puis à valider](#la-pr-la-ci-la-fusion) avant sa CI |
| « En veille » | sa session est fermée et a rendu sa mémoire, à ton geste ou après douze heures sans rien ; lui écrire la rouvre là où elle en était |
| « Agent arrêté » | sa session est fermée ; lui écrire la rouvre |
| « Agent ailleurs » | la branche n'a pas de worktree sur cette machine : elle vient d'ailleurs |

Toucher le titre ouvre la fiche, avec jusqu'à quatre onglets : « Conversation » (les messages, ce que l'agent a fait
entre deux, ses sous-agents), « Points » (ce qu'une relecture ou la CI ont relevé), « Images » (si un module du projet
en prend) et « Détails ». L'historique, dans « Versions », montre les commits, les branches et les fusions ; un champ y cherche.

Dans la conversation :

- **Où en est l'agent**, au bas du fil pendant qu'il travaille : l'étape qu'il s'est donnée (« étape 2 sur 5 ») si son programme la dit,
  sinon ce qu'il fait, et pourquoi quand il l'a écrit.
- **Ce qu'il a confié à d'autres**, là où il l'a fait : « 3 sous-agents · 2 finis · 4 min ». Toucher la ligne déroule la mission et la
  conclusion de chacun ; toucher l'un d'eux ouvre sa conversation, tant que son programme la garde. Ceux qui travaillent se voient aussi en
  bas, avec leur action du moment.
- Un programme qui ne dit rien de ses sous-agents ou de ses étapes n'en montre rien : la page ne devine pas. Ce que chacun
  dit : [docs/fonctionnement.md](docs/fonctionnement.md#ce-que-loutil-fait-des-autres-agents).

L'historique a deux colonnes : l'arbre des branches à gauche, la liste des PR et des commits à droite.

- Un commit est à la même hauteur des deux côtés, et les deux défilent ensemble. Survoler l'un montre l'autre ; toucher un commit
  dans l'arbre, c'est toucher sa ligne.
- L'arbre prend la largeur qu'il lui faut, jusqu'à une limite : quatre branches sur un téléphone, `main` comprise ; la moitié de la
  case sur une tablette ; un tiers de la page sur un ordinateur, moins si la case est étroite.
- S'il y a d'autres branches à cette hauteur, « +3 › » le dit en haut de l'arbre : fais-le glisser de côté, ou touche ce signe. La
  liste ne bouge pas.
- Pendant une recherche, l'arbre laisse sa place aux résultats, chacun avec son rond.
- Toucher la ligne d'une PR passée déplie ses commits ; la toucher de nouveau les range.

Depuis un terminal :

```bash
atboard taches            # l'état de chaque tâche : branche, PR, CI, relecture, session
atboard taches --json     # la même chose, pour un script
```

Une tâche se désigne par son nom, un bout de son nom s'il n'y en a qu'une, sa branche ou le numéro de sa PR.

## Lui écrire

Dans l'onglet « Conversation », la saisie du bas envoie un message à l'agent.

- Sous le message, des réponses rapides remplissent la saisie, que tu relis avant d'envoyer : « Où en es-tu ? »,
  « Ouvrir la PR », « Terminer », « Faire le point »… Elles changent selon l'état de la tâche, et ne sont qu'ici : une ligne ne
  porte que ses boutons.
- « @ » cite un élément du projet : une tâche en cours, une PR (ouverte, fusionnée ou fermée), un commit de `main`. La suite de ce que
  tu tapes choisit : `@12`, `@tri`. Ce qui part est écrit en clair (« PR #12 (« Tri de la liste », fusionnée, branche …) ») :
  l'agent sait de quoi tu parles.
- « / » propose ce qui se lance dans la session : `/compact`, et les skills qu'elle a annoncés.
- Le modèle et l'effort se changent pour cette session. Un autre modèle relit toute la conversation ; un autre effort
  ne le fait pas.
- Fichiers joints : images (jpg, png, webp, gif ; 4 Mo), PDF, texte, CSV, JSON, `.gz`, `.zip` (25 Mo). Quatre images
  et quatre autres fichiers par message. L'agent les lit par leur chemin ; rien n'est ouvert ni décompressé par
  l'outil.

Écrire à une tâche dont la session est arrêtée la rouvre avec ce message.

```bash
atboard ecrire tri-de-la-liste --consigne "Ajoute un test pour le cas vide." --joindre /tmp/capture.png
```

## Répondre à une question ou à une autorisation

Quand Claude Code pose une question à choix ou demande une autorisation, la demande s'affiche au-dessus de la saisie,
en entier : tout ce qui serait lancé ou écrit, sans résumé.

- **Question** : tu coches, tu peux ajouter ta propre réponse, puis « Répondre ».
- **Autorisation** : « Autoriser une fois » ou « Refuser », avec « Un mot pour l'agent » si tu veux lui dire pourquoi.

Ce qu'il faut savoir :

- La même demande s'affiche aussi dans l'app Claude. La première réponse l'emporte.
- Une demande apparue depuis moins de 0,6 seconde ne réagit pas encore : un toucher parti trop tôt n'autorise rien.
- La demande d'un sous-agent et la validation d'un plan ne se répondent pas depuis la page : réponds dans l'app Claude.
- Aucune commande `atboard` ne répond à une demande : c'est un geste du propriétaire, sur la page.

Un agent qui n'a pas d'outil de question en pose une par `atboard demander "Rouge ou bleu"`, dans son worktree : elle t'attend dans la
page et dans Discord jusqu'à ta prochaine parole dans sa conversation. Une question à la fois. À défaut seulement, l'outil regarde si le dernier message finit
par une question. Pour une livraison, la note `accord` du registre suffit à la demander.

## L'interrompre

Quand l'agent travaille et que la saisie est vide, le bouton d'envoi devient « Arrêter ». Il fait ce que fait la touche
Échap dans le terminal de Claude Code : le tour en cours s'arrête, la conversation reste. Si l'agent attend ses
sous-agents, ce sont eux qui s'arrêtent.

Un panneau ouvert à côté de sa conversation (un plan à commenter, par exemple) ne gêne ni l'arrêt, ni un message, ni un changement de
modèle. Seul un commentaire que tu y as commencé retient la page : il se perdrait, et elle te le dit.

```bash
atboard interrompre tri-de-la-liste
```

## La fermer, la reprendre

```bash
atboard clore tri-de-la-liste           # ferme la session si l'agent attend ; worktree et journal restent
atboard reprendre tri-de-la-liste       # rouvre sa dernière conversation
atboard reprendre tri-de-la-liste --consigne "Reprends où tu en étais." --compte second
```

Depuis la page, écrire à une tâche arrêtée suffit. Une conversation reprise garde son modèle ; l'outil lui repasse
l'effort de sa dernière réponse. Après la fusion de sa PR, ou une fois son commit posé sur `main`, la conversation d'une tâche se ferme seule.

Fermer une session arrête aussi ce que l'agent y avait laissé tourner à part (un serveur de développement, par exemple). Un
conteneur ou un service de systemd qu'il a lancé n'est pas touché.

**La veille.** Une session ouverte garde de 150 à 250 Mo, même quand l'agent n'a plus rien à faire. Après douze heures sans rien,
elle se ferme seule ; la ligne dit « En veille », garde la question qui l'attendait, et un message la rouvre là où elle en était.
D'ici là, elle ne se suit plus dans l'app Claude. Reste ouverte celle qui travaille, attend une réponse à choix ou une autorisation,
a un brouillon dans sa saisie, ou a laissé tourner un programme. La durée se règle : `[machine] veille`, en heures (`0` : jamais).
`atboard veille` montre lesquelles se fermeraient maintenant.

**La mettre en veille toi-même**, sans attendre : dans « Détails », « Mettre en veille ». Si l'agent travaille, le bouton dit « Arrêter et
mettre en veille » : son tour s'arrête d'abord. Un message arrêté avant d'avoir été lu revient dans ta saisie. Rien ne se perd sans le dire :
un brouillon dans son terminal ou une demande ouverte l'empêche, et un programme qu'il a laissé tourner est nommé avant d'être arrêté.

```bash
atboard endormir tri-de-la-liste         # l'arrête s'il travaille, puis ferme sa session
atboard endormir tri-de-la-liste --oui   # même si un programme qu'il a lancé s'arrête avec elle
```

## Changer de compte en cours de route

Sous la saisie d'une tâche, la première liste est son compte. En choisir un autre, puis écrire : il prend la suite, dans le
même worktree et sur la même branche. C'est une conversation neuve : l'outil lui donne la fiche de contexte de la tâche, l'état de Git, la
consigne de départ, ce que tu as répondu aux questions, les derniers échanges, puis ton message. « Voir ce qu'il saura », au-dessus de la
saisie, te montre ce texte mot pour mot avant l'envoi, avec les règles du projet. La même vue s'ouvre à tout moment par « Ce que cet agent
sait », au bas de « Détails » : elle commence alors par ce que l'agent en place a déjà reçu. Revenir au premier compte en commence une neuve aussi : son ancien fil ignore ce qui
s'est fait depuis. L'agent d'avant doit avoir fini son tour, ou être arrêté.

Pour toi, la conversation reste un seul fil : un trait dit quel agent prend la suite, et « Plus ancien » remonte jusqu'au début.

### Quel compte prendre

Au lancement d'une tâche, et quand tu changes d'agent, une phrase au-dessus de la saisie peut te proposer un autre compte que celui que tu
as choisi. Elle donne sa raison, et un bouton pour le prendre :

- **son quota** : le compte choisi a utilisé 80 % ou plus d'une de ses limites, un autre en est à 60 % ou moins ;
- **son coût** : ce genre de tâche (une réponse, un commit, une PR, d'après le départ que tu as choisi) coûte d'habitude nettement moins
  ailleurs. Il faut quatre tâches finies de ce genre avec chacun des deux comptes.

Elle dit aussi ce que l'autre compte sait faire. Sans raison ou sans assez de données, rien ne s'affiche. Ton compte par défaut ne change
pas, et rien ne change sans toi. Un compte dont le quota ne se lit pas (Mistral, Gemini, un agent déclaré) n'est jamais proposé.

**Quand un quota arrive au bout**, à 90 %, tu le sais avant l'arrêt. Discord te prévient une fois par limite, si un agent travaille avec ce
compte. Le suivi de la tâche le dit, et sa saisie propose « Passer la main à… » : ce bouton choisit l'autre compte et prépare un message, tu
relis et tu envoies. Un agent qui travaille encore doit d'abord finir son tour, ou être arrêté.

### La fiche de contexte

Une décision prise il y a trente messages ne tient pas dans les derniers échanges. Chaque tâche a donc une fiche, au bas de « Détails » :
objectif, décisions, contraintes, problèmes rencontrés, contrôles faits, reste à vérifier, questions en attente, références. L'agent y
note une phrase au passage ; aucun autre agent n'est payé pour la rédiger. Touche un point pour le récrire, le retirer ou dire que tu l'as
vérifié ; « Ajouter » en pose un. L'agent apprend tes changements la prochaine fois qu'il note quelque chose : si c'est pressé, écris-lui.

Un contrôle dit toujours d'où il vient :

- **Déclaré, pas vérifié** : l'agent le dit, personne ne l'a contrôlé ;
- **Test réussi** ou **en échec**, à tel commit : l'outil a lancé ce test lui-même et vu son résultat. Si le code a changé depuis, il le dit ;
- **Constaté par Atboard** : la CI de la PR, une relecture, ta validation ou ta fusion ;
- **Vérifié par le propriétaire** : tu l'as dit dans la page.

```bash
atboard noter                                          # dans le worktree : la fiche entière
atboard noter decision "On garde SQLite" reste "Essayer sur un vieux téléphone"
atboard noter --regler R1                              # ce point n'a plus cours
atboard noter --test npm test                          # lance le test, et note son résultat
```

Une fiche vide ne gêne rien : la passation donne alors l'état de Git et les échanges.

## Mener un objectif plus grand qu'une tâche

Un **chantier** réunit des tâches qui vont au même but. C'est un nom, une fiche (la même que celle d'une tâche) et la liste de ses tâches, en
cours et finies, avec leurs PR. Rien d'autre : ni étapes, ni dates, ni pourcentage. Une tâche sans chantier reste le cas normal, et la page
ne montre rien des chantiers tant que tu n'en as pas.

- **Le choisir** : dans la liste sous la saisie d'une nouvelle tâche, ou plus tard, dans « Détails », « Chantier ». « Nouveau chantier… » en
  nomme un ; depuis la saisie, il n'est créé qu'à l'envoi.
- **Sa fiche** : touche-le, sous les tâches en cours. Tu y écris l'objectif, ce qui est décidé, ce qu'il ne faut pas toucher. Chaque tâche la
  reçoit avec sa première consigne, et de nouveau quand un autre agent prend la suite, avec le nom des autres tâches du chantier. Une
  conversation déjà ouverte n'apprend pas un changement d'elle-même : écris-lui, ou l'agent lance `atboard chantier`.
- **Ce qu'une tâche finie laisse** : ses décisions et ce qui reste à vérifier se proposent dans le chantier. « Garder » en ajoute un à la
  fiche ; rien n'y monte tout seul.
- **Le ranger** : il ne se propose plus et passe dans « Chantiers rangés » ; « Ressortir » le ramène. Ranger un chantier qui n'a ni tâche ni
  rien dans sa fiche le retire pour de bon.

```bash
atboard tache "Écris la page de recherche" --chantier "Refonte de la recherche"
atboard chantier                                       # dans une tâche : son chantier ; ailleurs, la liste
atboard chantier "Refonte de la recherche" --tache tri-de-la-liste
atboard chantier --tache tri-de-la-liste --sortir
```

## Discuter sans créer de branche

Pour réfléchir, comprendre le code, préparer une tâche : « Nouvelle tâche », puis « Discuter ». L'agent lit la branche principale telle qu'elle est sur
la machine et te répond ; il n'a ni branche, ni worktree, et ne peut rien écrire. Tu lui écris, l'interromps, le mets en veille et changes d'agent
comme pour une tâche. Les discussions ouvertes sont sous les tâches en cours. En ligne de commande : `atboard discuter "<question>"`.

**La lecture seule tient au programme, pas à la consigne.** La page dit ce qu'elle vaut pour le compte choisi :

| Agent | Ce qui l'empêche d'écrire | Vérifié |
| --- | --- | --- |
| Claude Code | seuls ses outils de lecture existent, sans commande ni connecteur | oui, conversation reprise comprise |
| Codex | son bac à sable en lecture seule, sans connecteur | oui, conversation reprise comprise |
| Vibe | seuls ses deux outils de lecture sont donnés | non : d'après sa documentation |
| Antigravity | seule la lecture d'un fichier est permise | non : d'après sa documentation |
| un agent déclaré | rien que l'outil connaisse | il ne peut pas ouvrir de discussion |

Les sous-agents qu'elle lance n'en peuvent pas plus. « Passer la main à… » et le conseil de compte n'y montrent qu'un compte de ce tableau.

Lire, c'est tout lire : l'agent voit ce que voit le compte qui fait tourner Atboard, comme dans une tâche.

**« Transformer en tâche »**, sous un message ou pour toute la discussion : la saisie d'une nouvelle tâche s'ouvre remplie, avec la consigne, ce que
la fiche de la discussion a retenu et son chantier. Relis, retire ce qui ne sert pas, puis envoie : rien ne part avant. Une longue discussion
est coupée, tes dernières demandes gardées d'abord ; « Écris la consigne », avant, demande à l'agent un texte complet. Les fichiers joints ne
suivent pas.

**« Archiver »** la ferme. Ses échanges et sa fiche se relisent dans « Tâches finies », où un message la rouvre, et d'où elle peut encore devenir une tâche. Une
discussion où rien ne s'est dit depuis quatorze jours s'archive au ménage de la nuit.

## Avec un autre agent que Claude Code

ChatGPT, Mistral, Gemini, ou un agent que tes réglages déclarent : les gestes sont les mêmes, lancer, écrire, arrêter, reprendre, faire
relire. Ce qui diffère tient à leurs programmes, que l'outil lance un message à la fois :

- l'agent ne pose pas de question en cours de route et ne demande pas d'autorisation : son programme juge lui-même ce qu'il
  peut lancer, et refuse le reste (`autonomie`, dans [docs/reglages.md](docs/reglages.md)) ;
- un message envoyé pendant qu'il travaille attend la fin de son tour, puis part avec le modèle choisi au moment de l'envoi. Si la
  session se coupe entre-temps, il part à la reprise ;
- ses commandes « / », sa place dans le contexte et l'app de son éditeur ne se montrent pas ici ;
- le compte ChatGPT montre ses limites ; les autres n'en donnent pas à l'outil.

Ce que chacun permet, ligne par ligne : [docs/reglages.md](docs/reglages.md), `[comptes.<nom>]`. Vibe, Antigravity et un agent déclaré
n'ont encore été essayés que devant de faux programmes : commence par une petite tâche.

## Les sessions ouvertes depuis l'app Claude

La page les montre comme les autres, avec leur branche et leur PR, mais ne peut ni leur écrire, ni répondre à leurs
demandes, ni les interrompre : à la place de la saisie, elle propose « Répondre dans l'app Claude ». Seules les
sessions lancées par `atboard tache` ou reprises par `atboard reprendre` se pilotent depuis la page. Une fois une
telle session terminée, écrire à sa tâche depuis la page la rouvre dans le terminal caché : elle se pilote alors d'ici.

**Garder ce service, ou non.** Pour qu'une session s'ouvre depuis l'app, un petit serveur reste allumé sur la machine, un par compte
Claude. C'est un secours si la page ne répond plus ; il garde de la mémoire en permanence. « Réglages », « Comptes », « Sessions depuis
l'app Claude » le règle par Oui ou Non, compte par compte, et montre ce qu'il occupe en ce moment.

- **Non** : il s'arrête, et le reste après un redémarrage de la machine, une réinstallation ou une mise à jour. S'il a des sessions
  ouvertes, la page dit combien et demande avant de les fermer. Leur travail reste dans leur worktree : écris à leur tâche pour les reprendre.
- **Oui** : il repart. C'est aussi le geste à faire s'il est noté « Arrêté », ou quand tu viens de connecter ce compte.

Les tâches lancées de la page ou par `atboard tache` n'en ont pas besoin, dans les deux cas. Le choix ne vaut que pour ce projet. Un compte
réglé à `capacite = 0` n'a pas de serveur : la page ne propose alors rien.

## La PR, la CI, la fusion

Quand le travail demande une PR, l'agent pousse sa branche et l'ouvre en brouillon. Quand il a fini, tu l'essaies et tu la valides ; sa CI
passe alors, puis tu fusionnes. Le suivi déroule les étapes : d'abord Agent et Commits, puis Essai ; une fois la PR prête, CI,
Relecture, Fusion (et Aperçu, si un module de ton projet en fournit un).

**La CI.** Nomme le contrôle de ta CI dans `[pr] ci_requise` : tant qu'il n'a pas réussi, la PR n'est pas verte. Sans
ce réglage, une PR prête qui n'a encore aucun contrôle passe pour verte.

Une CI se paie en temps de calcul : une fois par version d'une PR prête, puis une fois sur `main`, suffit. Dans GitHub Actions, limite
`push` à `branches: [main]` (sinon chaque poussée sur une PR la lance deux fois) et saute les brouillons
(`if: github.event_name == 'push' || !github.event.pull_request.draft`).

**Ailleurs que chez GitHub.** « Réglages », « Tests » fait passer les tests sur cette machine, ou sur une autre que tu ajoutes dans « Machines » par
son nom ssh, pour tout le projet ; la fiche d'une PR, « Détails », pour elle seule. Il y faut la commande de ton projet, que la page aide à
écrire. Leur résultat vaut pour un seul commit et tient alors lieu de CI : le suivi dit « Tests », jamais « CI », et « Fusionner » redit où, quand
et avec quelle commande ils ont tourné. Au bas du même volet, les minutes de CI qu'il reste au compte GitHub. Ce que cela isole, et ce que cela n'isole pas : [docs/tests.md](docs/tests.md).

**Essayer avant la CI.** Tu essaies, tu valides, la CI passe une fois, tu fusionnes. Une version que tu fais reprendre ne coûte alors
aucune CI. C'est l'ordre ordinaire, sans rien régler ; sans CI, ou si la tienne tourne aussi sur les brouillons, rien n'attend et tu fusionnes
aussitôt. Pour t'en passer : `[pr] validation = false` ([docs/reglages.md](docs/reglages.md)) ; l'agent passe alors sa PR prête lui-même
dès qu'il a fini (`gh pr ready`) et attend sa CI (`atboard pr-attendre`).

1. L'agent laisse sa PR en brouillon et te dit quoi regarder. Quand il a fini son tour, que tout est commité et poussé, la ligne dit
   « À essayer », passe devant, et Discord sonne une fois pour cette version.
2. Il manque quelque chose : écris-le. Tu peux aussi demander une relecture dès maintenant, onglet « Points » : ses corrections se feront
   avant la CI.
3. C'est bon : « Valider ». La fiche redit de quelle version il s'agit, et refuse si l'agent a poussé depuis. La PR passe en prête, et sa CI
   part si le projet en a une. En commande : `atboard valider 12` montre la version à essayer, `atboard valider 12 <commit>` la valide.
4. CI verte : « Fusionner », comme toujours. L'aperçu que tu as ouvert avant de valider ne se conseille plus ; l'accord d'un risque élevé,
   lui, reste exigé.

Après ta validation :

| Ce qui arrive | Ce que devient la PR |
| --- | --- |
| GitHub ne lance pas la CI (plus de minutes, paiement refusé) | le suivi dit « CI : Pas lancée » et pourquoi ; ce n'est pas un échec du code, et l'agent n'est pas averti |
| la CI échoue | l'agent en est averti une fois et corrige sur la PR prête ; elle ne revient à toi que si le code du site change |
| tu demandes un changement | elle revient en brouillon juste avant que l'agent le pousse : aucune CI ne part, et tu l'essaies de nouveau. Si le dépôt garde son propre crochet `pre-push`, elle y revient quelques minutes après |
| tu poses une question | rien : l'agent répond, la PR reste prête |
| `main` a avancé, avec ou sans conflit | elle reste prête : reprendre `main` ne demande pas de nouvelle validation |

**Le risque.** Si ta CI pose une étiquette `risque:faible`, `risque:moyen` ou `risque:eleve` (`[pr] risque_etiquete`),
la carte la montre et la fusion l'attend. Sinon toute PR vaut `[pr] risque_defaut`.
Quand ses tests passent ailleurs, c'est leur commande ou ton module qui dit ce niveau ; s'ils n'en disent rien, la fusion demande ton accord.

**Ce qui a été vérifié.** « Détails », « Valider » et « Fusionner » montrent la même liste : la CI, la relecture, la correction de ses remarques, la
relecture de ces corrections, ton essai, les contrôles à la main que ton projet demande, et les tests que la fiche de contexte a gardés. Chacun a son état :

| État | Ce que cela veut dire |
| --- | --- |
| Réussi | constaté sur cette version, par quelqu'un d'autre que l'agent |
| Échoué | fait, et le résultat est mauvais |
| Déclaré | l'agent le dit, personne ne l'a vérifié : ses remarques « dites corrigées », par exemple |
| Pas fait | personne ne l'a fait |
| À refaire | fait sur une version d'avant : le code a changé depuis |
| En cours | la CI tourne, la relecture est demandée |

Le suivi et Discord n'en gardent que les manques : « Réserves : pas relue, pas essayée ». Rien ne bloque : tu décides en le sachant.

**La fusion est ton geste.** Aucun agent, aucun minuteur ne fusionne. « Fusionner » ouvre une fiche qui redit cette liste
et le risque, puis revérifie tout sur GitHub à l'instant. Elle refuse si :

- la PR est fermée, en brouillon, ou ne vise pas `main` ;
- la PR a changé depuis que tu l'as regardée ;
- la CI n'est pas verte, ou les tests n'ont pas réussi là où tu les fais passer ;
- le niveau de risque est inconnu ;
- ton accord explicite manque : risque élevé, ou risque moyen pour ce que l'aperçu ne montre pas
  (`[pr] hors_apercu`). Le bouton devient alors « Donner mon accord et fusionner ».

**Fusionné n'est pas livré.** L'historique, le commit et « Tâches finies » disent de chaque PR si elle est en production, sur quels composants, ou si elle
reste à livrer ; dans un projet qui publie des versions, si elle est publiée.

**L'aperçu se conseille, il ne s'exige pas.** Quand le code du site change (`[pr] site`) et que tu n'as pas ouvert l'aperçu de cette
version, le suivi dit « Aperçu : Conseillé » et la fiche « Changements visibles : regarde l'aperçu », avec « Voir ». « Valider » et
« Fusionner » restent à côté, en un toucher. L'agent peut déclarer que rien ne se voit (`atboard se-voit non "<raison>"`) : rien n'est alors
conseillé, et la fiche montre sa raison.

Des points bloquants dans une relecture de cette version n'empêchent pas : le bouton dit « Fusionner malgré 2 points bloquants », et
ils restent dans les [points ouverts](#les-points-ouverts).

La fusion écrase la branche en **un** commit sur `main` (`gh pr merge --squash`). Ensuite l'arbre principal du projet
suit `main`, la conversation de la tâche se ferme, et le ménage de la nuit retire son worktree. Pour garder sur `main` les commits de la
branche : `[pr] fusion`.

**Un conflit avec `main`** se voit sur la ligne dès qu'une autre PR le provoque : « Fusionner » n'y est plus, et l'onglet « Points » nomme
les fichiers en cause. S'il n'apparaît qu'au moment de fusionner, rien ne part, et la fiche propose « Faire régler par l'agent » : le
message part alors, et seulement alors.

L'aperçu d'un commit n'existe que si un module de ton projet le fournit ([docs/modules.md](docs/modules.md)) : sans
lui, rien n'en dépend. Celui d'une PR se prépare d'avance, quand son agent a fini et
que la machine est calme, si ce module déclare qu'il ne passe par aucun service payant ou limité : « Voir » dit alors « prête ». Cela s'éteint dans
« Réglages », « Projets ». Pendant qu'il se prépare, la carte « Aperçu » dit l'étape, le temps passé et celui que cela prend d'habitude, et
le reste de la page continue. Si tu n'as rien touché depuis « Voir », il s'ouvre dès qu'il est prêt ; sinon un avis reste en haut de la page,
même si tu l'as quittée entre-temps, avec « Ouvrir ». Une préparation bien plus longue que d'habitude le dit, et propose « Recommencer ».

Si ce module en sert plusieurs, « Voir » dit avant le clic si la version est prête, en construction,
construite ou à construire, et la case « Aperçus » liste les versions ouvertes : la croix en ferme une. Un agent ouvre la même
version que toi :

```bash
atboard apercu tri            # une tâche, une PR (12), une branche ou un commit
atboard apercu 12 --json      # la même chose, pour un programme : etat, adresse, sha
atboard apercu                # les aperçus ouverts
atboard apercu stop tri       # en éteint un ; `stop --tout` : tous
```

**Un agent n'en demande pas sans fin** : dix minutes entre deux aperçus neufs d'une même tâche, dix par jour, réglables dans « Réglages », « Projets ». Une version
qui a échoué ne repart pas pour lui : il lit la fin du journal, corrige, et demande la suivante. Un refus lui dit pourquoi, à quelle heure redemander et quoi
faire en attendant. Toi, tu n'es jamais borné.

Pour les agents, `atboard pr-attendre [N°]` attend la CI (25 minutes au plus), puis la résume avec la dernière
relecture. Il rend 0 si la CI est verte et sans point bloquant, 1 sinon, 2 sans PR prête, 3 si le délai est dépassé ou si GitHub ne l'a pas lancée.

## Mettre à jour ton projet

Dès que `main` a une PR de plus que ce qui est en service, « Mise à jour · 1 PR » paraît au-dessus de la liste des commits et des PR, là où se
lit la version quand on défile. La toucher montre ce qu'elle apporte. Elle est à toi seul, et disparaît quand tout est parti. « En service »
se lit ainsi :

- un module de ton projet dit ses livraisons ([docs/modules.md](docs/modules.md)) : c'est ce qui est en production. La toucher
  [choisit ce qui part](#livrer--choisir-ce-qui-part-en-production) ;
- sinon, ton projet publie des versions, des étiquettes `vX.Y.Z` sur GitHub : c'est la dernière. La toucher
  [publie la suivante](#publier-une-version) ;
- ni l'un ni l'autre : rien ne paraît.

### Publier une version

Il faut que le compte GitHub de la machine ait le droit de pousser dans le dépôt, et qu'une première version existe : celle-là se pose à la
main. Tu choisis ensuite le numéro de la suivante :

| Niveau | Depuis la 0.4.2 | Quand |
| --- | --- | --- |
| Corrective | 0.4.3 | des corrections, rien de neuf à apprendre |
| Classique | 0.5.0 | des nouveautés, rien à refaire |
| Principale | 1.0.0 | un grand changement |

« Publier la 0.5.0 » pose l'étiquette de cette version sur `main`, avec la liste de ce qu'elle emporte pour notes. Rien n'est ajouté à
`main`, et rien n'est mis en production : c'est à ton projet de le faire à partir de là. Une version ne se publie pas tant que les tests
de `main` tournent ou s'ils échouent, ni si `main` a bougé depuis que tu regardes. L'outil demande à GitHub toutes les cinq minutes, et
aussitôt après une fusion faite depuis la page.

### Livrer : choisir ce qui part en production

Si un module de ton projet dit ses livraisons, ou si l'une d'elles a été notée dans Atboard, « Mise à jour », dans « Versions », ouvre la fenêtre
« Livraison ». Quand il n'y a rien à compter, ou qu'une livraison est en route, l'indication le dit à la place : « Livraison · à jour »,
« Livraison · ton accord ». Elle est à toi seul.

1. **Choisis.** Une ligne par PR fusionnée et pas encore en production, une autre pour les commits de `main` sans PR. Tout est coché ;
   ce que tu décoches passe sous « Restera à livrer ». Les PR prêtes mais pas fusionnées sont à part : fusionne-les d'abord.
2. **Règle ce qui coince.** Chaque choix est essayé pour de bon. « #14 ne s'applique pas sans #12 » : inclus #12, ou laisse #14 de côté.
   Seuls les conflits de texte se voient ici ; que l'ensemble marche, ce sont les tests de ton projet qui le disent.
3. **Confirme.** Le récapitulatif redit ce qui part, ce qui reste et les risques élevés. « Préparer la mise à jour » ne met rien en
   production : l'outil pousse le commit exact (la tête de `main`, ou une branche `release/…`), puis une tâche d'agent, ou le module de
   ton projet, prépare le reste et te demande ton accord avant la bascule. Si le module bascule lui-même, le bouton dit « Mettre en
   production ». Un projet à plusieurs composants te laisse choisir lesquels mettre à jour.
4. **Donne ton accord.** Un agent te le demande dans sa conversation. Un module qui livre sans agent te le demande dans cette fenêtre :
   « Mettre en production » montre d'abord ce qui a été vérifié : les contrôles de la livraison, et ceux de chaque PR qui part, avec les
   états dits plus haut. Ce qu'un agent note de sa propre livraison est « Déclaré » ; ce qu'un module du projet note est constaté.
5. **Suis-la.** Chaque livraison a sa carte : en préparation, attend ton accord, en cours, réussie, échouée ou revenue en arrière, composant par
   composant. Une moitié livrée se dit « En partie livrée ». Un échec ou un retour en arrière fait sonner Discord, s'il est réglé.
   La carte avance toute seule. « Journal », s'il y en a un, montre les étapes et ce qu'écrivent les commandes, en direct puis après coup.

Une fois la livraison réussie, sa tâche se range seule ; ses échanges se relisent dans « Tâches finies ». S'il y reste un travail qui serait perdu, ou qui n'est pas sur `main`, elle quitte
quand même « En cours » : sa ligne, dans « Finies », dit « Livrée, notes à poser », ou ce qui la retient, et « Ta décision » propose le geste : « Poser sur main », ou « Voir la tâche ».

Un accord vaut un quart d'heure, et pour ce que tu as vu : si `main` ou la production ont bougé, la fenêtre se met à jour et te le
redemande. Ce qui n'est pas parti reste dans la liste jusqu'à sa livraison.

**Revenir à la version d'avant.** Si le module de ton projet sait le faire, « Revenir en arrière » est à côté de chaque composant en production.
La fenêtre dit d'abord ce qui revient (version, commit, date), ce qui sera retiré, et ce qui va se passer. Rien ne part sans ton accord, qui vaut pour ces deux
versions-là et un quart d'heure. Le retour a ensuite sa propre carte : « Retour en cours », puis « Retour réussi », « Retour échoué », ou « Retour annulé »
quand il n'a pas tenu et que la version en place est restée. À savoir :

- `main` ne change pas : ce qui a été retiré reste dans « Restera à livrer ». Corrige-le, ou annule-le (`git revert`), avant de livrer de nouveau.
- Les données déjà enregistrées ne reviennent pas en arrière, seulement le logiciel.
- La page refuse, et dit pourquoi, quand la version d'avant est inconnue ou n'existe plus.
- Sans bouton, le module ne sait pas le faire : annule le changement sur `main` (`git revert`) et livre-le.

**Le journal** est gardé sur ta machine, pour toi seul. L'outil y masque ce qui ressemble à un secret, mais il ne les reconnaît pas tous : relis avant d'en copier un morceau
ailleurs.

« Contenu inconnu » : la dernière livraison ne dit pas quel commit tourne vraiment, ou ton projet et Atboard ne disent pas la même chose ;
la fenêtre dit alors qui dit quoi. Seul tout `main` peut alors se préparer. De même si
la machine a un git d'avant 2.38, ou si les composants du projet ont divergé.

```bash
atboard livraison                      # ce qui est en production, et ce qui reste à livrer
atboard livraison verifier <commit>    # cette mise à jour préparée vaut-elle encore ?
atboard livraison noter <commit> reussie --composant site --version 1.5.0    # ce qui tourne vraiment, gardé hors du dépôt
atboard livraison journal [<commit>]   # ce qu'ont écrit les commandes de la dernière, ou de celle-ci
atboard livraison liste                # les livraisons notées
```

## Demander une relecture

Une relecture ne part jamais seule : elle se demande. Trois façons :

- sur la page, onglet « Points » : « Relire avec », puis le relecteur. Celui qui est marqué « conseillé » n'est pas du fournisseur qui a écrit
  le code, et il lui reste du quota ; tu peux en prendre un autre ;
- `atboard relire <N° de PR> [--avec codex|<compte>]` ;
- sur GitHub, l'étiquette `relire:<relecteur>` (à créer une fois à la main dans le dépôt).

Une seule relecture tourne à la fois, dans son propre service : les autres attendent leur tour, et le suivi des PR continue pendant ce temps.
Si la machine redémarre, elle reprend au tour suivant ; interrompue deux fois, elle s'arrête et te le dit.

Un relecteur est l'un de tes comptes, quel que soit son connecteur (`codex` : le compte ChatGPT de `~/.codex`). Il relit en lecture seule, dans un
worktree à part, trente minutes au plus. Il écrit **un** commentaire sur la PR, mis à jour à chaque tour, et pose
l'étiquette `relecture:ok` ou `relecture:bloquant`. Ses points sont numérotés (R1, R2…) et classés : bloquant,
important, mineur. Une relecture qui en suit une autre ne lit que ce qui a changé.

Dans l'onglet « Points », « Corriger » envoie les points choisis à l'agent ; « Citer » les joint à ton message. L'agent
marque ce qu'il corrige (`atboard corrige <N°> R1 R2`) ; la page le montre en attendant la relecture suivante.

**Ne faire vérifier que les corrections.** Quand des points sont dits corrigés, « Vérifier les corrections » les fait relire seuls, pas toute la
PR : c'est plus court et prend moins de quota. Dans la liste de ce qui a été vérifié, ils passent de « Déclaré » à « Réussi » ; un point mal
corrigé se rouvre, avec ce qui manque. Le reste de la PR n'est pas relu : la ligne « Relecture » reste « À refaire » si le code a changé.
Depuis un terminal : `atboard relire <N°> --avec <relecteur> --corriges`.

### Les points ouverts

Un point n'empêche ni de poser un commit, ni de fusionner : il reste à traiter. « Points ouverts », sous les tâches en cours, les réunit
tous, ceux des PR ouvertes et ceux des PR déjà fusionnées. « Confier » en prépare la correction : à l'agent de la PR si elle est
ouverte, sinon à une tâche neuve, dont tu relis la consigne avant de la lancer. « Écarter » retire un point auquel il n'y a rien à
faire. Un point que l'agent dit corrigé y reste, en gris, jusqu'à la relecture suivante ou jusqu'à ce que tu l'écartes.

Une relecture consomme le quota du relecteur. Quand ce quota est épuisé, le relecteur est mis en pause jusqu'à sa
remise à zéro. Ton projet ajoute ses propres consignes de relecture par `[relecture] consignes`.

## Organiser la page

Chaque vue est une grille, sur toute la largeur de l'écran : quatre colonnes sur un téléphone, huit sur une tablette, douze sur un
ordinateur. Ce qu'elle montre y prend une case : grande (G), quatre colonnes ; très grande (XL), huit ; XXL, toute la largeur. Sa hauteur suit
ce qu'elle montre.

« Outils », « Organiser la page », puis va dans la vue à ranger :

- toucher G, XL ou XXL change la taille d'une case ; seules celles qui tiennent sur l'écran sont proposées ;
- tirer sa poignée le déplace, à la souris ou au doigt ; au clavier, les flèches, une fois la poignée atteinte ;
- « Par défaut » reprend le rangement d'origine ; « Terminé », ou Échap, rend la page.

Le rangement est gardé dans ce navigateur, un par sorte d'écran : celui de l'ordinateur ne change pas celui du téléphone.

## La consommation

La bande en tête de « Outils » défile de côté. D'origine, elle montre un carré par compte : la part de la semaine déjà prise, ses sessions ouvertes, sa limite
des 5 heures. Le toucher déroule ses limites, ce qu'il a consommé sur 24 heures et sur 7 jours, modèle par modèle,
et ses tâches en cours. Chaque tâche garde ses propres chiffres.

```bash
atboard jetons
```

Trois choses à ne pas confondre :

- les **limites** viennent du programme de chaque compte, qui les connaît ;
- le **coût** est un « équivalent API » : les jetons lus dans les journaux, multipliés par les prix publics de l'API.
  Ce n'est pas une facture, et un abonnement ne se paie pas ainsi. Un modèle dont le prix n'est pas dans la table de
  l'outil montre ses jetons à la place du coût, et « > 12 $ » dit qu'une part de la somme n'a pas de prix ; les comptes ChatGPT, Mistral et Gemini aussi.

- les **jetons neufs** sont ce que le modèle a lu pour la première fois ou écrit. C'est le nombre des cartes et des comptes. Le **cache
  relu** est à part : à chaque action, l'agent relit toute sa conversation. Une tâche de 150 actions sur une conversation de 200 000 jetons
  en relit donc 30 millions, sans que rien de plus ait été lu. Il fait souvent plus de 90 % du total, mais un jeton relu coûte bien moins
  cher qu'un neuf. Pour en relire moins : une conversation par sujet, et `/compact` quand elle s'allonge.

**Dans le temps** : « Outils », « Consommation ». Un graphe par compte, sur 7, 30 ou 90 jours, et trois parts par jour : les
tâches, les relectures et points, et le reste, fait avec ce compte en dehors de l'outil. Toucher un jour en donne le détail ;
« Chiffres » les donne tous. L'outil garde ces jours quatre cents jours ; avant la première mise en service, il n'a que ce
que les journaux des programmes portent encore.

Le carré de la machine dit « Calme », « Chargée » ou « Saturée ». À côté, « Charge » trace son processeur et sa mémoire sur 24 heures. L'un et
l'autre déroulent le graphique en grand et ce qui tourne. La courbe se remplit à partir de la mise en service, un point toutes les cinq minutes.

La dernière case, « + », ajoute une visualisation, en change l'ordre ou en retire une. Pour chaque compte : ses sessions, ses limites en jauges,
sa consommation des quatorze derniers jours. Pour la machine : son état du moment, sa charge. Ce choix est gardé dans ce navigateur.

### Les seuils de dépense

Une tâche peut coûter cher avec ses sous-agents sans que tu le voies. « Outils », « Consommation » porte deux seuils, les mêmes
pour chaque tâche, en dollars d'équivalent API. À côté, ce qu'ont coûté tes tâches récentes aide à les choisir.

- L'**alerte** (50 $ au départ) te prévient une fois : la carte, la fiche, et Discord s'il est réglé. L'agent continue.
- L'**arrêt** (éteint au départ) coupe l'agent et ses sous-agents. Sa conversation reste ouverte et ses fichiers ne bougent pas. La
  carte dit « Arrêté : seuil atteint », avec le montant, et la tâche compte parmi ce qui t'attend.

Pour la suite, « Continuer » accorde une tranche de plus, égale au seuil d'arrêt : arrêtée à 104 $ pour un seuil de 100 $, elle
s'arrêtera de nouveau vers 204 $. Lui écrire vaut accord aussi, et la page le dit au-dessus de la saisie. Ni l'outil ni un autre
agent ne la relancent. Relever l'arrêt ou l'éteindre lève ceux qui sont en cours, sans relancer les agents.

Un champ vide est éteint. La page dit d'où vient chaque valeur (réglée ici, fichier de réglages, défaut) et y revient d'un geste. Le
relevé passe toutes les deux minutes : un arrêt peut venir un peu après le seuil. S'il n'a pas pris, la carte le dit et il se retente
au relevé suivant. Un agent qui attend une autorisation ou une réponse ne dépense rien : on n'y touche pas, il s'arrête ensuite.
Les seuils ne s'appliquent pas à un modèle sans prix connu, et une session ouverte depuis l'app Claude n'est jamais arrêtée.

## Voir ce que touche une PR

Sur la carte d'une PR, et dans les fenêtres « Valider » et « Fusionner », une ligne dit « Touche 3 composants, dont 1 par dépendance ». Touche-la :

- **« Changés par cette PR »** : les composants dont elle modifie un fichier, et lesquels.
- **« Touchés par dépendance »** : ceux qui s'en servent sans être modifiés. Chacun montre le chemin, du fichier changé jusqu'à lui.
- **« Tests »** : ceux qui passent par ce qui change, les plus proches d'abord, et les composants qu'aucun test n'atteint par un import.
- **« À vérifier à la main »**, si ton projet en demande : un essai sur un vrai téléphone, une mesure. Coche ce que tu as fait sur cette version ; un nouveau commit les remet à
  faire. Ce qui reste se lit sur la carte et dans la liste des contrôles, sans rien bloquer.
- **« À savoir »** : les langages qui n'ont pas été lus, et ce qui manque donc à ce tableau.

Toucher un fichier l'ouvre dans l'explorateur, à la version de la PR, et « Retour » ramène d'où tu viens. « Supposé »
veut dire qu'aucun import lu ne le montre en entier. « Touché » ne veut pas dire « cassé » : cela dit où regarder.

Il n'y a rien à régler. Toi seul le vois.

## Explorer le projet

« Projet », « Fichiers » ouvre ceux de ton projet, sans éditeur. En haut, choisis la branche principale ou celle
d'une tâche : la page réunit alors ce qu'elle change et le marque dans les dossiers. La recherche regarde les noms.

- **« Texte »** montre le fichier, en lecture seule. S'il est binaire ou très gros, la page le dit sans l'ouvrir. S'il a l'air de porter un secret, elle
  demande avant : « Afficher quand même », à chaque fois.
- **« Changé »** : ce que la branche y change, ligne à ligne.
- **« Liens »** : qui l'utilise, ce qu'il utilise et les notes de la mémoire qui le citent, avec un petit dessin. Touche un voisin pour y aller.
- **« Commits »** : les derniers qui l'ont touché.
- **« Ajouter à la conversation »** écrit son nom à la suite de ce que tu prépares, dans la conversation de cette tâche ou celle que tu choisis ;
  une discussion aussi. **« Créer une tâche »** ouvre une nouvelle tâche qui commence par ce nom, dans le chantier que tu venais de choisir, sinon dans
  celui de la tâche dont tu regardes la branche. Rien ne part tant que tu n'envoies pas.

**« Composants »** dessine les plus reliés du projet : en haut, ce qui utilise ; en bas, ce qui est utilisé. Touche un composant pour voir ses voisins,
puis un voisin dans la liste pour voir par quels fichiers ils se tiennent.

Il n'y a rien à régler. Toi seul le vois.

## Tenir la mémoire du projet

« Projet », « Notes » ouvre les notes Markdown de ton projet, telles qu'elles sont sur la branche principale. Elles s'y lisent, et s'y
changent avec ton accord : la page montre toujours la différence, et rien ne part avant que tu confirmes.

- **« Notes »** les range par dossier. La recherche regarde les titres, les descriptions et les contenus, sans tenir compte des accents ;
  « Actives », « Terminées » et « Caduques » suivent la ligne `status` de l'en-tête. Une note sans en-tête se lit aussi.
- **Une note ouverte** mène à celles qu'elle cite, dit lesquelles la citent, et donne ses derniers commits. « Retour » ramène d'où tu viens.
- **« À vérifier »** réunit ce qui a peut-être vieilli : un chemin qui n'existe plus, un lien vers une note absente, une PR dite ouverte
  alors qu'elle est fusionnée. C'est à toi de juger. Quand la correction est certaine, « Voir la correction » la montre toute prête.
- **« Modifier »**, au bas d'une note : écris, « Voir la différence », puis « Poser sur main ». C'est un commit ordinaire, de cette note seule.
  Si la branche a bougé entre-temps, rien ne part et la page compare de nouveau. Un texte commencé reste dans ce navigateur.
- **« Propositions »** montre ce que la branche de chaque tâche ajoute, change ou retire. Touche une note, puis « Accepter » la pose tout de suite, elle
  seule ; « Refuser » l'écarte. Un refus ne change pas la branche : dis-le à l'agent, sinon la note arrivera avec le reste. Plus bas, les
  décisions des tâches finies : coche celles qui doivent durer, la page prépare la note.
- **« Épingler pour les agents »** : les prochains agents reçoivent cette note en commençant une tâche ou en prenant la suite d'un autre.
  « Ce que reçoivent les agents » montre ce texte mot pour mot ; il est borné à 8 000 caractères.
- **« Origine »** dit de quelle tâche et de quelle PR vient chaque passage. Dans l'autre sens, une tâche finie liste les notes
  qu'elle a changées : au bas de « Détails » tant qu'elle est sous « Finies », puis dans son onglet « Contexte ».

Si ton projet passe toujours par une PR (`[pr] toujours`), la page montre tout cela sans rien poser : une note s'y change par une tâche.

Les dossiers qui portent un nom habituel (`docs`, `memory`, `notes`, `wiki`, `adr`…) sont pris d'eux-mêmes. Pour en choisir d'autres :
« Réglages », « Projets », « Mémoire », en bas.

## Voir où part le temps, et mesurer

Le Lab est facultatif : « Réglages », « Projets » l'allume, ou `[lab] actif = true` dans les réglages de l'installation, puis le service de
la page redémarre. « Lab » paraît alors dans « Outils », pour le propriétaire.

**« Enregistrer un profil »** est en tête : chaque fonction de ton app, qui l'appelle, quand, sur quel fil.

- **Choisis la version** : main, ou celle d'une tâche en cours. Son aperçu se prépare s'il manque.
- **Avec un ordinateur jumelé** : l'app s'ouvre dans Chrome sur cette machine. « Commencer », sers-t'en dans cette fenêtre, « Arrêter ».
- **Sans** : la fenêtre dit les trois gestes à faire dans les outils de Chrome, puis prend le fichier.
- **Un iPhone ne peut pas en enregistrer.** La mesure rapide, elle, y marche.

Touche un profil de la liste : Firefox Profiler s'ouvre, servi d'ici. Chacun dit sa version, sa machine, son navigateur et sa durée. « Garder » l'empêche de s'effacer, et
« Comparer » en ouvre deux ensemble. Le guide : [docs/profileur.md](docs/profileur.md).

**« Mesure rapide »**, repliée dessous, dit si une version est plus lente que main :

1. Choisis quoi mesurer (l'app, ou un programme déclaré dans les réglages) et comment : au repos, pendant que tu t'en sers, au chargement.
2. « Mesurer ». Pour l'app, ouvre-la sur l'appareil à mesurer et touche « Commencer » dans son bandeau ; « Arrêter » coupe à tout moment.
3. Le relevé s'ouvre seul : ce qui va, ce qui est à surveiller, ce qui pèse le plus, puis l'écart avec la référence, ou avec le relevé
   d'avant. Toucher une mesure montre son évolution.

Pour garder le dernier relevé sous les yeux : le « + » de la bande du haut, « Dernier relevé ».

« Mieux » et « moins bien » ne se disent que si l'écart dépasse le bruit de la mesure. Une mesure que ton navigateur ne donne pas est
« absente », avec la raison.

Un agent peut demander à mesurer sa version avant de te la rendre. Sa demande se voit en tête de page et dans la fenêtre du Lab :

1. Sur l'appareil à mesurer, « Ouvrir » mène à la bonne version (main, ou celle de la tâche), comme « Voir ». « Commencer » lance la suite, trois
   minutes au plus : pose l'appareil et n'y touche plus. « La suivante » mène à la demande d'après.
2. « Cet appareil est prêt à mesurer », dans la même fenêtre, évite ces touchers pendant une heure : les demandes s'enchaînent, d'une version à
   l'autre, tant que l'app reste à l'écran. « Arrêter », dans le bandeau ou dans la fenêtre, y met fin.
3. L'agent lit le verdict, et te le rapporte. « Retirer » efface une demande dont tu ne veux pas.

Un agent s'en sert par `atboard lab`. Le guide, avec ce qu'il faut ajouter à ton app : [docs/lab.md](docs/lab.md).

## Laisser un agent se servir de l'app

Le Lab allumé, la fiche d'une tâche a « Tester », dans « Détails », et l'accueil « Tester main dans un onglet ». Un agent qui a fini te demande d'y toucher.

1. Touche « Tester » : un onglet s'ouvre, la version s'y prépare, puis l'app paraît avec un bandeau.
2. Laisse l'onglet à l'écran. L'agent y joue ses gestes avec ta session, et mesure. Cela vaut une demi-heure, pour cette tâche et cette version.
3. « Arrêter », dans le bandeau ou sur la fiche, ou fermer l'onglet, y met fin.

Le guide, avec ce que l'image ne montre pas : [docs/tester.md](docs/tester.md).

## Jumeler une machine

Facultatif. « Réglages », « Machines », « Allumer le jumelage » relie ton Mac, ton PC ou un autre Linux à Atboard. Tu vois son
état ; si tu l'accordes, un agent peut y ouvrir l'app dans un vrai navigateur.

1. « Jumeler » : choisis pour combien de temps, copie la ligne de ta machine, colle-la dans son terminal.
2. Elle montre ce qu'elle va dire d'elle et demande ton accord, puis un second pour le navigateur des agents.
3. La page et la machine affichent le même nombre : « Confirmer ».
4. Pour le navigateur : « Accorder ». Si l'app demande une connexion, fais-la toi-même là-bas, une fois (`compagnon.py connexion`).

La page montre la tâche et la dernière image. « Arrêter le navigateur » le ferme. « Révoquer l’accès » retire aux agents la permission de se servir du navigateur.
« Retirer » déconnecte la machine. Depuis une page à l’essai, un lien ouvre les réglages des machines sur la page installée. Sur la machine, Ctrl+C arrête. Les
guides : [docs/jumelage.md](docs/jumelage.md), [docs/navigateur.md](docs/navigateur.md).

## Les projets de la page

Chaque projet qui a son domaine a sa page, à son adresse, et son mot de passe. Une page ne propose ni ne liste les projets qui
ont la leur : garde leurs adresses dans tes favoris.

Un projet sans domaine peut se montrer dans la page d'un autre. « Réglages », « Projets » liste ceux de cette page, et les ouvre. Qui a une
session sur cette page les ouvre tous. En ajouter un demande son dépôt GitHub (`compte/depot`, ou son
adresse). L'outil le clone à côté de celui de ce projet, ou prend le clone qui y est déjà, retient sa branche principale telle que GitHub
la nomme, écrit ses réglages avec tes comptes, et pose ses services ; la page se recharge alors, et ce volet le propose. Il
naît sans session depuis l'app Claude (`capacite = 0`) : c'est un réglage de son fichier, comme sa CI (`[pr] ci_requise`).

Avec un compte Claude, Claude Code demande une fois de faire confiance à un dossier : ouvre `claude` dans le dépôt du nouveau projet
avant sa première tâche.

Au bas du volet, ce qui s'ajuste pour le projet ouvert : essayer et valider une PR avant sa CI, allumer le Lab, et combien de temps un
appareil reste prêt à mesurer.

« Retirer » arrête ses services et le sort de la page. Son dépôt, ses worktrees et son historique restent, et ses réglages sont
mis de côté dans `/etc/atboard/retires/` : ajouté de nouveau, le même dépôt retrouve son historique ; un autre n'en hérite jamais. La page ne retire que ce qu'elle a ajouté et montre encore : un projet que tu as réglé à la main, ou qui a maintenant son adresse, se
retire à la main.

```bash
atboard projet ajouter exemple/mon-projet --nom "Mon projet"
atboard projet retirer mon-projet
```

### Donner son adresse à un projet

Un projet montré dans la page d'un autre peut avoir la sienne dès qu'il a un domaine. Il garde son préfixe, donc ses tâches, ses
conversations et son historique ; ses agents continuent. Dans cet ordre, avec `example.com` pour domaine et `second` pour préfixe :

1. **Les versions.** Mets les deux installations à jour.
2. **Le DNS.** `dev.example.com` mène à la machine, par une adresse que tes appareils peuvent joindre.
3. **Le certificat** de `dev.example.com`. L'outil le cherche dans `/etc/letsencrypt/live/dev.example.com/` ; un autre se nomme par
   `[page] certificat` et `cle`.
4. **Les réglages**, dans `/etc/atboard/second.toml`. Retire `chez`, ajoute le domaine :

   ```toml
   [projet]
   domaine = "example.com"

   [page]
   # chez = "/etc/atboard/mon-projet.toml"
   ```

   Tant que `chez` était là, `[acces]` et le reste de `[page]` n'étaient pas lus dans ce fichier : ils le sont maintenant. Reprends de
   l'autre fichier ce qui vaut aussi pour celui-ci (`[page] reseaux` et `machine`, `[acces]` si la session est celle de ton projet). Dès
   que ce fichier est écrit, l'autre page ne montre plus ce projet : enchaîne avec la suite.
5. **Le mot de passe** de ce projet, une fois `chez` retiré (avant, la commande changerait celui de l'autre page) :

   ```bash
   atboard-second acces
   ```

6. **L'installation**, depuis le clone d'Atboard. D'abord à blanc, elle dit ce qui manque et ne change rien :

   ```bash
   ./install.sh --config /etc/atboard/second.toml --nginx --a-blanc
   sudo ./install.sh --config /etc/atboard/second.toml --nginx
   ```

   Les deux configurations de nginx vivent côte à côte, sur les mêmes ports. Si tu tiens nginx à la main, lance-la sans `--nginx` et
   ajoute toi-même le nouvel hôte ; un modèle à recopier s'écrit dans un dossier de ton choix, sans rien toucher d'autre :

   ```bash
   ATBOARD_CONFIG=/etc/atboard/second.toml python3 installation/rendre.py --sortie /tmp/modele --nginx
   ```

7. **Ouvre** `https://dev.example.com`, connecte-toi, et garde cette adresse dans tes favoris.

Les comptes ajoutés ou réglés dans l'autre page sont recopiés pour ce projet ; ensuite, chacun règle les siens. L'ancien lien
(`?projet=second`) ne mène plus à rien : l'autre page ne dit pas où est parti le projet.

**Ce qui ne suit pas**, parce que le navigateur le garde par adresse : la session, le rangement de la grille, un message en cours
d'écriture que le service n'avait pas encore gardé, le compte choisi pour la prochaine tâche, ce qui était déjà vu. Les brouillons
gardés par le service suivent.

**Revenir en arrière** : remets `chez`, relance l'installation sans `--nginx`, et retire de nginx l'hôte `dev.example.com` (`/etc/nginx/conf.d/second.conf`).

## La version de l'outil

« Réglages », « Version » dit celle d'Atboard qui tourne et l'état de chaque service, et liste toutes les versions publiées, la plus récente
en tête : touche une ligne pour lire ses nouveautés. « En service » marque la tienne, « Nouvelle » celles qui sont plus récentes. Un point
sur « Outils », puis sur « Réglages », annonce qu'il y en a une. L'outil demande à GitHub une fois par heure, et à chaque fois que tu ouvres ce volet.

**S'y mettre.** « Mettre à jour », sous la plus récente, la télécharge et l'installe avec tes réglages. La page se tait un instant, puis se
recharge d'elle-même ; ouverte sur un autre appareil, elle propose « Recharger la page ». Les agents continuent leur travail. Si la
nouvelle version ne démarre pas, l'ancienne reprend et le volet dit pourquoi. Chaque projet de la page a sa propre
installation : chacun se met à jour depuis son volet.

**Sans y penser.** `automatique = true` dans `[outil]` des réglages, puis une installation : chaque version publiée s'installe seule, en une
minute environ, et le volet le dit. C'est éteint par défaut, car le code d'une version s'exécute alors sur ta machine sans que tu l'aies
choisi ([docs/reglages.md](docs/reglages.md#outil)). Un projet ajouté ensuite depuis la page a le même réglage.

**Quand le dépôt de ton projet fixe la version** (`[outil] chemins`), rien ne se télécharge d'ici : c'est une PR de ce dépôt qui la change.
Dis à l'outil dans quel fichier elle est (`[outil] fichier_version`, [docs/reglages.md](docs/reglages.md#outil)) et « Mettre à jour »
prépare cette PR : le commit exact de la version publiée, et rien d'autre, avec les nouveautés de toutes les versions franchies. Le volet
dit la suite :

| Ce qu'il dit | Ce que tu fais |
| --- | --- |
| PR en préparation, tests en cours | rien : la CI de ton projet la teste |
| prête à fusionner | « Fusionner », puis « Fusionner et installer », comme toute PR qui change l'installation |
| fusionnée, pas encore installée | « Installer » |
| en échec, et pourquoi | « Confier à un agent » : il corrige dans cette même PR ; ou corrige-la toi-même |

Une seule PR à la fois. Si une version plus récente sort, « Passer la PR à la … » reprend la même. Celle que tu as ouverte à la main est
montrée, jamais modifiée. Sans ce réglage, le volet dit seulement que la version se change dans le dépôt du projet.

## Le ménage

Une tâche dont tout est dans `main` part d'elle-même en quelques minutes ([La suivre](#la-suivre)). Le reste attend la nuit : à 4 h 30, l'outil retire les
worktrees dont la PR est fusionnée ou fermée, et ceux qui n'ont rien à livrer (aucun
commit, ou un commit déjà posé sur `main`) deux jours après le dernier message. Il garde toujours une tâche dont la session tourne, et tout
worktree qui a un fichier modifié ou un commit jamais poussé. L'heure et les jours se règlent : `[horaires] menage`, `[taches] menage`.

```bash
atboard menage          # à blanc : dit ce qui serait retiré, et pourquoi le reste est gardé
atboard menage --oui    # le fait
atboard deps            # dans un worktree : refait sa préparation, après un changement de dépendances
```

**Ce qui reste d'une tâche.** Son worktree parti, sa fiche et ses échanges restent sur la machine, tous agents confondus : « Tâches finies »,
au bas de « Travaux », ou « Échanges » sur le commit de sa PR dans l'historique. Ce sont les paroles seules, jamais ce qu'un outil a rendu ;
les images et les fichiers joints d'une tâche sans PR y restent aussi (500 Mo en tout), ceux d'une PR partent avec elle. Tout est dans `atboard-etat/contextes/<tâche>/`, sous le dossier d'état
(`/var/lib/atboard-taches/`), lisible du seul compte qui fait tourner Atboard. Une tâche garde 2 Mo d'échanges au plus, sa première demande
et les plus récents ; toutes ensemble, 200 Mo : au-delà, ceux des plus vieilles tâches finies s'effacent, jamais leur fiche. Pour en oublier
une, efface son dossier. Les tâches retirées avant cette version n'y sont pas.

## Ce que la machine porte à la fois

Plusieurs agents sur une machine se partagent sa mémoire et son processeur. Atboard ne sait pas ce que la tienne supporte : c'est toi
qui le règles, dans `[charge]` de ton fichier de réglages (chaque clé est dans [docs/reglages.md](docs/reglages.md)). Sans rien
régler, le nombre de sessions n'a pas de limite, les traitements lourds de tous les projets de la machine passent un par un, et rien ne
plafonne la mémoire des agents.

```toml
[charge]
sessions = 4        # quatre tâches gardent leur session ouverte ; une de plus prend la place de la plus silencieuse
lourds = 2          # deux builds ou suites de tests à la fois, les autres attendent leur tour
memoire = "75%"     # tous les agents ensemble ; le reste est à la page, à nginx et au système
```

Relance `install.sh` après un changement : il pose le plafond de mémoire et redémarre la page. Les agents continuent. `atboard
verifier` montre ces réglages en face de ce qu'a la machine. Pour choisir : regarde le carré de la machine et sa charge sur
24 heures, dans la bande du haut de la page, un jour de travail. « Saturée », ou souvent « Chargée » : baisse. Toujours « Calme » alors que tes agents attendent : monte.

- **Une session de trop** met en veille celle qui se tait depuis le plus longtemps ; un message la rouvre. Si toutes travaillent, la
  nouvelle tâche ne part pas : la page dit pourquoi, et son texte est gardé.
- **Un traitement lourd** (un build, des tests, un contrôle de types) attend son tour si on le lance derrière `atboard lourd` :

  ```bash
  atboard lourd npm test
  atboard lourd --quoi "tests : api" pytest -q     # ce que la page en dit, à la place de « Tests »
  ```

  La commande garde sa sortie, son code et son dossier. L'outil n'y met rien de lui-même : dis à tes agents de passer par là, dans les
  règles de ton dépôt (`AGENTS.md`, `CLAUDE.md`…). La page montre qui passe, qui attend et ce qui vient de finir, et signale « hors
  verrou » un build, des tests, un contrôle de types ou un lint qui tournent à côté. Un outil qu'elle ne connaît pas se déclare dans
  `[machine] programmes`.
- **Plusieurs à la fois, si la mémoire les porte.** Le premier passe toujours. Un autre ne le rejoint que s'il reste assez de mémoire (1500 Mo, réglable
  dans « Réglages », « Projets ») ; sinon il attend, et dit ce qui manque. Une commande gourmande l'annonce : `atboard lourd --memoire 2G npm run build`.
- **Une commande courte n'attend pas derrière une longue** : elle a sa file et une place en plus. Atboard la reconnaît à sa durée habituelle (moins de deux
  minutes, dès la quatrième fois) ; `--court` le dit dès la première : `atboard lourd --court npx tsc --noEmit`.

### Faire passer un script sans `atboard lourd`

C'est un **protocole** ouvert, qu'un script peut suivre seul. Il fait quatre choses, dans l'ordre :

```bash
#!/usr/bin/env bash
VERROU=/run/lock/atboard-heavy.lock
DETENTEUR=/run/lock/atboard-heavy.holder
JOURNAL=/var/lib/atboard-taches/traitements.jsonl
LIBELLE="tests : app"

exec 9>>"$VERROU"                                   # 1. attendre son tour
flock 9
printf '%s\t%s\t%s\n' "$$" "$(date -u +%H:%M:%S)" "$LIBELLE" > "$DETENTEUR.$$"
mv "$DETENTEUR.$$" "$DETENTEUR"                     # 2. s'annoncer, d'un seul geste
DEBUT=$(stat -c %Y "$DETENTEUR")

npm test; CODE=$?                                   # 3. travailler, le verrou gardé

printf '{"pid": %s, "debut": %s, "fin": %s, "quoi": "%s", "dossier": "%s", "code": %s}\n' \
  "$$" "$DEBUT" "$(date +%s)" "$LIBELLE" "$PWD" "$CODE" >> "$JOURNAL"   # 4. noter sa fin
exit "$CODE"
```

- Le verrou est un `flock` exclusif et **bloquant** : c'est le noyau qui dit qui attend. C'est le même pour tous les projets de la
  machine, quel que soit leur préfixe (`[chemins] verrou`) ; le journal, lui, est à chacun.
- L'annonce est une ligne, `pid<TAB>heure UTC<TAB>libellé`, écrite à côté puis renommée. Le fichier ne s'efface jamais.
- Le **libellé** s'affiche sur la page, coupé à 40 caractères, et se lit **sans session** : jamais un secret, jamais
  les mots d'une consigne. Garde le même d'une fois à l'autre : la page apprend ainsi sa durée habituelle. La forme
  « genre : précision » est reconnue pour les genres `build`, `tests`, `types`, `lint` et `dependances`.
- Le `code` est un code de sortie : 0 réussi, 137 tué par son plafond de mémoire, 75 rien lancé faute de mémoire,
  128 et plus coupé ; pour des tests, 5 veut dire qu'aucun n'a tourné. Sans cette dernière ligne, l'outil note le
  traitement lui-même, sans son résultat.

Ce script attend toujours la première place, même quand `[charge] lourds` en donne plusieurs, et ne regarde pas la mémoire ; `atboard lourd` prend la
première libre, si la mémoire suffit.
Le protocole entier est écrit en tête d'`atboard/machine/lourdes.py`.

## Quand quelque chose ne marche pas

Commence par l'état d'ensemble. La première commande essaie tout, de la mémoire à l'adresse de la page, et dit ce qui manque :

```bash
atboard verifier
atboard taches
systemctl status atboard-versions.service atboard-traitements.service 'atboard-rc@*'
systemctl list-timers 'atboard-*'
journalctl -u atboard-versions.service -n 50
```

| Ce que tu vois | Où regarder |
| --- | --- |
| « Session introuvable » | ton appareil n'est pas dans les réseaux de `[page] reseaux` |
| « Session expirée » | reconnecte-toi ; mot de passe oublié : `atboard acces` en choisit un autre |
| « Accès réservé au propriétaire » | accès délégué : ton compte n'a pas le droit d'ouvrir la page (`[acces] role`) |
| « API injoignable », « Service indisponible » | la session ne se vérifie pas : voir `[acces] routes` |
| « Page indisponible » | le service de la page ne répond pas : `systemctl status atboard-versions.service` |
| « GitHub injoignable : PR, CI et relectures inconnues » | « Outils », « Réglages » : GitHub y est-il connecté ? |
| une tâche ne part pas | la raison est dite sur la page et dans le terminal |
| « Workspace trust not yet accepted » | ouvre `claude` une fois dans l'arbre principal, avec ce compte, et accepte de faire confiance au dossier |
| « Vibe n'est pas sur la machine » (ou un autre) | installe ce programme, suis le lien ; la page le voit au chargement suivant |
| « GitHub ne dit pas quelles versions sont publiées » | GitHub muet, ou un outil posé par un autre installateur, qui n'a pas noté son commit (`[outil] depot`, dans [docs/reglages.md](docs/reglages.md)) |
| « Mise à jour ratée » | la raison est dite dans le volet ; le détail : `journalctl -u 'atboard-mise-a-jour-*'` |
| « Your login expires in … » | renouvelle la connexion de ce compte : « Outils », « Réglages », ou `claude` puis `/login` avec ce compte |
| la préparation d'un worktree échoue | `/var/lib/atboard-taches/logs/<nom>.preparation.log`, puis `atboard deps` |
| l'app Claude ne voit plus la machine | « Réglages », « Comptes », « Sessions depuis l'app Claude » : allumé pour ce compte ? Puis `journalctl -u atboard-rc@<compte>.service` |
| un minuteur ne fait rien | `journalctl -u atboard-suivi-pr.service` (ou `sync-main`, `jetons`, `menage`) |
| tout semble décalé après une mise à jour de Claude Code | voir ci-dessous |

Pour voir le terminal d'une tâche tel que Claude Code le dessine :

```bash
tmux -S /run/atboard-taches/tmux.sock attach -t <tâche>      # Ctrl-b puis d pour en sortir
tmux -S /run/atboard-rc/<compte>.sock capture-pane -p        # l'écran du serveur d'un compte
```

Attention : dans le premier, ce que tu tapes va à l'agent.

**Après une mise à jour de Claude Code.** Atboard lit l'écran et les journaux de Claude Code : une nouvelle version
peut changer ce qu'il y trouve. `atboard verifier` compare les versions de la machine à celles avec lesquelles l'outil a été essayé
(`installation/COMPATIBILITE`) et prévient, sans rien changer.
Si la page se met à mal lire les conversations ou si les messages ne partent plus, c'est la première piste.
