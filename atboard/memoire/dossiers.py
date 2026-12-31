"""Les dossiers où sont les notes : ceux que le propriétaire a choisis dans la page, sinon ceux qui portent un nom d'usage dans ce dépôt.

Un dossier choisi est un nom, cherché dans la liste des fichiers que git connaît sur la branche principale (arbre.py) : il ne s'ouvre pas, et
ne peut rien montrer d'autre que ce dépôt. Le choix tient dans l'état de l'installation (etat.py)."""

import posixpath
from collections import Counter

from atboard.memoire import etat
from atboard.socle import reglages

USUELS = ("memory", "memoire", "mémoire", ".claude/memory", "docs", "doc", "documentation", "notes", "wiki", "adr", "decisions")
TOUT = "."  # le dépôt entier
CHOIX_MAX, LONGUEUR, OFFERTS, ETAGES = 20, 200, 40, 3


def est_note(chemin):
    return chemin.lower().endswith(".md")


def dans(chemin, ou):
    return any(dossier == TOUT or chemin.startswith(dossier + "/") for dossier in ou)


def _comptes(chemins):
    """{dossier: ses notes, sous-dossiers compris}."""
    compte = Counter()
    for chemin in chemins:
        if est_note(chemin):
            etages = chemin.split("/")[:-1]
            compte.update("/".join(etages[:n]) for n in range(1, len(etages) + 1))
    return compte


def deduire(chemins):
    """Ceux d'usage qui ont au moins une note, sous le nom exact qu'ils ont ici."""
    presents = sorted(_comptes(chemins))
    return tuple(d for usuel in USUELS for d in presents if d.casefold() == usuel)


def offerts(chemins):
    """[{dossier, notes}] : de quoi choisir au doigt, sans rien taper."""
    compte = {d: n for d, n in _comptes(chemins).items() if d.count("/") < ETAGES}
    return [{"dossier": d, "notes": compte[d]} for d in sorted(sorted(compte, key=lambda d: (-compte[d], d))[:OFFERTS])]


def propre(voulu):
    """Ce dossier, écrit d'une seule façon ; ValueError s'il ne peut pas être dans le dépôt."""
    dit = voulu.strip() if isinstance(voulu, str) else ""
    if not dit or len(dit) > LONGUEUR or not dit.isprintable() or "\\" in dit:
        raise ValueError("un dossier s'écrit depuis la racine du dépôt, comme « docs/notes »")
    dossier = posixpath.normpath(dit)
    if dossier.startswith("/") or dossier.split("/")[0] == "..":
        raise ValueError(f"« {dit[:60]} » est hors du dépôt")
    return dossier


def choisis():
    """Ceux que la page a réglés, ou None : à déduire. Un fichier abîmé ne choisit rien."""
    try:
        return tuple(dict.fromkeys(propre(x) for x in etat.lire("dossiers", list)[:CHOIX_MAX])) or None
    except ValueError:
        return None


def regler(voulus, chemins):
    """Garde ces dossiers ; None rend la main à ceux d'usage. ValueError : pourquoi pas."""
    if voulus is not None and (not isinstance(voulus, list) or not voulus):
        raise ValueError("choisis au moins un dossier")
    if voulus is not None and len(voulus) > CHOIX_MAX:
        raise ValueError(f"{CHOIX_MAX} dossiers au plus")
    dossiers = list(dict.fromkeys(propre(x) for x in voulus or ()))
    compte = _comptes(chemins)
    for dossier in dossiers:
        if dossier != TOUT and not compte[dossier]:
            raise ValueError(f"« {dossier} » n'a aucune note sur {reglages.BRANCHE}")
    etat.changer(lambda dit: dit.update(dossiers=dossiers))
