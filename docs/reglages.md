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
  arrête l'outil (« réglages illisibles »), et une branche principale qu'il ne sait pas suivre aussi (`[projet] branche`).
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
connecteur = "claude"   # ou "chatgpt", "mistral", "gemini", ou un connecteur déclaré
```

Un seul compte suffit, chez l'agent de ton choix : aucun n'est obligatoire, et l'outil n'en ajoute pas un de lui-même.

## Hors section

- `prefixe` (défaut `"atboard"`) : le nom que portent les unités de systemd (`atboard-versions.service`…) et les
  dossiers d'état de cette installation. Une minuscule, puis des minuscules, des chiffres ou des tirets
  (31 caractères au plus). Un second projet sur la même machine a son fichier, un **autre** préfixe, et sa propre
  commande (`[outils] commande`) : les deux installations n'ont alors en commun que ce que la machine porte, la tranche des
  agents et la file des traitements lourds (`[charge]`), et l'installation le vérifie. S'il a son domaine, il a son adresse
  (`[projet] domaine`), et aucune des deux pages ne propose l'autre ; sinon, il se montre dans la page du premier
  (`[page] chez`).

## `[projet]`

- `nom` (défaut `"Projet"`) : le nom que la page affiche (« DEV.<nom> » en tête, « Atboard · <nom> » dans l'onglet).
- `depot` (défaut `"/srv/projet"`) : l'arbre principal du dépôt git du projet, sur sa branche principale. Atboard le ramène
  sur celle d'`origin` toutes les deux minutes.
- `branche` (défaut `"main"`) : la branche principale du dépôt (`"master"`, `"trunk"`, `"développement"`…). Les tâches en
  partent, leurs PR y reviennent, et c'est elle que la page montre. Là où cette documentation dit `main`, lis cette branche.
  Elle doit être sur `origin` : une première installation s'arrête si elle n'y est pas. Un nom que l'outil ne sait pas suivre
  (il prend les lettres, les chiffres, `_`, `-`, `.` et `/`) l'arrête aussi, et le dit : il ne se rabat jamais sur `main`.
- `regles` (défaut `["AGENTS.md", "CLAUDE.md", "GEMINI.md"]`) : où le dépôt écrit ses règles pour les agents, en chemins
  relatifs. Une tâche et une relecture lisent d'abord ceux qui y sont.
- `domaine` (défaut vide) : la page est à `https://dev.<domaine>`, ou à l'hôte que dit `[page] hote`. Le DNS de ce nom et son
  certificat sont à ta charge. Sans l'un ni l'autre, la page n'a que `localhost` pour adresse.
- `worktrees` (défaut : `depot` suivi de `-worktrees`) : où naissent les worktrees des tâches, un dossier par tâche.
- `github` (défaut vide) : « compte/depot » sur GitHub. Vide : `gh` le lit dans l'adresse d'`origin`, et
  l'installation dit ce qu'elle y trouve.

## `[comptes.<nom>]`

Un compte, c'est un abonnement chez un connecteur et le dossier où le programme de son éditeur range ce qui est à lui. Autant
de comptes que tu veux par connecteur, et aucun connecteur n'est obligatoire : une installation peut n'avoir qu'un compte
Mistral, qu'un compte Gemini, ou que l'agent que tu déclares (`[connecteurs.<nom>]`, plus bas). Le premier écrit est le compte
par défaut, celui des tâches lancées sans en choisir un. Le nom de la table est une minuscule suivie de minuscules ou de
chiffres (21 caractères au plus), et jamais `codex` ni `github`. Sans aucune table, l'installation a un seul compte,
`principal`, chez le premier des quatre programmes du tableau qu'elle trouve sur la machine.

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

- `connecteur` (défaut `"claude"`) : l'un des quatre du tableau, ou le nom d'un connecteur déclaré.
- `sigle` (défaut : tiré du nom) : trois lettres ou chiffres au plus, ce que la page montre partout où la place manque.
  Deux comptes n'ont jamais le même. Celui choisi dans la page passe devant celui-ci.
- `dossier` : le dossier du programme pour ce compte. Défaut : le dossier du programme pour le premier compte de ce
  connecteur, le même suivi de `-<nom>` pour les autres (`<domicile>/.claude-<nom>`), quels que soient les dossiers écrits
  ailleurs.
- `autonomie` (défaut `"prudente"`) : hors de Claude, ce que l'agent fait sans demander. Ces programmes n'ont personne à qui
  poser une question pendant qu'ils travaillent ici. `"prudente"` : leur mode qui juge chaque action et refuse ce qui est
  risqué. `"totale"` : sans aucune garde, pour une machine qui n'a rien d'autre à protéger. Un connecteur déclaré ne la lit
  pas : ce que son agent a le droit de faire est dans ses arguments.
