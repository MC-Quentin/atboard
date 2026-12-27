# Le Lab : mesurer ce que consomme ton logiciel

Le Lab lance de courtes mesures sur le logiciel de ton projet, une page web ou un programme, et dit ce qu'il consomme :
processeur, mémoire, disque, réseau, fluidité, chargement. Tu gardes un œil dessus, et un agent peut vérifier son travail avant
et après. Il ne connaît ni ton métier, ni ton framework : ce qui est propre à ton projet s'y ajoute de l'extérieur
([modules.md](modules.md), « Le Lab »).

Il est **facultatif et éteint par défaut**. Éteint, il ne montre rien, ne sert aucune adresse, et la page ne charge aucun de ses
fichiers.

## L'allumer

Dans la page, « Réglages », « Projets » : tout de suite, sans rien redémarrer. Ou dans les réglages de l'installation
([reglages.md](reglages.md), section `[lab]`), où se déclare aussi ce qui se mesure ; redémarre alors le service de la page :

```toml
[lab]
actif = true

[lab.cibles.api]            # un service de systemd
genre = "service"
unite = "mon-api.service"

[lab.cibles.base]           # un conteneur de Docker, par son nom
genre = "conteneur"
nom = "mon-projet-base"

[lab.cibles.atelier]        # des processus, reconnus à leur ligne de commande (une expression régulière), et leurs enfants
genre = "processus"
motif = "^python3 .*atelier\\.py"

[lab.cibles.tri]            # une commande : elle est relancée pendant tout le passage
genre = "commande"
commande = ["python3", "outil/tri.py", "--tout"]

[lab.budgets]               # ce que tu ne veux pas dépasser ; du plus général au plus précis
"memoire" = 500
"api.repos.processeur" = 5
```

La page web du projet est une cible toute faite, `app`, dès qu'Atboard la sert (`[apercu] main`). Une page précise en est une
autre : `genre = "page"`, `chemin = "/recherche"`.

## Mesurer

Une mesure est courte : une chauffe qui ne compte pas, puis quelques passages de 10 à 60 secondes. Le relevé garde chaque passage,
leur médiane, et leur étendue (le plus haut moins le plus bas), qui est le bruit de la mesure.

| Scénario | Pour | Ce qui se passe |
| --- | --- | --- |
| `repos` | une page, un programme | personne n'y touche : que consomme-t-il quand même ? |
| `usage` | une page, un programme | tu t'en sers normalement pendant les passages |
| `chargement` | une page | elle se recharge à chaque passage, cache du navigateur gardé ; la première fois ne compte pas |
| `execution` | une commande | elle est relancée tant que dure le passage, au moins une fois ; 60 secondes au plus par exécution |

### Une page, sur ton appareil

Les chiffres de rendu d'une machine sans écran ne valent pas ceux d'un vrai appareil. C'est donc ton navigateur, sur ton téléphone
ou ton ordinateur, qui mesure. Il lui faut une petite sonde, que ton app charge **en développement seulement**, avant ses propres
scripts :

```html
<script src="/__vue/lab/sonde.js" defer></script>
```

Ensuite, touche la fiole dans l'en-tête de la page d'Atboard, choisis l'app et un scénario, « Lancer », puis « Ouvrir l'app ». L'app
montre un petit bandeau ; « Commencer » lance la mesure, « Arrêter » (ou la touche Échap) la coupe à tout moment.

- La sonde ne fait rien sans mesure demandée : une seule question au service quand la page s'ouvre ou redevient visible, aucun
  minuteur. Sur un appareil que tu as dit prêt à mesurer (plus bas), elle redemande toutes les cinq secondes, jamais pendant une mesure.
- Pendant un passage, une page qui passe en arrière-plan est ralentie par le navigateur, et un doigt posé n'est plus du repos : le
  passage est refait, trois fois au plus.
