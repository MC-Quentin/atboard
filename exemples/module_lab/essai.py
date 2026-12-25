"""Se servir de l'atelier pendant un passage, et compter ce qu'il a servi. À changer pour ton projet."""

import os
import urllib.request

ADRESSE = os.environ.get("MON_ATELIER", "http://127.0.0.1:8090")


def _demander(chemin):
    with urllib.request.urlopen(ADRESSE + chemin, timeout=5) as reponse:
        return reponse.read()


def rafale(cible, secondes, arret):
    """Appelée au début de la chauffe et de chaque passage, dans son fil. `arret` se lève à la fin du passage : le regarder souvent."""
    while not arret.is_set():
        _demander("/")
        arret.wait(0.01)  # cent demandes par seconde au plus


def faites(cible):
    """Un compteur : le Lab le lit au début et à la fin du passage, et garde l'écart (`cumul`)."""
    return int(_demander("/faites"))
