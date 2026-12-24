"""Le dépôt principal du projet (`reglages.MAIN`) suit la branche principale d'origin (un minuteur, toutes les 2 min)."""

import contextlib
import fcntl
import os

from atboard.discord import annonces
from atboard.socle import commun, depot, reglages


@contextlib.contextmanager
def tenir(attendre):
    """L'arbre principal à un seul : qui le ramène sur la branche principale, ou qui en installe l'outil. Faux s'il est pris (sans attendre)."""
    os.makedirs(reglages.STATE, exist_ok=True)
    with open(f"{reglages.STATE}/sync-main.lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | (0 if attendre else fcntl.LOCK_NB))
        except BlockingIOError:
            yield False
        else:
            yield True


def cmd_sync_main(_argv):
    """Ramène l'arbre, et rien d'autre : l'outil de dev ne s'installe qu'au geste du propriétaire (outil/installer.py)."""
    with tenir(attendre=False) as libre:
        return avancer() if libre else 0


def alerter(cause, texte):
    """Sur #alertes, une fois par cause, pas à chaque tour."""
    marker = f"{reglages.STATE}/sync-main.alerte"
    if commun.lire(marker).strip() != cause:
        annonces.publish("alertes", texte)
        with open(marker, "w") as f:
            f.write(cause)


def avancer():
    """Ramène le dépôt principal (celui que sert la page du projet) sur `reglages.ORIGINE`. Jamais de rebase, de stash ni de
    reset : avance rapide, ou fusion quand l'arbre a ses propres commits ; git refuse de lui-même
    tout ce qui toucherait un fichier modifié par une session — on réessaie au tour suivant. Si git regarde un autre dossier,
    rien n'est touché : ni ici, ni là-bas."""
    ailleurs = depot.detourne()
    if ailleurs:
        commun.dire(f"atboard : {ailleurs}. Rien n'est touché.")
        alerter("detourne", f"{reglages.MAIN} ne suit plus {reglages.ORIGINE} : {ailleurs}.\nRien n'est touché tant que ce n'est pas réparé ; nouvel essai toutes les 2 min.")
        return 1
    if commun.lire(f"{reglages.STATE}/sync-main.alerte").strip() == "detourne":  # réparé : la prochaine fois se dira aussi
        os.unlink(f"{reglages.STATE}/sync-main.alerte")
    if depot.git("symbolic-ref", "-q", "--short", "HEAD", check=False) != reglages.BRANCHE:
        return 0
    if os.path.exists(f"{reglages.MAIN}/.git/MERGE_HEAD") or os.path.isdir(f"{reglages.MAIN}/.git/rebase-merge") or os.path.isdir(f"{reglages.MAIN}/.git/rebase-apply"):
        return 0
    depot.git("fetch", "-q", "origin", reglages.BRANCHE, timeout=60)
    local, remote = depot.git("rev-parse", reglages.BRANCHE), depot.git("rev-parse", reglages.ORIGINE)
    if local == remote:
        return 0
    base = depot.git("merge-base", local, remote)
    if base == remote:
        return 0  # commits locaux pas encore poussés : leur auteur pousse
    if base == local:
        done = commun.run(["git", "merge", "--ff-only", "-q", reglages.ORIGINE], check=False, quiet=True)
    else:
        done = commun.run(["git", "merge", "--no-edit", "-q", reglages.ORIGINE], check=False, quiet=True)
        if done.returncode == 0:
            pushed = commun.run(["git", "push", "-q", "origin", reglages.BRANCHE], check=False, quiet=True, timeout=120)
            if pushed.returncode != 0:
                commun.dire(f"atboard : fusion faite, push refusé : {pushed.stderr.strip()[-300:]}")
        elif os.path.exists(f"{reglages.MAIN}/.git/MERGE_HEAD"):
            commun.run(["git", "merge", "--abort"], check=False, quiet=True)
    if done.returncode == 0:
        commun.dire(f"atboard : {reglages.MAIN} avancé à {remote[:8]}.")
        return 0
    # Refus (fichier modifié localement, index occupé…) : une alerte par tête distante, pas à chaque tour.
    why = (done.stderr or done.stdout).strip().splitlines()
    alerter(remote, f"{reglages.MAIN} ne suit plus {reglages.ORIGINE} ({remote[:8]}) : {' '.join(why[-3:])[:600]}\n"
                    "Une session y a des modifications qui touchent les mêmes fichiers ; nouvel essai toutes les 2 min.")  # fmt: skip
    return 1
