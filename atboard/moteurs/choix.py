"""Quel compte proposer à la place d'un autre, et pourquoi, en une phrase.

Une proposition a toujours une raison : le compte choisi approche de sa limite et un autre a de la place, ou ce genre de tâche coûte
nettement moins ailleurs. Sans raison, ou sans assez de données, il n'y en a pas : un compte dont le quota ne se lit pas (quotas.py) n'est
jamais proposé, et un chiffre trop vieux ne compte pas. Rien ne change tout seul : le propriétaire choisit."""

import time

from atboard.moteurs import lecture as seule
from atboard.moteurs import quotas
from atboard.socle import comptes, connecteurs, systeme

TENDU, LIBRE = 80, 60  # % utilisés : à partir d'où un compte est serré, jusqu'où un autre a de la place
MOINS_CHER = 0.6  # de ce que coûte le compte choisi : un écart plus petit ne vaut pas de changer


def modele_chez(compte, modele):
    """Le nom que ce compte donne à ce modèle (« opus » pour « claude-opus-5-6 ») ; « » : il ne l'a pas."""
    return next((m for m in comptes.modeles(compte) if modele and m.lower() in modele.lower()), "")


def libres(sauf, releves, modele="", lecture=False):
    """[(compte, sa limite la plus serrée)] de ceux qui ont de la place, d'après un relevé récent : d'abord ceux qui font comme `sauf`. `lecture` :
    seulement ceux qu'on sait tenir en lecture seule (moteurs/lecture.py), pour une discussion."""
    now, out = time.time(), []
    for c in comptes.tous():
        lu = releves.get(c)
        if c == sauf or not lu or now - lu["releve"] > quotas.RECENT or not systeme.pret(c) or lecture and seule.refus(c):
            continue
        limite = quotas.serree(lu, modele_chez(c, modele) or comptes.defaut(c)["modele"])
        if limite and limite.part <= LIBRE:
            out.append((c, limite))
    return sorted(out, key=lambda x: (comptes.connecteur(x[0]) != comptes.connecteur(sauf), bool(modele) and not modele_chez(x[0], modele), x[1].part))


def _utilise(limite):
    return f"{round(limite.part)} % {limite.dite}"


def _sait(autre, actuel, modele):
    """Ce que ce compte sait faire, comparé à celui qu'il remplacerait."""
    ici, la = comptes.connecteur(actuel), comptes.connecteur(autre)
    if ici == la:
        if set(comptes.modeles(actuel)) <= set(comptes.modeles(autre)) or not modele:
            return "il a les mêmes modèles"
        return f"il a aussi {modele_chez(autre, modele).capitalize()}" if modele_chez(autre, modele) else f"il n'a pas {(modele_chez(actuel, modele) or modele).capitalize()}"
    return f"il travaille avec {connecteurs.CONNECTEURS[la].agent}" + (", sans questions à choix dans la page" if ici == connecteurs.CLAUDE else "")


def _montant(x):
    return f"{x['cout']:.0f} $" if x["cout"] >= 10 else f"{x['cout']:.2f} $".replace(".", ",")


def _cout(x, genre):
    quoi = "ce genre de tâche" if genre else "une tâche"
    pris = _montant(x) if x["cout"] is not None else f"{x['traites'] / 1e6:.1f} M jetons".replace(".", ",")
    return f"{quoi} y prend d'habitude {pris} ({x['combien']} tâches)"


def proposer(actuel, releves, modele="", habitudes=None, genre=False, lecture=False):
    """{compte, phrase, limite} de celui qui vaudrait mieux que `actuel`, ou None. `releves` : quotas.quotas() ; `modele` : celui de la tâche,
    sinon celui que ce compte prend sans choix ; `habitudes` : {compte: {combien, cout, traites}} de ce genre de tâche (jetons/releve.py),
    `genre` : on sait duquel il s'agit ; `lecture` : pour une discussion (`libres`). `limite` : le modèle dont la limite est la raison, « » si elle vaut pour tous."""
    modele, habitudes = modele or comptes.defaut(actuel)["modele"], habitudes or {}
    serree, places, ici = quotas.serree(releves.get(actuel), modele), libres(actuel, releves, modele, lecture), habitudes.get(actuel)
    if not places:
        return None
    if serree and serree.part >= TENDU:
        autre, limite = places[0]
        raisons = [f"{comptes.nom(actuel)} a utilisé {_utilise(serree)}, {comptes.nom(autre)} {_utilise(limite)}"]
        if habitudes.get(autre):
            raisons.append(_cout(habitudes[autre], genre))
    else:
        moins = [(c, x) for c, x in places if ici and ici["cout"] and (habitudes.get(c) or {}).get("cout") and habitudes[c]["cout"] <= MOINS_CHER * ici["cout"]]
        if not moins:
            return None
        autre, limite = min(moins, key=lambda x: habitudes[x[0]]["cout"])
        raisons = [f"avec {comptes.nom(autre)}, {'ce genre de tâche' if genre else 'une tâche'} prend d'habitude {_montant(habitudes[autre])} ({habitudes[autre]['combien']} tâches), "
                   f"contre {_montant(ici)} avec {comptes.nom(actuel)} ({ici['combien']})", f"il a utilisé {_utilise(limite)}"]  # fmt: skip
        serree = None
    phrase = " ; ".join([*raisons, _sait(autre, actuel, modele)])
    return {"compte": autre, "phrase": phrase[0].upper() + phrase[1:] + ".", "limite": serree.cle if serree and serree.cle not in ("fenetre", "semaine") else ""}
