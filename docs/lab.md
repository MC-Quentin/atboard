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

## Se servir de l'app

Une mesure chronomètre quelques secondes ; une **session** suit un vrai usage. « Plus », « Lab », « Ouvrir l'app et enregistrer » : l'app s'ouvre, tu
t'en sers aussi longtemps que tu veux (30 minutes au plus), et tu touches « Terminer » dans son bandeau, ou depuis le Lab. Il faut la même sonde que
pour mesurer (plus bas).

Un agent peut te demander des étapes précises. L'app les affiche une par une : « Fait » passe à la suivante, « Passer » la saute, et l'avancement se voit
dans l'app, dans la page d'Atboard et dans son terminal.

```bash
atboard lab session --etape "Ouvre la carte" --etape "Zoome deux fois" --attendre 1800   # en tâche de fond ; sans --etape : un usage libre
```

**Ce qui s'enregistre** est une suite de moments : un geste et ce qui le suit, un changement d'écran, une étape, ou rien. De chacun, la session dit les
images par seconde, l'image la plus longue et **ce qui l'a occupée**, la réponse au geste, la mémoire, les requêtes, les erreurs, et où est parti le temps.

- **Le verdict**, en tête, en deux phrases : la part du temps où l'app était fluide, l'attente en tout, et le plus gros problème.
- **« Ce qui a fait attendre »** : cinq problèmes au plus, le plus coûteux d'abord. Une période lente est **un** problème, même coupée en quinze gestes.
  L'ouverture, une cadence qui reste basse, des à-coups isolés et des réponses lentes sont quatre choses différentes. Chacun dit quand, combien
  d'attente, sa cause si l'app la nomme, sinon sa nature probable, ce qui manque pour la savoir et comment l'obtenir. Le coût est le retard des images de
  plus de 25 ms, et ce qu'une réponse prend au-delà de 200 ms.
- **« Où est passé le temps »** : le fil principal, occupé, libre ou inconnu (plus bas), et la part **expliquée**, celle que l'app nomme dans ce qui n'est
  pas libre. Puis les plus gros postes de chaque piste. Le graphe ne se propose que si quelque chose y est nommé.
