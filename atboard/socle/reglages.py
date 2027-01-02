"""Les réglages de l'outil, lus UNE fois : le projet, la machine, les comptes, les adresses, les contrôles de la CI.

Tout ce qui est propre à une installation vient de son fichier de réglages (TOML, `installation/reglages.exemple.toml`) :

    ATBOARD_CONFIG=/chemin/x.toml     celui-là ; vide : aucun, les valeurs par défaut seules (les tests)
    sinon /etc/atboard/*.toml         celui de la version installée qui tourne ; sinon le seul, ou celui dont le dépôt ou les
                                      worktrees contiennent le dossier courant

Une installation a un PRÉFIXE (`atboard` par défaut) : ses unités et ses dossiers d'état en portent tous le nom, ce qui laisse plusieurs
installations vivre sur la même machine. La file des traitements lourds, elle, leur est commune (`[chemins] verrou`). Un réglage qu'un seul
module lit et qui ne décrit que lui (une borne, une durée) reste dans ce module. Ce qui est écrit aussi hors de Python (nginx, les unités, la
page) est comparé par tests/test_reglages.py.
"""

import glob
import json
import os
import re
import tomllib

from atboard.socle import connecteurs

# ── Le fichier de réglages ─────────────────────────────────────────────────────────────────────

DOSSIER_CONFIG = "/etc/atboard"
# D'où tourne ce code : son dépôt, ou la version installée.
OUTIL = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))


def _lire(chemin):
    try:
        with open(chemin, "rb") as f:
            return tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise SystemExit(f"atboard : réglages illisibles ({chemin}) : {exc}") from None


def table(contenu, section):
    trouve = contenu.get(section)
    return trouve if isinstance(trouve, dict) else {}


def branche_valide(nom):
    """Un nom de branche que git accepte, et que rien n'interprète : il s'écrit dans des commandes, un crochet et des unités. Les lettres de
    toutes les langues en sont (« développement »)."""
    return isinstance(nom, str) and bool(re.fullmatch(r"\w[\w./-]{0,100}", nom)) and ".." not in nom and not nom.endswith(("/", ".", ".lock"))


def prefixe_de(contenu):
    ecrit = contenu.get("prefixe")
    return ecrit if isinstance(ecrit, str) and re.fullmatch(r"[a-z][a-z0-9-]{0,30}", ecrit) else "atboard"


# Ce qu'une installation laisse sous son préfixe, retirée ou pas : ses versions, l'état de ses tâches et celui de son point quotidien.
A_LUI = ("/usr/local/lib/{}-dev", "/var/lib/{}-taches", "/var/lib/{}-discord")


def _installation(contenu):
    """Où l'installation que décrivent ces réglages range ses versions."""
    ecrit = table(contenu, "chemins").get("installation")
    return ecrit if isinstance(ecrit, str) else A_LUI[0].format(prefixe_de(contenu))


def _trouver():
    """(chemin, contenu) du fichier de réglages de cette installation ; (None, {}) : les valeurs par défaut."""
    explicite = os.environ.get("ATBOARD_CONFIG")
    if explicite is not None:
        return (explicite, _lire(explicite)) if explicite else (None, {})
    lus = [(chemin, _lire(chemin)) for chemin in sorted(glob.glob(f"{DOSSIER_CONFIG}/*.toml"))]
    if len(lus) <= 1:
        return lus[0] if lus else (None, {})
    # Une version installée est à UNE installation : sa commande marche de n'importe où, et jamais pour une autre, même lancée
    # depuis le dépôt d'à côté.
    for chemin, contenu in lus:
        if OUTIL.startswith(os.path.realpath(_installation(contenu)) + "/"):
            return chemin, contenu
    try:
        ici = os.getcwd()
    except OSError:
        ici = ""
    for chemin, contenu in lus:
        projet = table(contenu, "projet")
        depot = projet.get("depot") if isinstance(projet.get("depot"), str) else ""
        worktrees = projet.get("worktrees") if isinstance(projet.get("worktrees"), str) else ""
        racines = [r.rstrip("/") for r in (depot, worktrees or (depot.rstrip("/") + "-worktrees" if depot else "")) if r]
        if any(ici == r or ici.startswith(r + "/") for r in racines):
            return chemin, contenu
    # Plusieurs installations, et rien ne dit laquelle : mieux vaut s'arrêter que d'agir avec les réglages d'une autre.
    raise SystemExit(f"atboard : plusieurs installations ({', '.join(os.path.basename(c) for c, _ in lus)}) et ce dossier n'est à aucune : "
                     f"lance la commande depuis le dépôt du projet, ou dis laquelle (ATBOARD_CONFIG={DOSSIER_CONFIG}/<nom>.toml).")


CONFIG, _C = _trouver()


def _a_cote(config, nom):
    """Un fichier qui se garde à côté de ces réglages, là où ils sont : essayés ailleurs que dans /etc/atboard, ils ne changent pas le mot de
    passe de la page en service qui a le même préfixe, ne ferment pas ses sessions et ne parlent pas avec son jeton."""
    return f"{os.path.dirname(os.path.abspath(config)) if config else DOSSIER_CONFIG}/{nom}"


def _section(nom):
    return table(_C, nom)


def _lu(section, cle, defaut, source=None):
    """La valeur de ce réglage si elle a le type de son défaut, sinon le défaut. `source` : d'autres réglages que les nôtres."""
    trouve = table(_C if source is None else source, section).get(cle, defaut)
    return trouve if isinstance(trouve, type(defaut)) and not isinstance(trouve, bool) or isinstance(trouve, bool) and isinstance(defaut, bool) else defaut


