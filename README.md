# Atboard

Atboard est un tableau de bord auto-hébergé pour faire travailler des agents de code sur un dépôt git : Claude Code, Codex, Vibe,
Antigravity, ou un autre que tu déclares. Un seul suffit, celui que tu veux.

Sa règle : **une tâche = une conversation = un worktree = une branche**, et une PR seulement si le travail la demande. Tu écris une consigne sur une page ; Atboard ouvre un
worktree de ton dépôt et y lance l'agent du compte que tu choisis : Claude, ChatGPT, Mistral, Gemini ou le tien. Tu suis la conversation depuis ton téléphone ou ton
ordinateur, tu réponds aux questions de l'agent, tu regardes son commit, ou sa PR et sa CI, et c'est toi qui poses ou fusionnes. Plusieurs
tâches avancent en même temps, chacune dans son dossier, sans se marcher dessus.

Atboard est un logiciel libre (licence MIT), écrit en Python avec sa seule bibliothèque standard. Il s'installe sur
ta machine, pour ton projet, avec tes comptes.

*La page de présentation : <https://atboard.app>. English: [README.en.md](README.en.md). L'interface et la documentation sont en français.*

## État

L'outil est jeune, et publié tôt. Ce qui est vérifié, et ce qui ne l'est pas :

- La suite de tests passe : plus de 2 100 tests, `python3 -m unittest discover -s tests -t .`, quelques minutes.
- **L'installation se joue pour de vrai dans la CI** (`tests/installation_reelle.py`), sur une machine Ubuntu neuve, jetée après :
  `install.sh`, systemd, nginx et son certificat, le mot de passe, une tâche menée de la page jusqu'à la branche principale, les
  minuteurs, une mise à jour, une version cassée qui rend la place à l'ancienne, le retrait. L'installation, la tâche, les minuteurs et
  le retrait recommencent avec chaque agent, seul sur la machine. Les programmes des agents et `gh` y sont faux : ce passage éprouve
  l'outil, pas ces programmes.
- Une tâche a été menée pour de vrai par Claude Code et par Codex. **Vibe (Mistral), Antigravity (Gemini) et un agent que tu déclares
  n'ont été essayés que devant de faux programmes**, les deux premiers d'après leur documentation : attends-toi à des écarts.
- Ta machine n'est pas celle de la CI : `./install.sh --verifier` dit si elle convient, sans rien y poser.

L'outil est extrait d'un outil interne, en service quotidien chez son premier utilisateur. Ce qui lui était propre
en a été retiré, et ce que chacun fait à sa façon se règle. Ce dépôt a peu vécu ailleurs : signale ce qui coince.

## Ce que montre la page

- **Travaux** réunit les tâches, les chantiers, les discussions et les aperçus. Les décisions passent en tête.
  Cherche une tâche ou active « À traiter ». Déplie une ligne pour voir les contrôles et toutes les actions.
- **Projet**, **Versions** et **Outils** restent accessibles en bas sur téléphone et à gauche sur ordinateur.
  « Retour » ramène à la même hauteur. « Organiser la page » déplace les blocs et change leur taille par type d'écran.
- **Voir main** ouvre l'application sur la branche principale quand le projet en sert une. La ligne de production
  indique les versions déployées et ce qui reste à livrer.
- **Les comptes et la machine, d'un regard** : un carré par compte, avec son sigle (la part de la semaine déjà prise, ses sessions, sa limite des
  5 heures), un pour la machine (calme, chargée ou saturée, et ce qui y tourne), et sa charge sur 24 heures. Le « + », au bout, ajoute
  d'autres graphiques.
- **« Poser sur main »** : un petit changement part en un commit, sans PR. Et plusieurs conversations peuvent travailler à une même PR.
- **L'historique** : l'arbre des commits, avec les branches en cours, les PR fusionnées ou fermées, et une recherche.
- **La conversation avec chaque agent** : ses messages, ce qu'il a fait entre deux, ses sous-agents. Tu lui écris,
  tu joins des fichiers, tu l'interromps. Ses **questions** et ses **demandes d'autorisation** se répondent depuis
  la page. « @ » y cite une PR, une tâche ou un commit.
- **Le contexte de chaque tâche** : ses décisions, ce qui est vérifié, ce qui reste à faire, dans une fiche que l'agent tient et que tu corriges. Un
  autre agent la reçoit en prenant la suite ; elle et les échanges restent lisibles une fois la tâche finie.
