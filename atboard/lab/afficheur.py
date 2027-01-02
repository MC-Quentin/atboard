"""L'afficheur des traces : Firefox Profiler (Mozilla, MPL-2.0), construit une fois par lab/firefox-profiler/construire.sh, joint aux versions publiées
(lab/prendre_afficheur.py) et servi tel quel, d'ici.

Il tourne à l'adresse de la page, où ta session est ouverte. Sa politique de contenu l'enferme donc : ses scripts viennent de son archive, aucun n'est
écrit dans une page, et il ne peut lire que lui-même et les traces. Ni une action d'Atboard, ni un serveur du dehors : un profil ne sort pas d'ici."""

import contextlib
import functools
import hashlib
import io
import os
import re
import urllib.parse
import zipfile

from atboard.lab import releves
from atboard.socle import commun, reglages

ICI = "/__versions/lab/afficheur/"  # écrite aussi dans construire.sh : l'archive ne marche qu'à cette adresse
TRACE = "/__versions/lab/trace/"
ARCHIVE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "firefox-profiler", "afficheur.zip")  # celle qu'on a construite ici, s'il y en a une
ATTENDUE = os.path.join(os.path.dirname(ARCHIVE), "afficheur.sha256")  # l'empreinte que CE code exige : aucune autre archive ne se sert
TYPES = {"txt": "text/plain; charset=utf-8", "html": "text/html; charset=utf-8", "js": "text/javascript; charset=utf-8", "css": "text/css; charset=utf-8", "ftl": "text/plain; charset=utf-8", "wasm": "application/wasm",
         "png": "image/png", "jpg": "image/jpeg", "svg": "image/svg+xml"}  # fmt: skip
EMPREINTE = re.compile(r"-[A-Z0-9]{8}\.[a-z]+$")  # dans le nom : ce fichier ne changera jamais
PAGE = "index.html"


def politique():
    lire = f"{reglages.ORIGIN}{TRACE} {reglages.ORIGIN}{ICI} data:"
    return (f"default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; "
            f"connect-src {lire}; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")  # fmt: skip


def attendue():
    """L'empreinte écrite dans le dépôt ; « » si elle ne se lit pas."""
    with contextlib.suppress(OSError, ValueError), open(ATTENDUE, encoding="ascii") as f:
        mot = f.read(200).split()[:1]
        return mot[0] if mot and re.fullmatch(r"[0-9a-f]{64}", mot[0]) else ""
    return ""


def gardee():
    """Où se range celle qui vient d'une version publiée (lab/prendre_afficheur.py) : dans l'état, qu'une mise à jour ne remplace pas."""
    return f"{releves.dossier()}/afficheur/{attendue()}.zip"


@functools.lru_cache(maxsize=4)
def _archive(ou, empreinte, _signature):
    """Ce fichier, lu une fois et gardé : ce qui se sert est ce dont l'empreinte a été vérifiée, pas ce que le fichier deviendrait."""
    with open(ou, "rb") as f:
        octets = f.read()
    return zipfile.ZipFile(io.BytesIO(octets)) if hashlib.sha256(octets).hexdigest() == empreinte else None


def _ouverte():
    """L'archive attendue, d'ici ou d'une version publiée ; None : elle n'est pas là, ou ce n'est pas elle."""
    if empreinte := attendue():
        for place in (lambda: ARCHIVE, gardee):  # l'état ne se cherche que s'il le faut, et peut ne pas se lire
            with contextlib.suppress(OSError, zipfile.BadZipFile):
                vue = os.stat(ou := place())
                if archive := _archive(ou, empreinte, (vue.st_mtime_ns, vue.st_size)):
                    return archive
    return None


def present():
    return _ouverte() is not None


def lien(adresse, nom):
    """Où l'ouvrir sur cette trace. L'afficheur lit le reste de son adresse lui-même, et l'écrit à mesure qu'on s'y promène."""
    return f"{ICI}from-url/{urllib.parse.quote(reglages.ORIGIN + adresse, safe='')}/?profileName={urllib.parse.quote(nom, safe='')}"


def lien_de_deux(avant, apres):
    """Où il montre deux traces et leur différence ; chacune : (adresse, nom). Sa vue à lui, sur un fil à la fois."""
    profils = "&".join(f"profiles[]={urllib.parse.quote(reglages.ORIGIN + lien(*x), safe='')}" for x in (avant, apres))
    return f"{ICI}compare/calltree/?{profils}"


def servir(handler, quoi):
    """Un fichier de l'archive ; toute autre adresse est un état de l'afficheur : sa page."""
    archive = _ouverte()
    if not archive:
        return handler.send(503, f"L'afficheur n'est pas là : {commun.commande()} lab afficheur", "text/plain; charset=utf-8")
    nom = quoi if quoi in archive.NameToInfo and quoi != "import-node.cjs" else PAGE
    if nom == PAGE and re.search(r"\.(?:js|css|wasm|ftl|png|jpg|svg)$", quoi) and "/" not in quoi:
        return handler.send(404, {"erreur": "inconnu"})  # un fichier d'une version d'avant : pas une page à sa place
    garde = "private, max-age=31536000, immutable" if EMPREINTE.search(nom) else "no-store"
    return handler.send(200, archive.read(nom), TYPES.get(nom.rpartition(".")[2], "application/octet-stream"),
                        {"Cache-Control": garde, "Content-Security-Policy": politique(), "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"})  # fmt: skip
