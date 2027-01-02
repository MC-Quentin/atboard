"""La fiche d'un profil : quelle version, sur quoi, combien de temps. Deux profils ne se comparent qu'en le sachant (lab/comparer_traces.py).

Rien ne s'y devine. Ce que la trace dit d'elle-même s'y lit, la machine jumelée dit son nom et son navigateur, la personne qui importe un fichier dit de
quelle version il vient. Ce que personne ne dit reste « inconnu »."""

from atboard.apercu import commande
from atboard.lab import lire_trace, releves, traces, visee
from atboard.socle import reglages

INCONNUE = "inconnue"  # le mot qui dit qu'on ne sait pas de quelle version vient un fichier


def ranger(ici, nom, origine, coupee=False, **plus):
    """Ce fichier, chez les traces, avec sa fiche entière. Ce qu'on sait déjà (`plus`) passe avant ce que la trace dit d'elle."""
    dit = traces.ranger(ici, nom, origine, coupee, **plus)
    try:
        lues = lire_trace.conditions(traces.chemin(dit["id"]))
    except lire_trace.Illisible:  # l'afficheur lit plus de formes que le terminal : elle se garde, sans durée
        return dit
    return traces.completer(dit["id"], **{k: v for k, v in lues.items() if dit[k] in ("", None)})


def dite(mot, libre=False):
    """Les champs d'une fiche pour la version que nomme celui qui importe. Vide : la branche principale. `libre` : au terminal, toute version du projet,
    même une PR ou un commit ; dans la page, celles qu'elle propose."""
    if mot == INCONNUE:
        return {}
    if not libre or mot in ("", reglages.BRANCHE):
        vise = visee.choisie(mot)
        if vise["vue"] == visee.MAIN:
            return {"version": reglages.BRANCHE, "commit": releves.commit_de(reglages.MAIN)["commit"], "branche": reglages.BRANCHE, "dite": True}
        return {**visee.fiche(vise), "dite": True}
    vue = commande.trouver(mot)
    return {"version": vue["libelle"], "commit": vue["sha"], "branche": vue["branche"], "dite": True}


def version(dit):
    """« ma-tache (1a2b3c4d) » ; vide si on ne sait pas d'où elle vient."""
    commit = f"{str(dit['commit'])[:8]}{', modifié' if dit['modifie'] else ''}" if dit["commit"] else ""
    return (f"{dit['version']} ({commit})" if commit else dit["version"]) + (", d'après qui l'a importé" if dit["dite"] else "")


def duree(s):
    return "" if s is None else f"{s:.1f} s".replace(".", ",")


def en_clair(dit):
    """Les conditions, une par mot. Ce qui manque et compte se dit : la version, la machine, le navigateur."""
    branche = dit["branche"] if dit["branche"] and dit["branche"] != dit["version"] else ""
    return [x for x in (f"version {version(dit) or INCONNUE}", branche and f"branche {branche}", dit["machine"] or "machine inconnue", dit["navigateur"] or "navigateur inconnu", duree(dit["duree"]) or "durée inconnue",
                        dit["scenario"] and f"scénario « {dit['scenario']} »", {True: "construction réduite", False: "construction non réduite", None: ""}[dit["reduite"]], dit["ralenti"]) if x]  # fmt: skip
