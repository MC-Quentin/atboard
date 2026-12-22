# Comment Atboard fonctionne

Ce document dit ce qui tourne sur la machine, ce que l'outil y écrit, et ce qu'il lit de Claude Code. Il sert à
comprendre une installation, à la surveiller, et à savoir quoi retirer si on la défait.

Les noms d'unités et de dossiers portent le préfixe de l'installation. Ils sont écrits ici pour le préfixe par
défaut, `atboard`.

## Le principe

Atboard n'est pas un agent, et il n'en contient pas. Il fait travailler des programmes officiels, installés et
connectés par toi :

- **Claude Code** (`claude`) : chaque tâche est une session de ce programme, lancée dans un terminal caché (tmux),
  dans un worktree du dépôt du projet, avec le compte que tu as connecté toi-même ;
- **GitHub CLI** (`gh`) : les PR, leur CI, leurs étiquettes et la fusion passent par lui ;
- **Codex** (`codex`), facultatif : il relit des PR, en lecture seule.

Le trajet d'un geste fait sur la page :

```text
navigateur ──https──> nginx ──socket Unix──> service de la page ──> commande `atboard`
                                                                      ├─> tmux caché ──> Claude Code
                                                                      ├─> git (worktrees, branches)
                                                                      └─> gh (PR, CI, fusion)
```

Dans l'autre sens, l'outil **lit** : les journaux que Claude Code écrit, l'écran de son terminal, le dépôt git, et ce
que `gh` répond.

## Ce qui tourne

L'installation pose dix-sept fichiers d'unités dans `/etc/systemd/system/`. En v0.1, toutes tournent en root.

### Trois services permanents

| Unité | Ce qu'elle fait |
| --- | --- |
| `atboard-versions.service` | la page : elle la sert, calcule ses données, reçoit ses actions |
| `atboard-traitements.service` | le relevé de la machine : mémoire, charge, tâches et traitements en cours |
| `atboard-rc@<compte>.service` | un par compte (sauf `capacite = 0`) : les sessions ouvertes depuis l'app Claude |

- Les deux premiers écoutent chacun sur une socket Unix (`/run/atboard-versions/page.sock`,
  `/run/atboard-traitements/page.sock`), ouverte au seul groupe de nginx. Ils vivent **hors** de la tranche des
  agents, avec un petit plafond de mémoire (300 Mo et 150 Mo) : ils doivent répondre quand les agents saturent la
  machine. Pour répondre, le relevé ne lit que `/proc` et les cgroups ; ce qu'il sait de la CI de GitHub est relevé à
  part, par `gh`, une fois par minute au plus.
- `atboard-rc@<compte>.service` lance le serveur Remote Control de Claude Code (`claude remote-control`) dans un tmux
  caché. Une session ouverte depuis l'app Claude part alors dans son propre worktree. `[comptes.<nom>] capacite`
  dit combien il en ouvre à la fois.

### Quatre minuteurs activés à l'installation

| Minuteur | Rythme | Ce qu'il lance |
| --- | --- | --- |
| `atboard-sync-main.timer` | 2 min | `atboard sync-main` : l'arbre principal du projet suit `origin/main` |
| `atboard-suivi-pr.timer` | 3 min | le suivi des PR : leurs événements, une relecture demandée, les fermetures |
| `atboard-jetons.timer` | 2 min | `atboard jetons` : ce que chaque compte et chaque tâche ont consommé |
| `atboard-menage.timer` | 04:30 | `atboard menage --oui` : retire les worktrees devenus inutiles |

Deux précisions, parce qu'elles touchent à ton dépôt :

- **`sync-main`** n'utilise jamais `rebase`, `stash` ni `reset`. Il avance l'arbre principal quand il n'a qu'à suivre.
  Si l'arbre principal a des commits à lui pendant que `origin/main` a avancé, il **fusionne `origin/main` puis pousse
  `main`**. Si git refuse (un fichier modifié sur place), il réessaie au tour suivant et le signale une fois. Si git
  travaille en fait dans un autre dossier (un `core.worktree` resté dans la configuration du dépôt), il le dit et ne
  touche à rien ; l'installation s'arrête de même.
