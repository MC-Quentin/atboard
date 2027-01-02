"""L'enregistrement d'un profil depuis la fenêtre du Lab ; au propriétaire seul, lecture comprise. Servi si le Lab et le jumelage sont allumés.

    GET  /__versions/navigateur/etat         les machines jumelées, ce qui leur manque, et où en est l'enregistrement
    POST /__versions/navigateur/ouvrir       {"machine", "version"} : ouvre l'app dans une fenêtre de cette machine, sur la branche
                                             principale ou sur une tâche en cours, par son nom ; son aperçu se prépare s'il manque
    POST /__versions/navigateur/commencer    enregistre ce qui s'y passe, une minute au plus
    POST /__versions/navigateur/arreter      finit l'enregistrement, et le range avec les autres ; ou n'attend plus l'aperçu
    POST /__versions/navigateur/fermer       ferme la fenêtre"""

import json

from atboard.jumelage import travaux
from atboard.navigateur import enregistrer
from atboard.socle import modules

ICI = "/__versions/navigateur/"


def brancher():
    modules.route("GET", ICI, _lire)
    modules.route("POST", ICI, _ecrire)


def _lire(handler, adresse):
    if not handler.proprietaire:
        return handler.send(403, {"erreur": "réservé au compte du propriétaire"})
    return handler.send(200, enregistrer.etat()) if adresse == ICI + "etat" else handler.send(404, {"erreur": "inconnu"})


def _ecrire(handler, adresse):
    corps = handler.read_body(4096)
    if corps is None:
        return None
    try:
        data = json.loads(corps or b"{}")
        mot = lambda cle: data[cle] if isinstance(data.get(cle), str) else ""  # noqa: E731
        return handler.send(200, enregistrer.agir(adresse[len(ICI):], mot("machine"), mot("version")))
    except (enregistrer.Refus, travaux.Echec) as exc:
        return handler.send(409, {"erreur": str(exc)})
    except (ValueError, AttributeError):
        return handler.send(400, {"erreur": "demande illisible"})
