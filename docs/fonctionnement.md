# Comment Atboard fonctionne

Ce document dit ce qui tourne sur la machine, ce que l'outil y écrit, et ce qu'il lit de chaque agent. Il sert à
comprendre une installation, à la surveiller, et à savoir quoi retirer si on la défait.

Les noms d'unités et de dossiers portent le préfixe de l'installation. Ils sont écrits ici pour le préfixe par
défaut, `atboard`. De même, `main` est la branche principale du projet (`[projet] branche` en nomme une autre), et `https://dev.<domaine>`
l'adresse de sa page (`[page] hote` en donne une autre).

## Le principe

Atboard n'est pas un agent, et il n'en contient pas. Il fait travailler des programmes installés et connectés par toi. Il lui en faut
deux : celui de GitHub, et **un** agent, n'importe lequel.

- **GitHub CLI** (`gh`) : les PR, leur CI, leurs étiquettes et la fusion passent par lui ;
- **Claude Code** (`claude`), pour un compte Claude : chaque tâche est une session de ce programme, lancée dans un terminal caché (tmux),
  dans un worktree du dépôt du projet, avec le compte que tu as connecté toi-même ;
- **Codex** (`codex`), **Vibe** (`vibe`), **Antigravity** (`agy`), pour un compte ChatGPT, Mistral ou Gemini, **ou un agent que tes réglages
  déclarent** (`[connecteurs.<nom>]`) : chaque message est un lancement de ce programme, sans écran, dans le même terminal caché et le
  même worktree ; l'outil tient la conversation d'un lancement à l'autre.

Chacun de ces comptes peut aussi relire une PR, en lecture seule (un agent déclaré, si `relire` est écrit).

Le trajet d'un geste fait sur la page :

```text
navigateur ──https──> nginx ──socket Unix──> service de la page ──> commande `atboard`
                                                                      ├─> tmux caché ──> Claude Code, ou `atboard session-agent` ──> Codex, Vibe, Antigravity, le tien
                                                                      ├─> git (worktrees, branches)
                                                                      └─> gh (PR, CI, fusion)
```

Dans l'autre sens, l'outil **lit** : ce qu'écrivent les agents, les journaux de Claude Code et l'écran de son terminal, le dépôt git,
et ce que `gh` répond.

## Ce qui tourne

L'installation pose dix-sept fichiers d'unités dans `/etc/systemd/system/`, et un de plus si `[charge] memoire` plafonne les agents. Toutes
tournent en root.

### Trois services permanents

| Unité | Ce qu'elle fait |
| --- | --- |
| `atboard-versions.service` | la page : elle la sert, calcule ses données, reçoit ses actions |
| `atboard-traitements.service` | le relevé de la machine : mémoire, charge, tâches et traitements en cours |
| `atboard-rc@<compte>.service` | un par compte Claude, sauf à `capacite = 0` ou éteint dans « Réglages » : les sessions ouvertes depuis l'app Claude |

- Les deux premiers écoutent chacun sur une socket Unix (`/run/atboard-versions/page.sock`,
  `/run/atboard-traitements/page.sock`), ouverte au seul groupe de nginx. Ils vivent **hors** de la tranche des
  agents, avec un petit plafond de mémoire (300 Mo et 150 Mo) : ils doivent répondre quand les agents saturent la
  machine. Une conversation se lit depuis sa fin, par morceaux de 1 Mo, quelle que soit la taille de son journal ; ce qui se garde
  d'une lecture à l'autre a une borne ; et `MALLOC_ARENA_MAX=2` empêche la libc de garder une réserve de mémoire par demande. Pour répondre, le relevé ne lit que `/proc` et les cgroups ; ce qu'il sait de la CI de GitHub est relevé à
  part, par `gh`, une fois par minute au plus.
- `atboard-rc@<compte>.service` lance le serveur Remote Control de Claude Code (`claude remote-control`) dans un tmux
  caché. Une session ouverte depuis l'app Claude part alors dans son propre worktree. `[comptes.<nom>] capacite`
  dit combien il en ouvre à la fois. Éteint dans « Réglages », il ne démarre plus : l'unité elle-même regarde si un fichier à son nom est
  dans `serveurs-eteints/`, et l'installateur aussi. Celui d'un compte que les réglages n'ont plus, l'installateur l'éteint ; s'il a des
  sessions ouvertes, il ne les coupe pas et dit comment l'arrêter.

### Quatre minuteurs activés à l'installation

| Minuteur | Rythme | Ce qu'il lance |
| --- | --- | --- |
| `atboard-sync-main.timer` | 2 min | `atboard sync-main` : l'arbre principal du projet suit `origin/main` |
| `atboard-suivi-pr.timer` | 3 min | le suivi des PR : leurs événements, une relecture demandée, les fermetures, la mise en veille, l'archivage d'une question répondue, le rangement d'une tâche dont tout est dans la branche principale et d'une livraison réussie, un aperçu préparé d'avance |
| `atboard-jetons.timer` | 2 min | `atboard jetons` : ce que chaque compte et chaque tâche ont consommé ; puis les seuils de dépense d'une tâche, et le quota des comptes au travail |
| `atboard-menage.timer` | 04:30, ou `[horaires] menage` | `atboard menage --oui` : retire les worktrees devenus inutiles |

Deux précisions, parce qu'elles touchent à ton dépôt :

- **`sync-main`** n'utilise jamais `rebase`, `stash` ni `reset`. Il avance l'arbre principal quand il n'a qu'à suivre.
  Si l'arbre principal a des commits à lui pendant que `origin/main` a avancé, il **fusionne `origin/main` puis pousse
  `main`**. Si git refuse (un fichier modifié sur place), il réessaie au tour suivant et le signale une fois. Si git
  travaille en fait dans un autre dossier (un `core.worktree` resté dans la configuration du dépôt), il le dit et ne
  touche à rien ; l'installation s'arrête de même.
- **`suivi-pr`** ferme la conversation d'une tâche dont la PR est fusionnée, dès que son agent attend, et met en veille celles où
  rien ne se passe depuis `[machine] veille` heures (`atboard veille --oui`). Il relève ce qui attend le propriétaire, et tient Discord à
  jour s'il est réglé. Il fait partir la relecture que tu as demandée dans
  une unité passagère, `atboard-relecture-pr`, une à la fois, et ne l'attend pas. Il dit à l'agent,
  une fois, que la CI d'une PR validée a échoué. Il remet en brouillon une PR validée qu'un changement a touchée sans passer par le crochet
  `pre-push`, et tient à jour celui que l'installation a posé. Il lance, chacun dans son unité (`atboard-tests-<commit>`), les tests des PR prêtes que tu
  fais passer ailleurs que chez GitHub ([tests.md](tests.md)).

### Trois minuteurs posés, pas activés

| Minuteur | Heure | Ce qu'il ferait |
| --- | --- | --- |
| `atboard-brief.timer` | 07:00 | le point quotidien du projet, dans Discord |
| `atboard-bilan.timer` | 18:00 | le bilan du jour des tâches et des PR, dans Discord |
| `atboard-relecture.timer` | 01:30 | la relecture, par le relecteur de l'installation, des commits arrivés sur `main` sans PR |

Ils parlent dans Discord ou dépensent le quota d'un compte : c'est à toi de les activer
(`systemctl enable --now atboard-brief.timer`). Sans salon ou sans jeton, ils ne font rien. Leurs heures : `[horaires]`.

### Ce qui se lance à la demande

Ces unités naissent d'un geste et disparaissent quand elles ont fini.

- Le **tmux caché des tâches** (`/run/atboard-taches/tmux.sock`) : une fenêtre par tâche lancée par `atboard tache` ou
  reprise par `atboard reprendre`. Il vit dans la tranche des agents (`agents.slice`). Quand une session se ferme, ce qu'elle avait
  détaché s'arrête avec elle : l'outil le reconnaît aux variables `TMUX` et `TMUX_PANE` que tout ce qui y naît porte dans son
  environnement. Il ne touche ni à un autre tmux, ni à une unité de systemd, ni à un conteneur. Le ménage de la nuit fait de même
  dans un worktree qu'il retire.
- Une tâche lancée sans titre sur un compte Claude se fait nommer par Claude Code (`claude -p --model haiku`, sans outil, sans les
  réglages ni les règles du projet, sans garder de conversation), dans une unité passagère de la tranche des agents, vingt secondes au
  plus. Avec un autre agent, son nom se tire de la consigne.
