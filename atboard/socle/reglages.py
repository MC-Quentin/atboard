"""Les réglages de l'outil, lus UNE fois : le projet, la machine, les comptes, les adresses, les contrôles de la CI.

Tout ce qui est propre à une installation vient de son fichier de réglages (TOML, `installation/reglages.exemple.toml`) :

    ATBOARD_CONFIG=/chemin/x.toml     celui-là ; vide : aucun, les valeurs par défaut seules (les tests)
    sinon /etc/atboard/*.toml         le seul, ou celui dont le dépôt ou les worktrees contiennent le dossier courant

Une installation a un PRÉFIXE (`atboard` par défaut) : ses unités, ses dossiers d'état et ses verrous en portent tous le nom, ce qui
laisse plusieurs installations vivre sur la même machine. Un réglage qu'un seul module lit et qui ne décrit que lui (une borne, une
durée) reste dans ce module. Ce qui est écrit aussi hors de Python (nginx, les unités, la page) est comparé par tests/test_reglages.py.
"""

import glob
import os
import re
import shutil
import tomllib

# ── Le fichier de réglages ─────────────────────────────────────────────────────────────────────

DOSSIER_CONFIG = "/etc/atboard"


def _lire(chemin):
    try:
        with open(chemin, "rb") as f:
            return tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise SystemExit(f"atboard : réglages illisibles ({chemin}) : {exc}") from None


def _trouver():
    """(chemin, contenu) du fichier de réglages de cette installation ; (None, {}) : les valeurs par défaut."""
    explicite = os.environ.get("ATBOARD_CONFIG")
    if explicite is not None:
        return (explicite, _lire(explicite)) if explicite else (None, {})
    lus = [(chemin, _lire(chemin)) for chemin in sorted(glob.glob(f"{DOSSIER_CONFIG}/*.toml"))]
    if len(lus) <= 1:
        return lus[0] if lus else (None, {})
    try:
        ici = os.getcwd()
    except OSError:
        ici = ""
    for chemin, contenu in lus:
        projet = contenu.get("projet") if isinstance(contenu.get("projet"), dict) else {}
        depot = projet.get("depot") if isinstance(projet.get("depot"), str) else ""
        worktrees = projet.get("worktrees") if isinstance(projet.get("worktrees"), str) else ""
        racines = [r.rstrip("/") for r in (depot, worktrees or (depot.rstrip("/") + "-worktrees" if depot else "")) if r]
        if any(ici == r or ici.startswith(r + "/") for r in racines):
            return chemin, contenu
    # Plusieurs installations, et rien ne dit laquelle : mieux vaut s'arrêter que d'agir avec les réglages d'une autre.
    raise SystemExit(f"atboard : plusieurs installations ({', '.join(os.path.basename(c) for c, _ in lus)}) et ce dossier n'est à aucune : "
                     f"lance la commande depuis le dépôt du projet, ou dis laquelle (ATBOARD_CONFIG={DOSSIER_CONFIG}/<nom>.toml).")


CONFIG, _C = _trouver()


def _section(nom):
    trouve = _C.get(nom)
    return trouve if isinstance(trouve, dict) else {}


def _lu(section, cle, defaut):
    """La valeur de ce réglage si elle a le type de son défaut, sinon le défaut."""
    trouve = _section(section).get(cle, defaut)
    return trouve if isinstance(trouve, type(defaut)) and not isinstance(trouve, bool) or isinstance(trouve, bool) and isinstance(defaut, bool) else defaut


# ── L'installation, le projet et ses worktrees ─────────────────────────────────────────────────

