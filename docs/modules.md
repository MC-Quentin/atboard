# Écrire un module pour ton projet

Atboard ne sait rien de ton projet : ni comment on le construit, ni comment on le sert, ni ce qu'une version veut dire
chez toi. Ce qu'il te faut en plus, tu l'écris dans un **module** : un paquet Python de ton dépôt, que l'outil charge
sans le connaître.

Un module peut :

- ajouter une commande `atboard <nom>` ;
- compléter les données que la page reçoit ;
- agir quand un worktree est créé ou retiré, et au ménage de la nuit ;
- répondre à une adresse du service de la page ;
- prendre la suite d'une mise à jour que le propriétaire a préparée depuis la page ;
- dire au Lab ce qu'il peut mesurer en plus ;
- déclarer une capacité (servir un commit à l'essai, tenir des images avant/après), que la page montre alors.

Tout passe par un seul fichier de l'outil, `atboard/socle/modules.py`. Ce document le décrit en entier.

## Avant d'en écrire un

- Un module tourne **dans les programmes de l'outil, avec leurs droits** : en v0.1, ceux de root. Il se relit comme
  le reste de ton projet. Le fichier de réglages qui le nomme ne doit pouvoir être modifié que par root :
  l'installation prévient quand ce n'est pas le cas.
- Il s'écrit pour le Python de l'outil, `/usr/bin/python3` (3.11 ou plus). L'outil n'apporte que la bibliothèque
  standard : ce que ton module importe d'autre doit être installé pour ce Python-là.
- Il peut garder ses fichiers dans le dossier d'état (`reglages.STATE`), à côté de ceux de l'outil, sauf sous un des noms que dit
  [fonctionnement.md](fonctionnement.md) (« En service »). Ce que l'outil y ajoute désormais va dans `atboard-etat/`, qui n'est qu'à lui : aucune version
  neuve ne prend un nom déjà à toi.
- De l'outil, un module importe `atboard.socle.modules` et, pour lire les réglages de l'installation,
  `atboard.socle.reglages` (et, pour garder une réponse lente, `atboard.socle.cache`). Le reste d'`atboard/` est l'intérieur de l'outil : en v0.1, il peut changer d'une version
  à l'autre sans prévenir.

## Le plus petit module : `exemples/module_exemple/`

Deux fichiers, une commande et une donnée.

| Fichier | Ce qu'il fait |
| --- | --- |
| `exemples/module_exemple/__init__.py` | `brancher()` : déclare la commande et le point de branchement |
| `exemples/module_exemple/jalons.py` | lit les étiquettes (tags) du dépôt du projet |

- `atboard jalons` liste les étiquettes du dépôt et le commit que chacune désigne.
- La page reçoit la clé `jalons` : dans son historique, elle tire un trait au-dessus de chacun de ces commits, avec le
  nom de l'étiquette.

Ce qui le relie à l'outil tient en quelques lignes :

```python
from atboard.socle import modules

from . import jalons


def brancher():
    modules.commande("jalons", "module_exemple.jalons:cmd_jalons", "les étiquettes (tags) du projet et leur commit")
    modules.brancher("donnees", jalons.completer)
```

Pour l'essayer sans rien installer, depuis le dossier d'Atboard, avec un fichier de réglages d'essai :

```toml
[projet]
nom = "Mon projet"
depot = "/chemin/vers/un/depot/git"

[modules]
chemins = ["/chemin/vers/atboard/exemples"]
noms = ["module_exemple"]
```

```bash
ATBOARD_CONFIG=/chemin/vers/essai.toml python3 bin/atboard aide      # la commande est listée à la fin
ATBOARD_CONFIG=/chemin/vers/essai.toml python3 bin/atboard jalons
```

`tests/test_exemple.py` fait la même chose dans un dépôt inventé, et vérifie ce que la page recevrait :

```bash
python3 -m unittest tests.test_exemple
```

## Brancher un module

Dans le fichier de réglages de l'installation ([reglages.md](reglages.md), section `[modules]`) :

```toml
[modules]
chemins = ["/srv/projet/outil"]     # le dossier qui CONTIENT le paquet, pas le paquet lui-même
noms = ["mon_module"]               # les paquets à importer, dans cet ordre
```

- Le module vit d'ordinaire dans le dépôt du projet. `chemins` désigne alors un dossier de son **arbre principal**
  (`[projet] depot`), que l'outil garde sur `origin/main` : c'est le code de `main` qui tourne, jamais celui d'une
  branche de tâche.
- Chaque dossier de `chemins` passe en tête du chemin de Python. Donne à ton paquet un nom qui n'est celui d'aucun
  module de Python : il le cacherait à tout l'outil.
- Chaque programme de l'outil charge les modules **une fois, à son démarrage** : il importe chaque paquet de `noms` et
  appelle sa fonction `brancher()`. Une commande `atboard …` voit donc un changement tout de suite. Le service de la
  page, lui, garde le code qu'il a chargé : redémarre-le pour qu'il le relise
  (`systemctl restart atboard-versions.service`, en root et au préfixe de ton installation).
- `brancher()` déclare, et ne fait rien d'autre : toute commande la traverse, même `atboard taches`.

Si le dépôt de ton projet porte sa propre installation de l'outil (réglage `[outil]`), la fusion d'une PR qui touche
aux chemins suivis se met en service depuis la page, au geste « Installer » : c'est la façon prévue de livrer un
module modifié.

## L'interface, en entier

### Une commande : `modules.commande(nom, chemin, aide="")`

```python
modules.commande("jalons", "module_exemple.jalons:cmd_jalons", "les étiquettes (tags) du projet et leur commit")
```

- `nom` : ce qu'on tape après `atboard`. Une commande de l'outil qui porte le même nom l'emporte.
- `chemin` : « paquet.module:fonction », en entier. Le fichier n'est importé que si quelqu'un tape la commande.
- `aide` : sa ligne dans `atboard aide`, sous « Commandes des modules du projet : ».

La fonction reçoit la liste de ce qui suit le nom de la commande et rend un code de sortie (rien vaut 0). Une
`RuntimeError` qu'elle lève devient « atboard : <message> » et le code 1.

### Un point de branchement : `modules.brancher(point, fonction)`

Huit points existent. Un autre nom lève `ValueError`.

| Point | La fonction reçoit | Quand, et dans quel programme |
| --- | --- | --- |
| `"donnees"` | `(donnees)` | le service de la page vient de bâtir ses données (toutes les 30 s au plus) |
| `"carte"` | `(carte, branche, tache)` | au même moment, une fois par branche du dépôt |
| `"worktree_cree"` | `(chemin)` | un worktree de tâche vient d'être créé et préparé (crochet de Claude Code) |
| `"worktree_retire"` | `(nom)` | un worktree de tâche vient d'être retiré (crochet, ou ménage) |
| `"menage"` | `()` | à la fin de `atboard menage --oui`, chaque nuit |
| `"brief"` | `(moment, depuis)` | le point du matin et le bilan du soir se préparent, pour Discord |
| `"impact"` | `(commit, fichiers)` | le service de la page calcule ce que touche une PR, ou l'explorateur s'ouvre ; une fois par version |
| `"tests"` | `(commit, fichiers)` | les tests d'une PR vont passer ailleurs que chez GitHub, dans l'unité qui les lance |

Ce qu'il faut savoir de chacun :

- **`donnees`** reçoit l'objet entier que la page lira, avec les clés de l'outil : `genere`, `github`, `depot`, `main`, `branches`,
  `passees`, `commits`, `fusions`, `points`, `agents`, `nouveaute`. La fonction y ajoute les siennes. Le service pose ensuite `livraison`,
  `publication`, `apercu`, `moi`, `modeles`, `outil`, `page`, `mise_a_jour`, `version`, `finies`, `tests`, `chantiers` et `discussions` : ne
  prends pas ces noms, il écrirait par-dessus. Ce que tu ajoutes doit se dire en JSON : une clé ajoutée qui ne s'y écrit pas est écartée, et
  le journal du service la nomme. Si tu changes une clé de l'outil en quelque chose qui ne s'écrit pas, les données ne se renouvellent plus
  et la page garde les dernières. Et tout cela va à **toute session admise**, pas au seul propriétaire : rien de secret.
- **`carte`** reçoit la carte d'une branche (un dictionnaire : `nom`, `tete`, `type`, `pr`, `tache`, `compte`…), le nom
  de la branche, et sa tâche (`None` si la branche n'en a pas).
- **`worktree_cree`** tourne dans le crochet de création, que Claude Code attend : un module lent retarde le départ
  de la session. La sortie de ce crochet est le chemin du worktree, et rien d'autre : ce qu'un module y écrit, lui ou
  une commande qu'il lance, est envoyé à la sortie d'erreur.
- **`worktree_retire`** reçoit le nom de la tâche, une fois son dossier parti : de quoi effacer ce que le module
  gardait pour elle.
- **`menage`** : pour ce que le module garde de son côté et que rien d'autre ne retirerait. Il n'est pas appelé par
  un ménage à blanc (`atboard menage` sans `--oui`).
- **`brief`**, **`impact`** et **`tests`** sont les seuls dont le **retour** compte : les lignes que ton projet veut dire à son propriétaire, les noms,
  les liens et les contrôles à la main de ses composants, la commande qui lance ses tests.

#### Choisir la commande qui teste une PR ailleurs que chez GitHub

Une commande fixe s'écrit dans `[tests] commande` : rien d'autre à faire. Un module sert quand elle dépend de ce que la PR change, ou pour dire le
niveau de risque, si le projet l'attend (`[pr] risque_etiquete`) :

```python
def tests(commit, fichiers):
    """`fichiers` : ceux que la PR change, ou None si on ne le sait pas. Tout est facultatif dans la réponse."""
    api = fichiers is None or any(f.startswith("api/") for f in fichiers)
    return {"commande": ["npm", "run", "test:tout" if api else "test:site"], "preparer": ["npm", "ci"], "risque": "eleve" if api else "faible"}

modules.brancher("tests", tests)
```

La fonction tourne dans l'outil, avec ses droits : elle choisit la commande, elle ne lance rien de la PR. `commande` et `preparer` sont des listes,
sans shell ; absentes, ce sont `[tests] commande` et `[worktree] preparer`. Où et comment elles tournent : [tests.md](tests.md).

#### Nommer ses composants, et dire les liens qu'aucun import ne montre

Sans module, un composant est un paquet, sinon un dossier (le premier étage où le code se partage entre plusieurs), et ses liens sont les imports lus. Le tien peut faire mieux :

```python
def impact(commit, fichiers):
    """`commit` : la version regardée. `fichiers` : tous ses chemins, depuis la racine du dépôt."""
    return {
        "composants": {"API": ["services/api", "scripts/migrer.py"], "Site": ["apps/site"]},
        "liens": [{"de": "apps/site", "vers": "services/api/routes.py", "raison": "appelle l'API"}],
    }

modules.brancher("impact", impact)
```

| Clé | Ce que c'est |
| --- | --- |
| `composants` | un nom, et ses dossiers ou ses fichiers. Le chemin le plus précis l'emporte ; ce qui n'est nommé nulle part garde son nom d'office |
| `liens` | `de` utilise `vers` : deux fichiers, ou un dossier entier pour l'un ou l'autre. `raison`, facultative, se lit dans la page |
| `controles` | un composant, et ce qui se vérifie à la main quand il est touché : voir ci-dessous |
| `graphe` | un graphe entier, déjà calculé par les outils du projet : voir plus bas |

- Un lien dit par ton module compte comme lu : la page écrit « dit par le projet », jamais « supposé ».
- Un chemin absent de cette version est laissé de côté, et le journal du service dit combien. Lis donc `fichiers`, pas le disque : la PR regardée
  n'y est pas.
- Une fonction qui échoue, ou n'a pas répondu en 20 secondes, est laissée de côté : le reste s'affiche sans elle.

#### Demander un contrôle à la main

Certaines choses ne se vérifient pas par un programme : un essai sur un vrai téléphone, une mesure, une impression sur papier. Associe-les au composant qui les demande,
dans la même réponse :

```python
def a_la_main(commit, fichiers):
    return {"controles": {"Site": ["Essai sur un vrai téléphone", "Temps d'ouverture de l'accueil"], "API": ["Import d'un gros fichier"]}}

modules.brancher("impact", a_la_main)
```

- Une PR qui touche ce composant, directement ou par un lien lu, les ajoute à sa liste de contrôles. Un lien seulement supposé n'en demande aucun.
- Chacun est « Pas fait » tant que le propriétaire ne l'a pas coché, dans « Ce que touche cette PR », pour ce commit précis. Un nouveau commit le remet à faire.
- Rien n'est bloqué : c'est un rappel, au moment de valider, de fusionner et de livrer. Sans cette clé, rien ne s'ajoute.
- Le nom du composant est celui que montre la page : celui que tu donnes dans `composants`, sinon le chemin de son dossier. Douze contrôles par composant au plus, 80
  caractères chacun.

#### Donner son propre graphe, déjà calculé

L'outil lit les imports de Python, JavaScript, TypeScript, Vue, Svelte et Rust. Pour un autre langage, ou si un outil de ton projet les
connaît mieux (son compilateur, son gestionnaire de paquets), rends le graphe qu'il a calculé, dans la même réponse :

```python
import json

def graphe(commit, fichiers):
    """Le fichier qu'une tâche du projet récrit de temps en temps, avec le commit où elle l'a fait."""
    with open("/srv/mon-projet/graphe.json", encoding="utf-8") as f:
        return {"graphe": json.load(f)}

modules.brancher("impact", graphe)
```

```json
{
  "commit": "le commit entier où il a été calculé",
  "source": "go list",
  "liens": {"api/routes.go": ["api/base.go", "outils/"], "api/base.go": []},
  "supposes": {"api/routes.go": ["api/plugins/csv.go"]}
}
```

| Clé | Ce que c'est |
| --- | --- |
| `commit` | la version dont il vient. Absente ou vide : la version regardée elle-même |
| `source` | ce qui l'a calculé, en deux mots ; la page l'écrit à côté de chaque lien |
| `liens` | pour chaque fichier, tout ce qu'il utilise : des fichiers, ou un dossier entier (« outils/ »). Une liste vide dit qu'il n'utilise rien |
| `supposes` | de même, pour ce qui n'est pas certain ; la page le dit « supposé » |

- Un fichier qu'il nomme n'est plus lu par l'outil : le graphe l'emporte. Les autres se lisent comme d'habitude.
- Il peut être en retard. Un fichier qui a changé depuis `commit` n'est plus cru sur parole : l'outil lit ses imports lui-même ou, s'il ne sait
  pas lire ce langage, garde ces liens en les disant supposés. Un fichier parti depuis est ignoré.
- Un `commit` que le dépôt ne connaît pas fait laisser tout le graphe de côté, et le journal du service le dit. Au plus 300 000 liens.
- Ne calcule rien de long dans la fonction : elle a 20 secondes. Calcule ailleurs, et lis ici le résultat.

#### Parler dans le point du matin et le bilan du soir

```python
def stock(moment, depuis):
    """`moment` : "matin" ou "soir". `depuis` : l'heure du point précédent, en secondes."""
    return [
        {"texte": "**Stock** : 3 fiches à relire", "lien": "https://example.org/stock", "attend": True},
        {"texte": "12 visites depuis le dernier point"},
    ]

modules.brancher("brief", stock)
```

| Clé | Ce que c'est |
| --- | --- |
| `texte` | une ligne de Markdown, celui de Discord ; les retours à la ligne deviennent des espaces |
| `lien` | une adresse en `http://` ou `https://`, ou rien : elle devient « (ouvrir) » au bout de la ligne |
| `attend` | vrai si cela attend le propriétaire : la ligne va sous « Ce qui t'attend », les autres sous « À savoir » |

- Ces lignes s'écrivent **telles quelles**, en tête du message. Aucun modèle de langage ne les lit, ni ne les répète plus bas.
- Rends une liste vide, ou rien, quand il n'y a rien à dire.
- **Le point part toujours.** Une fonction qui échoue, ou n'a pas répondu en 20 secondes, est laissée de côté ; un retour qui n'a pas
  cette forme aussi. Le journal du service le dit.
- Une fonction donne 10 lignes au plus, toutes ensemble 20, de 300 caractères chacune.
- Elle est aussi appelée par un point à l'essai (`--essai`), et une seconde fois si Discord n'a pas pris le message : elle ne change
  rien, elle raconte. `depuis` n'avance que quand un point est publié ; pour le tout premier, c'est la veille.
- Sans Discord réglé, elle n'est jamais appelée.

Les fonctions d'un même point sont appelées dans l'ordre où elles ont été branchées.

### Une adresse du service de la page : `modules.route(methode, adresse, fonction, origine="page")`

```python
modules.route("POST", "/__vue/photo", recevoir, origine="app")
```

- `methode` : `"GET"` ou `"POST"`, les deux que le service sait recevoir.
- `adresse` : le chemin exact. S'il finit par « / », il vaut pour tout ce qui commence ainsi. Les adresses de la page
  elle-même passent d'abord : un module ne les remplace pas.
- `origine` dit d'où la demande doit venir. Le service la garde **avant** d'appeler la fonction. Une autre valeur
  lève `ValueError`.

| Origine | Ce que le service exige avant d'appeler la fonction |
| --- | --- |
| `"page"` | en lecture : une session. En écriture : l'origine de la page, une session, et le propriétaire |
| `"app"` | l'app du projet, à son origine à elle, et une session ; pas forcément le propriétaire |

Une troisième, `"machine"`, est à l'outil seul : elle n'exige **aucune session** ([jumelage.md](jumelage.md)). N'en fais pas une route de ton module.

Une route `"app"` n'existe que si le projet sert une app (`[apercu] main`) : sinon elle répond 404. Depuis l'app,
nginx ne relaie au service que les adresses qui commencent par `/__vue/` : une route `"app"` s'y range. nginx y pose
l'en-tête `X-Atboard-Vue`, que lui seul peut dire : ce que ce navigateur regarde. Le service refuse une route
`"app"` qui n'en porte pas. La fonction vérifie elle-même ce qui lui est propre.

Un refus de cette garde arrive avant la fonction, en JSON : `{"erreur": …}`. Sur une route `"page"`, c'est un code
que la page sait lire (`origine`, ou le verdict de la session). Sur une route `"app"`, ce sont des mots, parce que
l'app du projet affiche souvent ce qu'elle reçoit : « Session expirée » (401), « Demande refusée » (403),
« Demande impossible » (503, la session n'a pas pu être vérifiée).

La fonction est appelée ainsi : `fonction(handler, chemin)`.

| Ce qu'elle a | Ce que c'est |
| --- | --- |
| `handler.compte` | qui demande (une chaîne vide : un compte sans identifiant) |
| `handler.proprietaire` | vrai si c'est le propriétaire |
| `handler.vue` | route `"app"` : « main », ou « apercu.<adresse> » ; vide à l'adresse de la page |
| `handler.read_body(limite)` | le corps entier (64 Kio au plus par défaut) ; `None` s'il est trop long, déjà refusé |
| `handler.corps()` | le corps, à lire au fil de l'eau |
| `handler.send(code, corps)` | la réponse : un dictionnaire ou une liste (dits en JSON), un texte, des octets |

nginx borne aussi les corps : 64 Kio à l'adresse de la page, 1 Mio depuis l'app. Une exception qui échappe à la
fonction devient un 500 `{"erreur": "module du projet"}` : seul son type va au journal, jamais son message.

### Une capacité : `modules.declarer(capacite)`

Deux capacités existent. Les déclarer ne suffit pas : chacune a son protocole, écrit dans un fichier de l'outil.

| Capacité | Ce que la page montre alors | Le protocole que le module suit |
| --- | --- | --- |
| `"apercu"` | « Voir » : des versions servies à l'essai | `atboard/apercu/ouverts.py`, ou `etat.py` pour une seule |
| `"captures"` | l'onglet « Images » d'une tâche | `atboard/captures/images.py` |

- **`apercu`**. Deux protocoles : plusieurs versions à la fois (`modules.apercus`, ci-dessous), ou une seule. La page ne
  propose « Voir » que si la capacité est déclarée **et** que `[apercu] main` est réglé. Elle conseille alors l'aperçu d'une PR
  qui change ce qui se voit, celui du commit exact ; aucune fusion ne l'exige.
- **`captures`**. Le module prend les images et les range par `images.ranger` et `images.ecrire_index`, dans un dossier
  par tâche. L'outil les borne, les montre et les efface avec le worktree.

Atboard ne fournit ni l'un ni l'autre : sans module qui les apporte, la page n'en montre rien.

### Lire ce qu'écrit un agent déclaré : `modules.lecture(connecteur, chemin)`

```python
modules.lecture("interne", "mon_module.agent:lire")
```

Un agent que le projet déclare (`[connecteurs.interne]`, [reglages.md](reglages.md)) écrit sa réponse, et l'outil la montre telle quelle. Si
son programme dit aussi ce qu'il fait, une fonction peut le lire : `chemin` est « paquet.module:fonction », importé quand la session d'une
tâche s'ouvre. Elle reçoit chaque ligne (texte, sans couleurs), et rend :

- `None` : la ligne est sa réponse, comme sans module ;
- une liste, vide si la ligne ne se montre pas, sinon d'un ou plusieurs de ces dictionnaires :

| Dictionnaire | Ce que la page en fait |
| --- | --- |
| `{"texte": "…"}` | un message de l'agent |
| `{"action": "…"}` | ce qu'il fait maintenant, en une ligne ; la suivante, ou `""`, finit celle d'avant |
| `{"etapes": [["Lire le code", "faite"], ["Corriger", "en_cours"], ["Relire", "a_faire"]]}` | son avancement ; toute la liste, à chaque fois |
| `{"sous_agent": {"ident": "a1", …}}` | un travail confié à un autre, à son lancement puis à chaque nouveauté |

D'un sous-agent, seul `ident` est obligatoire (80 caractères au plus : lettres, chiffres, `-`, `_`). Le reste s'ajoute quand le programme le
dit, et complète ce qui l'a déjà été : `mission`, `type`, `etat` (`travaille`, `fini`, `arrete` ou `rate`), `actions` (ses dernières, trois au
plus), `resultat` (sa conclusion), `duree` (secondes), `jetons`. Ce qui manque ne s'affiche pas : ne remplis que ce que tu sais.

```python
import json


def lire(ligne):
    if not ligne.startswith("{"):
        return None
    dit = json.loads(ligne)
    if dit["type"] == "delegation":
        return [{"sous_agent": {"ident": dit["id"], "mission": dit["but"], "etat": "fini" if dit["fini"] else "travaille", "resultat": dit.get("rapport", "")}}]
    return []
```

Une exception de cette fonction n'arrête pas l'agent : elle est dite au journal, et la ligne se lit comme sans module.

### Plusieurs aperçus : `modules.apercus(preparer, ranger, gratuit=False)`

Déclare la capacité `"apercu"` et dit, par leur chemin `"module:fonction"`, comment servir **un** commit. L'outil tient le
reste : la commande `atboard apercu`, la liste et sa fermeture dans la page, une adresse par commit, le nombre maximal
(`[apercu] max`) et celui qui cède sa place.

- `preparer(sha, adresse)` est appelée une fois par commit demandé, même si dix demandes arrivent ensemble. Elle lance le
  travail dans son unité et **rend la main tout de suite**. `adresse` vaut `"a.b.c"` : le serveur écoute sur `127.a.b.c`,
  au port `ouverts.port()`.
- `ranger(sha)`, facultative, est appelée après que cet aperçu s'est éteint.
- **De qui vient la demande**, facultatif : donne à `preparer` un paramètre nommé `demande`. Il reçoit
  `{"origine": "personne" | "agent" | "outil", "tache": "tri", "libelle", "branche", "pr", "refaire"}` ; `tache` est vide si la demande ne vient pas d'une
  tâche, et `outil` est l'aperçu préparé d'avance. Une fonction sans ce paramètre est appelée comme avant.
- **Refuser**, facultatif : `raise ouverts.Refus("le quota de constructions est atteint", quand=<secondes>, en_attendant="lance les tests ciblés")`, avant
  d'avoir rien lancé. Rien n'a changé : aucun autre aperçu n'a cédé sa place, et ce n'est pas un échec de cette version. `quand` (l'heure où
  redemander) et `en_attendant` sont facultatifs ; celui qui demande lit les trois.
- `gratuit=True`, facultatif : ta préparation ne passe par **aucun service payant ou limité** (une construction chez un hébergeur, un quota).
  L'outil prépare alors d'avance l'aperçu d'une PR finie (`[apercu] seul`). Il ne peut pas le deviner : si ton module n'en dit rien, aucun aperçu ne
  part sans qu'on le demande, et le réglage de la page le dit. Avec un seul aperçu : `modules.declarer("apercu", gratuit=True)`.

Le module se sert de `atboard.apercu.ouverts` :

| Fonction | Ce qu'elle fait |
| --- | --- |
| `lancer_preparation(sha, commande, dossier, env, proprietes)` | lance la commande dans l'unité qui prépare ce commit |
| `lancer_serveur(sha, commande, dossier, env, proprietes)` | lance celle du serveur, dans la sienne |
| `attendre_serveur(sha, delai)` | vrai dès que ce serveur écoute à son adresse ; faux au bout de `delai` secondes |
| `noter(sha, …)` | dit où en est l'aperçu ; **faux s'il a été fermé** : le module s'arrête là |
| `construits([sha, …])` | tout ce qui est construit d'avance, sans être servi ; remplace la liste d'avant |

`noter` accepte `etat` (`"preparation"`, `"pret"`, `"echec"`), `etape` (`version`, `dependances`, `construction`,
`demarrage` : les quatre que la page dessine), `servi` (vrai : ouvrable avant d'être prêt), `message` (celui d'un échec), `journal`
(facultatif, avec un échec : le journal de la construction, dont l'outil garde la fin utile pour l'agent qui a demandé ; la page ne le montre pas),
`libelle`, `branche` et `pr`. Dire `"pret"` ou `servi` quand le serveur n'écoute pas **lui-même** à son adresse lève une
erreur : le code d'une version, qui écouterait partout, ne répond pas pour une autre. nginx ne relaie que ce qui a passé ce
contrôle.

La page compare chaque préparation aux précédentes, sans que le module n'ait rien à faire : dire l'étape `construction` quand il construit
suffit à ne pas mélanger ces durées avec celles d'une version déjà construite. `habituel` est en secondes, et `null` tant que deux
préparations de la même sorte n'ont pas abouti.

L'état que rend `/__versions/etat` (et `apercu`, dans les données de la page) :

```json
{
  "apercus": [
    {
      "etat": "pret", "etape": "demarrage", "sha": "<40 caractères>", "libelle": "#12 · tri", "branche": "tache/tri", "pr": 12,
      "adresse": "83.201.7", "servi": true, "message": null,
      "debut": "2026-01-05T09:00:00+00:00", "pret": "2026-01-05T09:01:10+00:00", "maj": "2026-01-05T09:01:10+00:00", "regarde": 1767603670.0,
      "habituel": null, "seul": false
    }
  ],
  "construits": ["<40 caractères>"],
  "max": 3
}
```

Un exemple complet, pour un site fait de fichiers, est dans `exemples/module_apercu/` ; les tests le font tourner.
`module_apercu/__init__.py` :

```python
"""Un module de projet qui sert plusieurs versions à l'essai : un site fait de fichiers, un serveur par commit (docs/modules.md)."""

from atboard.socle import modules


def brancher():
    # Tout se construit et se sert sur cette machine. Si `construire` appelle un jour un service payant ou limité, retire `gratuit`.
    modules.apercus("module_apercu.apercu:preparer", "module_apercu.apercu:ranger", gratuit=True)
    modules.commande("apercu-construire", "module_apercu.apercu:cmd_construire", "(l'outil) construit et sert un aperçu, dans son unité")
```

`module_apercu/apercu.py` :

```python
"""Construire un commit, puis le servir à son adresse. À changer pour ton projet : `construire`, et la commande du serveur."""

import os
import shutil
import subprocess

from atboard.apercu import ouverts
from atboard.socle import reglages

DOSSIER = "/var/lib/mon-projet-apercus"  # une construction par commit, lisible du compte qui la sert
GARDES = 5  # constructions gardées après la fermeture : les rouvrir ne les refait pas


def preparer(sha, adresse):
    """Appelée une fois par commit demandé. Elle rend la main tout de suite : le travail se fait dans son unité."""
    commande = [reglages.ATBOARD, "apercu-construire", sha, adresse]
    ouverts.lancer_preparation(sha, commande, proprietes=["MemoryMax=2G"])


def construire(sha, dossier):
    neuf = f"{dossier}.neuf"
    shutil.rmtree(neuf, ignore_errors=True)
    os.makedirs(neuf)
    archive = subprocess.run(["git", "-C", reglages.MAIN, "archive", sha], capture_output=True, check=True).stdout
    subprocess.run(["tar", "-x", "-C", neuf], input=archive, check=True)
    # Ici : subprocess.run(["npm", "ci"], cwd=neuf, check=True), puis sa construction.
    os.rename(neuf, dossier)  # entière, ou absente


def cmd_construire(argv):
    """`atboard apercu-construire <sha> <adresse>`, dans l'unité de préparation."""
    sha, adresse = argv
    dossier = f"{DOSSIER}/{sha}"
    try:
        ouverts.noter(sha, etape="construction")
        if not os.path.isdir(dossier):
            construire(sha, dossier)
        if not ouverts.noter(sha, etape="demarrage"):
            return 0  # fermé pendant la construction
        # À SON adresse, jamais sur toutes. DynamicUser : le code d'un commit ne tourne pas en root.
        serveur = ["/usr/bin/python3", "-m", "http.server", str(ouverts.port()), "--bind", f"127.{adresse}", "--directory", dossier]
        ouverts.lancer_serveur(sha, serveur, proprietes=["DynamicUser=yes", "MemoryMax=512M"])
        if not ouverts.attendre_serveur(sha):
            raise RuntimeError("le serveur ne répond pas")
        ouverts.noter(sha, etat="pret")  # nginx le relaie dès maintenant
    except Exception as exc:
        ouverts.noter(sha, etat="echec", message=str(exc)[-600:])  # la page montre ce message
        return 1
    return 0


def ranger(sha):
    """Après la fermeture. Les dernières constructions restent, et la page les dit « construites »."""
    faites = sorted((d for d in os.listdir(DOSSIER) if len(d) == 40), key=lambda d: os.stat(f"{DOSSIER}/{d}").st_mtime)
    ouverts_ici = {x["sha"] for x in ouverts.constater()["apercus"]}
    for vieille in [d for d in faites[:-GARDES] if d not in ouverts_ici]:
        shutil.rmtree(f"{DOSSIER}/{vieille}", ignore_errors=True)
    ouverts.construits([d for d in faites if os.path.isdir(f"{DOSSIER}/{d}")])
```

Construire d'avance (à chaque commit poussé, la nuit) : le même `construire`, puis `ouverts.construits([...])`. La page dit
alors « construite » avant le clic, et ouvrir ne prend que le démarrage du serveur.

Le code d'une version s'exécute sur ta machine : donne au serveur un compte sans droits (`DynamicUser=yes`) et une limite de
mémoire. `construire`, lui, tourne en root dans cet exemple : n'y lance pas les scripts d'une PR en qui tu n'as pas confiance.

### Un seul aperçu : l'autre protocole

Un module peut ne servir qu'un commit à la fois ; il marche comme avant, sans changement. Il déclare
`modules.declarer("apercu")` (avec `gratuit=True`, il se prépare aussi d'avance), apporte la commande par `modules.commande("apercu", …)` (`atboard apercu <sha> --detache`
prépare et sert ce commit, `atboard apercu stop` l'éteint) et dit où il en est par `etat.ecrire(...)`
(`atboard/apercu/etat.py`). Sa fonction peut prendre elle aussi un paramètre `demande`, lever `ouverts.Refus`, et dire un `journal`. L'outil n'y ajoute que `--json`. Un module qui déclare les deux suit `modules.apercus`.

### La suite d'une mise à jour : `modules.livraison(preparer, bascule=False, basculer="", revenir="")`

La fenêtre « Livraison » s'ouvre dès qu'une livraison se lit : dans `livraisons`, que dit ton module, ou dans le registre d'Atboard. L'outil
compare la production à `main`, laisse le propriétaire choisir, prépare le commit exact et le pousse. Il ne sait pas déployer : la suite est à
ton module, et une livraison ordinaire ne lance alors **aucun agent**. Sans module qui la prenne, une tâche d'agent part avec une consigne
complète et demande un accord avant la bascule.

```python
def brancher():
    modules.brancher("donnees", livrer.completer)
    modules.livraison("mon_module.livrer:preparer", basculer="mon_module.livrer:basculer", revenir="mon_module.livrer:revenir")
```

| Étape | Qui | Ce que la page montre |
| --- | --- | --- |
| 1. le propriétaire choisit et confirme | la page appelle `preparer(livraison)` | En préparation |
| 2. ton module construit, contrôle, puis note `accord` | ton module | Attend ton accord, avec ses contrôles |
| 3. le propriétaire touche « Mettre en production », relit, donne son accord | la page vérifie que rien n'a bougé, puis appelle `basculer(livraison)` | En cours |
| 4. ton module bascule, vérifie, puis note `reussie`, `echouee` ou `retour` | ton module | Réussie, Échouée, Revenue en arrière |

**Ce que reçoivent `preparer` et `basculer`**, des chemins `"module:fonction"`, appelées dans le service de la page avec un dictionnaire :

| Clé | Ce que c'est |
| --- | --- |
| `id` | le nom de cette livraison dans le registre |
| `commit` | le commit à livrer, en 40 caractères, déjà sur `origin` |
| `composants` | ceux à mettre à jour, et eux seuls |
| `branche` | sa branche `release/…` ; `None` si c'est la tête de `main` (`tout` est alors vrai) |
| `part` | `[{numero, titre, …}, …]` ; `numero` est `None` pour les commits sans PR. `preparer` y a aussi `cle`, `sujets`, `date`, `risque`, `url` |
| `production` | `[{composant, version, date, livre}, …]`, au moment de la préparation |
| `accord` | `basculer` seulement : `{par, temoin, t}` |
| `reste`, `correctifs`, `connu` | `preparer` seulement : ce qui n'est pas parti ; ce qui est en production sans être dans `main` (livrer tout `main` le retire) ; faux si le contenu de la production est inconnu, `part` et `reste` sont alors vides |

Elles rendent la main **tout de suite** (le travail long va dans une unité à part, que rien n'arrête si la page redémarre), et peuvent rendre
une phrase, que la page montre. Une exception s'affiche au propriétaire, qui peut réessayer : la même mise à jour peut donc arriver deux
fois à `preparer`. Une exception de `basculer` veut dire que **rien n'est parti** : la livraison attend de nouveau l'accord. Les titres sont
écrits par d'autres : ne les passe jamais à un shell.

**L'accord du propriétaire est obligatoire**, et jamais supposé. Sans `basculer`, ton module le demande à sa façon, lance juste avant la
bascule `atboard livraison verifier <commit>`, qui rend 1 si `main` ou la production ont bougé, puis note `en-cours` avec qui l'a donné.
Avec `bascule=True`, `preparer` met elle-même en production : le bouton dit « Mettre en production », ce geste est l'accord, et `basculer`
ne sert pas.

**Revenir à la version d'avant.** `revenir` est facultative. Sans elle, ton module marche comme avant et la page n'offre pas le geste. Avec elle, la fenêtre
« Livraison » propose « Revenir en arrière » sur chaque composant. La page dit quelle version revient, ce que cela retire, et demande un accord à part ;
elle appelle ensuite `revenir(livraison)`, avec :

| Clé | Ce que c'est |
| --- | --- |
| `id` | le nom de ce retour dans le registre : c'est une livraison de plus, avec son accord et son résultat |
| `commit`, `version` | la version à remettre |
| `identite` | ce que tu avais noté d'elle à sa livraison (`identite`, plus bas) ; vide sinon |
| `composants` | un seul : celui qui revient |
| `remplace` | `{livre, version, date, doute}` : ce qui tourne maintenant ; `livre` est `None` si ce n'est pas sûr |
| `production`, `accord` | comme pour `basculer` |

- Elle rend la main tout de suite, comme les deux autres. **Vérifie d'abord que la version existe encore** (son dossier, son image) : une exception
  veut dire que rien n'a bougé, et sa phrase est montrée au propriétaire.
- Puis elle note le résultat, sous le `commit` et l'`id` reçus : `reussie`, cette version tourne de nouveau ; `echouee`, avec `--intacte` si rien n'a bougé ;
  `retour`, le retour n'a pas tenu et la version qui tournait est revenue.
- « D'avant » se lit dans le registre et dans tes `livraisons`. Un second retour recule encore, il ne remet pas ce qui vient d'être retiré. Quand la version d'avant est
  inconnue, n'a pas dit son commit, ou que ce commit n'existe plus, la page refuse et dit pourquoi.
- Après une bascule échouée en route, le geste reste offert : ce qui tournait avant est connu. Il ne dépend pas de GitHub.
- Le code revient, pas les données : une migration de base ne se défait pas ainsi. Si une version ne peut pas être remise à cause d'elle, refuse par une exception.

**Tenir un journal technique.** Facultatif. Les étapes et les sorties de tes commandes, que le propriétaire suit en direct depuis la carte de la livraison (« Journal »), puis relit
après coup :

```python
from atboard.livraison import journal

journal.etape(livraison["id"], "Construction")
code = journal.suivre(livraison["id"], ["make", "build"], cwd=dossier, timeout=900)    # note ce qu'elle écrit, à mesure ; rend son code
journal.ecrire(livraison["id"], "12 fichiers copiés")
```

Depuis un script, `atboard livraison journal <commit> --etape "Construction"`, puis `make build 2>&1 | atboard livraison journal <commit> --ajouter`.
`atboard livraison journal` relit le dernier.

- Il est gardé hors du dépôt, sur la machine (dossier en 0700, fichiers en 0600), et ne se montre qu'au propriétaire. Les 50 derniers restent, environ 600 Ko chacun :
  plus long, un journal perd son milieu, jamais ses étapes, ni son début, ni sa fin.
- C'est un texte, jamais autre chose : rien n'en est exécuté, ni affiché comme une page.
- **Ce qui ressemble à un secret est masqué avant d'être écrit. Ce masque ne suffit pas.** Il reconnaît des formes connues (jetons courants, clés privées, mots de passe dans une adresse,
  `MOT_DE_PASSE=…`, valeurs des variables d'environnement au nom parlant). Un secret d'une autre forme passe tel quel. Ne laisse donc aucune commande en écrire un : pas de
  `set -x` autour d'un mot de passe, pas de `env` ni de configuration affichée en entier.
- Un journal qui ne peut pas s'écrire n'arrête pas la livraison.

**Rendre compte.** Par la commande, d'où que ce soit ; ou, depuis un programme lancé par `atboard`, par la fonction qu'elle appelle :

```bash
atboard livraison noter <commit> accord --controle "tests=ok" --controle "taille=ok"
atboard livraison noter <commit> en-cours --accord "propriétaire"
atboard livraison noter <commit> reussie --composant site --version 1.5.0 --controle "santé=ok" --identite "sha256:…"
atboard livraison noter <commit> echouee --composant site --message "disque plein" --intacte
atboard livraison noter <commit> retour --composant site --vers <commit> --message "la page ne répondait pas"
```

```python
from atboard.livraison import registre

registre.noter(commit, registre.REUSSIE, ["site"], version="1.5.0", controles=[("santé", True, "")], identite="sha256:…", ident_=livraison["id"])
```

- chaque composant a son état : `reussie` et `retour` les nomment dès qu'il y en a plusieurs. Une moitié livrée se montre « En partie livrée » ;
- `--livre <commit>` : le commit réellement en production, si ce n'est pas celui qui était préparé ;
- `--identite`, avec `reussie` ou `retour` : ce qui a été réellement déployé, tel que ton projet le reconnaît (l'empreinte d'une image, d'une archive). Le registre la garde,
  la carte la montre, et `revenir` la reçoit : de quoi remettre exactement la même chose, pas une reconstruction ;
- `ident_`, l'`id` reçu : à donner depuis un module, car un même commit peut être livré, puis revenir plus tard ;
- un contrôle noté par le module qui mène la livraison se montre « Réussi » ou « Échoué » ; noté par un agent, « Déclaré » : il juge son propre
  travail. La fenêtre y joint d'elle-même la CI, la relecture et l'essai de chaque PR qui part ;
- dans Discord, `reussie` se dit au genre `livraison`, avec ce que personne n'a vérifié ; `echouee` et `retour`, au genre `echec`, qui sonne ;
- `en-cours` est refusé sans accord noté ; après un échec, un nouvel essai demande un nouvel accord ;
- `echouee` : avant `en-cours`, la production n'a pas bougé. Après, ce qui tourne n'est plus sûr et la page dit « contenu inconnu », sauf avec
  `--intacte` ;
- `retour` sans `--vers` : la version d'avant cette livraison tourne de nouveau ;
- un commit que ni le dépôt ni `origin` n'ont, ou un composant jamais vu (`--nouveau` s'il l'est vraiment), est refusé.

**Ce qui est en production : ton module et le registre.** Le registre est à Atboard, hors de ton dépôt. Il suffit à lui seul : `livraisons` est
facultatif. Quand ton module en dit aussi, la livraison à la `date` la plus récente compte pour chaque composant, et ses champs facultatifs
sont :

- `livre`, le commit **réellement** en production, en 40 caractères, même s'il n'est pas dans `main`. `sha`, lui, reste un commit de `main` :
  c'est là que le trait se dessine dans l'historique ;
- `vu`, l'heure où tu as interrogé la production elle-même, si tu l'as fait. Ne le mets pas pour une réponse lue dans un fichier de notes.

Si les deux ne disent pas pareil, composant par composant, dans cet ordre (`atboard/livraison/croiser.py`) :

1. ton module a interrogé la production (`vu`) après la note du registre : ton module est cru ;
2. l'un dit le commit et l'autre seulement la même version : le commit complète la version ;
3. le plus ancien des deux est une étape déjà passée du plus récent, ou le plus récent est un retour en arrière noté : le plus récent est cru ;
4. un jour au moins les sépare : le plus récent est cru ;
5. tout le reste (la même version pour deux commits, deux commits sans lien le même jour, le plus récent sans commit) : **rien n'est affirmé**. La
   page dit « contenu inconnu », et qui dit quoi. Noter ce qui tourne vraiment le règle.

Une livraison attendue que ton module dit en production est tenue pour réussie, même si personne ne l'a notée.

- `livre` sert aussi à dire, de chaque PR et de chaque tâche finie, si elle est en production, composant par composant ;
- sans `livre`, ou s'il est introuvable dans le dépôt et sur `origin`, la page dit « contenu inconnu » et ne propose que tout `main` ;
- une PR est livrée si son commit de `main` est dans `livre`, ou s'il y a été recopié : l'origine que note `git cherry-pick -x`, le
  « (#12) » qui finit le titre, les commits d'origine de sa branche, ou le même changement ;
- des composants à des commits différents : chaque ligne dit où elle manque. Un choix partiel part du plus avancé ; si aucun ne contient
  tous les autres, seul tout `main` peut partir.

Ce que tu gardes de la production (une réponse gardée cinq minutes, par exemple) retarde d'autant le constat qu'elle a bougé.
Garde-le par `atboard.socle.cache.cached` : l'outil vide ce cache avant de préparer.

Un exemple complet, sans agent, avec contrôles, journal, empreinte de ce qui tourne et retour en arrière, est dans `exemples/module_livraison/`.

### Le Lab : `modules.lab(sorte, nom, …)`

Le Lab ([lab.md](lab.md)) mesure ce que consomme ton logiciel, si `[lab] actif` est vrai. Un module lui ajoute quatre sortes de choses.
Éteint, rien n'en est lu. Ce qui ne se lit pas est dit sur la sortie d'erreur et laissé de côté.

| Sorte | Ce qu'on en dit |
| --- | --- |
| `"cible"` | les mêmes clés que `[lab.cibles.<nom>]` ([reglages.md](reglages.md)) ; les réglages l'emportent sur un même nom |
| `"scenario"` | `genres` : ceux des cibles pour lesquelles il vaut ; et, au choix, `titre`, `consigne`, `duree`, `passages`, `chauffe`, `sans_gestes`, `recharge`, `agir`, `suite` |
| `"mesure"` | `lire` : `"module:fonction"` ; et, au choix, `titre`, `unite`, `sens` (`"moins"`, `"plus"`), `plancher`, `cumul`, `genres` |
| `"budget"` | un nombre ; le nom est la clé qu'aurait `[lab.budgets]` |

- **Un scénario** dit sa `consigne` au propriétaire, ou se joue seul. Pour un programme, `agir` est appelée dans son propre fil au début
  de la chauffe et de chaque passage : `agir(cible, secondes, arret)`, où `arret` est un `threading.Event` levé à la fin du passage. Si
  elle échoue, la mesure échoue. Pour une page, c'est l'app qui le joue (plus bas). `recharge` : la page se recharge à chaque passage.
  `sans_gestes` : un geste fait refaire le passage. `suite=True`, pour une page : `atboard lab suite` le joue aussi, après ceux de l'outil ;
  court (`duree=10`), il laisse de la place aux autres.
- **Une mesure** : `lire(cible)` rend un nombre, ou `None`, qui s'écrit « absent ». Elle est relue une fois par seconde, et sa médiane
  gardée ; avec `cumul`, au début et à la fin du passage, et c'est l'écart qui est gardé. Son nom prend le préfixe `app_` : un budget
  s'écrit donc `"atelier.app_demandes"`. Sans `sens`, elle se montre et ne se juge pas. Elle ne vaut pas pour une page : là, l'app donne
  ses mesures elle-même.
- `lire` et `agir` tournent dans le programme qui mesure, avec ses droits. Leur propre coût compte dans celui de la mesure (`cout`).

`exemples/module_lab/__init__.py` montre les quatre, et `tests/test_lab_module.py` le fait tourner contre un vrai programme :

```python
def brancher():
    modules.lab("cible", "atelier", titre="L'atelier", genre="processus", motif=r"python3? \S*atelier\.py")
    modules.lab("scenario", "rafale", titre="Sous une rafale de demandes", genres=("processus",), agir="module_lab.essai:rafale")
    modules.lab("mesure", "demandes", titre="Demandes servies", sens="plus", cumul=True, genres=("processus",), lire="module_lab.essai:faites")
    modules.lab("budget", "atelier.rafale.memoire", 200)
    # Joué par l'app elle-même : `atboardLab.scenario("defilement", …)` dans son code. `suite` : `atboard lab suite` le joue aussi.
    modules.lab("scenario", "defilement", titre="En faisant défiler la liste", genres=("page",), suite=True)
```

**Dans une page**, l'app parle à la sonde par `globalThis.atboardLab`, qui n'existe que si la sonde est chargée, et ne fait rien hors
d'une mesure :

```js
// Une mesure à elle : la médiane des valeurs reçues pendant le passage. Un nom en minuscules, une unité courte, un sens.
globalThis.atboardLab?.mesure('temps_gpu', 4.2, {unite: 'ms', sens: 'moins'});

// Un scénario qu'elle joue elle-même. `signal` se lève à la fin du passage, ou si la mesure est arrêtée.
globalThis.atboardLab?.scenario('defilement', async ({secondes, signal}) => {
  while (!signal.aborted) {
    scrollBy(0, 40);
    await new Promise(requestAnimationFrame);
  }
});
```

Dans une suite, personne n'est là pour faire les gestes : un scénario que la version ouverte ne joue pas dix secondes après son chargement
est laissé de côté, et le bilan le dit. C'est ce qui arrive à main tant que le scénario n'est que dans la branche de la tâche.

### Dire ce qu'on fait

Une session ([lab.md](lab.md), « Se servir de l'app ») découpe l'usage en moments. Le navigateur ne voit qu'un toucher ; ton app sait ce qu'il veut dire :

```js
globalThis.atboardLab?.ecran?.('la carte');       // où l'on est
globalThis.atboardLab?.geste?.('poser un repère'); // ce que le geste vient de faire
```

```html
<canvas data-atboard-nom="la carte"></canvas>      <!-- le nom de ce qu'on touche -->
<section data-atboard-muet>…</section>             <!-- rien de ce qu'on y touche ne se nomme -->
```

**Une grande surface** (une carte, un dessin, un jeu) gagne le plus à ces noms : sans eux, la session ne voit que des doigts. `data-atboard-nom` nomme la
surface, `geste` ce qu'on y fait. Les glissements et pincements voisins sur une même surface se réunissent seuls.

Un nom désigne un endroit ou un geste de ton app, jamais une donnée ni une personne : il est écrit tel quel dans la session. Hors d'une session, ces
fonctions ne font rien.

### Nommer ce qui prend du temps

« Où part le temps » ([lab.md](lab.md)) montre ce que ton app nomme, dans tous les navigateurs, iPhone compris. Hors d'un profil, nommer ne coûte
qu'une question (« profile-t-on ? ») ; en production, la sonde n'est pas chargée. Ces fonctions ne changeront pas de sens : une version suivante peut en ajouter.

| `atboardLab.` | Ce qu'elle fait |
| --- | --- |
| `suivre(nom, f, famille)` | appelle `f`, rend ce qu'elle rend, et note le temps qu'elle a pris ; pour du code synchrone |
| `debut(nom, famille)`, `fin(nom)` | la même chose en deux moitiés. `fin` ferme aussi ce qui était resté ouvert dedans |
| `intervalles({noms, lot, familles, piste, origine})` | beaucoup d'intervalles d'un coup. `lot` : `[rang du nom, début, durée, …]` à la suite, en millisecondes |
| `memoire(nom, octets, famille)` | un poste de mémoire ; `octets` est un nombre, ou une fonction lue à la fin du passage. `a/b` le range sous `a` ; `null` le retire |
| `attente(nom, famille)` | commence une attente (une requête, un worker) et rend la fonction qui la clôt. Elle n'occupe pas le fil. Encore ouverte à la fin du passage, elle compte jusque-là |
| `profil` | vrai pendant un passage : ce qui coûte à noter ne se note qu'alors |

- **Emboîtés, les noms font le graphe** : ce qui se passe entre `debut('physique')` et `fin('physique')` est dessous. La `famille` (« moteur », « rendu »)
  regroupe et colore. Un nom désigne un morceau de code, pas une donnée : `charger une fiche`, jamais son numéro.
- **`performance.measure`** compte aussi, sans rien changer à ton code.
- **`piste`** : `fil` si tu ne dis rien. `worker:<nom>` pour un worker qui passe par la page, `gpu` ou `gpu:<nom>` pour la carte graphique, ou un nom à
  toi, en minuscules (`attente`, `reseau`), montré sous « Le projet ». Rien ne s'additionne d'une piste à l'autre.
- **Ce qui attend n'occupe pas le fil** : une requête, un message, un `await` vont dans une piste à eux, jamais dans `fil` : `attente` s'en charge.
- **L'horloge** est `performance.now()` là où l'intervalle est pris ; s'il vient d'un autre fil, `origine` est son `performance.timeOrigin`. Un début négatif
  veut dire « heure inconnue » : l'intervalle se met à la suite des autres. C'est le cas d'ordinaire d'une carte graphique, qui ne rend que des durées.
- **WebAssembly** écrit ses triplets de `f64` dans sa mémoire, et l'app les envoie une fois par image : `new Float64Array(memory.buffer, adresse, 3 * combien)`.
  Le lot est copié, la mémoire peut resservir aussitôt.
- **Les bornes** : 200 000 marques et 200 000 intervalles par passage et par fil, 200 postes de mémoire, 24 pistes. Au-delà, le profil dit ce qu'il manque.

**Dans un worker**, la même chose, `memoire` et `attente` comprises, avec un fichier à charger en tête, en développement seulement. Sa mémoire se range sous « Worker <nom> ». Il a aussi `nommer(nom)`, s'il n'a pas reçu de nom :

```js
importScripts('/__vue/lab/ouvrier.js'); // dans un worker « module » : import '/__vue/lab/ouvrier.js'
```

Un exemple complet est dans `exemples/module_lab/page/` (une page, son worker) ; les tests le font tourner. L'essentiel :

```js
// La seule ligne à ajouter pour que l'app s'en passe, en production.
const lab = globalThis.atboardLab ?? {debut() {}, fin() {}, suivre: (nom, f) => f(), intervalles() {}, memoire() {}, attente: () => () => {}, ecran() {}, geste() {}};

lab.memoire('billes', () => billes.byteLength, 'physique');

async function charger() {
  const finie = lab.attente('charger le décor', 'réseau');
  try { return await fetch('decor.json'); } finally { finie(); }
}

function image() {
  lab.debut('image');
  lab.debut('physique', 'physique');
  lab.suivre('avancer', avancer, 'physique');
  lab.suivre('cogner', cogner, 'physique');
  lab.fin('physique');
  lab.suivre('dessiner', dessiner, 'rendu');
  lab.fin('image');
  requestAnimationFrame(image);
}

// Le temps de la carte graphique, quand sa réponse arrive, quelques images plus tard : une durée, sans heure.
function chronometree(millisecondes) {
  lab.intervalles({piste: 'gpu', noms: ['scène'], familles: ['rendu'], lot: [0, -1, millisecondes]});
}
```

## Ce que la page montre de ce qu'un module ajoute

C'est la limite la plus nette de la v0.1. La page ne lit que deux clés ajoutées par un module au point `donnees` :

| Clé | Forme | Ce que la page en fait |
| --- | --- | --- |
| `jalons` | `{commit: [texte, …]}` | un trait au-dessus de ce commit, dans l'historique, avec ces textes |
| `livraisons` | `[{composant, version, sha, date, livre, vu}, …]` | « <composant> <version> en production <jour> », de même ; et la fenêtre « Livraison » |

Un commit s'y écrit sur ses 12 premiers caractères, comme dans `commits[].s` ; `date` est une heure Unix, en secondes.

Le reste part bien vers le navigateur, mais la page ne l'affiche pas : ni une autre clé de `donnees`, ni ce qu'un
module ajoute à une carte par le point `carte`. Un module ne peut pas non plus ajouter de bouton, d'onglet ni de
script à la page. Une installation peut seulement changer ses couleurs (`[page] style`). Un widget de plus s'ajoute aujourd'hui dans l'outil
lui-même : [fonctionnement.md](fonctionnement.md), « Les vues, des grilles de widgets ».

## Quand un module échoue

Un module ne fait pas tomber l'outil. Ce qui lui arrive est dit sur la sortie d'erreur du programme : le terminal
pour une commande, le journal de l'unité pour un service (`journalctl -u atboard-versions.service`).

| Ce qui échoue | Ce qui est dit | Ce qui se passe |
| --- | --- | --- |
| l'import, ou `brancher()` | `module « nom » pas chargé : Type : message` | l'outil continue sans lui |
| une fonction branchée | `module (point) : Type : message` | les autres sont appelées quand même |
| la fonction d'une route | `module du projet, '/adresse' : Type` | le navigateur reçoit un 500 |

Le service de la page charge les modules dès son démarrage : un module qui ne se charge pas s'y voit tout de suite,
pas à la première demande.

## Tester son module

`tests/test_exemple.py` montre la façon la plus sûre. Les réglages, et donc les modules, sont lus une fois par
programme : chaque cas lance la vraie commande dans un processus neuf, avec `ATBOARD_CONFIG` qui désigne un fichier de
réglages écrit pour le test et un dépôt git créé dans un dossier temporaire. Rien de la machine n'est lu, et rien
n'a besoin d'être installé.
