"""Ce qu'un service qui dure garde en mémoire : une réponse lente (GitHub, l'historique) quelques secondes, et `Recents`."""

import threading
import time

_cache = {}
_cache_lock = threading.Lock()


class Recents(dict):
    """Ce qu'on sait des derniers journaux lus, sans jamais le garder pour toujours : au-delà de `combien`, le plus anciennement écrit
    s'oublie, et se relira s'il ressert. Un service vit des semaines ; les conversations, elles, s'ajoutent sans fin. Seule
    `d[cle] = …` borne : ni `setdefault`, ni `update`."""

    def __init__(self, combien=200):
        super().__init__()
        self.combien, self._verrou = combien, threading.Lock()

    def __setitem__(self, cle, valeur):
        with self._verrou:
            self.pop(cle, None)  # réécrit, il redevient le plus récent
            super().__setitem__(cle, valeur)
            while len(self) > self.combien:
                del self[next(iter(self))]


def cached(key, ttl, compute):
    """`ttl` : des secondes, ou la fonction qui les dit d'après la réponse (elle n'est pas toujours bonne aussi longtemps)."""
    now = time.monotonic()
    with _cache_lock:
        hit = _cache.get(key)
        if hit and hit[1] > now:
            return hit[0]
    value = compute()
    with _cache_lock:
        for old in [k for k, (_, end) in _cache.items() if end < now]:  # clés datées d'un commit : jamais relues
            del _cache[old]
        _cache[key] = (value, now + (ttl(value) if callable(ttl) else ttl))
    return value


def vider():
    """Tout redemander : un geste qui engage ne se décide pas sur une réponse gardée."""
    with _cache_lock:
        _cache.clear()


def oublier(key):
    with _cache_lock:
        _cache.pop(key, None)
