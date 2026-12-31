"""« Poser sur main » : le petit changement d'une tâche sans PR, en un commit sur main, au geste du propriétaire.

Le commit se fait dans les objets de git (`git merge-tree`), sans toucher à aucun dossier de travail : ni celui de la tâche, ni le dépôt
principal. La poussée n'est jamais forcée : si main a bougé entre-temps, ou si GitHub la protège, rien ne part et la page dit pourquoi."""

import os
import subprocess

from atboard.pr import github
from atboard.socle import cache, commun, depot, reglages
from atboard.taches import registre, trouver, worktrees
from atboard.versions import echanges, gardees, publication


def _git(*args, entree=None, env=None, delai=60):
    return subprocess.run(["git", *args], cwd=reglages.MAIN, input=entree, capture_output=True, text=True, errors="surrogateescape", timeout=delai, env={**os.environ, **(env or {})})


def _mots(tete, titre):
    """(le message, l'environnement de son auteur) : celui du commit s'il est seul, sinon le nom de la tâche et la liste des siens."""
    seuls = depot.brut("log", "--reverse", "--no-merges", "--format=%s", f"{reglages.ORIGINE}..{tete}").splitlines()
    dernier = depot.brut("log", "-1", "--no-merges", "--format=%an%x1f%ae%x1f%B", f"{reglages.ORIGINE}..{tete}")
    if not dernier.strip():
        return None, None
    nom, mel, corps = dernier.split("\x1f", 2)
    message = corps.strip() if len(seuls) == 1 or not titre else f"{titre}\n\n" + "\n".join(f"- {x}" for x in seuls)
    return message + "\n", {f"GIT_{qui}_{quoi}": x for qui in ("AUTHOR", "COMMITTER") for quoi, x in (("NAME", nom or "?"), ("EMAIL", mel))}


def _commit(tete, titre):
    """(le commit à poser sur main, None), ou (None, pourquoi pas)."""
    main = depot.brut("rev-parse", reglages.ORIGINE).strip()
    fait = _git("merge-tree", "--write-tree", "--name-only", "--no-messages", "-z", main, tete)
    if fait.returncode not in (0, 1):
        raise RuntimeError(f"git merge-tree : {fait.stderr.strip()[-300:]}")
    arbre, *fichiers = [x for x in fait.stdout.split("\0") if x]
    if fait.returncode:
        return None, f"conflit avec {reglages.BRANCHE} ({', '.join(dict.fromkeys(fichiers))[:200]}) : demande à l'agent d'intégrer {reglages.BRANCHE} dans sa branche"
    message, qui = _mots(tete, titre)
    if not message or arbre == depot.brut("rev-parse", f"{main}^{{tree}}").strip():
        return None, f"{reglages.BRANCHE} contient déjà ce changement"
    fait = _git("commit-tree", arbre, "-p", main, entree=message, env=qui)
    if fait.returncode:
        raise RuntimeError(f"git commit-tree : {fait.stderr.strip()[-300:]}")
    return fait.stdout.strip(), None


def _suivre():
    """Le dépôt principal rattrape main tout de suite, sans que la page l'attende."""
    subprocess.Popen([reglages.ATBOARD, "sync-main"], cwd=reglages.MAIN, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def pousser(commit, menage=(), noter=None):
    """Met ce commit sur main ; rend pourquoi rien n'est parti, ou None. Le seul chemin vers main avec la fusion d'une PR : une note de la
    mémoire le prend aussi (memoire/ecrire.py). `menage` : le bail d'une branche, et son retrait, du même geste. `noter` : ce qui
    s'écrit une fois le commit arrivé, avant que la page ne se relise."""
    if reglages.TOUJOURS_PR:
        return "ce projet passe toujours par une PR"
    fait = _git("push", "--atomic", *menage[:1], "origin", f"{commit}:refs/heads/{reglages.BRANCHE}", *menage[1:], delai=120)
    if fait.returncode:
        return f"GitHub a refusé, rien n'est parti : {(fait.stderr or fait.stdout).strip()[-300:]}"
    if noter:
        noter()
    _suivre()
    publication.oublier()  # la page propose la mise à jour sans attendre
    gardees.expire_payload()
    return None


def poser(nom, tete):
    """({commit, conversation}, None), ou (None, pourquoi rien n'est parti). `tete` : le commit que la page a montré, et lui seul."""
    if reglages.TOUJOURS_PR:  # la page ne le propose plus ; une page restée ouverte d'avant le réglage, si
        return None, "ce projet passe toujours par une PR : demande à l'agent d'ouvrir la sienne"
    wt = next((w for w in depot.worktrees() if w["nom"] == nom), None)
    if not wt or not wt["branche"] or not reglages.SHA_RE.match(tete or ""):
        return None, "tâche inconnue"
    branche, fiche = wt["branche"], registre.reg_read(nom)
    cache.oublier("prs")  # ouverte il y a dix secondes, elle compte déjà
    prs = github.github_prs()
    if prs is None:
        return None, "GitHub ne répond pas : une PR de cette tâche ne se verrait pas"
    if fiche.get("rejointe") or any(pr["headRefName"] == branche and pr["state"] == "OPEN" and not pr.get("isCrossRepository") for pr in prs):
        return None, "cette tâche travaille pour une PR : c'est elle qui se fusionne"
    if worktrees.dirty_files(wt["chemin"]):
        return None, "des modifications ne sont pas commitées : l'agent n'a pas fini"
    if worktrees.hors_branche(wt):
        return None, "des commits sont hors de sa branche (HEAD détaché) : demande à l'agent de les y mettre"
    depot.brut("fetch", "-q", "origin", timeout=60)
    ici = depot.brut("rev-parse", f"refs/heads/{branche}").strip()
    if not ici.startswith(tete):
        return None, "la branche a changé depuis : relis sa carte"
    distante = depot.brut("rev-parse", "--verify", "-q", f"refs/remotes/origin/{branche}", check=False).strip()
    poussee = depot.brut("ls-remote", "--heads", "origin", f"refs/heads/{branche}", timeout=30).split()[:1]
    if poussee and not (poussee[0] == distante and depot.est_ancetre(distante, ici)):
        return None, "GitHub a sur cette branche des commits que la machine n'a pas"
    commit, refus = _commit(ici, fiche.get("titre"))
    if refus:
        return None, refus
    # La branche poussée part du même geste, ou rien ne part : restée sur GitHub, elle passerait pour un travail en cours. Le bail :
    # un commit arrivé dessus à l'instant fait tout refuser.
    menage = [f"--force-with-lease=refs/heads/{branche}:{distante}", f":refs/heads/{branche}"] if poussee else []
    refus = pousser(commit, menage, lambda: registre.reg_write(nom, {"nom": nom, "posee": {"tete": ici, "commit": commit, "date": commun.now_iso()}}))
    if refus:
        return None, refus
    return {"commit": commit[:12], "conversation": echanges.close_conversation({"headRefName": branche, "isCrossRepository": False})}, None
