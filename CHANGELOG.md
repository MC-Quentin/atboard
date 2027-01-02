# Journal des versions

Ce qui change d'une version à l'autre, la plus récente en tête. Le numéro est celui de
l'étiquette `vX.Y.Z` que pose la publication d'une version ; le fichier `VERSION` ne sert qu'à un code pris sans git.

## À venir

**La page**

- « Travaux » devient l’accueil. Cherche une tâche, filtre celles à traiter ou déplie une ligne pour voir toutes ses actions.
  Les conversations récentes restent accessibles à gauche sur ordinateur. « Plus » devient « Outils ».
- « Tri » range les tâches en cours par priorité, activité récente, date de création ou nom. L'activité compte les messages autant que
  les commits : une tâche en pleine discussion ne recule plus faute de commit.
- Le haut de la page donne accès à la branche principale. « Travaux » et « Versions » distinguent les composants en production des versions publiées.
- Sur téléphone, les actions des profils passent sous leur titre. Dans « Machines », « Révoquer l’accès » se distingue de l’arrêt du navigateur.
  Depuis un essai, la page renvoie vers l’installation pour le jumelage et les réglages du projet.
- `./essai.sh --lab` permet d’essayer le Lab quand le projet ne l’a pas configuré.

**« Tester », à l'essai**

- **Un seul toucher, sur la fiche d'une tâche ou sur la branche principale** : sa version s'ouvre dans un onglet de ton navigateur, et son agent y joue des gestes, regarde et mesure.
  Rien à installer ; l'iPhone aussi. « Arrêter », ou fermer l'onglet, y met fin ([docs/tester.md](docs/tester.md)).
- **Une commande pour l'agent**, `atboard tester` : elle attend ton toucher, puis rend d'un coup la fluidité de chaque geste, ce qui a fait attendre, le plus lourd, le réseau, la mémoire,
  les erreurs et une image. `--comparer` rejoue les mêmes gestes sur la branche principale et dit l'écart hors du bruit.
- **L'agent agit avec ta session dans l'app**, une demi-heure au plus, sur cette version seulement. Il faut le Lab allumé et sa sonde dans l'app.
- **Rien de cela n'a tourné dans un vrai navigateur** : l'essai à faire est au bas du guide.
- L'accueil d'une tâche ne propose plus `atboard lab suite --comparer` quand Atboard sert l'app, mais `atboard tester`. La commande, elle, reste.

## 0.10.0 — 2027-01-02

**Avant de mettre à jour.** Il n'y a rien à changer. Six choses à savoir :

- **Rien de neuf ici n'a tourné dans un vrai Chrome**, ni sur un vrai Mac ou un vrai PC : ni l'enregistrement d'un profil, ni l'afficheur et la comparaison à l'écran, ni le
  navigateur des agents. Les tests parlent à un faux navigateur. Un essai de cinq minutes est écrit dans [docs/navigateur.md](docs/navigateur.md).
- **Des choses disparaissent de la fenêtre du Lab** : les sessions, leur ligne de temps et leurs causes, le classement et le graphe en flammes. Ce que tu as enregistré reste
  sur la machine, et se relit au terminal : `atboard lab session`, `atboard lab profil`.
- **Le navigateur des agents est éteint par défaut.** Une machine déjà jumelée ne gagne rien : il y faut une nouvelle ligne à coller, ton accord là-bas, puis « Accorder »
  dans la page.
- **L'afficheur des profils se prend seul**, une fois le Lab allumé : 1,8 Mo, joints à cette version sur GitHub, et posés seulement si leur empreinte est la bonne. S'ils
  manquent, tout le reste marche et le Lab dit quoi faire.
- **Une adresse de plus s'ouvre aux machines jumelées**, jumelage allumé : celle où elles rendent une image ou une trace. Elle exige leur jeton.
- **Revenir à la 0.9.0 ne perd rien.** Sa fenêtre montre de nouveau les sessions et les anciens profils, pas les profils entiers, qui restent sur la machine. Les machines restent
  jumelées, mais aucun agent n'y ouvre plus de navigateur. L'accord donné reste noté : il vaudra de nouveau à ton retour ; « Reprendre », avant de partir, l'enlève.

**Le Lab devient un profileur, à l'essai**

- **« Enregistrer un profil »** : chaque fonction, appelée par qui, quand, combien de temps, sur quel fil. Chrome enregistre, Firefox Profiler montre, servi par Atboard. Rien
  ne part ailleurs ([docs/profileur.md](docs/profileur.md)).
- **D'un toucher sur un ordinateur jumelé**, ou en important le fichier de l'onglet Performances de Chrome. Sur un iPhone, la fenêtre dit que ce n'est pas possible.
- **Un agent l'enregistre et le lit aussi** : `atboard navigateur profiler`, puis `atboard lab trace fonctions`, `appels` et `nommes`, sur l'intervalle et le fil voulus.
- **Ce que l'app nomme par `atboardLab` paraît dans le profil**, workers compris. Rien à changer dans son code.
- **« Mesure rapide »** garde la question « cette version est-elle plus lente que main ? », sur tout appareil. La sonde ne pèse plus que 9 Ko tant que rien ne se mesure.
- **Retirés** : les sessions, leur ligne de temps et leurs causes, le graphe en flammes et le classement dans la page.
- **Une page témoin**, dont les réponses sont connues, dit de combien le profil se trompe : `atboard lab trace temoin`.
- **Tu choisis la version à enregistrer** : main, ou celle d'une tâche. Chaque profil dit son commit, sa machine, son navigateur, sa durée et ses gestes.
- **Deux profils se comparent** : `atboard lab trace comparer`, fonction par fonction, et seulement ce qui sort du bruit ; dans la page, un lien. Un agent mesure main puis
  sa version d'une seule commande : `atboard navigateur profiler --comparer`.
