"""« Cet appareil est prêt à mesurer » : l'accord du propriétaire, donné une fois pour une durée. Les demandes suivantes s'y enchaînent.

Il se donne depuis la page d'Atboard et de nulle part ailleurs : l'app, qui peut être le code d'un aperçu, n'a aucun moyen de l'ouvrir ni de
le prolonger. Elle peut seulement l'arrêter. Ce navigateur en garde la preuve dans un cookie que le code d'une page ne lit pas ; il n'en
reste ici que l'empreinte. Un seul appareil à la fois : en accorder un autre remplace le premier."""

import contextlib
import hashlib
import hmac
import os
import secrets
import time

from atboard.lab import releves
from atboard.socle import commun, reglages

TEMOIN = f"__Host-{reglages.PREFIXE}_lab"
MINUTES = (5, 480)


def _fichier():
    return releves.dossier() + "/accord.json"


def _empreinte(jeton):
    return hashlib.sha256(jeton.encode()).hexdigest()


def constater():
    """L'accord en cours ({"empreinte", "jusqu"}), ou None."""
    dit = commun.lire_json(_fichier())
    return dit if dit.get("empreinte") and time.time() < (dit.get("jusqu") or 0) else None


def minutes():
    return max(MINUTES[0], min(MINUTES[1], reglages.LAB_ACCORD))


def donner():
    """Le cookie de l'appareil qui est prêt, pour la durée des réglages."""
    duree, jeton = 60 * minutes(), secrets.token_urlsafe(24)
    commun.ecrire_json(_fichier(), {"empreinte": _empreinte(jeton), "jusqu": time.time() + duree})
    return f"{TEMOIN}={jeton}; Path=/; Max-Age={duree}; Secure; HttpOnly; SameSite=Lax"


def reprendre():
    with contextlib.suppress(FileNotFoundError):
        os.unlink(_fichier())


def vaut(cookies):
    """L'heure jusqu'à laquelle CE navigateur est prêt (d'après l'en-tête `Cookie` reçu), ou None."""
    dit = constater()
    if not dit:
        return None
    for morceau in (cookies or "")[:8192].split(";"):
        nom, _, valeur = morceau.partition("=")
        if nom.strip() == TEMOIN and hmac.compare_digest(dit["empreinte"], _empreinte(valeur.strip())):
            return dit["jusqu"]
    return None
