"""Retrouver une tâche : par son nom, sa branche, son n° de PR, ou le dossier où l'on est."""

import os

from atboard.pr import github
from atboard.socle import commun, depot, reglages


def task_here(name=None):
    """Le worktree de cette tâche, sinon de celle du dossier courant."""
    here = os.path.realpath(os.getcwd()) + "/"
    wt = find_task(name) if name else next((w for w in depot.worktrees() if here.startswith(os.path.realpath(w["chemin"]) + "/")), None)
    if not wt or "nom" not in wt:
        commun.die("aucune tâche ici : --tache <nom>.")
    return wt


def find_task(arg):
    """Un worktree de tâche par nom, nom partiel, branche ou numéro de PR."""
    arg = arg.lstrip("#")
    wts = depot.worktrees()
    if arg.isdigit():
        for branch, pr in github.prs().items():
            if str(pr["number"]) == arg:
                return next((w for w in wts if w["branche"] == branch), {"pr": pr, "branche": branch})
        commun.die(f"PR #{arg} introuvable.")
    exact = [w for w in wts if w["nom"] == arg or w["branche"] in (arg, f"tache/{arg}")]
    if exact:
        return exact[0]
    partial = [w for w in wts if arg in w["nom"]]
    if len(partial) == 1:
        return partial[0]
    if partial:
        commun.die(f"« {arg} » désigne plusieurs tâches : {', '.join(w['nom'] for w in partial)}.")
    commun.die(f"aucune tâche « {arg} » ({reglages.NOM} taches).")