- **500 Mo de profils gardés**, les plus anciens s'en vont d'abord ; « Garder » en protège un.
- **L'afficheur arrive seul** : joint à la version publiée, pris quand le Lab est allumé, et posé seulement si son empreinte est la bonne.

**Le navigateur des agents**

- **Un agent ouvre l'app dans un vrai navigateur**, sur ton Mac ou ton PC jumelé, avec sa carte graphique : `atboard navigateur`. Il touche, glisse, pince, défile, saisit,
  puis voit l'image de l'écran, le texte et les erreurs ([docs/navigateur.md](docs/navigateur.md)).
- **Il enregistre ce que ses gestes coûtent** : un profil entier, fonction par fonction. Un rendu sans carte graphique est dit, et n'est pas mesuré.
- **Tu vois qui s'en sert, et tu l'arrêtes d'un geste** : la tâche, l'adresse et la dernière image dans « Machines » ; fermer sa fenêtre l'arrête aussi.
- **Un profil à part, et ton app seulement** : ni tes cookies, ni tes mots de passe ; les adresses sont fixées sur la machine, et la page d'Atboard en est exclue.

## 0.9.0 — 2027-01-01

**Avant de mettre à jour.** Il n'y a rien à changer. Quatre choses à savoir :

- **Les machines jointes par ssh changent de place** : elles étaient dans « Réglages », « Tests », elles sont dans « Réglages », « Machines ». Elles marchent comme
  avant, et le lieu des tests se choisit toujours dans « Tests ».
- **Le jumelage est éteint par défaut, comme le Lab.** Éteint, aucune adresse n'en est servie. Allumé, le programme à lancer sur une machine se lit sans session, et
  un code s'y essaie, depuis tes réseaux autorisés seulement.
- **Rien de neuf ici n'a été essayé sur un vrai appareil** : ni les sessions du Lab dans un vrai navigateur ou sur un téléphone, ni le jumelage sur un vrai Mac ou un
  vrai PC, ni à travers nginx et https.
- **Revenir à la 0.8.1 ne perd rien**, mais elle ne montre ni les sessions ni les machines jumelées. Celles-ci attendent ton retour ; une durée
  continue de courir. Si tu as changé un autre réglage dans la page entre-temps, le jumelage est à rallumer.

**Le Lab**

- **Se servir de l'app pendant que le Lab enregistre** : un geste l'ouvre, tu t'en sers, tu termines quand tu veux, 30 minutes au plus. La session montre ce qui a fait
  attendre, quand et pourquoi, puis le graphe en flammes de chaque moment. Rien de ce qui s'affiche ou se tape n'est enregistré
  ([docs/lab.md](docs/lab.md), « Se servir de l'app »).
- **Un agent peut demander des étapes**, affichées une par une dans l'app : `atboard lab session`. C'est toi qui les fais.
- **L'app peut nommer ses écrans et ses gestes** : `atboardLab.ecran`, `atboardLab.geste` ([docs/modules.md](docs/modules.md), « Dire ce qu'on fait »).

**Les machines**

- **Jumeler une machine** ([docs/jumelage.md](docs/jumelage.md)) : ton Mac, ton PC ou un Linux, par une ligne à coller, un accord là-bas et une confirmation dans la
  page. Pour une heure, un jour, une semaine ou sans limite ; « Retirer » coupe tout de suite, des deux côtés. **Tu vois son état, et c'est tout** : ni test, ni
  navigateur, ni commande ne s'y exécute.
- **« Machines », dans les réglages** : les jumelées et celles que tu joins par ssh, au même endroit.

## 0.8.1 — 2026-12-31

**Avant de mettre à jour.** Il n'y a rien à changer, et revenir à la 0.8.0 ne perd rien : elle garde les profils sans les montrer.

- **« Où part le temps », dans le Lab** : pour l'app ou un programme de la machine, le classement des plus gros postes, puis un graphe en flammes qui se touche au
  doigt. Processeur, carte graphique, mémoire et ce que ton projet déclare, chacun à part ; ce que l'appareil ne donne pas est « absent », avec la raison.
- **L'app nomme ce qui prend du temps**, et cela marche partout, iPhone compris : `atboardLab.suivre`, `debut`, `fin`, `intervalles`, `memoire`, dans la page et
  dans ses workers, ou `performance.measure` ([docs/modules.md](docs/modules.md)). Chrome et Edge ajoutent leurs échantillons si l'app l'autorise.
- **Comparer deux profils** dit ce qui a grossi et ce qui a maigri, dans le classement et en couleur dans le graphe, avec les règles du Lab.
- **Importer un profil** enregistré par Chrome, Firefox ou `perf`, ou des piles repliées.
- `atboard lab profil` donne la même chose en terminal, le classement en tête. Dans la fenêtre du Lab, « Lancer » s'appelle « Mesurer ».

## 0.8.0 — 2026-12-31

**Avant de mettre à jour.** Il n'y a rien à changer : tes réglages, tes tâches, tes modules et tes notes restent tels quels, et revenir à la 0.7.1
reste possible. Quatre choses à savoir :

- **Des boutons ont changé de place.** « Réglages », la consommation, le Lab, « Organiser la page » et « Se déconnecter » sont dans « Plus ».
  La livraison s'ouvre par « Mise à jour », dans « Versions ». Le rangement de l'ancienne page ne se reprend pas ; les anciens liens marchent.
- **Rien de payant ne part sans toi.** Un aperçu se prépare d'avance seulement si le module du projet déclare qu'il est gratuit (`gratuit=True`).
  Une question répondue s'archive seule après deux jours ; un message la rouvre.
