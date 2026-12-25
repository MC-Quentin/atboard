"""Le crochet `PermissionRequest` d'une session lancée par `atboard` : poser, à son lancement ; tenir chaque demande ; dire qu'elle attend,
puis qu'elle n'attend plus."""

import contextlib
import json
import os
import shlex
import signal
import subprocess
import sys

from atboard.conversations import attentes
from atboard.socle import reglages

DELAI = 7 * 86400  # le crochet s'arrête alors sans rien décider : la demande reste ouverte dans l'app Claude


def reglage_session(name):
    """Les options de `claude` qui posent le crochet pour CETTE session : aucun réglage des comptes ni du dépôt ne change."""
    atboard = reglages.ATBOARD if reglages.INSTALLE else reglages.COMMANDE
    crochet = {"type": "command", "command": f"{shlex.quote(atboard)} hook-demande {shlex.quote(name)}", "timeout": DELAI}
    return ["--settings", json.dumps({"hooks": {"PermissionRequest": [{"hooks": [crochet]}]}})]


def accorder():
    """Met d'accord avec ce qui attend vraiment le relevé (traitements.json) et Discord : pr/questions.py. Dans un processus à lui, sans
    l'attendre : Discord peut être lent, la réponse de l'agent non ; et le crochet peut finir aussitôt."""
    with contextlib.suppress(OSError):
        subprocess.Popen([sys.executable, "-m", "atboard.pr.questions"], cwd=reglages.OUTIL, env={**os.environ, "ATBOARD_CONFIG": reglages.CONFIG or ""},
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)  # fmt: skip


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
    dite = []  # à peine posée, à peine répondue : personne n'a besoin de le savoir
    try:
        ecrit = attentes.tenir(demande, claude, lambda _: (dite.append(True), accorder()))
        if ecrit:
            print(json.dumps(ecrit), flush=True)
    finally:
        if dite:
            accorder()  # sa fiche est partie : son message s'efface
    return 0