# Ce qu'une installation lit des réglages d'une autre : pour la montrer dans sa page (socle/voisins.py), et pour quitter celle où elle
# se montrait (installation/installer.py). Cela, et rien de plus.


def nom_de(contenu):
    return _lu("projet", "nom", "", contenu).strip() or prefixe_de(contenu)


def domaine_de(contenu):
    """Le domaine tel que l'adresse le prend. Rien ne dit ici qu'il est bien écrit."""
    return _lu("projet", "domaine", "", contenu).strip().lower().strip(".")


def chez_de(contenu):
    """Les réglages de l'installation dans la page de laquelle celle-ci se montre ; vide : elle a sa page."""
    ecrit = _lu("page", "chez", "", contenu)
    return os.path.abspath(ecrit) if ecrit else ""


def est_ecrit(section, cle, genre):
    """Notre fichier de réglages dit-il celui-là lui-même, et du bon genre ? Sinon, `_lu` en a pris le défaut."""
    return type(_section(section).get(cle)) is genre


def comptes_poses(contenu):
    """Ce que la page de cette installation règle des comptes."""
    return _lu("chemins", "etat", A_LUI[1].format(prefixe_de(contenu)), contenu) + "/comptes.json"


# ── L'installation, le projet et ses worktrees ─────────────────────────────────────────────────

PREFIXE = prefixe_de(_C)
PROJET = _lu("projet", "nom", "Projet")  # le nom que la page affiche : « DEV.<nom> »
MAIN = _lu("projet", "depot", "/srv/projet").rstrip("/")
WT_ROOT = _lu("projet", "worktrees", MAIN + "-worktrees").rstrip("/")
# Emplacement par défaut de Claude Code, si une session crée son worktree sans passer par le crochet.
WT_FALLBACK = MAIN + "/.claude/worktrees"
# Une discussion n'a ni branche ni worktree (taches/discussions.py) : juste un dossier vide, à elle, qui range sa conversation à part. Dans le
# dépôt principal : Claude Code y a déjà sa confiance, et git ne voit pas un dossier vide.
DISCUSSIONS = MAIN + "/.claude/discussions"
WT_RACINES = (WT_ROOT, WT_FALLBACK, DISCUSSIONS)  # là où travaille un agent lancé par l'outil : un dossier par conversation
WT_PREFIXES = tuple(racine + "/" for racine in WT_RACINES)
DEPOT_GITHUB = _lu("projet", "github", "")  # « compte/depot » : install.sh le lit dans l'adresse d'`origin` s'il manque
BRANCHE = _lu("projet", "branche", "main") or "main"  # la branche principale du dépôt : les tâches en partent, et y reviennent
_branche = table(_C, "projet").get("branche", "")  # telle qu'elle est écrite. Mal écrite, elle ne devient surtout pas « main » : les tâches
if _branche != "" and not branche_valide(_branche):  # partiraient de l'autre branche du dépôt, et y livreraient
    raise SystemExit(f"atboard : `[projet] branche` ({CONFIG}) : l'outil ne sait pas suivre une branche nommée {_branche!r}. "
                     "Des lettres, des chiffres, « _ », « - », « . » et « / » ; rien ne se fait sur une autre à sa place.")  # fmt: skip
ORIGINE = "origin/" + BRANCHE  # la même, telle que GitHub l'a
# Où le dépôt écrit ses règles pour un agent : ce qu'on lui dit de lire d'abord, s'il ne les lit pas de lui-même.
REGLES = tuple(x for x in _lu("projet", "regles", ["AGENTS.md", "CLAUDE.md", "GEMINI.md"]) if isinstance(x, str) and x.strip())
# Le dossier personnel du compte qui fait tourner l'outil : c'est là que Claude Code et Codex rangent leurs journaux.
DOMICILE = _lu("machine", "domicile", os.path.expanduser("~")).rstrip("/") or "/root"
try:
    with open(OUTIL + "/VERSION", encoding="utf-8") as _f:
        VERSION = _f.read().strip()
except OSError:
    VERSION = ""
# La version installée (install.sh) ; sinon on est dans un dépôt, et la commande est celle de ce dossier.
INSTALLATION = _lu("chemins", "installation", A_LUI[0].format(PREFIXE))
LIBEXEC = _lu("chemins", "libexec", f"/usr/local/libexec/{PREFIXE}")  # les lanceurs, là où les unités les cherchent
INSTALLE = OUTIL.startswith(INSTALLATION + "/")
COMMANDE = OUTIL + "/bin/atboard"
# Ce qui, dans le dépôt du PROJET, décrit l'installation de l'outil pour lui (réglages, modules, nginx) : une fusion qui y
# touche se met en service au geste du propriétaire (outil/). Vide : la page ne suit pas l'installation.
OUTIL_INSTALLE = re.compile(_lu("outil", "chemins", "")) if _lu("outil", "chemins", "") else None
OUTIL_DEPOT = _lu("outil", "depot", "")  # « compte/depot » de l'outil lui-même, où chercher une version plus récente ; vide : celui d'où il a été installé
OUTIL_INSTALLER = _lu("outil", "installer", "")  # le programme du dépôt du projet qui installe : « outil/install.sh »
OUTIL_FICHIER_VERSION = _lu("outil", "fichier_version", "")  # le fichier de ce dépôt qui fixe la version à poser (outil/fixee.py) ; vide : la page n'y touche pas
OUTIL_AUTOMATIQUE = _lu("outil", "automatique", False)  # se mettre seul à chaque version publiée (versions/automatique.py)

SHA_RE = re.compile(r"^[0-9a-f]{7,40}$")
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,60}$")  # le nom d'une tâche

