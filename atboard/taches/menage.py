"""Retirer les worktrees fusionnés, fermés ou vides (le minuteur du ménage, chaque nuit)."""

import os
import time

from atboard import conversations
from atboard.captures import images
from atboard.pr import github
from atboard.socle import depot, modules, reglages, systeme
from atboard.taches import depart, registre, worktrees


def cmd_menage(argv):
    really = "--oui" in argv
    procs = systeme.processes()[0]
    removed, kept = [], []
    for wt in depot.worktrees():
        path, branch, name = wt["chemin"], wt["branche"], wt["nom"]
        if systeme.session_alive(path, procs):
            kept.append(f"{name} (session active)")
            continue
        state = github.pr_state(branch) if branch else None
        dirty = worktrees.dirty_files(path)
        reg = registre.reg_read(name)
        age_h = (time.time() - os.stat(path).st_mtime) / 3600
        # Fusionnée ou fermée, la branche peut garder des commits jamais poussés : la session se ferme maintenant seule
        # après la fusion, plus rien d'autre ne les protège.
        lost = worktrees.commits_only_here(path) if state in ("MERGED", "CLOSED") and not dirty else 0
        if lost:
            kept.append(f"{name} (PR {'fusionnée' if state == 'MERGED' else 'fermée'}, {lost} commit(s) jamais poussé(s))")
            continue
        if state in ("MERGED", "CLOSED") and not dirty:
            why = f"PR {'fusionnée' if state == 'MERGED' else 'fermée'}"
        elif state is None and not dirty and depot.git("rev-list", "--count", "origin/main..HEAD", cwd=path, check=False) == "0" and age_h > 48:
            why = "vide (aucun commit, aucune modification) depuis 2 jours"
        else:
            kept.append(f"{name} ({'PR ' + {'OPEN': 'ouverte', 'MERGED': 'fusionnée', 'CLOSED': 'fermée'}.get(state, state) if state else 'pas de PR'}{', modifications non commitées' if dirty else ''})")
            continue
        if really:
            conversations.restes.balayer(path)
            worktrees.remove_worktree(path, force_branch=state in ("MERGED", "CLOSED"))
        removed.append(f"{name} — {why}")
    depot.git("worktree", "prune", check=False)
    if really:
        images.menage(reglages.WT_RACINES)
        conversations.menage_jointes(reglages.WT_RACINES)
        conversations.restes.menage(reglages.WT_RACINES)
        depart.menage()
        modules.appeler("menage")  # ce que les modules du projet gardent de leur côté
    verb = "Retiré" if really else "À retirer (à blanc ; --oui pour le faire)"
    for line in removed:
        print(f"{verb} : {line}")
    for line in kept:
        print(f"Gardé : {line}")
    if not removed and not kept:
        print("Aucun worktree de tâche.")
    return 0
