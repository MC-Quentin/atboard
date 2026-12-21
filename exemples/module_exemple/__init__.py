"""Un module de projet, le plus petit qui serve : les étiquettes (tags) du dépôt, dites à la commande et à la page.

Ce qu'il apporte, déclaré par `brancher()` (atboard/socle/modules.py, docs/modules.md) :

    atboard jalons          une commande : les étiquettes du dépôt du projet et le commit que chacune désigne
    donnees["jalons"]       une donnée : la page tire un trait au-dessus de ces commits, dans son historique

Le brancher, dans le fichier de réglages de l'installation :

    [modules]
    chemins = ["/srv/projet/outil"]     # le dossier qui CONTIENT le paquet, pas le paquet lui-même
    noms = ["module_exemple"]

Ce code tourne dans les programmes de l'outil, avec leurs droits : il se relit comme le reste du projet.
"""

from atboard.socle import modules

from . import jalons


def brancher():
    """Appelée une fois par programme de l'outil, à son démarrage : elle DÉCLARE, et ne fait rien d'autre. Toute
    commande `atboard …` la traverse, comme le service de la page : ce qui coûte attend d'être demandé."""
    # Une commande : son nom, où la trouver (« paquet.module:fonction »), sa ligne dans `atboard aide`.
    modules.commande("jalons", "module_exemple.jalons:cmd_jalons", "les étiquettes (tags) du projet et leur commit")
    # Un point de branchement : la fonction est appelée chaque fois que le service de la page refait ses données.
    modules.brancher("donnees", jalons.completer)