# Les modules du projet, chargés au démarrage (socle/modules.py) : des dossiers à ajouter au chemin de Python, des noms à importer.
MODULES_CHEMINS = tuple(_lu("modules", "chemins", []))
MODULES_NOMS = tuple(_lu("modules", "noms", []))

# ── Ce qu'une tâche dépense (seuils/) ──────────────────────────────────────────────────────────

# En dollars d'équivalent API ; 0 : éteint. La page les ajuste : ils se lisent par `ajustes.valeur`, qui part de ceux-ci.
SEUIL_ALERTE = _lu("seuils", "alerte", 50)  # le propriétaire est prévenu, l'agent continue
SEUIL_ARRET = _lu("seuils", "arret", 0)  # l'agent s'arrête et attend sa décision

# ── Ce que l'outil écrit ───────────────────────────────────────────────────────────────────────

STATE = _lu("chemins", "etat", A_LUI[1].format(PREFIXE))
# Les modules du projet écrivent aussi dans STATE, sous les noms qu'ils veulent : un fichier de plus de l'outil va ici, où rien ne peut déjà porter son
# nom (tests/test_etat_a_part.py).
A_PART = "atboard-etat"
REGISTRE = STATE + "/taches"  # une fiche JSON par tâche
LIVRAISONS = os.environ.get("ATBOARD_LIVRAISONS", f"{STATE}/{A_PART}/livraisons.json")  # le registre des livraisons (livraison/registre.py) ; vide : aucun (les tests)
AJUSTES = os.environ.get("ATBOARD_AJUSTES", STATE + "/ajustes.json")  # ce que la page a réglé de cette installation (socle/ajustes.py) ; vide : rien (les tests)
TESTS = os.environ.get("ATBOARD_TESTS", f"{STATE}/{A_PART}/tests.json")  # où passent les tests, choisi dans la page (ci/lieux.py) ; vide : rien (les tests)
SEUILS = STATE + "/seuils.json"  # par tâche : l'alerte déjà donnée, l'arrêt en cours, ce que le propriétaire a accordé (seuils/etat.py)
QUOTAS = os.environ.get("ATBOARD_QUOTAS", f"{STATE}/{A_PART}/quotas.json")  # ce qu'il reste à chaque compte, au dernier relevé (moteurs/quotas.py) ; vide : rien (les tests)
RELECTURE = STATE + "/relecture"  # <n° de PR>.json, .etat.json, .corriges.json
DEMANDES = RELECTURE + "/demandes"
PAUSES = RELECTURE + "/pauses.json"
SUIVI = STATE + "/suivi.json"  # où en était chaque PR au dernier tour du suivi (pr/suivi.py)
A_DECIDER = STATE + "/a_decider.json"  # ce qui attend le propriétaire, sans un mot de ce qui se dit (pr/decider.py) : traitements.json le sert
CAPTURES = STATE + "/captures"
JOINTES = STATE + "/jointes"  # les fichiers joints aux messages, un dossier par tâche
BROUILLONS = STATE + "/brouillons"  # ceux d'une tâche pas encore lancée ; à part : le ménage efface de JOINTES ce qui n'est pas une tâche
DEPARTS = STATE + "/departs"  # une tâche, de sa demande à son premier message
CONTEXTES = os.environ.get("ATBOARD_CONTEXTES", f"{STATE}/{A_PART}/contextes")  # par tâche, gardés après son worktree : sa fiche de contexte, la copie de ses échanges ; vide : rien (les tests)
# Les traitements finis, une ligne chacun : écrits par ceux qui prennent le verrou des tâches lourdes (avec leur résultat
# s'ils le disent), par le service de la machine pour les autres.
TRAITEMENTS = os.environ.get("ATBOARD_TRAITEMENTS_JOURNAL", STATE + "/traitements.jsonl")
CHARGE = os.path.dirname(TRAITEMENTS) + "/charge.json"  # celle de la machine sur 24 heures (machine/courbe.py) ; une page à l'essai a la sienne
STATE_DISCORD = _lu("chemins", "etat_discord", A_LUI[2].format(PREFIXE))
JOURNAL_DISCORD = STATE_DISCORD + "/journal.jsonl"  # ce que consomment les automatismes
JETONS = STATE + "/jetons"  # ce que consomment les comptes et les tâches : le relevé (journaux.json), ce qu'on en lit (resume.json)
# Où une relecture pose son worktree, « <préfixe>-relecture-<n° de PR>-… », le temps de lire la PR.
RELECTURE_TMP = _lu("chemins", "relectures", "/var/tmp").rstrip("/")
# Les conteneurs de Docker (son réglage `data-root`), lus pour dire ce qui tourne sur la machine.
DOCKER = _lu("chemins", "docker", "/var/lib/docker").rstrip("/") + "/containers"

# ── Les comptes et leurs sessions ──────────────────────────────────────────────────────────────

# Chacun se connecte LUI-MÊME à son programme (Claude Code, Codex, Vibe, Antigravity…) : l'outil ne lit ni ne garde aucun identifiant.
# Un compte = un dossier de ce programme (socle/connecteurs.py) ; ce qui se demande d'un compte, quel qu'il soit : socle/comptes.py.
CONNECTEURS_REFUSES = connecteurs.declarer(_section("connecteurs"))  # {nom: pourquoi} des connecteurs déclarés qui ne peuvent pas servir (install.sh le dit)
CLAUDE_NATIF = f"{DOMICILE}/.claude"  # le dossier que Claude Code prend sans qu'on lui dise rien
# Le programme de chaque connecteur ; vide : cherché (connecteurs.chercher). Celui d'un connecteur déclaré est dans sa table.
PROGRAMMES = {connecteurs.CLAUDE: _lu("outils", "claude", ""), connecteurs.CHATGPT: _lu("outils", "codex", ""), connecteurs.MISTRAL: _lu("outils", "vibe", ""), connecteurs.GEMINI: _lu("outils", "agy", "")}
CLAUDE = PROGRAMMES[connecteurs.CLAUDE] or connecteurs.chercher(connecteurs.CLAUDE, "", DOMICILE) or f"{DOMICILE}/.local/bin/claude"
CODEX_ACTIF = _lu("codex", "actif", True)  # le compte ChatGPT que `~/.codex` tient déjà, là où Codex est installé
EFFORTS = connecteurs.EFFORTS
AGENTS = STATE + "/agents"  # les conversations des agents autres que Claude, un dossier par compte (atboard/moteurs/)