PREFIXE = _C.get("prefixe") if isinstance(_C.get("prefixe"), str) and re.fullmatch(r"[a-z][a-z0-9-]{0,30}", _C.get("prefixe") or "") else "atboard"
PROJET = _lu("projet", "nom", "Projet")  # le nom que la page affiche : « DEV.<nom> »
MAIN = _lu("projet", "depot", "/srv/projet").rstrip("/")
WT_ROOT = _lu("projet", "worktrees", MAIN + "-worktrees").rstrip("/")
# Emplacement par défaut de Claude Code, si une session crée son worktree sans passer par le crochet.
WT_FALLBACK = MAIN + "/.claude/worktrees"
WT_RACINES = (WT_ROOT, WT_FALLBACK)
WT_PREFIXES = tuple(racine + "/" for racine in WT_RACINES)
DEPOT_GITHUB = _lu("projet", "github", "")  # « compte/depot » : install.sh le lit dans l'adresse d'`origin` s'il manque
# Le dossier personnel du compte qui fait tourner l'outil : c'est là que Claude Code et Codex rangent leurs journaux.
DOMICILE = _lu("machine", "domicile", os.path.expanduser("~")).rstrip("/") or "/root"
# D'où tourne ce code : son dépôt, ou la version installée.
OUTIL = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
try:
    with open(OUTIL + "/VERSION", encoding="utf-8") as _f:
        VERSION = _f.read().strip()
except OSError:
    VERSION = ""
# La version installée (install.sh) ; sinon on est dans un dépôt, et la commande est celle de ce dossier.
INSTALLATION = _lu("chemins", "installation", f"/usr/local/lib/{PREFIXE}-dev")
LIBEXEC = _lu("chemins", "libexec", f"/usr/local/libexec/{PREFIXE}")  # les lanceurs, là où les unités les cherchent
INSTALLE = OUTIL.startswith(INSTALLATION + "/")
COMMANDE = OUTIL + "/bin/atboard"
# Ce qui, dans le dépôt du PROJET, décrit l'installation de l'outil pour lui (réglages, modules, nginx) : une fusion qui y
# touche se met en service au geste du propriétaire (outil/). Vide : la page ne suit pas l'installation.
OUTIL_INSTALLE = re.compile(_lu("outil", "chemins", "")) if _lu("outil", "chemins", "") else None
OUTIL_INSTALLER = _lu("outil", "installer", "")  # le programme du dépôt du projet qui installe : « outil/install.sh »

SHA_RE = re.compile(r"^[0-9a-f]{7,40}$")
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,60}$")  # le nom d'une tâche

# Les modules du projet, chargés au démarrage (socle/modules.py) : des dossiers à ajouter au chemin de Python, des noms à importer.
MODULES_CHEMINS = tuple(_lu("modules", "chemins", []))
MODULES_NOMS = tuple(_lu("modules", "noms", []))

# ── Ce que l'outil écrit ───────────────────────────────────────────────────────────────────────

STATE = _lu("chemins", "etat", f"/var/lib/{PREFIXE}-taches")
REGISTRE = STATE + "/taches"  # une fiche JSON par tâche
RELECTURE = STATE + "/relecture"  # <n° de PR>.json, .etat.json, .corriges.json
DEMANDES = RELECTURE + "/demandes"
PAUSES = RELECTURE + "/pauses.json"
SUIVI = STATE + "/suivi.json"  # où en était chaque PR au dernier tour du suivi (pr/suivi.py)
CAPTURES = STATE + "/captures"
JOINTES = STATE + "/jointes"  # les fichiers joints aux messages, un dossier par tâche
BROUILLONS = STATE + "/brouillons"  # ceux d'une tâche pas encore lancée ; à part : le ménage efface de JOINTES ce qui n'est pas une tâche
DEPARTS = STATE + "/departs"  # une tâche, de sa demande à son premier message
# Les traitements finis, une ligne chacun : écrits par ceux qui prennent le verrou des tâches lourdes (avec leur résultat
# s'ils le disent), par le service de la machine pour les autres.
TRAITEMENTS = os.environ.get("ATBOARD_TRAITEMENTS_JOURNAL", STATE + "/traitements.jsonl")
STATE_DISCORD = _lu("chemins", "etat_discord", f"/var/lib/{PREFIXE}-discord")
JOURNAL_DISCORD = STATE_DISCORD + "/journal.jsonl"  # ce que consomment les automatismes
JETONS = STATE + "/jetons"  # ce que consomment les comptes et les tâches : le relevé (journaux.json), ce qu'on en lit (resume.json)
# Où une relecture pose son worktree, « <préfixe>-relecture-<n° de PR>-… », le temps de lire la PR.
RELECTURE_TMP = _lu("chemins", "relectures", "/var/tmp").rstrip("/")
# Les conteneurs de Docker (son réglage `data-root`), lus pour dire ce qui tourne sur la machine.
DOCKER = _lu("chemins", "docker", "/var/lib/docker").rstrip("/") + "/containers"

