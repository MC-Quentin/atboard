"""Ce que le propriétaire a réglé et tranché sur la mémoire, hors du dépôt : `memoire.json`, dans l'état de l'installation.

    dossiers   les dossiers de notes choisis ; sans la clé, ceux d'usage (dossiers.py)
    epingles   [chemin] des notes que reçoivent les prochains agents, dans l'ordre où elles ont été épinglées (epingles.py)
    refus      [{tache, chemin, apres, titre, t}] : cette version-là d'une note, proposée par cette tâche, est refusée (propositions.py)
    vues       {tâche finie: t} : ses décisions ont été gardées ou écartées, elles ne se proposent plus (decisions.py)
    origines   {commit: {tache, titre, pr}} des commits que la mémoire a posés pour une tâche : git ne les y relie pas (origines.py)"""

import os
import time

from atboard.socle import commun, reglages

REFUS, VUES, ORIGINES = 300, 500, 1000  # gardés, les plus récents


def _fichier():
    return f"{reglages.STATE}/{reglages.A_PART}/memoire.json"


def lire(cle, genre):
    """Cette clé, si elle est de ce genre ; vide sinon : un fichier abîmé ne règle rien."""
    dit = commun.lire_json(_fichier()).get(cle)
    return dit if isinstance(dit, genre) else genre()


def changer(geste):
    """Relit, change (`geste(état)`), réécrit d'un seul tenant. ValueError : cette page n'est qu'à l'essai."""
    if reglages.ESSAI:
        raise ValueError("cette page est à l'essai : ce choix se fait depuis celle qui est installée")
    os.makedirs(f"{reglages.STATE}/{reglages.A_PART}", mode=0o755, exist_ok=True)
    with commun.verrou(f"{reglages.STATE}/{reglages.A_PART}", ".memoire"):
        etat = commun.lire_json(_fichier())
        geste(etat)
        commun.ecrire_json(_fichier(), {cle: dit for cle, dit in etat.items() if dit})


def _borner(dits, combien):
    return dict(list(dits.items())[-combien:])


# ── Les refus ──────────────────────────────────────────────────────────────────────────────────


def refuses():
    return [x for x in lire("refus", list) if isinstance(x, dict) and isinstance(x.get("chemin"), str) and isinstance(x.get("apres"), str)]


def refuser(tache, chemin, apres, titre):
    neuf = {"tache": tache, "chemin": chemin, "apres": apres, "titre": titre, "t": int(time.time())}
    changer(lambda etat: etat.update(refus=[*_sans(etat, chemin, apres), neuf][-REFUS:]))


def accepter(chemin, apres):
    """Cette version n'est plus refusée, quelle que soit la tâche qui l'avait proposée."""
    changer(lambda etat: etat.update(refus=_sans(etat, chemin, apres)))


def _sans(etat, chemin, apres):
    dits = etat.get("refus")
    return [x for x in dits if isinstance(x, dict) and (x.get("chemin"), x.get("apres")) != (chemin, apres)] if isinstance(dits, list) else []


# ── Les tâches ─────────────────────────────────────────────────────────────────────────────────


def voir(tache):
    """Ses décisions sont tranchées."""
    changer(lambda etat: etat.update(vues=_borner({**_dict(etat, "vues"), tache: int(time.time())}, VUES)))


def venir_de(commit, tache, titre, pr):
    changer(lambda etat: etat.update(origines=_borner({**_dict(etat, "origines"), commit: {"tache": tache, "titre": titre, "pr": pr}}, ORIGINES)))


def _dict(etat, cle):
    return etat[cle] if isinstance(etat.get(cle), dict) else {}