- **Les chantiers** : un objectif plus grand qu'une tâche, avec sa fiche, que chacune de ses tâches reçoit, et leurs PR.
- **Discuter** avec un agent sans créer de branche, en lecture seule, puis en faire une tâche dont la consigne est déjà écrite.
- **Les livraisons** : ce qui est en production, composant par composant, ce qui attend, ton accord avant chaque mise en production, son journal en direct, et le retour à la version d'avant
  si ton projet sait le faire.
- **Les PR et leurs tests**, chez GitHub, sur ta machine ou sur une autre, puis la **fusion, à ton geste** : la page revérifie tout sur GitHub
  avant de fusionner.
- **La relecture à la demande** : par n'importe lequel de tes comptes, en lecture seule ; ses points se confient à l'agent.
  Ceux qui restent ouverts, même après la fusion, se retrouvent dans une seule liste.
- **La consommation**, par compte, par tâche et jour par jour : les jetons, quand le programme les dit, et pour Claude un coût « équivalent API » qui
  n'est pas une facture (les jetons seuls pour un modèle dont l'outil n'a pas le prix).
- **Les réglages** : tes comptes, les projets que montre la page, la version de l'outil et l'état de ses services.
- **Ce que touche une PR**, avant de la fusionner : les composants qu'elle change, ceux qui en dépendent et par quel chemin, les tests qui y passent.
- **L'explorateur**, depuis un téléphone aussi : ses fichiers, ce qu'une tâche y change, qui utilise quoi, et un fichier confié à un agent d'un geste.
- **La mémoire du projet** : ses notes Markdown, reliées entre elles, ce qui a peut-être vieilli, et ce que chaque tâche propose d'y changer. Tu
  les modifies, acceptes ou refuses depuis la page, et tu épingles celles que tes agents doivent connaître.
- **Le Lab**, facultatif : où part le temps de ton app, fonction par fonction, enregistré par Chrome et ouvert dans Firefox Profiler ([docs/profileur.md](docs/profileur.md)).
  Et de courtes mesures, sur ton téléphone aussi, qui disent si une version est plus lente que l'autre ([docs/lab.md](docs/lab.md)).
- **Tes machines**, facultatif : jumelle ton Mac ou ton PC ([docs/jumelage.md](docs/jumelage.md)). Si tu l'accordes, un agent y ouvre ton app dans un vrai navigateur, avec sa
  carte graphique, s'en sert et enregistre ce que cela coûte ([docs/navigateur.md](docs/navigateur.md)).
- **« Tester »**, avec le Lab : d'un toucher, sans rien installer, un agent se sert de sa version dans un onglet de ton navigateur et mesure tout d'un coup
  ([docs/tester.md](docs/tester.md)).
- **Discord**, facultatif : ton téléphone sonne quand une PR ou un agent t'attend, ou qu'une livraison échoue ; le reste tient dans deux points par jour.

Le détail de chaque geste : [MODE_EMPLOI.md](MODE_EMPLOI.md).

## Comment ça marche, honnêtement

Atboard n'est pas un agent. Il lance le programme **officiel** de chaque connecteur dans un terminal caché (tmux), avec
le compte que **tu** as connecté toi-même, et parle à GitHub par `gh`.

- **Claude Code** : l'outil lit les journaux qu'il écrit, et tape dans son terminal ce que tu écris sur la page.
- **Codex, Vibe, Antigravity et un agent déclaré** : l'outil les lance un message à la fois, par leur mode sans écran, et garde
  lui-même la conversation. Ils ne posent donc pas de question en cours de route, et n'ont pas de session dans l'app de leur éditeur.

Claude Code est donc piloté **par son terminal**. C'est la principale fragilité de l'outil, si tu t'en sers : il dépend de ce que
Claude Code affiche et écrit, qui n'est pas une interface promise. Il a été essayé avec ces versions
(`installation/COMPATIBILITE`), et seules comptent celles des programmes que tu as :

| Programme | Version essayée |
| --- | --- |
| Claude Code | 2.1.353 |
| Codex CLI | 0.177.4 |
| tmux | 3.3a |
| git | 2.39 |
| gh (GitHub CLI) | 2.108 |

Vibe et Antigravity n'y sont pas : aucune version n'en a encore été essayée ici.

Une version courte vaut pour toutes celles qui commencent ainsi : « 2.39 » couvre 2.39.5. L'installation compare ces
versions à celles de ta machine et **prévient** quand elles diffèrent, sans rien bloquer. **Une mise à jour de Claude
Code peut casser l'outil** : la lecture des conversations, l'envoi des messages, les réponses aux demandes.