- **`suivi-pr`** ferme la conversation d'une tâche dont la PR est fusionnée, dès que son agent attend. Il lance au
  plus une relecture par tour, et seulement si elle a été demandée.

### Trois minuteurs posés, pas activés

| Minuteur | Heure | Ce qu'il ferait |
| --- | --- | --- |
| `atboard-brief.timer` | 07:00 | le point quotidien du projet, dans Discord |
| `atboard-bilan.timer` | 18:00 | le bilan du jour des tâches et des PR, dans Discord |
| `atboard-relecture.timer` | 01:30 | la relecture, par Codex, des commits arrivés sur `main` sans PR |

Ils parlent dans Discord ou dépensent le quota de Codex : c'est à toi de les activer
(`systemctl enable --now atboard-brief.timer`). Sans salon ou sans jeton, ils ne font rien.

### Ce qui se lance à la demande

Ces unités naissent d'un geste et disparaissent quand elles ont fini.

- Le **tmux caché des tâches** (`/run/atboard-taches/tmux.sock`) : une fenêtre par tâche lancée par `atboard tache` ou
  reprise par `atboard reprendre`. Il vit dans la tranche des agents (`agents.slice`).
- Ce que la page fait faire passe par la commande `atboard`, dans une unité passagère : `atboard-lance-…`,
  `atboard-reprise-…`, `atboard-clore-…`, `atboard-installation`.
- Les quotas sont demandés au programme de chaque compte, dans une unité `atboard-quota-<compte>`, au plus toutes les
  dix minutes et sans dépenser de jeton.
- Une relecture pose un worktree détaché dans `/var/tmp`, le temps de relire (trente minutes au plus).
- Un module du projet qui sert un aperçu lance `atboard-apercu-prep` et `atboard-apercu.service`.

### Plusieurs projets

Un projet, c'est une installation : ses réglages, son préfixe, son état, ses services, ses minuteurs. Une seule a la page.
Une autre s'y montre par `[page] chez`, et le nom du projet, dans l'en-tête, devient un menu.

- Le navigateur nomme le projet à **chaque** demande (`?projet=<préfixe>`). Rien n'est retenu dans un cookie : deux
  onglets peuvent montrer deux projets, et une action part toujours vers celui qu'on a sous les yeux.
- Le service qui a la page passe la demande telle quelle à la socket de l'autre (`atboard/socle/voisins.py`). Il n'y joint
  que les projets que `/etc/atboard` déclare chez lui. L'autre refait lui-même les trois gardes (origine, session,
  propriétaire), avec les réglages d'accès de la page.
- Ce que les deux peuvent partager : la page, la tranche des agents (son plafond de mémoire vaut alors pour les deux), le
  verrou des traitements lourds, les dossiers des comptes. Rien d'autre, et l'installation le vérifie.
- La version en service du premier doit connaître cette façon de faire : l'installation du second le vérifie aussi, et dit
  de la mettre à jour d'abord.

### La page, une grille de widgets

Tout ce que la page montre hors des fiches tient dans des widgets, rangés par `page/js/grille.js` et `page/styles/grille.css`.

| Écran | Largeur | Colonnes |
| --- | --- | --- |
| téléphone | moins de 640 px | 4 |
| tablette | de 640 à 1023 px | 8 |
| ordinateur | 1024 px et plus | 12 |

- Une taille est un nombre de colonnes : petit 1, moyen 2, grand 4, très grand 8. La hauteur est celle du contenu, arrondie à un nombre
  entier de lignes ; sur un téléphone, elle reste celle du contenu.
- Sur un ordinateur, les tâches et l'historique défilent dans leur case, qui s'arrête au bas de l'écran. Ailleurs, la page défile.
- Les carrés (un par compte, puis la machine) sont des widgets comme les autres, ajoutés selon l'installation. D'origine ils
  sont quatre par rangée ; s'il en reste moins de quatre, ils s'élargissent pour la remplir. Ce qu'un carré déroule s'ouvre
  sous sa rangée et pousse la suite vers le bas.
