"""Où passent les tests d'une PR, dans le service de la page ; au propriétaire seul, lecture comprise :

    GET  /__versions/tests/reglages     le lieu du projet et ceux qu'on peut choisir
    POST /__versions/tests/lieu         {"lieu"} : celui du projet, null : le réglage du fichier ; avec {"pr"} : celui de cette PR seulement"""

import json
import subprocess

from atboard.ci import lieux
from atboard.socle import modules
from atboard.versions import gardees

ICI = "/__versions/tests/"
RESERVE = (403, {"erreur": "réservé au compte du propriétaire"})
INCONNU = (404, {"erreur": "inconnu"})


def brancher():
    modules.route("GET", ICI, lire)
    modules.route("POST", ICI, ecrire)
    modules.brancher("donnees", _donnees)


def _possibles():
    return [{"id": lieu, "nom": nom} for lieu, nom in lieux.connus().items()]


def _donnees(donnees):
    """De quoi montrer le choix sur chaque PR, sans rien demander de plus."""
    donnees["tests"] = {"lieu": lieux.du_projet()[0], "lieux": _possibles()}


def _reglages():
    lieu, source = lieux.du_projet()
    return {"lieu": lieu, "source": source, "lieux": _possibles()}


def _lieu(data):
    if "pr" in data:
        lieux.choisir_pr(data["pr"], data.get("lieu"))
    else:
        lieux.choisir(data.get("lieu"))
    return _reglages()


GESTES = {"lieu": _lieu}


def lire(handler, adresse):
    if not handler.proprietaire:
        return handler.send(*RESERVE)
    return handler.send(200, _reglages()) if adresse[len(ICI):] == "reglages" else handler.send(*INCONNU)


def ecrire(handler, adresse):
    faire, brut = GESTES.get(adresse[len(ICI):]), handler.read_body()
    if brut is None:  # la réponse est déjà partie
        return None
    if not faire:
        return handler.send(*INCONNU)
    try:
        data = json.loads(brut or b"{}")
        if not isinstance(data, dict):
            raise ValueError("demande illisible")
        rendu = faire(data)
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
        return handler.send(400, {"erreur": str(exc) or type(exc).__name__})
    gardees.expire_payload()
    return handler.send(200, rendu)
