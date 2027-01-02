"""« Enregistrer un profil », depuis la fenêtre du Lab : le propriétaire ouvre l'app sur sa machine, s'en sert lui-même dans cette fenêtre, et arrête.

Rien de plus que ce que fait un agent (navigateur/ouvrir.py, navigateur/profil.py) : la même machine accordée, les mêmes ordres, la même adresse. Une machine
met quelques secondes à répondre : chaque étape se fait dans un fil du service, et la page lit où elle en est. Un service qui redémarre oublie
l'enregistrement en cours ; la machine ferme seule une fenêtre dont plus rien ne se sert."""

import threading
import time

from atboard.jumelage import capacites, registre, travaux
from atboard.lab import routes, routes_trace, visee
from atboard.navigateur import ouvrir, profil
from atboard.socle import ajustes, commun, reglages

TACHE = "Lab"  # celui qui s'en sert, pour la page « Machines »
DUREE = 60  # secondes ; au-delà, une trace dépasse vite ce que la machine peut rendre
CACHEE, REGARD = 20, 0.5  # secondes laissées pour amener la fenêtre à l'écran ; entre deux essais
APERCU = 1800  # secondes laissées à un aperçu pour se préparer

FERMEE, PREPARE, OUVRE, OUVERTE, DEPART, ENREGISTRE, RANGE = "", "prepare", "ouvre", "ouverte", "depart", "enregistre", "range"
OCCUPES = (PREPARE, OUVRE, DEPART, ENREGISTRE, RANGE)
_ou = {"etape": FERMEE}  # où en est cet enregistrement : un seul à la fois
_verrou, _arret = threading.Lock(), threading.Event()


class Refus(RuntimeError):
    """Pas maintenant : pourquoi, en une phrase."""


def _dire(**change):
    with _verrou:
        _ou.update(change)


def _a_part(etape, faire, ident, *plus, **dit):
    """Passe à cette étape sur cette machine, et fait le reste dans un fil : la page a déjà sa réponse."""

    def mener():
        try:
            faire(ident, *plus)
        except travaux.Echec as exc:
            _dire(etape=OUVERTE if _vivante() else FERMEE, erreur="" if exc.raison == "arret" else str(exc))
        except (RuntimeError, OSError, ValueError) as exc:
            commun.dire(f"Lab, enregistrement : {exc}")
            _dire(etape=OUVERTE if _vivante() else FERMEE, erreur=commun.court(str(exc), 300))

    with _verrou:
        if _ou["etape"] in OCCUPES:
            raise Refus("un enregistrement est déjà en cours")
        _ou.update(etape=etape, ident=ident, erreur="", trace=None, avertissements=[], **dit)
    _arret.clear()
    threading.Thread(target=mener, daemon=True).start()


def _vivante():
    """La fenêtre est-elle encore à nous ?"""
    o = travaux.lire(_ou["ident"]).get("ouverture") if _ou.get("ident") else None
    return bool(o and o["tache"] == TACHE)


def _preparer(commit):
    """Par le chemin de « Voir », comme toute la page ; ce qu'il en dit au premier regard."""
    if erreur := routes.preparer_apercu(commit):
        raise travaux.Echec("apercu", f"l'aperçu ne se prépare pas : {erreur}")
    return {"etat": "preparation"}


def _ouvrir(ident, vise):
    """Ouvre cette version ; son aperçu se prépare d'abord, s'il manque, et la machine ne s'occupe qu'ensuite."""
    vue = ouvrir.attendre(vise, APERCU, _preparer, lambda etape: _dire(etape=PREPARE, apercu=etape), _arret.wait)
    _dire(etape=OUVRE)
    vu = ouvrir.ouvrir(TACHE, vise, vue, ident=ident)
    _dire(etape=OUVERTE, machine=vu["machine"], version=vu["version"])


def _enregistrer(ident):
    fin = time.monotonic() + CACHEE
    while True:
        try:
            conditions = profil.commencer(ident, TACHE)
            break
        except travaux.Echec as exc:  # elle est derrière celle-ci : l'enregistrement part quand elle revient à l'écran
            if exc.raison != "cachee" or time.monotonic() > fin or _arret.wait(REGARD):
                raise
    _dire(etape=ENREGISTRE, depuis=time.time())
    _arret.wait(DUREE)
    _dire(etape=RANGE)
    dit, avertissements = profil.finir(ident, TACHE, f"Enregistré sur {_ou['machine']}", conditions)
    _dire(etape=OUVERTE if _vivante() else FERMEE, trace=routes_trace.publique(dit), avertissements=avertissements)


# ── Ce que demande la page ─────────────────────────────────────────────────────────────────────


def etat():
    """Les machines, ce qui manque à chacune, et où en est l'enregistrement."""
    if _ou["etape"] == OUVERTE and not _vivante():  # fermée là-bas, ou laissée trop longtemps
        _dire(etape=FERMEE)
    vues = registre.machines(registre.JUMELEE)
    machines = [{"id": i, "nom": m["infos"]["nom"], "manque": capacites.manque(m, travaux.NAVIGATEUR)} for i, m in vues.items()]
    with _verrou:
        vu = {k: _ou.get(k) for k in ("etape", "machine", "version", "apercu", "erreur", "trace", "avertissements")}
        passe = time.time() - _ou["depuis"] if _ou["etape"] == ENREGISTRE else 0
    return {"machines": machines, "duree": DUREE, "passe": round(passe, 1), **vu}


def agir(geste, ident="", version=""):
    """Refus, ou Echec : pourquoi ce geste ne part pas. `version` : le nom de celle à ouvrir, parmi `visee.choix`."""
    if not ajustes.valeur("lab.actif"):
        raise Refus("le Lab est éteint")
    if geste == "ouvrir":
        ident = ouvrir.machine(ident)
        try:
            vise = visee.choisie(version) if reglages.APP_MAIN else None
        except RuntimeError as exc:
            raise Refus(str(exc)) from None
        _a_part(OUVRE, _ouvrir, ident, vise, machine=registre.machines()[ident]["infos"]["nom"], version=visee.en_clair(vise) if vise else "", apercu="")
    elif geste == "commencer":
        if not _vivante():
            raise Refus("la fenêtre n'est plus ouverte : rouvre-la")
        _a_part(DEPART, _enregistrer, _ou["ident"])
    elif geste == "arreter":
        _arret.set()
    elif geste == "fermer":
        if _ou["etape"] in OCCUPES:
            raise Refus("un enregistrement est en cours : arrête-le d'abord")
        if _vivante():
            travaux.demander(_ou["ident"], TACHE, "fermer", {})
        _dire(etape=FERMEE, erreur="")
    else:
        raise Refus("ce geste n'existe pas")
    return etat()
