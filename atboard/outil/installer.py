"""Mettre en service l'installation que décrit le dépôt du projet : son arbre principal ramené sur main, puis SON
installateur (`[outil] installer` : un programme de ce dépôt, lancé depuis l'arbre principal). Une installation à la fois.

Lancé par la page dans une unité à part (versions/installation.py), parce qu'il peut redémarrer la page ; et par elle seule :
c'est le geste du propriétaire, « … et installer » ou « Installer ». Ni une poussée sur main, ni un agent. Ce qui s'exécute
est ce que main contient, jamais le fichier d'un worktree ni un fichier retouché sur place.
Sans `[outil] chemins`, rien n'est suivi : la commande le dit et ne fait rien.
"""

import argparse
import os
import subprocess
import time

from atboard.outil import version
from atboard.socle import commun, depot, reglages
from atboard.taches import synchro

UNITE = f"{reglages.PREFIXE}-installation"
ARRIVEE, PAUSE, DUREE = 120, 3, 1800  # la fusion dans l'arbre principal ; entre deux essais ; l'installateur, téléchargements compris


class Rate(Exception):
    """Pourquoi rien n'a été installé : ce que lit le propriétaire."""


def dans_son_unite():
    return f"/{UNITE}-" in commun.lire("/proc/self/cgroup")


def commit_de(pr):
    """Le commit que cette PR a laissé dans main, ou None : GitHub met parfois quelques secondes à le dire."""
    fusion = (depot.gh("pr", "view", str(pr), *depot.depot_gh(), "--json", "mergeCommit") or {}).get("mergeCommit") or {}
    return fusion.get("oid")


def suivre_main(pr):
    """L'arbre principal = main, la fusion de cette PR comprise. Il reste tenu : il ne bouge pas pendant qu'on l'installe."""
    if ailleurs := depot.detourne():  # sinon la fusion « n'arriverait pas », et la vraie raison ne se dirait nulle part
        raise Rate(f"{ailleurs} ; rien n'est touché")
    fin, commit = time.monotonic() + ARRIVEE, None
    while True:
        synchro.avancer()
        commit = commit or (commit_de(pr) if pr else None)
        if not pr or commit and depot.has_commit(commit) and depot.est_ancetre(commit, "HEAD"):
            break
        if time.monotonic() > fin:
            raise Rate(f"la fusion de #{pr} n'est pas arrivée dans {reglages.MAIN}")
        time.sleep(PAUSE)
    if version.empreinte("HEAD") != version.empreinte(reglages.ORIGINE):
        raise Rate(f"{reglages.MAIN} ne suit pas {reglages.BRANCHE}")
    if changes := version.modifies():
        raise Rate(f"{changes[0]} est modifié dans {reglages.MAIN} sans être commité")


def programme():
    """La commande de l'installateur du projet, tel qu'il est dans l'arbre principal. Refusé s'il n'est pas un fichier que main
    contient, intact : même hors des chemins suivis, on n'exécute jamais un fichier retouché ou posé là sans être commité."""
    relatif = reglages.OUTIL_INSTALLER.strip()
    if not relatif:
        raise Rate("aucun installateur n'est réglé (`[outil] installer`)")
    chemin = f"{reglages.MAIN}/{relatif}"
    if relatif.startswith(("/", "-")) or ".." in relatif.split("/") or os.path.islink(chemin):
        raise Rate(f"l'installateur doit être un fichier du dépôt du projet : {relatif}")
    if (depot.essayer("cat-file", "-t", f"HEAD:{relatif}", cwd=reglages.MAIN) or "").strip() != "blob":
        raise Rate(f"{relatif} n'est pas dans {reglages.BRANCHE}")
    if depot.essayer("status", "--porcelain", "--", relatif, cwd=reglages.MAIN) != "":
        raise Rate(f"{relatif} est modifié dans {reglages.MAIN} sans être commité")
    return ["bash", chemin] if relatif.endswith(".sh") else [chemin]


def raison_de(sortie):
    """La dernière ligne « ✗ … » de l'installateur, sinon sa dernière ligne. « … (les « ✗ » plus haut) » renvoie à d'autres : l'une d'elles."""
    lignes = [x.strip() for x in sortie.splitlines() if x.strip()]
    return next((x[1:].strip().rstrip(".") for x in reversed(lignes) if x.startswith("✗") and "plus haut" not in x), lignes[-1] if lignes else "l'installateur s'est arrêté")[:400]


def installer(pr=None):
    """Attend son tour, puis installe si ce qui est posé n'est pas déjà ce que décrit main : deux fusions rapprochées, la
    seconde trouve souvent la sienne déjà installée avec la première."""
    with version.une_a_la_fois():
        version.noter("en_cours", pr=pr)
        try:
            with synchro.tenir(attendre=True):
                suivre_main(pr)
                if not version.a_jour():
                    # Les réglages de CETTE installation, pour ce que l'installateur lancerait de l'outil.
                    env = {**os.environ, **({"ATBOARD_CONFIG": reglages.CONFIG} if reglages.CONFIG else {})}
                    fait = subprocess.run(programme(), cwd=reglages.MAIN, stdin=subprocess.DEVNULL, env=env,
                                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", timeout=DUREE)  # fmt: skip
                    commun.dire(fait.stdout.strip())
                    if fait.returncode != 0:
                        raise Rate(raison_de(fait.stdout))
                    if not version.a_jour():  # il n'a pas tamponné lui-même ce qu'il a posé
                        version.noter_posee()
        except (Rate, RuntimeError, OSError, subprocess.SubprocessError) as exc:
            raison = str(exc) if isinstance(exc, Rate) else f"{type(exc).__name__} : {exc}"[:400]
            commun.dire(f"atboard : installation ratée : {raison}")
            version.noter("echec", pr=pr, raison=raison, empreinte=version.empreinte(reglages.ORIGINE))
            return False
        version.noter("ok", pr=pr)
        return True


def cmd_installer(argv):
    p = argparse.ArgumentParser(prog=commun.nommer("atboard installer"))
    p.add_argument("--pr", type=int)
    a = p.parse_args(argv)
    if not version.suivie():
        print("Rien n'est suivi : le dépôt du projet ne décrit pas l'installation de l'outil (`[outil] chemins` et `[outil] installer` des réglages). Rien à installer.")
        return 0
    if not dans_son_unite():
        commun.die(f"l'installation se met en service au geste du propriétaire : {reglages.ADRESSE_PAGE}, « Fusionner et installer » ou « Installer ».")
    return 0 if installer(a.pr) else 1
