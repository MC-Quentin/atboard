"""Les décisions des tâches finies qui peuvent devenir une note : celles que leurs agents, ou le propriétaire, ont notées dans leur fiche
(contexte/fiche.py) et que personne n'a retirées.

Rien n'est résumé ni récrit : les phrases sont celles de la fiche. Le propriétaire coche celles qui méritent de durer, choisit où ; la page lui
ouvre alors une note préparée, qu'il retouche, compare et confirme comme toute autre (ecrire.py). La fiche reste hors du dépôt ; la note, elle,
est lue par tous ceux qui le lisent."""

import time

from atboard.contexte import archives, fiche
from atboard.memoire import ecrire, etat
from atboard.socle import commun

JOURS, MONTREES = 30, 20  # au-delà, une tâche finie n'a plus rien à proposer ; ses décisions restent dans sa fiche


def _de(nom):
    return [{"id": p["id"], "texte": p["texte"]} for p in fiche.ouverts(fiche.lire(nom), "decision")]


def lister():
    """[{tache, titre, t, pr, decisions}] des tâches finies depuis peu, dont les décisions n'ont été ni gardées ni écartées."""
    vues, out = etat.lire("vues", dict), []
    for x in archives.lister():  # la dernière d'abord
        if time.time() - x["t"] > JOURS * 86400 or len(out) == MONTREES:
            break
        if x["nom"] not in vues and (dites := _de(x["nom"])):
            out.append({"tache": x["nom"], "titre": x["titre"], "t": x["t"], "pr": x["pr"], "decisions": dites})
    return out


def finie(tache):
    """Ce que sa fiche garde d'une tâche finie, ou ValueError."""
    trouve = next((x for x in archives.lister() if x["nom"] == tache), None)
    if not trouve:
        raise ValueError("cette tâche n'est pas finie, ou n'a rien gardé")
    return trouve


def _pr(x):
    return f", PR #{x['pr']}" if x["pr"] else ""


def preparer(index, tache, points, chemin="", dossier=""):
    """{titre, texte, …} : la note que feraient ces décisions, à la suite de `chemin` ou dans une note neuve de `dossier`. Rien ne s'écrit."""
    x = finie(tache)
    gardees = [p["texte"] for p in _de(tache) if p["id"] in points]
    if not gardees:
        raise ValueError("choisis au moins une décision")
    titre, jour = commun.court(" ".join(str(x["titre"]).split()), 90), time.strftime("%Y-%m-%d", time.gmtime(x["t"]))
    dit = "\n".join(f"- {texte}" for texte in gardees) + f"\n\nOrigine : tâche « {titre} »{_pr(x)}, {jour}.\n"
    if not chemin:
        return {"chemin": "", "dossier": dossier if dossier in ecrire.lieux(index) else next(iter(ecrire.lieux(index)), ""), "titre": titre, "avant": "", "commit": index.commit, "texte": f"# {titre}\n\n{dit}"}
    note, texte, _ = ecrire.brute(index, chemin)
    return {"chemin": chemin, "titre": note.titre, "avant": note.blob, "commit": index.commit, "texte": f"{texte.rstrip()}\n\n## {titre}\n\n{dit}"}


def message(tache):
    """La fin du message du commit, qui dit d'où viennent ces décisions."""
    x = finie(tache)
    return f"Décisions de la tâche « {ecrire.nu(x['titre'])} »{_pr(x)}."


def garder(commit, tache):
    x = finie(tache)
    etat.venir_de(commit, tache, x["titre"], x["pr"])
    etat.voir(tache)


def ecarter(tache):
    """Aucune ne mérite une note : elles ne se proposent plus. Elles restent dans la fiche."""
    finie(tache)
    etat.voir(tache)
