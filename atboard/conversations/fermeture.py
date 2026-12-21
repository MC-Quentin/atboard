"""Fermer une conversation dont l'agent a fini son tour."""

import time

from atboard.conversations import etat, session, transcription
from atboard.socle import reglages


def _au_repos(nom):
    """L'agent n'a plus rien à faire : ni autorisation demandée, ni commande qui tourne encore, et son journal n'a plus bougé
    depuis 5 s (un message peut venir de partir)."""
    for racine in reglages.WT_RACINES:
        trouve = transcription.journal(f"{racine}/{nom}")
        if trouve:
            dit = etat.resume(f"{racine}/{nom}", True)
            return bool(dit and dit["etat"] == "attend" and not dit["detail"] and time.time() - trouve[2] / 1e9 > 5)
    return False  # aucune conversation lisible : rien ne prouve qu'elle soit au repos


def fermer(nom, attente=0):
    """Ferme la session si l'agent attend : « close », « occupee » (après `attente` secondes), « absente » (pas dans ce
    tmux). Le worktree et le journal restent : `atboard reprendre` rouvre la conversation."""
    fin = time.monotonic() + attente
    while True:
        if not session.joignable(nom):
            return "absente"
        with session.verrou(nom):
            if _au_repos(nom):
                session.tmux("kill-session", "-t", f"={nom}")
                return "close"
        reste = fin - time.monotonic()
        if reste <= 0:
            return "occupee"
        time.sleep(min(10, reste))