L'étape suivante, prévue, passe par l'interface documentée de Claude Code plutôt que par son terminal.

Ce qui tourne, ce que l'outil écrit et ce qu'il lit : [docs/fonctionnement.md](docs/fonctionnement.md).

## Comptes et conditions d'utilisation

Atboard n'est un produit ni d'Anthropic, ni d'OpenAI, ni de Mistral AI, ni de Google, et n'a aucun lien avec ces sociétés.

- **Il ne lit, ne garde et ne transmet aucun identifiant de tes comptes** (ceux de tes agents, et GitHub). Tu te connectes
  toi-même, dans les programmes officiels, ceux dont tu te sers : `claude` puis `/login` ; `codex login` ; `vibe --setup` ; `agy login` ; `gh auth login`. La page peut les
  lancer pour toi (« Réglages ») : elle montre le lien et le code qu'ils donnent, et c'est eux qui rangent la
  connexion (sauf Vibe, qui se connecte dans un terminal). L'outil dit seulement à chaque programme quel dossier de compte
  prendre. Le seul secret qu'il lit est facultatif : le jeton du bot
  Discord, si tu en poses un toi-même sur la machine.
- **Une installation sert une personne et ses comptes.** On ne prête pas son abonnement : qui veut se servir
  d'Atboard installe sa propre instance, avec ses propres comptes.
- **Tu restes tenu par les conditions de ton abonnement.** Pour Claude Code, Anthropic les donne sur cette page.
  Lis-la avant d'installer : <https://code.claude.com/docs/en/legal-and-compliance>

## Sécurité

Cette page lance des agents qui **exécutent du code sur ta machine**. Qui s'y connecte en propriétaire peut y faire
tourner ce qu'il veut. Prends donc toutes ces précautions.

1. **Jamais ouverte à tout Internet.** nginx ne sert la page qu'aux réseaux de `[page] reseaux`. Par défaut : les
   plages d'un réseau privé (celles de Tailscale) et la machine elle-même. Un réseau privé est conseillé.
2. **Une session pour les données et pour les actions.** Soit un mot de passe, choisi sur la machine par
   `atboard acces` (12 caractères au moins ; seule son empreinte est gardée ; personne n'entre tant qu'il n'est pas
   choisi). Soit la session de ton projet, que son serveur vérifie à chaque demande (`[acces] mode = "delegue"`).
3. **Trois gardes dans le service**, pour chaque action : l'origine (elle vient de l'adresse de la page, pas d'un
   autre site), la session (relue à chaque demande, lecture comprise), le propriétaire (lui seul lance, écrit, répond,
   fusionne, installe, ajoute un compte ou un projet).
4. **Une machine dédiée, de préférence.** **Atboard tourne en root** : le service de la page, les minuteurs, et les
   agents eux-mêmes. Un agent peut donc lire et modifier tout ce qui est sur la machine, et agir sur GitHub avec le
   compte que tu as connecté par `gh`. N'y laisse rien qu'un agent ne doit pas voir.

Ce qui se lit **sans session**, depuis les réseaux autorisés seulement :

- la page elle-même, sans aucune donnée ;
- ses réglages d'affichage (`js/installation.js`) : la version de l'outil, le nom du projet et de la machine, les
  noms des comptes et de leurs abonnements, leurs modèles, ce qui est branché ;
- ce qui tourne sur la machine (`/traitements.json`) : les tâches en cours par leur nom et leur titre, la mémoire,
  la charge des dernières 24 heures, les traitements. Le relevé vaut pour toute la machine : une session d'agent ouverte
  pour un autre projet y paraît sous son nom, et un traitement lourd sous son libellé. S'y ajoute ce qui t'attend : le
  titre des PR à décider et des tâches dont l'agent a une question, jamais la question.
  Le texte des consignes et des conversations n'y est pas. Mais le nom d'une tâche lancée sans
  titre résume sa consigne, ou en reprend les premiers mots : donne un titre quand son sujet ne doit pas se lire ainsi.
- si tu allumes le jumelage, le programme à lancer sur une machine ; un code de jumelage s'y essaie aussi ([docs/jumelage.md](docs/jumelage.md)).

Les données du projet, les conversations et toutes les actions exigent une session.

Si l'outil sert aussi l'app de ton projet (`[apercu] main`), elle s'ouvre à une **autre origine** : le code d'un commit
ne peut ni lire la page, ni déclencher ses actions. Une faille se signale en privé : [SECURITY.md](SECURITY.md).

