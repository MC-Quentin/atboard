"""La place que prend le Lab, et son plafond : relevés, profils et sessions ont chacun leur nombre (docs/lab.md) ; tous ensemble, `PLAFOND`. Passé
lui, les plus vieux s'en vont, d'où qu'ils viennent. Jamais un relevé pris pour référence, ni ce qui vient de se ranger.

Ce fichier ne connaît que des noms de fichiers : ceux qui rangent l'appellent, il ne dépend d'aucun d'eux."""

import contextlib
import os
import re
import time

from atboard.socle import commun, reglages

PLAFOND = 60_000_000  # octets
REPRISE = 0.9  # de ce plafond, une fois le ménage fait : il ne repasse pas à chaque relevé
VIEUX = 30  # jours
SORTES = ("sessions", "profils", "releves")
ID_RE = re.compile(r"^(\d{8}-\d{6}-[0-9a-f]{4})\.")


def _dossier():
    return reglages.STATE + "/lab"


def _taille():
    return sum(os.lstat(f"{ou}/{nom}").st_size for ou, _, noms in os.walk(_dossier()) for nom in noms if os.path.exists(f"{ou}/{nom}"))


def _gardes():
    """{(sorte, identifiant): [(chemin, octets)]} de tout ce qui peut s'effacer."""
    references, vus = set(commun.lire_json(f"{_dossier()}/references.json").values()), {}
    for sorte in SORTES:
        with contextlib.suppress(FileNotFoundError):
            for e in os.scandir(f"{_dossier()}/{sorte}"):
                if (m := ID_RE.match(e.name)) and not (sorte == "releves" and m[1] in references):
                    with contextlib.suppress(FileNotFoundError):
                        vus.setdefault((sorte, m[1]), []).append((e.path, e.stat().st_size))
    return vus


def _effacer(fichiers):
    for chemin, _ in fichiers:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(chemin)
    return sum(octets for _, octets in fichiers)


def tenir(neuf=""):
    """Sous le plafond. `neuf` : ce qui vient de se ranger, qui reste. Rend ce qui est parti."""
    place, partis = _taille(), []
    if place <= PLAFOND:
        return partis
    for (sorte, ident), fichiers in sorted(_gardes().items(), key=lambda x: x[0][1]):
        if place <= REPRISE * PLAFOND:
            break
        if ident != neuf:
            place -= _effacer(fichiers)
            partis.append((sorte, ident))
    return partis


def place():
    """Ce que tout cela occupe, tel que la page et le terminal le montrent."""
    combien = {sorte: 0 for sorte in SORTES}
    for sorte, _ in _gardes():
        combien[sorte] += 1
    octets = _taille()
    mo = lambda x: f"{x / 1e6:.1f}".replace(".", ",").removesuffix(",0")  # noqa: E731
    return {"octets": octets, "plafond": PLAFOND, "dit": f"{mo(octets)}\u00a0Mo sur {mo(PLAFOND)} au plus", "effacables": sum(combien.values()), **combien}


def vider(tout=False, sauf=()):
    """Efface ce qui a plus de `VIEUX` jours, ou tout. Les références restent, et `sauf` : une session qui s'enregistre. Rend combien."""
    limite = time.strftime("%Y%m%d-%H%M%S", time.gmtime(time.time() - 86400 * VIEUX))
    vus = [(ident, fichiers) for (_, ident), fichiers in _gardes().items() if ident not in sauf and (tout or ident < limite)]
    for _, fichiers in vus:
        _effacer(fichiers)
    return len(vus)
