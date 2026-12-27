"""Un module de projet pour le Lab : ce qui se mesure en plus, et comment (docs/modules.md, « Le Lab »).

Le projet inventé ici a un atelier, `atelier.py`, qui répond en HTTP : `/` fait un travail, `/faites` dit combien il en a fait."""

from atboard.socle import modules


def brancher():
    modules.lab("cible", "atelier", titre="L'atelier", genre="processus", motif=r"python3? \S*atelier\.py")
    modules.lab("scenario", "rafale", titre="Sous une rafale de demandes", genres=("processus",), agir="module_lab.essai:rafale")
    modules.lab("mesure", "demandes", titre="Demandes servies", sens="plus", cumul=True, genres=("processus",), lire="module_lab.essai:faites")
    modules.lab("budget", "atelier.rafale.memoire", 200)
    # Joué par l'app elle-même : `atboardLab.scenario("defilement", …)` dans son code. `suite` : `atboard lab suite` le joue aussi.
    modules.lab("scenario", "defilement", titre="En faisant défiler la liste", genres=("page",), suite=True)
