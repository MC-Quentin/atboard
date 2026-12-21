"""« Installer » : le geste du propriétaire, porté dans une unité à part qui survit au redémarrage de cette page.

Pour un projet dont le dépôt décrit l'installation de l'outil (`reglages.OUTIL_INSTALLE`) ; sinon il n'y a rien à installer d'ici."""

import time

from atboard.outil import installer, version
from atboard.socle import reglages
from atboard.versions import lancer


def demander(pr=None):
    """None, ou pourquoi l'installation n'est pas partie. Hors de la tranche des agents (`reglages.SLICE`) : elle n'attend
    pas les agents freinés."""
    if not reglages.OUTIL_INSTALLE:
        return "le dépôt du projet ne décrit pas l'installation de l'outil : rien à installer d'ici"
    version.noter("demandee", pr=pr)
    err = lancer.in_unit(f"{installer.UNITE}-{time.time_ns() // 1_000_000}", "installer", *([f"--pr={pr}"] if pr else []), tranche="system.slice")
    if err:
        version.noter("echec", pr=pr, raison=f"elle n'est pas partie : {err}")
    return err
