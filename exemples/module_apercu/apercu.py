"""Construire un commit, puis le servir à son adresse. À changer pour ton projet : `construire`, et la commande du serveur."""

import os
import shutil
import subprocess

from atboard.apercu import ouverts
from atboard.socle import reglages

DOSSIER = "/var/lib/mon-projet-apercus"  # une construction par commit, lisible du compte qui la sert
GARDES = 5  # constructions gardées après la fermeture : les rouvrir ne les refait pas


def preparer(sha, adresse):
    """Appelée une fois par commit demandé. Elle rend la main tout de suite : le travail se fait dans son unité."""
    commande = [reglages.ATBOARD, "apercu-construire", sha, adresse]
    ouverts.lancer_preparation(sha, commande, proprietes=["MemoryMax=2G"])


def construire(sha, dossier):
    neuf = f"{dossier}.neuf"
    shutil.rmtree(neuf, ignore_errors=True)
    os.makedirs(neuf)
    archive = subprocess.run(["git", "-C", reglages.MAIN, "archive", sha], capture_output=True, check=True).stdout
    subprocess.run(["tar", "-x", "-C", neuf], input=archive, check=True)
    # Ici : subprocess.run(["npm", "ci"], cwd=neuf, check=True), puis sa construction.
    os.rename(neuf, dossier)  # entière, ou absente


def cmd_construire(argv):
    """`atboard apercu-construire <sha> <adresse>`, dans l'unité de préparation."""
    sha, adresse = argv
    dossier = f"{DOSSIER}/{sha}"
    try:
        ouverts.noter(sha, etape="construction")
        if not os.path.isdir(dossier):
            construire(sha, dossier)
        if not ouverts.noter(sha, etape="demarrage"):
            return 0  # fermé pendant la construction
        # À SON adresse, jamais sur toutes. DynamicUser : le code d'un commit ne tourne pas en root.
        serveur = ["/usr/bin/python3", "-m", "http.server", str(ouverts.port()), "--bind", f"127.{adresse}", "--directory", dossier]
        ouverts.lancer_serveur(sha, serveur, proprietes=["DynamicUser=yes", "MemoryMax=512M"])
        if not ouverts.attendre_serveur(sha):
            raise RuntimeError("le serveur ne répond pas")
        ouverts.noter(sha, etat="pret")  # nginx le relaie dès maintenant
    except Exception as exc:
        ouverts.noter(sha, etat="echec", message=str(exc)[-600:])  # la page montre ce message
        return 1
    return 0


def ranger(sha):
    """Après la fermeture. Les dernières constructions restent, et la page les dit « construites »."""
    faites = sorted((d for d in os.listdir(DOSSIER) if len(d) == 40), key=lambda d: os.stat(f"{DOSSIER}/{d}").st_mtime)
    ouverts_ici = {x["sha"] for x in ouverts.constater()["apercus"]}
    for vieille in [d for d in faites[:-GARDES] if d not in ouverts_ici]:
        shutil.rmtree(f"{DOSSIER}/{vieille}", ignore_errors=True)
    ouverts.construits([d for d in faites if os.path.isdir(f"{DOSSIER}/{d}")])
