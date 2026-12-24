"""Un module de projet qui dit ses livraisons et prend la suite d'une mise à jour préparée (docs/modules.md)."""

from atboard.socle import modules

from . import livrer


def brancher():
    modules.brancher("donnees", livrer.completer)
    modules.livraison("module_livraison.livrer:preparer")  # bascule=True seulement si `preparer` met elle-même en production
