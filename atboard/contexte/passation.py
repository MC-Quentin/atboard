"""Ce que reçoit l'agent qui prend la suite d'un autre : la fiche de la tâche, l'état de Git, puis les derniers échanges.

Trois blocs, dans cet ordre, entre la ligne qui dit la tâche (taches/lancement.py) et le message du propriétaire ; la conversation les
retire (transcription.ATBOARD_AVANT). Un bloc sans rien à dire n'y est pas : sans fiche, il reste l'état de Git et les échanges.
La page montre exactement ce texte avant de changer d'agent (versions/contexte.py)."""

import os
import subprocess

from atboard import conversations
from atboard.contexte import fiche
from atboard.socle import commun, depot, reglages

COMMITS, FICHIERS = 15, 20  # lignes : ce que l'agent d'après retrouve seul par git se dit court
MODE = ("Ce que la tâche a retenu. « Vérifié » : par un test qu'a lancé l'outil, la CI, une relecture ou le propriétaire ; le reste n'est que "
        "déclaré : contrôle-le avant de t'y appuyer.")  # fmt: skip


AU_DEPART = "Ce qui est déjà retenu avant que tu commences, choisi par le propriétaire. Tiens cette fiche à jour comme la tienne."


def au_depart(nom):
    """Le bloc d'une fiche déjà remplie quand la tâche part (une discussion devenue tâche) ; « » si elle est vide."""
    dite = fiche.en_texte(nom)
    return f"<fiche>\n{AU_DEPART}\n{dite}\n</fiche>" if dite else ""


def tete(chemin):
    return depot.git("rev-parse", "HEAD", cwd=chemin, check=False) if os.path.isdir(chemin) else ""


def _git(chemin, branche):
    """Où en est le worktree : ses commits, ce que GitHub n'a pas, ce qui n'est pas commité. Une discussion n'a rien de tout cela."""
    if depot.en_lecture(chemin) or not tete(chemin):
        return ""
    commits = depot.git("log", "--format=%h %s", f"{reglages.ORIGINE}..HEAD", cwd=chemin, check=False).splitlines()
    pousses = depot.git("rev-parse", "--verify", "-q", f"refs/remotes/origin/{branche}", cwd=chemin, check=False) if branche else ""
    ailleurs = depot.hors_de_sa_branche(os.path.basename(chemin), depot.git("rev-parse", "--abbrev-ref", "HEAD", cwd=chemin, check=False))  # une livraison essaie un commit exact
    connus = ["--remotes=origin"] if ailleurs else [pousses] if pousses else []  # GitHub a ce commit sous un autre nom que sa branche
    ici = depot.git("rev-list", "--count", "HEAD", "--not", reglages.ORIGINE, *connus, cwd=chemin, check=False)
    sales = [x.strip() for x in depot.dirty_files(chemin)]
    suite = lambda lignes, n: [x[:160] for x in lignes[:n]] + ([f"… et {len(lignes) - n} de plus"] if len(lignes) > n else [])  # noqa: E731
    ou = f"HEAD au commit {tete(chemin)[:9]}, pas sur sa branche {branche or '(effacée)'}" if ailleurs else f"Branche {branche or 'détachée'}"
    dit = [f"{ou} : {len(commits)} commit(s) de plus que {reglages.BRANCHE}, dont {ici or '?'} pas encore poussé(s)", *suite(commits, COMMITS)]
    return "\n".join([*dit, *([f"Pas commité, {len(sales)} fichier(s) :", *suite(sales, FICHIERS)] if sales else ["Rien à commiter"])])


def preparer(nom, chemin, branche, echanges, constats=()):
    """Les blocs de la passation, prêts à suivre la ligne qui dit la tâche ; `echanges` : conversations.recit, déjà dans le sien."""
    fiche.repondues(nom, conversations.derniere_parole(chemin))  # une question qui a sa réponse n'attend plus
    dite = fiche.en_texte(nom, constats, tete(chemin))
    try:
        git = fiche.net(_git(chemin, branche))
    except (RuntimeError, OSError, subprocess.SubprocessError) as exc:  # l'agent le demandera lui-même
        commun.dire(f"état de Git de {nom} : {type(exc).__name__}")
        git = ""
    blocs = [f"<fiche>\n{MODE}\n{dite}\n</fiche>" if dite else "", f"<git>\n{git}\n</git>" if git else "", echanges]
    return "\n".join(x for x in blocs if x)