- Une vérification (`install.sh --verifier`, `atboard verifier`, et toute installation) ouvre un instant une unité `atboard-epreuve-…` et
  un tmux à elle, puis les ferme.
- Ce que la page fait faire passe par la commande `atboard`, dans une unité passagère : `atboard-lance-…`,
  `atboard-reprise-…`, `atboard-clore-…`, `atboard-installation`. Un projet qui s'ajoute ou se retire : `atboard-projet-…`, et
  une mise à jour de l'outil : `atboard-mise-a-jour-…`, hors de la tranche des agents, car ils posent des services.
- Les quotas sont demandés au programme de chaque compte, dans une unité `atboard-quota-<compte>`, au plus toutes les
  dix minutes et sans dépenser de jeton. La page les demande quand elle est ouverte ; le minuteur des jetons, page fermée, pour les seuls
  comptes dont un agent travaille, et toutes les quatre minutes dès 75 % d'une limite. À 90 %, le propriétaire est prévenu une fois, jusqu'à la
  remise à zéro ; le compte proposé à la place vient de `atboard/moteurs/choix.py`, et rien n'en change tout seul.
- Une relecture pose un worktree détaché dans `/var/tmp`, le temps de relire (trente minutes au plus).
- Une mesure du Lab, si `[lab] actif` : celle d'un programme, lancée depuis la page, tourne dans l'unité `atboard-lab`, quelques minutes au
  plus. Celle d'une page se fait dans le navigateur : ici, rien ne tourne, sauf l'aperçu de la version d'une tâche, préparé comme par « Voir »
  ([lab.md](lab.md)).
- Le compagnon d'une machine jumelée, si `[jumelage] actif` : il tourne là-bas, dans une fenêtre, et appelle la page. Ici, rien de plus que le
  service de la page ([jumelage.md](jumelage.md)). Le navigateur des agents y est lancé par lui, et se ferme avec lui ([navigateur.md](navigateur.md)).
- Un aperçu, si un module du projet en sert : deux unités par commit, celle qui le prépare et celle qui le sert, nommées
  d'après ses douze premiers caractères. Un module qui n'en sert qu'un à la fois lance `atboard-apercu-prep` et
  `atboard-apercu.service`.

### Les aperçus

`atboard apercu <tâche | PR | branche | commit>` est le geste de tous : la page l'appelle, un agent aussi. Une version déjà
servie rend son adresse aussitôt ; sinon elle se prépare, une seule fois quel que soit le nombre de demandes. `--json` rend
`{etat, adresse, sha, etape, libelle, message}`, plus `journal` (la fin de celui d'un échec) et `refus` (`pourquoi`, `quand`, `en_attendant`) quand il y a
lieu ; `adresse` est vide tant que rien n'y répond : relancer la même commande dit où elle en est. `atboard apercu` seul les liste, `atboard apercu stop <version>` en éteint un.

- **Une adresse par commit**, tirée de son sha, dans `127.0.0.0/8` : elle n'en sert jamais un autre. nginx ne relaie qu'une
  adresse qui a son témoin sur le disque ; le témoin naît quand le serveur de cet aperçu y écoute, et part avant lui.
- **Regarder ne change que son navigateur.** « Ouvrir » pose un cookie qui vise un commit ; s'il est éteint, la page le dit,
  sans en montrer un autre.
- **Le conseil** (« regarde l'aperçu ») porte sur le commit exact : ouvrir une version voisine, ou une plus ancienne de la même branche, ne
  l'éteint pas. Un aperçu ouvert par un agent non plus : seule compte l'ouverture par le propriétaire, depuis la page. Rien ne l'exige.
- **Ouvrir et fermer depuis la page** restent au propriétaire, sauf `[acces] role` réglé autrement.
- **Un agent est borné** (`atboard/apercu/bornes.py`) : tant de minutes entre deux aperçus neufs d'une même tâche, tant par 24 heures (`[apercu] agent_delai`,
  `agent_par_jour`), et une version qui a échoué ne repart pas pour lui ; la suivante, si. Une demande est à un agent quand elle est lancée d'une session
  d'agent ou du worktree d'une tâche : cela arrête une méprise, ce n'est pas une barrière. Le geste d'une personne, la branche principale, ce que l'outil
  prépare d'avance et ce qui est déjà ouvert ou construit ne comptent pas. Un refus, d'ici ou du module du projet, tombe avant qu'aucun autre aperçu ne cède
  sa place, et dit quand redemander.
- **D'avance.** À chaque tour, le suivi des PR peut en préparer un, et un seul (`atboard apercu-seul --oui`, `atboard/taches/apercus_seuls.py`) : celui
  d'une PR que son agent a finie et qui change ce qui se voit, si la machine est calme, sans traitement lourd ni autre préparation, et s'il
  reste une place. Chaque version n'y a droit qu'une fois, retenue dans `apercus-seuls.json` : échouée, fermée ou évincée, elle ne revient pas
  seule. Il cède sa place à toute demande, tant que personne ne l'a demandé ni ouvert, et s'éteint quand sa PR avance ou se termine. La page ne
  prévient pas : le bouton « Voir » dit « prête ». Rien ne part tant que le module du
  projet n'a pas déclaré qu'il ne passe par aucun service payant ou limité (`gratuit`, [modules.md](modules.md)). `[apercu] seul` l'éteint.

### Plusieurs projets

Un projet, c'est une installation : ses réglages, son préfixe, son état, ses services, ses minuteurs. Deux façons de la montrer, qui
vivent ensemble sur la même machine :

- **à son adresse** : le projet a son domaine, et sa page est à `https://dev.<domaine>`. Elle a son accès, son mot de passe, son nginx ;
- **chez un autre** : le projet n'a pas de domaine, et se montre dans la page d'un autre par `[page] chez`.

**D'une adresse à l'autre**, rien ne passe, et rien ne se dit : qui entre dans un projet n'a pas à apprendre l'existence des autres.

- Une page ne propose, ne liste et ne nomme aucun projet qui a sa propre adresse, même avec une session. `?projet=<préfixe>` répond alors
  la même chose que pour un préfixe qui n'existe pas (404). Garde l'adresse de chacun dans tes favoris.
- Ni demande, ni donnée, ni session ne passe de l'une à l'autre. Un cookie ne se partage pas entre deux domaines : on se connecte une
  fois à chaque adresse, avec le mot de passe de ce projet-là, et la page de connexion dit d'abord lequel.
- Sans session, `?projet=<préfixe>` répond la même chose que ce préfixe existe ou non, dans la même page comprise.
- Une exception, le relevé de la machine (`/traitements.json`), qui se lit sans session : il répond pour un projet de la même page dont on
  connaît le préfixe, et montre ce qui tourne pour d'autres projets : leurs sessions d'agents par leur nom, leurs traitements lourds par
  leur libellé.
- Ce que le navigateur retient reste à l'adresse où il l'a retenu : [MODE_EMPLOI.md](../MODE_EMPLOI.md), « Donner son adresse à un
  projet », dit quoi.

**Dans une même page**, les projets se parlent par leurs sockets. « Réglages », « Projets » les liste, et mène de l'un à l'autre ;
`atboard/socle/voisins.py` les tire des réglages de `/etc/atboard`, où un fichier qui ne se lit pas ne gêne pas les autres.

- Le navigateur nomme le projet à **chaque** demande (`?projet=<préfixe>`). Rien n'est retenu dans un cookie : deux
  onglets peuvent montrer deux projets, et une action part toujours vers celui qu'on a sous les yeux.
- Le service qui a la page vérifie la session, puis passe la demande telle quelle à la socket de l'autre. Il n'y joint
  que les projets que `/etc/atboard` déclare chez lui. L'autre refait lui-même les trois gardes (origine, session,
  propriétaire), avec les réglages d'accès de la page.
- Ce que les deux partagent sans rien régler, dans une même page ou non : la tranche des agents (son plafond de mémoire vaut pour les
  deux) et la file des traitements lourds. Ce qu'ils peuvent aussi partager : la page, les dossiers des comptes. Rien d'autre, et
  l'installation le vérifie ; elle prévient si leurs deux files ne sont pas la même.
- La version en service du premier doit connaître cette façon de faire : l'installation du second le vérifie aussi, et dit
  de la mettre à jour d'abord.

