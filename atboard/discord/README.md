# Discord (facultatif)

Atboard peut te dire dans un serveur Discord ce qui t'attend : ton téléphone sonne quand une PR est prête à décider ou qu'un agent te
pose une question, et le reste tient dans une ligne par PR et deux points par jour. C'est un canal en plus de la page, à sens unique :
l'outil y écrit par l'API REST d'un bot, il n'y reçoit aucun ordre. On n'y répond pas à un agent : les boutons mènent à la page.

**Sans salon réglé ou sans jeton, rien n'est publié et rien n'échoue** : chaque annonce se tait, le reste de l'outil ne
change pas. On peut donc ne rien régler du tout, ou seulement les salons qu'on veut.

## 1. Créer le bot

1. Sur <https://discord.com/developers/applications> : « New Application », puis l'onglet « Bot » ; « Reset Token » donne
   son jeton, montré une seule fois. Pour que le point quotidien relise le salon des idées, y activer aussi « Message
   Content Intent » : sans lui, Discord rend vide à un bot le texte des messages des autres.
2. Onglet « OAuth2 » › « URL Generator » : cocher `bot`, puis les permissions « View Channels », « Send Messages » et
   « Read Message History » (plus « Manage Channels » si le bot doit créer les salons lui-même, étape 3). Ouvrir l'adresse
   obtenue et inviter le bot dans le serveur du projet.
3. Poser le jeton sur la machine, dans le fichier que nomment les réglages (`[discord] env`, par défaut
   `/etc/atboard/<préfixe>.discord.env`), lisible du seul compte qui fait tourner l'outil :

   ```
   DISCORD_BOT_TOKEN=…
   ```

   La variable d'environnement `DISCORD_BOT_TOKEN`, si elle existe, passe avant ce fichier. Le jeton ne va jamais dans un
   dépôt, ni dans le fichier de réglages.

## 2. Les salons

L'outil publie dans cinq salons, chacun désigné par une clé. Aucun n'est obligatoire.

| Clé | Ce qui s'y écrit | Par |
|---|---|---|
| `taches` | une ligne par PR, tenue à jour ; ce qui t'attend ; une tâche qui n'a pas pu se lancer ; le bilan du soir | `pr/suivi.py`, `pr/questions.py`, la commande `atboard` |
| `alertes` | relecture impossible, quota d'un relecteur épuisé, arbre principal qui ne suit plus GitHub | `relecture/`, `taches/synchro.py` |
| `brief` | le point quotidien | `discord/brief.py` |
| `relecture` | la relecture de nuit des commits poussés sur la branche principale sans PR | `relecture/nuit.py` |
| `idees` | rien : le propriétaire y note ses idées, le point quotidien les relit | — |

Deux façons de les avoir :

- **À la main** : créer les salons dans Discord, puis copier l'identifiant de chacun (Paramètres › Avancés › « Mode
  développeur », puis clic droit sur le salon › « Copier l'identifiant du salon »).
- **Par le bot** (il lui faut « Manage Channels ») : régler d'abord `serveur` (clic droit sur le serveur › « Copier
  l'identifiant du serveur »), puis

  ```
  python3 -m atboard.discord.organiser --essai     # dit ce qu'il créerait
  python3 -m atboard.discord.organiser             # crée ce qui manque, affiche les réglages à recopier
  ```

  Il crée les salons qui manquent dans une catégorie « AGENTS » et ne supprime, ne déplace ni ne renomme jamais rien. Les
  noms se choisissent : `--categorie OUTILS --salon taches=agents --salon idees=boite-a-idees`. Une clé de plus
  (`--salon livraisons=livraisons`) crée un salon pour un module du projet.

## 3. Les réglages

Dans le fichier de réglages de l'installation :

```toml
[discord]
serveur = "…"            # l'identifiant du serveur : seul `organiser` s'en sert
proprietaire = "…"       # ton identifiant (clic droit sur ton nom › « Copier l'identifiant ») : sans lui, rien ne sonne
# env = "/etc/atboard/atboard.discord.env"    # où est le jeton, si ce n'est pas l'emplacement par défaut

[discord.salons]         # clé = identifiant du salon ; une clé absente : rien n'y est publié
taches = "…"
alertes = "…"
brief = "…"
relecture = "…"
idees = "…"

[discord.niveaux]        # facultatif : ce que fait chaque genre de message ; un genre absent garde sa valeur
relecture = "maintenant"
```

Les identifiants restent dans ce fichier, sur la machine : aucun n'est écrit dans le code ni dans un dépôt.

Un message se découpe sous 2 000 caractères. Seul un message de niveau `maintenant` notifie quelqu'un, et c'est toi ; aucune autre
mention, dans un titre de PR ou une question, ne notifie personne.

## Trois niveaux (`niveaux.py`)

| Niveau | Ce que ça fait | Au départ |
|---|---|---|
| `maintenant` | un message qui te mentionne : le téléphone sonne | PR à essayer, ou prête à décider ; question ou autorisation demandée par un agent ; livraison prête, qui attend ton accord, échouée ou revenue en arrière ; tâche qui passe un seuil de dépense |
| `point` | rien sur le moment, une ligne dans le prochain point, regroupée par sorte | PR fusionnée ou fermée, relecture rendue, livraison réussie |
| `jamais` | rien : cela se lit dans la page et sur la ligne de la PR | tâche lancée ou reprise, PR ouverte, CI |

Ce qui attend ta décision dit ce que personne n'a vérifié : « réserves : pas relue, pas essayée » (`../pr/controles.py`). « Relecture ✓ » ne s'écrit que
si la relecture porte sur cette version, sans rien de grave encore ouvert ; d'une relecture faite hors de l'outil, seule l'étiquette de la PR
le dit. L'accord d'une livraison se donne toujours dans la page.

