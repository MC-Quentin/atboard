"""Rouvrir une tâche archivée, par un message : elle reprend son nom, ses échanges, sa fiche et ses fichiers, dans un worktree neuf.

Le worktree revient au même endroit. Si le journal de son programme est encore là, la conversation continue telle quelle ; sinon l'agent reçoit
la passation habituelle, tirée de la copie durable (contexte/passation.py). Une tâche finie par une PR ne se rouvre pas : sa branche a fait son
chemin, la suite est une tâche neuve."""

import argparse
import contextlib
import io
import os
import subprocess
import time

from atboard.contexte import archives, fiche
from atboard.socle import commun, depot, reglages, systeme
from atboard.taches import depart, discussions, gardes, lancement, registre, worktrees


def refus(nom):
    """Pourquoi un message ne la rouvre pas ; None : il la rouvre."""
    if reglages.NAME_RE.match(nom or "") and os.path.isdir(depot.place(nom)):
        return f"« {nom} » est déjà ouverte"
    fin = fiche.lire(nom).get("fin") if reglages.NAME_RE.match(nom or "") and archives.existe(nom) else None
    if not fin:
        return "aucune tâche archivée de ce nom"
    return f"« {nom} » s'est finie par la PR #{fin['pr']} : sa suite est une tâche neuve" if fin.get("pr") else None


def _branche_libre(nom):
    """Celle qu'elle avait, si plus rien ne la porte, ici ni sur GitHub : un commit d'avant s'y mêlerait au travail neuf."""
    prises = set(depot.git("for-each-ref", "--format=%(refname)", "refs/heads", "refs/remotes/origin", check=False).split())
    libre = lambda b: not {f"refs/heads/{b}", f"refs/remotes/origin/{b}"} & prises  # noqa: E731
    return next(b for b in (f"tache/{nom}", *(f"tache/{nom}-{n}" for n in range(2, 1000))) if libre(b))


def _remettre(nom, fin):
    registre.reg_effacer(nom)
    compte = systeme.compte_connu(fin.get("compte"))
    dit = {"nom": nom, "titre": fin.get("titre"), "compte": compte, "discussion": bool(fin.get("discussion"))}
    registre.reg_write(nom, {k: v for k, v in dit.items() if v})  # avant son worktree : sa carte renaît avec son nom
    # `depart` : son worktree n'est pas encore là, le ménage la croirait finie une seconde fois.
    fiche.changer(nom, lambda f: (f.pop("fin", None), f.update(depart=time.time())))
    chemin, branche = (discussions.ouvrir(nom), None) if fin.get("discussion") else worktrees.create_worktree(nom, branch=_branche_libre(nom))
    gardes.rendre(nom)
    registre.reg_write(nom, {"chemin": chemin, **({"branche": branche} if branche else {}), "cree": commun.now_iso()})


def _renoncer(nom, fin, raison):
    """Son worktree n'est pas revenu : elle reste archivée, telle qu'elle était."""
    if not os.path.isdir(depot.place(nom)):
        registre.reg_effacer(nom)
        fiche.changer(nom, lambda f: (f.pop("depart", None), f.update(fin=fin)))
    depart.noter(nom, "echec", erreur=raison)


def rouvrir(nom, message, compte=""):
    """Rouvre et transmet le message ; le code de sortie de la reprise."""
    fin = fiche.lire(nom)["fin"]
    try:
        with commun.sortie_reservee():
            _remettre(nom, fin)
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as exc:
        _renoncer(nom, fin, str(exc)[-300:])
        commun.die(f"« {nom} » n'a pas pu être rouverte : {exc}", 1)
    parti = depart.lire(nom)
    depart.effacer(nom)  # la reprise croirait sinon qu'elle démarre encore
    dit = io.StringIO()
    try:
        with contextlib.redirect_stderr(dit):
            code = lancement.cmd_reprendre([nom, f"--consigne={message}", *([f"--compte={compte}"] if compte else [])])
    except (SystemExit, RuntimeError, OSError, subprocess.SubprocessError) as exc:  # ouverte, mais son agent n'est pas parti : le message revient à la page
        raison = commun.court(dit.getvalue().strip().split(" : ", 1)[-1] or str(exc), 300)
        depart.noter(nom, "echec", t=parti.get("t") or time.time(), erreur=raison)
        commun.die(f"« {nom} » est rouverte, mais son agent n'est pas reparti : {raison}", 1)
    commun.dire(dit.getvalue().rstrip()) if dit.getvalue().strip() else None
    return code


def cmd_rouvrir(argv):
    p = argparse.ArgumentParser(prog=commun.nommer("atboard rouvrir"))
    p.add_argument("nom")
    p.add_argument("--consigne", required=True)
    p.add_argument("--compte", help="sinon celui de sa dernière conversation")
    a = p.parse_args(argv)
    if a.compte:
        systeme.exiger_compte(a.compte)
    if pourquoi := refus(a.nom) or ("" if a.consigne.strip() else "message vide"):
        commun.die(f"{pourquoi}.", 1)
    if not depart.lire(a.nom).get("t"):  # la page l'a déjà retenu
        depart.ouvrir(a.nom)
    return rouvrir(a.nom, a.consigne.strip(), a.compte or "")