- **Des tâches vont quitter ta liste.** Celle dont tout le travail est dans `main` se range en quelques minutes, sans attendre la nuit.
- Un module qui se sert des nouveautés de cette version ne se charge plus sous la 0.7.1 ; tout le reste y marche.

**La page**

- **Cinq vues** : « Accueil », « Travaux », « Projet », « Versions », « Plus », sous le pouce sur un téléphone. L'accueil dit ce qui attend ta décision, ce qui
  est en cours, ce que tu peux essayer, ce qui est prêt à livrer et ce qui tourne en production. « Retour » ramène d'où tu viens.
- **Chaque tâche dit son étape**, la suivante, et ce qui est attendu de toi. Les sous-agents se lisent en une ligne, quel que soit le fournisseur.

**Travailler avec plusieurs agents**

- **Changer d'agent sans perdre les décisions.** Chaque tâche a une fiche (décisions, contraintes, reste à faire) que l'agent tient et que tu corriges.
  Le suivant la reçoit, avec l'état de Git et les derniers échanges ; « Voir ce qu'il saura » montre ce texte avant l'envoi. Un seul fil par tâche,
  lisible même une fois la tâche finie.
- **Une tâche finie se range seule**, où que sa PR ait été fusionnée, même si l'agent a changé de branche. Au moindre doute rien n'est retiré, et la
  carte dit ce qui la retient. Une livraison faite dont les notes ne sont pas sur `main` le dit, et te propose de les poser.
- **Discuter sans créer de branche**, en lecture seule, puis « Transformer en tâche ». **Un chantier** réunit les tâches d'un même objectif.
- **Le bon compte** : un conseil quand un quota est presque pris ou qu'un autre compte coûte nettement moins cher. Tu choisis toujours.

**Vérifier et fusionner**

- **Ce qui est vérifié, et par qui** : CI, relecture, corrections, ton essai. Ce que l'agent déclare ne passe plus pour vérifié.
- **Les tests d'une PR passent où tu veux** : chez GitHub, sur ta machine ou sur une autre, dans « Réglages », « Tests ». Tu y lis aussi les minutes de CI du compte
  GitHub. Des minutes épuisées ne passent plus pour un échec du code.
- **Un agent ne demande plus d'aperçus sans fin** : dix minutes entre deux neufs, dix par jour et par tâche, réglables dans la page ; une version qui a échoué ne
  repart pas pour lui, et il lit la fin du journal. Tu n'es jamais borné. Un module peut savoir de qui vient la demande, et refuser.
- **Ce que touche une PR** : les composants changés, ceux qui en dépendent, les tests qui y passent. Un module du projet peut y ajouter ce qui se vérifie à la main ;
  tu le coches pour chaque version, et rien n'est bloqué.

**Livrer**

- **Une livraison peut se faire sans aucun agent**, par un module du projet : contrôles, ton accord dans la page, bascule, retour en arrière si la production ne
  suit pas (docs/modules.md). Sans module, une tâche d'agent la prépare, comme avant ; elle reste visible jusqu'au bout, puis se range seule.
- **Revenir à la version d'avant**, composant par composant, si le module du projet sait le faire : la page dit ce qui revient et ce qui sera retiré, puis demande ton
  accord. Un module d'avant marche comme avant, sans ce bouton.
- **Une livraison se suit en direct** : ses étapes et ce qu'écrivent ses commandes, puis après coup, pour toi seul. L'outil masque ce qui ressemble à un secret ; il ne les
  reconnaît pas tous.
- **Fusionné n'est pas livré** : un registre suit chaque composant, avec le commit réellement en production, et l'empreinte de
  ce qui a été déployé si le module la donne.
- **Discord sonne quand une livraison échoue ou revient en arrière** (genre `echec`, réglable). Il prévient aussi à 90 % d'un quota.

**Connaître le projet**

- **Sa mémoire** : ses notes Markdown se lisent, se cherchent et se modifient dans la page ; tu épingles celles que tes agents doivent connaître.
- **Ses fichiers et leurs dépendances** : qui utilise quoi, et un fichier confié à un agent d'un geste.

**Et aussi** : quand `[charge] lourds` laisse passer plusieurs travaux à la fois, `atboard lourd` regarde la mémoire avant d'en lancer un second (1500 Mo
libres, réglable ; `--memoire` dit ce qu'il lui faut), et une commande courte n'attend plus derrière une longue. Avec `[outil] automatique = true`, une version publiée s'installe en une minute environ ; « Publier » attend les tests qui n'ont pas encore
commencé. Le détail de chaque geste est dans [MODE_EMPLOI.md](MODE_EMPLOI.md).

## 0.7.1 — 2026-12-27

- La page ne reste plus bloquée sur « Chargement… » quand un de ses fichiers est refusé à l'ouverture : elle le redemande d'elle-même, trois fois
  au plus, puis le dit et propose « Réessayer ». Et le refus ne devrait plus arriver : les deux services gardent 512 connexions en attente, au
  lieu de 64 et de 5. L'écran de secours de nginx ne se garde plus dans le navigateur ; `./install.sh --nginx` pose cette ligne-là.

## 0.7.0 — 2026-12-27

- **Un seul agent suffit, n'importe lequel.** Atboard n'a plus besoin de Claude Code : une installation marche avec Codex, Vibe ou Antigravity
  seul, ou avec un autre programme que tu déclares en quelques lignes (`[connecteurs.<nom>]` : quoi lancer, avec quels arguments). Les
  relectures, le point quotidien et la relecture de nuit prennent les agents que tu as. L'installation n'en exige aucun par son nom.
- **À savoir avant de mettre à jour** : l'outil n'ajoute plus de lui-même un compte Claude à ceux que tu as écrits. Si le tien ne venait que de
  là, écris `[comptes.principal]` : sinon la mise à jour éteint son serveur pour l'app Claude, sauf s'il a des sessions ouvertes. Sans aucun
  compte dans les réglages, il prend le premier agent qu'il trouve sur la machine. Le compte de `[codex]` ne se montre que là où Codex est
  installé.
