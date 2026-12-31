"""Un module de projet qui sert plusieurs versions à l'essai : un site fait de fichiers, un serveur par commit (docs/modules.md)."""

from atboard.socle import modules


def brancher():
    # Tout se construit et se sert sur cette machine. Si `construire` appelle un jour un service payant ou limité, retire `gratuit`.
    modules.apercus("module_apercu.apercu:preparer", "module_apercu.apercu:ranger", gratuit=True)
    modules.commande("apercu-construire", "module_apercu.apercu:cmd_construire", "(l'outil) construit et sert un aperçu, dans son unité")
