"""Fermer une conversation dont l'agent a fini son tour : à la demande, ou parce qu'elle attend depuis des heures (la veille) ; ou
la mettre en veille au geste du propriétaire, son agent d'abord arrêté.

Une session muette garde des centaines de Mo, et ce qu'elle a lancé peut lui survivre : fermer, c'est rendre les deux (restes.py)."""

import time

from atboard.conversations import arret, etat, restes, session, transcription
from atboard.moteurs import boite
from atboard.socle import commun, reglages, systeme

BROUILLON = "un brouillon attend dans sa saisie et se perdrait : envoie-le ou efface-le dans le terminal de la session"
PAS_AU_REPOS = "l'agent ne s'arrête pas : regarde ce qu'il fait dans sa conversation, puis réessaie"
PATIENCE = 25  # s pour l'arrêter, lui et ses sous-agents, et que son journal se taise


def _au_repos(nom, malgre=False):
    """L'agent n'a plus rien à faire : ni autorisation demandée, ni commande qui tourne encore (`malgre` : elle peut s'arrêter), et son
    journal n'a plus bougé depuis 5 s (un message peut venir de partir). Rend alors quand quelque chose s'y est passé pour la dernière
    fois, sinon None."""
    for racine in reglages.WT_RACINES:
        trouve = transcription.journal(f"{racine}/{nom}")
        if trouve:
            dit = etat.resume(f"{racine}/{nom}", True)
            occupe = dit and dit["detail"] and not (malgre and dit["detail"] == "arriere_plan")
            if not dit or dit["etat"] != "attend" or occupe or time.time() - trouve[2] / 1e9 <= 5:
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


def _en_route(nom, chemin):
    """Ce que fermer cette session arrêterait, par son nom : ses commandes d'arrière-plan, et les programmes qu'elle a détachés."""
    dit = etat.lire(chemin, True, 1) or {}
    fonds = [f["nom"] for f in dit.get("fonds") or []] or (["une commande d'arrière-plan"] if dit.get("detail") == "arriere_plan" else [])
    return [commun.court(x, 80) for x in dict.fromkeys(fonds + restes.nommer(restes.laisses(nom)))]


def mettre_en_veille(nom, chemin, malgre=False):
    """(ce qu'il en est, erreur), au geste du propriétaire. {"etat": "veille", "arret"} : sa session est fermée, et un message la rouvre
    là où elle en était ; `arret` : ce qu'il a fallu arrêter (arret.py), « message » d'abord, dont les mots lui reviennent ; None s'il
    n'y avait rien. {"etat": "reste", "programmes"} : elle reste ouverte, ces programmes s'arrêteraient avec elle ; `malgre` : il le veut.

    Ce qui la refuse se voit avant de rien couper : un dialogue ouvert, un brouillon."""
    if not session.joignable(nom):
        return None, session.HORS_TMUX
    arretes, fin = [], time.monotonic() + PATIENCE
    if not boite.tenue(nom) and (refus := session.prete(nom)):
        return None, BROUILLON if refus == session.BROUILLON else refus
    if not malgre and (programmes := _en_route(nom, chemin)):
        return {"etat": "reste", "programmes": programmes}, None
    while True:
        fait, erreur = arret.interrompre(nom, chemin)  # à chaque tour : un message en file relance l'agent qu'on vient d'arrêter
        if erreur and erreur != arret.RIEN:
            return None, erreur
        arretes += [fait] if fait else []
        with session.verrou(nom):
            dernier = _au_repos(nom, malgre)
            if dernier and time.time() - dernier > 5 and (boite.tenue(nom) or not session.prete(nom)):
                if not malgre and (programmes := _en_route(nom, chemin)):  # lancés pendant qu'il finissait
                    return {"etat": "reste", "programmes": programmes}, None
                restes.fermer(nom)
                return {"etat": "veille", "arret": "message" if "message" in arretes else arretes[0] if arretes else None}, None
        if time.monotonic() >= fin:
            return None, PAS_AU_REPOS
        time.sleep(0.5)