def _signe(vu):
    """Ce qui change quand le fichier change : deux écritures de suite peuvent porter la même date."""
    return vu.st_mtime_ns, vu.st_ino, vu.st_size


def _lire_poses():
    """(signe, contenu) de ce que la page a réglé des comptes ; (0, {}) si elle n'a rien réglé."""
    try:
        with open(COMPTES_POSES, encoding="utf-8") as f:
            contenu = json.load(f)
            return _signe(os.fstat(f.fileno())), contenu if isinstance(contenu, dict) else {}
    except (OSError, ValueError):
        return 0, {}


def _codex_ici():
    """Le compte de `[codex]` n'existe que là où Codex est installé : une installation qui ne s'en sert pas n'en voit rien."""
    return CODEX_ACTIF and connecteurs.chercher(connecteurs.CHATGPT, PROGRAMMES[connecteurs.CHATGPT], DOMICILE) is not None


def _trouve():
    """Un fichier sans aucune table `[comptes.<nom>]` : un compte, chez le premier programme d'agent que cette machine a (ChatGPT a
    déjà celui de `[codex]`). Sans aucun programme, aucun compte."""
    voulus = (c for c in connecteurs.CONNECTEURS if not (c == connecteurs.CHATGPT and CODEX_ACTIF))
    trouve = next((c for c in voulus if connecteurs.chercher(c, PROGRAMMES.get(c, ""), DOMICILE)), None)
    return {"principal": {"connecteur": trouve}} if trouve else {}


def poser_comptes(poses):
    """Les comptes de l'installation, tels que ses réglages et la page les disent. Chaque tableau se remplace d'un geste : un fil qui
    lisait l'ancien le finit."""
    global _CODEX_VU, COMPTES, PROFILS, COMPTE_CLAUDE, COMPTE_DEFAUT, CLAUDE_STATE, RC_CAPACITY, AUTRES, MODELES, NOMS_COMPTES, SIGLES, ABONNEMENTS, DEFAUTS_COMPTES, RELECTEURS
    codex = {"abonnement": _lu("codex", "abonnement", "ChatGPT"), "modeles": _lu("codex", "modeles", []), "autonomie": _lu("codex", "autonomie", "prudente")}
    _CODEX_VU = _codex_ici()
    COMPTES = connecteurs.lire(_section("comptes") or _trouve(), codex if _CODEX_VU else None, poses, DOMICILE)
    claude = {nom: c for nom, c in COMPTES.items() if c.connecteur == connecteurs.CLAUDE}
    PROFILS = {nom: c.dossier for nom, c in claude.items()}  # les comptes Claude, et leur dossier ; peut-être aucun
    COMPTE_CLAUDE = next(iter(PROFILS), "")  # le premier : à qui est un `~/.claude` que rien ne nomme ; « » sans compte Claude
    COMPTE_DEFAUT = next(iter(COMPTES), "")  # à qui va une tâche, sans choix : le premier écrit ; « » : aucun compte encore
    # Ce que Claude Code note de lui-même pour un compte (quota, réglages) : à côté du dossier natif, dans les autres.
    CLAUDE_STATE = {nom: f"{DOMICILE}/.claude.json" if dossier == CLAUDE_NATIF else f"{dossier}/.claude.json" for nom, dossier in PROFILS.items()}
    # Sessions ouvertes depuis l'app Claude (bin/atboard-rc) ; 0 : aucune, ce compte n'a pas de serveur ici.
    RC_CAPACITY = {nom: c.capacite for nom, c in claude.items()}
    AUTRES = {nom: c.connecteur for nom, c in COMPTES.items() if nom not in claude}  # les comptes des autres connecteurs
    MODELES = {nom: c.modeles for nom, c in COMPTES.items()}  # ce que chacun ACCEPTE ; vide : ce que dit son programme
    NOMS_COMPTES = {nom: c.nom for nom, c in COMPTES.items()}  # le nom qui s'affiche
    SIGLES = {nom: c.sigle for nom, c in COMPTES.items()}  # le même, en trois caractères
    ABONNEMENTS = {"codex": _lu("codex", "abonnement", "ChatGPT"), **{nom: c.abonnement for nom, c in COMPTES.items()}}
    DEFAUTS_COMPTES = {nom: c.defaut for nom, c in COMPTES.items()}  # sans choix, ce que le compte ferait : {modele, effort}
    # Qui peut relire une PR, dans l'ordre où l'outil les prend sans choix : celui de `[relecture] relecteur` ; puis ceux d'un autre
    # connecteur que le compte par défaut, car un autre modèle voit ce que l'auteur n'a pas vu (celui de `[codex]` d'abord) ; puis le reste.
    auteur, voulu = COMPTES[COMPTE_DEFAUT].connecteur if COMPTE_DEFAUT else "", _lu("relecture", "relecteur", "")
    ordre = sorted(COMPTES, key=lambda nom: (nom != voulu, COMPTES[nom].connecteur == auteur, nom != connecteurs.CODEX))
    RELECTEURS = {nom: "Codex" if nom == connecteurs.CODEX else f"{connecteurs.CONNECTEURS[COMPTES[nom].connecteur].nom} ({COMPTES[nom].nom})"
                  for nom in ordre if connecteurs.peut_relire(COMPTES[nom].connecteur)}  # fmt: skip


