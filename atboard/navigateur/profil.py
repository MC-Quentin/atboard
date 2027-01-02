"""Un profil entier, pris par le profileur du navigateur sur la machine jumelée, et ouvert dans l'afficheur du Lab. Les gestes sont ceux d'un agent
(`atboard navigateur profiler`), ou ceux du propriétaire, dans la fenêtre (navigateur/enregistrer.py). Ce que Chrome a écrit est gardé tel quel
(lab/traces.py)."""

import shutil

from atboard.jumelage import travaux
from atboard.lab import commande_trace, traces
from atboard.socle import ajustes


def commencer(ident, tache):
    """La carte graphique qui rend cette page : l'enregistrement est parti."""
    return travaux.demander(ident, tache, "tracer", {"etape": "commencer"})["carte"]


def finir(ident, tache, nom, carte):
    """(la fiche de la trace, rangée ; ce qu'il faut en savoir)."""
    ouverture = travaux.lire(ident).get("ouverture") or {}
    fin = travaux.demander(ident, tache, "tracer", {"etape": "finir"})
    if not fin["fichier"]:
        raise travaux.Echec("trace", "la machine n'a rendu aucune trace")
    ici = traces.neuf()
    shutil.copyfile(fin["fichier"], ici)
    try:
        dit = traces.ranger(ici, nom or tache or "app", "navigateur", coupee=fin.get("perdue") is True, tache=tache, version=str(ouverture.get("version") or ""), carte=str(carte.get("moteur") or "")[:200])
    except traces.Illisible as exc:
        raise travaux.Echec("trace", str(exc)) from None
    finally:
        traces.jeter(ici)
    return dit, ["la mémoire de la trace était pleine : sa FIN MANQUE. Enregistre moins longtemps"] if dit["coupee"] else []


def prendre(ident, tache, suite, nom=""):
    """{"trace", "avertissements"} de ces gestes. Un geste manqué n'empêche pas de garder ce qui a été enregistré avant lui : il est dit."""
    if not ajustes.valeur("lab.actif"):
        raise travaux.Echec("lab", "le Lab est éteint sur ce projet : il s'allume dans la page, « Réglages », « Projets »")
    carte, dits = commencer(ident, tache), []
    try:
        travaux.demander(ident, tache, "agir", {"suite": suite, "voir": False})
    except travaux.Echec as exc:
        if exc.raison in ("arretee", "fermee"):
            raise
        dits.append(f"un geste a manqué : {exc}")
    dit, plus = finir(ident, tache, nom, carte)
    return {"trace": dit, "avertissements": dits + plus}


def en_clair(vu):
    return [*commande_trace.montrer(vu["trace"]), *(f"Attention : {x}" for x in vu["avertissements"])]
