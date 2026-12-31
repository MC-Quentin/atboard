# Journal des versions

Ce qui change d'une version à l'autre, la plus récente en tête. Le numéro est celui de
l'étiquette `vX.Y.Z` que pose la publication d'une version ; le fichier `VERSION` ne sert qu'à un code pris sans git.

## À venir

- **Une version à essayer est prête sans attendre.** L'aperçu d'une PR se prépare de lui-même quand son agent a fini, si la machine est calme, une fois par
  version et seulement pour ce qui se voit. Il cède toujours sa place à celui que tu demandes. « Réglages », « Projets » l'éteint. Pour en
  profiter, le module du projet déclare qu'il ne passe par aucun service payant ou limité (`gratuit=True`, docs/modules.md) ; sinon, rien ne part
  sans toi, comme avant.
- **Chaque tâche dit son parcours**, déduit de ce que l'agent produit : question ou analyse, petit changement, développement. Sa carte montre l'étape en
  cours, la suivante, et ce qui est attendu de toi. Rien à choisir au départ.
- **Une question répondue s'archive seule**, deux jours après le dernier message ; ce délai se règle dans la page. Ses échanges et ses fichiers joints
  restent, et **un message la rouvre**, là où elle en était.
- **Fusionné n'est pas livré.** Chaque PR et chaque tâche finie disent si leur contenu est en production, composant par composant quand la livraison le
  sait, ou s'il reste à livrer. Un projet qui publie des versions lit « publiée » ou « à publier ».
- **Restes des vagues d'avant.** La tâche d'une livraison préparée puis remplacée se range seule. `atboard relire` sans `--avec` suit le conseil de la
  page. Un lien d'une note vers un fichier ouvre l'explorateur. Un projet sans paquets a des composants plus fins que ses dossiers de premier niveau.
- **Plus de minutes de CI n'est plus un échec du code.** Quand GitHub refuse de lancer les tests (minutes épuisées, paiement refusé), la carte, la
  fusion, Discord et `atboard pr-attendre` le disent pour ce que c'est, et personne n'est envoyé corriger un code qui n'a rien.
- **Où passent les tests d'une PR** se choisit dans « Réglages », « Tests » : GitHub, comme avant, ou cette machine. La fiche d'une PR permet un autre
  choix, pour elle seule.
- **Les tests d'une PR passent aussi sur ta machine** : la commande de ton projet (`[tests] commande`, ou un module), sur une copie propre du commit exact,
  à son tour derrière les traitements lourds, dans une enveloppe sans aucun droit ni secret. La fiche de la PR montre où ils en sont, leur journal, et les
  arrête. Jamais pour la PR d'un fork.
- **Ou sur une autre machine**, que tu associes dans la page par son nom ssh. Atboard ne lit pas ta clé, vérifie ce qu'il y faut, dit ce qui manque et n'y
  installe rien.
- **Les minutes de CI du compte GitHub** se lisent dans « Réglages », « Tests » : utilisées, restantes, remise à zéro. C'est le compteur de GitHub si `gh` a le
  droit de le lire, sinon une estimation dite comme telle, avec la commande qui ajoute ce droit. À 80 %, la page et Discord préviennent
  (`[minutes] alerte`).
- **Leur résultat suffit pour fusionner**, là où tu as choisi de les faire passer : pour ce commit seulement, sous leur propre nom, avec le lieu, l'heure et
  la commande dans la liste de contrôles et dans « Fusionner ». Un contrôle de GitHub en échec compte toujours. Un niveau de risque que ces tests ne
  disent pas demande ton accord.
- **Mener un objectif plus grand qu'une tâche.** Un chantier a un nom, une fiche et ses tâches, en cours et finies, avec leurs PR ; ni étapes, ni
  dates. Il se choisit au lancement ou après, dans « Détails ». Chaque tâche reçoit sa fiche, dans une taille bornée, au départ et quand un autre
  agent prend la suite. Ce qu'une tâche finie a décidé ou laissé à vérifier y monte si tu le gardes. Sans chantier, rien ne change.
- **Discuter sans créer de branche.** « Discuter », dans la saisie d'une nouvelle tâche, ou `atboard discuter` : l'agent lit la branche principale et
  ne peut rien écrire. C'est son programme qui l'en empêche, pas la consigne ; la page dit si c'est vérifié (Claude Code, Codex) ou seulement
  promis par sa documentation (Vibe, Antigravity). Un agent déclaré ne peut pas discuter. Ses sous-agents n'en
  peuvent pas plus, et « Passer la main à… » n'y propose qu'un compte tenu en lecture seule. Une discussion finie s'archive, et se relit.
