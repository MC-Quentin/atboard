"""La page telle que le navigateur la reçoit : index.html, puis ses modules et ses styles tels quels.

Leur adresse porte l'empreinte de leur contenu : le navigateur les garde une fois pour toutes, et n'en redemande aucun tant
que rien n'a changé. Aucune donnée là-dedans : pas plus de session à montrer que pour la page elle-même.

Deux fichiers ne sont pas ceux du dépôt, et comptent dans l'empreinte comme les autres : `js/installation.js`, écrit ici
depuis les réglages de l'installation (socle/declaration.py : le nom du projet, ses comptes, ce qu'il a branché), et
`styles/projet.css`, la feuille de style de l'installation (`[page] style`), servie après celles de la page."""

import hashlib
import os
import re

from atboard.socle import declaration, reglages

DOSSIER = reglages.OUTIL + "/page"
ROUTE = "/__versions/page/"
TYPES = {"js": "text/javascript; charset=utf-8", "styles": "text/css; charset=utf-8"}
# Montrée chez une autre installation, la page dit son projet dans l'adresse de ses modules, qui s'importent l'un l'autre par une
# adresse relative : celle-ci le garde (socle/voisins.py).
A_NOUS = ROUTE + (f"~{reglages.PREFIXE}/" if reglages.CHEZ else "")
CHEMIN = re.compile(rf"^{A_NOUS}([0-9a-f]{{12}})/((js|styles)/[a-z]+\.(?:js|css))$")
GARDE = "private, max-age=31536000, immutable"
INSTALLATION = "js/installation.js"
STYLE = "styles/projet.css"
STYLE_MAX = 200_000  # une feuille de couleurs, pas un site

_lue = {"signature": None, "empreinte": "", "fichiers": {}}


def _lire(chemin):
    with open(f"{DOSSIER}/{chemin}", "rb") as f:
        return f.read().replace(reglages.APP_ORIGIN.encode(), reglages.APP_SERVIE.encode())  # à l'essai, l'app est à un autre port


def _style():
    """(ce qui dit si elle a changé, ses octets) de la feuille de style de l'installation ; (None, None) : celle du dépôt, vide."""
    if not reglages.PAGE_STYLE:
        return None, None
    try:
        vue = os.stat(reglages.PAGE_STYLE)
        with open(reglages.PAGE_STYLE, "rb") as f:
            return (reglages.PAGE_STYLE, vue.st_mtime_ns), f.read(STYLE_MAX)
    except OSError:
        return (reglages.PAGE_STYLE, 0), b""  # illisible : la page garde ses couleurs


def contenu():
    """(empreinte, {chemin: octets}) des modules et des styles ; relus quand l'un d'eux a changé (à l'essai : recharger suffit).
    `js/installation.js` est ce que dit l'installation, pas le fichier du dépôt, qui porte les réglages des tests."""
    declare = declaration.module_js().encode()
    presents = tuple(sorted((f"{d}/{e.name}", e.stat().st_mtime_ns) for d in TYPES for e in os.scandir(f"{DOSSIER}/{d}")))
    vu, style = _style()
    signature = (presents, declare, vu)
    if signature != _lue["signature"]:
        fichiers = {chemin: _lire(chemin) for chemin, _ in presents if chemin != INSTALLATION}
        fichiers[INSTALLATION] = declare  # déjà aux adresses de l'installation : rien à y remplacer
        if style is not None:
            fichiers[STYLE] = style
        somme = hashlib.sha256(b"".join(nom.encode() + b"\0" + corps + b"\0" for nom, corps in sorted(fichiers.items())))
        _lue.update(signature=signature, empreinte=somme.hexdigest()[:12], fichiers=fichiers)
    return _lue["empreinte"], _lue["fichiers"]


def accueil():
    """index.html, ses adresses `js/…` et `styles/…` menées à la version servie."""
    prefixe = f'="{A_NOUS}{contenu()[0]}/'.encode()
    corps = _lire("index.html")
    for dossier in TYPES:
        corps = corps.replace(f'="{dossier}/'.encode(), prefixe + f"{dossier}/".encode())
    return corps


def fichier(chemin):
    """(octets, type, durée de garde) d'un module ou d'un style, ou None. Une autre empreinte (page ouverte pendant une
    installation) reçoit le fichier d'aujourd'hui, sans le garder."""
    trouve = CHEMIN.match(chemin)
    empreinte, fichiers = contenu()
    if not trouve or trouve[2] not in fichiers:
        return None
    return fichiers[trouve[2]], TYPES[trouve[3]], GARDE if trouve[1] == empreinte else "no-store"
