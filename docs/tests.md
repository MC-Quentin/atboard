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
3. Elle attend son tour derrière les autres traitements lourds (`atboard lourd`, `[charge] lourds`).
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
