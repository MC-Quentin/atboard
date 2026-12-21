"""Le départ d'une tâche, de sa demande au premier message de sa conversation : ce que la page montre en attendant.

Une fiche par tâche (`reglages.DEPARTS`, <nom>.json) : l'heure de la demande, où en est `atboard tache`
(« demarre », « lancee », « echec »), et pourquoi il a échoué. Dès que la conversation a un message, elle fait foi (« parle »)."""

import contextlib
import os
import time

from atboard import conversations
from atboard.socle import commun, reglages
from atboard.taches import registre

EN_ROUTE = "la tâche démarre encore : dans un instant"
SANS_WORKTREE = 180  # `atboard tache` renonce avant (120 s) : au-delà, il a été coupé
OUBLI = 86400


def _fiche(name):
    return f"{reglages.DEPARTS}/{name}.json"


def lire(name):
    return commun.lire_json(_fiche(name))


def noter(name, etat, **data):
    commun.ecrire_json(_fiche(name), {**commun.lire_json(_fiche(name)), "etat": etat, **data})


def ouvrir(name, cle="", brouillon=""):
    """La demande vient d'arriver : ce qui a pu porter ce nom avant ne compte plus."""
    commun.ecrire_json(_fiche(name), {"etat": "demarre", "t": time.time(), **({"cle": cle} if cle else {}), **({"brouillon": brouillon} if brouillon else {})})


def rouvrir(name):
    """La consigne d'un départ manqué, son worktree déjà là, vient d'être renvoyée : il recommence, et peut manquer encore."""
    noter(name, "lancee", t=time.time(), erreur=None, reprise=True)


def effacer(name):
    with contextlib.suppress(OSError):
        os.unlink(_fiche(name))


def _tous():
    try:
        noms = sorted(f[:-5] for f in os.listdir(reglages.DEPARTS) if f.endswith(".json"))
    except OSError:
        return {}
    return {n: commun.lire_json(_fiche(n)) for n in noms}


def pris():
    """Les noms donnés à une tâche dont le worktree n'existe peut-être pas encore."""
    return {n for n, d in _tous().items() if d.get("etat") == "demarre" and time.time() - d.get("t", 0) < SANS_WORKTREE}


def brouillons_partis():
    """Les marques (brouillons.py) de ceux dont la tâche est en train de partir : ils quittent la liste, et y reviennent si elle ne part pas."""
    return {d["brouillon"] for d in _tous().values() if d.get("brouillon") and d.get("etat") == "demarre" and time.time() - d.get("t", 0) < SANS_WORKTREE}


def deja(cle):
    """La tâche déjà partie avec cette clé : le même envoi, refait parce que sa réponse s'est perdue en route. Un départ mort sans
    worktree ne compte pas : il a le droit de repartir."""
    for name, d in _tous().items() if cle else ():
        if d.get("cle") == cle:
            vu = constater(name)
            if not vu or vu["etat"] != "echec" or vu["worktree"]:
                return name
    return None


def constater(name):
    """Où en est ce départ : {"etat": "demarre", "etape": worktree | dependances | session, "t"}, {"etat": "echec", "erreur",
    "worktree"}, ou None : aucun départ, ou la conversation a commencé."""
    d = commun.lire_json(_fiche(name))
    if not d.get("t") or d.get("etat") == "parle":
        return None
    chemin = f"{reglages.WT_ROOT}/{name}"
    journal = conversations.journal(chemin)
    if journal and journal[2] / 1e9 >= d["t"]:  # un journal plus ancien est celui d'une tâche retirée, du même nom
        # Claude Code y écrit d'abord ses propres notes : seul un message dit que la consigne est arrivée.
        if any(m["qui"] == "moi" for m in (conversations.lire(chemin, True) or {}).get("messages") or []):
            noter(name, "parle")
            return None
    la, erreur = os.path.isdir(chemin), d.get("erreur")
    if d.get("etat") != "echec":
        if d.get("etat") == "lancee" and not conversations.joignable(name):
            erreur = "la session s'est fermée avant de répondre"
        elif not la and time.time() - d["t"] > SANS_WORKTREE:
            erreur = "lancement interrompu"
        else:
            pret = d.get("reprise") or (commun.epoch(registre.reg_read(name).get("cree")) or 0) >= int(d["t"])  # écrit une fois les dépendances posées
            return {"etat": "demarre", "etape": "session" if la and pret else "dependances" if la else "worktree", "t": int(d["t"])}
    return {"etat": "echec", "erreur": erreur or "raison inconnue", "worktree": la, "t": int(d["t"])}


def en_route(name):
    """La session démarre (dépendances : 10 min au plus) et n'est pas encore dans son worktree : la croire arrêtée et la
    reprendre la couperait."""
    d = constater(name)
    return bool(d and d["etat"] == "demarre" and time.time() - d["t"] < 660)


def menage():
    for name, d in _tous().items():
        attend = d.get("etat") != "parle" and os.path.isdir(f"{reglages.WT_ROOT}/{name}")  # sa consigne peut encore être renvoyée
        if time.time() - d.get("t", 0) > OUBLI and not attend:
            if d.get("etat") in ("lancee", "parle"):
                conversations.brouillons.envoyes(d.get("cle"))  # sa clé s'oublie avec lui : plus rien ne les reconnaîtrait
            effacer(name)