- Le rangement choisi reste dans le navigateur ; le service n'en sait rien.

Ajouter un widget à l'outil :

1. dans `page/index.html`, sa `<section class="widget" data-widget="…" aria-label="…">` avec un `<div class="corps">`, au rang
   qu'il prend d'origine (`plein` en plus, si sa case est une seule carte) ;
2. dans `page/js/grille.js`, sa ligne dans `WIDGETS`, au même rang : son nom, ses tailles, celle d'origine sur chaque écran ;
3. ce qui écrit dans son `.corps`. Vide, sa case disparaît.

Son contenu se règle sur la largeur de sa case (`@container widget (…)`), jamais sur celle de l'écran : le même widget est petit
sur un grand écran, ou large sur un téléphone. Un rangement déjà gardé reçoit le nouveau à sa place d'origine.

### nginx

Avec `install.sh --nginx`, l'outil pose `/etc/nginx/sites-available/atboard.conf` et son lien dans `sites-enabled`
(ou `/etc/nginx/conf.d/atboard.conf`), après `nginx -t`. nginx fait ce que le service ne peut pas faire :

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
| `/var/lib/atboard-taches/` (0700) | le dossier d'état |
| `/var/lib/atboard-discord/` (0700) | l'état des automatismes de Discord |
| le dossier de `[projet] worktrees` | s'il n'existe pas encore |

Et dans le dépôt du projet, sans écraser ce qui s'y trouve :

- deux crochets de Claude Code, `WorktreeCreate` et `WorktreeRemove`, dans `.claude/settings.json` ; si ce fichier est
  versionné par le projet, l'outil n'y touche pas et les écrit dans `.claude/settings.local.json` ;
- le crochet git `pre-push` : depuis le worktree d'une tâche, il refuse de pousser `main`.

### En service

Presque tout est dans le dossier d'état, `/var/lib/atboard-taches/` :

| Fichier ou dossier | Ce qu'il garde |
| --- | --- |
| `taches/<nom>.json` | la fiche d'une tâche : sa consigne (500 caractères), son compte, son titre |
| `departs/`, `brouillons/` | une tâche entre sa demande et son premier message ; les brouillons de la page |
| `jointes/<tâche>/` | les fichiers joints aux messages |
| `captures/<tâche>/` | les images d'une tâche, si un module du projet en prend |
| `relecture/` | les relectures de chaque PR, leurs demandes, les relecteurs en pause |
| `suivi.json` | où en était chaque PR au dernier tour du suivi |
| `jetons/` | le relevé de la consommation (`journaux.json`, `resume.json`) |
| `traitements.jsonl` | les traitements lourds finis, une ligne chacun |
| `sessions.json` | les sessions ouvertes sur la page : l'empreinte de leur jeton, leur fin |
| `apercus-ouverts.json`, `rendu-declare.json` | les aperçus ouverts ; ce qu'un agent a déclaré « ne se voit pas » |
| `installation*.json` | où en est l'installation que décrit le dépôt du projet (`[outil]`) |
| `logs/<nom>.preparation.log` | le journal de la préparation d'un worktree |
| `*.lock`, `sync-main.alerte` | des verrous, et l'alerte déjà donnée |

Ailleurs :

- `/etc/atboard/atboard.acces` (0600) : l'empreinte du mot de passe de la page, jamais le mot de passe ;
- `/run/atboard-taches/` : le tmux caché, et sous `attentes/` une fiche et une socket par question ou autorisation en
  attente ;
- `/run/atboard-rc/` : un tmux par compte, pour les sessions ouvertes depuis l'app Claude ;
- `/run/lock/atboard-heavy.lock` et son voisin `.holder` : le verrou des traitements lourds
  ([MODE_EMPLOI.md](../MODE_EMPLOI.md)) ;