**Ajouter un projet depuis la page** fait, avec les droits de l'outil, ce que ferait `install.sh` : `gh` clone le dépôt, l'outil
écrit `/etc/atboard/<préfixe>.toml` (les comptes de la page, `capacite = 0`) et lance `installation/installer.py` pour lui. Un échec
retire ce fichier et garde le clone. Le préfixe n'est à aucune installation, présente ou passée : l'état d'un projet retiré reste sous
le sien. Un dépôt dont `.claude` est un lien versionné vers le reste de la machine est refusé. Le retrait lance
`installation/retirer.py`, qui remet tout, services compris, s'il échoue en route. Les deux sont réservés au propriétaire, et refusés à une
page à l'essai. Les comptes ajoutés dans la page (`comptes.json`) valent pour tous ses projets ; celui qui la quitte pour sa propre adresse
en emporte une copie.

### La page, quatre vues et un chemin

Les quatre vues de `page/js/vues.js` sont `travaux`, `projet`, `versions` et `plus` (« Outils »).
La racine et l'ancienne adresse `#accueil` affichent « Travaux ». Une vue vide disparaît de la navigation.
Un compte en lecture seule n'a accès ni à « Projet » ni aux raccourcis des conversations.

- **Une étape de l'historique du navigateur par vue et par fenêtre** (`page/js/parcours.js`). Une fenêtre s'ouvre par `aller(montrer, adresse)` :
  `montrer` la dessine, et la redessine au retour, avec ce qui est vrai à ce moment-là. S'il rend `false`, il n'y a plus rien à montrer, et
  l'étape se saute. Un autre volet de la même fenêtre passe par `remplacer`.
- **La hauteur** se note en quittant une étape et se rend en y revenant : celle de la page, d'une liste qui défile dans sa case, et de la fenêtre.
- **Les adresses** sont dans `FENETRES` (`page/js/adresse.js`). Une adresse ouvre et n'agit jamais ; hors `#ouvrir=`, au propriétaire seul. Un
  fragment n'arrive à aucun serveur.
- **La croix** ferme tout le chemin et rend la vue ; « Retour » ne remonte que d'une étape.

### Les vues, des grilles de widgets

Les widgets sont rangés par `page/js/grille.js` et `page/styles/grille.css`.

| Écran | Largeur | Colonnes |
| --- | --- | --- |
| téléphone | moins de 640 px | 4 |
| tablette | de 640 à 1023 px | 8 |
| ordinateur | 1024 px et plus | 12 |

- Une taille est un nombre de colonnes : grand 4, très grand 8, toute la largeur 12. La hauteur est celle du contenu, arrondie à un nombre
  entier de lignes ; sur un téléphone, elle reste celle du contenu.
- Sur un ordinateur, l'historique défile dans sa case, qui s'arrête au bas de l'écran et se place sous tout le reste (`placer`). Ailleurs, la
  page défile.
- L'arbre est dans l'historique, sur tous les écrans : une colonne (`#arbre`) devant la marge gauche des lignes, aux mêmes hauteurs,
  seule à glisser de côté. Sa largeur est celle du dessin, bornée par `cadrer` (`page/js/arbre.js`) : sur un ordinateur, un bloc de
  quatre colonnes, tant que la liste garde 320 px.
- Le widget `accueil` de « Travaux » indique les livraisons ou la dernière publication et les minutes de CI (`page/js/accueil.js`).
  Le widget `encours` affiche une ligne par tâche (`page/js/cartes.js`). La recherche et « À traiter » filtrent ces lignes localement.
  Quand les blocs occupent toute la largeur, leur hauteur suit le contenu hors du mode de rangement.
- La bande des visualisations est un seul widget, `bandeau` (`page/js/bandeau.js`, `page/styles/bandeau.css`) : ses tuiles défilent de côté, et la
  dernière case, « + », en ajoute. Elle prend toujours deux lignes de la grille. Ce qu'une tuile déroule s'ouvre sous sa rangée, sur
  toute la largeur, et pousse la suite vers le bas. Sans les données, elle ne montre que la machine.
- Le rangement choisi reste dans le navigateur ; le service n'en sait rien. Une entrée qui n'existe plus est écartée à la lecture
  (`planDe`). Celui d'avant les vues, quand tout était sur une page, ne se lit plus.

Ajouter un widget à l'outil :

1. dans `page/index.html`, sa `<section class="widget" data-widget="…" aria-label="…">` avec un `<div class="corps">`, au rang
   qu'il prend d'origine (`plein` en plus, si sa case est une seule carte) ;
2. dans `page/js/grille.js`, sa ligne dans `WIDGETS`, au même rang : son nom, ses tailles, celle d'origine sur chaque écran, et sa vue ;
3. ce qui écrit dans son `.corps`. Vide, sa case disparaît.

Son contenu se règle sur la largeur de sa case (`@container widget (…)`), jamais sur celle de l'écran : le même widget est petit
sur un grand écran, ou large sur un téléphone. Un rangement déjà gardé reçoit le nouveau à sa place d'origine.

Ajouter une sorte de visualisation à la bande : sa ligne dans `VUES` (`page/js/bandeau.js`), avec de qui elle parle, son nom, la fonction qui
écrit sa tuile, et `origine: true` si elle se montre sans qu'on l'ait demandée. Une tuile fait 84 pixels de haut. Ce que la bande ne montre pas ne
se demande pas au service. Le choix et l'ordre restent dans le navigateur, les mêmes sur tous ses écrans.

La charge vient du service de la machine, qui note le processeur et la mémoire toutes les cinq minutes et garde 24 heures
(`atboard/machine/courbe.py`) ; `/traitements.json?courbe=1` la rend seule. Un moment où il ne tournait pas reste un blanc.

### La mémoire du projet

La fenêtre « Mémoire » lit les notes Markdown de la branche principale, telle que GitHub l'a (`atboard/memoire/`), et y pose ce que le propriétaire
confirme.

- **Tout vient de git, rien du disque.** Le service demande la liste des fichiers du commit, puis leur contenu par numéro d'objet. Un chemin reçu
  de la page ne sert qu'à retrouver un nom dans cette liste : `..`, un chemin absolu ou un lien symbolique ne mènent nulle part.
- **Un index par commit**, bâti à la première ouverture et gardé en mémoire. Quand la branche avance, seules les notes changées se relisent. Au
  plus 3000 notes ; une note de plus de 256 Ko se montre dans la liste sans s'ouvrir.
- **Le texte d'une note n'est pas cru** : tout est échappé avant d'être mis en forme, aucune balise n'est interprétée, aucune image n'est chargée.
- **« À vérifier »** relève trois choses, sans rien changer : un chemin cité qu'un commit a retiré (un chemin qui n'a jamais existé est pris
  pour un exemple), un lien dont la cible est absente, une PR dite en brouillon ou ouverte alors que GitHub la donne fusionnée. Une note
  caduque n'est pas vérifiée.
- **Changer une note**, c'est toujours un commit d'un seul fichier, fait dans les objets de git : aucun dossier de travail n'est touché, ni celui
  d'une tâche. Il part par la poussée de « Poser sur main », jamais forcée. Le service redemande la branche à GitHub juste avant : si elle n'est
  plus au commit que la page a montré, rien ne part, la page le dit et compare de nouveau. Avec `[pr] toujours`, rien ne se pose d'ici. Une note
  de plus de 40 Ko, ou qui n'est pas en UTF-8, se change dans le dépôt.
- **Ce que propose une tâche** : seulement ce qu'elle a enregistré dans un commit. Accepter une note la pose seule ; si la branche principale l'a
  changée aussi, les deux changements sont réunis, et s'ils touchent les mêmes lignes elle ne s'accepte pas. Refuser vaut pour cette
  version-là, et ne change rien à la branche de la tâche : la fusionner amènerait la note quand même, et « À vérifier » le dirait.
- **Les décisions d'une tâche finie** viennent de sa fiche de contexte, mot pour mot, pendant trente jours. Aucun agent n'est appelé.
- **Une correction toute prête** ne se propose que si GitHub donne la PR fusionnée et si la phrase ne laisse aucun doute (« la PR #12 est encore en
  brouillon. »). La note corrigée se relit : elle doit dire la même chose de tout le reste.
- **L'origine d'un passage** : son commit (`git blame`), la PR dont la fusion l'a amené, la tâche dont la branche portait cette PR. Ce qui ne se
  retrouve pas ne se dit pas.
- **Les notes épinglées**, dix au plus, vont aux agents : voir « D'un agent à l'autre ».

