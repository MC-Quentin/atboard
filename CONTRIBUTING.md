# Contribuer

Merci de ton intérêt. Ce qui aide le plus aujourd'hui : le récit d'une installation sur une autre machine, ou avec un autre agent, et ce
qui a coincé. Une faille de sécurité ne se signale pas ici, mais en privé : [SECURITY.md](SECURITY.md).

## Lancer les tests

```bash
python3 -m unittest discover -s tests -t .
```

Il faut Python 3.11 ou plus, et git. Les tests de la page tournent dans Node et sont sautés s'il est absent : installe
Node pour les jouer. Aucun test ne touche à la machine : ni systemd, ni nginx, ni compte. Un seul fichier :

```bash
python3 -m unittest tests.test_exemple
```

Pendant le travail, lance le fichier de ce que tu touches ; la suite entière, une fois, avant de rendre la PR prête ou de pousser un commit
sans PR.

La CI du dépôt joue la même suite sous Python 3.11, le minimum annoncé, avec Node 22. Les fichiers de tests y sont partagés en trois parts jouées
en même temps ; « Python 3.11 » est leur verdict, et échoue si une part échoue, est annulée ou manque. Un fichier neuf trouve sa part tout seul ;
s'il dure plus de quelques secondes, écris sa durée dans `tests/parts.py`.

Elle passe une fois par version d'une PR prête, jamais sur un brouillon, puis sur `main`, sauf si le contenu qui y arrive est, à l'octet près,
celui que la PR vient de faire passer en entier (`tests/preuve.py`). `main` a avancé entre-temps, la PR vient d'un fork, un passage est incomplet :
tout se rejoue.

## Vérifier une vraie machine

- **La tienne** : `./install.sh --config /etc/atboard/<nom>.toml --verifier` essaie ce que l'outil lui demandera et n'y pose rien ;
  `atboard verifier` y ajoute les comptes, les services et la page, une fois l'outil installé.
- **Celle de la CI** : le travail « Installation » installe l'outil pour de vrai sur une machine jetable, l'y fait travailler avec chaque
  agent seul, le met à jour et le retire (`tests/installation_reelle.py`). Il refuse de partir ailleurs. Une étape neuve de l'installation,
  une unité, une épreuve : vérifie qu'il la joue. Les programmes d'agents y sont faux (`tests/faux_agents.py`), et ne joignent personne.

## Essayer sans installer

Pour voir tourner la commande sans rien installer, donne-lui les réglages des tests :

```bash
ATBOARD_CONFIG=tests/config.toml python3 bin/atboard aide
```

Sur une machine où Atboard est installé, `./essai.sh` sert la page de ton clone à côté de celle en service, sur un
autre port (9443 par défaut), et s'arrête seul au bout de 12 heures. Attention : ses données et ses actions sont les
vraies. L’option `--lab` active le Lab sur cette page si le projet n’a rien choisi dans son fichier ou dans ses réglages.
Le jumelage reste réservé à la page installée. Les profils importés restent dans les données du projet.
`./essai.sh --a-blanc` dit ce qui serait lancé, sans rien changer.

## Les règles du code

- **La bibliothèque standard de Python, et elle seule.** Aucune dépendance à installer. La page est en modules ES
  servis tels quels, sans construction : Node ne sert qu'à ses tests.
- **En français** : le code, les commentaires, les messages, la documentation.
- **Des fichiers courts**, qu'on lit en entier : 600 lignes au plus, un test le vérifie.
- **Un sujet par dossier**, et des dépendances à sens unique. Le socle (`atboard/socle/`) n'importe rien d'autre de
  l'outil. Le tableau qui fait foi est `DEPEND`, dans `tests/test_architecture.py` : un nouveau lien entre deux sujets
  s'y déclare.
- **Un commentaire dit pourquoi**, pas ce que fait la ligne.
- **Rien d'un projet particulier.** Ce qui est propre à un projet va dans ses réglages ou dans un module
  ([docs/modules.md](docs/modules.md)), pas dans l'outil. Dans les exemples : `example.org`, « Mon projet », les
  comptes `principal` et `second`.
- **Jamais un identifiant**, ni dans le code, ni dans un test, ni dans un exemple.
- **Un réglage neuf** s'écrit à trois endroits : `atboard/socle/reglages.py`, `installation/reglages.exemple.toml`
  (un test compare les deux) et [docs/reglages.md](docs/reglages.md). Une commande neuve : `atboard/commandes.py`,
  son aide comprise.

## Livrer un changement

- **Un correctif = un commit**, poussé sur sa branche, sans PR : le propriétaire du dépôt le pose sur `main`.
- **Une PR = un changement long**, en plusieurs commits, ou à essayer avant.
- **Tu n'as pas le droit d'écrire dans ce dépôt ?** Une PR est la seule voie, même pour une ligne.

Dans les deux cas :

- Un commit ou une PR, un sujet. Petit, il se relit.
- Les tests passent, et ce que tu changes a son test.
- Dis ce que tu as vérifié, et comment : la suite de tests, une installation à blanc, une vraie machine. Dis aussi
  ce que tu n'as pas pu vérifier.
- Si le changement se voit ou se règle, mets à jour la documentation avec lui.
- Un changement qui se remarque a sa ligne dans [CHANGELOG.md](CHANGELOG.md), sous « À venir ». Le premier changement qui suit une
  publication donne à cette section le numéro et la date de la version, et en ouvre une neuve.
- Ce qui touche à l'accès, à nginx ou aux unités systemd demande une explication de ce qui change pour la sécurité.

## Signaler un défaut

Ouvre un ticket sur le dépôt, avec ce que tu as fait, ce que tu attendais, ce qui s'est passé, et ce que dit `atboard verifier` : la
version de l'outil et celles de tes programmes y sont, comme ce qui manque à la machine. Les lignes utiles des journaux aident
(`journalctl -u atboard-versions.service`). Relis-les avant de les coller : elles peuvent nommer tes tâches et ton
projet.