- **À savoir si ta machine a plusieurs projets** : leurs traitements lourds passent maintenant par une seule file,
  `/run/lock/atboard-heavy.lock`, quel que soit le préfixe. Chacun avait la sienne, et à deux ils en lançaient deux à la fois. Mets-les tous à
  jour. Un script qui nomme `/run/lock/<préfixe>-heavy.lock` doit prendre le nouveau nom, ou `[chemins] verrou` garder l'ancien. La page
  montre ceux des autres projets, sans plus les mettre au compte de ta branche principale.
- Le nom d'un traitement lourd se lit sans session. Il n'est plus jamais tiré du texte donné à un shell (`bash -lc "…"`) ni d'une variable
  posée devant la commande, qui peuvent porter un secret : la page dit le programme, rien de plus.
- **Ta machine peut-elle le faire tourner ?** `./install.sh --verifier` le dit sans rien installer : il essaie une fois, pour de vrai, ce que
  l'outil demandera (une session cachée et son plafond de mémoire, la socket de la page, un worktree, GitHub en lecture et en écriture à
  blanc, le démarrage de chaque agent, l'heure des minuteurs, la place). Une installation neuve fait de même avant de rien poser, et s'arrête
  là si quelque chose manque. Après, `atboard verifier` recommence, et regarde aussi les comptes, les services et l'adresse de la page.
- La branche principale du projet se règle (`[projet] branche`) : `master`, `trunk`… Un projet ajouté depuis la page prend la sienne. Un nom que
  l'outil ne sait pas suivre l'arrête : il ne travaille jamais sur une autre branche à sa place.
- Des réglages essayés ailleurs que dans `/etc/atboard` ont leur propre mot de passe, leurs sessions et leur propre jeton Discord, à côté d'eux :
  jusqu'ici, ils remplaçaient ceux de l'installation en service qui a le même préfixe, et déconnectaient sa page.
- `./install.sh` dit chaque étape au moment où il la fait, même vers un fichier ou par `tee` ; sa conclusion est toujours la dernière ligne.
- `./install.sh --nginx` attend que nginx écoute vraiment sur les ports de la page avant de se dire fini, et redemande le rechargement s'il y a
  renoncé. Un port resté pris arrête l'installation, qui dit par quel programme et remet l'ancienne configuration.
- La CI du dépôt installe l'outil pour de vrai sur une machine jetable, l'y fait travailler avec chaque agent seul, le met à jour et le retire.
- Le serveur qui permet d'ouvrir une session depuis l'app Claude se garde ou s'éteint, compte par compte : « Réglages », « Comptes »,
  « Sessions depuis l'app Claude ». Oui par défaut, comme avant. Éteint, il le reste après un redémarrage, une réinstallation ou une mise à
  jour, et la carte du compte ne le dit plus en panne. Les sessions qu'il fermerait se disent avant. Les tâches lancées de la page n'en
  dépendent pas. Un compte renommé ou retiré du fichier de réglages ne laisse plus le sien allumé.
- Ce que la machine porte à la fois se règle, dans une section neuve, `[charge]` : combien de sessions restent ouvertes (`sessions`), combien
  de traitements lourds passent ensemble (`lourds`), la mémoire de tous les agents (`memoire`, que pose `install.sh`), et à partir de quand la
  page dit la machine chargée ou saturée (`alerte_…`). Sans rien régler, rien ne change, sauf un seuil : « chargée » se dit quand il reste
  moins d'un huitième de la mémoire, au lieu de 1000 Mo sur toutes les machines.
- Ce qui restait écrit dans le code se règle aussi : l'heure du ménage, de la relecture de nuit, du point et du bilan du jour (`[horaires]`) ;
  les jours de silence avant qu'une tâche sans rien à livrer soit retirée (`[taches] menage`) ; ce que l'outil dit aux agents de la façon de
  livrer et d'essayer, avec tes mots (`[taches] consignes`) ; l'adresse de la page, si ce n'est pas `dev.<domaine>` (`[page] hote`) ; ce que
  dure une session de la page (`[acces] jours`) ; la fusion d'une PR en un commit ou en gardant ceux de sa branche (`[pr] fusion`). Sans rien
  régler, rien ne change.
- `atboard lourd <commande>` fait passer un build ou des tests à son tour, sans script à écrire : `atboard lourd npm test`.
- La page reconnaît les builds, les tests, les types et le lint d'autres langages que JavaScript (pytest, cargo, go, make, maven, gradle,
  dotnet…) ; `[machine] programmes` y ajoute ceux du projet.
- **Une PR s'essaie avant sa CI : le comportement change sur toutes les installations, sans rien régler.** L'agent ne passe plus sa PR en prête :
  il la laisse en brouillon, la carte dit « À essayer », et « Valider » passe en prête la version que tu as vue. Sa CI part alors, une fois ; «
  Fusionner » reste ton second geste. Un changement demandé ensuite remet la PR en brouillon ; une question, un conflit avec `main` ou une CI à
  corriger, non. En commande : `atboard valider`. Les brouillons déjà finis se proposent dès la mise à jour, sans faire sonner Discord. Dans la
  page, une PR à valider ou à fusionner passe devant et se compte « t'attend ». Un projet sans CI, ou dont la CI tourne aussi sur les brouillons,
  n'attend rien de plus. Rien n'est à relancer : l'outil met à jour le crochet `pre-push` qu'il a posé, et laisse le tien. Pour retrouver l'ordre
  d'avant : `[pr] validation = false`.
