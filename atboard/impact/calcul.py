"""Le travail se fait à côté : la page demande, et n'attend jamais un dépôt entier.

Un seul fil calcule, une PR à la fois, et s'arrête quand il n'a plus rien à faire. Ce qu'une PR touche se garde par commit (celui d'où elle part,
sa tête) : tant qu'elle ne reçoit rien, il ne se refait pas, même quand la branche principale avance. Un calcul raté se retente au bout d'une
minute ; ce qui l'a empêché va au journal, jamais à la page, qui dit seulement que le dépôt ne se lit pas."""

import subprocess
import threading
import time

from atboard.impact import graphe, portee
from atboard.memoire import arbre
from atboard.pr import a_la_main
from atboard.socle import cache, commun, depot

REESSAI = 60  # secondes
FILE_MAX = 100
_faits = cache.Recents(100)  # (départ, tête) → ce que dit portee.mesurer
_departs = cache.Recents(2000)  # (principale, tête) → départ
_rates = cache.Recents(300)  # (principale, tête) → l'heure de l'échec
_file, _fil = [], {"vivant": False}
_signal = threading.Condition()
prevenir = []  # à appeler quand une PR demande d'autres contrôles à la main : ce que la page en montrait est à refaire (routes.py)


def _mesurer(principale, tete):
    if not depot.has_commit(tete):
        raise RuntimeError("commit inconnu")
    if not principale:  # l'index seul (`index`)
        graphe.de(tete)
        return
    base = _departs[principale, tete] = portee.depart(principale, tete)
    if (base, tete) not in _faits:
        vu = _faits[base, tete] = portee.mesurer(graphe.de(tete), base, portee.changes(base, tete))
        _retenir(tete, vu["controles"])


def _retenir(tete, controles):
    try:
        if a_la_main.retenir(tete, controles):
            for dire in prevenir:
                dire()
    except OSError as exc:  # l'état ne s'écrit pas : ce que touche la PR se lit quand même
        commun.dire(f"contrôles à la main, pas gardés : {type(exc).__name__}")


def _travailler():
    while True:
        with _signal:
            if not _file:
                _fil["vivant"] = False
                return
            cle = _file[0]
        try:
            _mesurer(*cle)
        except (RuntimeError, OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
            commun.dire(f"impact de {cle[1][:12]} : {type(exc).__name__} : {str(exc)[:200]}")
            _rates[cle] = time.monotonic()
        except BaseException:  # imprévu : le journal le montre en entier, et la file ne reste pas bloquée derrière lui
            _rates[cle] = time.monotonic()
            with _signal:
                _file.remove(cle)
                _fil["vivant"] = False
                _signal.notify_all()
            raise
        with _signal:
            _file.remove(cle)
            _signal.notify_all()


def _su(cle):
    """(fini, ce qu'on sait) : (True, None) quand le calcul a échoué il y a peu."""
    if not cle[0] and graphe.pret(cle[1]):
        return True, None
    base = _departs.get(cle)
    fait = base and _faits.get((base, cle[1]))
    if fait:
        return True, fait
    return time.monotonic() - _rates.get(cle, -REESSAI) < REESSAI, None


def demander(tetes, patience=0.0, devant=False):
    """{tête: (fini, ce qu'elle touche)}, en attendant au plus `patience` secondes ce qui manque. `devant` : quelqu'un regarde, elle passe d'abord."""
    principale = arbre.tete()
    return {tete: su for (_, tete), su in _attendre([(principale, tete) for tete in tetes], patience, devant).items()}


def index(tete, patience=0.0):
    """L'index de ce commit, pour qui explore ; None : il se bâtit encore. Lève `RuntimeError` s'il ne peut pas l'être."""
    cle = "", tete
    if not graphe.pret(tete) and not _attendre([cle], patience, True)[cle][0]:
        return None
    if not graphe.pret(tete) and cle in _rates:
        raise RuntimeError("index : un essai vient d'échouer")
    return graphe.de(tete)


def _attendre(cles, patience, devant):
    """{clé: (fini, ce qu'on en sait)} : met en file ce qui manque."""
    fin = time.monotonic() + patience
    with _signal:
        manquent = [cle for cle in cles if not _su(cle)[0]]
        for cle in manquent:
            if devant and cle in _file[1:]:
                _file.remove(cle)
            if cle not in _file and len(_file) < FILE_MAX:
                _file.insert(1 if devant and _file else len(_file), cle)  # la première est celle qui se calcule
        if _file and not _fil["vivant"]:
            _fil["vivant"] = True
            threading.Thread(target=_travailler, daemon=True).start()
        while any(cle in _file for cle in manquent) and (reste := fin - time.monotonic()) > 0:
            _signal.wait(reste)
        return {cle: _su(cle) for cle in cles}