- `capacite` (défaut `2`) : Claude seulement ; combien de sessions ce compte ouvre à la fois depuis l'app Claude, de 1 à 32.
  `0` : aucune. Ce compte n'a alors pas de serveur Remote Control pour ce projet ; ses tâches se lancent de la page ou
  par la commande. Deux projets sur une petite machine : un seul garde ses serveurs, et leurs sessions ne s'ajoutent pas.
  À `1` ou plus, « Réglages », « Comptes » de la page l'éteint ou le rallume (« Sessions depuis l'app Claude ») : ce choix passe devant
  ce fichier, tient après un redémarrage, une réinstallation ou une mise à jour, et ne vaut que pour ce projet. Un compte que tu
  renommes ou retires d'ici : `install.sh` éteint le serveur qu'il avait. S'il a des sessions ouvertes, il les laisse, et dit comment l'arrêter.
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

Ce que chaque connecteur permet, quand une installation n'a que lui :

| | Claude | ChatGPT | Mistral | Gemini | Déclaré |
| --- | --- | --- | --- | --- | --- |
| Tâches, conversation, reprise | oui | oui | oui | oui | oui, si `reprendre` est écrit |
| Suivre et ouvrir ses sessions dans l'app Claude | oui | non | non | non | non |
| Relire une PR, relire la nuit | oui | oui | oui | oui | oui, si `relire` est écrit |
| Point quotidien rédigé | oui | oui | oui | oui | oui, si `relire` est écrit |
| Quota affiché | oui | oui | non | non | non |
| Titre d'une tâche écrit par l'agent | oui | non : tiré de la consigne | idem | idem | idem |
| Se connecter depuis la page | oui | oui | non : dans un terminal | oui | non : dans un terminal |

## `[connecteurs.<nom>]`

Un autre agent que ces quatre-là. Atboard n'en sait rien d'avance : cette table dit quel programme lancer et avec quels
arguments. Il est lancé une fois par message, dans le worktree de la tâche, et ce qu'il écrit sur sa sortie est sa réponse. Le
nom de la table est une minuscule suivie de minuscules ou de chiffres ; ce n'est aucun des quatre du tableau. Ses comptes
s'écrivent ensuite comme les autres : `[comptes.maison]`, `connecteur = "interne"`.

```toml
[connecteurs.interne]
nom = "Interne"
agent = "Mon agent"
programme = "mon-agent"
commencer = ["run", "--model", "{modele}", "{message}"]
reprendre = ["run", "--session", "{fil}", "{message}"]
relire = ["run", "--read-only", "{message}"]
fil = 'session: (\S+)'

[comptes.maison]
connecteur = "interne"
```

Entre accolades, ce qu'Atboard remplit : `{message}`, `{modele}` et `{effort}` (ceux choisis pour la tâche), `{fil}` (la
conversation à reprendre), `{tache}` (le nom de la tâche) et `{dossier}` (son worktree). Un argument dont la valeur manque
s'en va, avec l'option écrite juste devant lui.