- **Regarder l'aperçu se conseille et ne s'exige plus, sur toutes les installations.** Une PR qui change ce qui se voit se fusionne sans l'avoir
  ouvert : la page écrit « Changements visibles : regarde l'aperçu », avec « Voir », et « Fusionner » reste à côté. Elle est donc comptée
  prête, et `/traitements.json` y ajoute `conseil`. Restent exigés : la CI verte, la version exacte, l'accord d'un risque élevé.
- Discord et le bilan du soir jugent la CI comme la page : ni « réussie » avant que les tests aient commencé, ni « en échec » pour un
  passage annulé puis relancé.
- Une relecture demandée tourne dans son propre service, une à la fois : le suivi des PR ne l'attend plus. Une demande coupée par un
  redémarrage reprend seule, sans se jouer deux fois.
- Un panneau ouvert par Claude Code à côté de la conversation (un plan à commenter) ne bloque plus rien : écrire, changer de modèle, arrêter
  et mettre en veille marchent pendant qu'il est ouvert. Les vraies demandes sont reconnues comme avant, et arrêter un agent dont la saisie
  a un brouillon ne répond plus « l'agent ne travaille plus ».
- « Mettre en veille », dans « Détails », et `atboard endormir` : l'agent s'arrête s'il travaille, puis sa session se ferme et rend sa mémoire ;
  un message la rouvre là où elle en était. Un brouillon ou une demande ouverte l'empêche, un programme laissé en route se confirme.
- Sur une carte, un agent qui a fini son tour est « Disponible », et non plus « En pause », qui se confondait avec « En veille ».
- Pendant qu'un aperçu se prépare, les PR, la CI et les agents se relisent comme d'habitude : la page ne paraît plus figée. La carte dit le
  temps que cela prend d'ordinaire, signale une préparation bien trop longue, et un avis prévient quand c'est prêt. L'aperçu ne s'ouvre seul
  que si tu n'as rien touché depuis « Voir » ; retoucher « Voir » ou quitter la page ne relance ni ne perd rien.
- Un conflit avec `main` se voit sur la carte dès qu'une fusion le provoque, avec les fichiers en cause. Découvert au moment de fusionner, il se
  dit en français et se confie à l'agent sur place. Les autres refus de GitHub se disent en français aussi.
- Après une fusion, l'état des autres PR ouvertes se relit toutes les quelques secondes jusqu'à ce que GitHub le connaisse, deux minutes au plus.
- **Deux seuils de dépense par tâche, sous-agents compris.** L'alerte te prévient et l'agent continue ; l'arrêt coupe l'agent et ses
  sous-agents, et attend ta décision. **L'alerte est allumée partout, à 50 $ d'équivalent API** ; l'arrêt est éteint. Ils se règlent dans la
  page (« Réglages », « Utilisation »), ou dans `[seuils]`. Les tâches déjà au-dessus à l'installation de cette version n'envoient rien. Une
  tâche arrêtée compte parmi ce qui t'attend : « Continuer », ou un message de toi, lui accorde une tranche de plus.
- Un réglage peut s'ajuster dans la page : sa valeur passe avant le fichier de réglages, sans rien réinstaller, et un geste revient à
  celle du fichier ou au défaut. Ces deux seuils, dans « Utilisation » ; dans « Projets », la validation d'une PR avant sa CI, le Lab
  (allumé ou non, sans redémarrer) et le temps qu'un appareil y reste prêt à mesurer.
- Sur un ordinateur, l'arbre des branches revient à gauche de l'historique, dans la même case, comme sur une tablette et un téléphone.
  Il prend la largeur qu'il lui faut, un tiers de la page au plus, puis glisse de côté ; l'historique occupe les deux tiers à côté des
  tâches. Agrandir l'arbre dans « Organiser » envoyait la liste dessous : un rangement gardé se corrige seul, sans rien réinitialiser.
- Lab : un agent mesure sa propre version. Lancé dans le worktree d'une tâche, `atboard lab mesurer app` vise le commit de cette tâche, prépare
  son aperçu, et ne se propose qu'au navigateur qui le regarde ; `--main` vise main. Un commit pas poussé est refusé, avec quoi faire.
- Lab : `atboard lab suite` joue plusieurs scénarios courts en une demande et un accord, trois minutes au plus par version ; `--comparer` la joue
  sur main et sur la tâche, sur le même appareil, et rend le verdict. `[lab] suite` choisit les scénarios, un module y ajoute les siens
  (`suite=True`).
- Lab : les demandes des agents font la queue au lieu d'être refusées. Elles se voient en tête de page ; « Ouvrir » mène l'appareil à la bonne
  version. « Cet appareil est prêt à mesurer » les enchaîne pendant une heure (`[lab] accord`) sans autre toucher. Allumé, le Lab est dit aux
  agents dans la consigne de chaque tâche. Une app déjà branchée n'a rien à changer.

## 0.6.0 — 2026-12-25

- **Discord ne sonne plus que pour toi, et change de comportement sur toutes les installations.** Trois niveaux, un par genre de message
  (`[discord.niveaux]`). Sonnent : une PR prête à décider, la question ou l'autorisation d'un agent. Vont au prochain point du matin ou
  bilan du soir : une PR fusionnée ou fermée, une relecture rendue, une livraison. Ne se disent plus : une tâche lancée ou reprise, une PR
  ouverte, sa CI. Pour que ton téléphone sonne, règle `[discord] proprietaire` ; sans lui, ces messages partent en silence. Pour retrouver
  une annonce d'avant, mets son genre à `maintenant`. Les alertes ne changent pas.
- Discord : une PR a un seul message, tenu à jour de son ouverture à sa fusion, avec ce qui t'attend et des boutons vers la page et la PR.
  Celles déjà ouvertes à l'installation de cette version ne s'annoncent pas.
