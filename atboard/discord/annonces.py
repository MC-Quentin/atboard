"""Dire quelque chose dans un salon Discord du projet, depuis le reste de l'outil.

Facultatif : sans salon réglé ou sans jeton, on ne dit rien. Et un Discord qui refuse ou se tait n'arrête jamais ce qui
l'appelle : le journal le note, le suivi continue (une annonce perdue vaut mieux qu'une relecture qui ne part pas)."""

import os
import subprocess
import sys

from atboard.discord import api
from atboard.socle import commun, reglages

ESSAI = "--essai" in sys.argv  # affiche au lieu de publier


def dire(salon, texte, sonne=False):
    """`sonne` : ce message mentionne le propriétaire (api.py)."""
    if ESSAI:
        print(f"[{salon}] {texte}")
        return
    try:
        api.publier(salon, texte, sonne)
    except api.Erreur as exc:
        commun.dire(f"Discord ({salon}) : {exc}")


def publish(salon, text, sonne=False):
    """Pour une commande : un échec ou une lenteur de Discord n'arrête jamais une tâche (d'où l'autre processus)."""
    if not api.pret(salon):
        return
    try:
        # Les réglages de CETTE installation : l'autre processus part d'un autre dossier, il ne les retrouverait pas seul.
        subprocess.run([sys.executable, "-m", "atboard.discord.publier", *(["--sonne"] if sonne else []), salon, text], cwd=reglages.OUTIL, timeout=60,
                       capture_output=True, check=False, env={**os.environ, "ATBOARD_CONFIG": reglages.CONFIG or ""})  # fmt: skip
    except (OSError, subprocess.SubprocessError):
        pass