- `programme` (obligatoire) : sa commande, cherchée comme les autres (le `PATH`, puis là où il se pose d'habitude), ou son
  chemin entier. L'installation et `atboard verifier` l'essaient par `--version` : il répond, ou dit qu'il ne connaît pas cette
  option. Une autre erreur est prise pour une panne (une bibliothèque qui manque…), et arrête une première installation s'il est le seul agent.
- `commencer` (obligatoire) : ses arguments pour le premier message d'une tâche. `{message}` doit y être.
- `reprendre` (défaut `[]`) : ses arguments pour les messages suivants. Vide : chaque message repart de `commencer`, et
  l'agent ne se souvient pas du précédent.
- `relire` (défaut `[]`) : ses arguments pour lire et répondre **sans rien changer** : une relecture de PR, le point quotidien.
  L'agent doit pouvoir lire les fichiers de son dossier. Vide : ses comptes ne relisent pas.
- `fil` (défaut vide) : une expression régulière qui reconnaît, dans ce qu'il écrit, l'identifiant de sa conversation ; son
  premier groupe est l'identifiant. Vide : `reprendre` s'en passe (un programme qui reprend seul la dernière conversation de
  son dossier).
- `nom` (défaut : le nom de la table, avec une majuscule), `agent` (défaut : le même) : ce que la page affiche, le connecteur et
  son programme.
- `dossier` (défaut : le nom de la table, précédé d'un point), `variable` (défaut `"HOME"`) : le dossier que prend le programme, dans
  le dossier personnel, et la variable d'environnement qui lui en donne un autre, pour un second compte.
- Ce qu'il fait, ses sous-agents et ses étapes ne se devinent pas dans ce qu'il écrit : un module du projet peut le lire
  ([modules.md](modules.md), `modules.lecture`).
- `connexion` (défaut vide) : la commande à taper dans un terminal de la machine pour s'y connecter. La page la montre, et
  dit seulement si le programme est là : elle ne sait pas s'il est connecté.
- `installer` (défaut vide) : la page qui dit comment l'installer.

Une clé d'API ne s'écrit **jamais** ici : elle reste là où le programme la range, ou dans un script à toi, lisible de root
seul, qui la lit et lance le programme (`programme = "/usr/local/bin/mon-agent"`). Ce que l'agent a le droit de faire se dit dans
ces arguments : relis sa documentation avant de les écrire, il tourne avec les droits de l'outil. Une déclaration
incomplète est refusée, et l'installation dit pourquoi.

## `[machine]`

- `domicile` (défaut : le dossier personnel du compte qui lance l'outil, `/root` sous root) : les programmes des agents y
  rangent ce qui est à eux, et c'est là que l'outil lit leurs journaux.
- `groupe_socket` (défaut `"www-data"`) : le groupe de nginx. Lui seul joint les sockets de la page et du relevé de
  la machine. L'installation s'arrête si ce groupe n'existe pas.
- `tranche` (défaut `"agents.slice"`) : la tranche de systemd où vit tout ce que lancent les agents, celle que plafonne
  `[charge] memoire`. La page et le relevé de la machine restent dehors, pour répondre quand les agents saturent.
- `nom` (défaut `"Machine"`) : le nom du carré de la machine dans la bande du haut de la page. Court : « VPS », « Serveur ».
- `fuseau` (défaut vide) : le fuseau des minuteurs à heure fixe (« Europe/Paris »). Vide : l'heure de la machine.
- `veille` (défaut `12`) : au bout de combien d'heures sans rien dire la session d'une tâche se ferme, pour rendre sa mémoire
  (150 à 250 Mo chacune). Sa carte dit « En veille », et un message la rouvre là où elle en était ; d'ici là, elle ne se
  suit plus dans l'app Claude. Une session qui travaille, attend une réponse à choix ou une autorisation, a un brouillon
  dans sa saisie ou a laissé tourner un programme reste ouverte. Celles ouvertes depuis l'app Claude ne sont pas
  concernées. `0` : jamais. Le bouton « Mettre en veille » et `atboard endormir` marchent dans tous les cas.
- `scripts` (défaut `{}`) : les scripts du projet qui passent par le verrou des traitements lourds, par leur nom de
  programme, et le libellé que la page montre tant qu'ils **attendent** leur tour :
  `{ "mes-tests.sh" = "tests : app" }`. Sans ce réglage, la page lit ce que leur ligne de commande dit qu'ils
  lanceront, sinon leur nom. Le verrou pris, c'est l'annonce du script qui compte (le protocole est écrit en tête de
  `atboard/machine/lourdes.py`).
- `programmes` (défaut `{}`) : ce que la page reconnaît comme un travail lourd quand un agent le lance à côté du verrou, en
  plus des outils courants de build, de tests, de types, de lint et de dépendances (npm, pytest, cargo, go, make, maven…) : le
  nom du programme, et ce qu'elle en dit : `{ "mon-build" = "build : le site" }`.

## `[charge]`

Ce que la machine porte à la fois, et à partir de quand la page dit qu'elle peine. Rien ici ne dépend d'un agent ni d'un projet :
à toi de régler, selon la taille de la machine et ce que tes agents y font. `atboard verifier` met ces réglages en face de la
mémoire et du processeur de la machine.

- `sessions` (défaut `0`) : combien de tâches de ce projet gardent leur session ouverte à la fois. Une de plus prend la place de
  celle qui se tait depuis le plus longtemps : celle-là se met en veille, et un message la rouvre. Une session qui travaille,
  attend une réponse, a un brouillon ou a laissé tourner un programme garde sa place ; si toutes en sont là, la nouvelle ne
  part pas, la page dit pourquoi et garde son texte. `0` : pas de limite. Les sessions ouvertes depuis l'app Claude ont la leur
  (`[comptes.<nom>] capacite`), et les relectures passent toujours l'une après l'autre.
- `lourds` (défaut `1`) : combien de traitements lourds (un build, des tests, un contrôle de types) passent à la fois ; les autres
  attendent, dans l'ordre. Tous les projets de la machine partagent la file (`[chemins] verrou`) : deux projets à `1` n'en font
  jamais passer deux. S'ils n'en disent pas autant, le plus grand nombre l'emporte. Au-delà de `1`, une commande courte (moins de deux minutes
  d'ordinaire, ou `--court`) a une place en plus, si la mémoire la porte : elle n'attend pas derrière les longues. Un projet y fait passer une commande en l'écrivant
  derrière `atboard lourd` : `atboard lourd npm test`, `atboard lourd --quoi "tests : api" pytest`. Dis-le aux agents dans les
  règles du dépôt (`AGENTS.md`, `CLAUDE.md`…) : l'outil, de lui-même, n'y met rien. Un script peut aussi suivre le protocole
  lui-même (en tête d'`atboard/machine/lourdes.py`).
- `reserve` (défaut `1500`) : quand `lourds` en laisse passer plusieurs, les Mo qui doivent rester libres pour qu'un traitement en rejoigne un autre ; ce que la
  commande dit qu'il lui faut (`atboard lourd --memoire 2G …`) s'y ajoute. Sinon elle attend, et le dit. La première place se prend toujours, quelle que
  soit la mémoire. `0` : la mémoire ne se regarde que pour `--memoire`. Avec `lourds = 1`, ne sert pas. Se règle aussi dans la page.
- `memoire` (défaut vide) : la mémoire de tous les agents ensemble, une taille (`"6G"`, `"6144M"`) ou une part de la machine
  (`"75%"`). Au-delà, le noyau les ralentit ; un dixième plus haut, il arrête ce qui dépasse. `install.sh` la pose sur leur
  tranche, et l'enlève si tu vides ce réglage. Vide : il ne pose rien, et un plafond posé à la main
  (`systemctl set-property`) reste, comme il passe devant celui-ci. Si plusieurs installations partagent une tranche, une seule
  doit la régler.
- `alerte_libre` (défaut `0`), `alerte_attente` (défaut `5`), `alerte_processeur` (défaut `50`) : la machine est dite
  « chargée » quand il lui reste moins de tant de Mo (`0` : un huitième de sa mémoire), quand un travail y attend de la mémoire
  plus de tant de % du temps, ou le processeur plus de tant de %.
- `alerte_blocage` (défaut `20`) : elle est dite « saturée » quand tout y est arrêté par la mémoire plus de tant de % du
  temps sur une minute, ou le double sur dix secondes.
- `gros` (défaut `400`) : un programme que la page ne connaît pas se montre à partir de tant de Mo, s'il est à un agent.

## `[taches]`

- `consignes` (défaut vide) : ce que l'outil dit à chaque agent de la façon de livrer et d'essayer. Vide, ce sont ses mots à lui : aller au
  plus léger qui convient (répondre, un commit, une PR), ne lancer que les tests de ce qu'on touche, et la suite entière une fois à la fin.
  Ton texte les remplace tous : `"Ouvre la PR en brouillon. Lance toute la suite avant de dire que tu as fini."`. Le reste ne change pas : l'agent
  travaille dans son worktree, sur sa branche, et c'est toi qui fusionnes. Pour n'accepter que des PR, ne l'écris pas ici mais dans
  `[pr] toujours` : la page le sait alors, et l'agent le lit à la suite de ton texte. Il y lit aussi que c'est toi qui valides le brouillon,
  tant que `[pr] validation` est vrai. Les règles de ton dépôt (`[projet] regles`) passent avant.
- `menage` (défaut `2`) : après combien de jours sans un message s'archive seule une question à laquelle l'agent a répondu, et ce qui n'a rien
  à livrer. `0` : jamais. Se règle aussi dans la page (« Réglages », « Projets »). Rien ne s'y perd, et un message la rouvre. Ce délai ne
  concerne pas une tâche dont tout est dans la branche principale : elle se range quelques minutes après son dernier mot. Une tâche dont la PR est fermée sans
  fusion est retirée la nuit suivante ; un fichier modifié ou un commit jamais poussé garde toujours la sienne.

## `[horaires]`

L'heure de ce qui passe une fois par jour, en `"HH:MM"`, au fuseau de `[machine] fuseau`. L'installation les écrit dans ses minuteurs :
relance `install.sh` après un changement. Une heure qui ne se lit pas l'arrête avant qu'elle n'ait rien touché.

- `menage` (défaut `"04:30"`) : le ménage des worktrees.
- `relecture` (défaut `"01:30"`), `brief` (défaut `"07:00"`), `bilan` (défaut `"18:00"`) : la relecture de nuit, le point et le bilan du
  jour dans Discord. Ces trois minuteurs ne partent que si tu les actives.

## `[outils]`

- `claude`, `codex`, `vibe`, `agy` (défaut vides) : le programme de Claude Code, de Codex, de Vibe et d'Antigravity. Vide :
  celui du `PATH`, sinon le plus récent des endroits où il se pose d'habitude (`<domicile>/.local/bin`, le Node de nvm…).
  Seuls ceux de tes comptes servent : les autres peuvent manquer.
- `commande` (défaut `"/usr/local/bin/atboard"`) : la commande de cette installation, un lien vers la version en
  service. Avec un autre préfixe, le défaut devient `/usr/local/bin/atboard-<préfixe>`. Son nom est celui que disent
  l'aide, les messages de l'outil et ce qu'il écrit aux agents : avec `/usr/local/bin/atboard-jeu`, ils lisent
  `atboard-jeu pr-attendre`.

## `[codex]`

Le compte ChatGPT que Codex tient dans `~/.codex`, nommé `codex` : il est là sans rien régler, là où Codex est installé, et
nulle part ailleurs. Connecté par toi (« Réglages » de la page, ou `codex login`), il prend des tâches, relit des PR, et son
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
- `fichier` (défaut `"/etc/atboard/<préfixe>.acces"`, à côté du fichier de réglages) : mode « proprietaire ». L'empreinte du mot
  de passe, en 0600 ; jamais le mot de passe. Des réglages essayés dans un autre dossier que `/etc/atboard` y gardent le leur, et les
  sessions qu'il ouvre (`<préfixe>.sessions.json`) : le choisir ne déconnecte personne de la page en service.
- `jours` (défaut `30`, de 1 à 400) : mode « proprietaire ». Combien de temps un appareil reste connecté après le mot de passe. Un
  changement vaut pour les sessions ouvertes ensuite.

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
- `hote` (défaut vide) : l'adresse de la page, si ce n'est pas `dev.<domaine>` : `"agents.example.org"`. Un nom d'hôte à elle seule, sans
  `https://` ni chemin. Relance `install.sh --nginx` après un changement ; l'adresse d'avant ne répond plus.
- `reseaux` (défaut `["100.64.0.0/10", "fd7a:115c:a1e0::/48", "127.0.0.1", "::1"]`) : les réseaux d'où la page se
  laisse ouvrir. Par défaut : les plages d'un réseau privé (celles de Tailscale) et la machine elle-même. La page
  lance des agents qui exécutent du code : ne l'ouvre pas à tout Internet.
- `machine` (défaut `[]`) : les adresses de la machine elle-même sur ces réseaux. Avec une app servie, nginx n'en
  laisse passer ni données ni actions, comme pour ses adresses de bouclage.
- `style` (défaut vide) : le chemin d'une feuille de style à toi, servie après celles de la page (200 000 octets au
  plus). Elle change les couleurs par les variables de `page/styles/base.css` : `:root{--accent:…}`.
- `certificat`, `cle` (défaut vides) : le certificat et la clé de l'hôte de la page, pour nginx. Vides : ceux que
  Let's Encrypt range dans `/etc/letsencrypt/live/<hôte>/` (`fullchain.pem`, `privkey.pem`).

## `[apercu]`

- `main` (défaut vide) : l'adresse locale où le serveur de développement du projet sert `main`
  (`"http://127.0.0.1:5173"`). Elle s'ouvre alors à une **autre** origine que la page, `https://dev.<domaine>:<port>` :
  le code d'un commit ne peut ni lire la page ni déclencher ses actions. Vide : rien à ouvrir.
- `port` (défaut `8443`) : le port de cette seconde origine.
- `port_local` (défaut `0`) : le port où écoute le serveur de l'aperçu d'un commit. `0` : le même que `main`.
- `max` (défaut `3`) : combien d'aperçus restent ouverts à la fois, si le module du projet en sert plusieurs. Au-delà,
  celui qui n'a pas été regardé depuis le plus longtemps s'éteint. Ne cèdent jamais : `main`, un aperçu en préparation, et
  celui qu'une personne a ouvert dans l'heure ; si aucun ne peut céder, la demande est refusée et le dit. Chaque aperçu
  occupe la mémoire d'un serveur. Un aperçu préparé d'avance cède sa place le premier, même en préparation, et n'éteint personne.
- `seul` (défaut `true`) : l'aperçu d'une PR se prépare d'avance, dès que son agent a fini, si la machine est calme (`[charge]`) et sans traitement
  lourd en route ; une fois par version, et seulement si la PR change ce qui se voit (`[pr] site`). Jamais pour la PR d'un fork, ni tant que
  le module du projet n'a pas déclaré qu'il ne passe par aucun service payant ou limité ([modules.md](modules.md)). Se règle aussi dans la page (« Réglages », « Projets »).
- `agent_delai` (défaut `10`) : les minutes entre deux aperçus **neufs** demandés par une même tâche, et `agent_par_jour` (défaut `10`) : combien elle
  peut en demander en 24 heures. `0` : pas de borne. Un aperçu déjà ouvert, ou une version déjà construite, ne compte pas ; après un échec, la
  version suivante n'attend pas le délai. Jamais bornés : ton geste, dans la page ou au terminal, la branche principale, et l'aperçu que l'outil prépare
  d'avance. Un refus dit pourquoi, à quelle heure redemander et quoi faire en attendant. Se règlent aussi dans la page.

Avec une app servie et l'accès par mot de passe, nginx garde l'app par la session de la page : il lui faut son module
`auth_request`, et l'installation le vérifie. L'aperçu d'un commit (« Voir ») demande en plus un module du projet :
voir [modules.md](modules.md).

## `[pr]`

- `fusion` (défaut `"squash"`) : comment la page fusionne. `"squash"` : la PR devient un seul commit sur `main`. `"merge"` : un commit de
  fusion, et ceux de la branche sont gardés. Le dépôt doit le permettre sur GitHub. `rebase` n'est pas proposé : plus rien, sur `main`,
  n'y dirait de quelle PR vient un commit, et l'historique comme la livraison de la page en vivent.
- `ci_requise` (défaut vide) : le contrôle de la CI qui tourne sur toute PR prête. **À nommer dès que le projet a une
  CI** : vide, une PR prête qui n'a encore aucun contrôle passe pour verte.
- `ci_controles` (défaut : `ci_requise` seul, s'il est réglé) : les contrôles attendus, dans l'ordre où la CI les
  passe.
- `toujours` (défaut `false`) : `true`, du code va sur `main` par une PR, toujours. « Poser sur main » disparaît de la
  page, le service refuse la demande (`POST /__versions/poser`), et la consigne des agents ne propose plus de commit
  sans PR. Une question se répond toujours sans commit, et « Terminer » reste. Ce n'est pas la protection de `main` :
  celle-là se règle sur GitHub.
- `validation` (défaut `true`) : tu essaies une PR **avant** sa CI. L'agent la laisse en brouillon ; quand son travail est fini, la carte dit
  « À essayer », et « Valider » passe en prête la version que tu as vue : la CI part, une fois. « Fusionner » reste ton second geste.
  `false` : l'agent passe sa PR en prête dès qu'il a fini, et la CI vérifie avant toi. Il s'ajuste aussi [dans la page](#ce-qui-sajuste-dans-la-page).
  - Aucune CI n'est exigée. Sans CI, ou avec une CI qui tourne aussi sur les brouillons, « Fusionner » suit « Valider » sans attendre. Pour ne
    payer qu'un passage, fais-lui sauter les brouillons et partir quand la PR devient prête. Dans GitHub Actions : `ready_for_review` dans
    les `types` de `pull_request`, et `if: github.event_name == 'push' || !github.event.pull_request.draft` sur ses travaux. Une CI qui saute
    les brouillons sans `ready_for_review` ne part pas à ta validation : elle attend la poussée suivante ;
  - un changement poussé sur une PR validée la remet en brouillon juste avant, par le crochet git `pre-push` que pose l'installation et que
    chaque version tient à jour. Si le dépôt a déjà son propre crochet, l'outil n'y touche pas : le suivi des PR fait la même chose
    quelques minutes après, et une CI a pu partir pour rien ;
  - `site`, plus bas, dit ce que tu regardes. Sans lui, corriger une CI en échec ne redemande jamais ta validation.
- `risque_etiquete` (défaut `false`) : `true` si la CI du projet pose sur chaque PR une étiquette `risque:faible`,
  `risque:moyen` ou `risque:eleve` ; la fusion l'attend alors. `false` : toute PR vaut `risque_defaut`. Des tests passés hors de
  GitHub le disent eux-mêmes ([tests.md](tests.md)).
- `risque_defaut` (défaut `"moyen"`) : `faible`, `moyen` ou `eleve`.
- `site` (défaut vide) : ce qui se **voit** dans l'aperçu. Une expression régulière sur les chemins des fichiers, lue
  depuis le début du chemin : `"(app/|packages/)"`. Quand une PR y touche, la page conseille de regarder son aperçu, sans
  jamais l'exiger. Vide : le projet n'a pas de site.
- `sans_rendu` (défaut `'(\.md$|\.(test|spec)\.[cm]?[jt]sx?$|/__tests__/)'`) : parmi eux, ce qui ne change aucun
  rendu.
- `hors_apercu` (défaut `{}`) : les dossiers de tête que l'aperçu ne lance pas, et le nom qu'on leur donne :
  `{ api = "API" }`.
- `controle` (défaut `[]`) : la commande qui contrôle ce que l'outil **publie** sur GitHub : le commentaire d'une
  relecture, les notes d'une version, le texte d'une PR de mise à jour. Elle reçoit le texte sur son entrée. Si elle rend un autre code que 0, ou si elle ne se lance pas, rien
  n'est publié et le geste échoue en le disant. Utile à un dépôt public tenu à côté d'un projet privé.

## `[tests]`

Où passent les tests d'une PR, et comment ils tournent ailleurs que chez GitHub : [docs/tests.md](tests.md).

- `lieu` (défaut `"github"`) : `"github"`, la CI du projet, ou `"ici"`, cette machine. La page le change aussi, pour le projet (« Réglages »,
  « Tests ») ou pour une seule PR (sa fiche), et passe devant ce fichier.
- `commande` (défaut `[]`) : ailleurs que chez GitHub, la commande qui les lance, en liste (`["npm", "test"]`), sans shell, sur une copie propre du
  commit, après `[worktree] preparer`. Vide : la page dit laquelle écrire. Elle se lit dans la page : jamais un secret.
- `memoire` (défaut `"2G"`) : leur mémoire au plus, une taille de systemd. Au-delà, ils sont arrêtés.
- `delai` (défaut `30`) : leur durée au plus, préparation comprise, en minutes. S'ajuste aussi dans la page.
- `reseau` (défaut `true`) : `false` les coupe d'Internet et des services de la machine ; la préparation n'y télécharge alors plus rien.

## `[minutes]`

Les minutes de CI du compte GitHub qui porte le projet ([tests.md](tests.md)).

- `alerte` (défaut `80`) : prévenir une fois par mois, dans la page et sur Discord, à ce pourcentage du forfait. `0` : jamais.
- `incluses` (défaut `2000`) : le forfait du mois, en minutes de Linux, si GitHub ne dit pas la formule du compte.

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
- `relecteur` (défaut vide) : le compte qui relit quand on n'en choisit pas, et chaque nuit si ce minuteur est activé. Vide :
  un compte d'un autre connecteur que celui par défaut, s'il y en a un, car un autre modèle voit ce que l'auteur n'a pas vu ;
  sinon le compte par défaut.
- `delai` (défaut `1800`) : au bout de combien de secondes un relecteur est arrêté, et la relecture ratée. `60` au moins.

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

- `automatique` (défaut `false`) : l'outil se met seul à chaque version publiée, une minute environ après, comme si tu avais touché
  « Mettre à jour » ; tout de suite, si elle est publiée depuis sa propre page. Il attend d'être démarré depuis cinq minutes, et plusieurs
  installations d'une même machine passent l'une après l'autre. Si la version neuve ne démarre pas, l'ancienne reprend, et la même n'est
  retentée que le lendemain. Une version que tu as quittée à la main ne revient pas ; la suivante, si.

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

## `[jumelage]`

Facultatif : relier tes ordinateurs à la page ([jumelage.md](jumelage.md)). Les machines jumelées servent à tous les projets d'une page ; seul
compte, pour `actif`, le réglage du projet qui a l'adresse.

- `adresses` (défaut `[]`) : ce qu'un agent peut ouvrir dans le navigateur d'une machine jumelée ([navigateur.md](navigateur.md)), en plus de l'app
  qu'Atboard sert. Une origine par ligne, `https://` et un nom, avec un port s'il le faut ; dix au plus, l'app comprise. Mets-y ce que l'app charge
  d'ailleurs (un CDN, une API), sinon elle s'affichera sans. L'adresse de la page d'Atboard est toujours refusée. Chaque machine garde la
  liste acceptée chez elle : après un changement, recolle-lui la ligne `compagnon.py navigateur …`.
- `actif` (défaut `false`) : éteint, aucune adresse n'en est servie et aucune machine ne joint la page. L'éteindre ne retire pas les machines : elles
  reviennent quand tu le rallumes, sauf celles dont la durée est passée.

## `[lab]`

Facultatif. De courtes mesures de ce que consomme le logiciel du projet : [lab.md](lab.md). Le service de la page lit cette section à
son démarrage ; `actif` et `accord` s'ajustent aussi [dans la page](#ce-qui-sajuste-dans-la-page), tout de suite.

- `actif` (défaut `false`) : faux, rien n'en est montré, servi ni chargé.
- `duree` (défaut `15`) : les secondes d'un passage, de 10 à 60.
- `passages` (défaut `3`) : combien, au plus 9.
- `garder` (défaut `200`) : les relevés gardés, les plus récents ; les références restent toujours.
- `suite` (défaut `[]`) : les scénarios que joue `atboard lab suite`, dans l'ordre : `["chargement", "repos", "defilement"]`. Vide : au
  chargement, au repos, puis ceux que les modules du projet y mettent (`suite=True`). La suite tient toujours en trois minutes environ.
- `accord` (défaut `60`) : les minutes que dure « Cet appareil est prêt à mesurer », de 5 à 480.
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

Quelques réglages se changent dans la page, par son propriétaire, sans toucher à ce fichier ni relancer l'installation :

- `[seuils] alerte` et `arret` : « Outils », « Consommation » ;
- `[pr] validation`, `[lab] actif` et `[lab] accord` : « Réglages », « Projets » ;
- `[jumelage] actif` : « Réglages », « Machines » ;
- `[tests] lieu` et `delai`, `[minutes] alerte` et `incluses` : « Réglages », « Tests ».

Les dossiers de la mémoire du projet se choisissent au même endroit, et là seulement : ils n'ont pas de clé dans ce fichier.

Une valeur réglée dans la page passe avant ce fichier, qui passe avant le défaut ; la page dit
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
  | `decision` | une PR est prête à décider : la page te propose « Valider » ou « Fusionner » | `maintenant` |
  | `question` | un agent te pose une question, ou demande une autorisation ; une tâche passe un seuil de dépense (`[seuils]`) | `maintenant` |
  | `fusion` | une PR est fusionnée, ou fermée | `point` |
  | `relecture` | une relecture est rendue | `point` |
  | `livraison` | une livraison a réussi, la production a changé de version | `point` |
  | `echec` | une livraison a échoué, ou est revenue en arrière | `maintenant` |
  | `tache` | une tâche est lancée, ou reprise | `jamais` |
  | `pr` | une PR est ouverte, ou n'est plus un brouillon | `jamais` |
  | `ci` | la CI d'une PR a réussi, ou échoué : l'agent s'en charge | `jamais` |

  Ce qui t'attend (`decision`, `question`) est toujours en tête des points, sauf à `jamais`. Les alertes de l'outil n'ont pas de niveau :
  elles partent toujours, dans leur salon.
- `env` (défaut `"/etc/atboard/<préfixe>.discord.env"`, à côté du fichier de réglages) : le fichier qui porte
  `DISCORD_BOT_TOKEN=…`, lisible du seul compte de l'outil.
- `compte` (défaut vide) : le compte qui rédige le point quotidien. Vide : celui par défaut.

## `[chemins]`

Où l'outil se pose et ce qu'il écrit. Presque tout porte le préfixe : rien à régler pour une seconde installation. Un chemin
part de la racine (`/…`) : l'installation refuse les autres.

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
| `verrou` | `/run/lock/atboard-heavy.lock` | la file des traitements lourds : la même pour tous les projets de la machine, quel que soit leur préfixe |
| `relectures` | `/var/tmp` | où une relecture pose son worktree, le temps de relire |
| `docker` | `/var/lib/docker` | le `data-root` de Docker, lu pour dire ce qui tourne |

Ce que ces dossiers contiennent : [fonctionnement.md](fonctionnement.md).

## Ce qui ne se règle pas

Dit ici pour que tu ne le cherches pas. Si l'un de ces points te gêne, ouvre un ticket.

- **Une tâche, un worktree, une branche `tache/<nom>`**, et une fusion à ton geste : c'est ce que l'outil est.
- **GitHub** par `gh`, **systemd**, **nginx** et **tmux** : il ne sait pas s'en passer.
- **Le rythme de ses minuteurs** : l'arbre principal et la consommation toutes les deux minutes, les PR toutes les trois, une version neuve
  de l'outil toutes les minutes si `[outil] automatique` la demande. Aucun de ces tours ne dépense de jeton, sauf une relecture que tu
  as demandée.
- **La mémoire de ses propres services** : 300 Mo pour la page, 150 Mo pour le relevé de la machine. Ils doivent répondre quand les agents
  saturent la machine, quelle qu'elle soit.
- **La taille d'un fichier joint** : 25 Mo, et 4 Mo pour une image.
- **Le français** de la page et des messages.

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