L'en-tête d'une note est facultatif : `name`, `description`, `type`, `status`, `modified`, entre deux lignes `---`. L'état se lit dans `status` :
terminé (« done », « terminé », « livré »…), caduc (« caduc », « obsolete », « superseded »…), actif sinon.

### Ce que touche une PR

`atboard/impact/` part des fichiers changés et remonte vers ceux qui les utilisent, de proche en proche, dans la version de la PR. Il ne fait que
lire le projet, et seulement par git, comme la mémoire : ni le disque, ni le réseau, ni rien d'exécuté.

- **Un composant** est un paquet (le dossier d'un `package.json`, `pyproject.toml`, `Cargo.toml`, `go.mod`…), sinon un dossier : là où
  aucun paquet ne découpe, le premier étage où le code se partage entre plusieurs (`src/app/ventes`, `src/app/stock`), et le dossier de premier
  niveau s'il ne se partage pas, s'il est de test, ou s'il en ferait plus de quarante. Un manifeste à la racine ne découpe rien. Un module du projet peut les nommer autrement ([modules.md](modules.md)).
- **Lu** : un import de Python, JavaScript, TypeScript, Vue, Svelte ou Rust qui mène à un fichier du dépôt, `paths` d'un `tsconfig.json` et entrées
  d'un `package.json` compris. **Supposé** : un paquet dont l'entrée se construit, un nom trouvé à un seul endroit, un manifeste qui dit
  dépendre d'un autre paquet sans import lu. Un composant est « supposé » quand aucun chemin de liens lus n'y mène, et le détail dit pourquoi.
- **En Rust**, un composant est une caisse, jamais l'espace de travail qui les réunit. Se lisent : `mod`, `#[path]`, `use`, les chemins écrits dans
  le code (`crate::a::b()`) et `include!`. Une autre caisse est lue quand son dossier est dit (`path`, ou l'espace de travail), supposée quand
  seul son nom l'est : elle peut venir d'ailleurs. Ce qu'une macro fabrique, et les conditions `cfg`, ne se suivent pas.
- **Un langage non lu se dit** (Go, Java, PHP…), avec le nombre de fichiers : aucun lien ne se devine. Un import dont le nom se calcule aussi.
- **Les tests** sont ceux qu'un import relie au changement, à travers autant de fichiers qu'il faut. Un test qui lance un programme ou une
  adresse sans l'importer ne se voit pas : « aucun test relié par un import » ne veut pas dire « aucun test ».
- **Un index par commit**, trois en mémoire au plus, un seul pour un très gros dépôt. D'une version à l'autre, un fichier inchangé ne se relit pas, et un import ne se cherche de nouveau
  que si un fichier arrivé ou parti peut changer sa réponse. Au plus 30 000 fichiers de code, 256 Mo en tout, 512 Ko chacun : au-delà, la page le dit.
- **Le calcul se fait à côté**, une PR à la fois. La page reçoit tout de suite ce qui est su et redemande le reste. Ce que touche une PR se garde
  tant que ni sa tête ni son point de départ ne changent.
- **Les contrôles à la main** que le module du projet associe à ces composants se notent à ce moment-là, par version, dans `atboard-etat/controles-main.json`
  (`atboard/pr/a_la_main.py`), avec ce que le propriétaire a coché. C'est la seule chose que l'outil écrit ici.

Ajouter un langage : ce qu'il écrit dans `imports.py`, où cela mène dans `resoudre.py`, ses manifestes dans `paquets.py`. Rust a ses deux
fichiers, `rust.py` et `caisses.py`.

### L'explorateur

`atboard/impact/explorer.py` sert les fichiers d'une branche et ce qu'il y a autour de chacun. Il n'a pas d'index à lui : les fichiers, leur texte et
leur histoire viennent de git par la mémoire du projet, les liens du même index que ce que touche une PR, les notes de celui de la mémoire.

- **Un dossier à la fois** : la page ne reçoit jamais la liste entière. Au plus 500 entrées par dossier, 80 résultats par recherche ; au-delà, elle
  dit combien il en reste. Tout l'écran parle du même commit, celui de la première réponse, même si la branche avance.
- **Ce qu'une branche change** se compte depuis l'endroit où elle a quitté la branche principale. Seul ce qui est enregistré dans un commit compte.
- **Rien n'est exécuté.** Un chemin sert à retrouver un nom dans la liste du commit, et n'est jamais ouvert ; un lien symbolique ne se suit pas. Le
  texte part tel quel et la page l'échappe ; un caractère qui ne se voit pas s'y montre par son code.
- **Un fichier binaire, ou de plus de 512 Ko**, se dit sans s'ouvrir. Une ligne de plus de 2 000 caractères est coupée.
- **Un secret probable attend une confirmation** : d'après le nom (`.env`, `*.pem`, `credentials.json`…), ou le texte (une clé privée, un jeton
  connu, un mot de passe écrit en clair). Le service ne l'envoie pas avant, ni dans le fichier ni dans ce qu'une branche y change. C'est une
  précaution : un secret d'une autre forme peut passer, et un exemple peut poser la question pour rien.
- **Le dessin** ne montre jamais tout le projet : au plus douze composants et leurs vingt-quatre liens les plus forts, puis six voisins de chaque
  côté. Au-delà, les voisins d'un fichier se réunissent par composant, et la liste les donne.
- **Au propriétaire seul**, comme le reste de `impact/`.

### Ce qui attend le propriétaire, pour un autre outil

`/traitements.json` porte `a_decider`, la plus ancienne attente d'abord, et `a_decider_releve`, l'heure du dernier relevé des PR en
secondes. Une liste vide veut dire « rien à faire », sauf si cette heure est `null` (pas encore relevé) ou ancienne (GitHub ne répond pas) :

```json
[{"genre": "question", "tache": "trier-la-liste", "titre": "Trier la liste", "pr": null, "depuis": 1767600000, "lien": "https://dev.example.org/#ouvrir=trier-la-liste"}]
```

`genre` vaut :

- `pr` : elle est prête à décider ;
- `essai` : (sauf `[pr] validation = false`) un brouillon dont le travail est fini, à essayer puis à valider ;
- `question` : un agent en pose une, ou demande une autorisation ;
- `livraison` : une mise en production attend ton accord. Une tâche de livraison le demande, celle que lance la fenêtre « Livraison » ; ou, si
  `tache` est `null`, le module du projet a tout préparé et l'accord se donne dans cette fenêtre.

`reserves` n'est là que s'il y a lieu : ce que personne n'a vérifié, en trois mots chacun (`["pas relue", "pas essayée"]`). Le nom d'un contrôle de
livraison n'y est pas redit.

`conseil` n'est là que s'il y a lieu : `"aperçu conseillé"`, sur une PR qui change ce qui se voit et dont l'aperçu n'a pas été ouvert. Elle est
prête quand même.

Une mise à jour simplement possible n'y est pas : elle n'attend personne. Cette adresse se lit **sans session** : jamais le texte d'une
question, d'une consigne ni d'une conversation. Une seule règle décide de ce qui attend (`atboard/pr/decider.py`) : la page, Discord et ce
relevé disent la même chose.

Une question d'agent se lit dans cet ordre : celle que Claude Code tient ouverte (`atboard/conversations/attentes.py`) ; celle que l'agent a posée par `atboard
demander`, gardée dans sa fiche de contexte jusqu'à la prochaine parole du propriétaire ; pour une livraison, l'état « attend l'accord » du
registre ; à défaut seulement, la dernière phrase de son message, si c'est une question.

### Ce qui a été vérifié

`atboard/pr/controles.py` tient la règle : une ligne par contrôle, et un seul des six états, `reussi`, `echoue`, `declare`, `non_fait`, `a_refaire`,
`en_cours`. Rien ne s'y garde. Chaque état se lit là où il est déjà : GitHub pour la CI, le dossier des relectures, la validation du
propriétaire, le registre des livraisons.

- `atboard/contexte/constats.py` y ajoute ce que la fiche de contexte a gardé : ses tests en nombres, jamais ses mots.
- `atboard/livraison/controles.py` réunit les contrôles notés d'une livraison et ceux des PR qu'elle porte, une ligne par contrôle, à son pire
  état. Une tâche finie garde la liste de sa PR (`atboard-etat/contextes/<tâche>/`) : la livraison la relit telle qu'elle était à la fusion.
- `atboard/pr/a_la_main.py` y ajoute ceux qu'aucun programme ne fait : « pas fait » tant que le propriétaire ne les a pas cochés pour ce commit.
- Un contrôle sans objet n'y est pas : aucune remarque, pas de ligne « Corrections ».
- `reserve` est le manque en trois mots. Les cartes, l'accueil et Discord ne montrent que cela ; les fenêtres montrent la liste entière.

### D'un agent à l'autre

Un agent d'un autre compte ne lit pas la conversation du précédent : la sienne commence par un texte que l'outil compose
(`atboard/contexte/passation.py`), et que la page montre mot pour mot avant l'envoi. Dans l'ordre :

1. la tâche, sa branche, sa PR, et les règles de l'outil ;
2. `<chantier>`, si elle en a un : la fiche de son chantier, 4 000 caractères au plus, et le nom de douze autres de ses tâches ;
3. `<notes>` : les notes que le propriétaire a épinglées dans « Mémoire », telles qu'elles sont sur la branche principale : 4 000 caractères au plus
   par note, 8 000 en tout. Ce qui ne tient pas est coupé, avec le chemin où lire la suite ;
4. `<fiche>` : sa fiche de contexte, 6 000 caractères au plus ; les décisions et les contraintes cèdent leur place en dernier ;
5. `<git>` : les commits de la branche, ce qui n'est pas poussé, ce qui n'est pas commité (rien pour une discussion) ;
6. `<echanges>` : la consigne de départ, les réponses du propriétaire aux questions à choix, les douze derniers échanges.

Les fichiers de règles du projet (`[projet] regles`) n'y sont pas recopiés : Claude Code lit les siens de lui-même, et l'outil dit aux autres
agents de les lire tous, au départ d'une tâche comme à une reprise. La page les montre à côté, tels qu'ils sont au commit de la tâche,
ou sur la branche principale pour une discussion (`atboard/contexte/regles.py`), avec le premier message qu'a reçu l'agent en place (`atboard/conversations/recu.py`).

Un agent qui commence une tâche reçoit aussi `<chantier>` et `<notes>`, après sa consigne. Une conversation qui continue ne les reçoit pas de nouveau, ni une
session ouverte depuis l'app Claude.

Un bloc vide n'y est pas. La fiche ne coûte que les phrases qu'un agent y note : rien n'est résumé par un autre modèle.

Ce qui s'est dit se copie, à mesure, des journaux de tous les comptes vers `atboard-etat/contextes/<tâche>/echanges.jsonl` : quand un autre agent prend la
suite, quand la page remonte plus haut, quand le worktree s'en va, et chaque nuit. Claude Code efface ses propres journaux après quelque
temps ; la copie, elle, n'a que les bornes dites plus bas. D'un sous-agent, elle garde la mission et la conclusion, jamais le fil. Un nom de tâche déjà pris par une copie n'est pas redonné.

### Le parcours d'une tâche

Rien ne se choisit au départ : `atboard/taches/parcours.py` déduit le parcours de ce que l'agent a produit, chaque fois que la page le demande.

| Parcours | À quoi il se reconnaît | Ses étapes |
| --- | --- | --- |
| Question ou analyse | l'agent a rendu la main, sans commit, sans PR et sans fichier changé | réponse rendue → archivage |
| Petit changement | des fichiers changés ou des commits, sans PR | travail à commiter → changement prêt → posé sur la branche principale |
| Développement | une PR ouverte, ou des commits dans un projet qui passe toujours par une PR (`[pr] toujours`) | essai → validation → CI (ou tests) → fusion → livraison |

Au travail et sans rien de produit, une tâche n'a pas encore de parcours, et la carte le dit. Chaque tâche porte l'étape en cours, la suivante et
le geste attendu du propriétaire ; une question ou une autorisation que demande l'agent passe avant l'étape.

**Une question répondue s'archive seule**, `[taches] menage` jours après le dernier mot (`atboard archiver`, à chaque tour du suivi ;
`atboard/taches/repondues.py`). Elle reste au moindre doute : agent au travail, question posée au propriétaire, fichier modifié, commit à elle,
échanges pas encore copiés. Avant de retirer son worktree, l'outil range ses fichiers joints et ses images à côté de sa fiche.

