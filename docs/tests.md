# Où passent les tests d'une PR

Chez GitHub, d'ordinaire : sa CI tourne sur la PR prête, et la fusion attend qu'elle réussisse. Un projet peut les faire passer ailleurs, parce que
son compte n'a plus de minutes ou parce que sa propre machine est plus rapide.

## Choisir le lieu

- **Pour le projet** : « Réglages », « Tests ». Sans rien choisir, c'est GitHub, ou `[tests] lieu` dans le fichier de réglages.
- **Pour une PR** : sa fiche, « Détails », « Où passent ses tests ». Ce choix ne vaut que pour elle, jusqu'à ce qu'elle se ferme.

C'est le geste du propriétaire, dans la page seulement : aucune commande ne le donne à un agent. La PR d'un fork reste toujours chez GitHub : son
code vient de n'importe qui, et il ne tourne sur aucune de tes machines.

## Les faire passer sur une machine à toi

Il faut **une commande** : `[tests] commande = ["npm", "test"]`, ou un module du projet qui la donne ([modules.md](modules.md)). Sans elle, la page
montre les lignes à écrire, d'après ce que ton dépôt contient.

Une PR prête les lance alors d'elle-même, une fois par version : quand tu la valides, quand son agent attend sa CI, sinon dans les trois minutes. Sa
fiche les lance aussi à la main, sur un brouillon ou de nouveau, montre leur journal et les arrête. En commande :

```bash
atboard tests 12              # où ils passent, et ce qu'ils ont dit de cette version
atboard tests 12 --lancer     # les relance ; --arreter, --journal
```

Ce qui se passe, dans l'ordre :

1. L'unité `atboard-tests-<commit>` redemande la PR à GitHub. Elle s'arrête là si la PR vient d'un fork, ou si une version plus récente est arrivée.
2. Elle fait une copie du **commit exact** dans un dépôt neuf, sans remote ni crochet : jamais le worktree d'une tâche, jamais un fichier pas commité.
   Ni sous-modules, ni contenu de Git LFS.
3. Elle attend son tour derrière les autres traitements lourds (`atboard lourd`, `[charge] lourds`) ; sur une machine associée, derrière ses autres
   passages.
4. La copie entre dans l'enveloppe ; `[worktree] preparer` y tourne, puis la commande. Variables : `PATH` (avec `[worktree] path` devant), `HOME`,
   `LANG`, `CI=true`, `ATBOARD_RISQUE`.
5. L'issue est le code de sortie de la commande, constaté par l'outil. Aucune commande ne permet de la déclarer.

| Ce que dit la fiche | Ce que cela veut dire |
| --- | --- |
| Réussis | la commande a rendu 0 |
| Échoués | elle a rendu autre chose, la préparation a échoué, ou la mémoire permise (`[tests] memoire`) n'a pas suffi |
| Trop longs, arrêtés | pas finis au bout de `[tests] delai` |
| Arrêtés | par toi, ou parce qu'une version plus récente est arrivée |
| Ils n'ont pas tourné | le code n'y est pour rien : pas de commande, systemd a refusé, une coupure. « Relancer » recommence |

## Sur une machine associée

