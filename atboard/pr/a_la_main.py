"""Les contrôles qu'aucun programme ne fait : essayer sur un vrai téléphone, mesurer un temps de chargement…

Le module du projet les associe à ses composants (point « impact », docs/modules.md) ; ce que touche une PR dit lesquels sont à faire (impact/calcul.py,
`retenir`). Ils s'ajoutent à sa liste (controles.py), « pas fait » tant que le propriétaire ne les a pas cochés pour CE commit : le code change, ils sont
à refaire. Rien par défaut, et rien ne bloque.

Un seul fichier, `controles-main.json`, dans le dossier à part de l'état : ce que chaque version demande, et ce qui a été coché."""

import hashlib
import os
import time

from atboard.socle import commun, reglages

CLE = "main-"  # le début de la clé de chacun, dans la liste de contrôles
GARDES = 300  # versions, et PR, gardées


def _fichier():
    return f"{reglages.STATE}/{reglages.A_PART}/controles-main.json"


def cle_de(nom):
    return CLE + hashlib.sha256(" ".join(nom.casefold().split()).encode()).hexdigest()[:12]


def _table(garde, nom):
    return garde[nom] if isinstance(garde.get(nom), dict) else {}


def _changer(changer):
    """`changer(versions, faits)` : les deux tables, relues, changées et réécrites d'un seul tenant."""
    dossier = f"{reglages.STATE}/{reglages.A_PART}"
    os.makedirs(dossier, exist_ok=True)
    with commun.verrou(dossier, ".controles-main"):
        garde = commun.lire_json(_fichier())
        versions, faits = _table(garde, "versions"), _table(garde, "faits")
        changer(versions, faits)
        commun.ecrire_json(_fichier(), {"versions": dict([*versions.items()][-GARDES:]), "faits": dict([*faits.items()][-GARDES:])})


def demandes(tete):
    """[{cle, nom, composants}] : ce que cette version demande, d'après le dernier calcul."""
    vus = _table(commun.lire_json(_fichier()), "versions").get(tete)
    return [x for x in vus if isinstance(x, dict) and x.get("cle") and x.get("nom")] if isinstance(vus, list) else []


def retenir(tete, controles):
    """Ce que cette version demande. Vrai si c'est neuf : ce que la page montrait de cette PR a changé."""
    if reglages.ESSAI or controles == demandes(tete):  # une page à l'essai n'écrit rien de durable
        return False

    def poser(versions, _):
        versions.pop(tete, None)
        if controles:
            versions[tete] = controles

    _changer(poser)
    return True


def cocher(numero, tete, cle, fait):
    """Le propriétaire dit avoir fait ce contrôle sur cette version, ou se reprend. ValueError si cette version ne le demande pas."""
    if type(numero) is not int or numero <= 0 or not isinstance(tete, str) or not isinstance(fait, bool) or cle not in [x["cle"] for x in demandes(tete)]:
        raise ValueError("ce contrôle n'est pas demandé pour cette version : relis la PR")
    if reglages.ESSAI:
        raise ValueError("une page à l'essai n'écrit rien")

    def poser(_, faits):
        siens = faits.pop(str(numero), None)
        siens = siens if isinstance(siens, dict) else {}
        if fait:
            siens[cle] = {"tete": tete, "t": int(time.time())}
        else:
            siens.pop(cle, None)
        if siens:
            faits[str(numero)] = siens

    _changer(poser)


def etats(numero, tete):
    """[{cle, nom, composants, fait, avant}] : `fait` : quand il l'a coché pour cette version ; `avant` : il l'avait fait sur une autre."""
    siens = _table(_table(commun.lire_json(_fichier()), "faits"), str(numero))
    out = []
    for x in demandes(tete):
        vu = siens.get(x["cle"]) or {}
        out.append({**x, "fait": vu.get("t") if vu.get("tete") == tete else None, "avant": bool(vu) and vu.get("tete") != tete})
    return out
