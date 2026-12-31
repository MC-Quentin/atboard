"""À la suite du relevé des jetons, toutes les 2 min : prévenir le propriétaire qu'un compte arrive au bout de son quota, avant qu'il ne
s'arrête au milieu d'une tâche.

Seuls les comptes dont un agent travaille en ce moment sont demandés, au plus toutes les 10 min, et 4 min quand la limite approche
(moteurs/quotas.py) ; les autres ne le sont que s'il faut en proposer un. Un message par limite, jusqu'à sa remise à zéro. Rien ne change
de compte tout seul : la page montre la tâche avec, déjà prête, la passation à celui qui a de la place."""

import time
import urllib.parse

from atboard import conversations
from atboard.discord import niveaux
from atboard.moteurs import choix, quotas
from atboard.socle import commun, comptes, depot, reglages, systeme

MEME = 3600  # s : l'heure de remise à zéro d'une même limite bouge un peu d'un relevé à l'autre
IMMINENTE = 600  # s : remise à zéro dans l'instant, il n'y a rien à décider


def au_travail():
    """{compte: [(tâche, modèle)]} des agents qui travaillent en ce moment, ou attendent leurs sous-agents ; dans une discussion aussi."""
    procs, out = systeme.processes()[0], {}
    for nom, chemin in depot.dossiers().items():
        vu = conversations.resume(chemin, True) if systeme.session_alive(chemin, procs) else None
        if vu and (vu["etat"] == "travaille" or vu["detail"]):
            out.setdefault(vu["compte"], []).append((nom, vu["modele"] or ""))
    return out


def verifier():
    travail = au_travail()
    if not travail:
        return
    quotas.relever(travail, presse=True)
    lus, now = quotas.quotas(), time.time()
    serres = {}  # {(compte, clé de la limite): (la limite, ses tâches)} : celle d'un modèle ne concerne que les tâches qui l'emploient
    for compte, taches in travail.items():
        for nom, modele in taches:
            limite = quotas.bientot(lus.get(compte), modele)
            if limite and limite.fin - now > IMMINENTE:
                serres.setdefault((compte, limite.cle), (limite, []))[1].append((nom, modele))
    neuves = _pas_encore_dites(serres, now)
    if not neuves:
        return
    quotas.relever()  # à qui passer la main : ce qui reste aux autres, d'aujourd'hui
    lus = quotas.quotas()
    for compte, cle in neuves:
        limite, taches = serres[compte, cle]
        seule = any(depot.en_lecture(depot.place(nom)) for nom, _ in taches)  # une discussion parmi elles : celui qu'on propose doit lui aller aussi
        niveaux.signaler("question", message(compte, limite, taches, choix.proposer(compte, lus, taches[0][1], lecture=seule)))


def _pas_encore_dites(serres, now):
    """Celles dont il n'a pas été prévenu, notées comme dites ; les autres remises à zéro s'oublient."""
    neuves = []
    with quotas.tenir() as etat:
        etat["dits"] = {k: fin for k, fin in etat["dits"].items() if fin > now}
        for (compte, cle), (limite, _) in serres.items():
            if abs(etat["dits"].get(f"{compte}/{cle}", 0) - limite.fin) > MEME:
                neuves.append((compte, cle))
            etat["dits"][f"{compte}/{cle}"] = limite.fin
    return neuves


def _tache(nom):
    titre = commun.court(commun.lire_json(f"{reglages.REGISTRE}/{nom}.json").get("titre") or nom.replace("-", " "))
    return f"[{titre}](<{reglages.ADRESSE_PAGE}#ouvrir={urllib.parse.quote(nom, safe='')}>)"


def message(compte, limite, taches, autre):
    fin = time.strftime("à %H:%M" if limite.fin - time.time() < 86400 else "le %d/%m à %H:%M", time.localtime(limite.fin))
    ou = "est au bout" if limite.part >= 100 else "arrive au bout"
    dit = f"⏳ **{comptes.nom(compte)}** {ou} de son quota : {round(limite.part)} % {limite.dite}, remise à zéro {fin} (heure de la machine)."
    dit += f" Au travail : {commun.enumerer([_tache(nom) for nom, _ in taches])}."
    if not autre:
        return f"{dit} Aucun autre compte n'a de place connue."
    return f"{dit} {autre['phrase']} Ouvre la tâche pour lui passer la main : la passation est prête, rien ne change sans toi."
