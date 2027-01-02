"""Les adresses du compagnon d'une machine, servies si le jumelage est allumé. Aucune session : un navigateur n'y écrit pas (le service refuse une
requête qui dit d'où elle vient), et un jeton ne donne que l'état de SA machine, rien de la page ni du projet.

    GET  /__machine/compagnon.py   le programme à lancer là-bas, lisible de qui atteint la page
    POST /__machine/jumeler        {"code", "empreinte", "infos"} : rend le code ; {"raison"} dit pourquoi il est refusé
    POST /__machine/vivre          Authorization: Bearer <jeton> ; {"tour", "marque", "infos", "accepte", "en_cours", "arret"} : des nouvelles ; la
                                   réponse attend que quelque chose change pour elle, 25 secondes au plus
    POST /__machine/quitter        Authorization: Bearer <jeton> : la machine se retire
    POST /__versions/joindre/~machine   Authorization: Bearer <jeton> ; une ligne de JSON, puis les octets d'une image ou d'une trace : ce qu'un travail a
                                   donné. Par la porte des fichiers joints, la seule que nginx laisse plus grosse

Le programme servi est un seul fichier : compagnon.py, où chaque `from atboard.jumelage.x import …` laisse la place au code de x."""

import json
import os
import re
import time

from atboard.jumelage import capacites, registre, travaux
from atboard.socle import modules

ICI = "/__machine/"
RENDU = "/__versions/joindre/~machine"
MORCEAU = re.compile(r"(?m)^from atboard\.jumelage\.(\w+) import .*\n")
ATTENDRE, PAS = 25, 0.25  # secondes
OCTETS = 16 << 10
CODES = {"jeton": 401, "epuise": 429}


def brancher():
    modules.route("GET", ICI, _lire, origine="machine")
    modules.route("POST", ICI, _ecrire, origine="machine")
    modules.route("POST", RENDU, _recevoir, origine="machine")
    travaux.brancher()


def assembler(nom="compagnon", deja=None):
    """Le compagnon en un seul fichier : ce qu'on lit avant de le lancer, et tout ce qu'il sait faire."""
    deja = deja if deja is not None else set()
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), f"{nom}.py"), encoding="utf-8") as f:
        texte = f.read()

    def poser(vu):
        if vu[1] in deja:
            return ""
        deja.add(vu[1])
        return f"\n\n# ═══ {vu[1]}.py ═══\n\n{assembler(vu[1], deja)}\n"

    return MORCEAU.sub(poser, texte)


def _lire(handler, adresse):
    if adresse != ICI + "compagnon.py":
        return handler.send(404, {"erreur": "inconnu"})
    return handler.send(200, assembler().encode(), "text/plain; charset=utf-8")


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
    ident, fin = registre.identifiant(jeton), time.monotonic() + ATTENDRE
    if vu["etat"] == registre.JUMELEE and not dit.get("arret"):
        travaux.nouvelles(ident, dit.get("navigateur"))
    vu = _avec_navigateur(ident, vu)
    while vu["marque"] == dit.get("marque") and vu["etat"] != registre.FINIE and not dit.get("arret") and time.monotonic() < fin:
        time.sleep(PAS if vu["capacites"] else 4 * PAS)  # rien ne lui est accordé : rien ne presse
        vu = _avec_navigateur(ident, registre.suivre(jeton))
    return vu


def _avec_navigateur(ident, vu):
    """L'accord se relit ici, à chaque remise : sans lui, ni ouverture ni travail, et le compagnon ferme ce qui est ouvert."""
    dit, marque = travaux.pour_elle(ident)
    return {**vu, "navigateur": dit, "marque": f"{vu['marque']}.{marque}"}


def _recevoir(handler, adresse):
    brut = handler.read_body(travaux.OCTETS)
    if brut is None:
        return None
    if adresse != RENDU:
        return handler.send(404, {"erreur": "inconnu"})
    try:
        ident = registre.identifiant(_jeton(handler))
        travaux.rendre(ident, brut)
    except registre.Refus as exc:
        return handler.send(CODES.get(exc.raison, 403), {"erreur": str(exc), "raison": exc.raison})
    except ValueError as exc:
        return handler.send(409, {"erreur": str(exc), "raison": "perime"})
    return handler.send(200, {"etat": "recu"})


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
