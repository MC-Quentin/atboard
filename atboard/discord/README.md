# Discord (facultatif)

Atboard peut dire dans un serveur Discord ce qui se passe sur la machine : une tâche lancée, une PR ouverte, sa CI, une
relecture, une fusion, le bilan du jour, un point quotidien. C'est un canal en plus de la page, à sens unique : l'outil y
écrit par l'API REST d'un bot, il n'y reçoit aucun ordre.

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
| `taches` | tâches lancées ou reprises, PR ouvertes, prêtes, fusionnées, CI, relectures ; le bilan du jour | la commande `atboard`, `pr/suivi.py` |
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
# env = "/etc/atboard/atboard.discord.env"    # où est le jeton, si ce n'est pas l'emplacement par défaut

[discord.salons]         # clé = identifiant du salon ; une clé absente : rien n'y est publié
taches = "…"
alertes = "…"
brief = "…"
relecture = "…"
idees = "…"
```

Les identifiants restent dans ce fichier, sur la machine : aucun n'est écrit dans le code ni dans un dépôt.

Essayer : `python3 -m atboard.discord.publier taches "Bonjour"`. Un message se découpe sous 2 000 caractères ; aucune
mention ne notifie personne.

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