- Discord : la question d'un agent arrive entière, avec ses réponses possibles et le lien vers la conversation. Un rappel au bout d'une heure,
  puis elle ouvre les points du matin et du soir, avec depuis quand. Répondue, son message s'efface. Son texte part donc chez Discord :
  `question = "jamais"` l'évite.
- Le point du matin et le bilan du soir commencent par « Ce qui t'attend », écrit sans modèle de langage. Un module du projet peut y mettre ses
  lignes : `modules.brancher("brief", …)`, décrit dans `docs/modules.md`.
- `#tache=<texte encodé>`, au bout de l'adresse de la page, ouvre « + Tâche » avec ce texte. Rien ne part avant que tu n'envoies.
- `/traitements.json` dit ce qui t'attend (`a_decider`), le plus ancien d'abord, sans jamais le texte d'une question. Il se lit sans session.
  Une mise à jour simplement possible n'y est pas : une liste vide veut dire « rien à faire ».

## 0.5.0 — 2026-12-25

- Le Lab, facultatif (`[lab] actif`) : de courtes mesures de ce que consomme une page de ton app, dans ton navigateur, ou un service, un
  conteneur, des processus, une commande de la machine. `atboard lab` mesure, compare deux relevés, et ne dit « mieux » ou « moins bien »
  que si l'écart dépasse le bruit. Une mesure qui manque s'écrit « absent », avec la raison. Dans la page, une fenêtre lance, suit, compare
  et montre l'évolution ; le « + » de la bande y ajoute le dernier relevé. Le guide : `docs/lab.md`.

## 0.4.0 — 2026-12-25

- « Mettre à jour » marche aussi quand le dépôt du projet fixe la version d'Atboard : il y prépare une PR, avec les nouveautés des versions
  franchies, et le volet « Version » la suit jusqu'à l'installation. Si sa CI échoue, « Confier à un agent » la fait corriger sur place. À
  allumer : `[outil] fichier_version`.
- Atboard peut se mettre à jour seul : `[outil] automatique = true` installe chaque version dans le quart d'heure qui suit sa publication, et
  l'ancienne reprend si elle ne démarre pas. Éteint par défaut. Quand le dépôt du projet fixe la version, c'est la PR qui se prépare
  seule ; un projet qui a son propre installateur y reçoit la version à poser (`ATBOARD_SOURCE`).
- Un projet peut n'accepter que des PR : `[pr] toujours = true` retire « Poser sur main », de la page et du service, et la consigne des
  agents ne parle plus d'un commit sans PR.
- Les comptes et la machine tiennent dans une bande qui défile de côté, avec une dernière case « + » : elle ajoute une visualisation, en
  change l'ordre ou en retire une. Neuves : la charge de la machine sur 24 heures (processeur et mémoire), les limites d'un compte en jauges, sa
  consommation des quatorze derniers jours. « Organiser » place la bande entière ; un ordre donné aux anciens carrés est à refaire dans le « + ».

## 0.3.5 — 2026-12-24

- Un projet, une adresse, une page : le nom du projet, dans l'en-tête, n'est plus un menu. Une page ne propose ni ne liste un projet qui a
  sa propre adresse, même avec une session ; `?projet=` répond la même chose qu'il existe ou non. Un projet montré dans la page d'un autre
  (`[page] chez`) s'ouvre depuis « Réglages », « Projets ».
- Un projet montré dans la page d'un autre peut avoir sa propre adresse sans rien perdre : tâches, conversations, historique et comptes le
  suivent. Les étapes : `MODE_EMPLOI.md`, « Donner son adresse à un projet ».
- La page de connexion dit d'abord de quel projet elle est, et à quelle adresse.
- Une tâche n'ouvre plus une PR à chaque fois. L'agent choisit le plus léger de ce qui convient, sauf si tu le dis : répondre sans rien
  changer, un commit sans PR, ou une PR. « Poser sur main » livre ce commit d'un geste ; « Terminer » (ou `atboard terminer`) ferme une
  tâche qui n'a rien à livrer.
- Plusieurs conversations peuvent travailler à une même PR : `atboard rejoindre <N°>`. Les cartes disent qui travaille à laquelle.
- « @ » dans la saisie cite une tâche, une PR (ouverte, fusionnée ou fermée) ou un commit.
- Une relecture avec des points bloquants n'empêche plus de fusionner : cela se confirme. « Points ouverts » réunit ce qui reste à traiter,
  PR fusionnées comprises, pour le confier ou l'écarter.
- Une tâche qui t'attend passe devant les autres et se voit à sa carte ; « Répondre » y ouvre la conversation, même pour une question
  posée en clair.
- La consommation compte les jetons neufs. Le cache relu, qui en faisait des millions, est à part et s'explique.
- Le ménage de la nuit compte les deux jours d'une tâche sans rien à livrer depuis le dernier message, plus depuis son lancement.
- Moins de calcul : la CI du dépôt passe une fois par version d'une PR prête, et non deux ; ni un brouillon ni une étiquette ne la lancent.
  La consigne demande à l'agent de n'essayer que ce qu'il touche, et la suite entière une fois.
- « Réglages », « Version » liste toutes les versions publiées d'Atboard ; chacune se déroule sur ses nouveautés, avec le lien de chaque PR.
  Celle qui est en service est marquée, comme celles qui sont plus récentes.
- « Mise à jour · 2 PR », au-dessus de la liste des commits et des PR, à côté de la version de ce qu'on lit : elle paraît dès que `main` a une
  PR de plus que ce que ton projet a en production, ou que sa dernière version, et mène à la livraison ou à la publication de la suivante.
- « Monter une version » quitte les réglages pour cette place, et vaut maintenant pour tout projet qui publie des versions `vX.Y.Z`,
  plus seulement pour celui de l'outil.

