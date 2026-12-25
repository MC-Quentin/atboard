"""`atboard verifier` : cette machine fait-elle tourner l'outil ? Le programme est celui de l'installation (installation/verifier.py), qui se
lance aussi avant elle (`install.sh --verifier`) : une seule vérification, avant comme après."""

import argparse
import os
import subprocess
import sys

from atboard.socle import commun, reglages


def cmd_verifier(argv):
    argparse.ArgumentParser(prog=commun.nommer("atboard verifier")).parse_args(argv)
    if not reglages.CONFIG:
        commun.die("aucun fichier de réglages : cette commande vérifie la machine d'une installation.")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ATBOARD_")}  # les réglages de CETTE installation, et rien d'autre
    return subprocess.run([sys.executable, "-B", f"{reglages.OUTIL}/installation/verifier.py"], env={**env, "ATBOARD_CONFIG": os.path.abspath(reglages.CONFIG)}).returncode
