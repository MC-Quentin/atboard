"""Les adresses du compagnon d'une machine, servies si le jumelage est allumé. Aucune session : un navigateur n'y écrit pas (le service refuse une
requête qui dit d'où elle vient), et un jeton ne donne que l'état de SA machine, rien de la page ni du projet.

    GET  /__machine/compagnon.py   le programme à lancer là-bas, lisible de qui atteint la page
    POST /__machine/jumeler        {"code", "empreinte", "infos"} : rend le code ; {"raison"} dit pourquoi il est refusé
    POST /__machine/vivre          Authorization: Bearer <jeton> ; {"tour", "marque", "infos", "accepte", "en_cours", "arret"} : des nouvelles ; la
                                   réponse attend que quelque chose change pour elle, 25 secondes au plus
    POST /__machine/quitter        Authorization: Bearer <jeton> : la machine se retire"""

import json
import os
import time

from atboard.jumelage import capacites, registre
from atboard.socle import modules

ICI = "/__machine/"
COMPAGNON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "compagnon.py")
ATTENDRE, PAS = 25, 1  # secondes
OCTETS = 16 << 10
CODES = {"jeton": 401, "epuise": 429}


def brancher():
    modules.route("GET", ICI, _lire, origine="machine")
    modules.route("POST", ICI, _ecrire, origine="machine")


def _lire(handler, adresse):
    if adresse != ICI + "compagnon.py":
        return handler.send(404, {"erreur": "inconnu"})
    with open(COMPAGNON, "rb") as f:
        return handler.send(200, f.read(), "text/plain; charset=utf-8")


def _jeton(handler):
    genre, _, jeton = (handler.headers.get("Authorization") or "").partition(" ")
    if genre != "Bearer" or not 40 <= len(jeton) <= 100:
        raise registre.Refus("jeton", "jeton absent")
    return jeton


def _jumeler(_handler, dit):
    return {"etat": registre.ATTENTE, "duree": registre.demander(dit.get("code"), dit.get("empreinte"), dit.get("infos"))}


def _vivre(handler, dit):
    jeton, accepte = _jeton(handler), dit.get("accepte") if isinstance(dit.get("accepte"), list) else []
    vu = registre.contact(jeton, dit.get("infos"), [c for c in capacites.LISTE if c in accepte], dit.get("en_cours"), dit.get("arret") is True, str(dit.get("tour") or "")[:32])
    fin = time.monotonic() + ATTENDRE
    while vu["marque"] == dit.get("marque") and vu["etat"] != registre.FINIE and not dit.get("arret") and time.monotonic() < fin:
        time.sleep(PAS)
        vu = registre.suivre(jeton)
    return vu


def _quitter(handler, _dit):
    registre.quitter(_jeton(handler))
    return {"etat": registre.FINIE}


GESTES = {"jumeler": _jumeler, "vivre": _vivre, "quitter": _quitter}


def _ecrire(handler, adresse):
    faire, brut = GESTES.get(adresse[len(ICI):]), handler.read_body(OCTETS)
    if brut is None:  # la réponse est déjà partie
        return None
    if not faire:
        return handler.send(404, {"erreur": "inconnu"})
    try:
        dit = json.loads(brut or b"{}")
        return handler.send(200, faire(handler, dit if isinstance(dit, dict) else {}))
    except registre.Refus as exc:
        return handler.send(CODES.get(exc.raison, 403), {"erreur": str(exc), "raison": exc.raison})
    except ValueError as exc:
        return handler.send(400, {"erreur": str(exc)})
