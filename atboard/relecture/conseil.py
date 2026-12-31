"""À qui confier une relecture : de préférence à un fournisseur qui n'a pas écrit ce code, un autre modèle voit ce que l'auteur n'a pas vu.

Un conseil, jamais un départ : la relecture reste à la demande du propriétaire, et il la confie à qui il veut."""

import time

from atboard.moteurs import quotas
from atboard.relecture import relecteurs
from atboard.socle import commun, comptes, connecteurs, reglages


def conseiller(auteurs, releves):
    """{relecteur, raison}, ou None : auteur inconnu, ou aucun autre fournisseur n'a de quota connu. `auteurs` : les comptes qui ont travaillé à
    cette PR ; `releves` : quotas.quotas(). De plusieurs, le premier dans l'ordre des réglages (`[relecture] relecteur` d'abord)."""
    ont_ecrit = [connecteurs.CONNECTEURS[c].nom for c in dict.fromkeys(comptes.connecteur(a) for a in auteurs if a)]
    if not ont_ecrit:
        return None
    pauses, now = commun.lire_json(reglages.PAUSES), time.time()
    for r in relecteurs.disponibles():
        lu = releves.get(r)
        if connecteurs.CONNECTEURS[comptes.connecteur(r)].nom in ont_ecrit or pauses.get(r, 0) > now or not lu or now - lu["releve"] > quotas.RECENT:
            continue
        limite = quotas.serree(lu, comptes.defaut(r)["modele"])
        if limite and limite.part < quotas.BIENTOT:
            return {"relecteur": r, "raison": f"{commun.enumerer(ont_ecrit)} {'ont' if len(ont_ecrit) > 1 else 'a'} écrit ce code ; {reglages.RELECTEURS[r]} a utilisé {round(limite.part)} % {limite.dite}"}
    return None
