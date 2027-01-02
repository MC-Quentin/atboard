"""Prendre l'afficheur d'une version publiée : une installation ne le construit pas, et le dépôt n'en porte que l'empreinte.

C'est le service qui le prend, seul, quand il démarre et quand la fenêtre du Lab s'ouvre ; pas l'installateur : un projet peut avoir le sien, et une mise à
jour se fait par le code de la version d'avant, qui n'en sait rien. Il cherche une archive de CETTE empreinte parmi les pièces jointes de toutes les
versions : tant que l'afficheur ne change pas, une version qui ne la joint pas s'en passe. Rien ne se pose sans avoir l'empreinte exacte. Hors ligne, ou si elle
n'est pas publiée, tout le reste du Lab marche, et il dit quoi faire."""

import contextlib
import hashlib
import os
import subprocess
import threading
import time

from atboard.lab import afficheur, releves
from atboard.outil import nouveaute
from atboard.socle import commun, depot, reglages

PIECE = "afficheur.zip"
OCTETS = 20 << 20
ESSAI_SUIVANT = 600  # secondes, après un échec
GARDEES = 2  # celle-ci, et celle d'avant : revenir à la version précédente ne redemande rien
CONSTRUIRE = "atboard/lab/firefox-profiler/construire.sh le fabrique (docs/profileur.md)"
_verrou = threading.Lock()
_ou = {"en_route": False, "echec": "", "quand": -ESSAI_SUIVANT}


class Manque(RuntimeError):
    """Elle n'a pas pu être prise : pourquoi, en une phrase."""


def _pieces(ou, empreinte):
    """Les numéros des pièces jointes qui peuvent être elle : GitHub dit l'empreinte des récentes, celle-là d'abord."""
    lu = depot.gh("api", f"repos/{ou}/releases?per_page=100", "--jq", f'[.[] | select(.draft | not) | .assets[] | select(.name == "{PIECE}") | {{id, digest, size}}]')
    if not isinstance(lu, list):
        raise Manque("GitHub ne répond pas")
    vues = [x for x in lu if type(x.get("id")) is int and type(x.get("size")) is int and x["size"] <= OCTETS]
    dites = [x["id"] for x in vues if x.get("digest") == f"sha256:{empreinte}"]
    return dites or [x["id"] for x in vues if not x.get("digest")][:3]


def _octets(ou, piece):
    try:
        lu = subprocess.run(["gh", "api", "-H", "Accept: application/octet-stream", f"repos/{ou}/releases/assets/{piece}"], capture_output=True, timeout=120, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return b""
    return lu.stdout if lu.returncode == 0 else b""


def _poser(octets):
    """D'un seul geste : une autre commande qui lit ne voit jamais une moitié."""
    ici = afficheur.gardee()
    os.makedirs(os.path.dirname(ici), mode=0o700, exist_ok=True)
    neuf = f"{ici}.{os.getpid()}-{threading.get_ident()}"
    with open(os.open(neuf, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
        f.write(octets)
    os.replace(neuf, ici)
    for vieille in sorted(os.scandir(os.path.dirname(ici)), key=lambda e: e.stat().st_mtime, reverse=True)[GARDEES:]:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(vieille.path)


def prendre():
    """La prend si elle n'est pas là. Manque : pourquoi elle n'y est toujours pas."""
    if afficheur.present():
        return
    empreinte, ou = afficheur.attendue(), nouveaute.chez()
    if not empreinte or not ou:
        raise Manque("cette installation ne sait pas " + ("d'où elle vient" if empreinte else "lequel il lui faut"))
    pieces = _pieces(ou, empreinte)
    if not pieces:
        raise Manque("aucune version publiée ne porte celui de cette version")
    for piece in pieces:
        octets = _octets(ou, piece)
        if hashlib.sha256(octets).hexdigest() == empreinte:
            _poser(octets)
            return
    raise Manque("celui qui est publié n'est pas celui qu'attend cette version, ou n'est pas arrivé entier : il n'est pas posé")


def _mener():
    echec = ""
    try:
        prendre()
    except (Manque, OSError) as exc:
        echec = str(exc) if isinstance(exc, Manque) else f"il ne s'écrit pas ({exc.strerror})"
        commun.dire(f"Lab, afficheur : {echec}")
    with _verrou:
        _ou.update(en_route=False, echec=echec, quand=time.monotonic())


def _dit(raison):
    return f"L'afficheur n'est pas là : {raison}. Pour réessayer : {commun.commande()} lab afficheur ; sinon, {CONSTRUIRE}. Le reste du Lab marche sans lui"


def veiller():
    """« » s'il est là ; sinon ce qu'il faut en savoir. Une version installée le prend toute seule ; un clone, qui le construit, ne demande rien à personne."""
    if afficheur.present():
        return ""
    if not reglages.INSTALLE:
        return _dit("ce clone ne l'a pas")
    with _verrou:
        if not _ou["en_route"] and time.monotonic() - _ou["quand"] < ESSAI_SUIVANT:
            return _dit(_ou["echec"] or "il vient de disparaître")
        if not _ou["en_route"]:
            _ou["en_route"] = True
            threading.Thread(target=_mener, daemon=True).start()
    return "L'afficheur arrive, quelques secondes : rouvre cette fenêtre"


def commande():
    """`atboard lab afficheur` : ce qu'elle a fait, en une phrase. RuntimeError : ce qui l'en empêche."""
    la = afficheur.present()
    try:
        prendre()
    except Manque as exc:
        raise RuntimeError(f"{exc}. Sinon, {CONSTRUIRE}") from None
    return f"L'afficheur est là : {releves.place().get('afficheur', [0, 0])[1] / 1e6:.1f} Mo gardés." if not la else "L'afficheur est déjà là."