- `/var/lib/atboard-discord/` : `journal.jsonl`, les points quotidiens, la dernière relecture de nuit.

Ce qui est sous `/run` disparaît au redémarrage de la machine.

### Dans le dépôt du projet et sur GitHub

- Un worktree et une branche `tache/<nom>` par tâche, partie d'`origin/main`. La branche n'a pas `origin/main` pour
  amont : un `git push` nu ne vise jamais `main`.
- Sur GitHub, par `gh` et avec **ton** compte : la fusion d'une PR (en un commit, `--squash`) à ton geste ; un
  commentaire de relecture par PR, mis à jour ; les étiquettes `relecture:ok` et `relecture:bloquant`, que l'outil crée
  au besoin ; le retrait d'une étiquette `relire:<relecteur>` une fois la demande prise.
- Les commits, les poussées et l'ouverture des PR sont faits par l'agent, dans sa session.

## Ce que l'outil lit de Claude Code

Cette première version pilote Claude Code **par son terminal** et lit ses fichiers. Aucun de ces formats n'est une
interface promise : ils peuvent changer d'une version de Claude Code à l'autre. C'est pourquoi l'outil est essayé
avec des versions précises (`installation/COMPATIBILITE`), et pourquoi l'installation prévient quand celles de la
machine diffèrent.

| Ce qu'il lit | Où | Pour quoi faire |
| --- | --- | --- |
| le journal d'une conversation | `<dossier du compte>/projects/<worktree>/*.jsonl` | messages, état, jetons |
| les journaux des sous-agents | à côté du journal, sous `subagents/` | ce qu'ils font, s'ils ont fini |
| la fiche d'une session | `<dossier du compte>/sessions/<pid>.json` | quelle session tourne, sur quel compte |
| deux réglages, et eux seuls | `<dossier du compte>/settings.json` | la fenêtre de contexte, par modèle |
| le quota gardé en cache | le fichier `.claude.json` du compte | en secours, si la demande échoue |
| l'écran du terminal | le tmux caché | la saisie, un dialogue ouvert |

Le « dossier du compte » est celui de `[comptes.<nom>] dossier`. Une ligne de journal inconnue ou illisible est
passée : elle ne casse rien, mais ce qu'elle disait manque à la page.

Ce que l'outil **fait** à Claude Code :

- il le lance (`claude -w <nom> --remote-control <nom> …`, puis `claude --continue` pour reprendre) ;
- il tape dans son terminal : un message, la touche Échap pour l'interrompre, l'écran `/model` pour changer de modèle ;
- il répond à ses questions et à ses demandes d'autorisation par le crochet `PermissionRequest`, que Claude Code
  prévoit pour cela ;
- il lui demande ses limites par `claude -p /usage`.

Ce que l'outil **ne fait jamais** : lire, copier ou écrire un identifiant de Claude Code, de Codex ou de `gh`. Il dit
seulement à Claude Code quel dossier prendre (`CLAUDE_CONFIG_DIR`), et retire `ANTHROPIC_API_KEY` de l'environnement
des sessions qu'il lance. Du fichier `.claude.json`, il ne retient que le quota. Le seul secret qu'il lit est le jeton
du bot Discord, si tu en as posé un (`[discord] env`).

De Codex, s'il est actif, l'outil lit les journaux de `<domicile>/.codex/sessions` (les jetons) et demande le quota
à son programme (`codex app-server`). Une relecture le lance en lecture seule (`codex exec --sandbox read-only`).

## Défaire une installation

Il n'existe pas encore de commande de désinstallation. Ce qu'il faut retirer est ce que ce document vient de nommer :
arrêter et désactiver les unités `atboard-*`, puis retirer leurs fichiers, le lien de la commande, le dossier des
versions, les lanceurs, la configuration de nginx, les deux dossiers d'état et, dans le dépôt du projet, les deux
crochets de Claude Code et le crochet `pre-push`. Les worktrees et les branches des tâches restent où ils sont : c'est
à toi de les garder ou de les retirer.
