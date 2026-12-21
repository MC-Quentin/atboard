"""Les données de la page, gardées entre deux calculs."""

import threading

_payload = {"body": None, "at": 0.0, "busy": False}
_payload_lock = threading.Lock()


def expire_payload():
    """Une action vient de changer ce que la page montre : la prochaine demande recalcule."""
    with _payload_lock:
        _payload["at"] = 0.0
