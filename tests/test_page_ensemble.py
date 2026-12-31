"""Dans la page : la mémoire du projet, les livraisons, la fiche d'une tâche et les tâches finies vivent ensemble.

    python3 -m unittest tests.test_page_ensemble
"""

import unittest
from unittest import mock

from atboard.memoire import routes as memoire
from atboard.socle import modules
from atboard.versions import contexte, livrer, service
from tests import NODE
from tests.test_page_modules import PAGE, node


@unittest.skipUnless(NODE, "node absent")
class Ensemble(unittest.TestCase):
    def test_chacune_s_ouvre_sans_prendre_le_geste_d_une_autre(self):
        vu = node("page_ensemble.cjs", PAGE)
        self.assertEqual(vu["entrees"], [True, "Livraison · ton accord", "Tâches finies (1)"])
        self.assertEqual(len(vu["carte"]), 1)  # la tâche de livraison dit la sienne sur sa carte
        self.assertEqual((vu["memoire"], vu["retour"]), (["Le moteur"], True))
        self.assertEqual((vu["livraison"], vu["finie"]), (["Livraison", False], ["Une livraison rangée", True]))
        self.assertEqual(vu["fiche"], ["On livre sans la migration"])  # une tâche de livraison a sa fiche, comme les autres
        self.assertTrue({"contexte/fiche/maj", "contexte/echanges/vieille", "contexte/finies", "memoire/index"} <= set(vu["recus"]), vu["recus"])


class AuDemarrage(unittest.TestCase):
    def test_le_service_repond_aux_trois(self):
        for patch in (mock.patch.object(modules, "charger"), mock.patch.object(modules, "_routes", []), mock.patch.dict(modules._branches, {point: [] for point in modules.POINTS})):
            patch.start()
            self.addCleanup(patch.stop)
        with mock.patch.object(service.lab, "brancher"), mock.patch.object(service.acces, "avertissements", return_value=[]), \
                mock.patch.object(service.automatique, "demarrer"), mock.patch.object(service.commun, "dire"), mock.patch.object(service.serveur, "ServeurUnix") as serveur:  # fmt: skip
            service.main()
        serveur.return_value.serve_forever.assert_called_once_with()
        for methode, adresse in (("GET", contexte.ICI + "finies"), ("POST", contexte.ICI + "fiche"), ("GET", memoire.ICI + "index"), ("POST", memoire.ICI + "dossiers")):
            self.assertTrue(modules.trouver_route(methode, adresse), adresse)
        self.assertLessEqual(set(livrer.GESTES) | {"terminer", "poser"}, set(service.DU_PROPRIETAIRE))


if __name__ == "__main__":
    unittest.main()
