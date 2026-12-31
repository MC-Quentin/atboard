"""`atboard rejoindre <N° de PR>` : une tâche contribue à la PR d'une autre au lieu d'ouvrir la sienne.

Deux worktrees ne peuvent pas porter la même branche : celle-ci garde la sienne, posée sur la tête de la PR, et pousse vers la branche
de la PR. Le lien (`rejointe`, dans sa fiche) sert à la page, au ménage, et à la session qui reprendra la tâche."""

import argparse

from atboard.pr import github
from atboard.socle import commun, depot, reglages
from atboard.taches import registre, trouver, worktrees


def cmd_rejoindre(argv):
    p = argparse.ArgumentParser(prog=commun.nommer("atboard rejoindre"))
    p.add_argument("pr", metavar="N° de PR")
    p.add_argument("--tache")
    a = p.parse_args(argv)
    numero = a.pr.lstrip("#")
    if not numero.isdigit():
        commun.die("numéro de PR attendu.")
    pr = next((x for x in github.prs().values() if str(x["number"]) == numero), None)
    if not pr or pr["state"] != "OPEN":
        commun.die(f"la PR #{numero} n'est pas ouverte : rien à rejoindre.")
    if pr.get("isCrossRepository"):
        commun.die(f"la PR #{numero} vient d'un autre dépôt : ses commits ne se poussent pas d'ici.")
    wt = trouver.task_here(a.tache)
    path, branche = wt["chemin"], pr["headRefName"]
    if wt["branche"] == branche:
        commun.die(f"cette tâche porte déjà la PR #{numero}.")
    if github.pr_state(wt["branche"]) == "OPEN":
        commun.die("cette tâche a déjà sa propre PR.")
    # Sa branche va changer de commit : rien de ce qu'elle porte ne doit s'y perdre.
    if worktrees.dirty_files(path) or depot.git("rev-list", "--count", f"{reglages.ORIGINE}..HEAD", cwd=path, check=False) != "0":
        commun.die("cette tâche a déjà du travail à elle : une PR se rejoint avant de rien changer. Fais-la sur ta branche, ou demande au propriétaire.")
    tete = github.fetch_pr_head(pr)
    if not tete:
        commun.die(f"la tête de la PR #{numero} est introuvable sur GitHub.", 1)
    depot.git("reset", "-q", "--hard", tete, cwd=path)
    registre.reg_write(wt["nom"], {"nom": wt["nom"], "rejointe": {"numero": pr["number"], "branche": branche}})
    print(f"« {wt['nom']} » contribue à la PR #{numero} ({pr['title']}) : ton worktree est sur sa tête, {tete[:8]}.\n"
          f"Pousse par `git push origin HEAD:{branche}`. Refusé, une autre conversation a poussé avant toi : "
          f"`git pull --rebase origin {branche}`, puis recommence. N'ouvre pas d'autre PR.")  # fmt: skip
    return 0