# ── Les comptes et leurs sessions ──────────────────────────────────────────────────────────────

# Chacun se connecte LUI-MÊME à Claude Code (`claude`, puis /login) et à Codex : l'outil ne lit ni ne garde aucun identifiant.
# Un compte = un dossier de Claude Code (CLAUDE_CONFIG_DIR). Le premier est celui par défaut.
CLAUDE = _lu("outils", "claude", "") or shutil.which("claude") or f"{DOMICILE}/.local/bin/claude"
CLAUDE_NATIF = f"{DOMICILE}/.claude"  # le dossier que Claude Code prend sans qu'on lui dise rien
_COMPTES = {nom: reglage for nom, reglage in _section("comptes").items() if isinstance(reglage, dict) and re.fullmatch(r"[a-z][a-z0-9]{0,20}", nom) and nom != "codex"}
_COMPTES = _COMPTES or {"principal": {}}
PROFILS = {nom: str(c.get("dossier") or (CLAUDE_NATIF if i == 0 else f"{DOMICILE}/.claude-{nom}")).rstrip("/") for i, (nom, c) in enumerate(_COMPTES.items())}
COMPTE_DEFAUT = next(iter(PROFILS))
# Ce que Claude Code note de lui-même pour un compte (quota, réglages) : à côté du dossier natif, dans les autres.
CLAUDE_STATE = {nom: f"{DOMICILE}/.claude.json" if dossier == CLAUDE_NATIF else f"{dossier}/.claude.json" for nom, dossier in PROFILS.items()}
RC_CAPACITY = {nom: c.get("capacite") if type(c.get("capacite")) is int and 0 < c["capacite"] <= 32 else 2 for nom, c in _COMPTES.items()}  # sessions ouvertes depuis l'app Claude (bin/atboard-rc)
# Ce que chaque compte ACCEPTE. Des alias : chacun suit la dernière version de sa famille.
MODELES = {nom: tuple(m for m in c.get("modeles") or () if isinstance(m, str)) or ("opus", "sonnet", "haiku") for nom, c in _COMPTES.items()}
EFFORTS = ("low", "medium", "high", "xhigh", "max")
NOMS_COMPTES = {nom: str(c.get("nom") or nom.capitalize()) for nom, c in _COMPTES.items()}  # le nom qui s'affiche
ABONNEMENTS = {**{nom: str(c.get("abonnement") or "Claude") for nom, c in _COMPTES.items()}, "codex": _lu("codex", "abonnement", "ChatGPT")}
# Sans choix, ce que le compte ferait : {modele, effort}.
DEFAUTS_COMPTES = {nom: {"modele": str((c.get("defaut") or {}).get("modele") or MODELES[nom][0]), "effort": str((c.get("defaut") or {}).get("effort") or "high")} for nom, c in _COMPTES.items()}
CODEX = _lu("outils", "codex", "")  # le programme de Codex ; vide : cherché (socle/systeme.py)
CODEX_ACTIF = _lu("codex", "actif", True)  # Codex relit des PR et son quota se montre, s'il est installé
SESSIONS_CODEX = _lu("codex", "sessions", f"{DOMICILE}/.codex/sessions")
SOCK_DIR = _lu("chemins", "sessions", f"/run/{PREFIXE}-taches")
SOCK = SOCK_DIR + "/tmux.sock"  # le tmux caché des sessions lancées par `atboard`
ATTENTES = SOCK_DIR + "/attentes"  # ce que Claude Code attend du propriétaire : une fiche et une socket par demande ouverte
RC_DIR = _lu("chemins", "rc", f"/run/{PREFIXE}-rc")  # les serveurs Remote Control, un tmux par compte (bin/atboard-rc)
RC_UNITE = f"{PREFIXE}-rc@{{}}.service"  # .format(compte)

# ── Les PR ─────────────────────────────────────────────────────────────────────────────────────

