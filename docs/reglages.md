# Les réglages d'une installation

Une installation d'Atboard, c'est **un projet sur une machine**, décrit par **un fichier de réglages** au format TOML.
Le modèle est `installation/reglages.exemple.toml` : il contient tous les réglages, chacun à sa valeur par défaut.
Ce document les reprend un par un, section par section.

## Le fichier

- Il se range dans `/etc/atboard/<nom>.toml`, un fichier par projet. La commande `atboard` le cherche là : s'il n'y en
  a qu'un, c'est lui ; s'il y en a plusieurs, c'est le sien (une version installée appartient à une
  installation) ; et pour un code lancé depuis un dépôt, celui dont le dépôt ou les worktrees contiennent le dossier
  courant. Si rien ne tranche, la commande s'arrête et le dit. `ATBOARD_CONFIG=/etc/atboard/<nom>.toml` devant une
  commande choisit sans chercher.
- **Seul le début est à remplir** : `[projet]`, et un compte. Tout le reste a une valeur par défaut.
- Une valeur du mauvais type est ignorée : le réglage garde sa valeur par défaut. Un fichier qui n'est pas du TOML
  arrête l'outil (« réglages illisibles »).
- **Aucun identifiant de connexion ne s'écrit dans ce fichier.**
- Il dit quel code l'outil exécute (`[modules]`, `[worktree] preparer`) : seul root doit pouvoir le modifier.

Pour vérifier un fichier sans rien changer à la machine :

```bash
./install.sh --config /etc/atboard/mon-projet.toml --a-blanc
```

Cette commande dit les réglages qu'elle ne connaît pas (une faute de frappe), ceux qu'elle ignore (un mauvais type),
ce qui manque à la machine, et tout ce qu'une vraie installation ferait.

