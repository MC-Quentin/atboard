# Un profil entier, dans Firefox Profiler

Quelle fonction a été appelée, par qui, quand, combien de temps, sur quel fil. C'est Chrome qui enregistre, avec son propre profileur ; c'est
[Firefox Profiler](https://profiler.firefox.com) qui montre, servi par Atboard. Aucun profil ne part ailleurs.

**À l'essai.** L'import et la lecture sont vérifiés sous Node, sur de vrais échantillons de V8. Rien n'a encore été essayé dans un vrai Chrome.

## En enregistrer un toi-même, sans rien installer

Sur un ordinateur, avec Chrome :

1. Ouvre ton app, puis les outils de développement, onglet « Performances ».
2. Enregistre, fais ce que tu veux comprendre, arrête. Quelques secondes suffisent.
3. La flèche vers le bas, « Enregistrer le profil ».
4. Dans la page d'Atboard : « Plus », « Lab », « Importer une trace de Chrome », puis touche son nom : l'afficheur s'ouvre.

Ou `atboard lab trace importer <fichier>`, qui donne l'adresse à ouvrir.

## Par un agent, sur une machine jumelée

```
atboard navigateur ouvrir
atboard navigateur profiler toucher '#jouer' + attendre 500
```

Le même enregistrement, sans les mains ([navigateur.md](navigateur.md)). L'app n'est pas rechargée, et n'a besoin ni de la sonde ni d'un en-tête.

## Ce qu'on y lit

| Dans l'afficheur | D'où ça vient | Nature |
| --- | --- | --- |
| « Arbre d'appels », « Graphique en flammes », « Graphique des piles » | une pile environ toutes les 0,1 à 0,25 ms, sur chaque fil qui a du JavaScript | **estimé** |
| Marqueurs : tâches, style, mise en page, ramasse-miettes, `performance.measure` | le début et la fin que Chrome a notés | **mesuré** |
| « Réseau » | l'envoi et la fin de chaque requête | **mesuré** |
| `GPUTask`, processus graphique | quand ce processus a travaillé | **mesuré**, mais voir plus bas |

- **Une fonction plus courte que le pas peut manquer**, et son temps n'est juste qu'en moyenne, sur beaucoup d'appels. 100 µs est le plus fin que Chrome accepte par une
  trace (`src/profiler/tracing-cpu-profiler.cc`, dépôt `v8/v8`) ; cela ne se règle pas.
- **Le nombre d'appels n'y est pas.** Aucun échantillon ne peut le dire.
- **La carte graphique** : on voit quand le processus graphique de Chrome est occupé. Ni le temps passé sur la carte elle-même, ni quelle passe ou quel shader.
  Pour cela, l'app doit se chronométrer ([lab.md](lab.md), « Où part le temps »).
- **Une trace incomplète le dit** : Chrome signale que sa mémoire était pleine, et le profil est marqué « incomplet ». Un fichier abîmé ou coupé en route est refusé.
  Pour une trace importée, Atboard ne peut pas le savoir : le fichier de l'onglet Performances ne le dit pas.

## Juger l'outil : la page témoin

Une page dont les réponses sont connues, servie à `/__versions/lab/temoin/` (le lien est dans le Lab) et, pour le navigateur piloté, à `/__vue/lab/temoin/`. Enregistre,
« Lancer », arrête, importe. Puis `atboard lab trace temoin` met côte à côte ce qui était demandé, ce que la page a chronométré, et ce que le profil en dit.

Joué sous Node, cinq fois, sur une machine partagée et chargée ; l'écart est celui du profil au temps chronométré, ou demandé :

| Ce qui est fait | En vrai | Écart du profil |
| --- | --- | --- |
| `racine` → `milieu` → `feuille` | 450 ms | −2 à −8 % |
| `milieu` | 400 ms | −2 à −6 % |
| `feuille`, appelée par `milieu` | 300 ms | −1 à −7 % |
| `feuille`, appelée par `voisine` | 100 ms | −2 à −13 % |
| un worker, en même temps | 500 ms | −3 à −4 % |
| WebAssembly | environ 390 ms | 0 à −2 % |
| une requête retenue | 300 ms | 0 : mesurée |
| `petite`, deux millions d'appels | environ 20 ms en tout | −1 à −31 % ; `petite` elle-même manque souvent, V8 l'ayant fondue dans `boucle` |

Un profil dit donc où part le temps, à quelques pour cent près pour ce qui dure cent millisecondes ; en dessous de vingt, il ne donne qu'un ordre de grandeur.

## Le nombre exact d'appels

`Profiler.startPreciseCoverage` avec `callCount` le donne : 2 000 000 sur 2 000 000 dans la page témoin. Son prix, sous Node : la boucle de toutes petites fonctions prend six
fois plus de temps, un gros tri jusqu'à une fois et demie ; tout revient à la normale ensuite. Il compte, mais fausse les durées : ce serait un enregistrement à part, jamais le
même. Il n'est pas construit.

## Sur iPhone

Une page ne peut pas le faire elle-même : Safari ne donne aucune pile. Branché à un Mac, oui, d'après la documentation : l'inspecteur web
[s'attache au téléphone](https://webkit.org/web-inspector/enabling-web-inspector/), son onglet Timelines échantillonne le JavaScript et
[exporte l'enregistrement](https://webkit.org/web-inspector/timelines-tab/) ; le fichier porte les piles et leurs durées
(`TimelineRecording.js`, dépôt `WebKit/WebKit`), prises toutes les millisecondes.
L'afficheur ne lit pas ce format : il faudrait un convertisseur. Ni essayé, ni construit.

## L'afficheur

- **Firefox Profiler, sous licence MPL-2.0**, dépôt `firefox-devtools/profiler`, à un commit fixé, plus `atboard/lab/firefox-profiler/atboard.patch`. Cette licence s'attache à ses fichiers, pas à Atboard ;
  sa source et nos changements sont publics. L'archive pèse 1,7 Mo.
- **Ce que le correctif change** dans l'import d'une trace de Chrome : dès qu'un worker tournait, les fonctions du fil principal prenaient le nom de celles du
  worker ; il ne gardait qu'un échantillon toutes les 0,5 ms ; le réseau n'avait pas de durée. Il retire aussi l'envoi d'un profil et les liens partagés.
- **Ce que l'import perd encore** : les flux d'un événement à l'autre, les compteurs, une partie des détails de chaque marqueur.
- **Pourquoi pas [Perfetto](https://perfetto.dev)** : il lit ces traces, mais ses vues partent de la frise et de requêtes SQL, pas de la fonction et de ses appelants.
- **Il est enfermé** : sa politique de contenu n'accepte que ses propres scripts, et ne le laisse lire que lui-même et les traces.
- **L'archive n'est pas dans le dépôt** : `atboard/lab/firefox-profiler/construire.sh <dossier vide>` la fabrique, avec git et Node 24. Sans elle, le Lab le dit.

## Ce qui est gardé

Les cinq dernières traces, dans `lab/traces/`, telles que Chrome les a écrites, lisibles du seul compte de l'outil et servies au propriétaire seul. Une trace porte les
adresses de ton app et les noms de ses fonctions. 24 Mo au plus, compressée ; la page compresse avant d'envoyer.

```text
atboard lab trace liste
atboard lab trace voir [trace]          « dernier » si on ne dit rien ; donne l'adresse à ouvrir
atboard lab trace importer <fichier> [--nom N]
atboard lab trace temoin [trace]
atboard lab trace effacer [trace]
```