# Le contrôle qui tourne sur toute PR prête : sans lui, rien n'a été vérifié. Vide : la CI est verte dès que tous ses contrôles le sont.
CI_REQUISE = _lu("pr", "ci_requise", "")
# Les contrôles attendus, dans l'ordre où la CI les passe : absent, l'un d'eux n'a pas encore tourné.
CI_CONTROLES = tuple(_lu("pr", "ci_controles", [CI_REQUISE] if CI_REQUISE else []))
RISQUES = ("faible", "moyen", "eleve")
# Le niveau de risque d'une PR, posé par la CI du projet en étiquette « risque:<niveau> ». Faux : le projet n'en pose pas,
# et toute PR vaut `RISQUE_DEFAUT`.
RISQUE_ETIQUETE = _lu("pr", "risque_etiquete", False)
RISQUE_DEFAUT = _lu("pr", "risque_defaut", "moyen") if _lu("pr", "risque_defaut", "moyen") in RISQUES else "moyen"
# Ce qui se VOIT dans l'aperçu : les fichiers du site (expressions régulières sur le chemin), sauf ceux sans rendu.
SITE = re.compile(_lu("pr", "site", "")) if _lu("pr", "site", "") else None
SANS_RENDU = re.compile(_lu("pr", "sans_rendu", r"(\.md$|\.(test|spec)\.[cm]?[jt]sx?$|/__tests__/)"))
# Les dossiers de tête que l'aperçu ne lance pas, et leur nom : {"api": "API"}.
HORS_APERCU = {str(k): str(v) for k, v in _lu("pr", "hors_apercu", {}).items()}
RELECTEURS = {**({"codex": "Codex"} if CODEX_ACTIF else {}), **{nom: f"Claude ({NOMS_COMPTES[nom]})" for nom in PROFILS}}

# ── Les worktrees des tâches ───────────────────────────────────────────────────────────────────

# Les fichiers locaux du dépôt principal (jamais versionnés : `.env`) reliés dans chaque worktree neuf.
WT_LIENS = tuple(x for x in _lu("worktree", "liens", []) if isinstance(x, str))
# La commande qui prépare un worktree neuf (ses dépendances), lancée dans son dossier : ["npm", "ci"]. Vide : rien.
WT_PREPARER = tuple(x for x in _lu("worktree", "preparer", []) if isinstance(x, str))
WT_PREPARER_PATH = _lu("worktree", "path", "")  # ce qu'on ajoute en tête du PATH de cette commande
# Son enveloppe mémoire dans la tranche des agents (quand root la lance), et sa durée au plus, en secondes.
WT_PREPARER_MEMOIRE = _lu("worktree", "memoire", "2G")
WT_PREPARER_ECHANGE = _lu("worktree", "echange", "256M")
WT_PREPARER_DELAI = _lu("worktree", "delai", 600)

# ── L'aperçu d'un commit (fourni par un module du projet ; l'outil n'en garde que l'état) ──────

APERCU_UNIT = f"{PREFIXE}-apercu.service"
APERCU_PREP = f"{PREFIXE}-apercu-prep"
APERCU_STATE = _lu("chemins", "apercu", f"/run/{PREFIXE}-apercu.json")
# Un fichier vide au nom de l'adresse servie : nginx ne relaie un aperçu que s'il existe.
APERCU_ACTIF = _lu("chemins", "apercu_actif", f"/run/{PREFIXE}-apercu-actif")
# Chaque préparation sert à SON adresse locale, 127.a.b.c, que retient le cookie du navigateur (`apercu.a.b.c`,
# nginx) : un aperçu remplacé devient « éteint », jamais un autre commit sous le même choix.
ADRESSE_RE = re.compile(r"^\d{1,3}\.\d{1,3}\.\d{1,3}$")

# ── La page ────────────────────────────────────────────────────────────────────────────────────