def rafraichir():
    """Relit ce que la page a réglé des comptes, s'il a changé, et voit Codex arriver ou partir : un service qui dure n'a pas à
    redémarrer pour un compte de plus."""
    global _POSES
    try:
        signe = _signe(os.stat(COMPTES_POSES)) if COMPTES_POSES else 0
    except OSError:
        signe = 0
    if signe != _POSES or _codex_ici() != _CODEX_VU:
        _POSES, poses = _lire_poses()
        poser_comptes(poses)


CODEX = PROGRAMMES[connecteurs.CHATGPT]
SESSIONS_CODEX = _lu("codex", "sessions", f"{DOMICILE}/.codex/sessions")
SOCK_DIR = _lu("chemins", "sessions", f"/run/{PREFIXE}-taches")
SOCK = SOCK_DIR + "/tmux.sock"  # le tmux caché des sessions lancées par `atboard`
ATTENTES = SOCK_DIR + "/attentes"  # ce que Claude Code attend du propriétaire : une fiche et une socket par demande ouverte
RC_DIR = _lu("chemins", "rc", f"/run/{PREFIXE}-rc")  # les serveurs Remote Control, un tmux par compte (bin/atboard-rc)
RC_UNITE = f"{PREFIXE}-rc@{{}}.service"  # .format(compte)
# Les comptes dont le propriétaire a éteint ce serveur dans la page : un fichier vide au nom de chacun, que l'unité regarde avant de démarrer.
# Dans l'état de CETTE installation : deux projets d'une même page ne commandent pas les serveurs l'un de l'autre.
RC_ETEINTS = STATE + "/serveurs-eteints"

# ── Les heures, et ce qu'on dit aux agents ─────────────────────────────────────────────────────

# L'heure de ce qui passe une fois par jour (« HH:MM », au fuseau de `[machine] fuseau`), que l'installation écrit dans ses minuteurs.
HORAIRES = {"menage": _lu("horaires", "menage", "04:30"), "relecture": _lu("horaires", "relecture", "01:30"),
            "brief": _lu("horaires", "brief", "07:00"), "bilan": _lu("horaires", "bilan", "18:00")}  # fmt: skip
# Les jours de silence après lesquels la nuit retire une tâche qui n'a rien à livrer (taches/menage.py) ; 0 : jamais.
MENAGE_JOURS = max(0, _lu("taches", "menage", 2))
# Jusqu'où va une tâche et ce qu'elle essaie, dit à l'agent avec les mots du propriétaire ; vide : ceux de l'outil (taches/lancement.py).
CONSIGNES = " ".join(_lu("taches", "consignes", "").split())

# ── Les PR ─────────────────────────────────────────────────────────────────────────────────────

# Le contrôle qui tourne sur toute PR prête : sans lui, rien n'a été vérifié. Vide : la CI est verte dès que tous ses contrôles le sont.
CI_REQUISE = _lu("pr", "ci_requise", "")
# Comment la page fusionne : « squash », un commit par PR ; « merge », un commit de fusion, et ceux de la branche gardés. Pas « rebase » :
# plus rien, sur la branche principale, n'y dirait de quelle PR vient un commit, et l'historique comme la livraison en vivent.
FUSION = _lu("pr", "fusion", "squash") if _lu("pr", "fusion", "squash") in ("squash", "merge") else "squash"
# Les contrôles attendus, dans l'ordre où la CI les passe : absent, l'un d'eux n'a pas encore tourné.
CI_CONTROLES = tuple(_lu("pr", "ci_controles", [CI_REQUISE] if CI_REQUISE else []))
# Vrai : du code ne va sur main que par une PR. La page ne propose plus « Poser sur main », le service le refuse, et la consigne d'une
# tâche ne parle plus d'un commit sans PR.
TOUJOURS_PR = _lu("pr", "toujours", False)
# L'agent laisse sa PR en brouillon, le propriétaire l'essaie et la valide, et c'est cela qui la passe en prête : la CI ne vérifie qu'une
# version déjà essayée (pr/validation.py). Faux : l'agent la passe en prête lui-même, dès qu'il a fini.
VALIDATION = _lu("pr", "validation", True)
RISQUES = ("faible", "moyen", "eleve")
# Le niveau de risque d'une PR, posé par la CI du projet en étiquette « risque:<niveau> ». Faux : le projet n'en pose pas,
# et toute PR vaut `RISQUE_DEFAUT`.
RISQUE_ETIQUETE = _lu("pr", "risque_etiquete", False)
RISQUE_DEFAUT = _lu("pr", "risque_defaut", "moyen") if _lu("pr", "risque_defaut", "moyen") in RISQUES else "moyen"
# Ce qui se VOIT dans l'aperçu : les fichiers du site (expressions régulières sur le chemin), sauf ceux sans rendu.
SITE = re.compile(_lu("pr", "site", "")) if _lu("pr", "site", "") else None
SANS_RENDU = re.compile(_lu("pr", "sans_rendu", r"(\.md$|\.(test|spec)\.[cm]?[jt]sx?$|/__tests__/)"))
# Les dossiers de tête que l'aperçu ne lance pas, et leur nom : {"api": "API"}.
# Ce que l'outil PUBLIE sur GitHub (le commentaire d'une relecture) passe d'abord par cette commande, sur son entrée : un autre code
# que 0, ou pas de commande du tout, et rien n'est publié. Vide : aucun contrôle.
CONTROLE = tuple(x for x in _lu("pr", "controle", []) if isinstance(x, str))
HORS_APERCU = {str(k): str(v) for k, v in _lu("pr", "hors_apercu", {}).items()}