**Une tâche dont tout est dans la branche principale se range seule** (`atboard/taches/finies.py`, à chaque tour du suivi aussi) : elle quitte « En cours »
dès que la preuve est là, et son worktree s'en va après dix minutes de silence, par le même chemin que « Terminer ». La preuve se lit sur la machine
(`atboard/pr/acquis.py`), avec ce que le tour a déjà relevé de GitHub : sa PR est fusionnée, ou celle qu'elle a rejointe ; son commit est la tête d'une PR
fusionnée, même si l'agent a changé de branche ; ou une fusion d'essai dans la branche principale n'y change rien. Au moindre doute rien ne part, et sa
ligne, dans « Finies », dit ce qui la retient et le geste qui la libère : agent au travail, fichier pas commité, commit introuvable ailleurs, question ou
message en attente. Une tâche de livraison dont la livraison est faite, mais dont un commit n'est pas sur la branche principale, y passe aussi :
« Livrée, notes à poser », et « Ta décision » propose de les poser. Rien ne se pose sans ce geste.

**Un message rouvre une question archivée** (`atboard rouvrir <tâche> --consigne "…"`, ou la page) : son worktree repart de la branche principale, au même endroit et
sous le même nom, ses fichiers joints reviennent, et l'agent reprend sa conversation si son programme l'a gardée, sinon ses échanges lui sont
transmis comme à un autre agent. Si la réouverture échoue, elle reste archivée. Une tâche finie par sa PR ne se rouvre pas : sa suite est
une tâche neuve.

### Une discussion, en lecture seule

`atboard discuter`, ou « Discuter » dans la page, ouvre une session d'agent sans branche ni worktree. Elle a un dossier vide,
`.claude/discussions/<nom>/`, dans la copie principale du projet : c'est lui qui la distingue. Toute session qui s'y lance, la première comme une
reprise ou un changement d'agent, reçoit les options de lecture seule de son programme (`atboard/moteurs/lecture.py`) :

- **Claude Code** : `--tools Read,Grep,Glob,AskUserQuestion`, `--disallowedTools "mcp__*"`, `--strict-mcp-config`. Aucun outil n'écrit ni ne lance
  de commande ; il n'y a donc rien à autoriser par erreur ;
- **Codex** : `--sandbox read-only`, et ses connecteurs retirés, car ils tournent hors de ce bac à sable ;
- **Vibe** : `--enabled-tools read_file` et `grep` ; **Antigravity** : la seule permission `read_file(*)`, l'écriture, les commandes et les
  connecteurs refusés. D'après leur documentation ;
- **un agent déclaré** : refusé avant de commencer.

Un sous-agent ne peut rien de plus. Claude Code et Vibe n'ont plus l'outil qui en lance, et une compétence de Claude Code qui s'exécute à part n'a
que les mêmes outils. Ceux de Codex restent dans le bac à sable, même quand leur rôle demande un accès complet : les deux ont été essayés. Ceux
d'Antigravity ont les droits de l'agent qui les lance, d'après sa documentation. « Passer la main à… », le conseil de compte et le message sur un
quota qui s'épuise n'y proposent qu'un compte que l'outil sait tenir en lecture seule.