## Ce qu'il faut

- Une machine **Linux avec systemd**, où tu es root.
- **Python 3.11** ou plus, à `/usr/bin/python3`. Rien d'autre à installer pour Python.
- **git**, **tmux**, la **GitHub CLI** (`gh`) et **nginx**. Si le groupe de nginx n'est pas `www-data` sur ta
  distribution, dis-le dans `[machine] groupe_socket`.
- **Un programme d'agent**, et l'abonnement auquel tu te connectes toi-même. N'importe lequel, et un seul suffit : **Claude Code** (Claude),
  **Codex CLI** (ChatGPT), **Vibe** (Mistral) ou **Antigravity** (Gemini). Un autre qui se lance en une commande se déclare
  (`[connecteurs.<nom>]`, dans [docs/reglages.md](docs/reglages.md)).
- **Ton projet** : un dépôt hébergé sur GitHub, cloné sur la machine. Si sa branche principale ne s'appelle pas `main`, dis son nom
  dans `[projet] branche`.
- **Un nom de domaine**, pour l'adresse de la page (plus bas).

## Installer, pas à pas

Atboard tourne en root : tout ce qui suit se fait dans une session root (`sudo -i`). C'est là que l'outil cherchera
tes connexions.

**1. Connecte les programmes, toi-même** : GitHub, et l'agent que tu veux. L'installation s'arrête si `gh` n'est pas connecté, ou si
aucun programme d'agent n'est sur la machine.

```bash
gh auth login
claude            # Claude : puis /login, puis quitte
codex login       # ou ChatGPT
vibe --setup      # ou Mistral
agy login         # ou Gemini
```

Les autres comptes s'ajoutent et se connectent ensuite depuis la page (« Réglages », « Comptes »), ou dans le fichier de
réglages (`[comptes.<nom>]` dans [docs/reglages.md](docs/reglages.md)).

**2. Clone Atboard.**

```bash
git clone <adresse de ce dépôt> atboard
cd atboard
```

**3. Écris les réglages de ton installation**, à partir du modèle. Seul le début est à remplir : le nom du projet,
le chemin de son dépôt sur la machine, son domaine, et à qui est ton compte (`connecteur`).

```bash
mkdir -p /etc/atboard
cp installation/reglages.exemple.toml /etc/atboard/mon-projet.toml
```

**4. Vérifie ta machine.** Rien n'est installé. L'outil regarde ce qui manque, puis essaie une fois, pour de vrai, ce qu'il lui
demandera : une session cachée, un worktree, une poussée à blanc vers GitHub, le démarrage de ton agent, la mémoire qu'on peut lui
limiter… Une ligne marquée d'une croix arrêterait l'installation ; un avertissement est à lire.

```bash
./install.sh --config /etc/atboard/mon-projet.toml --nginx --verifier
```

La même commande avec `--a-blanc` dit chaque geste que ferait l'installation, sans en faire un seul.

**5. Installe.** C'est tout ou rien : au premier échec, la machine revient comme avant et la dernière ligne dit
pourquoi. Sans `--nginx`, tout est posé sauf la configuration de nginx, et la page n'est pas servie.

```bash
./install.sh --config /etc/atboard/mon-projet.toml --nginx
```

**6. Choisis le mot de passe de la page.** Il se tape sur la machine, jamais sur la ligne de commande.

```bash
atboard acces
```

**7. Ouvre `https://dev.<domaine>`** depuis un appareil de tes réseaux autorisés.

À la fin, l'installation rappelle ce qui te reste à faire. À ne pas oublier :

- **dis ce que ta machine porte à la fois**, dans `[charge]` : combien de sessions, combien de traitements lourds, et la mémoire que les
  agents ne dépassent pas (`memoire = "75%"`), pour que la machine reste debout quand ils s'emballent. Sans rien régler, ni les
  sessions ni leur mémoire n'ont de limite. Comment choisir : [MODE_EMPLOI.md](MODE_EMPLOI.md), « Ce que la machine porte à la fois » ;
- avec un compte Claude connecté **après** l'installation, pour ouvrir aussi des sessions depuis son app, touche « Oui » : « Réglages »,
  « Comptes », « Sessions depuis l'app Claude ».

`atboard verifier` refait la vérification quand tu veux, et regarde aussi les comptes, les services et l'adresse de la page. C'est la
première chose à lancer quand quelque chose ne va pas.