# ── Où passent les tests d'une PR (ci/) ────────────────────────────────────────────────────────

TESTS_LIEU = _lu("tests", "lieu", "github")  # « github » ou « ici », cette machine ; la page passe devant (ci/lieux.py)
# Ailleurs que chez GitHub : la commande qui les lance (un module du projet peut la donner aussi), sans shell, après `[worktree] preparer`.
TESTS_COMMANDE = tuple(x for x in _lu("tests", "commande", []) if isinstance(x, str))
TESTS_MEMOIRE = _lu("tests", "memoire", "2G")  # leur enveloppe, et leur durée au plus, en minutes (la page l'ajuste)
TESTS_DELAI = _lu("tests", "delai", 30)
TESTS_RESEAU = _lu("tests", "reseau", True)  # faux : ni Internet, ni les services de la machine
# Les minutes de CI du compte GitHub (ci/minutes.py) : prévenir à ce pourcentage du mois (0 : jamais), et le forfait si GitHub ne dit pas la formule.
MINUTES_ALERTE = _lu("minutes", "alerte", 80)
MINUTES_INCLUSES = _lu("minutes", "incluses", 2000)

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
APERCU_DUREES = STATE + "/apercus-durees.json"  # ce qu'ont mis les dernières préparations (apercu/durees.py)
# Un fichier vide au nom de l'adresse servie : nginx ne relaie un aperçu que s'il existe.
APERCU_ACTIF = _lu("chemins", "apercu_actif", f"/run/{PREFIXE}-apercu-actif")
# Combien d'aperçus s'ouvrent à la fois, quand le module du projet en sert plusieurs (apercu/ouverts.py).
APERCU_MAX = _lu("apercu", "max", 3)
# L'aperçu d'une PR que l'agent a finie se prépare sans qu'on le demande, machine calme (taches/apercus_seuls.py).
APERCU_SEUL = _lu("apercu", "seul", True)
# Ce qu'un agent peut en demander de neufs (apercu/bornes.py) : les minutes entre deux d'une même tâche, et combien en 24 heures ; 0 : pas de borne.
APERCU_AGENT_DELAI = _lu("apercu", "agent_delai", 10)
APERCU_AGENT_PAR_JOUR = _lu("apercu", "agent_par_jour", 10)
# Chaque préparation sert à SON adresse locale, 127.a.b.c, que retient le cookie du navigateur (`apercu.a.b.c`,
# nginx) : un aperçu remplacé devient « éteint », jamais un autre commit sous le même choix.
ADRESSE_RE = re.compile(r"^\d{1,3}\.\d{1,3}\.\d{1,3}$")

# ── La page ────────────────────────────────────────────────────────────────────────────────────

# Une page peut montrer plusieurs projets, chacun avec SON installation : `[page] chez` nomme les réglages de celle qui a la
# page. Son service relaie alors vers le nôtre (socle/voisins.py), et tout ce qui dit où est la page et qui l'ouvre (le domaine,
# l'accès, le cookie, le mot de passe et ses sessions) est le SIEN : une seule porte, les mêmes gardes des deux côtés.
CHEZ = chez_de(_C)
_PORTE = _lire(CHEZ) if CHEZ else _C
if CHEZ and (table(_PORTE, "page").get("chez") or CHEZ == os.path.abspath(CONFIG)):
    raise SystemExit(f"atboard : `[page] chez` ({CHEZ}) doit nommer l'installation qui a la page, pas une autre qui y est montrée.")
PREFIXE_PORTE = prefixe_de(_PORTE)
# Ce que la page règle des comptes, pour tous les projets qu'elle montre : un seul fichier, dans l'état de l'installation qui l'a.
# Des noms et des dossiers, jamais un identifiant. Vide : aucun (les tests).
COMPTES_POSES = os.environ.get("ATBOARD_COMPTES", comptes_poses(_PORTE))
_POSES, _poses = _lire_poses()
poser_comptes(_poses)
# Sans rien de dit, la page d'un projet est au sous-domaine `dev.` de son domaine. Sans domaine non plus (un essai), elle n'a que `localhost`.
DOMAINE = domaine_de(_PORTE)
HOTE = _lu("page", "hote", "", _PORTE).strip().lower().strip(".") or ("dev." + DOMAINE if DOMAINE else "localhost")
ORIGINE_PAGE = "https://" + HOTE
ADRESSE_PAGE = ORIGINE_PAGE + (f"/__versions/?projet={PREFIXE}" if CHEZ else "")  # ce qu'on dit : elle s'ouvre sur CE projet
# Deux origines (installation/nginx.conf) : la page, et l'app du projet qu'elle ouvre (main ou un aperçu). Réglables pour un essai (essai.sh).
ORIGIN = os.environ.get("ATBOARD_PAGE_ORIGINE", ORIGINE_PAGE)
# L'app du projet, si elle se sert : l'adresse locale où son serveur de développement sert `main` (« http://127.0.0.1:5173 »).
# Vide : le projet n'a rien à ouvrir dans un navigateur, la page n'en propose rien.
APP_MAIN = _lu("apercu", "main", "")
APP_PORT = _lu("apercu", "port", 8443)
# Où écoute le serveur de l'aperçu d'un commit, à son adresse 127.a.b.c (apercu/etat.py) ; 0 : le même port que `main`.
APERCU_PORT = _lu("apercu", "port_local", 0)
APP_ORIGIN = f"{ORIGINE_PAGE}:{APP_PORT}"  # envoyée à la page avec ses réglages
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
PAGE_ENV = f"/etc/{PREFIXE_PORTE}-versions.env"  # lu par l'unité de la page : ATBOARD_PROPRIETAIRE_ID, hors d'un fichier lu de tous
TEMOIN_VUE = f"__Host-{PREFIXE}_vue"  # le choix de ce navigateur : main, ou l'aperçu d'un commit (versions/apercus.py, nginx)
TLS_CERTIFICAT = _lu("page", "certificat", "")  # pour nginx (install.sh) : le certificat et la clé de l'hôte de la page
TLS_CLE = _lu("page", "cle", "")