Un réglage modifié est lu au démarrage de chaque programme. Une commande le voit tout de suite ; pour les services, les
unités et nginx, relance l'installation en root, qui est aussi la mise à jour : `./install.sh --config … [--nginx]`.
Quelques-uns s'ajustent aussi dans la page, tout de suite et sans rien relancer : « [Ce qui s'ajuste dans la page](#ce-qui-sajuste-dans-la-page) ».

## Le minimum

```toml
[projet]
nom = "Mon projet"
depot = "/srv/mon-projet"
domaine = "example.org"

[comptes.principal]
```

## Hors section

- `prefixe` (défaut `"atboard"`) : le nom que portent les unités de systemd (`atboard-versions.service`…), les
  dossiers d'état et les verrous de cette installation. Une minuscule, puis des minuscules, des chiffres ou des tirets
  (31 caractères au plus). Un second projet sur la même machine a son fichier, un **autre** préfixe, et sa propre
  commande (`[outils] commande`) : les deux installations ne partagent alors rien, et l'installation le vérifie. S'il a
  son domaine, il a son adresse (`[projet] domaine`), et aucune des deux pages ne propose l'autre ; sinon, il se montre
  dans la page du premier (`[page] chez`).

## `[projet]`

- `nom` (défaut `"Projet"`) : le nom que la page affiche (« DEV.<nom> » en tête, « Atboard · <nom> » dans l'onglet).
- `depot` (défaut `"/srv/projet"`) : l'arbre principal du dépôt git du projet, sur `main`. Atboard le ramène sur
  `origin/main` toutes les deux minutes.
- `domaine` (défaut vide) : la page est **toujours** à `https://dev.<domaine>`. Le DNS de ce nom et son certificat
  sont à ta charge. Sans domaine, la page n'a que `localhost` pour adresse.
- `worktrees` (défaut : `depot` suivi de `-worktrees`) : où naissent les worktrees des tâches, un dossier par tâche.
- `github` (défaut vide) : « compte/depot » sur GitHub. Vide : `gh` le lit dans l'adresse d'`origin`, et
  l'installation dit ce qu'elle y trouve.

## `[comptes.<nom>]`

Un compte, c'est un abonnement chez l'un des quatre connecteurs et le dossier où le programme de son éditeur range ce qui
est à lui. Autant de comptes que tu veux par connecteur. Le premier écrit est le compte par défaut, celui des tâches lancées sans
en choisir un ; le point quotidien va au premier compte Claude. Si aucune table n'est à Claude, l'outil en ajoute un de
lui-même, au dossier que Claude Code prend seul, sous un nom qui n'est à personne. Le nom de la table est une minuscule suivie de minuscules ou de chiffres (21 caractères au plus), et jamais `codex` ni `github`. Sans
aucune table, l'installation a un seul compte, `principal`.

| `connecteur` | Le programme | Son dossier | Se connecter sur la machine |
| --- | --- | --- | --- |
| `"claude"` | Claude Code (`claude`) | `CLAUDE_CONFIG_DIR`, `~/.claude` | `claude`, puis `/login` |
| `"chatgpt"` | Codex (`codex`) | `CODEX_HOME`, `~/.codex` | `codex login` |
| `"mistral"` | Vibe (`vibe`) | `VIBE_HOME`, `~/.vibe` | `vibe --setup` |
| `"gemini"` | Antigravity (`agy`) | `HOME`, `~/.gemini` | `agy login` |

Un compte s'ajoute aussi dans la page (« Réglages », « Comptes ») : il n'est alors pas dans ce fichier, mais dans
`comptes.json`, dans l'état de l'installation qui a la page, et vaut pour tous ses projets. Retiré, son nom de table n'est plus
donné à un autre : ses conversations sont rangées dessous. On se connecte **soi-même** à
chaque compte, une fois : depuis la page, ou sur la machine (pour un autre compte que le premier, le dossier devant :
`CLAUDE_CONFIG_DIR=<son dossier> claude`).

- `connecteur` (défaut `"claude"`) : l'un des quatre du tableau.
- `sigle` (défaut : tiré du nom) : trois lettres ou chiffres au plus, ce que la page montre partout où la place manque.
  Deux comptes n'ont jamais le même. Celui choisi dans la page passe devant celui-ci.
- `dossier` : le dossier du programme pour ce compte. Défaut : le dossier du programme pour le premier compte de ce
  connecteur, le même suivi de `-<nom>` pour les autres (`<domicile>/.claude-<nom>`), quels que soient les dossiers écrits
  ailleurs.
- `autonomie` (défaut `"prudente"`) : hors de Claude, ce que l'agent fait sans demander. Ces programmes n'ont personne à qui
  poser une question pendant qu'ils travaillent ici. `"prudente"` : leur mode qui juge chaque action et refuse ce qui est
  risqué. `"totale"` : sans aucune garde, pour une machine qui n'a rien d'autre à protéger.
- `capacite` (défaut `2`) : Claude seulement ; combien de sessions ce compte ouvre à la fois depuis l'app Claude, de 1 à 32.
  `0` : aucune. Ce compte n'a alors pas de serveur Remote Control pour ce projet ; ses tâches se lancent de la page ou
  par la commande. Deux projets sur une petite machine : un seul garde ses serveurs, et leurs sessions ne s'ajoutent pas.
- `modeles` (défaut `["opus", "sonnet", "haiku"]` pour Claude, vide ailleurs) : les modèles que ce compte accepte, le
  premier d'abord. Ceux de Claude sont des alias : chacun suit la dernière version de sa famille. Vide : Codex dit les
  siens ; Vibe et Antigravity prennent le leur, et la page n'en propose pas.
- `nom` (défaut : le nom de la table, avec une majuscule) : le nom affiché.
- `abonnement` (défaut : le nom du connecteur) : ce que la page en dit (« Claude Max », « Claude Pro »…). C'est un libellé :
  l'outil ne vérifie pas l'abonnement.
- `defaut` (défaut `{ modele = <le premier de modeles>, effort = "high" }` pour Claude ; ailleurs, ce que le programme prend
  de lui-même) : ce qu'une tâche prend sans choix, lancée de la page ou par la commande. Les efforts de réflexion : `low`,
  `medium`, `high`, `xhigh`, `max`. Un modèle hors de `modeles` ou un effort inconnu ne compte pas. Celui choisi dans la page
  (« Réglages », « Comptes », le crayon) passe devant celui-ci, et vaut pour tous ses projets. Une relecture garde le modèle que
  son programme prend de lui-même.

## `[machine]`

- `domicile` (défaut : le dossier personnel du compte qui lance l'outil, `/root` sous root) : Claude Code et Codex y
  rangent leurs journaux, et c'est là que l'outil les lit.
- `groupe_socket` (défaut `"www-data"`) : le groupe de nginx. Lui seul joint les sockets de la page et du relevé de
  la machine. L'installation s'arrête si ce groupe n'existe pas.
- `tranche` (défaut `"agents.slice"`) : la tranche de systemd où vit tout ce que lancent les agents. C'est à elle
  qu'on pose un plafond de mémoire (`systemctl set-property agents.slice MemoryHigh=… MemoryMax=…`). La page et le
  relevé de la machine restent dehors, pour répondre quand les agents saturent.
- `nom` (défaut `"Machine"`) : le nom du carré de la machine dans la bande du haut de la page. Court : « VPS », « Serveur ».
- `fuseau` (défaut vide) : le fuseau des minuteurs à heure fixe (« Europe/Paris »). Vide : l'heure de la machine.
- `veille` (défaut `12`) : au bout de combien d'heures sans rien dire la session d'une tâche se ferme, pour rendre sa mémoire
  (150 à 250 Mo chacune). Sa carte dit « En veille », et un message la rouvre là où elle en était ; d'ici là, elle ne se
  suit plus dans l'app Claude. Une session qui travaille, attend une réponse à choix ou une autorisation, a un brouillon
  dans sa saisie ou a laissé tourner un programme reste ouverte. Celles ouvertes depuis l'app Claude ne sont pas
  concernées. `0` : jamais.
- `scripts` (défaut `{}`) : les scripts du projet qui passent par le verrou des traitements lourds, par leur nom de
  programme, et le libellé que la page montre tant qu'ils **attendent** leur tour :
  `{ "mes-tests.sh" = "tests : app" }`. Sans ce réglage, la page lit ce que leur ligne de commande dit qu'ils
  lanceront, sinon leur nom. Le verrou pris, c'est l'annonce du script qui compte (le protocole est écrit en tête de
  `atboard/machine/lourdes.py`).

## `[outils]`

- `claude` (défaut vide) : le programme de Claude Code. Vide : celui du `PATH`, sinon `<domicile>/.local/bin/claude`.
- `codex` (défaut vide) : le programme de Codex. Vide : celui du `PATH`, sinon là où il se pose d'habitude.
- `vibe`, `agy` (défaut vides) : de même pour Vibe et Antigravity.
- `commande` (défaut `"/usr/local/bin/atboard"`) : la commande de cette installation, un lien vers la version en
  service. Avec un autre préfixe, le défaut devient `/usr/local/bin/atboard-<préfixe>`. Son nom est celui que disent
  l'aide, les messages de l'outil et ce qu'il écrit aux agents : avec `/usr/local/bin/atboard-jeu`, ils lisent
  `atboard-jeu pr-attendre`.

## `[codex]`

Le compte ChatGPT que Codex tient déjà dans `~/.codex`, nommé `codex` : il est là sans rien régler. Il est facultatif :
Codex installé et connecté par toi (« Réglages » de la page, ou `codex login`), il prend des tâches, relit des PR, et son
quota se montre. Un autre compte ChatGPT est un compte comme les autres (`[comptes.<nom>]`, `connecteur = "chatgpt"`).

- `actif` (défaut `true`) : `false` retire ce compte.
- `modeles` (défaut `[]`), `autonomie` (défaut `"prudente"`) : comme pour un compte, plus haut.
- `abonnement` (défaut `"ChatGPT"`) : ce que la page en dit.
- `sessions` (défaut `"<domicile>/.codex/sessions"`) : où Codex range ses journaux.

## `[acces]`

Qui ouvre la page. Deux modes.

- `mode` (défaut `"proprietaire"`) :
  - `"proprietaire"` : **un** mot de passe, celui de l'installation, choisi sur la machine par `atboard acces`. Qui
    l'a est le propriétaire, et il n'y a personne d'autre. Avec une app servie (`[apercu] main`), la même session la
    garde.
  - `"delegue"` : la session du navigateur est celle du **projet**, que son serveur vérifie à chaque demande. L'app du
    projet n'est alors gardée que par les réseaux de la page et par sa propre connexion.
- `fichier` (défaut `"/etc/atboard/<préfixe>.acces"`) : mode « proprietaire ». L'empreinte du mot de passe, en 0600 ;
  jamais le mot de passe.

Le reste ne sert qu'au mode « delegue ». Ce que l'outil demande au serveur du projet, et ce qu'il doit répondre, est
écrit en tête d'`atboard/versions/acces.py`.

- `routes` (défaut `[]`) : à qui demander, dans l'ordre : `[["127.0.0.1", 3000, "/api/me"]]`. En HTTP, sur la machine
  ou son réseau privé, jamais par Internet. Vide : personne n'entre.
- `hote` (défaut : l'hôte de la page) : le nom d'hôte présenté au serveur du projet.
- `temoin` (défaut `"session"`) : le cookie du projet qui porte sa session.
- `role` (défaut vide) : le rôle qui ouvre la page. Vide : tout compte connecté au projet.
- `connexion` (défaut vide) : l'adresse où l'on se connecte au projet ; la page y renvoie quand la session manque.
- `proprietaire` (défaut vide) : l'identifiant du compte du propriétaire chez le projet. Lui seul lance, écrit et
  fusionne. Vide : personne. Si le fichier de réglages est versionné avec le projet, écris-le plutôt dans
  `/etc/<préfixe>-versions.env`, sur une ligne `ATBOARD_PROPRIETAIRE_ID=…`.

## `[page]`

- `chez` (défaut vide) : montrer ce projet dans la page d'un autre, installé sur la même machine. C'est le chemin des
  réglages de celui qui a la page (`"/etc/atboard/mon-projet.toml"`) ; il s'ouvre alors depuis « Réglages », « Projets » de
  cette page. Le domaine, l'accès, le propriétaire et nginx sont ceux de cette page-là : ce que ce fichier-ci en dirait
  n'est pas lu, et `--nginx` est refusé. Qui a une session sur cette page ouvre donc les deux projets : pour les séparer,
  donne à chacun son adresse. Comment les deux se parlent : [fonctionnement.md](fonctionnement.md), « Plusieurs projets ».
  Retirer ce réglage donne au projet sa propre adresse, sans rien perdre :
  [MODE_EMPLOI.md](../MODE_EMPLOI.md), « Donner son adresse à un projet ».
- `reseaux` (défaut `["100.64.0.0/10", "fd7a:115c:a1e0::/48", "127.0.0.1", "::1"]`) : les réseaux d'où la page se
  laisse ouvrir. Par défaut : les plages d'un réseau privé (celles de Tailscale) et la machine elle-même. La page
  lance des agents qui exécutent du code : ne l'ouvre pas à tout Internet.
- `machine` (défaut `[]`) : les adresses de la machine elle-même sur ces réseaux. Avec une app servie, nginx n'en
  laisse passer ni données ni actions, comme pour ses adresses de bouclage.
- `style` (défaut vide) : le chemin d'une feuille de style à toi, servie après celles de la page (200 000 octets au
  plus). Elle change les couleurs par les variables de `page/styles/base.css` : `:root{--accent:…}`.
- `certificat`, `cle` (défaut vides) : le certificat et la clé de `dev.<domaine>`, pour nginx. Vides : ceux que
  Let's Encrypt range dans `/etc/letsencrypt/live/dev.<domaine>/` (`fullchain.pem`, `privkey.pem`).

## `[apercu]`

- `main` (défaut vide) : l'adresse locale où le serveur de développement du projet sert `main`
  (`"http://127.0.0.1:5173"`). Elle s'ouvre alors à une **autre** origine que la page, `https://dev.<domaine>:<port>` :
  le code d'un commit ne peut ni lire la page ni déclencher ses actions. Vide : rien à ouvrir.
- `port` (défaut `8443`) : le port de cette seconde origine.
- `port_local` (défaut `0`) : le port où écoute le serveur de l'aperçu d'un commit. `0` : le même que `main`.
- `max` (défaut `3`) : combien d'aperçus restent ouverts à la fois, si le module du projet en sert plusieurs. Au-delà,
  celui qui n'a pas été regardé depuis le plus longtemps s'éteint. Ne cèdent jamais : `main`, un aperçu en préparation, et
  celui qu'une personne a ouvert dans l'heure ; si aucun ne peut céder, la demande est refusée et le dit. Chaque aperçu
  occupe la mémoire d'un serveur.

Avec une app servie et l'accès par mot de passe, nginx garde l'app par la session de la page : il lui faut son module
`auth_request`, et l'installation le vérifie. L'aperçu d'un commit (« Voir ») demande en plus un module du projet :
voir [modules.md](modules.md).

## `[pr]`

- `ci_requise` (défaut vide) : le contrôle de la CI qui tourne sur toute PR prête. **À nommer dès que le projet a une
  CI** : vide, une PR prête qui n'a encore aucun contrôle passe pour verte.
- `ci_controles` (défaut : `ci_requise` seul, s'il est réglé) : les contrôles attendus, dans l'ordre où la CI les
  passe.
- `toujours` (défaut `false`) : `true`, du code va sur `main` par une PR, toujours. « Poser sur main » disparaît de la
  page, le service refuse la demande (`POST /__versions/poser`), et la consigne des agents ne propose plus de commit
  sans PR. Une question se répond toujours sans commit, et « Terminer » reste. Ce n'est pas la protection de `main` :
  celle-là se règle sur GitHub.
- `risque_etiquete` (défaut `false`) : `true` si la CI du projet pose sur chaque PR une étiquette `risque:faible`,
  `risque:moyen` ou `risque:eleve` ; la fusion l'attend alors. `false` : toute PR vaut `risque_defaut`.
- `risque_defaut` (défaut `"moyen"`) : `faible`, `moyen` ou `eleve`.
- `site` (défaut vide) : ce qui se **voit** dans l'aperçu. Une expression régulière sur les chemins des fichiers, lue
  depuis le début du chemin : `"(app/|packages/)"`. Vide : le projet n'a pas de site.
- `sans_rendu` (défaut `'(\.md$|\.(test|spec)\.[cm]?[jt]sx?$|/__tests__/)'`) : parmi eux, ce qui ne change aucun
  rendu.
- `hors_apercu` (défaut `{}`) : les dossiers de tête que l'aperçu ne lance pas, et le nom qu'on leur donne :
  `{ api = "API" }`.
- `controle` (défaut `[]`) : la commande qui contrôle ce que l'outil **publie** sur GitHub : le commentaire d'une
  relecture, les notes d'une version, le texte d'une PR de mise à jour. Elle reçoit le texte sur son entrée. Si elle rend un autre code que 0, ou si elle ne se lance pas, rien
  n'est publié et le geste échoue en le disant. Utile à un dépôt public tenu à côté d'un projet privé.

## `[worktree]`

- `liens` (défaut `[]`) : les fichiers locaux du dépôt principal, jamais versionnés, reliés dans chaque worktree
  neuf : `[".env"]`. Ils sont reliés, pas copiés.
- `preparer` (défaut `[]`) : la commande qui prépare un worktree neuf, lancée dans son dossier : `["npm", "ci"]`.
- `path` (défaut vide) : ce qu'on ajoute en tête du `PATH` de cette commande (le Node ou le Python du projet).
- `memoire` (défaut `"2G"`), `echange` (défaut `"256M"`) : sa mémoire et son échange au plus, en tailles de systemd.
- `delai` (défaut `600`) : sa durée au plus, en secondes.

## `[relecture]`

- `consignes` (défaut vide) : ce que le projet ajoute aux consignes du relecteur. Un fichier texte de son dépôt, en
  chemin relatif, lu au commit relu.

Une relecture se demande aussi depuis GitHub, par une étiquette `relire:<relecteur>` (`relire:codex`,
`relire:principal`…). Ces étiquettes se créent à la main dans le dépôt GitHub : l'outil ne les crée pas.

## `[outil]`

Pour un projet dont le **dépôt** décrit sa propre installation d'Atboard. `depot` et `automatique`, eux, valent pour tous.

- `chemins` (défaut vide) : une expression régulière sur les chemins de ce dépôt, lue depuis le début (`"outil/"`).
  Une fusion qui y touche se met en service au geste du propriétaire, depuis la page.
- `installer` (défaut vide) : le programme de ce dépôt qui installe (`"outil/install.sh"`), lancé depuis l'arbre
  principal avec `ATBOARD_CONFIG`.

Vides : la page ne suit pas l'installation.

- `fichier_version` (défaut vide) : le fichier de ce dépôt qui fixe la version d'Atboard à installer
  (`"outil/version-atboard"`), parmi ceux que suit `chemins`. « Mettre à jour » prépare alors une PR qui change cette
  version, au lieu de dire qu'elle se change là-bas. Vide : la page n'y touche pas.

Ce fichier est un texte : l'adresse GitHub d'Atboard sur une ligne (en `https` ou en `git@`), un commit de 40 caractères sur une ligne suivante.
Les lignes vides et celles qui commencent par `#` sont libres. Toute autre ligne le rend mal formé : la page le dit, et
ne prépare rien. La mise à jour ne remplace que ce commit, le reste garde ses octets.

```
# Atboard : d'où il vient, et le commit installé ici.
git@github.com:<compte>/<depot>.git
0123456789abcdef0123456789abcdef01234567
```

- `depot` (défaut vide) : le dépôt GitHub d'Atboard (`compte/depot`) où la page cherche une version plus récente que
  celle qui tourne. Vide : celui du clone d'où `install.sh` a été lancé. Un autre installateur note lui-même ce qu'il a
  posé, dans `source.json` à la racine de la version : `{"depot": "compte/depot", "commit": "<les 40 caractères>", "version": "0.2.0"}`. Sans ce
  fichier, la page dit qu'elle ne sait pas.

- `automatique` (défaut `false`) : l'outil se met seul à chaque version publiée, dans le quart d'heure, comme si tu avais touché
  « Mettre à jour ». Si elle ne démarre pas, l'ancienne reprend, et la même version n'est retentée que le lendemain. Une version que tu as
  quittée à la main ne revient pas ; la suivante, si.

Ce que cela veut dire : le code publié s'exécute sur ta machine, avec les droits de l'outil, sans que personne d'ici l'ait relu. Quand le
journal des versions demande `--nginx`, ce geste reste à faire à la main. Selon le projet :

| Le dépôt du projet… | `automatique = true` |
| --- | --- |
| ne décrit pas l'installation | la version s'installe |
| fixe la version (`fichier_version`) | la PR qui la change se prépare seule ; la fusionner et l'installer restent tes gestes |
| a son installateur (`chemins`, `installer`), sans `fichier_version` | cet installateur est lancé avec la version à poser |

Dans le dernier cas, `installer` reçoit `ATBOARD_CONFIG`, et `ATBOARD_SOURCE` : le dossier d'un clone d'Atboard, à l'étiquette de la version à
poser, qui disparaît ensuite. Il pose ce code-là et note son commit dans `source.json` ; sinon la mise à jour est dite ratée.
L'`install.sh` d'Atboard, lancé depuis ce dossier, fait les deux. Tant qu'un changement du projet attend « Installer », rien ne part :
l'installateur le poserait aussi. « Installer », lui, le lance sans `ATBOARD_SOURCE` : qu'il pose alors la dernière version publiée, pas une
version écrite dans le dépôt, sinon ce geste ramènerait l'ancienne.

## `[modules]`

Ce que le projet ajoute à l'outil : voir [modules.md](modules.md). Ce code tourne avec les droits de l'outil.

- `chemins` (défaut `[]`) : des dossiers à ajouter au chemin de Python.
- `noms` (défaut `[]`) : les paquets à y charger au démarrage.

## `[lab]`

Facultatif. De courtes mesures de ce que consomme le logiciel du projet : [lab.md](lab.md). Le service de la page lit cette section à
son démarrage.

- `actif` (défaut `false`) : faux, rien n'en est montré, servi ni chargé.
- `duree` (défaut `15`) : les secondes d'un passage, de 10 à 60.
- `passages` (défaut `3`) : combien, au plus 9.
- `garder` (défaut `200`) : les relevés gardés, les plus récents ; les références restent toujours.
- `cibles` (défaut `{}`) : ce qui se mesure sur la machine, une table `[lab.cibles.<nom>]` par cible. `titre` : son nom dans la page
  (celui de la table, sinon). `genre`, et ce qui la désigne :

| `genre` | Ce qui la désigne |
| --- | --- |
| `"service"` | `unite` : le nom entier de l'unité systemd, `"mon-api.service"` |
| `"conteneur"` | `nom` : celui du conteneur de Docker |
| `"processus"` | `motif` : une expression régulière cherchée dans la ligne de commande ; leurs enfants comptent |
| `"commande"` | `commande` : une liste, le programme puis ses arguments ; `dossier` : d'où la lancer, dans le dépôt |
| `"page"` | `chemin` : celui d'une page de l'app, sans paramètres. La cible `app`, toute l'app, existe déjà |

- `budgets` (défaut `{}`) : ce que le projet ne veut pas dépasser. La clé est une mesure (`"memoire"`), une mesure d'une cible
  (`"api.memoire"`) ou d'un scénario de cette cible (`"api.repos.memoire"`) : la plus précise gagne.

## `[seuils]`

Ce que dépense **une tâche** : toutes ses conversations et leurs sous-agents, tels que sa fiche les compte. L'unité est le
dollar d'équivalent API, en entier : ce que ses jetons coûteraient par l'API, pas une facture. `0` éteint un seuil.

- `alerte` (défaut `50`) : passé ce montant, tu es prévenu et l'agent continue. Sa carte et sa fiche le disent, et Discord aussi,
  une fois, au niveau du genre `question` de `[discord.niveaux]`. Quand le seuil vient d'être posé ou changé, et au premier
  relevé, les tâches déjà au-dessus se voient dans la page mais n'envoient rien.
- `arret` (défaut `0`, éteint) : passé ce montant, l'agent et ses sous-agents s'arrêtent. La session reste ouverte et aucun
  fichier n'est touché. La tâche compte parmi ce qui t'attend, jusqu'à ce que tu accordes une tranche de plus, égale à ce
  montant : par « Continuer », ou en lui écrivant. `atboard ecrire` et `atboard reprendre --consigne` refusent de la
  relancer. L'arrêt ne peut pas être sous l'alerte.

Le compte se vérifie à la suite du relevé des jetons, toutes les deux minutes : un arrêt peut donc venir un peu après le seuil.
S'il n'a pas pris, la page le dit et il se retente au relevé suivant. Une demande d'autorisation ou une question ouverte n'est
pas touchée : l'agent ne dépense déjà plus, et il s'arrête une fois ta réponse donnée. Une session ouverte depuis l'app Claude
n'est jamais arrêtée. Un modèle dont l'outil ne connaît pas le prix n'a pas de coût : les seuils ne s'y appliquent pas, et la
fiche de la tâche le dit.

### Ce qui s'ajuste dans la page

Ces deux réglages se changent dans la page, par son propriétaire (« Réglages », « Utilisation »), sans toucher à ce fichier ni
relancer l'installation. Une valeur réglée dans la page passe avant ce fichier, qui passe avant le défaut ; la page dit
d'où vient celle qui compte, et « Revenir à … » lui rend la main. Elles sont gardées dans `ajustes.json`, dans le dossier
d'état. La liste de ce qui s'ajuste ainsi est fermée (`atboard/socle/ajustes.py`) : jamais un chemin, une commande, un accès,
un jeton ni une adresse.

## `[discord]`

Facultatif. Sans salon ni jeton, rien n'est publié et rien n'échoue. Le détail : `atboard/discord/README.md`.

- `serveur` (défaut vide) : l'identifiant du serveur.
- `salons` (défaut `{}`) : clé = identifiant du salon. Les clés : `taches`, `alertes`, `brief`, `relecture`, `idees`.
- `proprietaire` (défaut vide) : ton identifiant Discord, des chiffres (« Copier l'identifiant de l'utilisateur », en mode développeur).
  Les messages de niveau `maintenant` te mentionnent, et toi seul : ton téléphone sonne. Sans lui, ils partent sans sonner.
- `niveaux` (défaut ci-dessous) : ce que fait chaque genre de message. `maintenant` : il part et sonne. `point` : rien sur le moment, une
  ligne dans le prochain point du matin ou bilan du soir. `jamais` : rien ; l'état se lit dans la page et sur la ligne de la PR. Un genre
  absent, ou une autre valeur, garde le niveau d'origine.

  | Genre | Quand | Défaut |
  | --- | --- | --- |
  | `decision` | une PR est prête à décider : la page te propose « Fusionner » | `maintenant` |
  | `question` | un agent te pose une question, ou demande une autorisation ; une tâche passe un seuil de dépense (`[seuils]`) | `maintenant` |
  | `fusion` | une PR est fusionnée, ou fermée | `point` |
  | `relecture` | une relecture est rendue | `point` |
  | `livraison` | la production a changé de version | `point` |
  | `tache` | une tâche est lancée, ou reprise | `jamais` |
  | `pr` | une PR est ouverte, ou n'est plus un brouillon | `jamais` |
  | `ci` | la CI d'une PR a réussi, ou échoué : l'agent s'en charge | `jamais` |

  Ce qui t'attend (`decision`, `question`) est toujours en tête des points, sauf à `jamais`. Les alertes de l'outil n'ont pas de niveau :
  elles partent toujours, dans leur salon.
- `env` (défaut `"/etc/atboard/<préfixe>.discord.env"`) : le fichier qui porte `DISCORD_BOT_TOKEN=…`, lisible du seul
  compte de l'outil.

## `[chemins]`

Où l'outil se pose et ce qu'il écrit. Presque tout porte le préfixe : rien à régler pour une seconde installation.

| Réglage | Défaut | Ce que c'est |
| --- | --- | --- |
| `installation` | `/usr/local/lib/<préfixe>-dev` | les versions installées ; `courant` mène à celle en service |
| `libexec` | `/usr/local/libexec/<préfixe>` | les lanceurs, là où les unités les cherchent |
| `etat` | `/var/lib/<préfixe>-taches` | tâches, relectures, fichiers joints, sessions (0700) |
| `etat_discord` | `/var/lib/<préfixe>-discord` | ce que retiennent les automatismes de Discord |
| `sessions` | `/run/<préfixe>-taches` | le tmux caché des sessions, ce qu'elles attendent de toi |
| `rc` | `/run/<préfixe>-rc` | les serveurs Remote Control, un par compte |
| `apercu` | `/run/<préfixe>-apercu.json` | l'état des aperçus |
| `apercu_actif` | `/run/<préfixe>-apercu-actif` | un témoin par aperçu servi, que lit nginx |
| `verrou` | `/run/lock/<préfixe>-heavy.lock` | le verrou des traitements lourds |
| `relectures` | `/var/tmp` | où une relecture pose son worktree, le temps de relire |
| `docker` | `/var/lib/docker` | le `data-root` de Docker, lu pour dire ce qui tourne |

Ce que ces dossiers contiennent : [fonctionnement.md](fonctionnement.md).

## Variables d'environnement

Elles servent aux essais et aux cas particuliers ; une installation ordinaire n'en règle aucune.

| Variable | Ce qu'elle fait |
| --- | --- |
| `ATBOARD_CONFIG` | le fichier de réglages à lire ; vide : aucun, les valeurs par défaut seules (les tests) |
| `ATBOARD_PROPRIETAIRE_ID` | mode « delegue » : l'identifiant du propriétaire, à la place de `[acces] proprietaire` |
| `ATBOARD_PR_WAIT` | combien de secondes `atboard pr-attendre` attend la CI (défaut 1500) |
| `ATBOARD_PUSH_MAIN` | `1` : lève, pour une poussée, le refus de pousser `main` depuis le worktree d'une tâche |
| `HEAVY_LOCK` | le verrou des traitements lourds, à la place de `[chemins] verrou` |
| `DISCORD_BOT_TOKEN` | le jeton du bot Discord ; elle l'emporte sur le fichier `[discord] env` |

`ATBOARD_PAGE_ORIGINE`, `ATBOARD_APP_ORIGINE`, `ATBOARD_VERSIONS_SOCKET`, `ATBOARD_TRAITEMENTS_SOCKET`,
`ATBOARD_TRAITEMENTS_JOURNAL` et `ATBOARD_COMMANDE` sont posées par `essai.sh`, qui sert la page d'un dossier à l'essai
à côté de celle en service : elles ne se règlent pas à la main.