Une autre machine que celle d'Atboard, qui a plus de mémoire ou rien à cacher. « Réglages », « Machines », « Ajouter un serveur Linux par ssh » : écris le nom que
`ssh` connaît déjà ici (`Host atelier` dans la configuration ssh du compte de l'outil). Pas d'adresse avec un compte ni d'option : tout cela est
dans ta configuration.

Atboard appelle `ssh atelier`, et rien d'autre. Il ne lit ni ne garde la clé, n'accepte pas l'empreinte à ta place, et ne transmet ni ton agent ssh ni
ses propres variables. Il vérifie, et dit ce qui manque :

- la connexion sans rien taper ; une première fois à la main pour accepter l'empreinte ;
- root, ou `sudo` sans mot de passe : il faut l'un des deux pour ouvrir l'enveloppe ;
- `git`, `python3`, systemd 247 au moins, et le premier mot de ta commande et de ta préparation ;
- 1 Go libre dans `/var/tmp`, et la mémoire de `[tests] memoire` ;
- qu'une unité d'essai, vide, y tourne dans l'enveloppe.

**Rien n'y est installé** : ce qui manque, tu l'y mets. Un passage y laisse une unité le temps de tourner, sous le même isolement qu'ici, puis plus rien.
Un seul à la fois par machine. « Arrêter » l'arrête là-bas aussi ; si elle ne répond plus, sa durée au plus (`[tests] delai`) s'en charge. Retirée de
la liste, elle rend au réglage du projet les PR qui y passaient.

Une machine jumelée ([jumelage.md](jumelage.md)) ne reçoit pas encore de tests.

Une clé qui ouvre root ailleurs a de la valeur : une machine faite pour cela, sans rien d'autre dessus, est le meilleur choix.

## Ce que ce résultat vaut pour la fusion

- Il vaut pour **un commit**, celui qui a tourné. Une nouvelle version de la PR n'a rien : ses tests repassent.
- Il tient lieu des contrôles attendus (`[pr] ci_requise`, `ci_controles`) **seulement là où tu l'as choisi**. Reviens à GitHub, et seule sa CI compte.
- Il garde son nom, « Tests, cette machine » ou « Tests, atelier » : la liste de contrôles et la fenêtre « Fusionner » disent où, quand et
  avec quelle commande. Rien n'est écrit chez GitHub. Si tu y as rendu des contrôles obligatoires pour `main`, GitHub refusera donc la fusion : à toi de l'y changer.
- Un contrôle de GitHub qui a vraiment échoué sur ce commit empêche toujours la fusion. S'il n'a pas démarré, ou tourne encore, il n'est pas attendu.
- Ce sont les tests de la version de la PR, pas de sa fusion avec `main`, que GitHub, lui, essaie. La fenêtre le rappelle quand `main` a avancé.

**Le niveau de risque** (`[pr] risque_etiquete`) ne vient alors plus d'une étiquette. Ton module le rend, ou ta commande l'écrit, `faible`, `moyen` ou
`eleve`, dans le fichier que nomme `$ATBOARD_RISQUE`. S'il manque, la page le dit et la fusion demande ton accord. Une PR qui change `.github/`, ou un
fichier que nomme la commande, est toujours à risque élevé. Ce qu'écrit la commande, le code de la PR peut l'écrire aussi : si ce niveau compte, préfère
le module, qui n'exécute rien d'elle.

## Les minutes de CI du compte GitHub

« Réglages », « Tests » montre celles du compte qui porte le dépôt : utilisées, restantes, et la remise à zéro, le 1er du mois à minuit UTC. Le suivi des
PR les relève une fois par heure.

- **Le vrai compteur**, si le jeton de `gh` a le droit de lire la facturation. Pour un compte personnel c'est la portée `user`, que tu ajoutes toi-même :
  `gh auth refresh -h github.com -s user`. Pour une organisation, il faut en être propriétaire ou en gérer la facturation. Un jeton fin ne le peut pas.
- **Sinon, une estimation**, dite comme telle : les travaux du mois dans les 30 dépôts privés les plus récents que ce compte voit, chacun arrondi à la
  minute. Un mois chargé se lit en plusieurs relevés, et la page dit ce qu'il reste à lire.
- **Un dépôt public** n'en consomme aucune sur les machines ordinaires de GitHub, et la page le dit.

GitHub compte le forfait en dollars, au tarif de chaque machine. Tout est donc rendu en minutes de Linux : une minute de Windows en vaut un peu moins de
deux, une de macOS une dizaine. Le forfait vient de la formule du compte (Free : 2 000 ; Pro et Team : 3 000), ou de `[minutes] incluses` si GitHub ne la dit pas.

À 80 % (`[minutes] alerte`, qui s'ajuste dans la page), l'accueil et « Valider » le disent, et le salon Discord des alertes sonne une fois dans le mois.

## Ce que l'enveloppe isole, et ce qu'elle n'isole pas

Ces tests exécutent le code d'une PR sur une machine qui peut porter des secrets. Ils tournent dans une unité de systemd passagère, sous un compte
inventé pour elle (`DynamicUser`), sans aucun droit ni capacité.

**Isolé** : l'environnement et les jetons de l'outil ; les dossiers personnels (`/root`, `/home`) ; l'état de l'outil, ses réglages, les dépôts et les
worktrees du projet ; les processus des autres ; tout le disque en écriture, sauf un `/tmp` et un `/var/tmp` à elle, effacés ensuite ; la mémoire, la
durée et le nombre de processus. Un outil rangé chez un compte (`[worktree] path = "/root/…/bin"`) s'y montre seul, en lecture.

**Pas isolé** :

- **le réseau** : Internet et les services qui écoutent sur la machine, donc aussi une base de données locale sans mot de passe, ou l'adresse où un
  hébergeur donne les identifiants d'un serveur (169.254.169.254). `[tests] reseau = false` coupe tout ;
- **les fichiers que tout compte de la machine peut lire** (`/etc/passwd`, `/opt`, `/srv` d'un autre projet) : un secret s'y protège par ses droits ;
- **le noyau**, partagé avec le reste, comme pour tout service : ce n'est pas une machine virtuelle ;
- **la place sur le disque** de `/var/tmp`, que rien ne borne.