# ── Qui ouvre la page (versions/acces.py) ──────────────────────────────────────────────────────

# « proprietaire » : UN mot de passe, celui de l'installation (`atboard acces`), et celui qui l'a est le propriétaire.
# « delegue » : la session du navigateur est celle du projet, que SON serveur vérifie ; le propriétaire y a un identifiant.
ACCES_MODE = _lu("acces", "mode", "proprietaire", _PORTE) if _lu("acces", "mode", "proprietaire", _PORTE) in ("proprietaire", "delegue") else "proprietaire"
ACCES_FICHIER = _lu("acces", "fichier", _a_cote(CHEZ or CONFIG, f"{PREFIXE_PORTE}.acces"), _PORTE)  # l'empreinte du mot de passe, jamais le mot de passe
TEMOIN_SESSION = f"__Host-{PREFIXE_PORTE}_session"  # le cookie de la session ouverte par ce mot de passe
ACCES_JOURS = min(max(_lu("acces", "jours", 30, _PORTE), 1), 400)  # ce que dure cette session ; un navigateur ne garde pas un cookie plus de 400 jours
# Les sessions qu'il a ouvertes : l'empreinte de leur jeton, leur fin. Dans l'état de la page en service. Pour des réglages essayés ailleurs, à
# côté d'eux comme lui, même s'ils nomment cet état : un mot de passe choisi pour un essai ne déconnecte personne.
ACCES_SESSIONS = _a_cote(CHEZ or CONFIG, f"{PREFIXE_PORTE}.sessions.json")
if os.path.dirname(ACCES_SESSIONS) == DOSSIER_CONFIG:
    ACCES_SESSIONS = _lu("chemins", "etat", A_LUI[1].format(PREFIXE_PORTE), _PORTE) + "/sessions.json"
# Mode « delegue » : à qui demander [(hôte, port, chemin)], sous quel nom d'hôte, quel cookie porte la session, quel rôle ouvre la page.
ACCES_ROUTES = tuple((str(r[0]), int(r[1]), str(r[2])) for r in _lu("acces", "routes", [], _PORTE) if isinstance(r, list) and len(r) == 3)
ACCES_HOTE = _lu("acces", "hote", HOTE, _PORTE)
ACCES_TEMOIN = _lu("acces", "temoin", "session", _PORTE)
ACCES_ROLE = _lu("acces", "role", "", _PORTE)
ACCES_CONNEXION = _lu("acces", "connexion", "", _PORTE)  # mode « delegue » : l'adresse où l'on se connecte au projet (un lien dans la page)
# L'identifiant du propriétaire : en mode « proprietaire », il n'y en a qu'un ; en mode « delegue », celui que rend le serveur du projet.
PROPRIETAIRE = "proprietaire" if ACCES_MODE == "proprietaire" else (os.environ.get("ATBOARD_PROPRIETAIRE_ID", "").strip() or _lu("acces", "proprietaire", "", _PORTE))

# ── Discord (facultatif) ───────────────────────────────────────────────────────────────────────

# {"serveur": id, "salons": {"taches": id, …}} : sans salon, rien n'est publié et rien n'échoue.
DISCORD = {"serveur": _lu("discord", "serveur", ""), "salons": {str(k): str(v) for k, v in _lu("discord", "salons", {}).items()},
           "proprietaire": _lu("discord", "proprietaire", "")}  # fmt: skip
# Ce que fait chaque genre de message (discord/niveaux.py) : « maintenant » le téléphone sonne, « point » une ligne dans le prochain
# point, « jamais » rien. Un niveau inconnu garde celui d'origine.
NIVEAUX = ("maintenant", "point", "jamais")
_NIVEAUX = {"decision": "maintenant", "question": "maintenant", "fusion": "point", "relecture": "point", "livraison": "point", "echec": "maintenant", "tache": "jamais", "pr": "jamais", "ci": "jamais"}
DISCORD["niveaux"] = {genre: dit if (dit := _lu("discord", "niveaux", _NIVEAUX).get(genre)) in NIVEAUX else defaut for genre, defaut in _NIVEAUX.items()}
DISCORD_ENV = _lu("discord", "env", _a_cote(CONFIG, f"{PREFIXE}.discord.env"))  # DISCORD_BOT_TOKEN=…, lisible du seul compte de l'outil
DISCORD_COMPTE = _lu("discord", "compte", "")  # celui qui rédige le point quotidien ; vide : le compte par défaut

# ── La relecture ───────────────────────────────────────────────────────────────────────────────

# Ce que le projet ajoute aux consignes du relecteur (ses règles, son modèle de menace) : un fichier texte de son dépôt.
RELECTURE_CONSIGNES = _lu("relecture", "consignes", "")
RELECTURE_DELAI = max(60, _lu("relecture", "delai", 1800))  # s : au-delà, un relecteur est arrêté, et la relecture ratée
RELECTURE_FIN = RELECTURE_DELAI + 600  # au-delà, « en cours » ne se croit plus : son relecteur est mort sans le dire
RELECTURE_NUIT_DELAI = max(3000, RELECTURE_DELAI)  # celle de la nuit lit souvent plusieurs commits, et personne ne l'attend