# La règle : la page d'un projet est au sous-domaine `dev.` de son domaine. Sans domaine (un essai), elle n'a que `localhost`.
DOMAINE = _lu("projet", "domaine", "").strip().lower().strip(".")
HOTE = "dev." + DOMAINE if DOMAINE else "localhost"
ADRESSE_PAGE = "https://" + HOTE
# Deux origines (installation/nginx.conf) : la page, et l'app du projet qu'elle ouvre (main ou un aperçu). Réglables pour un essai (essai.sh).
ORIGIN = os.environ.get("ATBOARD_PAGE_ORIGINE", ADRESSE_PAGE)
# L'app du projet, si elle se sert : l'adresse locale où son serveur de développement sert `main` (« http://127.0.0.1:5173 »).
# Vide : le projet n'a rien à ouvrir dans un navigateur, la page n'en propose rien.
APP_MAIN = _lu("apercu", "main", "")
APP_PORT = _lu("apercu", "port", 8443)
# Où écoute le serveur de l'aperçu d'un commit, à son adresse 127.a.b.c (apercu/etat.py) ; 0 : le même port que `main`.
APERCU_PORT = _lu("apercu", "port_local", 0)
APP_ORIGIN = f"{ADRESSE_PAGE}:{APP_PORT}"  # envoyée à la page avec ses réglages
APP_SERVIE = os.environ.get("ATBOARD_APP_ORIGINE", APP_ORIGIN)
ESSAI = "ATBOARD_PAGE_ORIGINE" in os.environ  # une version à l'essai à côté de la page : elle n'écrit rien de durable
PAGE_UNITE = f"{PREFIXE}-versions.service"
MACHINE_UNITE = f"{PREFIXE}-traitements.service"
SUIVI_UNITE = f"{PREFIXE}-suivi-pr.service"  # le suivi des PR, que son minuteur lance et qu'une demande de relecture réveille
ESSAI_UNITE = re.compile(rf"^{re.escape(PREFIXE)}-essai(-\d+)?-page\.service$")  # la page d'un dépôt à l'essai (essai.sh)
SOCKET_PAGE = os.environ.get("ATBOARD_VERSIONS_SOCKET", f"/run/{PREFIXE}-versions/page.sock")
SOCKET_MACHINE = os.environ.get("ATBOARD_TRAITEMENTS_SOCKET", f"/run/{PREFIXE}-traitements/page.sock")
ATBOARD = os.environ.get("ATBOARD_COMMANDE", _lu("outils", "commande", "") or ("/usr/local/bin/atboard" if PREFIXE == "atboard" else f"/usr/local/bin/atboard-{PREFIXE}"))  # à l'essai : celle du même dossier que la page
# Le nom sous lequel on tape la commande sur CETTE installation : c'est lui que disent les messages de l'outil.
NOM = os.path.basename(ATBOARD) or "atboard"
# Les réseaux d'où la page se laisse ouvrir (nginx) : par défaut les plages d'un réseau privé (celles de Tailscale) et la machine elle-même.
PAGE_RESEAUX = tuple(x for x in _lu("page", "reseaux", ["100.64.0.0/10", "fd7a:115c:a1e0::/48", "127.0.0.1", "::1"]) if isinstance(x, str))
# Les adresses de la machine elle-même sur ces réseaux : avec une app servie, nginx n'en laisse passer ni données ni actions
# (le serveur du projet tourne sur la machine et exécute son code). Ses adresses de bouclage en sont toujours.
PAGE_MACHINE = tuple(x for x in _lu("page", "machine", []) if isinstance(x, str))
# Une feuille de style de l'installation, servie après celles de la page : ses couleurs à elle (les variables de base.css).
PAGE_STYLE = _lu("page", "style", "")
PAGE_ENV = f"/etc/{PREFIXE}-versions.env"  # lu par l'unité de la page : ATBOARD_PROPRIETAIRE_ID, hors d'un fichier lu de tous
TEMOIN_VUE = f"__Host-{PREFIXE}_vue"  # le choix de ce navigateur : main, ou l'aperçu d'un commit (versions/apercus.py, nginx)
TLS_CERTIFICAT = _lu("page", "certificat", "")  # pour nginx (install.sh) : le certificat et la clé de `dev.<domaine>`
TLS_CLE = _lu("page", "cle", "")

# ── Qui ouvre la page (versions/acces.py) ──────────────────────────────────────────────────────

