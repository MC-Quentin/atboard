"""Le jumelage dans le service de la page : ses adresses, servies tant qu'il est allumé (`[jumelage] actif`, que la page ajuste).

Un projet montré dans la page d'un autre n'en ouvre pas : ses machines sont celles de cette page, et se jumellent là. Une page à l'essai non plus."""

from atboard.socle import ajustes, modules, reglages

ADRESSES = ("/__versions/jumelage/", "/__machine/", "/__versions/joindre/~machine")


def brancher():
    """Au démarrage, puis quand la page l'allume ou l'éteint. Éteint, son code n'est pas même lu, et aucune machine ne joint plus le service."""
    allume = ajustes.valeur("jumelage.actif") and not reglages.CHEZ and not reglages.ESSAI
    if allume == bool(modules.trouver_route("GET", ADRESSES[0])):
        return
    if not allume:
        return modules.oublier_routes(*ADRESSES)
    from atboard.jumelage import porte, routes

    routes.brancher()
    porte.brancher()
