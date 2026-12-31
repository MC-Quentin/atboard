"""Où passent les tests d'une PR, dans le service de la page ; au propriétaire seul, lecture comprise :

    GET  /__versions/tests/reglages            le lieu du projet, ceux qu'on peut choisir, et la commande qui lance ses tests hors de GitHub
    GET  /__versions/tests/journal?tete=<sha>  ce qu'a écrit le passage de ce commit, et où il en est
    POST /__versions/tests/lieu                {"lieu"} : celui du projet, null : le réglage du fichier ; avec {"pr"} : celui de cette PR seulement
    POST /__versions/tests/lancer              {"pr", "tete"} : lance les tests de cette version ; {"lieu"} : là, et ce sera celui de la PR
    POST /__versions/tests/arreter             {"tete"} : arrête ceux qui tournent
    POST /__versions/tests/machine             {"nom"} : ajoute cette machine associée, ou la vérifie de nouveau ; {"retirer": true} : l'oublie
    POST /__versions/tests/minutes             relit tout de suite les minutes de CI du compte GitHub"""

import json
import subprocess
import urllib.parse

from atboard.ci import commande, lieux, machines, minutes, passages
from atboard.pr import tests
from atboard.socle import ajustes, modules, reglages
from atboard.versions import gardees

ICI = "/__versions/tests/"
RESERVE = (403, {"erreur": "réservé au compte du propriétaire"})
INCONNU = (404, {"erreur": "inconnu"})


def brancher():
    modules.route("GET", ICI, lire)
    modules.route("POST", ICI, ecrire)
    modules.brancher("donnees", _donnees)


def _possibles():
    return [{"id": lieu, "nom": nom, **({"pas_prete": True} if lieux.manques(lieu) else {})} for lieu, nom in lieux.connus().items()]


def _donnees(donnees):
    """De quoi montrer le choix sur chaque PR, sans rien demander de plus."""
    vu = minutes.montrer()
    donnees["tests"] = {"lieu": lieux.du_projet()[0], "lieux": _possibles(), **({"minutes": {k: vu[k] for k in ("part", "remise", "source")}} if vu.get("alerte") else {})}


def _reglages():
    lieu, source = lieux.du_projet()
    return {"lieu": lieu, "source": source, "lieux": _possibles(), "commande": commande.en_mots(reglages.TESTS_COMMANDE), "module": modules.branches("tests"),
            "a_ecrire": None if commande.connue() else commande.a_ecrire(), "fichier": reglages.CONFIG, "memoire": reglages.TESTS_MEMOIRE, "reseau": bool(reglages.TESTS_RESEAU),
            "machines": [{"nom": nom, "lieu": lieux.de_machine(nom), **{k: vu.get(k) for k in ("verifiee", "manque", "memoire", "place", "coeurs")}} for nom, vu in lieux.machines().items()],
            "preparer": commande.en_mots(reglages.WT_PREPARER), "ajustes": ajustes.dire("tests"),
            "minutes": {**minutes.montrer(), "ajustes": ajustes.dire("minutes")}}  # fmt: skip


def _lieu(data):
    if "pr" in data:
        lieux.choisir_pr(data["pr"], data.get("lieu"))
    else:
        lieux.choisir(data.get("lieu"))
    return _reglages()


def _lancer(data):
    numero, tete = data.get("pr"), data.get("tete")
    if type(numero) is not int or numero <= 0:
        raise ValueError("PR inconnue")
    pr = tests.relire(numero)
    if not tete or pr["headRefOid"] != tete:
        raise ValueError("la PR a changé depuis : relis sa carte")
    if data.get("lieu"):
        lieux.choisir_pr(numero, None if data["lieu"] == lieux.du_projet()[0] else data["lieu"])
    tests.lancer(pr)
    return {"tests": tests.montrer(pr)}


def _arreter(data):
    if not tests.arreter(data.get("tete")):
        raise ValueError("ces tests ne tournent plus")
    return {"etat": "arretes"}


def _machine(data):
    (machines.retirer if data.get("retirer") is True else machines.ajouter)(data.get("nom"))
    return _reglages()


def _minutes(_data):
    minutes.relever(force=True)
    return _reglages()


GESTES = {"minutes": _minutes, "lieu": _lieu, "machine": _machine, "lancer": _lancer, "arreter": _arreter}


def _journal(handler):
    tete = urllib.parse.parse_qs(handler.path.partition("?")[2]).get("tete", [""])[0]
    vu = passages.lire(tete)
    return (200, {"texte": passages.lire_journal(tete), "passage": {k: vu.get(k) for k in ("etat", "dit", "phase", "commande", "demande", "debut", "fin")}}) if vu else INCONNU


def lire(handler, adresse):
    if not handler.proprietaire:
        return handler.send(*RESERVE)
    quoi = adresse[len(ICI):]
    return handler.send(*(200, _reglages()) if quoi == "reglages" else _journal(handler) if quoi == "journal" else INCONNU)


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