# « proprietaire » : UN mot de passe, celui de l'installation (`atboard acces`), et celui qui l'a est le propriétaire.
# « delegue » : la session du navigateur est celle du projet, que SON serveur vérifie ; le propriétaire y a un identifiant.
ACCES_MODE = _lu("acces", "mode", "proprietaire") if _lu("acces", "mode", "proprietaire") in ("proprietaire", "delegue") else "proprietaire"
ACCES_FICHIER = _lu("acces", "fichier", f"{DOSSIER_CONFIG}/{PREFIXE}.acces")  # l'empreinte du mot de passe, jamais le mot de passe
TEMOIN_SESSION = f"__Host-{PREFIXE}_session"  # le cookie de la session ouverte par ce mot de passe
ACCES_SESSIONS = STATE + "/sessions.json"  # les sessions ouvertes : l'empreinte de leur jeton, leur fin
# Mode « delegue » : à qui demander [(hôte, port, chemin)], sous quel nom d'hôte, quel cookie porte la session, quel rôle ouvre la page.
ACCES_ROUTES = tuple((str(r[0]), int(r[1]), str(r[2])) for r in _lu("acces", "routes", []) if isinstance(r, list) and len(r) == 3)
ACCES_HOTE = _lu("acces", "hote", HOTE)
ACCES_TEMOIN = _lu("acces", "temoin", "session")
ACCES_ROLE = _lu("acces", "role", "")
ACCES_CONNEXION = _lu("acces", "connexion", "")  # mode « delegue » : l'adresse où l'on se connecte au projet (un lien dans la page)
# L'identifiant du propriétaire : en mode « proprietaire », il n'y en a qu'un ; en mode « delegue », celui que rend le serveur du projet.
PROPRIETAIRE = "proprietaire" if ACCES_MODE == "proprietaire" else (os.environ.get("ATBOARD_PROPRIETAIRE_ID", "").strip() or _lu("acces", "proprietaire", ""))

# ── Discord (facultatif) ───────────────────────────────────────────────────────────────────────

# {"serveur": id, "salons": {"taches": id, …}} : sans salon, rien n'est publié et rien n'échoue.
DISCORD = {"serveur": _lu("discord", "serveur", ""), "salons": {str(k): str(v) for k, v in _lu("discord", "salons", {}).items()}}
DISCORD_ENV = _lu("discord", "env", f"{DOSSIER_CONFIG}/{PREFIXE}.discord.env")  # DISCORD_BOT_TOKEN=…, lisible du seul compte de l'outil

# ── La relecture ───────────────────────────────────────────────────────────────────────────────

# Ce que le projet ajoute aux consignes du relecteur (ses règles, son modèle de menace) : un fichier texte de son dépôt.
RELECTURE_CONSIGNES = _lu("relecture", "consignes", "")

# ── La machine ─────────────────────────────────────────────────────────────────────────────────

MACHINE_NOM = _lu("machine", "nom", "Machine")  # le nom du carré de la machine, dans le bandeau de la page (court : « VPS »)
FUSEAU = _lu("machine", "fuseau", "")  # le fuseau des minuteurs à heure fixe (« Europe/Paris ») ; vide : l'heure de la machine
# Les scripts du projet qui passent par le verrou des traitements lourds (machine/lourdes.py), par leur nom, et le libellé à
# montrer tant qu'ils ATTENDENT leur tour : { "mes-tests.sh" = "tests : app" }. Le verrou pris, leur annonce compte seule.
SCRIPTS_LOURDS = {str(k): str(v) for k, v in _lu("machine", "scripts", {}).items()}
SOCKET_GROUP = _lu("machine", "groupe_socket", "www-data")  # nginx, et lui seul, joint les deux services
SLICE = _lu("machine", "tranche", "agents.slice")
CGROUPS = "/sys/fs/cgroup"
# Le verrou des tâches lourdes, et qui le tient : « pid<TAB>heure UTC<TAB>tâche ».
VERROU = os.environ.get("HEAVY_LOCK", _lu("chemins", "verrou", f"/run/lock/{PREFIXE}-heavy.lock"))
DETENTEUR = os.path.splitext(VERROU)[0] + ".holder"
