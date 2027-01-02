"""Le Lab dans le service de la page : ses adresses, servies tant qu'il est allumé (`[lab] actif`, que la page ajuste)."""

from atboard.socle import ajustes, modules
from atboard.versions import apercus, lancer

ADRESSES = ("/__versions/lab/", "/__vue/lab/", "/__versions/joindre/~lab-profil", "/__versions/joindre/~lab-trace")


def brancher():
    """Au démarrage, puis quand la page l'allume ou l'éteint. Éteint, son code n'est pas même lu. Il reçoit de quoi se lancer dans une unité, et
    mener un appareil à la version qu'il va mesurer par le chemin de « Voir » : il ne dépend pas du service."""
    allume = ajustes.valeur("lab.actif")
    if allume == bool(modules.trouver_route("GET", ADRESSES[0])):
        return
    if not allume:
        return modules.oublier_routes(*ADRESSES)
    from atboard.lab import routes

    routes.brancher(lancer.in_unit, lambda sha: apercus.choose_preview(sha, False, personne=False), lambda sha: apercus.start_preview(sha, personne=False))
