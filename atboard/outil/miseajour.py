"""Mettre à jour cette installation : la version publiée que le propriétaire a sous les yeux, prise sur GitHub, puis SON installateur.

    atboard mettre-a-jour <version>

Lancé par la page dans une unité à part (versions/parametres.py), parce qu'il la redémarre ; et par elle seule : au geste du propriétaire,
« Mettre à jour », ou d'elle-même s'il l'a réglé (`[outil] automatique`, versions/automatique.py). Jamais par un agent.

Le code vient du dépôt de l'outil (`[outil] depot`, sinon celui d'où il a été installé), au commit que porte l'étiquette de cette version,
dans un dossier neuf qui disparaît ensuite. Le clone d'où l'on a installé la première fois n'y est pour rien : déplacé, retouché ou resté
sur une branche, il ne change pas ce qui s'installe. `install.sh` est tout ou rien : un échec laisse la version d'avant en service. Il ne
touche pas à la configuration de nginx, que seul `--nginx` pose, à la main.

Une seule à la fois sur la machine : ses installations voient la même version à la même minute, et partagent la tranche des agents, la mémoire
et le processeur. La suivante attend son tour, déjà « en cours » pour sa page.

Un projet qui a SON installateur (`[outil] installer`) le garde : il reçoit cette version dans ATBOARD_SOURCE, et pose ce qui est à lui."""

import argparse
import os
import subprocess
import tempfile

from atboard.outil import installer, nouveaute
from atboard.outil import version as du_projet
from atboard.socle import commun, depot, gestes, reglages
from atboard.taches import synchro

UNITE = f"{reglages.PREFIXE}-mise-a-jour"
GESTE = gestes.Geste("mise-a-jour", "version")
CLONE, INSTALLATION = 600, 1800  # s


class Rate(Exception):
    """Pourquoi rien n'a été installé : ce que lit le propriétaire."""


def prendre(version, dossier):
    """Le code de cette version, dans ce dossier vide ; rend son commit. L'étiquette en dit un, le clone doit être à celui-là."""
    ou = nouveaute.chez()
    publiees = nouveaute.publiees(ou) if ou else None
    if publiees is None:
        raise Rate("GitHub ne dit pas quelles versions sont publiées ; rien n'est changé")
    if version not in publiees:
        raise Rate(f"la version {version} n'est pas publiée ; rien n'est changé")
    fait = subprocess.run(["gh", "repo", "clone", ou, dossier, "--", "--quiet", "--depth=1", f"--branch=v{version}"],
                          capture_output=True, text=True, timeout=CLONE, stdin=subprocess.DEVNULL)  # fmt: skip
    if fait.returncode:
        raise Rate(f"la version {version} ne se télécharge pas : {(fait.stderr.strip().splitlines() or ['sans raison'])[-1][:200]} ; rien n'est changé")
    if (depot.essayer("rev-parse", "HEAD", cwd=dossier) or "").strip() != publiees[version]:
        raise Rate(f"l'étiquette de la version {version} vient de changer de commit ; rien n'est changé")
    return publiees[version]


def _lancer(commande, dossier, env):
    return subprocess.run(commande, cwd=dossier, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", timeout=INSTALLATION)


def _par_le_projet(commit, env):
    """L'installateur du projet, tel que main le contient. Il poserait aussi ce que main a changé depuis : cela attend « Installer »."""
    with du_projet.une_a_la_fois(), synchro.tenir(attendre=True):
        try:
            installer.suivre_main(None)
            programme = installer.programme()
        except (installer.Rate, RuntimeError) as exc:
            raise Rate(str(exc)[:400]) from None
        if not du_projet.a_jour():
            raise Rate("des changements du projet attendent d'être installés : « Installer » d'abord ; rien n'est changé")
        fait = _lancer(programme, reglages.MAIN, env)
        if not fait.returncode:
            if commun.lire_json(f"{reglages.INSTALLATION}/courant/{nouveaute.SOURCE}").get("commit") != commit:
                raise Rate(f"{reglages.OUTIL_INSTALLER} n'a pas posé cette version : il doit la prendre dans ATBOARD_SOURCE")
            if not du_projet.a_jour():  # il n'a pas tamponné lui-même ce qu'il a posé
                du_projet.noter_posee()
        return fait


def mettre_a_jour(version):
    with tempfile.TemporaryDirectory(prefix="atboard-") as tmp:
        source = f"{tmp}/atboard"
        commit = prendre(version, source)
        # Rien de notre environnement ne règle la version neuve : ses réglages sont ceux de cette installation.
        env = {k: v for k, v in os.environ.items() if not k.startswith("ATBOARD_")}
        if reglages.OUTIL_INSTALLE:
            fait = _par_le_projet(commit, {**env, "ATBOARD_CONFIG": os.path.abspath(reglages.CONFIG), "ATBOARD_SOURCE": source})
        else:
            fait = _lancer(["bash", f"{source}/install.sh", "--config", os.path.abspath(reglages.CONFIG)], source, env)
    commun.dire(fait.stdout.strip())
    if fait.returncode:
        raise Rate(installer.raison_de(fait.stdout))


def cmd_mettre_a_jour(argv):
    p = argparse.ArgumentParser(prog=commun.nommer("atboard mettre-a-jour"))
    p.add_argument("version", help="son numéro : 0.2.0")
    version = p.parse_args(argv).version.removeprefix("v")
    if f"/{UNITE}-" not in commun.lire("/proc/self/cgroup"):
        commun.die(f"la mise à jour est le geste du propriétaire : {reglages.ADRESSE_PAGE}, « Réglages », « Version ». À la main : `git pull` dans un clone d'Atboard, puis son install.sh.")
    try:
        with GESTE.tenir():
            GESTE.noter("en_cours", version)
            try:
                with commun.verrou(*os.path.split(reglages.VERROU_MISE_A_JOUR)):
                    mettre_a_jour(version)
            except (Rate, OSError, subprocess.SubprocessError) as exc:
                raison = str(exc) if isinstance(exc, Rate) else f"{type(exc).__name__}"
                GESTE.noter("echec", version, raison)
                commun.die(raison, 1)
            GESTE.noter("ok", version)
    except gestes.Occupe:
        commun.die("une mise à jour est déjà en cours.", 1)
    return 0