Son nom, son compte, sa copie et sa fiche sont ceux d'une tâche, au même endroit. L'archiver ferme sa session, marque sa fiche et retire le dossier vide. Un message la rouvre, comme une
question répondue (« Le parcours d'une tâche »).

### nginx

Avec `install.sh --nginx`, l'outil pose `/etc/nginx/sites-available/atboard.conf` et son lien dans `sites-enabled`
(ou `/etc/nginx/conf.d/atboard.conf`), après `nginx -t`, et ne se dit faite qu'une fois ses
ports ouverts (`installation/ecoute.py`). nginx fait ce que le service ne peut pas faire :

- n'ouvrir la page qu'aux réseaux de `[page] reseaux`, sur le port 443 ;
- rediriger le port 80 vers https, sauf `/.well-known/acme-challenge/`, servi depuis `/var/www/html` pour le
  renouvellement d'un certificat ;
- servir l'app du projet, s'il y en a une (`[apercu] main`), à une **autre origine**, sur le port de `[apercu] port` ;
- freiner les essais de mot de passe par appareil, et montrer une page de secours quand le service ne répond pas.

Ses journaux : `/var/log/nginx/atboard.access.log` et `/var/log/nginx/atboard.error.log`.

## Ce que l'outil écrit

### À l'installation

| Où | Quoi |
| --- | --- |
| `/usr/local/lib/atboard-dev/<date>-<version>/` | une version de l'outil ; les trois dernières sont gardées |
| `/usr/local/lib/atboard-dev/courant` | le lien vers la version en service |
| `/usr/local/bin/atboard` | la commande, un lien vers la version en service |
| `/usr/local/libexec/atboard/` | les lanceurs des services |
| `/etc/systemd/system/atboard-*` | les unités |
| `/etc/systemd/system/agents.slice.d/atboard.conf` | le plafond de mémoire de tous les agents, si `[charge] memoire` en demande un |
| `/var/lib/atboard-taches/` (0700) | le dossier d'état |
| `/var/lib/atboard-discord/` (0700) | l'état des automatismes de Discord |
| le dossier de `[projet] worktrees` | s'il n'existe pas encore |

Et dans le dépôt du projet, sans écraser ce qui s'y trouve :

- deux crochets de Claude Code, `WorktreeCreate` et `WorktreeRemove`, dans `.claude/settings.json`, là où ce programme sert ou pourrait
  servir, et nulle part ailleurs ; si ce fichier est versionné par le projet, l'outil n'y touche pas et les écrit dans
  `.claude/settings.local.json` ;
- le crochet git `pre-push` : depuis le worktree d'une tâche, il refuse de pousser `main`. Il remet aussi en brouillon une PR validée dont
  la poussée change le contenu (`atboard/pr/pousser.py`), avant que rien ne parte ; il n'arrête jamais une poussée pour cela. Le suivi des PR
  le réécrit quand une nouvelle version le change. Un crochet que l'outil n'a pas posé n'est jamais touché.

### En service

Presque tout est dans le dossier d'état, `/var/lib/atboard-taches/`. Les modules du projet peuvent y écrire aussi : ce que l'outil y ajoute depuis la
0.7.1 va donc dans `atboard-etat/`, un dossier qui n'est qu'à lui.


| Fichier ou dossier | Ce qu'il garde |
| --- | --- |
| `taches/<nom>.json` | la fiche d'une tâche : sa consigne (500 caractères), son compte, son titre |
| `departs/`, `brouillons/` | une tâche entre sa demande et son premier message ; les brouillons de la page |
| `comptes.json` | les comptes ajoutés ou réglés dans la page (connecteur, dossier, nom, sigle, modèle et réflexion par défaut), le nom de ceux qu'elle a retirés ; jamais un identifiant |
| `agents/<compte>/` | les conversations des agents autres que Claude Code, sous la forme des siennes |
| `serveurs-eteints/<compte>` | un fichier vide : le serveur des sessions de l'app de ce compte est éteint, au choix du propriétaire |
| `projets.json` | où en est le dernier projet ajouté ou retiré |
| `mise-a-jour.json` | où en est la dernière mise à jour de l'outil |
| `mise-a-jour-par-pr.json` | la dernière PR de mise à jour préparée, ou pourquoi elle ne l'a pas été |
| `livraison.json` | la dernière mise à jour préparée : son commit, ce qui part, ce qui reste |
| `atboard-etat/livraisons.json` | le registre des livraisons : pour chacune, ses composants, version, commit réellement livré, dates, accord, contrôles, résultat, retour en arrière, identité de ce qui a été déployé ; les 300 dernières, les autres dans `livraisons-anciennes.jsonl` |
| `atboard-etat/livraisons/` (0700) | le journal technique des 50 dernières livraisons qui en ont un : ses étapes et ce qu'ont écrit ses commandes, sans ce qui ressemble à un secret ; fichiers en 0600, environ 600 Ko chacun |
| `atboard-etat/controles-main.json` | les contrôles à la main que demande chaque version d'une PR, et ceux que le propriétaire a cochés |
| `jointes/<tâche>/` | les fichiers joints aux messages |
| `atboard-etat/contextes/<tâche>/` (0700) | gardés après le worktree : sa fiche de contexte (`fiche.json`), la copie de ses échanges (`echanges.jsonl`), où en est cette copie (`lus.json`) ; pour une tâche archivée sans PR, ses fichiers joints et ses images (`jointes/`, `images/`), 500 Mo en tout ; fichiers en 0600. 2 Mo d'échanges par tâche, 200 Mo en tout : la première demande et les plus récents restent, puis les plus vieilles tâches finies perdent les leurs |
| `atboard-etat/contextes/.chantiers/<id>/fiche.json` (0700) | un chantier : son nom, ses tâches, et sa fiche, sous la même forme que celle d'une tâche |
| `captures/<tâche>/` | les images d'une tâche, si un module du projet en prend |
| `relecture/` | les relectures de chaque PR, leurs demandes, les points écartés, les relecteurs en pause |
| `suivi.json` | où en était chaque PR au dernier tour du suivi |
| `atboard-etat/tests.json` | où passent les tests des PR, choisi dans la page : le lieu du projet, celui des PR qui ont le leur, et les machines associées (leur nom ssh et ce que la dernière vérification a vu, jamais une clé) |
| `atboard-etat/tests/` (0700) | les tests passés ailleurs que chez GitHub, un fichier par commit : le lieu, l'heure, la commande, l'issue ; et leur journal. Les 100 derniers |
| `atboard-etat/jumelage.json` (0600) | si le jumelage a servi : les machines jumelées, ce qu'elles disent d'elles, leur journal, l'empreinte de leur jeton et celle du code ouvert, jamais l'un ni l'autre ; dans l'état du projet qui a l'adresse |
| `atboard-etat/navigateur/` (0700) | si un agent s'est servi du navigateur d'une machine jumelée : le travail en cours, vingt images et trois traces au plus, un jour ; effacé avec la machine |
| `atboard-etat/minutes.json` | le dernier relevé des minutes de CI du compte GitHub, et le mois où l'alerte est partie |
| `atboard-etat/ci-refus.json` | pour chaque contrôle en échec, si GitHub l'a vraiment lancé, et sinon pourquoi (plus de minutes, paiement refusé) ; les 1000 derniers |
| `validees.json` | le commit validé de chaque PR et ceux qui n'y ont rien changé, si son aperçu avait été ouvert, si l'agent a été averti d'un échec de sa CI |
| `a_decider.json` | ce qui attend le propriétaire, tel que le sert `/traitements.json` ; jamais le texte d'une question |
| `jetons/` | le relevé de la consommation (`journaux.json`, `resume.json`) |
| `ajustes.json` | ce que le propriétaire a réglé dans la page plutôt que dans le fichier de réglages |
| `atboard-etat/memoire.json` | les dossiers de notes choisis dans la page (sans eux, ceux qui portent un nom habituel), les épingles, les versions refusées, les tâches dont les décisions sont tranchées, la tâche de chaque commit posé depuis « Mémoire » |
| `atboard-etat/quotas.json` | ce qu'il reste à chaque compte au dernier relevé, et les limites dont le propriétaire a déjà été prévenu |
| `seuils.json` | par tâche : l'alerte déjà donnée, l'arrêt en cours, ce que le propriétaire a accordé |
| `lab/` | si le Lab est allumé : ses relevés (`releves/`), ses profils (`profils/`), ses sessions (`sessions/`), les références choisies, la file des demandes, l'accord d'un appareil prêt (son empreinte) |
| `traitements.jsonl` | les traitements lourds finis, une ligne chacun |
| `charge.json` | le processeur et la mémoire de la machine sur 24 heures, un point toutes les cinq minutes |
| `sessions.json` | les sessions ouvertes sur la page : l'empreinte de leur jeton, leur fin (celles d'un essai restent à côté de ses réglages) |
| `apercus-durees.json` | ce qu'ont mis les dernières préparations d'aperçu, celles qui construisent à part |
| `atboard-etat/apercus-seuls.json` | les versions dont l'aperçu a déjà été préparé d'avance |
| `atboard-etat/apercus-agents.json` (0600) | les aperçus neufs demandés par des agents en 24 heures, et les versions qui ont échoué, avec la fin de leur journal ; les 300 dernières |
| `apercus-ouverts.json`, `rendu-declare.json` | les commits dont le propriétaire a ouvert l'aperçu ; ce qu'un agent a déclaré « ne se voit pas » |
| `installation*.json` | où en est l'installation que décrit le dépôt du projet (`[outil]`) |
| `logs/<nom>.preparation.log` | le journal de la préparation d'un worktree |
| `*.lock`, `sync-main.alerte` | des verrous, et l'alerte déjà donnée |

