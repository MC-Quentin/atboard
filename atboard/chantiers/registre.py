"""Les chantiers et leurs tâches. Le lien n'est écrit qu'ici, dans le chantier : la fiche d'une tâche s'efface avec son worktree, pas lui.

    {"chantier": {"nom", "cree", "range": quand, ou None, "taches": [nom, …]}, "points": […]}      le reste est la fiche (contexte/fiche.py)"""

import os
import shutil
import time

from atboard.contexte import fiche
from atboard.socle import commun, reglages

NOM = (3, 60)  # caractères du nom d'un chantier
NOMBRE, TACHES = 60, 300  # chantiers gardés ; tâches de l'un d'eux


def cle(ident):
    """Le nom sous lequel la fiche d'un chantier se lit et se corrige (contexte/fiche.py)."""
    return fiche.CHANTIER + ident


def _racine():
    return f"{reglages.CONTEXTES}/{fiche.CHANTIERS}" if reglages.CONTEXTES else ""


def lire(ident):
    """{id, nom, cree, range, taches, points} de ce chantier, ou None."""
    dossier = fiche.dossier(cle(ident or ""))
    lue = fiche.lire(cle(ident)) if dossier and os.path.isdir(dossier) else {}
    dit = lue.get("chantier")
    if not isinstance(dit, dict) or not dit.get("nom"):
        return None
    return {"id": ident, "nom": dit["nom"], "cree": dit.get("cree") or 0, "range": dit.get("range"),
            "taches": [t for t in dit.get("taches") or [] if isinstance(t, str)], "points": lue["points"]}  # fmt: skip


def lister():
    """Tous : ceux en cours d'abord, le dernier créé en tête."""
    try:
        noms = [e.name for e in os.scandir(_racine()) if e.is_dir()] if _racine() else []
    except OSError:
        return []
    return sorted(filter(None, map(lire, noms)), key=lambda c: (bool(c["range"]), -c["cree"]))


def nom_propre(dit):
    """Ce nom, mis au propre ; ValueError s'il ne peut pas servir."""
    nom = " ".join(str(dit or "").split())
    if not NOM[0] <= len(nom) <= NOM[1]:
        raise ValueError(f"un nom de chantier a de {NOM[0]} à {NOM[1]} caractères")
    return nom


def trouver(dit):
    """Le chantier de ce nom, à la casse près, ou de cet identifiant ; None."""
    voulu = " ".join(str(dit or "").split()).casefold()
    tous = lister() if voulu else []
    return next((c for c in tous if c["nom"].casefold() == voulu), None) or next((c for c in tous if c["id"] == voulu), None)


def _tenir():
    """Un seul à la fois change les liens : une tâche n'est jamais dans deux chantiers."""
    if not _racine():
        raise ValueError("les chantiers ne se gardent pas ici")
    for chemin in (reglages.CONTEXTES, _racine()):
        os.makedirs(chemin, mode=0o700, exist_ok=True)
    return commun.verrou(_racine())


def _changer(ident, **neuf):
    fiche.changer(cle(ident), lambda f: f.update(chantier={**(f.get("chantier") or {}), **neuf}))


def _creer(nom):
    if len(lister()) >= NOMBRE:
        raise ValueError(f"{NOMBRE} chantiers au plus : retire ceux qui ne servent plus")
    base = ident = commun.slug(nom)
    n = 1
    while os.path.lexists(f"{_racine()}/{ident}"):
        n += 1
        ident = f"{base}-{n}"
    _changer(ident, nom=nom, cree=time.time(), range=None, taches=[])
    return lire(ident)


def ouvrir(dit):
    """Le chantier de ce nom : celui qui existe, ressorti s'il était rangé, sinon un neuf."""
    nom = nom_propre(dit)
    with _tenir():
        deja = trouver(nom)
        if deja and deja["range"]:
            _changer(deja["id"], range=None)
        return lire(deja["id"]) if deja else _creer(nom)


def _connu(ident):
    chantier = lire(ident)
    if not chantier:
        raise ValueError("chantier inconnu")
    return chantier


def renommer(ident, dit):
    nom = nom_propre(dit)
    with _tenir():
        _connu(ident)
        autre = trouver(nom)
        if autre and autre["id"] != ident:
            raise ValueError(f"« {autre['nom']} » existe déjà")
        _changer(ident, nom=nom)


def ranger(ident, voulu=True):
    """Rangé : il ne se propose plus, et se relit. Celui qui n'a ni tâche ni point n'a rien à relire : il s'en va. Vrai s'il est encore là."""
    with _tenir():
        chantier = _connu(ident)
        if voulu and not chantier["taches"] and not chantier["points"]:
            shutil.rmtree(fiche.dossier(cle(ident)), ignore_errors=True)
            return False
        _changer(ident, range=time.time() if voulu else None)
        return True


def rattacher(tache, ident):
    """Cette tâche est de ce chantier, et d'aucun autre ; « » : d'aucun."""
    if not reglages.NAME_RE.match(tache or ""):
        raise ValueError("tâche inconnue")
    with _tenir():
        if ident and len(_connu(ident)["taches"]) >= TACHES:
            raise ValueError(f"{TACHES} tâches au plus dans un chantier")
        for c in lister():
            if (tache in c["taches"]) != (c["id"] == ident):
                autres = [t for t in c["taches"] if t != tache]
                _changer(c["id"], taches=[*autres, tache] if c["id"] == ident else autres)


def de(tache):
    """Le chantier de cette tâche, ou None."""
    return next((c for c in lister() if tache in c["taches"]), None)
