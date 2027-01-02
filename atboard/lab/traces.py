"""Les traces entières de Chrome, telles qu'il les écrit : ce que lit l'afficheur (lab/afficheur.py). Rien n'en est résumé ni réécrit ici.

Une trace porte les adresses de l'app et les noms de ses fonctions : elle reste dans l'état de l'installation (0600), au propriétaire seul. Un fichier
abîmé ou coupé en route est refusé ; une trace que Chrome dit incomplète est gardée, et le dit partout où elle se montre."""

import contextlib
import gzip
import os
import time
import zlib

from atboard.lab import noms, releves
from atboard.socle import commun

GARDEES = 5  # les dernières : une trace pèse jusqu'à cent fois un profil résumé
OCTETS = 24 << 20  # compressée : ce que nginx laisse passer par la porte des fichiers joints, un peu de marge en moins
DEPLIEE = 1 << 30  # au-delà, aucun navigateur ne la lirait
PERDUE = 86400  # secondes : une trace qui arrivait, et qu'un service arrêté a laissée en route
BLANCS = b" \t\r\n\x00"


class Illisible(RuntimeError):
    """Ce fichier n'est pas une trace entière."""


def dossier():
    ici = releves.dossier() + "/traces"
    os.makedirs(ici, mode=0o700, exist_ok=True)
    return ici


def _chemin(ident, suite):
    if not releves.ID_RE.match(ident or ""):
        raise RuntimeError("cette trace n'existe pas")
    return f"{dossier()}/{ident}.{suite}"


def chemin(ident):
    """Le fichier compressé de cette trace ; RuntimeError si elle n'est pas là."""
    ici = _chemin(ident, "json.gz")
    if not os.path.isfile(ici):
        raise RuntimeError("cette trace n'existe pas, ou plus")
    return ici


def _verifier(ici):
    """La taille dépliée de ce fichier, lu jusqu'au bout sans le garder en mémoire. Illisible s'il est coupé : mieux vaut le savoir que lire une moitié."""
    poids, debut, fin = 0, b"", b""
    try:
        with gzip.open(ici, "rb") as f:
            while lu := f.read(1 << 20):
                poids += len(lu)
                debut = debut or lu.lstrip(BLANCS + b"\xef\xbb\xbf")[:1]
                fin = lu.rstrip(BLANCS)[-1:] or fin
                if poids > DEPLIEE:
                    raise Illisible(f"plus de {DEPLIEE >> 30} Go une fois dépliée : enregistre moins longtemps")
    except (OSError, EOFError, zlib.error):
        raise Illisible("fichier abîmé ou coupé en route") from None
    if (debut, fin) not in ((b"{", b"}"), (b"[", b"]")):
        raise Illisible("ce n'est pas une trace de Chrome (.json ou .json.gz), ou sa fin manque")
    return poids


def _compresser(ici):
    """Le même fichier, compressé s'il ne l'était pas : l'onglet Performances écrit l'un ou l'autre."""
    with open(ici, "rb") as f:
        if f.read(2) == b"\x1f\x8b":
            return
        f.seek(0)
        with gzip.open(ici + ".gz", "wb", compresslevel=6) as vers:
            while lu := f.read(1 << 20):
                vers.write(lu)
    os.replace(ici + ".gz", ici)


def ranger(ici, nom, origine, coupee=False, **plus):
    """Ce fichier, déplacé chez les traces : ce qu'une liste en dit. `coupee` : Chrome dit qu'il en manque. `plus` : d'où elle vient (tâche, version, carte)."""
    _compresser(ici)
    if os.path.getsize(ici) > OCTETS:
        raise Illisible(f"plus de {OCTETS >> 20} Mo compressée : enregistre moins longtemps")
    deplie, ident = _verifier(ici), releves.neuf()
    dit = {"id": ident, "nom": noms.nettoyer(nom, 60) or "trace", "origine": origine, "octets": os.path.getsize(ici), "deplie": deplie, "coupee": bool(coupee), "t": int(os.path.getmtime(ici)), **plus}
    os.chmod(ici, 0o600)
    os.replace(ici, _chemin(ident, "json.gz"))
    commun.ecrire_json(_chemin(ident, "fiche"), dit, mode=0o600)
    for ancienne in [x for x in liste() if x["id"] != ident][GARDEES - 1:]:
        effacer(ancienne["id"])
    return dit


def liste():
    """Les fiches, la plus récente en tête."""
    vues = [e for e in os.scandir(dossier()) if e.name.endswith(".fiche")]
    return [dit for e in sorted(vues, key=lambda e: (e.name[:15], e.stat().st_mtime_ns), reverse=True) if (dit := commun.lire_json(e.path))]


def trouver(voulue):
    """La fiche de cette trace ; « dernier » : la plus récente."""
    vues = liste()
    dit = vues[0] if vues and voulue in ("", releves.DERNIER) else next((x for x in vues if x["id"] == voulue), None)
    if not dit:
        raise RuntimeError("aucune trace" + (f" de ce nom : {voulue[:40]}" if vues else " pour l'instant"))
    return dit


def effacer(ident):
    for suite in ("json.gz", "fiche"):
        with contextlib.suppress(FileNotFoundError):
            os.unlink(_chemin(ident, suite))


def neuf():
    """Où écrire une trace qui arrive, à côté des autres ; à `jeter` ensuite, qu'elle ait été rangée ou non. Ce qu'un arrêt a laissé en route s'en va ici."""
    for e in os.scandir(dossier()):
        if e.name.startswith("recue-"):
            with contextlib.suppress(FileNotFoundError):
                if time.time() - e.stat().st_mtime > PERDUE:
                    os.unlink(e.path)
    return f"{dossier()}/recue-{releves.neuf()}"


def jeter(ici):
    for reste in (ici, ici + ".gz"):
        with contextlib.suppress(FileNotFoundError):
            os.unlink(reste)
