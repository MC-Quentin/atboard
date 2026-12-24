"""Fermer une conversation dont l'agent a fini son tour : à la demande, ou parce qu'elle attend depuis des heures (la veille).

Une session muette garde des centaines de Mo, et ce qu'elle a lancé peut lui survivre : fermer, c'est rendre les deux (restes.py)."""

import time

from atboard.conversations import etat, restes, session, transcription
from atboard.moteurs import boite
from atboard.socle import reglages, systeme


def _au_repos(nom):
    """L'agent n'a plus rien à faire : ni autorisation demandée, ni commande qui tourne encore, et son journal n'a plus bougé
    depuis 5 s (un message peut venir de partir). Rend alors quand quelque chose s'y est passé pour la dernière fois, sinon None."""
    for racine in reglages.WT_RACINES:
        trouve = transcription.journal(f"{racine}/{nom}")
        if trouve:
            dit = etat.resume(f"{racine}/{nom}", True)
            if not dit or dit["etat"] != "attend" or dit["detail"] or time.time() - trouve[2] / 1e9 <= 5:
                return None
            fiche = systeme.session_ouverte(f"{racine}/{nom}")
            return max(dit["dernier"], *((fiche.get(k) or 0) / 1000 for k in ("startedAt", "statusUpdatedAt")))
    return None  # aucune conversation lisible : rien ne prouve qu'elle soit au repos


def fermer(nom, attente=0):
    """Ferme la session si l'agent attend : « close », « occupee » (après `attente` secondes), « absente » (pas dans ce
    tmux). Le worktree et le journal restent : `atboard reprendre` rouvre la conversation."""
    fin = time.monotonic() + attente
    while True:
        if not session.joignable(nom):
            return "absente"
        with session.verrou(nom):
            if _au_repos(nom):
                restes.fermer(nom)
                return "close"
        reste = fin - time.monotonic()
        if reste <= 0:
            return "occupee"
        time.sleep(min(10, reste))


def endormir(nom, avant):
    """Ferme cette session si rien ne s'y est passé depuis `avant` et que rien ne s'y perdrait : ni demande en attente, ni brouillon
    dans la saisie, ni programme qu'elle a laissé tourner (un serveur que quelqu'un regarde). Vrai si elle est fermée."""
    if not session.joignable(nom):
        return False
    with session.verrou(nom):
        dernier = _au_repos(nom)
        if not dernier or dernier > avant or not boite.tenue(nom) and session.prete(nom) or restes.laisses(nom):
            return False
        restes.fermer(nom)
    return True
