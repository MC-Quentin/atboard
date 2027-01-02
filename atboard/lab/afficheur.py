"""L'afficheur des traces : Firefox Profiler (Mozilla, MPL-2.0), construit une fois par lab/firefox-profiler/construire.sh et servi tel quel, d'ici.

Il tourne à l'adresse de la page, où ta session est ouverte. Sa politique de contenu l'enferme donc : ses scripts viennent de son archive, aucun n'est
écrit dans une page, et il ne peut lire que lui-même et les traces. Ni une action d'Atboard, ni un serveur du dehors : un profil ne sort pas d'ici."""

import contextlib
import functools
import os
import re
import urllib.parse
import zipfile

from atboard.socle import reglages

ICI = "/__versions/lab/afficheur/"  # écrite aussi dans construire.sh : l'archive ne marche qu'à cette adresse
TRACE = "/__versions/lab/trace/"
ARCHIVE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "firefox-profiler", "afficheur.zip")
ABSENT = "l'afficheur n'est pas dans cette installation : atboard/lab/firefox-profiler/construire.sh le fabrique (docs/profileur.md)"
TYPES = {"html": "text/html; charset=utf-8", "js": "text/javascript; charset=utf-8", "css": "text/css; charset=utf-8", "ftl": "text/plain; charset=utf-8", "wasm": "application/wasm",
         "png": "image/png", "jpg": "image/jpeg", "svg": "image/svg+xml"}  # fmt: skip
EMPREINTE = re.compile(r"-[A-Z0-9]{8}\.[a-z]+$")  # dans le nom : ce fichier ne changera jamais
PAGE = "index.html"


def politique():
    lire = f"{reglages.ORIGIN}{TRACE} {reglages.ORIGIN}{ICI} data:"
    return (f"default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; "
            f"connect-src {lire}; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")  # fmt: skip


@functools.lru_cache(maxsize=1)
def _archive(_signature):
    return zipfile.ZipFile(ARCHIVE)


def _ouverte():
    """L'archive, rouverte si elle a changé ; None : elle n'est pas là."""
    with contextlib.suppress(OSError, zipfile.BadZipFile):
        vue = os.stat(ARCHIVE)
        return _archive((vue.st_mtime_ns, vue.st_size))
    return None


def present():
    return _ouverte() is not None


def lien(adresse, nom):
    """Où l'ouvrir sur cette trace. L'afficheur lit le reste de son adresse lui-même, et l'écrit à mesure qu'on s'y promène."""
    return f"{ICI}from-url/{urllib.parse.quote(reglages.ORIGIN + adresse, safe='')}/?profileName={urllib.parse.quote(nom, safe='')}"


def servir(handler, quoi):
    """Un fichier de l'archive ; toute autre adresse est un état de l'afficheur : sa page."""
    archive = _ouverte()
    if not archive:
        return handler.send(503, ABSENT, "text/plain; charset=utf-8")
    nom = quoi if quoi in archive.NameToInfo and quoi != "import-node.cjs" else PAGE
    if nom == PAGE and re.search(r"\.(?:js|css|wasm|ftl|png|jpg|svg)$", quoi) and "/" not in quoi:
        return handler.send(404, {"erreur": "inconnu"})  # un fichier d'une version d'avant : pas une page à sa place
    garde = "private, max-age=31536000, immutable" if EMPREINTE.search(nom) else "no-store"
    return handler.send(200, archive.read(nom), TYPES.get(nom.rpartition(".")[2], "application/octet-stream"),
                        {"Cache-Control": garde, "Content-Security-Policy": politique(), "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"})  # fmt: skip
