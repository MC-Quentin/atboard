"""Où passent les tests d'une PR (atboard/ci/lieux.py) : le choix du projet, celui d'une PR, et qui peut le faire.

    python3 -m unittest tests.test_lieux"""

import os
import tempfile
import unittest

from atboard.ci import lieux
from atboard.socle import commun, modules, reglages
from atboard.versions import cartes, tests as routes
from tests import aides, test_page
from tests.test_pr import regler

GITHUB, ICI = lieux.GITHUB, lieux.ICI


class AvecLieux(unittest.TestCase):
    def setUp(self):
        super().setUp()
        dossier = tempfile.TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        self.etat = dossier.name
        regler(self, STATE=self.etat, TESTS=f"{self.etat}/tests.json")


class Choix(AvecLieux):
    def test_la_page_avant_le_fichier_avant_github(self):
        self.assertEqual(lieux.du_projet(), (GITHUB, "defaut"))
        regler(self, TESTS_LIEU=ICI, est_ecrit=lambda section, cle, genre: (section, cle) == ("tests", "lieu"))
        self.assertEqual(lieux.du_projet(), (ICI, "fichier"))
        lieux.choisir(GITHUB)
        self.assertEqual(lieux.du_projet(), (GITHUB, "page"))
        lieux.choisir(None)
        self.assertEqual(lieux.du_projet(), (ICI, "fichier"))
        regler(self, TESTS_LIEU="ailleurs")  # un lieu qui n'existe pas : la règle la plus stricte
        self.assertEqual(lieux.du_projet(), (GITHUB, "defaut"))

    def test_une_pr_a_le_sien_jusqu_a_sa_fermeture(self):
        lieux.choisir_pr(7, ICI)
        self.assertEqual([lieux.de(aides.pr(number=n)) for n in (7, 8)], [ICI, GITHUB])
        self.assertEqual((lieux.propre(7), lieux.propre(8)), (True, False))
        lieux.choisir(ICI)
        lieux.choisir_pr(7, GITHUB)
        self.assertEqual([lieux.de(aides.pr(number=n)) for n in (7, 8)], [GITHUB, ICI])
        lieux.oublier_closes([8])
        self.assertEqual((lieux.de(aides.pr(number=7)), commun.lire_json(reglages.TESTS)), (ICI, {"lieu": ICI, "prs": {}}))
        lieux.choisir_pr(8, ICI)
        lieux.choisir_pr(8, None)
        self.assertFalse(lieux.propre(8))

    def test_la_pr_d_un_fork_reste_chez_github(self):
        lieux.choisir(ICI)
        lieux.choisir_pr(7, ICI)
        self.assertEqual(lieux.de(aides.pr(number=7, isCrossRepository=True)), GITHUB)

    def test_ce_qui_est_refuse_ne_change_rien(self):
        lieux.choisir(ICI)
        for faire in (lambda: lieux.choisir("/bin/sh"), lambda: lieux.choisir_pr("7", ICI), lambda: lieux.choisir_pr(True, ICI), lambda: lieux.choisir_pr(-1, ICI), lambda: lieux.choisir_pr(7, "x")):
            self.assertRaises(ValueError, faire)
        self.assertEqual(commun.lire_json(reglages.TESTS), {"lieu": ICI})
        regler(self, ESSAI=True)  # une page à l'essai lit le choix de l'installation, et n'y touche pas
        self.assertRaises(ValueError, lieux.choisir, GITHUB)
        self.assertEqual(lieux.du_projet()[0], ICI)
        regler(self, ESSAI=False, TESTS="")
        self.assertRaises(ValueError, lieux.choisir, GITHUB)


class Routes(AvecLieux, test_page.AvecService):
    def setUp(self):
        AvecLieux.setUp(self)
        self.addCleanup(modules.oublier_routes, routes.ICI)
        self.addCleanup(modules._branches["donnees"].clear)
        routes.brancher()

    def test_au_proprietaire_seul(self):
        self.assertEqual([self.ask("GET", "tests/reglages", qui)[0] for qui in ("autre-admis-0123456789", "inconnu-0123456789", "proprietaire-0123456789")], [403, 401, 200])
        self.assertEqual([self.post("tests/lieu", {"lieu": ICI}, *x) for x in (("autre-admis-0123456789",), ("proprietaire-0123456789", reglages.APP_ORIGIN), ("proprietaire-0123456789", None))], [403] * 3)
        self.assertFalse(os.path.exists(reglages.TESTS))

    def test_le_choix_se_fait_et_se_relit(self):
        self.assertEqual([self.post("tests/lieu", x) for x in ({"lieu": ICI}, {"pr": 7, "lieu": GITHUB}, {"lieu": "x"}, {"pr": "7", "lieu": ICI}, [])], [200, 200, 400, 400, 400])
        self.assertEqual([self.post("tests/autre", {}), self.ask("GET", "tests/autre")[0]], [404, 404])
        vu = self.ask("GET", "tests/reglages")[1]
        self.assertEqual((vu["lieu"], vu["source"], [x["id"] for x in vu["lieux"]]), (ICI, "page", [GITHUB, ICI]))
        donnees = {}
        routes._donnees(donnees)  # la page en reçoit de quoi montrer le choix sur chaque PR
        self.assertEqual(donnees["tests"]["lieu"], ICI)
        vue = aides.pr(number=7, title="t", url="https://example.org/pr/7", headRefName="tache/tri")
        self.assertEqual(cartes.pr_summary(vue)["tests"], {"lieu": GITHUB, "propre": True})


if __name__ == "__main__":
    unittest.main()