**Mettre à jour** : quand une version plus récente est publiée, un point paraît sur « Outils », puis sur « Réglages ». Son volet « Version » liste
toutes les versions et leurs nouveautés ; « Mettre à jour » installe la dernière et recharge la page dessus. Si elle ne démarre pas, l'ancienne
reprend ; les
trois dernières restent sur la machine. À la main : `git pull` dans le clone, puis la même commande `./install.sh`,
avec `--nginx` si le journal des versions dit que la configuration de nginx a changé : le bouton n'y touche jamais.
Sans rien toucher : `[outil] automatique = true` installe chaque version dès sa publication ; c'est éteint par défaut.

## L'adresse de la page

La page d'un projet est au sous-domaine `dev.` de son domaine : avec `domaine = "example.org"`, c'est `https://dev.example.org`. Si
cette adresse ne te va pas, donne la tienne dans `[page] hote`, et lis-la partout où ce guide dit `dev.<domaine>`. Deux choses sont à ta
charge :

- **le DNS** : un enregistrement pour `dev.<domaine>`, qui mène à la machine. Si la page ne s'ouvre que depuis ton
  réseau privé, c'est l'adresse de la machine dans ce réseau ;
- **le certificat** de `dev.<domaine>`, à obtenir **avant** `install.sh --nginx`, qui s'arrête s'il manque. Par
  défaut, l'outil prend celui que Let's Encrypt (certbot) range dans `/etc/letsencrypt/live/dev.<domaine>/`. Un autre
  se nomme par `[page] certificat` et `cle`.

Plusieurs projets sur la même machine ont chacun leur adresse, leur mot de passe et leur page, et aucune ne propose ni ne liste les
autres. Un projet sans domaine peut se montrer dans la page d'un autre ([MODE_EMPLOI.md](MODE_EMPLOI.md), « Les projets de la page »).

nginx écoute sur le port 443 pour la page. Le port 80 renvoie vers https et sert le dossier que certbot utilise pour
renouveler un certificat. Si l'outil sert l'app de ton projet, elle est sur un second port (8443 par défaut).

## Les réglages, en bref

Une installation, c'est un fichier : `/etc/atboard/<nom>.toml`. Le minimum :

```toml
[projet]
nom = "Mon projet"
depot = "/srv/mon-projet"
domaine = "example.org"

[comptes.principal]
connecteur = "claude"      # ou "chatgpt", "mistral", "gemini", ou l'agent que tu déclares
```

Tu y règles aussi les autres comptes et leurs modèles, qui ouvre la page, ce que la machine porte à la fois (`[charge]`), le contrôle de ta
CI qu'une fusion attend (`[pr] ci_requise` : à nommer dès que tu as une CI) et la façon de fusionner, la commande qui prépare un worktree
neuf (`[worktree] preparer`), ce que l'outil dit à tes agents (`[taches] consignes`), l'heure de ce qui se fait la nuit (`[horaires]`),
Discord. Aucun identifiant de connexion ne s'y écrit. Tous les réglages, un par un : [docs/reglages.md](docs/reglages.md).

## Les modules

Atboard ne sait rien de ton projet. Ce qu'il te faut en plus s'écrit dans un module : un paquet Python de ton dépôt,
qui ajoute une commande, complète les données de la page, ou fournit l'aperçu d'un commit. Un exemple testé est dans
`exemples/module_exemple/`, et un module d'aperçus dans `exemples/module_apercu/`. Le guide : [docs/modules.md](docs/modules.md).

## Les limites

- **Linux, systemd et nginx** seulement.
- **Tout tourne en root**, les agents compris.
- **GitHub seulement**, par `gh`.
- **Claude Code piloté par son terminal** : lié à des versions précises (plus haut).
- **Vibe, Antigravity et un agent déclaré, jamais essayés pour de vrai** (plus haut) ; Vibe se connecte dans un terminal.
- **Répondre à une question ou à une autorisation depuis la page** ne vaut que pour Claude Code : les autres programmes n'en posent pas
  quand ils tournent sans écran.
- **Interface et documentation en français.**
- **Ni aperçu ni captures génériques** : montrer un commit à l'essai, ou des images avant/après, demande un module
  écrit pour ton projet.
- **La page ne s'étend pas** : un module lui apporte des données, pas de bouton ni d'écran.
- **Pas de désinstallation complète** : un projet se retire, mais ce qui reste est à retirer à la main (la liste est dans
  [docs/fonctionnement.md](docs/fonctionnement.md)).
- **Le coût affiché est une estimation**, d'après une table de prix écrite dans le code.

Ce qui est prévu, sans date :

