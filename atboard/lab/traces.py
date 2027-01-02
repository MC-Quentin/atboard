"""Les traces entières de Chrome, telles qu'il les écrit : ce que lit l'afficheur (lab/afficheur.py). Rien n'en est résumé ni réécrit ici.

Une trace porte les adresses de l'app et les noms de ses fonctions : elle reste dans l'état de l'installation (0600), au propriétaire seul. Un fichier
abîmé ou coupé en route est refusé ; une trace que Chrome dit incomplète est gardée, et le dit partout où elle se montre."""

import contextlib
import gzip
import os
import re
import time
import zlib

from atboard.lab import noms, releves
from atboard.socle import commun

PLACE = 500 << 20  # ce que toutes ensemble peuvent peser : une vingtaine des plus lourdes, des centaines de courtes. Au-delà, les plus anciennes s'en vont
REFERENCES = PLACE // 2  # celles que le propriétaire ou un agent garde : elles ne s'effacent jamais seules, et laissent la moitié de la place aux autres
OCTETS = 24 << 20  # compressée : ce que nginx laisse passer par la porte des fichiers joints, un peu de marge en moins
DEPLIEE = 1 << 30  # au-delà, aucun navigateur ne la lirait
PERDUE = 86400  # secondes : une trace qui arrivait, et qu'un service arrêté a laissée en route
BLANCS = b" \t\r\n\x00"
# Ce qu'une fiche dit toujours des conditions (lab/fiches.py) ; vide ou None : on ne le sait pas.
CONDITIONS = {"tache": "", "version": "", "commit": None, "branche": None, "modifie": False, "dite": False, "machine": "", "navigateur": "", "carte": "", "duree": None, "scenario": "",
              "reduite": None, "ralenti": "", "reference": False}  # fmt: skip
ANCIENNE = re.compile(r"(.+) \(([0-9a-f]{8})\)")  # « ma-tache (1a2b3c4d) » : ce que disait la fiche d'une version d'avant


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
    """Ce fichier, déplacé chez les traces : ce qu'une liste en dit. `coupee` : Chrome dit qu'il en manque. `plus` : ce qu'on sait de ses conditions."""
    _compresser(ici)
    if os.path.getsize(ici) > OCTETS:
        raise Illisible(f"plus de {OCTETS >> 20} Mo compressée : enregistre moins longtemps")
    deplie, ident = _verifier(ici), releves.neuf()
    dit = {"id": ident, "nom": noms.nettoyer(nom, 60) or "trace", "origine": origine, "octets": os.path.getsize(ici), "deplie": deplie, "coupee": bool(coupee), "t": int(os.path.getmtime(ici)), **CONDITIONS, **plus}
    os.chmod(ici, 0o600)
    os.replace(ici, _chemin(ident, "json.gz"))
    commun.ecrire_json(_chemin(ident, "fiche"), dit, mode=0o600)
    _faire_place(ident)
    return dit


def _faire_place(ident):
    """Efface les plus anciennes tant que toutes ensemble dépassent la place ; ni celle-ci, ni les références."""
    vues = liste()
    reste = PLACE - sum(x["octets"] for x in vues if x["reference"] or x["id"] == ident)
    for x in vues:
        if x["reference"] or x["id"] == ident:
            continue
        reste -= x["octets"]
        if reste < 0:
            effacer(x["id"])


def completer(ident, **plus):
    """La fiche de cette trace, avec cela en plus."""
    dit = {**trouver(ident), **plus}
    commun.ecrire_json(_chemin(ident, "fiche"), dit, mode=0o600)
    return dit


def garder(ident, oui):
    """La prend pour référence, ou non : une référence ne s'efface que si on le demande."""
    dit = trouver(ident)
    if oui and not dit["reference"] and dit["octets"] + sum(x["octets"] for x in liste() if x["reference"]) > REFERENCES:
        raise RuntimeError(f"les références tiennent déjà leur place ({REFERENCES >> 20} Mo) : libères-en une d'abord")
    return completer(dit["id"], reference=oui)


def _a_jour(dit):
    """Une fiche, telle qu'on l'écrit aujourd'hui."""
    if "commit" not in dit and (vu := ANCIENNE.fullmatch(str(dit.get("version") or ""))):
        dit = {**dit, "version": vu[1], "commit": vu[2]}
    return {**CONDITIONS, **dit}


def _arrivee(fiche):
    """Quand la trace de cette fiche a été écrite : la fiche, elle, peut changer ensuite."""
    with contextlib.suppress(FileNotFoundError):
        return os.stat(fiche.removesuffix("fiche") + "json.gz").st_mtime_ns
    return 0


def liste():
    """Les fiches, la plus récente en tête."""
    vues = [e for e in os.scandir(dossier()) if e.name.endswith(".fiche")]
    return [_a_jour(dit) for e in sorted(vues, key=lambda e: (e.name[:15], _arrivee(e.path)), reverse=True) if (dit := commun.lire_json(e.path)).get("id")]


def trouver(voulue):
    """La fiche de cette trace ; « dernier » : la plus récente ; « reference » : la dernière gardée pour telle."""
    vues = liste()
    if voulue == releves.REFERENCE and not (vues := [x for x in vues if x["reference"]]):
        raise RuntimeError("aucune trace n'est gardée pour référence : atboard lab trace reference <trace>")
    dit = vues[0] if vues and voulue in ("", releves.DERNIER, releves.REFERENCE) else next((x for x in vues if x["id"] == voulue), None)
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
