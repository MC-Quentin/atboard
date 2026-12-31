"""Les petites aides de tous les sujets : parler, lancer une commande, lire et écrire un état, dater."""

import contextlib
import fcntl
import json
import os
import re
import subprocess
import sys
import unicodedata
from datetime import datetime, timezone

from atboard.socle import reglages

# Lancé d'un crochet git, ou d'une session qui les a posées, l'outil hériterait de ces variables, et chacun de ses `git` regarderait
# LEUR dépôt au lieu du dossier où il le lance. Ici, avant tout git. Les autres GIT_* (l'auteur, ssh, la configuration) restent.
DEPOT_IMPOSE = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE", "GIT_PREFIX")
for _nom in DEPOT_IMPOSE:
    os.environ.pop(_nom, None)

_CITE = re.compile(r"(?<![\w/.@-])atboard(?![\w/.@-])")  # le mot seul : ni un chemin, ni un fichier, ni une unité, ni un paquet


def nommer(texte):
    """Ce texte ÉCRIT ICI (une aide, un usage), l'outil dit par le nom de SA commande sur cette installation (`reglages.NOM` :
    « atboard-<préfixe> » pour une seconde installation de la machine, ou le nom que le projet lui a donné). Jamais sur un
    texte qui cite autre chose que l'outil (un titre de PR, un message d'erreur) : il y changerait un mot qui n'est pas à lui."""
    return texte if reglages.NOM == "atboard" else _CITE.sub(reglages.NOM, texte)


def commande():
    """La commande de l'outil, telle qu'un agent doit l'écrire : à l'essai, celle de ce dossier (la version installée est
    peut-être plus ancienne)."""
    return reglages.NOM if reglages.INSTALLE else reglages.COMMANDE


def enumerer(noms, dernier="et"):
    """« a, b et c »."""
    *premiers, fin = noms or [""]
    return f"{', '.join(premiers)} {dernier} {fin}" if premiers else fin


def dire(message):
    """Au terminal, ou au journal du service."""
    print(message, file=sys.stderr, flush=True)


def die(message, code=2, qui=None):
    dire(f"{qui or reglages.NOM} : {message}")
    sys.exit(code)


def run(cmd, cwd=None, check=True, timeout=120, env=None, quiet=False, brut=False):
    """Ce qu'écrit une commande ; `quiet` : le résultat entier, sans juger ; `brut` : sans retirer les blancs du bord."""
    done = subprocess.run(cmd, cwd=cwd or reglages.MAIN, capture_output=True, text=True, timeout=timeout, env=env, errors="replace")
    if check and done.returncode != 0:
        debut = " ".join(cmd[:4]) + ("…" if len(cmd) > 4 else "")  # jamais le corps d'un message dans une erreur
        raise RuntimeError(f"{debut} → {done.returncode} : {(done.stderr or done.stdout).strip()[-400:]}")
    if quiet:
        return done
    return done.stdout if brut else done.stdout.strip()


def sh(*args, **kwargs):
    return run(list(args), **kwargs)


@contextlib.contextmanager
def sortie_reservee():
    """La sortie de cette commande est lue par un programme (le chemin d'un worktree pour le crochet de création, un `--json`) : en
    attendant de l'écrire, ce qu'un module du projet y enverrait, lui ou une commande qu'il lance, va à la sortie d'erreur."""
    sys.stdout.flush()
    garde = os.dup(1)
    os.dup2(2, 1)
    try:
        with contextlib.redirect_stdout(sys.stderr):
            yield
    finally:
        os.dup2(garde, 1)
        os.close(garde)


# ── Fichiers ───────────────────────────────────────────────────────────────────────────────────


def lire(path, limit=65536):
    """Le texte d'un petit fichier, '' s'il n'est pas lisible (un processus finit pendant qu'on le lit)."""
    try:
        with open(path, "rb") as f:
            return f.read(limit).decode(errors="replace")
    except OSError:
        return ""


def lire_json(path, genre=dict):
    """Un état, objet ou liste (`genre`) ; vide s'il manque, s'il est illisible ou d'un autre genre."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return genre()
    return data if isinstance(data, genre) else genre()


def ecrire_json(path, data, indent=1, mode=0o644):
    ecrire(path, json.dumps(data, ensure_ascii=False, indent=indent), mode)


def ecrire(path, texte, mode=0o644):
    """Remplace un état d'un seul geste : un lecteur voit l'ancien ou le nouveau, jamais une moitié. Lisible de tous, sauf autre `mode`."""
    os.makedirs(os.path.dirname(path), mode=0o755, exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    try:
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode), "w", encoding="utf-8") as f:
            f.write(texte)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(tmp)


@contextlib.contextmanager
def verrou(dossier, nom=".verrou"):
    """Un état qui se relit, se change et se réécrit d'un seul tenant : un seul à la fois dans ce dossier, tous processus compris."""
    with open(f"{dossier}/{nom}", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


# ── Dates et textes ────────────────────────────────────────────────────────────────────────────


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def instant(iso):
    """La date d'un texte ISO (UTC par défaut) ; None si elle est illisible."""
    try:
        when = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except (AttributeError, TypeError, ValueError):
        return None
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


def epoch(iso):
    """Les secondes d'une date ISO ; None si elle est illisible."""
    when = instant(iso)
    return int(when.timestamp()) if when else None


def slug(text, maxlen=48):
    s = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    if len(s) > maxlen:  # jamais un mot coupé en deux
        s = s[: maxlen + 1].rpartition("-")[0] or s[:maxlen]
    return s.strip("-") or "tache"


def court(texte, n=90):
    """Coupé entre deux mots."""
    return texte if not texte or len(texte) <= n else texte[: n - 1].rsplit(" ", 1)[0].rstrip(" ,;:—") + "…"


def sans_prefixe(titre):
    """Le titre d'une PR sans son « feat(route): », comme sur ses cartes (« dev.example.org … » reste tel quel)."""
    titre = re.sub(r"^\w+(\([^)]*\))?!?:\s*", "", titre or "").strip()
    return titre if re.match(r"\S+\.\w", titre) else titre[:1].upper() + titre[1:]
