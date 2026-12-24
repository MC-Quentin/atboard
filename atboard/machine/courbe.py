"""La charge de la machine sur 24 heures : un point toutes les cinq minutes, pour le graphique de la page.

`/traitements.json?courbe=1` la rend seule : la page la demande une fois par minute, l'état du moment toutes les quelques secondes.
Le processeur est une moyenne entre deux points, pas un instant : un pic entre deux regards compte pour ce qu'il a duré."""

import json
import threading
import time

from atboard.machine import mesure
from atboard.socle import commun, reglages

PAS = 300
POINTS = 24 * 3600 // PAS
ASSEZ = 500  # tics (centièmes de seconde, tous cœurs confondus) : en dessous, une moyenne ne dit rien

_points = {}  # {rang du pas depuis 1970: [processeur, mémoire]}, en pour cent
_compteurs = {"avant": (0, 0)}  # ceux du dernier point
_verrou = threading.Lock()


def compteurs(texte):
    """(occupé, total) depuis le démarrage, en tics : la première ligne de /proc/stat. Attendre un disque n'est pas travailler."""
    tics = [mesure.entier(x) or 0 for x in texte.partition("\n")[0].split()[1:9]]
    return (sum(tics) - sum(tics[3:5]), sum(tics)) if len(tics) >= 5 else (0, 0)


def _maintenant():
    """([processeur depuis le dernier point, mémoire prise], compteurs) ; None : pas assez de recul, ou illisible."""
    lus, avant, m = compteurs(commun.lire("/proc/stat")), _compteurs["avant"], mesure.machine()
    occupe, total = lus[0] - avant[0], lus[1] - avant[1]
    processeur = min(100, max(0, round(100 * occupe / total))) if avant[1] and total >= ASSEZ else None
    return [processeur, round(100 * (1 - m["dispo_mo"] / m["memoire_mo"])) if m["memoire_mo"] else None], lus


def noter(now=None):
    """Un point de plus, gardé sur disque : une mise à jour de l'outil relance ce service, elle n'efface pas la journée."""
    rang = round((now or time.time()) / PAS)
    with _verrou:
        _points[rang], _compteurs["avant"] = _maintenant()
        for vieux in [r for r in _points if r <= rang - POINTS]:
            del _points[vieux]
        garde = json.dumps(sorted([r, *p] for r, p in _points.items()), separators=(",", ":"))
    try:
        commun.ecrire(reglages.CHARGE, garde)
    except OSError as exc:
        commun.dire(f"courbe de la charge : {exc}")


def reprendre():
    """Ce que le service avait noté avant de s'arrêter. Un fichier abîmé : la courbe repart de rien."""
    try:
        lus = {int(r): [p, m] for r, p, m in json.loads(commun.lire(reglages.CHARGE) or "[]") if all(x is None or 0 <= x <= 100 for x in (p, m))}
    except (ValueError, TypeError):
        lus = {}
    with _verrou:
        _points.clear()
        _points.update(lus)
        _compteurs["avant"] = compteurs(commun.lire("/proc/stat"))


def lire(now=None):
    """`fin` : l'heure du dernier pas ; `processeur` et `memoire` : une valeur par pas, la plus ancienne d'abord, null quand le service
    ne tournait pas ; `maintenant` : [processeur, mémoire] depuis ce dernier pas."""
    rang = int((now or time.time()) // PAS)
    with _verrou:
        vus, (ici, _) = [_points.get(r, (None, None)) for r in range(rang - POINTS + 1, rang + 1)], _maintenant()
    return {"pas": PAS, "fin": rang * PAS, "processeur": [p for p, _ in vus], "memoire": [m for _, m in vus], "maintenant": ici}


def veiller():
    reprendre()
    while True:
        time.sleep(PAS - time.time() % PAS)
        try:
            noter()
        except Exception as exc:  # noqa: BLE001  un point manque, les suivants viendront
            commun.dire(f"courbe de la charge : {type(exc).__name__} : {exc}")
