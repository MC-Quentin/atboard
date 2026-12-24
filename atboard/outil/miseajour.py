"""Mettre à jour cette installation : la version publiée que le propriétaire a sous les yeux, prise sur GitHub, puis SON installateur.

    atboard mettre-a-jour <version>

Lancé par la page dans une unité à part (versions/parametres.py), parce qu'il la redémarre ; et par elle seule : c'est le geste du
propriétaire, « Mettre à jour ». Ni un minuteur, ni un agent.

Le code vient du dépôt de l'outil (`[outil] depot`, sinon celui d'où il a été installé), au commit que porte l'étiquette de cette version,
dans un dossier neuf qui disparaît ensuite. Le clone d'où l'on a installé la première fois n'y est pour rien : déplacé, retouché ou resté
sur une branche, il ne change pas ce qui s'installe. `install.sh` est tout ou rien : un échec laisse la version d'avant en service. Il ne
touche pas à la configuration de nginx, que seul `--nginx` pose, à la main."""

import argparse
import os
import subprocess
import tempfile

from atboard.outil import installer, nouveaute
from atboard.socle import commun, depot, gestes, reglages

UNITE = f"{reglages.PREFIXE}-mise-a-jour"
GESTE = gestes.Geste("mise-a-jour", "version")
CLONE, INSTALLATION = 600, 1800  # s


class Rate(Exception):
    """Pourquoi rien n'a été installé : ce que lit le propriétaire."""


def prendre(version, dossier):
    """Le code de cette version, dans ce dossier vide. L'étiquette dit un commit, le clone doit être à celui-là."""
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


def mettre_a_jour(version):
    with tempfile.TemporaryDirectory(prefix="atboard-") as tmp:
        source = f"{tmp}/atboard"
        prendre(version, source)
        # Rien de notre environnement ne règle la version neuve : ses réglages sont ceux de cette installation.
        env = {k: v for k, v in os.environ.items() if not k.startswith("ATBOARD_")}
        fait = subprocess.run(["bash", f"{source}/install.sh", "--config", os.path.abspath(reglages.CONFIG)], cwd=source, env=env, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", timeout=INSTALLATION)  # fmt: skip
    commun.dire(fait.stdout.strip())
    if fait.returncode:
        raise Rate(installer.raison_de(fait.stdout))


def cmd_mettre_a_jour(argv):
    p = argparse.ArgumentParser(prog=commun.nommer("atboard mettre-a-jour"))
    p.add_argument("version", help="son numéro : 0.2.0")
    version = p.parse_args(argv).version.removeprefix("v")
    if f"/{UNITE}-" not in commun.lire("/proc/self/cgroup"):
        commun.die(f"la mise à jour est le geste du propriétaire : {reglages.ADRESSE_PAGE}, la carte « Mise à jour d'Atboard ». À la main : `git pull` dans un clone d'Atboard, puis son install.sh.")
    try:
        with GESTE.tenir():
            GESTE.noter("en_cours", version)
            try:
                mettre_a_jour(version)
            except (Rate, OSError, subprocess.SubprocessError) as exc:
                raison = str(exc) if isinstance(exc, Rate) else f"{type(exc).__name__}"
                GESTE.noter("echec", version, raison)
                commun.die(raison, 1)
            GESTE.noter("ok", version)
    except gestes.Occupe:
        commun.die("une mise à jour est déjà en cours.", 1)
    return 0