- **« Au fil du temps »** : glisse le doigt dessus, ou passe d'un moment à l'autre.
- **« Ce qui a été fait »** : les gestes voisins de même sorte n'y font qu'une ligne.
- **La cause** vient de ce que l'app nomme, sinon des piles (Chrome et Edge, avec l'en-tête), sinon de ce que Chrome dit des images longues
  ([Long Animation Frames](https://developer.mozilla.org/en-US/docs/Web/API/Performance_API/Long_animation_frame_timing), 123). Sinon, elle est « probable »,
  et la phrase dit sur quoi elle s'appuie. Sur iPhone, seul ce que l'app nomme donne une cause.
- **Changer de page** ne l'arrête pas : la suivante reprend. **Quitter l'app** la met en pause, et la ligne de temps le montre. Après cinq minutes sans
  nouvelles, elle est finie. Ce qui était enregistré est toujours gardé.
- **Pas de verdict** : deux usages libres ne sont jamais les mêmes. Pour dire « mieux » ou « moins bien », les passages courts et répétés de `atboard lab suite`.

Pour que les moments portent des noms qui te parlent, surtout dans un canvas où le navigateur ne voit qu'un doigt :
[modules.md](modules.md), « Dire ce qu'on fait ».

```text
atboard lab session [cible] [--etape "…"]… [--etiquette T] [--attendre s] [--main]
atboard lab session voir [session] [--tout]            la même synthèse ; `--json` : en entier, pour un agent
atboard lab session voir [session] --moment N          ce moment, et où part son temps ; 0 : toute la session. Mêmes options de lecture que `profil`
atboard lab session liste
atboard lab session effacer <session>
```

**Ce qui n'est jamais enregistré** : ce qui s'affiche, ce qui se tape, quelle touche, combien de frappes, où est le doigt. D'un élément touché, seulement
sa sorte (`button`), l'`id` que ton code lui donne s'il n'est fait que de mots, et `data-atboard-nom`. Un `id` qui a un chiffre ou une lettre seule est
écarté : il désignerait une fiche, ou une touche. `data-atboard-muet` tait tout un morceau de page. Les adresses perdent leurs numéros et ce qui suit « ? ».

**Dans l'état de l'installation**, `lab/sessions/`, trois fichiers par session : `<session>.json`, sa tête ; `<session>.moments.jsonl`, une ligne par moment ;
`<session>.arbres.jsonl`, l'arbre des seuls moments où quelque chose est nommé, au format d'un profil. Les 20 dernières sont gardées ; 1 500 moments et
12 Mo au plus chacune. Celles de l'ancien format se lisent toujours, sans l'occupation du fil, qu'elles n'ont pas.

### Occupé, libre, inconnu

Aucun navigateur ne dit à une page quand son fil principal travaille. Le Lab le déduit, de la même façon partout, Safari sur iPhone compris, et le dit estimé :

| Ce qui le dit | Navigateurs | Ce que ça donne |
| --- | --- | --- |
| ce que l'app nomme | tous | occupé, et par quoi |
| un message posté en tête d'une image ou d'un geste | tous | occupé jusqu'à son retour : il ne revient que quand le fil se libère |
| un minuteur de 8 ms | tous | à l'heure, le fil était libre ; en retard, il était pris |
| les tâches longues, les scripts des images longues | Chrome, Edge | occupé, à la milliseconde |

- **Les trois parts font la durée entière**, et un même instant n'est compté qu'une fois. Ce qui tombe entre deux battements sans preuve reste **inconnu**.
  Un worker ou la carte graphique a sa piste, jamais ajoutée au fil principal.
- **« Occupé » ne veut pas dire « calcule »** : un fil qui attend la carte graphique au milieu d'un dessin est occupé aussi.
- **Une tâche sans nom de moins de 8 ms** peut passer pour du temps libre.
- **Des minuteurs bridés** (économie d'énergie, onglet caché) : rien n'est dit libre, et le profil le signale.
- **Un intervalle nommé pendant lequel le fil a rendu la main** est une attente : il va dans la piste `attente`, pas dans le fil.
- **Une cadence basse, le fil libre** désigne ce qui vient après lui : la carte graphique, l'affichage, ou un appareil qui se bride. Aucune page ne sait
  lequel ; le Lab le dit « probable ». Une cadence qui revient d'un coup plaide plutôt pour ce qui était à l'écran.

Des cas dont la réponse est connue d'avance le vérifient (`tests/lab_fil.cjs` : un calcul nommé ou non, une attente, un worker chargé…), à 13 ms près
par moment et 10 % d'inconnu au plus. Ils tournent dans Node : sur un vrai téléphone, la marge n'a pas été mesurée.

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

Une mesure se demande au terminal (`atboard lab mesurer app`, ou `suite`) : c'est là que se choisissent le scénario, la durée et les passages. La demande
se voit dans la page d'Atboard, « Plus », « Lab » ; « Ouvrir » y mène. L'app montre un petit bandeau ; « Commencer » lance la mesure, « Arrêter » (ou la
touche Échap) la coupe à tout moment.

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

« Mesurer la machine », au bas de la fenêtre du Lab, ou `atboard lab mesurer <cible>`, qui choisit aussi le scénario et la durée. Une seule mesure à la fois sur la machine. Si elle est déjà chargée au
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
atboard lab voir [résultat]                un relevé, un profil ou une session : son numéro, son début, ou « dernier »
atboard lab place [--effacer vieux|tout]   la place que prend le Lab ; vieux : plus de 30 jours ; jamais une référence
atboard lab reference <relevé>             celui auquel comparer les suivants (même cible, même scénario, même appareil)
atboard lab arreter
atboard lab profil <cible> …                où part le temps : voir plus bas
atboard lab session …                       le propriétaire se sert de l'app pendant que le Lab enregistre : voir plus haut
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

## Où part le temps

Un relevé dit **combien** ; un **profil** dit **où** : le classement des plus gros postes, puis leur graphe en flammes. Pour l'app, `atboard lab profil app` le
demande ; pour un programme, aussi « Mesurer la machine », « Où part le temps ». Fini, le profil s'ouvre seul ; les 40 derniers sont gardés.

- **« Classement » ou « Graphe »** : un choix en haut de la fenêtre. Le profil s'ouvre sur le classement ; toucher un poste le montre dans le graphe,
  et « Classement » ramène où tu en étais. « Comparer, chercher » se déplie dessous, et dit, replié, ce qui est comparé ou cherché.
- **Le classement** : dix postes, puis les autres. Par temps propre (ce qu'un poste prend lui-même), temps total (avec ce qu'il appelle), nombre
  d'appels ou coût par image ; regroupé par famille (ce que ton projet nomme), fichier, module (son dossier) ou bibliothèque ; avec une recherche.
- **Le graphe** : la racine en haut, ce qu'elle appelle dessous, chaque bloc large comme son temps total. Un toucher agrandit un bloc et dit tout de
  lui ; ceux d'où il vient restent au-dessus. Les flèches du clavier y vont aussi. Un bloc trop étroit pour trois lettres ne montre que sa
  couleur ; ceux trop fins pour le doigt sont réunis en un bloc hachuré.
- **Ce qui n'a pas de nom** est toujours montré : « occupé, sans nom », « au repos », et « non attribué », ce qu'on ne sait pas. Avec le temps propre de
  tous les postes, cela fait cent pour cent, à la microseconde près.
- **Une piste est un seul fil** : le fil principal, un worker, une carte graphique, une mémoire. Deux fils qui travaillent en même temps ne
  s'additionnent pas. Passé douze fils, les autres se réunissent en une piste, qui dit que sa somme n'est pas du temps écoulé.
- **Ce que l'appareil ne donne pas est « absent »**, avec la raison, jamais zéro. **Ce que l'app déclare** (sa carte graphique, sa mémoire, ses pistes à
  elle) est montré comme déclaré, pas comme mesuré.
- **Comparer** : choisis un autre profil dans « Comparer, chercher ». Le classement dit ce qui a grossi et maigri, le graphe le montre en couleur. Les
  règles sont celles de « Comparer » : même cible, scénario, durée, appareil. Les valeurs sont en part du temps écoulé ; un écart compte s'il dépasse
  le bruit des passages, un cinquième de pour cent du temps et un dixième de ce que le poste prenait (pour la mémoire : 1 Mio et un vingtième).
  Pour des échantillons, il doit dépasser aussi deux fois la racine de leur nombre, le hasard du comptage.

**Un profil ralentit ce qu'il regarde.** Il dit combien (`cout`), et ses chiffres ne servent pas de mesure de vitesse : pour cela, `mesurer`. Il ne
se range donc pas avec les relevés, et une version de l'outil qui ne connaît pas les profils ne les voit pas.

### Dans un navigateur

| Piste | Source | Chrome, Edge | Firefox | Safari, iPhone |
| --- | --- | --- | --- | --- |
| Fil principal | ce que l'app nomme : `atboardLab` | oui | oui | oui |
| Fil principal | `performance.measure` | 28 | 38 | 11 |
| Fil principal, fonction par fonction | JS Self-Profiling, une pile toutes les 10 ms | 94, avec son en-tête | non | non |
| Workers | ce qu'ils nomment, avec `/__vue/lab/ouvrier.js` | oui | oui | oui |
| Carte graphique | ce que l'app chronomètre et envoie | selon l'app | selon l'app | selon l'app |
| Mémoire, vue du navigateur | `measureUserAgentSpecificMemory`, sinon `performance.memory` | oui | non | non |
| Mémoire, déclarée par l'app | `atboardLab.memoire` | oui | oui | oui |

- **Nommer** ce qui prend du temps marche partout, iPhone compris : c'est ce que ton app a de mieux à faire ([modules.md](modules.md), « Nommer ce qui
  prend du temps »). Sans rien nommer, il ne reste que les piles, et seulement dans Chrome et Edge.
- **Les piles** demandent que l'app réponde avec l'en-tête `Document-Policy: js-profiling`, en développement. Les scripts d'un autre site n'y
  paraissent pas ([MDN](https://developer.mozilla.org/en-US/docs/Web/API/JS_Self-Profiling_API), [la proposition](https://wicg.github.io/js-self-profiling/)).
- **La carte graphique** : en WebGL, une page la chronomètre par `EXT_disjoint_timer_query`, dans Chrome et Firefox, là où l'appareil le permet ;
  Safari n'a pas cette extension. Le résultat arrive quelques images plus tard : envoie-le alors.
- **La mémoire** a deux arbres, jamais additionnés : ce que voit le navigateur, et ce que déclare l'app. `performance.memory` compte aussi ce que le
  JavaScript retient ailleurs, la mémoire de WebAssembly par exemple ; `measureUserAgentSpecificMemory`, plus fine, demande une page isolée
  (`crossOriginIsolated`).
- **Une app ouverte dans deux onglets** : les workers de l'autre onglet répondent aussi. Ferme-le.

D'après MDN et ses tables de compatibilité, lues en décembre 2026.

### Sur la machine

Rien ne s'installe : le Lab se sert de ce qui est là.

| Cible | Avec | Ce que ça donne |
| --- | --- | --- |
| une commande qui lance Node | `--cpu-prof` ([Node](https://nodejs.org/api/cli.html#--cpu-prof)), par `NODE_OPTIONS` : un `npm run` y passe aussi | une piste par processus ou worker, fonction par fonction |
| une autre commande | `perf record -e cpu-clock -F 99 -g` | une piste par fil, fonction par fonction |
| un service, un conteneur, des processus | `perf`, sur leurs processus, sans les redémarrer | de même, le temps hors du processeur « au repos » |
| les mêmes, sans `perf` | `/proc` | le processeur par programme et par fil, la mémoire par programme |

- **`perf` absent** : le profil le dit. Le paquet s'appelle `linux-perf` (Debian) ou `linux-tools` (Ubuntu) ; l'installer est ton choix, pas celui
  de l'outil. Sinon, enregistre ailleurs et importe.
- **`perf` refuse** : `kernel.perf_event_paranoid` borne ce qu'un compte ordinaire peut regarder, et certaines distributions le ferment
  tout à fait ([documentation du noyau](https://docs.kernel.org/admin-guide/perf-security.html)).
- **Des noms « (inconnue) »** : le programme est compilé sans ses symboles, ou sans pointeur de cadre (`-fno-omit-frame-pointer`).
- **Le coût** : pour une commande, le temps qu'elle prend en plus, comparé à une exécution sans rien ; pour un service, ce que prend `perf` à côté.
  Une commande se joue donc deux fois avant le premier passage.

### Un profil enregistré ailleurs

« Place et import », dans la fenêtre du Lab (24 Mo au plus), ou `atboard lab profil importer <fichier>`. Compressé (gzip) ou non :

| Fichier | D'où il vient |
| --- | --- |
| `.cpuprofile` | Node, ou l'onglet Performances ([`Profiler.Profile`](https://chromedevtools.github.io/devtools-protocol/tot/Profiler/#type-Profile)) |
| trace de Chrome, `.json` ou `.json.gz` | l'onglet Performances, « Save profile » ; sans échantillon de JavaScript, ses intervalles |
| profil de Firefox | enregistré depuis [profiler.firefox.com](https://profiler.firefox.com), pas le fichier brut ; formats jusqu'à 79 (`docs-developer/CHANGELOG-formats.md`, dépôt `firefox-devtools/profiler`), sauf le binaire `.jslb` |
| sortie de `perf script` | `perf record -e cpu-clock -g …`, puis `perf script -F comm,pid,tid,time,period,event,ip,sym,dso` |
| piles repliées, `a;b;c 12` | [FlameGraph](https://www.brendangregg.com/flamegraphs.html), et la plupart des profileurs d'autres langages |

Un import se compare à un autre import du même outil, sans verdict : il n'a qu'un passage, donc pas de bruit connu.

### Au terminal

```text
atboard lab profil <cible> [--scenario S] [--duree s] [--passages N] [--etiquette T] [--attendre s] [--main] [--comparer]
atboard lab profil voir [profil]                  « dernier » si on ne dit rien
atboard lab profil comparer [avant] [après]       « precedent » et « dernier » si on ne dit rien
atboard lab profil importer <fichier> [--cible C] [--etiquette T]
atboard lab profil liste
atboard lab profil effacer <profil>
```

Le classement vient en tête, `--json` compris (`classement`). Pour lire : `--piste`, `--tri propre|total|appels|image`, `--par nom|famille|fichier|module|bibliotheque`,
`--chercher`, `--nombre`, et `--arbre` pour les appels. Les codes de sortie sont ceux de `lab`. `--comparer` : pour une page, de main à la tâche, sur
le même appareil ; pour un programme, depuis son profil d'avant.

### Le fichier d'un profil

Dans `lab/profils/`, un fichier JSON par profil. `v` est le numéro du format.

```json
{
  "v": 1, "id": "20260105-090000-3fa9", "t": 1767603600, "origine": "mesure",
  "cible": "app", "genre": "page", "scenario": "usage", "protocole": {"chauffe": 5, "duree": 15, "passages": 2},
  "noms": [["image", "", "", 0, ""], ["physique", "moteur", "src/moteur.js", 12, ""]],
  "pistes": [{"id": "fil", "titre": "Fil principal", "ressource": "processeur", "source": "…", "unite": "µs", "declare": false, "pas": 0, "cumule": false,
              "durees": [15000000, 15000000], "images": [900, 899], "reunis": 0,
              "parents": [-1, 0, 1], "noms": [-1, 0, 1], "propre": [[9000000, 2000000, 4000000], [9100000, 1900000, 4000000]], "appels": [0, 1799, 1799]}],
  "absents": [{"ressource": "carte_graphique", "titre": "Carte graphique", "raison": "…"}],
  "cout": {"valeur": 0.2, "unite": "% du fil principal, pour noter les noms"}, "avertissements": []
}
```

- `noms` : le nom, la famille, le fichier, la ligne, la bibliothèque. Les pistes y renvoient par leur rang.
- Un arbre tient en colonnes : `parents` (un parent vient avant ses enfants ; le nœud 0 est la racine), `noms`, `propre` (une colonne par passage, en
  microsecondes entières, ou en octets), `appels` (tous passages réunis). Le temps propre de la racine est le « non attribué ». Le total se calcule.
- Il est borné : 20 000 nœuds par piste, 6 000 noms, 120 niveaux. Le reste se réunit en « (petits postes) », sans perdre une microseconde.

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

Le chiffre d'une page vient de la sonde elle-même : c'est un minimum. Ce qu'elle pèse, et ce qui le borne :

| Quand | Ce qui se passe |
| --- | --- |
| Lab éteint | aucune adresse servie, aucun fichier |
| Lab allumé, rien à mesurer | un fichier de moins de 8 Ko, une question au service quand la page s'ouvre ou redevient visible ; ni minuteur, ni observateur |
| pendant une session | le reste du code se charge ; un minuteur de 8 ms et une boucle d'images. Dans Node, 1,5 à 2 % d'un cœur, réveils compris |
| l'envoi | quelques Ko toutes les cinq secondes environ, et jamais au milieu d'un geste, sauf s'il dure plus de quatre secondes |
| sur le disque du serveur | à chaque envoi, deux lignes ajoutées et deux petits fichiers réécrits, quelle que soit la longueur de la session |

**Tout ce que garde le Lab tient en 60 Mo.** Au-delà, les plus vieux résultats s'effacent seuls, d'où qu'ils viennent ; une référence reste toujours.
« Place et import », au bas de la fenêtre, dit la place prise et permet d'effacer.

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

La page mesurée et le code mesuré ne sont pas de confiance. Un fichier importé non plus.

- **Un relevé reçu est refait clé par clé** : des mesures connues, des nombres dans leurs bornes, des raisons prises dans une liste.
  Aucun texte de la page, aucune adresse avec ses paramètres, aucun compte, aucune position n'y entre. Le reste est écarté.
- **Un profil, reçu ou importé, est refait de même** : des nombres entiers dans leurs bornes, et des noms nettoyés. Un nom perd ses adresses, ses
  paramètres, ses comptes et ses longs numéros ; un fichier perd son hôte et son dossier personnel. Ils se montrent comme du texte, jamais comme du HTML.
- **Une session est refaite de même**, morceau par morceau : des sortes de gestes prises dans une liste, des nombres bornés, des noms nettoyés. Elle ne
  commence seule que dans le navigateur d'où tu l'as ouverte, par un cookie qui ne vaut que pour elle ; ailleurs, l'app demande « Commencer ». Un appareil
  « prêt à mesurer » n'en ouvre aucune. Tu l'arrêtes de l'app ou de la page, et tu l'effaces quand tu veux.
- **Un import de la page se lit dans un programme à part**, à la mémoire et au temps bornés : 24 Mo reçus, 64 Mo décompressés, 90 secondes. Rien de ce
  qu'il contient ne s'exécute, et le fichier d'origine n'est pas gardé.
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