## 0.3.1 — 2026-12-24

- Une tâche reçoit un vrai nom à son lancement, et le garde. Sans titre, un petit modèle (Haiku) la nomme d'après sa consigne, en deux ou
  trois secondes ; sa branche, son worktree et sa session en découlent. L'ouverture de la PR ne change plus le nom de la carte, et
  `atboard decrire` ne change plus que la description (`--titre` renomme).
- La mise en veille : une session où rien ne se passe depuis douze heures se ferme et rend ses 150 à 250 Mo. Sa carte dit « En veille »,
  garde la question qui l'attendait, et un message la rouvre. Réglage neuf : `[machine] veille`, en heures (`0` : jamais) ; `atboard
  veille` montre lesquelles.
- Fermer une session arrête aussi les programmes que l'agent y avait détachés ; ils lui survivaient, avec leur mémoire.
- La page lit une conversation par petits morceaux : ouvrir plusieurs gros journaux à la fois lui prenait plus de 200 Mo sur les 300 de son
  service, contre une quarantaine maintenant. Ce que les services gardent en mémoire a une borne.
- Les prix d'Opus 5.6 et de Sonnet 5.6 : leur coût revient, y compris pour ce qui est déjà fait. Un modèle dont l'outil n'a pas le prix montre
  ses jetons à la place de « coût inconnu ».
- Le modèle et la réflexion par défaut de chaque compte se choisissent dans « Réglages », « Comptes » (le crayon). `atboard tache` et
  `atboard reprendre --compte` les prennent aussi : jusqu'ici, sans `--modele` ni `--effort`, le programme prenait les siens.
- Sur un ordinateur, la page a trois colonnes égales, qui commencent à la même hauteur et défilent chacune dans sa case : les tâches
  en cours, l'arbre des branches, la liste des PR et des commits. L'arbre et la liste défilent ensemble, un commit à la même hauteur
  des deux côtés ; survoler ou toucher l'un vaut pour l'autre. Un rangement déjà choisi garde son ordre et fait sa place à l'arbre.
- Sur une tablette et un téléphone, l'arbre est à gauche de la liste, dans la même case, et la liste garde sa largeur quel que soit le
  nombre de branches. Un téléphone en montre quatre et glisse de côté pour les autres ; « +3 › » dit combien il en reste.

## 0.3.0 — 2026-12-24

- « Livraison », dans l'en-tête de l'historique : ce qui est en production, ce qui n'y est pas encore, et cocher ce qui part dans la
  prochaine mise à jour. Une PR qui ne s'applique pas sans une autre se dit avant de confirmer. Ce qui n'est pas parti reste dans la
  liste. L'outil prépare et pousse le commit exact, puis passe la main au module du projet (`modules.livraison`) ou à une tâche d'agent,
  qui demande un accord avant la bascule. Il faut un module qui dise ses `livraisons`, avec le commit réel (`livre`).
- Une branche `release/…` dit si elle est en production, préparée ou remplacée, et les PR qu'elle porte.
- `atboard livraison` dit ce qui attend ; `atboard livraison verifier <commit>` refuse une mise à jour préparée si `main` ou la production
  ont bougé depuis.
- Plusieurs aperçus ouverts à la fois, un par commit, chacun à son adresse : en ouvrir un n'éteint plus celui que quelqu'un regarde.
  Au-delà de `[apercu] max` (3), celui qui n'a pas été regardé depuis le plus longtemps cède sa place. Il faut un module qui suive le
  nouveau protocole (`modules.apercus`, exemple dans `exemples/module_apercu/`) ; un module écrit pour l'ancien marche sans changement.
- `atboard apercu <tâche | PR | branche | commit>` : le même geste pour la page, une personne et un agent, avec `--json`. Une version
  déjà servie se rend tout de suite ; demandée deux fois, elle ne se prépare qu'une.
- « Voir » dit avant le clic où en est la version : prête, en construction, construite d'avance, ou à construire. Les aperçus ouverts
  se lisent et se ferment depuis la page.
- L'historique a deux colonnes : l'arbre des branches, et la liste des PR et des commits, qui garde sa largeur quel que soit leur
  nombre. Sur un téléphone, l'arbre montre quatre branches et glisse de côté pour les autres ; « +3 › » dit combien il en reste.
  Sur un ordinateur, il montre au bout de chaque branche la conversation qui la porte et où en est son agent.
- Les réponses rapides (« Que regarder ? », « Faire le point »…) ne sont plus sur les cartes, seulement dans la conversation.

## 0.2.0 — 2026-12-22

- Quatre connecteurs d'agents : Claude (Claude Code), ChatGPT (Codex), Mistral (Vibe) et Gemini (Antigravity), avec autant de
  comptes que l'on veut par connecteur. Chaque compte lance une tâche, y écrit, la reprend, et relit une PR. Vibe et Antigravity
  n'ont été essayés que devant de faux programmes, d'après leur documentation.
- Un sigle de trois caractères au plus par compte, montré partout où son nom ne tient pas.
- Une tâche passe d'un compte à un autre depuis la page (ou `atboard reprendre --compte`) : une conversation neuve, sur le même travail.
- « Réglages » a quatre volets. **Comptes** : en ajouter, les nommer, les connecter, les retirer. **Utilisation** : ce que chaque
  compte a consommé jour par jour, sur 7, 30 ou 90 jours, par les tâches, par les relectures, et hors de l'outil. **Projets** :
  en ajouter un par son dépôt GitHub, en retirer un (`atboard projet`). **Version** : celle qui tourne, si elle est à jour, et
  l'état de ses services ; une pastille sur le bouton annonce une version plus récente.
- « Mettre à jour », dans ce volet, installe la dernière version publiée et recharge la page dessus ; un échec laisse l'ancienne en
  service et dit pourquoi. Ce qui est proposé est une version publiée, plus l'état de `main`.
- « Monter une version », pour qui tient le dépôt de l'outil : le bouton compte les branches fusionnées depuis la dernière, puis la version
  se publie, corrective, classique ou principale.
- L'installation note vraiment d'où elle vient : la réponse de git se perdait, et la page n'aurait jamais su dire si une version plus récente
  existe.
- Le compte par défaut est le premier écrit dans les réglages, quel que soit son connecteur.
- Réglages neufs : `[comptes.<nom>] connecteur`, `sigle` et `autonomie`, `[codex] modeles` et `autonomie`, `[outils] vibe` et `agy`,
  `[outil] depot`.
- La page nomme « ChatGPT » le compte que tient Codex, jusqu'ici « Codex ».
- La page est une grille, sur toute la largeur de l'écran : quatre colonnes sur un téléphone, huit sur une tablette, douze sur
  un ordinateur. Chaque compte, la machine et chaque bloc y ont leur case, de petite à très grande. « Réglages », puis
  « Organiser », en change la taille et la place ; chaque sorte d'écran garde son rangement.
- Sur un ordinateur, les tâches en cours se lisent sur deux colonnes, et l'historique défile dans sa case.
- Plusieurs projets sur une page (`[page] chez`) : le nom du projet devient un menu, chaque projet garde son installation, et
  la commande d'une version installée trouve ses réglages quel que soit le dossier courant.
- « Réglages », en haut de la page : l'état de chaque compte et de GitHub, et s'y connecter sans ouvrir de
  terminal. Le programme officiel de chacun fait la connexion ; l'outil n'en lit ni n'en garde l'identifiant.
- L'outil s'écrit « Atboard » partout où on le lit. La commande, le paquet, les dossiers et les réglages ne changent pas.
- `capacite = 0` : un compte sans serveur Remote Control pour ce projet.
- `[pr] controle` : une commande du projet lit ce que l'outil publie sur GitHub, et peut l'empêcher.
- Le suivi de `main` et l'installation constatent quand git, lancé dans l'arbre principal, travaille en fait dans un autre dossier
  (un `core.worktree` resté dans sa configuration) : ils le disent, avec le remède, et ne touchent à rien.
- L'outil et ses tests n'héritent plus d'un dépôt imposé par l'environnement (`GIT_DIR`, `GIT_WORK_TREE`…).

## 0.1.0 — 2026-12-21

Première version publique. L'outil est extrait d'un outil interne en service quotidien ; l'installation de cette
version n'a encore été jouée qu'à blanc et par ses tests (voir « État » dans [README.md](README.md)).

### La page

- Le bandeau : un carré par compte (part de la semaine, sessions, limite des 5 heures), un pour Codex, un pour la
  machine.
- Les cartes des tâches en cours, avec l'état de l'agent et celui de sa PR ; l'historique des commits, des branches
  et des fusions.
- La conversation de chaque tâche : les messages, ce que l'agent a fait, ses sous-agents ; écrire, joindre des
  fichiers, garder un brouillon, interrompre.
- Les questions et les demandes d'autorisation de Claude Code, répondues depuis la page.
- Les PR : leur CI contrôle par contrôle, leur niveau de risque, la fusion au geste du propriétaire.
- La relecture d'une PR à la demande, par Codex ou par Claude, et ses points confiés à l'agent.
- La consommation par compte et par tâche : jetons, et coût « équivalent API ».

### La commande `atboard`

- Les tâches : `tache`, `taches`, `ecrire`, `interrompre`, `clore`, `reprendre`, `decrire`, `se-voit`, `deps`.
- Les PR : `pr-attendre`, `relire`, `corrige`.
- L'entretien : `jetons`, `menage`, `sync-main`, `acces`, `installer`.
- `atboard aide` les dit toutes, avec les crochets de Claude Code et les commandes des modules du projet.

### L'installation

- `install.sh` : ce qu'il faut à la machine, un mode à blanc, tout ou rien, relançable pour mettre à jour ; les
  trois dernières versions sont gardées.
- Des unités systemd : la page, le relevé de la machine, un serveur Remote Control par compte, et les minuteurs
  (suivi de `main`, suivi des PR, consommation, ménage).
- nginx : la page à `https://dev.<domaine>`, servie aux seuls réseaux autorisés ; l'app du projet à une autre
  origine, si l'installation la sert.