# ── Le Lab (facultatif : atboard/lab/) ─────────────────────────────────────────────────────────

# L'option de l'essai change le défaut de sa page seule. Un choix dans le fichier ou la page installée garde la priorité.
LAB = _lu("lab", "actif", ESSAI and os.environ.get("ATBOARD_ESSAI_LAB") == "1")
LAB_DUREE, LAB_PASSAGES = _lu("lab", "duree", 15), _lu("lab", "passages", 3)  # les secondes d'un passage, et combien
LAB_GARDER = _lu("lab", "garder", 200)  # les relevés gardés, en plus des références
LAB_CIBLES = _lu("lab", "cibles", {})  # ce qui se mesure sur la machine (lab/cibles.py)
LAB_BUDGETS = _lu("lab", "budgets", {})
LAB_SUITE = _lu("lab", "suite", [])  # les scénarios de `atboard lab suite` ; vide : la composition de l'outil (lab/suite.py)
LAB_ACCORD = _lu("lab", "accord", 60)  # minutes : combien de temps dure « cet appareil est prêt à mesurer »

# ── Jumeler une machine (facultatif : atboard/jumelage/) ───────────────────────────────────────

JUMELAGE_ADRESSES = _lu("jumelage", "adresses", [])  # celles qu'un agent ouvre sur une machine jumelée, en plus de l'app
JUMELAGE_ACTIF = _lu("jumelage", "actif", False)  # faux : aucune adresse n'en est servie, et aucune machine ne joint le service
# Les machines jumelées servent à tous les projets d'une page : un seul fichier, dans l'état de l'installation qui l'a. Vide : aucune (les tests).
JUMELAGE = os.environ.get("ATBOARD_JUMELAGE", _lu("chemins", "etat", A_LUI[1].format(PREFIXE_PORTE), _PORTE) + f"/{A_PART}/jumelage.json")

# ── La machine ─────────────────────────────────────────────────────────────────────────────────

MACHINE_NOM = _lu("machine", "nom", "Machine")  # le nom du carré de la machine, dans la bande de la page (court : « VPS »)
VEILLE = _lu("machine", "veille", 12)  # heures sans rien dire avant qu'une session se ferme pour rendre sa mémoire ; 0 : jamais
FUSEAU = _lu("machine", "fuseau", "")  # le fuseau des minuteurs à heure fixe (« Europe/Paris ») ; vide : l'heure de la machine
# Les scripts du projet qui passent par le verrou des traitements lourds (machine/lourdes.py), par leur nom, et le libellé à
# montrer tant qu'ils ATTENDENT leur tour : { "mes-tests.sh" = "tests : app" }. Le verrou pris, leur annonce compte seule.
SCRIPTS_LOURDS = {str(k): str(v) for k, v in _lu("machine", "scripts", {}).items()}
# Ce que la page reconnaît comme un traitement lourd, en plus de ce que l'outil connaît (machine/processus.py) : { "mon-build" = "build : site" }.
PROGRAMMES_LOURDS = {str(k): str(v).strip() for k, v in _lu("machine", "programmes", {}).items() if str(v).strip()}
SOCKET_GROUP = _lu("machine", "groupe_socket", "www-data")  # nginx, et lui seul, joint les deux services
SLICE = _lu("machine", "tranche", "agents.slice")
CGROUPS = "/sys/fs/cgroup"


def verrou_de(contenu):
    """La file des traitements lourds de cette installation. Sans rien de dit, la même pour toute la machine, quel que soit le préfixe : deux
    projets qui demandent chacun une seule place n'en ont qu'une à eux deux."""
    return _lu("chemins", "verrou", "/run/lock/atboard-heavy.lock", contenu)


VERROU = os.environ.get("HEAVY_LOCK", verrou_de(_C))
# Une mise à jour de l'outil à la fois sur la machine. Dans /run, à root seul : /run/lock est à tous, et n'importe qui l'y retiendrait.
VERROU_MISE_A_JOUR = "/run/atboard-mise-a-jour.lock"
# Qui le tient : « pid<TAB>heure UTC<TAB>tâche ».
DETENTEUR = os.path.splitext(VERROU)[0] + ".holder"

# ── La charge : ce que la machine porte à la fois ──────────────────────────────────────────────

# Rien ici ne tient à un projet ni à un agent : chacun le règle selon sa machine et ce que ses agents y font.
SESSIONS_MAX = max(0, _lu("charge", "sessions", 0))  # les tâches de ce projet dont la session reste ouverte à la fois (taches/place.py) ; 0 : pas de limite
LOURDS = min(32, max(1, _lu("charge", "lourds", 1)))  # les traitements lourds à la fois, derrière le verrou (machine/lourdes.py)
RESERVE = max(0, _lu("charge", "reserve", 1500))  # Mo à laisser libres pour qu'un traitement lourd passe à côté d'un autre ; 0 : la mémoire ne se regarde pas
MEMOIRE_AGENTS = _lu("charge", "memoire", "").strip()  # le plafond de la tranche des agents, posé par install.sh ; vide : il n'y touche pas
# À partir de quand la page dit la machine chargée, puis saturée (machine/mesure.py) ; des parts du temps en %, et des Mo.
ALERTE_LIBRE = max(0, _lu("charge", "alerte_libre", 0))  # Mo de mémoire libre ; 0 : un huitième de celle de la machine
ALERTE_ATTENTE = max(1, _lu("charge", "alerte_attente", 5))
ALERTE_PROCESSEUR = max(1, _lu("charge", "alerte_processeur", 50))
ALERTE_BLOCAGE = max(1, _lu("charge", "alerte_blocage", 20))
GROS = max(1, _lu("charge", "gros", 400))  # Mo : un programme inconnu d'un agent se montre à partir de là
