"""Ce que partagent ceux qui cherchent où mène un import : les genres de liens, et les chemins d'un dépôt.

Un lien porte son genre, qui dit s'il est lu ou supposé :

    import      lu : l'import est écrit, et mène à ce fichier
    projet      dit par le module du projet (docs/modules.md)
    entree      supposé : l'import nomme un paquet dont l'entrée n'est pas dans le dépôt (elle se construit) ; ce fichier est sans doute sa source
    paquet      supposé : l'import nomme ce paquet, et rien ne dit lequel de ses fichiers
    nom         supposé : rien ne dit où chercher ce nom, et un seul endroit du dépôt le porte
    manifeste   supposé : ce paquet dit dépendre de l'autre, et aucun import lu ne le montre
    graphe      supposé : le graphe que donne le projet le suppose, ou le disait avant que ce fichier change

`vers` finit par « / » quand c'est un dossier entier."""

import posixpath

IMPORT, PROJET, ENTREE, PAQUET, NOM, MANIFESTE, GRAPHE = "import", "projet", "entree", "paquet", "nom", "manifeste", "graphe"
SURS = (IMPORT, PROJET)


def joindre(*morceaux):
    """Un chemin du dépôt, ou None s'il en sort. « » : sa racine."""
    chemin = posixpath.normpath(posixpath.join(*morceaux))
    return None if chemin.startswith(("../", "/")) or chemin == ".." else "" if chemin == "." else chemin


def dossier_de(chemin):
    return chemin.rpartition("/")[0]


def au_dessus(dossier):
    """Ce dossier, puis ceux qui le contiennent, jusqu'à la racine (« »)."""
    while dossier:
        yield dossier
        dossier = dossier_de(dossier)
    yield ""
