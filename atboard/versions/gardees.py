"""Les données de la page, gardées entre deux calculs."""

import threading

_payload = {"body": None, "at": 0.0, "busy": False, "vite": False, "perimee": False}  # vite : GitHub calcule encore quelque chose, se relire plus tôt
_payload_lock = threading.Lock()


def expire_payload():
    """Une action vient de changer ce que la page montre : la prochaine demande recalcule. `perimee` : un calcul parti avant elle, encore
    en route, ne passera pas pour neuf."""
    with _payload_lock:
        _payload.update(at=0.0, perimee=True)
