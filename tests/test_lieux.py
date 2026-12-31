"""Où passent les tests d'une PR (atboard/ci/lieux.py) : le choix du projet, celui d'une PR, et qui peut le faire.

    python3 -m unittest tests.test_lieux"""

import os
import tempfile
import unittest
from unittest import mock

from atboard.ci import lieux, passages, passer
from atboard.socle import commun, depot, modules, reglages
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
        lieux.oublier_closes([7, 9])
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

    def test_lancer_arreter_et_lire_le_journal(self):
        vue = aides.pr(number=7, title="t", url="https://example.org/pr/7", headRefName="tache/tri")
        regler(self, TESTS_COMMANDE=("make", "test"))
        partis = []
        for objet, nom, valeur in ((depot, "gh", lambda *a, **k: vue), (passer, "demarrer", lambda *a: partis.append(a)), (passer, "couper", lambda sha: None)):
            patch = mock.patch.object(objet, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)
        geste = {"pr": 7, "tete": aides.TETE}
        self.assertEqual(self.post("tests/lancer", geste, "autre-admis-0123456789"), 403)
        self.assertEqual([self.post("tests/lancer", x) for x in (geste, {**geste, "tete": "f" * 40, "lieu": ICI}, {**geste, "pr": "7"}, {**geste, "lieu": "ailleurs"})], [400] * 4)
        self.assertEqual((partis, lieux.propre(7)), ([], False))  # ses tests passent chez GitHub, et rien d'autre n'a changé
        self.assertEqual((self.post("tests/lancer", {**geste, "lieu": ICI}), len(partis), lieux.de(vue)), (200, 1, ICI))
        self.assertEqual(self.post("tests/lancer", geste), 400)  # ils sont déjà partis
        with open(passages.journal(aides.TETE), "w", encoding="utf-8") as f:
            f.write("ligne\n")
        self.assertEqual(self.ask("GET", f"tests/journal?tete={aides.TETE}", "autre-admis-0123456789")[0], 403)
        code, vu = self.ask("GET", f"tests/journal?tete={aides.TETE}")
        self.assertEqual((code, vu["texte"], vu["passage"]["etat"]), (200, "ligne\n", "attend"))
        self.assertEqual([self.ask("GET", f"tests/journal?tete={x}")[0] for x in ("f" * 40, "..%2F..%2Fetc%2Fpasswd", "")], [404] * 3)
        self.assertEqual([self.post("tests/arreter", {"tete": x}) for x in (aides.TETE, aides.TETE, None)], [200, 400, 400])

    def test_sans_commande_la_page_dit_laquelle_ecrire(self):
        self.assertIn("[tests]\ncommande = [", self.ask("GET", "tests/reglages")[1]["a_ecrire"])
        regler(self, TESTS_COMMANDE=("make", "test"))
        vu = self.ask("GET", "tests/reglages")[1]
        self.assertEqual((vu["a_ecrire"], vu["commande"], [x["cle"] for x in vu["ajustes"]]), (None, "make test", ["tests.delai"]))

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
