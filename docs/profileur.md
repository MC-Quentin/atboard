# Un profil entier, dans Firefox Profiler

Quelle fonction a été appelée, par qui, quand, combien de temps, sur quel fil. C'est Chrome qui enregistre, avec son propre profileur ; c'est
[Firefox Profiler](https://profiler.firefox.com) qui montre, servi par Atboard. Aucun profil ne part ailleurs.

**À l'essai.** L'import et la lecture sont vérifiés sous Node, sur de vrais échantillons de V8. Rien n'a encore été essayé dans un vrai Chrome.

La fenêtre du Lab (« Outils », « Lab ») commence par « Enregistrer un profil », puis la liste de ceux qui sont gardés : touche un nom, l'afficheur s'ouvre.

## En enregistrer un toi-même, sans rien installer

Sur un ordinateur, avec Chrome :

1. Ouvre ton app, puis ses outils : Cmd+Option+I sur Mac, F12 ailleurs.
2. Onglet « Performances » : touche le rond, sers-toi de l'app, touche-le encore. Quelques secondes suffisent.
3. La flèche vers le bas enregistre le fichier.
4. Dans la fenêtre du Lab, dis à quelle version il appartient (la branche principale, une tâche, ou « inconnue »), puis « Importer le fichier ». Atboard ne la devine pas.

Ou `atboard lab trace importer <fichier>`, qui donne l'adresse à ouvrir.

## D'un toucher, sur une machine jumelée

Si un ordinateur est jumelé et que tu lui as accordé « Navigateur » ([navigateur.md](navigateur.md)) :

1. Choisis la version : la branche principale, ou celle d'une tâche en cours. Puis « Enregistrer un profil » : l'app s'ouvre sur cette machine, dans une fenêtre de Chrome à
   part. Si l'aperçu de cette version n'est pas prêt, il se prépare d'abord, et la fenêtre le dit.
2. Va à l'endroit à mesurer, puis « Commencer ». L'enregistrement part quand la fenêtre de Chrome est à l'écran.
3. Sers-toi de l'app **dans cette fenêtre**, toi-même. Une minute au plus.
4. « Arrêter » : le profil arrive dans la liste.

Ce sont les ordres dont un agent se sert déjà, aucun de plus. Un agent qui s'en sert à ce moment-là occupe la machine, et inversement.

## Par un agent, sur la même machine

```
atboard navigateur ouvrir
atboard navigateur profiler toucher '#jouer' + attendre 500
```

Le même enregistrement, sans les mains. L'app n'est pas rechargée, et n'a besoin ni de la sonde ni d'un en-tête.

## Un agent, de bout en bout

1. Commite et pousse : c'est cette version-là qui sera mesurée.
2. Depuis le dossier de la tâche : `atboard navigateur profiler --comparer --page /carte toucher '#jouer' + attendre 3000`.
3. L'aperçu de la tâche se prépare s'il manque. Après huit minutes, la commande rend la main : relance-la, elle reprend.
4. Elle ouvre la branche principale sur la machine, fait ces gestes sous le profileur, puis recommence sur la version de la tâche.
5. Elle rend la machine, garde les deux profils, et dit l'écart. `--json` se met avant les gestes.
6. Lis d'abord les « Attention » : des conditions différentes expliquent un écart à elles seules.
7. Recommence deux fois. Un écart qui ne revient pas n'en est pas un.
8. `atboard lab trace appels <fonction> <trace>` dit qui appelle une fonction devenue plus lourde.
9. Après une correction, compare à la trace d'avant : `atboard lab trace comparer <avant> dernier` ; `reference <trace>` l'empêche de s'effacer.
10. Sans machine jumelée et accordée, la commande dit quoi demander au propriétaire : en jumeler une, ou importer un profil de chaque version.

Personne n'a à être là, mais la machine est allumée, le compagnon lancé, la session ouverte et l'écran ni éteint ni verrouillé : `profiler` refuse une fenêtre cachée.

## Comparer deux profils

```text
atboard lab trace comparer <avant> <apres>      un identifiant, « dernier » ou « reference » ; --fil, --tri propre|total, --chercher M, --nombre N, --json
```

Par fil et par fonction, en temps propre et total, **rapporté à la durée** de chaque enregistrement. Une fonction se reconnaît à son nom et à son fichier, pas à sa ligne.

- **Un écart n'est annoncé que s'il sort du bruit d'échantillonnage** (trois écarts types), et s'il passe 0,2 % de la durée et un dixième de sa valeur. Les autres sont comptés, pas montrés.
- **Ce qui change d'un passage à l'autre n'est pas dans ce bruit** : chaleur, réseau, ramasse-miettes. Un seul passage de chaque côté ne le mesure pas.
- **En tête, ce qui diffère** : machine, navigateur, carte graphique, gestes, durées très inégales, code réduit contre non réduit, profil incomplet, même commit des deux côtés.
- **Code réduit** (« minifié ») : un nom raccourci peut désigner une autre fonction d'une version à l'autre. Mesure des constructions non réduites.

Dans la fenêtre, « Comparer » ouvre les deux dans Firefox Profiler, dans sa propre vue de comparaison. Elle ne dit ni le bruit ni les conditions.

## Ce qu'on y lit

| Dans l'afficheur | D'où ça vient | Nature |
| --- | --- | --- |
| « Arbre d'appels », « Graphique en flammes », « Graphique des piles » | une pile environ toutes les 0,1 à 0,25 ms, sur chaque fil qui a du JavaScript | **estimé** |
| Marqueurs : tâches, style, mise en page, ramasse-miettes, `performance.measure`, et ce que l'app nomme | le début et la fin que Chrome a notés | **mesuré** |
| « Réseau » | l'envoi et la fin de chaque requête | **mesuré** |
| `GPUTask`, processus graphique | quand ce processus a travaillé | **mesuré**, mais voir plus bas |

- **Une fonction plus courte que le pas peut manquer**, et son temps n'est juste qu'en moyenne, sur beaucoup d'appels. 100 µs est le plus fin que Chrome accepte par une
  trace (`src/profiler/tracing-cpu-profiler.cc`, dépôt `v8/v8`) ; cela ne se règle pas.
- **Le nombre d'appels n'y est pas.** Aucun échantillon ne peut le dire.
- **La carte graphique** : on voit quand le processus graphique de Chrome est occupé. Ni le temps passé sur la carte elle-même, ni quelle passe ou quel shader.
  Pour cela, l'app doit se chronométrer ([lab.md](lab.md), « Où part le temps, au terminal »). Ces durées-là n'ont pas d'heure, ou ont celle d'une autre horloge :
  elles ne paraissent pas dans le profil. Il faudrait étalonner les deux horloges.
- **Une trace incomplète le dit** : Chrome signale que sa mémoire était pleine, et le profil est marqué « incomplet ». Un fichier abîmé ou coupé en route est refusé.
  Pour une trace importée, Atboard ne peut pas le savoir : le fichier de l'onglet Performances ne le dit pas.

## Ce que l'app nomme, dans le profil

Ce que ton app dit à `atboardLab` ([modules.md](modules.md), « Nommer ce qui prend du temps ») devient un marqueur, avec son début, sa fin et son fil, workers compris.

- **Sur une machine jumelée**, tout seul : la sonde l'apprend quand l'enregistrement part, et s'arrête avec lui.
- **À la main** : `atboardLab.marquer()` dans la console, juste avant d'enregistrer. Cela vaut jusqu'au prochain chargement de la page.

Le reste du temps, rien ne s'écrit. Au-delà de 100 000 noms par fil, un dernier marqueur dit que la suite manque.

## Lire un profil au terminal

Pour un agent : les mêmes échantillons, comptés de la même façon. `--json` partout ; sans nom de trace, la dernière.

```text
atboard lab trace fonctions [trace]             les plus lourdes, fil par fil ; --tri propre|total, --chercher M
atboard lab trace appels <fonction> [trace]     qui l'appelle, et où va son temps
atboard lab trace nommes [trace]                ce que l'app a nommé, et quand
        --fil principal                         un seul fil
        --de 1.2 --a 1.5                        cet intervalle, en secondes depuis le début de l'enregistrement
        --nombre 20                             lignes par fil
```

- **Temps propre** : ce que la fonction prend elle-même. **Temps total** : avec ce qu'elle appelle ; une fonction qui s'appelle elle-même n'y compte qu'une fois.
- **Un nom qui en désigne plusieurs** est refusé, et la réponse les donne, à recopier entre guillemets : `"physique app.js:10"`.
- **Un intervalle de quelques millisecondes** ne tient qu'à quelques dizaines d'échantillons : lis-le comme un ordre de grandeur.
- Une trace de 300 Mo se lit en cinq secondes environ, sans tenir en mémoire.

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
même. Il n'est pas construit : il faudrait ajouter trois ordres à la liste du compagnon, les envoyer aussi à chaque worker, et recoudre ces comptes avec les noms du profil.

## Sur iPhone

Une page ne peut pas le faire elle-même : Safari ne donne aucune pile. La fenêtre du Lab le dit, et propose la mesure rapide. Branché à un Mac, oui, d'après la documentation : l'inspecteur web
[s'attache au téléphone](https://webkit.org/web-inspector/enabling-web-inspector/), son onglet Timelines échantillonne le JavaScript et
[exporte l'enregistrement](https://webkit.org/web-inspector/timelines-tab/) ; le fichier porte les piles et leurs durées
(`TimelineRecording.js`, dépôt `WebKit/WebKit`), prises toutes les millisecondes.
L'afficheur ne lit pas ce format : il faudrait un convertisseur. Ni essayé, ni construit. Ce qu'il coûterait :

- **Le cœur est petit** : des piles et leurs durées vers un profil que l'afficheur ouvre déjà, de l'ordre de deux cents lignes, et ses tests.
- **Le risque est le format** : il n'est pas documenté, et change avec Safari. Il faut un vrai fichier pour commencer, puis un essai à chaque version majeure.
- **Ce qui manquerait** : dix fois moins d'échantillons qu'avec Chrome, donc rien sous dix millisecondes ; et rien de la carte graphique.
- **Le geste reste à la main** : un câble, un Mac, Safari, un fichier à importer. Aucun programme d'Atboard ne peut le lancer.

## L'afficheur

- **Firefox Profiler, sous licence MPL-2.0**, dépôt `firefox-devtools/profiler`, à un commit fixé, plus `atboard/lab/firefox-profiler/atboard.patch`. Cette licence s'attache à ses fichiers, pas à Atboard.
  L'archive, 1,8 Mo, porte la licence, le commit d'origine, le correctif entier et les avis des bibliothèques (`LICENCE.txt`, `SOURCE.txt`, `atboard.patch.txt`, `TIERS.txt`).
- **Ce que le correctif change** dans l'import d'une trace de Chrome : dès qu'un worker tournait, les fonctions du fil principal prenaient le nom de celles du
  worker ; il ne gardait qu'un échantillon toutes les 0,5 ms ; le réseau n'avait pas de durée. Dans la comparaison, il choisit le fil principal et garde les durées telles
  quelles. Il retire aussi l'envoi d'un profil et les liens partagés.
- **Ce que l'import perd encore** : les flux d'un événement à l'autre, les compteurs, une partie des détails de chaque marqueur.
- **Pourquoi pas [Perfetto](https://perfetto.dev)** : il lit ces traces, mais ses vues partent de la frise et de requêtes SQL, pas de la fonction et de ses appelants.
- **Il est enfermé** : sa politique de contenu n'accepte que ses propres scripts, et ne le laisse lire que lui-même et les traces.

**D'où il vient.** L'archive est jointe aux versions publiées d'Atboard. Une fois le Lab allumé, le service la prend seul, à son démarrage ou quand la fenêtre s'ouvre, et la
range dans l'état de l'installation : peu importe l'installateur, et la version d'où l'on vient, 0.9.0 comprise. Il ne pose que celle dont l'empreinte est
écrite dans le dépôt (`afficheur.sha256`), et la vérifie encore avant de la servir. Si elle manque ou diffère, le reste marche, la fenêtre dit pourquoi, et
`atboard lab afficheur` réessaie. Dans un clone, elle se construit : `atboard/lab/firefox-profiler/construire.sh <dossier vide>`, avec git et Node 24.

## Publier l'archive

Pour qui publie une version d'Atboard. Le bouton « Publier » ne joint rien : si `afficheur.sha256` a changé depuis la dernière version, publie au terminal.

1. Sur le commit à publier, dans `atboard/lab/firefox-profiler` : `sha256sum -c afficheur.sha256` dit « OK » pour SON archive.
2. Crée la version avec `gh`, en lui donnant le chemin de l'archive en plus de l'étiquette et du commit. Il la garde en brouillon tant que le fichier n'est pas envoyé :
   personne ne la voit sans lui.
3. Relis-la : elle n'est plus en brouillon, et le `digest` de `afficheur.zip` est l'empreinte écrite.

- **Deux constructions n'ont pas les mêmes octets** : si l'archive est perdue, reconstruis-la et commite la nouvelle empreinte.
- **Si l'archive n'a pas changé**, rien à joindre : les installations la trouvent dans la version qui la porte déjà, à ne pas supprimer.
- **Oubliée**, elle se joint après coup à la version publiée, par `gh` ou sur sa page GitHub.

## Ce qui est gardé

Les traces, dans `lab/traces/`, telles que Chrome les a écrites, lisibles du seul compte de l'outil et servies au propriétaire seul. 500 Mo en tout : au-delà, les plus
anciennes s'en vont. **Une référence ne s'efface jamais seule** (« Garder » dans la liste), et les références tiennent dans la moitié de la place. Une trace porte les
adresses de ton app et les noms de ses fonctions. 24 Mo au plus chacune, compressée ; la page compresse avant d'envoyer.

Avec chacune : le commit, la branche, la machine, le navigateur, la carte graphique, la durée, les gestes, et si le code était réduit. Ce qui ne se sait pas est dit « inconnu ». Un texte saisi
n'est jamais noté.

```text
atboard lab trace liste
atboard lab trace voir [trace]          « dernier » si on ne dit rien ; donne l'adresse à ouvrir
atboard lab trace importer <fichier> [--nom N] [--version main | <tâche> | inconnue]
atboard lab trace fonctions | appels | nommes | comparer …    plus haut
atboard lab trace reference <trace> [--retirer]
atboard lab trace temoin [trace]
atboard lab trace effacer [trace]
```

## Et une application mobile ?

Sur le papier : rien de ceci n'est construit ni essayé. Deux sortes d'application, parce que ce n'est pas le même profileur :

- **Une application web dans une coque** (WebView) : le temps part dans du JavaScript et du WebAssembly, comme dans un navigateur.
- **Une application au moteur natif**, compilée : il part dans du C++, du Rust, du Swift ou du Kotlin. Un profileur de page n'y voit rien.

| | Qui enregistre | Ce qu'il exporte | L'afficheur le lit ? |
| --- | --- | --- | --- |
| Android, coque web | la WebView, par les [outils de Chrome](https://developer.chrome.com/docs/devtools/remote-debugging/webviews) | la trace JSON de Chrome, a priori la même | oui a priori ; à confirmer sur un vrai fichier |
| Android, natif | [simpleperf](https://android.googlesource.com/platform/system/extras/+/master/simpleperf/doc/README.md) | `perf.data` | oui, une fois converti par ses propres scripts |
| Android, tout le système | [Perfetto](https://perfetto.dev/docs/getting-started/cpu-profiling) | sa trace, en protobuf | pas telle quelle ; `trace_processor` [convertit vers Firefox Profiler](https://perfetto.dev/docs/quickstart/traceconv) |
| iPhone, coque web | [l'inspecteur web de Safari](https://webkit.org/blog/13936/enabling-the-inspection-of-web-content-in-apps/) | un enregistrement JSON, format non documenté | non : un convertisseur à écrire (« Sur iPhone », plus haut) |
| iPhone, natif | Instruments, ou sa commande [`xctrace`](https://keith.github.io/xcode-man-pages/xctrace.1.html) (copie de son manuel) | un dossier `.trace`, et du XML par `xctrace export` | non : un convertisseur à écrire ou à reprendre |

**Android, coque web**

- **À préparer** : l'application appelle `WebView.setWebContentsDebuggingEnabled(true)`, dans une version d'essai seulement. L'attribut `debuggable` du manifeste n'y change rien.
- **À installer** : `adb`, sur l'ordinateur où le téléphone est branché (Mac, PC ou Linux), et Chrome pour le faire à la main.
- **Les noms** : les cartes de source de la construction, ou une construction non réduite.
- **Sans personne** : non établi. Les outils de Chrome passent par `adb`, et le compagnon jumelé devrait pouvoir faire de même sur un port local ; que l'enregistrement
  y accepte les mêmes catégories reste à essayer.

**Android, natif**

- **À préparer** : `<profileable android:shell="true"/>` dans [le manifeste](https://developer.android.com/guide/topics/manifest/profileable-element), à partir d'Android 10 ; sinon une version `debuggable`, dont les temps ne valent
  pas ceux d'une version publiée. Pour les piles de Perfetto, sa documentation demande Android 15.
- **À installer** : `adb`, Python, et simpleperf avec ses scripts, sur Linux, Mac ou Windows.
- **À convertir** : `gecko_profile_generator.py`, [fourni avec lui](https://android.googlesource.com/platform/system/extras/+/master/simpleperf/doc/scripts_reference.md), ou `simpleperf report-sample --protobuf`. Firefox Profiler ouvre les deux ;
  Atboard, lui, n'accepte et ne lit au terminal que les traces de Chrome.
- **Les symboles** : les `.so` non réduits de CETTE construction (ceux de l'application installée n'en ont plus), et le fichier de correspondance si le Kotlin ou le Java est raccourci.
- **Sans personne** : l'enregistrement est une commande, téléphone branché et autorisé une fois. Les gestes dans l'application sont à rejouer par un autre moyen.

**iPhone, coque web**

- **À préparer** : `isInspectable = true` sur la `WKWebView` (iOS 16.4 ; c'est « non » par défaut), et « Inspecteur web » dans les réglages de Safari du téléphone.
- **À installer** : rien de plus que Safari, sur un Mac.
- **Les noms** : comme sur Android.
- **Sans personne** : non établi. Aucune commande officielle trouvée pour lancer cet enregistrement ou l'exporter.

**iPhone, natif**

- **À préparer** : une application signée pour le développement, et [le mode développeur](https://developer.apple.com/videos/play/wwdc2022/110344/) du téléphone (iOS 16).
- **À installer** : Xcode, sur un Mac.
- **À convertir** : `xctrace export --xpath` donne du XML, à transformer en profil. Aucune documentation d'Apple trouvée sur son schéma. Un convertisseur libre existe
  (`instruments-to-gecko`, qui n'est ni d'Apple ni de Mozilla) : à lire avant d'écrire le nôtre.
- **Les symboles** : le `.dSYM` de CETTE construction. Il ne vaut que si [son identifiant est celui du binaire](https://developer.apple.com/documentation/xcode/locating-a-missing-debug-symbol-file) ; `xctrace symbolicate --dsym` l'applique.
- **Sans personne** : en partie, d'après le manuel. `xctrace record` prend le modèle, l'appareil, l'application et une durée (`--template`, `--device`, `--attach`, `--time-limit`), et `--no-prompt` passe
  les questions. Les gestes dans l'application demandent un autre outil.

**Ce qui vaut pour les quatre** : un téléphone chaud ralentit, et fausse une comparaison ; un simulateur ou un émulateur ne dit pas ce que fera le vrai appareil ; le temps de chaque
passe de la carte graphique demande d'autres outils encore.

**Dans quel ordre le construire**

1. **Garder les symboles de chaque construction**, rangés par commit. Sans eux, un profil natif est illisible.
2. **Android, coque web** : l'import et l'afficheur existent, il manque le passage par `adb`. Commencer par un fichier enregistré à la main, importé tel quel.
3. **Android, natif** : accepter un profil déjà converti, le lire au terminal, puis faire lancer simpleperf par le compagnon.
4. **iPhone, natif** : `xctrace` sur un Mac jumelé, et le convertisseur. Le plus gros morceau, à commencer par un vrai fichier.
5. **iPhone, coque web** : en dernier. Format non documenté, et geste à la main.