- un pilote par l'interface documentée de Claude Code ;
- un aperçu et des captures génériques ;
- tourner sans root.

## La carte du code

Un sujet par dossier, des fichiers qu'on lit en entier (600 lignes au plus), des dépendances à sens unique. Le tableau
qui fait foi est dans `tests/test_architecture.py`.

| Dossier | Ce qu'il porte |
| --- | --- |
| `atboard/socle/` | ce dont tous les sujets ont besoin : réglages, modules, git, système. Il n'importe rien d'autre |
| `atboard/taches/` | les tâches : une tâche = un worktree = une session = une branche |
| `atboard/conversations/` | la conversation d'une tâche : la lire dans son journal, écrire à l'agent, garder une copie de ce qui s'est dit |
| `atboard/contexte/` | la fiche de contexte d'une tâche : ce qu'un autre agent doit savoir pour prendre la suite, et ce qui en reste après |
| `atboard/chantiers/` | un objectif plus grand qu'une tâche : sa fiche, ses tâches, ce qui passe de l'un aux autres |
| `atboard/moteurs/` | les agents autres que Claude Code : lancer Codex, Vibe, Antigravity ou un agent déclaré, et tenir leur conversation |
| `atboard/pr/` | les PR : GitHub, leurs règles, leur suivi |
| `atboard/relecture/` | les relectures de PR, à la demande du propriétaire |
| `atboard/versions/` | le service de la page : ce qu'elle lit, ce qu'elle fait faire |
| `atboard/machine/` | ce qui tourne sur la machine (`/traitements.json`) |
| `atboard/lab/` | le Lab, facultatif : mesurer ce que consomme le logiciel du projet, comparer deux versions |
| `atboard/jumelage/` | les machines jumelées, facultatif : le code, le jeton, leur état, le programme qui y tourne et le navigateur qu'il pilote |
| `atboard/navigateur/` | la commande des agents pour s'en servir, et la mesure de leurs gestes |
| `atboard/tester/` | « Tester » : l'accord du propriétaire, et l'onglet de son navigateur où un agent se sert de l'app |
| `atboard/memoire/` | la mémoire du projet : ses notes Markdown, lues dans git, et changées par un commit que le propriétaire confirme |
| `atboard/impact/` | ce que touche une PR, et l'explorateur : fichiers, composants, dépendances et tests, lus dans git, en lecture seule |
| `atboard/jetons/` | ce que consomment les comptes : le prix des modèles, la lecture des journaux, le relevé |
| `atboard/seuils/` | ce qu'une tâche dépense : l'alerte, l'arrêt de l'agent, la suite que le propriétaire accorde |
| `atboard/outil/` | l'outil lui-même : sa version, sa mise à jour, ses services, les projets de la page, l'installation que décrit le dépôt du projet |
| `atboard/apercu/` | les aperçus : `atboard apercu`, et les protocoles que suit un module du projet |
| `atboard/captures/` | les images avant/après d'une tâche : le registre que remplit un module du projet |
| `atboard/discord/` | Discord, facultatif : ce qui t'attend, la ligne de chaque PR, les deux points du jour, la consommation |
| `atboard/commandes.py` | la commande `atboard` : chaque commande, et la fonction qui la fait |

| Autour | Ce qu'il porte |
| --- | --- |
| `bin/` | les quatre lanceurs : la commande, la page, le relevé de la machine, les serveurs des comptes |
| `page/` | la page : `index.html`, puis `js/` et `styles/`, un fichier par sujet, servis sans construction |
| `installation/` | l'installation : ce qu'il faut à la machine, ce qu'on y essaie avant, les unités, nginx, l'exemple de réglages |
| `install.sh`, `essai.sh` | installer ; servir la page d'un dossier à l'essai, à côté de celle en service |
| `exemples/` | des modules de projet : le plus petit qui serve, des aperçus, une livraison, le Lab |
| `docs/` | les réglages, les modules, le fonctionnement |
| `tests/` | les tests |

## Les tests

```bash
python3 -m unittest discover -s tests -t .
```

Aucun ne touche à la machine : ni systemd, ni nginx, ni compte. Ceux de la page tournent dans Node et sont
sautés s'il est absent. L'installation réelle ne se joue que dans la CI ; pour ta machine, c'est `./install.sh --verifier`. Pour contribuer : [CONTRIBUTING.md](CONTRIBUTING.md). Ce qui change d'une version à l'autre :
[CHANGELOG.md](CHANGELOG.md).

## Licence

MIT : voir [LICENSE](LICENSE).
