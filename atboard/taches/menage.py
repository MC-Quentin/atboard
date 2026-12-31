"""Retirer les worktrees fusionnés, fermés ou vides (le minuteur du ménage, chaque nuit)."""

import os
import time

from atboard import conversations
from atboard.captures import images
from atboard.contexte import archives
from atboard.pr import acquis, decider, github
from atboard.socle import ajustes, depot, modules, reglages, systeme
from atboard.taches import depart, discussions, finies, gardes, registre, trouver, worktrees


def cmd_menage(argv):
    really = "--oui" in argv
    procs = systeme.processes()[0]
    removed, kept, jours = [], [], ajustes.valeur("taches.menage")
    for wt in depot.worktrees():
        path, branch, name = wt["chemin"], wt["branche"], wt["nom"]
        if systeme.session_alive(path, procs):
            kept.append(f"{name} (session active)")
            continue
        state = (trouver.pr_de(name, branch) or {}).get("state") if branch else None
        dirty = worktrees.dirty_files(path)
        # Le dossier ne vieillit pas avec la conversation : une question posée hier dans une tâche de trois jours la garde.
        dernier = (conversations.resume(path, False) or {}).get("dernier") or 0
        muette_h = (time.time() - max(os.stat(path).st_mtime, dernier)) / 3600
        # Fusionnée ou fermée, la branche peut garder des commits jamais poussés : la session se ferme maintenant seule
        # après la fusion, plus rien d'autre ne les protège.
        lost = worktrees.commits_only_here(path) if state in ("MERGED", "CLOSED") and not dirty else 0
        if lost:
            kept.append(f"{name} (PR {'fusionnée' if state == 'MERGED' else 'fermée'}, {lost} commit(s) jamais poussé(s))")
            continue
        if state in ("MERGED", "CLOSED") and not dirty:
            why = f"PR {'fusionnée' if state == 'MERGED' else 'fermée'}"
        elif state is None and not dirty and ((finie := finies.preuve(wt, acquis.connues(github.prs().values()))) or jours and muette_h > 24 * jours and worktrees.rien_a_elle(name, path)):
            if decider.explicite(name, conversations.situation(path, False, registre.reg_read(name).get("veille"))):  # demandée telle, pas devinée
                kept.append(f"{name} (sa question attend une réponse)")
                continue
            why = finie["par"] if finie else f"rien à garder (ni commit à elle, ni modification), et muette depuis {int(muette_h // 24)} jour(s)"
        else:
            kept.append(f"{name} ({'PR ' + {'OPEN': 'ouverte', 'MERGED': 'fusionnée', 'CLOSED': 'fermée'}.get(state, state) if state else 'pas de PR'}{', modifications non commitées' if dirty else ''})")
            continue
        if really:
            conversations.restes.balayer(path)
            worktrees.remove_worktree(path, force_branch=True)  # rien n'arrive ici sans être sur GitHub
        removed.append(f"{name} — {why}")
    for faites, vues in zip((removed, kept), discussions.menage(procs, really), strict=True):
        faites += vues
    depot.git("worktree", "prune", check=False)
    if really:
        images.menage(reglages.WT_RACINES)
        conversations.menage_jointes(reglages.WT_RACINES)
        conversations.restes.menage(reglages.WT_RACINES)
        depart.menage()
        archives.menage()
        gardes.menage()
        modules.appeler("menage")  # ce que les modules du projet gardent de leur côté
    verb = "Retiré" if really else "À retirer (à blanc ; --oui pour le faire)"
    for line in removed:
        print(f"{verb} : {line}")
    for line in kept:
        print(f"Gardé : {line}")
    if not removed and not kept:
        print("Aucun worktree de tâche.")
    return 0
