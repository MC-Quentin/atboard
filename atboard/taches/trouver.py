"""Retrouver une tâche : par son nom, sa branche, son n° de PR, ou le dossier où l'on est."""

import os

from atboard.contexte import archives
from atboard.pr import github
from atboard.socle import commun, depot, reglages
from atboard.taches import registre


def task_here(name=None):
    """Le worktree de cette tâche, sinon de celle du dossier courant."""
    here = os.path.realpath(os.getcwd()) + "/"
    wt = find_task(name) if name else next((w for w in depot.worktrees() if here.startswith(os.path.realpath(w["chemin"]) + "/")), None)
    if not wt or "nom" not in wt:
        commun.die("aucune tâche ici : --tache <nom>.")
    return wt


def pr_de(nom, branche, prs=None):
    """La PR de cette tâche : celle de sa branche, sinon celle qu'elle a rejointe (taches/rejoindre.py) ; None si elle n'en a pas.
    `prs` : celles qu'on connaît déjà, par branche ; sinon elles se demandent."""
    prs = github.prs() if prs is None else prs
    rejointe = registre.reg_read(nom).get("rejointe") or {}
    return prs.get(branche) or next((pr for pr in prs.values() if pr["number"] == rejointe.get("numero")), None)


def pr_fusionnee(tete):
    """La PR fusionnée dont ce commit est la tête : l'agent a fini son travail sur une autre branche que la sienne. None s'il n'y en a pas."""
    return next((pr for pr in github.prs().values() if pr["state"] == "MERGED" and tete and pr.get("headRefOid") == tete), None)


def find_conversation(arg):
    """Une discussion de ce nom, sinon une tâche (`find_task`) : ce à quoi l'on écrit, que l'on ferme ou que l'on termine."""
    return next((d for d in depot.discussions() if d["nom"] == arg), None) or find_task(arg)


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
    if reglages.NAME_RE.match(arg) and archives.existe(arg):
        commun.die(f"« {arg} » est archivée : `{reglages.NOM} rouvrir {arg} --consigne \"…\"` la rouvre.")
    commun.die(f"aucune tâche « {arg} » ({reglages.NOM} taches).")