Ailleurs :

- `/etc/atboard/atboard.acces` (0600) : l'empreinte du mot de passe de la page, jamais le mot de passe ;
- `/run/atboard-taches/` : le tmux caché, et sous `attentes/` une fiche et une socket par question ou autorisation en
  attente ;
- `/run/atboard-rc/` : un tmux par compte, pour les sessions ouvertes depuis l'app Claude ;
- `/run/lock/atboard-heavy.lock` et son voisin `.holder` : le verrou des traitements lourds, le même pour tous les projets de la machine. Quand
  `[charge] lourds` en laisse passer plusieurs, `atboard-heavy-2.lock` et la suite, et `atboard-heavy.queue`, où ceux qui attendent
  gardent leur ordre ; `atboard-heavy-court.lock` et `atboard-heavy-court.queue` sont la place et la file des commandes courtes
  ([MODE_EMPLOI.md](../MODE_EMPLOI.md)) ;
- `/run/atboard-mise-a-jour.lock` : une seule mise à jour de l'outil à la fois, pour toutes les installations de la machine ;
- `/var/lib/atboard-discord/` : `journal.jsonl`, les points quotidiens, la dernière relecture de nuit ; les identifiants des messages
  à tenir à jour (`fils.json`, `questions.json`) ; ce qui attend le prochain point (`point.jsonl`), et quand le dernier est parti
  (`point.json`).

Ce qui est sous `/run` disparaît au redémarrage de la machine.

### Dans le dépôt du projet et sur GitHub

- Un worktree et une branche `tache/<nom>` par tâche, partie d'`origin/main`. La branche n'a pas `origin/main` pour
  amont : un `git push` nu ne vise jamais `main`.
- Sur GitHub, par `gh` et avec **ton** compte : la fusion d'une PR (en un commit, `--squash`, ou en gardant ceux de sa branche : `[pr] fusion`) à ton geste ; un
  commentaire de relecture par PR, mis à jour ; les étiquettes `relecture:ok` et `relecture:bloquant`, que l'outil crée
  au besoin ; le retrait d'une étiquette `relire:<relecteur>` une fois la demande prise. Sauf `[pr] validation = false` : le
  passage d'une PR en prête, à ton geste, et son retour en brouillon quand l'agent pousse un changement.
- Une branche `release/<date>-<commit>` quand tu prépares une mise à jour partielle : la production actuelle, plus les PR choisies,
  recopiées par `git merge-tree` sans toucher à aucun dossier de travail.
- Une branche `mise-a-jour-atboard-<version>` et sa PR, quand ton dépôt fixe la version de l'outil (`[outil] fichier_version`) et que tu
  touches « Mettre à jour ». Un seul commit, un seul fichier, fait dans les objets de git : aucun dossier de travail ne bouge. Avant de
  pousser, l'outil redemande à GitHub quel commit porte l'étiquette de la version, et refuse si ce n'est pas celui que la page montrait. Une
  version plus récente ajoute un commit à la même PR, sans forcer la poussée. La fusion et l'installation restent tes gestes.
- Sur `main`, l'outil n'écrit qu'à ton geste : la fusion d'une PR, une note que tu confirmes dans « Mémoire », et « Poser sur main », qui y pousse en un commit le travail d'une tâche
  sans PR (`git merge-tree` encore, une poussée jamais forcée) et supprime la branche de cette tâche sur GitHub du même geste.
  Avec `[pr] toujours`, la fusion d'une PR est la seule voie : le service refuse « Poser sur main », pour une note aussi.
- Les autres commits et poussées, et l'ouverture des autres PR, sont faits par l'agent, dans sa session.

## Ce que l'outil lit de Claude Code

Cette première version pilote Claude Code **par son terminal** et lit ses fichiers. Aucun de ces formats n'est une
interface promise : ils peuvent changer d'une version de Claude Code à l'autre. C'est pourquoi l'outil est essayé
avec des versions précises (`installation/COMPATIBILITE`), et pourquoi l'installation prévient quand celles de la
machine diffèrent.

| Ce qu'il lit | Où | Pour quoi faire |
| --- | --- | --- |
| le journal d'une conversation | `<dossier du compte>/projects/<worktree>/*.jsonl` | messages, état, jetons |
| les journaux des sous-agents | à côté du journal, sous `subagents/` ; effacés au bout de deux jours environ | ce qu'ils font, leur conclusion, leur durée, leurs jetons. Ensuite, le journal dit encore comment ils ont fini, et la copie leur conclusion |
| la fiche d'une session | `<dossier du compte>/sessions/<pid>.json` | quelle session tourne, sur quel compte |
| deux réglages, et eux seuls | `<dossier du compte>/settings.json` | la fenêtre de contexte, par modèle |
| le quota gardé en cache | le fichier `.claude.json` du compte | en secours, si la demande échoue |
| l'écran du terminal | le tmux caché | la saisie, un dialogue ouvert |

Le « dossier du compte » est celui de `[comptes.<nom>] dossier`. Une ligne de journal inconnue ou illisible est
passée : elle ne casse rien, mais ce qu'elle disait manque à la page.

Ce que l'outil **fait** à Claude Code :

- il le lance (`claude -w <nom> --remote-control <nom> …`, puis `claude --continue` pour reprendre) ;
- il tape dans son terminal : un message, la touche Échap pour l'interrompre, l'écran `/model` pour changer de modèle. Devant un dialogue
  qu'il ne connaît pas, il ne tape rien. Un panneau ouvert à côté de la conversation n'en est pas un : la saisie reste libre, et si le
  panneau a pris le clavier, Échap le lui rend sans rien fermer ;
- il répond à ses questions et à ses demandes d'autorisation par le crochet `PermissionRequest`, que Claude Code
  prévoit pour cela ;
- il lui demande ses limites par `claude -p /usage`.

Ce que l'outil **ne fait jamais** : lire, copier ou écrire un identifiant de Claude Code, de Codex ou de `gh`. Il dit
seulement à Claude Code quel dossier prendre (`CLAUDE_CONFIG_DIR`), et retire `ANTHROPIC_API_KEY` de l'environnement
des sessions qu'il lance. Du fichier `.claude.json`, il ne retient que le quota. Le seul secret qu'il lit est le jeton
du bot Discord, si tu en as posé un (`[discord] env`).

## Ce que l'outil fait des autres agents

`atboard session-agent` est la session d'une tâche confiée à l'un d'eux : Codex, Vibe, Antigravity, ou un agent déclaré. Elle vit dans le tmux caché, lance le programme pour
chaque message, traduit ce qu'il écrit, et range la conversation dans l'état de l'outil. Les messages qui attendent leur tour y sont
aussi, chacun avec son modèle : une session coupée les laisse à la suivante. Arrêter l'agent arrête ce programme et
tout ce qu'il avait lancé.

| Programme | Comment il est lancé | Son compte | Ce que l'outil en lit |
| --- | --- | --- | --- |
| Codex | `codex exec --json`, puis `resume <fil>` | `CODEX_HOME` | ses journaux (jetons), ses modèles, ses limites (`codex app-server`) |
| Vibe | `vibe -p … --output streaming`, puis `--resume` | `VIBE_HOME` | ce qu'il écrit et son bilan ; si `.env` existe, jamais ce qu'il contient |
| Antigravity | `agy -p … --output-format stream-json`, puis `--conversation` | `HOME` | ce qu'il écrit |
| un agent déclaré | `commencer`, puis `reprendre`, tels que tu les écris | `variable` (défaut `HOME`) | ce qu'il écrit, pris pour sa réponse |

De leurs **sous-agents** et de leurs **étapes**, chaque connecteur remplit la même description (`atboard/moteurs/faits.py`) avec ce que son
programme dit, et rien d'autre : la page n'affiche pas ce qui manque.

| Programme | Ses sous-agents | Ses étapes |
| --- | --- | --- |
| Claude Code | mission, état, dernières actions, conclusion, durée, jetons, conversation entière | sa liste de tâches, quand il en tient une (ses modèles récents n'en tiennent plus d'eux-mêmes) |
| Codex | les mêmes, lus dans le journal qu'il tient de chacun (`<compte>/sessions`). Leur consigne y est chiffrée : la mission est le nom que l'agent leur a donné | son plan ; il ne dit que « fait » ou « pas fait », la première pas faite passe pour en cours |
| Vibe | mission, état, conclusion (son outil `task`) | sa liste (son outil `todo`) |
| Antigravity | mission et sorte, à leur lancement ; ni leur fin ni leur conclusion | non |
| un agent déclaré | ce qu'un module en lit (`modules.lecture`, [modules.md](modules.md)) ; rien sans lui | de même |

