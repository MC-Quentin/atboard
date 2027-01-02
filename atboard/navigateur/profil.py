"""Un profil entier, pris par le profileur du navigateur sur la machine jumelée, et ouvert dans l'afficheur du Lab. Les gestes sont ceux d'un agent
(`atboard navigateur profiler`), ou ceux du propriétaire, dans la fenêtre (navigateur/enregistrer.py). Ce que Chrome a écrit est gardé tel quel
(lab/traces.py)."""

import shutil

from atboard.jumelage import infos, registre, travaux
from atboard.lab import commande_trace, fiches, releves, traces
from atboard.socle import ajustes, reglages

SCENARIO = 300  # caractères


def commencer(ident, tache):
    """Ce que la machine dit de ce qui enregistre, la carte graphique et le navigateur : l'enregistrement est parti."""
    dit = travaux.demander(ident, tache, "tracer", {"etape": "commencer"})
    return {"carte": infos.texte((dit.get("carte") or {}).get("moteur")), "navigateur": infos.texte(dit.get("navigateur")), "machine": registre.machines()[ident]["infos"]["nom"]}


def finir(ident, tache, nom, conditions, scenario=""):
    """(la fiche de la trace, rangée ; ce qu'il faut en savoir)."""
    version = (travaux.lire(ident).get("ouverture") or {}).get("fiche") or {}
    fin = travaux.demander(ident, tache, "tracer", {"etape": "finir"})
    if not fin["fichier"]:
        raise travaux.Echec("trace", "la machine n'a rendu aucune trace")
    ici = traces.neuf()
    shutil.copyfile(fin["fichier"], ici)
    try:
        dit = fiches.ranger(ici, nom or tache or "app", "navigateur", coupee=fin.get("perdue") is True, tache=tache, scenario=scenario[:SCENARIO], **conditions, **version)
    except traces.Illisible as exc:
        raise travaux.Echec("trace", str(exc)) from None
    finally:
        traces.jeter(ici)
    dits = []
    if version.get("branche") == reglages.BRANCHE and version["commit"] != releves.commit_de(reglages.MAIN)["commit"]:
        dits.append(f"{reglages.BRANCHE} a avancé pendant que la fenêtre était ouverte : ce profil peut mêler deux versions")
    if dit["coupee"]:
        dits.append("la mémoire de la trace était pleine : sa FIN MANQUE. Enregistre moins longtemps")
    return dit, dits


def prendre(ident, tache, suite, nom="", scenario=""):
    """{"trace", "avertissements"} de ces gestes. Un geste manqué n'empêche pas de garder ce qui a été enregistré avant lui : il est dit."""
    if not ajustes.valeur("lab.actif"):
        raise travaux.Echec("lab", "le Lab est éteint sur ce projet : il s'allume dans la page, « Réglages », « Projets »")
    conditions, dits = commencer(ident, tache), []
    try:
        travaux.demander(ident, tache, "agir", {"suite": suite, "voir": False})
    except travaux.Echec as exc:
        if exc.raison in ("arretee", "fermee"):
            raise
        dits.append(f"un geste a manqué : {exc}")
    dit, plus = finir(ident, tache, nom, conditions, scenario)
    return {"trace": dit, "avertissements": dits + plus}


def en_clair(vu):
    return [*commande_trace.montrer(vu["trace"]), *(f"Attention : {x}" for x in vu["avertissements"])]
