"""« Tester », dans le service de la page : ses adresses, servies tant que le Lab est allumé et qu'Atboard sert l'app."""

from atboard.socle import ajustes, modules, reglages
from atboard.versions import apercus

ADRESSES = ("/__versions/tester/", "/__vue/tester/")


def brancher():
    """Au démarrage, puis quand la page allume ou éteint le Lab, dont la sonde le charge."""
    allume = bool(ajustes.valeur("lab.actif") and reglages.APP_MAIN)
    if allume == bool(modules.trouver_route("GET", ADRESSES[0])):
        return
    if not allume:
        return modules.oublier_routes(*ADRESSES)
    from atboard.tester import routes

    routes.brancher(lambda sha: apercus.choose_preview(sha, False, personne=False), lambda sha: apercus.start_preview(sha, personne=False))
