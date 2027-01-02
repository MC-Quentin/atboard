"""« Enregistrer un profil », dans le service de la page : ses adresses, servies tant que le Lab et le jumelage sont allumés tous les deux."""

from atboard.socle import ajustes, modules
from atboard.versions import jumelage

ADRESSE = "/__versions/navigateur/"


def brancher():
    """Après le Lab et le jumelage, dont il se sert : au démarrage, puis à chaque réglage que la page change."""
    allume = ajustes.valeur("lab.actif") and bool(modules.trouver_route("GET", jumelage.ADRESSES[0]))
    if allume == bool(modules.trouver_route("GET", ADRESSE)):
        return
    if not allume:
        return modules.oublier_routes(ADRESSE)
    from atboard.navigateur import routes

    routes.brancher()
