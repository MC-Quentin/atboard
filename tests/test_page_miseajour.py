"""« Mise à jour » du projet, proposée sur la page principale : la vraie page, dans Node seul (tests/page_miseajour.cjs).

    python3 -m unittest tests.test_page_miseajour
"""

import unittest

from tests import NODE, lire
from tests.test_page_modules import PAGE, node


@unittest.skipUnless(NODE, "node absent")
class MiseAJour(unittest.TestCase):
    def voir(self, parcours):
        return node("page_miseajour.cjs", PAGE, parcours)

    def test_main_n_a_rien_de_plus_rien_ne_se_montre(self):
        for parcours in ("a_jour", "sans_version", "lecteur", "livre", "inconnue"):
            with self.subTest(parcours):
                self.assertIsNone(self.voir(parcours)["carte"])

    def test_une_pr_de_plus_que_la_derniere_version_se_publie(self):
        vu = self.voir("fusion")
        self.assertEqual(vu["carte"], {"titre": "Mise à jour", "ou": "Dernière version : 0.1.0", "chips": ["1 PR de plus sur main"], "titres": ["Neuf <i>"], "boutons": ["Mettre à jour"]})
        self.assertEqual(vu["fenetre"], {"titre": "Mise à jour", "titres": ["Neuf <i>"], "choisi": vu["niveaux"][1], "bouton": "Publier la 0.2.0", "eteint": False})
        self.assertEqual(vu["niveaux"], ["Corrective0.1.1Des corrections, rien de neuf à apprendre", "Classique0.2.0Des nouveautés, rien à refaire", "Principale1.0.0Un grand changement"])
        self.assertEqual(vu["change"]["bouton"], "Publier la 1.0.0")
        self.assertEqual(vu["envois"], [["publier", {"niveau": "principale", "version": "1.0.0", "commit": "f" * 40}]])
        self.assertEqual((vu["toast"], vu["ouverte"], vu["apres"]), ("Version 1.0.0 publiée", False, None))

    def test_un_commit_sans_pr_compte_comme_un_changement(self):
        vu = self.voir("melange")["carte"]
        self.assertEqual((vu["chips"], vu["titres"]), (["3 changements de plus sur main"], ["Neuf <i>", "Autre", "et 1 autre"]))

    def test_main_a_change_rien_ne_part_et_le_choix_reste(self):
        vu = self.voir("refus")
        self.assertEqual((vu["erreur"], len(vu["envois"])), ("Pas publiée : main a changé entre-temps", 1))
        self.assertEqual((vu["apres"]["titres"], vu["apres"]["bouton"]), (["Autre", "Neuf <i>"], "Publier la 1.0.0"))

    def test_les_tests_de_main_retiennent_la_version(self):
        vu = self.voir("rouge")
        self.assertEqual((vu["carte"]["chips"][1], vu["fenetre"]["eteint"], vu["note"]), ("Les tests de main échouent", True, "Les tests de main échouent : cette version ne se publie pas."))
        vu = self.voir("tests")
        self.assertEqual((vu["carte"]["chips"][1], vu["suivi"], vu["fenetre"]["eteint"]), ("Tests de main en cours", "Les tests de main tournent encore", True))
        self.assertEqual((vu["apres"]["bouton"], vu["apres"]["eteint"]), ("Publier la 0.1.1", False))  # la fenêtre a suivi, le choix est resté

    def test_un_projet_qui_dit_ses_livraisons_ouvre_leur_fenetre(self):
        vu = self.voir("livraison")
        self.assertEqual(vu["carte"], {"titre": "Mise à jour", "ou": "En production : site 1.4.0, api 2.0.0", "chips": ["2 PR de plus sur main"], "titres": ["Tri", "Autre"], "boutons": ["Mettre à jour"]})
        self.assertEqual(vu["envois"], [["livraison"]])

    def test_la_carte_parle_du_projet_jamais_de_l_outil(self):
        self.assertNotIn("Atboard", lire("page/js/miseajour.js"))


if __name__ == "__main__":
    unittest.main()