Personne n'est là pour répondre à une autorisation : `autonomie = "prudente"` (le défaut) prend le mode de chaque programme qui
juge lui-même et refuse ce qui est risqué ; `"totale"` lève ses gardes. Ce qu'un agent déclaré a le droit de faire est dans ses
arguments. Une relecture les lance en lecture seule. Vibe, Antigravity et un agent déclaré n'ont été essayés que devant de faux
programmes, les deux premiers d'après leur documentation.

## La version de l'outil

Une version est une étiquette `vX.Y.Z` du dépôt de l'outil. `install.sh` note dans ce qu'il pose d'où cela vient (`source.json` : le dépôt, le
commit, le numéro ; « 0.2.0+3 » : trois commits après la 0.2.0). Une fois par heure, et quand on ouvre le volet « Version », le service de la
page compare ce commit à l'étiquette la plus haute, par `gh`. Rien d'autre n'en part, et rien ne se met à jour seul, sauf réglage contraire. Les nouveautés que
liste ce volet sont les notes de chaque « release » de GitHub, lues quand on l'ouvre.

**« Mettre à jour »** (`atboard/outil/miseajour.py`) est au propriétaire seul, et ne prend que la dernière version, celle que la page a
montrée. Dans une unité à part, il clone l'étiquette par `gh` dans un dossier temporaire, vérifie que le clone est au commit que GitHub
annonce pour elle, puis lance son `install.sh` avec les réglages de cette installation, sans `--nginx`. Le clone de la première installation ne
sert pas. Aucune commande ne le fait depuis un terminal ou la session d'un agent : `atboard mettre-a-jour` refuse hors de cette unité.

**Seule** (`[outil] automatique`, éteint par défaut ; `atboard/versions/automatique.py`) : un fil du service de la page regarde cinq minutes après
son démarrage, et lance ce même geste. Ensuite, chaque minute, il demande à GitHub si les étiquettes ont changé (`If-None-Match` : une réponse
« 304 » ne compte pas dans le quota), et ne regarde vraiment que si c'est le cas, ou au bout d'un quart d'heure. Une installation qui publie
elle-même la version de l'outil regarde aussitôt. La fiche du dernier (`mise-a-jour.json`) dit ce qui a déjà eu son
tour : une version ratée attend un jour, une version posée ne se repose pas. Rien ne part pendant qu'un projet s'ajoute, ni tant que le
dépôt du projet a des changements à installer.

Plusieurs installations d'une même machine la voient donc ensemble : elles s'installent l'une après l'autre, derrière un verrou commun.

## La mise à jour du projet

« Mise à jour », dans le repère collé au-dessus de l'historique, compare `main` à ce que le projet a en service. S'il a un module qui dit ses `livraisons`,
c'est le commit en production, et la suite est la fenêtre « Livraison » (`atboard/versions/livrer.py`) ; une livraison en route
s'y dit à la place du compte. Sinon, c'est sa dernière étiquette `vX.Y.Z`, demandée à GitHub toutes les cinq minutes tant qu'une page est ouverte, si le compte de la machine peut pousser dans le dépôt.

**« Publier »** (`atboard/versions/publication.py`) crée alors une « release » de GitHub par `gh`, avec le compte de la machine : l'étiquette,
sur le commit de `main` que la page a montré, et les titres de ce qu'elle emporte, relus d'abord par `[pr] controle`. Tout est redemandé à
GitHub au moment du geste : le droit de pousser, le numéro, le commit, les tests de `main`. Un contrôle sauté est vert ; un passage créé mais
pas commencé est en cours, comme, pendant deux minutes, un contrôle attendu (`[pr] ci_requise`) que GitHub n'a pas encore créé. Le projet de
l'outil publie ainsi ses propres versions, que chaque installation voit ensuite dans son volet « Version ».

## Une livraison, de l'accord au rangement

Une livraison est une opération, pas une tâche de développement. Chaque préparation en ouvre une dans le registre d'Atboard
(`atboard/livraison/registre.py`), hors du dépôt du projet : une note restée sur une branche ne change donc rien à ce que la page sait. L'agent,
un script ou le module du projet la tient à jour par `atboard livraison noter` ; `atboard livraison liste` la relit. Ce que le projet dit de
son côté est croisé avec elle, et la règle est écrite dans [modules.md](modules.md) : dans le doute, rien n'est affirmé.

- **Ses états** : en préparation, attend l'accord, en cours, réussie, échouée, revenue en arrière, ou en partie livrée quand une partie seulement
  de ses composants l'est. Une préparation neuve remplace celle qui n'était pas partie.
- **Sa tâche**, s'il y a un agent, reste visible tant qu'elle existe : posée sur le commit exact à livrer (HEAD détaché), elle garde sa branche,
  son nom et sa question.
- **Son rangement** : à chaque tour du suivi, `atboard livraison ranger --oui` retire la tâche d'une livraison réussie sur tous ses composants, dix
  minutes après le dernier échange. Elle reste s'il y a un fichier non commité, un commit jamais poussé, un commit poussé mais pas sur la
  branche principale, une PR ouverte ou une question sans réponse ; la fenêtre dit alors pourquoi, et propose le geste. La livraison, elle, ne
  quitte pas le registre ; la fiche de contexte et les échanges de sa tâche restent dans `atboard-etat/contextes/<tâche>/`, comme ceux de toute tâche finie.

**Revenir à la version d'avant**, si le module du projet sait le faire, est une opération de plus dans le registre, avec son accord et son résultat
(`atboard/livraison/retour.py`, `atboard/versions/revenir.py`). « D'avant » se déduit de ce qui a tourné, rejoué dans l'ordre : remettre une version efface celles d'après, un second
retour recule donc encore. L'accord vaut pour deux commits précis, celui qui tourne et celui qui revient, et un quart d'heure. Une bascule ou un autre retour en route sur ce
composant l'arrête, sauf si l'on n'en a plus de nouvelles depuis une heure. Rien n'y dépend de GitHub.

**Le journal technique** (`atboard/livraison/journal.py`) s'écrit à mesure, à côté du registre. La page redemande toutes les deux secondes ce qui s'est ajouté, tant que la livraison est
en route. Les caractères qui commandent un terminal s'en vont, et ce qui ressemble à un secret est masqué ligne par ligne avant d'être écrit
(`atboard/socle/secret.py`). Ce masque ne suffit pas : il ne connaît que des formes courantes.

**Fusionné n'est pas livré.** La page compare chaque commit de la branche principale à ce qui tourne (`atboard/livraison/contenu.py`) et le dit là où
se lit une PR finie : sa ligne d'historique (« #12 à livrer », « #12 livrée »), son commit, sa carte, et la liste des tâches finies. Avec plusieurs
composants, chacun est nommé : « En production sur api ; pas encore sur site ». Un composant dont le commit livré n'est pas connu se dit inconnu,
sans taire les autres. Un projet qui publie des versions au lieu de livrer lit « publié » ou « pas encore publié », d'après l'étiquette de la
dernière. Une PR que le dépôt d'ici n'a pas encore reçue ne dit rien.

## Défaire une installation

Un projet ajouté depuis la page se retire d'où il vient (`atboard projet retirer`). Pour un autre,
`ATBOARD_CONFIG=/etc/atboard/<nom>.toml python3 installation/retirer.py --a-blanc` dit ce qui partirait, et la même commande sans
`--a-blanc` le fait : ses services, ses unités, sa commande et ses crochets s'en vont, ses réglages sont mis de côté.
L'installation qui a la page d'autres projets ne se retire qu'après eux.

Il n'existe pas de désinstallation complète. Ce qu'il faut retirer est ce que ce document vient de nommer :
arrêter et désactiver les unités `atboard-*`, puis retirer leurs fichiers, le plafond des agents, le lien de la commande, le dossier des
versions, les lanceurs, la configuration de nginx, les deux dossiers d'état et, dans le dépôt du projet, les deux
crochets de Claude Code et le crochet `pre-push`. Les worktrees et les branches des tâches restent où ils sont : c'est
à toi de les garder ou de les retirer.
