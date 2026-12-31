"""Ce qui reste d'une tâche dont le worktree est parti : sa fiche, close, et la copie de ses échanges."""

import contextlib
import os
import shutil
import time

from atboard import conversations
from atboard.contexte import constats, fiche
from atboard.socle import cache, commun, depot, reglages

_FINIES = cache.Recents(5000)  # {nom: (date de sa fiche, ce qu'elle dit de sa fin)} : la page les redemande toutes, elles ne changent plus
TOUTES = 200 << 20  # octets de toutes les copies ensemble : au-delà, celles des tâches finies depuis le plus longtemps s'effacent. Leur fiche reste


def titre(nom, declare=None):
    """Son nom en clair : le titre qu'elle a reçu, sinon le début de sa consigne."""
    declare = commun.lire_json(f"{reglages.REGISTRE}/{nom}.json") if declare is None else declare
    return declare.get("titre") or conversations.titrer(declare.get("consigne"))[0] or nom.replace("-", " ")


def clore(nom, chemin, branche, pr=None):
    """La tâche s'en va : ses derniers échanges sont copiés, et sa fiche garde ce qui la fera retrouver (son titre, sa PR, son commit) et ce
    qui était constaté à ce moment. Rien de tout cela n'empêche jamais de retirer un worktree."""
    if not conversations.copie.dossier(nom):
        return
    try:
        conversations.copie.garder(chemin)
        declare = commun.lire_json(f"{reglages.REGISTRE}/{nom}.json")
        if discussion := bool(declare.get("discussion")):
            branche = None
        fin = {"t": time.time(), "titre": titre(nom, declare), "discussion": discussion, "branche": branche, "compte": (conversations.journal(chemin) or [declare.get("compte")])[0], "pr": pr and pr["number"],
               "commit": (declare.get("posee") or {}).get("commit"), "constats": constats.de(pr), "controles": constats.controles(pr, nom), "tete": pr and pr.get("headRefOid")}  # fmt: skip
        fiche.changer(nom, lambda f: f.update(fin=fin))
    except Exception as exc:  # noqa: BLE001  le motif peut citer la conversation : son type suffit
        commun.dire(f"contexte de {nom} pas gardé : {type(exc).__name__}")


def existe(nom):
    """Quelque chose est gardé d'une tâche de ce nom : une autre ne le prend pas, elle écrirait dans son histoire."""
    ici = conversations.copie.dossier(nom)
    return bool(ici) and os.path.isdir(ici)


def oublier(nom):
    """Une tâche qui n'est jamais partie : ce qu'on avait noté pour elle avant son départ. Jamais rien de ce qui a été dit."""
    ici = conversations.copie.dossier(nom)
    if ici and not os.path.exists(f"{ici}/echanges.jsonl") and not fiche.lire(nom).get("fin"):
        shutil.rmtree(ici, ignore_errors=True)


def _part(nom):
    """Sa fiche s'est remplie avant son départ (taches/lancement.py), et son worktree n'est peut-être pas encore là : ce n'est pas une tâche finie."""
    return time.time() - (fiche.lire(nom).get("depart") or 0) < 3600


def _noms():
    try:
        return sorted(e.name for e in os.scandir(reglages.CONTEXTES) if e.is_dir()) if reglages.CONTEXTES else []
    except OSError:
        return []


def _fin(nom):
    try:
        date = os.stat(f"{reglages.CONTEXTES}/{nom}/fiche.json").st_mtime_ns
    except OSError:
        return None
    if _FINIES.get(nom, (0,))[0] != date:
        _FINIES[nom] = date, fiche.lire(nom).get("fin")
    return _FINIES[nom][1]


def lister():
    """[{nom, titre, t, compte, pr, commit, discussion}] des tâches finies et des discussions archivées, la dernière d'abord."""
    vues = [(nom, _fin(nom)) for nom in depot.sans_worktree(reglages.CONTEXTES, reglages.WT_RACINES)] if reglages.CONTEXTES else []
    return sorted(({"nom": nom, **{k: fin.get(k) for k in ("titre", "t", "compte", "pr", "commit", "discussion")}} for nom, fin in vues if fin), key=lambda x: -x["t"])


def controles(pr):
    """Les contrôles de cette PR, tels qu'ils étaient quand sa tâche s'est finie, si elle n'a pas changé depuis ; None : pas gardés. GitHub ne redit
    pas la CI d'une PR close."""
    fins = [_fin(x["nom"]) or {} for x in lister() if x["pr"] == pr["number"]]
    return next((fin["controles"] for fin in fins if fin.get("controles") and fin.get("tete") == pr.get("headRefOid")), None)


def menage():
    """Chaque nuit : les échanges de toutes les tâches se copient, avant que leur programme n'efface ses journaux ; un worktree retiré sans
    passer par l'outil se clôt ; et l'ensemble garde sa taille."""
    for chemin in depot.dossiers().values():
        with contextlib.suppress(OSError):
            conversations.copie.garder(chemin)
    for nom in depot.sans_worktree(reglages.CONTEXTES, reglages.WT_RACINES) if reglages.CONTEXTES else ():
        chemin, fin = next((p + nom for p in reglages.WT_PREFIXES if conversations.journal(p + nom)), f"{reglages.WT_ROOT}/{nom}"), _fin(nom)
        if not fin and _part(nom):
            continue
        if not fin:
            clore(nom, chemin, f"tache/{nom}")
        elif time.time() - fin["t"] < 2 * 86400:  # un agent qui finissait sa phrase pendant qu'on retirait son worktree
            with contextlib.suppress(OSError):
                conversations.copie.garder(chemin)
    taille = lambda nom: os.path.getsize(f"{reglages.CONTEXTES}/{nom}/echanges.jsonl")  # noqa: E731
    finies, total = [x["nom"] for x in lister()], 0
    for nom in _noms():
        with contextlib.suppress(OSError):
            total += taille(nom)
    while total > TOUTES and finies:
        nom = finies.pop()
        with contextlib.suppress(OSError):
            total -= taille(nom)
            os.unlink(f"{reglages.CONTEXTES}/{nom}/echanges.jsonl")