Chaque genre se règle : [docs/reglages.md](../../docs/reglages.md). Les alertes de l'outil (salon `alertes`) partent toujours.

## Une ligne par PR (`fils.py`)

Chaque PR a **un** message dans `taches`, créé en silence à son ouverture puis modifié : son numéro, son titre, son étape, ce qui
t'attend, et deux boutons, la page et la PR. Fusionnée ou fermée, il tient sur une ligne.

- Quand c'est à toi de décider (la page te propose « Fusionner » : même règle), un court message part à part et sonne. Il s'efface une
  fois la décision prise, ou si l'agent se remet au travail. Une même version de la PR ne sonne qu'une fois.
- Discord ne répond pas : le tour suivant rattrape (`suivi-pr`, toutes les 3 minutes), sans jamais écrire deux fois la même PR.
- Un message effacé à la main ne revient pas.
- Les PR déjà ouvertes quand cette version s'installe n'ont ni ligne ni sonnerie. Une PR prête ne sonne alors qu'à sa prochaine version ;
  d'ici là, elle est en tête des points.

## La question d'un agent (`questions.py`)

Le message porte la question entière, ses réponses possibles et le lien vers la conversation. Il part dix secondes après une question à
choix, une autorisation ou une question posée par `atboard demander`, cinq minutes après une question en clair au bout d'un message. Si elle attend encore une heure après, un
rappel, un seul ; puis elle est en tête des deux points, avec depuis combien de temps. Répondue, où que ce soit, ses messages s'effacent.

- Une question à choix ou une autorisation ne vient que de Claude Code. Un autre agent pose la sienne par `atboard demander`, à défaut en clair
  au bout de son message.
- Le silence n'est jamais une réponse. Quand la question parle de production, le message le dit.
- D'une autorisation, il ne dit que l'outil demandé : une commande peut porter un secret, elle se lit dans la page.
- **Le texte d'une question part donc chez Discord.** Si tes agents peuvent y écrire ce qui ne doit pas sortir de ta machine, règle
  `question = "point"` : elle ne sera citée que sur 200 caractères dans les points ; `question = "jamais"` ne l'envoie pas du tout.

## Essayer sans déranger personne

- `python3 -m atboard.pr.suivi --essai` affiche la ligne de chaque PR, ce qui sonnerait et les questions en attente ; `python3 -m
  atboard.pr.suivi --bilan --essai` et `python3 -m atboard.discord.brief --essai`, les deux points. Rien n'est publié, et rien
  ne compte comme dit : le vrai point suivant dira tout. Le brief à l'essai demande sa rédaction à un de tes agents : il coûte quelques jetons.
- Pour voir de vrais messages : un serveur Discord à toi seul, et une copie du fichier de réglages avec les salons de ce serveur, un autre
  dossier `[chemins] etat_discord`, et `[discord] env` vers le fichier de ton jeton (sans lui, il se cherche à côté de la copie). Puis
  `ATBOARD_CONFIG=<la copie> python3 -m atboard.discord.publier --sonne taches "Bonjour"`.

## La tête des deux points (`point.py`)

Le point du matin et le bilan du soir commencent de la même façon, écrits par l'outil sans modèle de langage :

- **Ce qui t'attend** : les questions de tes agents et depuis quand, les PR à décider, et ce que les modules de ton projet y
  mettent ([docs/modules.md](../../docs/modules.md), `"brief"`) ;
- **À savoir** : les autres lignes des modules ;
- **Depuis le dernier point** : ce qui est arrivé aux genres de niveau `point`. Si Discord ne prend pas le message, ces lignes restent
  pour le suivant.

## Le point quotidien (`brief.py`)

Le script relève des faits sur la machine : commits des dernières 24 h, tâches des agents et leurs PR (`atboard taches
--json`), idées du salon `idees`, dernière relecture de nuit, mémoire et disque, quotas des comptes, consommation de la
veille (`conso.py` : par compte, coût équivalent API compté par `../jetons/`, reprises à froid). Un de tes agents les met en forme : le
compte de `[discord] compte`, ou celui par défaut, sans outil ou en lecture seule, lancé hors du projet pour ne pas charger son contexte.
S'il échoue, ou si aucun ne peut le faire, les faits partent bruts. Une copie reste dans `<état de Discord>/brief/AAAA-MM-JJ.md` (`[chemins] etat_discord`).

- `python3 -m atboard.discord.brief --essai` : affiche sans publier.
- Sans salon `brief` ou sans jeton, il ne rédige rien : aucun jeton n'est dépensé.
- Les jours et les heures sont ceux de l'horloge de la machine.

## La relecture de nuit (`../relecture/nuit.py`)

Le relecteur de l'installation (celui qu'une relecture prend sans choix : `[relecture]`), en lecture seule, relit les commits arrivés sur
la branche principale sans passer par une PR depuis sa dernière relecture (les PR ont la leur, à la demande : `atboard relire`). Le
résultat va dans le salon `relecture` et dans `<état de Discord>/relecture/` (`derniere.md` pour le point quotidien) ; un échec, dans
`alertes`. Aucun commit : rien n'est publié. Elle ne part que si un compte peut relire sur cette machine, et si le salon `relecture` est
réglé. Elle lit beaucoup : à lancer à la main ou par son minuteur, selon ce que le quota de ce compte permet.

## Les unités

`install.sh` pose les services et les minuteurs du point quotidien, du bilan et de la relecture de nuit
(`<préfixe>-brief`, `<préfixe>-bilan`, `<préfixe>-relecture`). Un minuteur qui n'est pas encore actif se lance par
`systemctl enable --now <préfixe>-brief.timer`. Tous se taisent si Discord n'est pas réglé.
