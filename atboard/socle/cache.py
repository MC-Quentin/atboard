"""Une réponse lente (GitHub, l'historique) gardée quelques secondes pour la page."""

import threading
import time

_cache = {}
_cache_lock = threading.Lock()


def cached(key, ttl, compute):
    now = time.monotonic()
    with _cache_lock:
        hit = _cache.get(key)
        if hit and hit[1] > now:
            return hit[0]
    value = compute()
    with _cache_lock:
        for old in [k for k, (_, end) in _cache.items() if end < now]:  # clés datées d'un commit : jamais relues
            del _cache[old]
        _cache[key] = (value, now + ttl)
    return value


def oublier(key):
    with _cache_lock:
        _cache.pop(key, None)