- Un serveur de développement ne sert pas ce que reçoivent tes visiteurs (rien n'est réuni ni réduit). Compare une version à une
  autre dans les mêmes conditions ; n'en tire pas la vitesse de ton site en production.

Plusieurs mesures demandées font la queue, une à la fois.

**Une app servie ailleurs** ne marche pas dans cette version : la sonde parle au service par l'adresse de l'app, que nginx relaie
sous `/__vue/`, et c'est ce passage qui porte la session et vérifie l'origine. Il faudrait une adresse qui accepte une autre origine
(CORS), et un jeton remis à la main sur l'appareil, puisque la session de l'outil n'y entre pas.

### La version d'une tâche

Lancée dans le worktree d'une tâche, la mesure d'une page vise **le commit de cette tâche** ; `--main` vise main. Il faut un projet qui a des
aperçus ([modules.md](modules.md)), et un aperçu qui charge la sonde, lui aussi.

- Le commit doit être poussé, et rien ne doit rester à commiter : sinon la commande refuse et dit quoi faire.
- L'aperçu se prépare s'il manque, par le chemin de « Voir » : mêmes limites, même bac à sable. Il ne se prépare d'avance que si son tour
  approche, pour ne pas prendre la place d'un autre ; sinon, quand tu l'ouvres.
- La mesure ne se propose qu'au navigateur qui regarde ce commit, d'après nginx. Elle commence par recharger la page : ce qui est mesuré est
  bien cette version, même si l'onglet était ouvert avant. Le relevé porte le commit.
- Hors d'une tâche, `mesurer` prend la version que regarde l'appareil, comme avant ; `suite` vise main.

### La suite rapide

`atboard lab suite [cible]` joue plusieurs scénarios courts en une demande et un accord : au chargement, au repos, puis ceux que les modules
du projet y mettent. `[lab] suite` en choisit d'autres. Chaque scénario part d'un chargement neuf. Le tout tient en **trois minutes environ
par version**, chauffe comprise : trop longue, la suite passe à trois passages, puis à des passages de dix secondes, puis laisse les derniers
scénarios de côté en le disant. Un scénario qui n'a pas pu se mesurer n'arrête pas les autres.

`--comparer` la joue sur main puis sur la tâche, **sur le même appareil**, et rend le verdict de « Comparer » (plus bas), scénario par scénario.
Une suite déjà faite se reprend si elle a moins de deux heures, le même commit, les mêmes scénarios et le même appareil ; `--refaire` n'en
reprend aucune. La commande se relance donc telle quelle, autant qu'il faut.

Ce qu'il faut savoir en lisant ce verdict : main sort du serveur de développement, la tâche de son aperçu. Si ton projet ne les construit pas
pareil (l'un réduit et réuni, l'autre non), une part de l'écart vient de là, et le bilan le rappelle. Et si main a avancé depuis le départ de la
tâche, l'écart compte aussi ce que la tâche n'a pas encore : le bilan le dit.

### Ce que tu touches

La demande d'un agent se voit en tête de la page d'Atboard et dans la fenêtre du Lab : la tâche, la version, la durée. « Ouvrir » mène cet
appareil à la bonne version, « Commencer » lance la suite. La page qu'un agent te donne, `https://dev.<domaine>/#lab`, ouvre cette fenêtre.

**« Cet appareil est prêt à mesurer »** donne ton accord pour une heure (`[lab] accord`, ou « Réglages », « Projets »), à un appareil à la fois. Les demandes s'y enchaînent
alors sans autre toucher, d'une version à l'autre, tant que l'app reste à l'écran, qui ne s'éteint pas. Chacune s'annonce cinq secondes avant.
« Arrêter », dans le bandeau ou dans la page, y met fin, comme refuser ou arrêter une mesure. Un scénario qu'il faut jouer à la main attend
toujours « Commencer ».

### La file

Une mesure de page à la fois ; les autres attendent leur tour, et la commande dit leur rang. En sortent seules : celle d'une tâche arrêtée, d'un
commit remplacé par un plus récent, d'un aperçu qui n'a pas pu se préparer. Main demandée par deux tâches ne se mesure qu'une fois.
`atboard lab arreter`, dans une tâche, ne retire que les siennes.

### Un programme de la machine

« Lancer » dans la page, ou `atboard lab mesurer <cible>`. Une seule mesure à la fois sur la machine. Si elle est déjà chargée au
départ, le relevé le dit : ses chiffres valent moins.

Une commande est relancée jusqu'à la fin du passage, qui rend la médiane de ses exécutions : lancée trois fois de suite, une commande
d'un dixième de seconde ne verrait pas la machine ralentir l'instant d'après. La toute première ne compte pas. Une commande qui rend
autre chose que 0 arrête la mesure.

## La commande

```text
atboard lab cibles                         ce qui se mesure, et avec quels scénarios
atboard lab mesurer <cible> [--scenario S] [--duree s] [--passages N] [--etiquette T] [--attendre s] [--main]
atboard lab suite [cible] [--main] [--comparer] [--refaire] [--etiquette T] [--attendre s]
atboard lab comparer <avant> <après>       un relevé se dit par son identifiant, « dernier », ou « reference »
atboard lab liste [--cible C]
atboard lab voir <relevé>
atboard lab reference <relevé>             celui auquel comparer les suivants (même cible, même scénario, même appareil)
atboard lab arreter
```

`--json` sur chacune. Les codes de sortie :

| Code | Ce qu'il dit |
| --- | --- |
| 0 | fait ; pour `comparer` et `suite --comparer` : rien de moins bien |
| 1 | échec : le message dit pourquoi (Lab éteint, cible arrêtée, commande en erreur) |
| 2 | mauvais usage |
| 3 | il faut le propriétaire : la mesure d'une page est demandée, le message dit quoi lui dire et quelle adresse ouvrir |
| 4 | une autre mesure est en cours : pour un programme seulement, les pages font la queue |
| 5 | `comparer`, `suite --comparer` : au moins une mesure est moins bien |
| 6 | `comparer`, `suite --comparer` : ces relevés ne se comparent pas, et pourquoi |

Un agent qui vérifie ce que son travail change à l'app, une fois fini, commité et poussé, et jamais après chaque retouche :

```bash
atboard lab suite --comparer --attendre 1800   # en tâche de fond : dit d'abord quoi demander au propriétaire, puis rend le verdict
```

Quand le Lab est allumé, la consigne de chaque tâche le lui dit. Et pour un programme de la machine :

```bash
atboard lab mesurer tri --etiquette avant     # avant de rien changer
atboard lab mesurer tri --etiquette apres     # la même commande, dans son worktree
atboard lab comparer reference dernier
```

Une commande se lance dans le worktree d'où l'agent appelle, sinon dans l'arbre principal ; le relevé note le commit, et s'il y
avait des changements non commités. Un service, un conteneur ou des processus sont ceux qui tournent : le Lab ne sait pas quelle
version c'est, et ne l'invente pas (`--etiquette` sert à le dire).

## Comparer

« Mieux » et « moins bien » demandent que l'écart des médianes dépasse **à la fois** le bruit (la plus grande des deux étendues) et un
plancher propre à la mesure. Sinon : « pas de différence nette ». Avec un seul passage, il n'y a pas de bruit connu, donc pas de
verdict.

Ne se comparent pas, et la réponse dit pourquoi : deux cibles, deux scénarios, deux durées, deux appareils, deux versions du
navigateur, deux largeurs de fenêtre, deux pages, une cible dont la définition a changé. Une mesure dont la source diffère d'un
relevé à l'autre est laissée de côté. Un relevé `usage` dépend de ce que tu as fait : la comparaison le rappelle, sauf si un scénario
joue les gestes à ta place.

Les planchers sont des choix de l'outil, pas des normes ; ils sont dans `atboard/lab/metriques.py`.

## Juger

Une mesure n'est jugée que par un repère public ou par un budget de ton projet. Sans l'un ni l'autre, son chiffre se montre, sans
avis. Aucune note globale.

| Mesure | Bon | Mauvais | Source |
| --- | --- | --- | --- |
| LCP | 2,5 s au plus | plus de 4 s | <https://web.dev/articles/lcp> |
| INP | 200 ms au plus | plus de 500 ms | <https://web.dev/articles/inp> |
| CLS | 0,1 au plus | plus de 0,25 | <https://web.dev/articles/cls> |
| TTFB | 0,8 s au plus | plus de 1,8 s | <https://web.dev/articles/ttfb> |
| FCP | 1,8 s au plus | plus de 3 s | <https://web.dev/articles/fcp> |

Ces repères se lisent d'ordinaire sur trois quarts des visites réelles ; ici, c'est un appareil, le tien, en développement.

Un budget l'emporte sur un repère. Il s'écrit `"<mesure>"`, `"<cible>.<mesure>"` ou `"<cible>.<scénario>.<mesure>"` : le plus précis
gagne. C'est un maximum, ou un minimum pour ce qui est mieux quand c'est haut (la cadence).

## D'où vient chaque chiffre

Une mesure qui manque s'écrit « absent », avec la raison, jamais zéro.

### Dans un navigateur

D'après la documentation de MDN (<https://developer.mozilla.org>) et ses tables de compatibilité, lues en décembre 2026. Edge suit
Chrome ; sur iPhone, tous les navigateurs suivent Safari.

| Mesure | Source | Chrome | Firefox | Safari |
| --- | --- | --- | --- | --- |
| `cadence`, `image_p95`, `images_longues` | l'intervalle entre deux images (`requestAnimationFrame`) | oui | oui | oui |
| `images_app` | les images que l'app demande elle-même | oui | oui | oui |
| `animations` | `document.getAnimations()`, à la fin du passage | oui | oui | oui |
| `fil_bloque`, `taches_longues` | `longtask` : les tâches de 50 ms et plus | 58 | non | non |
| `inp` | `event`, avec `interactionId` | 96 | 144 | 26.2 |
| `ttfb` | `navigation`, `responseStart` | 57 | 58 | 15 |
| `fcp` | `paint` | oui | oui | oui |
| `lcp` | `largest-contentful-paint` | 77 | 122 | 26.2 |
| `cls` | `layout-shift` | 77 | non | non |
| `memoire_js` | `performance.memory` | oui | non | non |
| `requetes`, `octets`… | `resource`, `transferSize` | 54 | 45 | 16.4 |
| `elements` | les éléments du DOM, à la fin du passage | oui | oui | oui |
| `pression` | Compute Pressure, source `cpu` | 125, ordinateur | non | non |

Ce qu'il faut en savoir :

- **Aucun navigateur ne dit à une page l'usage du processeur en pourcentage, ni celui de la carte graphique.** La `pression` est un
  état de toute la machine, en quatre crans ; le Lab dit la part du temps passée dans les deux plus hauts. Pour la carte graphique,
  ton app peut chronométrer elle-même son dessin, là où le navigateur le permet, et donner le résultat au Lab.
- **`fil_bloque` est un minimum** : le navigateur ne signale que les tâches de 50 ms et plus.
- **La cadence ne se mesure pas au repos** : la compter réveille la page à chaque image, et fausserait ce qu'on cherche. Au repos,
  `images_app` dit si l'app redessine sans raison.
- **`inp`** : le navigateur arrondit à 8 ms et ne signale rien sous 16 ms. Seuls un clic, un toucher et une touche comptent, pas le
  défilement. Sans geste, ou si chacun a eu sa réponse en moins de 16 ms : absent, et la raison le dit.
- **`memoire_js`** n'est pas normalisée et ne compte que le JavaScript, à peu près. Sers-t'en pour comparer, pas comme une vérité.
- **`octets`** : une réponse d'un autre site ne dit sa taille que s'il l'accepte (`Timing-Allow-Origin`) ; le relevé dit combien se
  taisent. Une réponse tirée du cache compte pour zéro octet, à raison. Ce qui passe par un WebSocket n'y paraît pas.
- **Une page chargée en arrière-plan** n'a pas de FCP ni de LCP qui vaillent : absents.

### Sur la machine

| Mesure | Service, conteneur (cgroup v2) | Processus, commande (`/proc`) |
| --- | --- | --- |
| `processeur` | `cpu.stat`, `usage_usec` ; 100 % = un cœur | `stat` : temps des processus et de leurs enfants finis |
| `memoire`, `memoire_pic` | `memory.current` moins `inactive_file`, comme `docker stats` | `statm` : résident moins partagé |
| `lectures`, `ecritures` | `io.stat` : ce qui va vraiment au disque | `io` : de même |
| `reseau_recu`, `reseau_envoye` | voir plus bas | absent |
| `processus` | `cgroup.procs`, sous-groupes compris | ceux du groupe |
| `carte_graphique` | toute la machine : `gpu_busy_percent` (AMD) ou `nvidia-smi` | de même |

- **Le réseau** : le noyau ne le compte pas par cgroup. Un conteneur qui a son propre réseau a ses compteurs (`/proc/<pid>/net/dev`).
  Un service ne les a que si son unité demande `IPAccounting=yes`. Sinon : absent.
- **`memoire`** se lit plusieurs fois par passage ; un pic plus bref que l'intervalle peut passer entre deux lectures.
- **Une commande** donne `duree`, `temps_processeur`, `lu` et `ecrit` pour une exécution, tels que le noyau les compte à sa fin
  (`wait4`), plutôt que des débits.
- **`carte_graphique`** n'a été essayée sur aucune vraie carte : la machine où le Lab a été écrit n'en a pas.

La documentation du noyau : <https://docs.kernel.org/admin-guide/cgroup-v2.html> et <https://docs.kernel.org/filesystems/proc.html>.

## Ce que mesurer coûte

Le relevé porte le coût de la mesure elle-même (`cout`) :

- **un programme** : le temps processeur que prend le Lab, en part d'un cœur ;
- **une page** : le temps passé dans le code de la sonde, en part du fil principal. Hors du repos, compter les images oblige en plus le
  navigateur à en préparer une à chaque rafraîchissement ; ce coût-là, une page ne sait pas le mesurer.

## Le relevé

Un fichier JSON par relevé, dans l'état de l'installation (`lab/releves/`). Les `[lab] garder` derniers sont gardés, et les
références. `v` est le numéro du format : un lecteur qui ne le connaît pas ne devine pas.

```json
{
  "v": 1,
  "id": "20260105-090000-3fa9",
  "t": 1767603600,
  "cible": "api", "genre": "service", "scenario": "repos", "empreinte": "5c1e0a9b72d4",
  "etiquette": "avant",
  "version": {"commit": null, "modifie": false, "vue": ""},
  "protocole": {"chauffe": 5, "duree": 15, "passages": 3},
  "conditions": {"appareil": "machine", "nom": "Machine", "coeurs": 4, "memoire_mo": 7939},
  "avertissements": ["machine chargée au départ (processeur)"],
  "mesures": {
    "processeur": {"valeur": 2.1, "min": 1.9, "max": 2.4, "passages": [1.9, 2.1, 2.4], "titre": "Processeur",
                   "unite": "%", "sens": "moins", "source": "cgroup, cpu.stat"}
  },
  "absents": {"reseau_recu": "l'unité ne compte pas son réseau (IPAccounting=yes)"},
  "poids": [{"de": "memoire", "nom": "node", "valeur": 182.4, "unite": "Mo", "part": 91}],
  "cout": {"valeur": 0.1, "unite": "% d'un cœur"}
}
```

- `sens` dit de quel côté c'est mieux : `moins`, `plus`, ou vide (la mesure ne se juge pas).
- `conditions`, pour une page : l'appareil (un numéro tiré au hasard, gardé par le navigateur), le système, le navigateur et sa
  version, la largeur et la densité de l'écran, et `page`, le chemin sans ses paramètres, où un morceau qui porte un chiffre devient
  `:id`.
- `poids` : ce qui pèse le plus dans la cible, par nom de programme, jamais ses arguments.

## Ce qui protège

La page mesurée et le code mesuré ne sont pas de confiance.

- **Un relevé reçu est refait clé par clé** : des mesures connues, des nombres dans leurs bornes, des raisons prises dans une liste.
  Aucun texte de la page, aucune adresse avec ses paramètres, aucun compte, aucune position n'y entre. Le reste est écarté.
- **La page ne lance jamais une commande** : elle nomme une cible déclarée dans les réglages ou par un module du projet, et rien
  d'autre.
- **Une mesure, un jeton** : tiré au hasard, donné à l'appareil qui commence, valable le temps de la mesure et pour un seul relevé.
  Seule son empreinte est gardée. Dans une suite, chaque scénario a le sien.
- **Changer de version, et dire un appareil prêt, se font depuis la page d'Atboard seule.** Le code d'un aperçu n'a aucun droit sur son origine :
  il ne peut ni donner cet accord, ni le prolonger, ni choisir une version. La sonde d'un appareil prêt ne fait que ramener à la page
  (`#lab=suite`), qui n'ouvre alors qu'une demande de la file, et tant que l'accord tient. Un aperçu malveillant pourrait y ramener aussi : il
  n'obtiendrait que la mesure suivante, plus tôt. L'app, elle, peut toujours mettre fin à l'accord.
- **L'accord est un cookie** que le code d'une page ne lit pas ; il n'en reste sur la machine que l'empreinte et l'heure de fin. Il ne remplace
  aucune garde : sans la session du propriétaire, il ne vaut rien.
- **Les gardes sont celles de l'outil** : la session, l'origine, et le propriétaire pour tout, lecture comprise. Aux autres comptes,
  la sonde se tait.
- Le code d'un aperçu peut mentir sur ses propres chiffres : c'est lui qui se mesure. Le relevé note que c'était un aperçu, et son
  commit, d'après nginx et non d'après lui.