- **« Transformer en tâche »**, depuis un message ou toute la discussion : la saisie s'ouvre remplie, consigne, fiche et chantier. Rien ne part
  avant ton envoi.
- **Le bon compte pour chaque travail, et plus d'arrêt surprise.** Au lancement et au changement d'agent, une phrase propose un autre compte quand
  il y a une raison : quota presque pris, ou ce genre de tâche nettement moins cher ailleurs, d'après ce que l'outil a déjà compté. Sans assez
  de données, rien ne s'affiche. À 90 % d'une limite, la tâche et Discord le disent avant l'arrêt, même page fermée, et « Passer la main à… »
  prépare la suite. Tu choisis toujours ; rien ne change tout seul, rien à régler.
- **La relecture conseille un autre fournisseur que celui qui a écrit**, quand il lui reste du quota. Après des corrections, « Vérifier les
  corrections » ne fait relire qu'elles (`atboard relire <N°> --avec <relecteur> --corriges`) : « déclaré » devient « réussi », ou le point se
  rouvre. Elle ne part toujours qu'à ta demande.
- **« Ce que cet agent sait »**, au bas de « Détails » : le texte exact qu'il a reçu, les règles du projet, et ce que recevrait un autre. C'est la
  vue de « Voir ce qu'il saura », ouverte à tout moment. Un agent autre que Claude qui prend la suite est maintenant prié de lire ces règles.
- **La page s'ouvre sur ce qui t'attend.** L'accueil répond à cinq questions : ta décision, ce qui est en cours, ce que tu peux essayer, ce qui est
  prêt à livrer, ce qui tourne en production ; toucher une ligne mène au geste. Une tâche finie ne traîne plus dans « En cours ».
- **Une page rangée autour du projet.** Cinq vues : « Accueil », « Travaux », « Projet », « Versions », et « Plus » pour le reste. Sur un téléphone,
  leur barre est sous le pouce. « Retour », le bouton comme le geste, ramène d'où tu viens, à la même hauteur. Chaque vue et chaque fenêtre
  importante a son adresse, qui se partage ; les anciens liens marchent encore.
