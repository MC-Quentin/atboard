"""Le temps que prend d'habitude un aperçu à se préparer, mesuré sur les dernières préparations de ce projet.

Construire une version et rallumer une version déjà construite n'ont pas la même durée : elles se comptent à part, et la page ne donne
jamais l'une pour l'autre. Tant qu'on ne sait pas laquelle est en cours, ou qu'on n'en a pas vu assez, on n'annonce rien.

Les deux protocoles s'en servent (apercu/ouverts.py, apercu/etat.py) sans que le module du projet n'ait rien à faire : dire l'étape
« construction » quand il construit suffit."""

import statistics
import time

from atboard.socle import commun, reglages

GARDEES = 9  # les dernières de chaque sorte : le projet change, sa construction aussi
ASSEZ = 2  # en dessous, « d'habitude » ne voudrait rien dire
FOLLE = 7200  # s : au-delà, la machine dormait
RAPIDES = ("demarrage", "chauffe")  # arrivé là sans être passé par « construction » : elle était déjà construite


def _sorte(x):
    """« construite », « rallumee », ou None : on ne sait pas encore. `avance` : elle était construite d'avance (None : le module ne le
    dit pas) ; `a_construit` : il est passé par cette étape."""
    if x.get("avance"):
        return "rallumee"  # un module peut dire « construction » le temps de voir qu'il n'y a rien à faire
    if x.get("a_construit"):
        return "construite"
    if x.get("etape") in RAPIDES:
        return "rallumee"
    return "construite" if x.get("avance") is False else None


def retenir(x):
    """Cette préparation vient d'aboutir."""
    debut, sorte = commun.epoch(x.get("debut")), _sorte(x)
    mis = time.time() - debut if debut else 0
    if not sorte or not 0 < mis < FOLLE:
        return
    vues = commun.lire_json(reglages.APERCU_DUREES)
    siennes = vues.get(sorte) if isinstance(vues.get(sorte), list) else []
    commun.ecrire_json(reglages.APERCU_DUREES, {**vues, sorte: [*siennes, round(mis, 1)][-GARDEES:]}, indent=None)


def habituel(x):
    """Le temps que prend d'habitude une préparation comme celle-ci, en secondes, ou None."""
    vues = commun.lire_json(reglages.APERCU_DUREES).get(_sorte(x) or "")
    return round(statistics.median(vues)) if isinstance(vues, list) and len(vues) >= ASSEZ else None
