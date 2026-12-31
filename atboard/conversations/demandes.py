"""Quand le propriétaire a-t-il demandé autre chose ? Ce qui dit si un point confié à l'agent est encore entre ses mains, et si une demande
de l'agent a eu sa réponse."""

import re

from atboard.conversations import transcription
from atboard.socle import cache

POINT = re.compile(r"\[réf\. \w+\]")  # la page le met à chaque point qu'elle confie (page/js/reponses.js)
MESSAGE = re.compile(rb'"type": ?"user"|"queued_command"')
_LUS = cache.Recents()  # {journal: [octets lus, heure de la dernière autre demande, heure de sa dernière parole]}


def autre_demande(chemin):
    """L'heure du dernier message du propriétaire qui a ouvert un tour sans confier de point ; 0 s'il n'y en a pas. Un message envoyé
    pendant que l'agent travaille s'ajoute à son tour, il n'en ouvre pas."""
    return _lire(chemin)[1]


def derniere_parole(chemin):
    """L'heure du dernier message du propriétaire, même envoyé pendant que l'agent travaille, ou de sa dernière réponse à une question ; 0 : aucun.
    Un point confié d'un geste (« Corriger ») ne répond à rien."""
    return _lire(chemin)[2]


def _lire(chemin):
    """Le journal n'est lu qu'une fois, puis au fil de l'eau."""
    trouve = transcription.journal(chemin)
    if not trouve:
        return [0, 0, 0]
    lu = _LUS.get(trouve[1])
    if not lu or trouve[3] < lu[0]:  # jamais lu, ou réécrit plus court
        lu = _LUS[trouve[1]] = [0, 0, 0]
    with open(trouve[1], "rb") as f:
        f.seek(lu[0])
        for ligne in f:
            if not ligne.endswith(b"\n"):  # en cours d'écriture : la prochaine fois
                break
            lu[0] += len(ligne)
            if not MESSAGE.search(ligne) or b'"tool_result"' in ligne and b'"answers"' not in ligne:
                continue
            faits = transcription.lire_faits(ligne)
            dits = [x[1] for x in faits if x[0] == "moi" and not POINT.search(x[3])]
            if ("tour", "travaille") in faits:
                lu[1] = max([lu[1], *dits])
            lu[2] = max([lu[2], *dits, *(x[1] for x in faits if x[0] == "reponse")])
    return lu