- **À savoir : des boutons ont changé de place.** « Réglages », la consommation (elle n'est plus dans « Réglages »), le Lab, « Organiser la page » et
  « Se déconnecter » sont dans « Plus ». « Livraison » n'a plus son bouton : « Mise à jour », dans « Versions », y mène. L'ancien rangement de la
  page unique ne se reprend pas : chaque vue a le sien, à refaire si tu l'avais changé.
- Tout ce qui se touche fait 44 px ou presque, et les étiquettes se lisent mieux en thème clair.
- **Ce qui a été vérifié, et ce qui ne l'a pas été.** Chaque PR et chaque livraison a sa liste : CI, relecture, corrections, relecture de ces
  corrections, ton essai. Chaque contrôle dit s'il est réussi, échoué, seulement déclaré par l'agent, pas fait, ou à refaire parce que le code a
  changé. Une remarque que l'agent dit corrigée ne passe plus pour vérifiée. Rien ne bloque, tu décides en le sachant.
- Un agent demande par une commande, `atboard demander "…"`, ou par son outil de question ; la dernière phrase de son message ne sert plus que de
  repli. L'accord d'une livraison se lit dans son registre.
- Discord dit qu'une livraison a réussi, échoué ou est revenue en arrière, et ajoute aux messages qui attendent ta décision ce que personne n'a
  vérifié.
- **Changer d'agent sans perdre les décisions.** Chaque tâche a une fiche de contexte, au bas de « Détails » : objectif, décisions, contraintes,
  problèmes, vérifications, reste à faire, questions, références. L'agent y note une phrase au passage (`atboard noter`), tu la corriges dans la
  page. Elle dit ce qui n'est que déclaré par un agent et ce qui est vérifié : un test lancé par l'outil, la CI, une relecture, toi. Qui prend
  la suite reçoit la fiche, l'état de Git, tes réponses aux questions, qui se perdaient jusqu'ici, et les derniers échanges ; « Voir ce qu'il
  saura » montre ce texte avant l'envoi. Rien à régler.
- **Un seul fil par tâche**, quel que soit l'agent, avec un repère à chaque changement ; « Plus ancien » remonte jusqu'au début. Les échanges
  et la fiche restent lisibles après le worktree : « Tâches finies », ou le commit de la PR dans l'historique. La copie vit dans le dossier
  d'état (`atboard-etat/contextes/`, 0700), sans aucune sortie d'outil : 2 Mo par tâche, 200 Mo en tout.
- **Des livraisons fiables, qui ne laissent rien traîner.** Atboard tient son propre registre des mises en production, hors du dépôt du projet : une
  note oubliée sur une branche n'affiche plus « contenu inconnu ». Chaque composant est suivi à part, et une moitié livrée se dit telle. La
  tâche d'une livraison reste visible pendant qu'elle attend ton accord, puis se range seule une fois réussie ; s'il y reste un travail à
  garder, la page dit lequel et propose le geste. Un module du projet peut maintenant livrer sans aucun agent, de bout en bout : contrôles, accord
  donné sur la page, échec, retour en arrière (`modules.livraison(…, basculer=…)`, `atboard livraison noter`). Rien à régler ; ce qui
  marchait marche encore.
- **Ce qu'un agent confie à d'autres se lit d'un coup d'œil, quel que soit le fournisseur.** Là où il les a lancés, une ligne pliée :
  « 3 sous-agents · 2 finis · 4 min ». Elle déroule la mission et la conclusion de chacun ; toucher l'un d'eux ouvre sa conversation. Ceux de Codex
  se suivent dans leur journal, comme ceux de Claude Code ; Vibe dit leur conclusion ; Antigravity, leur lancement seulement. Leur conclusion
  entre dans la copie de la tâche : elle reste lisible quand Claude Code a effacé leurs fichiers. Et l'agent dit où il en est en une phrase :
  son étape (« étape 2 sur 5 ») si son programme la donne, sinon ce qu'il fait, et pourquoi quand il l'a écrit. Un agent que tu déclares
  peut dire tout cela aussi, par un module (`modules.lecture`). Rien à régler.
- La page ne reste plus bloquée sur « Chargement… » quand un de ses fichiers est refusé à l'ouverture : elle le redemande d'elle-même, trois fois
  au plus, puis le dit et propose « Réessayer ». Et le refus ne devrait plus arriver : les deux services gardent 512 connexions en attente, au
  lieu de 64 et de 5. L'écran de secours de nginx ne se garde plus dans le navigateur ; `./install.sh --nginx` pose cette ligne-là.
- **La mémoire du projet se tient à jour depuis la page**, avec ton accord : modifier une note, accepter ou refuser celles d'une tâche, garder les
  décisions d'une tâche finie, corriger une PR dite ouverte et fusionnée depuis. La différence se montre toujours avant le commit. « Origine » dit
  d'où vient un passage, et une note épinglée part avec le premier message des prochains agents. Rien à régler.
- **La mémoire du projet se lit dans la page** : ses notes Markdown telles qu'elles sont sur la branche principale, leur
  recherche, leurs liens, leur historique, ce qui est à vérifier, et ce que chaque tâche propose d'y changer. Rien à régler : les dossiers qui
  portent un nom habituel (`docs`, `memory`, `notes`…) sont pris d'eux-mêmes, et se changent dans « Réglages », « Projets ».
- **Explorer le projet et ses dépendances**, sans éditeur : « Projet », « Fichiers ». Les fichiers de la branche principale ou de celle
  d'une tâche, ce qu'elle y change, leurs derniers commits, qui utilise quoi, et les notes qui les citent. D'un fichier, « Ajouter à la conversation » ou
  « Créer une tâche » préparent la saisie sans rien envoyer. Un dessin montre les composants les plus reliés, puis les voisins d'un fichier. Un secret
  probable ne s'affiche qu'avec ton accord. Rien à régler.
- Les liens se lisent aussi en Rust : modules, `use`, caisses d'un espace de travail Cargo. Un module de projet peut donner son propre graphe, déjà
  calculé (docs/modules.md).
- **Voir ce que touche une PR avant de la valider ou de la fusionner** : une ligne sur sa carte et dans les deux fenêtres, puis le détail. Les
  composants changés, ceux qui en dépendent et par quel chemin, les tests qui y passent, et d'un fichier, qui l'utilise. Les imports de Python,
  JavaScript et TypeScript sont lus ; ce qui n'est que supposé, ou pas lu, se dit. Rien à régler.
- Avec `[outil] automatique = true`, une version publiée s'installe en une minute environ, au lieu d'un quart d'heure, et tout de suite là où
  elle est publiée. Plusieurs installations d'une même machine se mettent à jour l'une après l'autre.
- « Publier » attend aussi des tests qui n'ont pas encore commencé : juste après une fusion, avant que GitHub ait créé le moindre contrôle, `main`
  passait pour vérifiée. Un contrôle sauté compte toujours pour vert.
- La CI du dépôt joue sa suite une fois, sous Python 3.11, en trois parts à la fois ; et `main` ne rejoue plus ce qu'une PR vient de faire passer à
  l'identique. Un correctif se livre en un commit, sans PR ([CONTRIBUTING.md](CONTRIBUTING.md)).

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
