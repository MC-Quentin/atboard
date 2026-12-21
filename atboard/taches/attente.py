"""Le crochet `PermissionRequest` d'une session lancée par `atboard` : poser, à son lancement ; tenir chaque demande ; la signaler une fois."""

import json
import os
import shlex
import signal
import sys
import threading

from atboard.conversations import attentes
from atboard.discord import annonces
from atboard.socle import reglages

DELAI = 7 * 86400  # le crochet s'arrête alors sans rien décider : la demande reste ouverte dans l'app Claude


def reglage_session(name):
    """Les options de `claude` qui posent le crochet pour CETTE session : aucun réglage des comptes ni du dépôt ne change."""
    atboard = reglages.ATBOARD if reglages.INSTALLE else reglages.COMMANDE
    crochet = {"type": "command", "command": f"{shlex.quote(atboard)} hook-demande {shlex.quote(name)}", "timeout": DELAI}
    return ["--settings", json.dumps({"hooks": {"PermissionRequest": [{"hooks": [crochet]}]}})]


def annoncer(demande):
    """Sur #tâches : qu'on l'attend, jamais pour quoi. Dans un fil à part : Discord peut être lent, la réponse non."""
    quoi = "a une question pour toi" if demande["outil"] == attentes.QUESTION else "attend ton autorisation"
    texte = f"⏸ « {demande['tache']} » {quoi} : {reglages.ADRESSE_PAGE}"
    threading.Thread(target=annonces.publish, args=("taches", texte), daemon=True).start()


def cmd_hook_demande(argv):
    """Lancé par Claude Code, une fois par demande. Tout échec le fait finir sans rien écrire sur sa sortie : aucune décision, et la
    demande reste ouverte dans l'app Claude."""
    demande = attentes.recevoir(argv[0], json.load(sys.stdin.buffer))
    claude = int(os.environ["CLAUDE_PID"])
    for coupure in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(coupure, lambda *_: sys.exit(0))  # par sys.exit : la fiche et la socket s'effacent
    if not demande["tenue"]:
        # La suite dans un autre processus, pour la montrer et la signaler : le dialogue d'un sous-agent attend que celui-ci finisse.
        if os.fork():
            return 0
        os.setsid()
        vide = os.open(os.devnull, os.O_RDWR)
        for flux in (0, 1, 2):
            os.dup2(vide, flux)
    ecrit = attentes.tenir(demande, claude, annoncer)
    if ecrit:
        print(json.dumps(ecrit), flush=True)
    return 0
