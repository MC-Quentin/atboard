"""Un geste long que la page lance dans une unité à part : où il en est, et s'il vit encore.

Sa fiche (`<nom>.json`, dans l'état de l'installation) dit ce qu'il fait et comment il a fini. Un verrou (`<nom>.lock`), que son processus
tient d'un bout à l'autre, dit s'il est en vie : coupé en route, il ne reste pas « en cours » pour toujours."""

import contextlib
import fcntl
import os
import time

from atboard.socle import commun, reglages

DEPART = 30  # s laissées à l'unité demandée pour prendre le verrou


class Occupe(Exception):
    """Un autre processus fait déjà ce geste."""


class Geste:
    def __init__(self, nom, cible):
        self.nom, self.cible = nom, cible  # cible : le mot de la fiche qui dit sur quoi il porte (« projet », « version »)

    def _chemin(self, suffixe):
        return f"{reglages.STATE}/{self.nom}.{suffixe}"

    def noter(self, etat, sur, raison=None):
        """« en_cours », « ok » ou « echec » (avec sa raison)."""
        commun.ecrire_json(self._chemin("json"), {"etat": etat, self.cible: sur, "raison": raison, "t": int(time.time())})

    def _tenu(self):
        try:
            with open(self._chemin("lock")) as f:
                fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        except OSError:
            pass
        return False

    def dernier(self):
        """Sa fiche, ou None s'il n'a jamais servi. « en_cours » alors que plus personne ne tient le verrou : il est mort."""
        vu = commun.lire_json(self._chemin("json"))
        if not vu.get("etat"):
            return None
        if vu["etat"] == "en_cours" and time.time() - (vu.get("t") or 0) > DEPART and not self._tenu():
            return {**vu, "etat": "echec", "raison": "le geste s'est interrompu : relance-le"}
        return vu

    def en_cours(self):
        vu = self.dernier()
        return bool(vu) and vu["etat"] == "en_cours"

    @contextlib.contextmanager
    def tenir(self):
        """(le processus qui le fait) Un seul à la fois : lève `Occupe`."""
        os.makedirs(reglages.STATE, mode=0o755, exist_ok=True)
        with open(self._chemin("lock"), "w") as f:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise Occupe from None
            yield
