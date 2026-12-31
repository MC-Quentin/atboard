"""Un module de projet qui livre sans aucun agent : il construit, contrôle, attend l'accord, bascule, sait revenir en arrière et rend compte (docs/modules.md)."""

from atboard.socle import modules

from . import livrer


def brancher():
    modules.brancher("donnees", livrer.completer)
    modules.livraison("module_livraison.livrer:preparer", basculer="module_livraison.livrer:basculer", revenir="module_livraison.livrer:revenir")
    modules.commande("etape-livraison", "module_livraison.livrer:cmd_etape", "(lancée par la page) construit un commit, ou le met en service")