- `essai.sh` : la page d'un dossier à l'essai, à côté de celle en service.
- Un fichier de réglages par installation (`/etc/atboard/<nom>.toml`), et un préfixe pour en poser plusieurs sur une
  machine.

### L'accès

- Deux modes : un mot de passe choisi par `atboard acces`, ou la session du projet, vérifiée par son serveur.
- Trois gardes à chaque demande : l'origine, la session, le propriétaire.

### Pour le projet

- Les modules : des commandes, des données pour la page, des routes, l'aperçu d'un commit et les captures d'une
  tâche, à écrire par le projet. Un exemple testé : `exemples/module_exemple/`.
- Une feuille de style de l'installation (`[page] style`).
- La commande qui prépare un worktree neuf (`[worktree] preparer`), dans une enveloppe de mémoire.
- Le verrou des traitements lourds : un protocole ouvert, que suivent les scripts du projet.
- Discord, facultatif : les annonces, le point quotidien, la consommation.

### Les limites connues

- Linux avec systemd et nginx ; tout tourne en root ; GitHub seulement, branche principale `main`.
- Claude Code piloté par son terminal : lié aux versions de `installation/COMPATIBILITE`.
- Codex relit des PR, il ne porte pas de tâche.
- Interface et documentation en français.
- Ni aperçu ni captures génériques, pas de désinstallation.
