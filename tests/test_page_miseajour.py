"""La mise à jour de l'outil, proposée sur la page principale : la vraie page, dans Node seul (tests/page_miseajour.cjs).

    python3 -m unittest tests.test_page_miseajour
"""

import unittest

from tests import NODE
from tests.test_page_modules import PAGE, node


@unittest.skipUnless(NODE, "node absent")
class MiseAJour(unittest.TestCase):
    def voir(self, parcours):
        return node("page_miseajour.cjs", PAGE, parcours)

    def test_rien_de_neuf_rien_ne_se_montre(self):
        self.assertEqual(self.voir("a_jour"), {"carte": None, "reglages": "Réglages"})
        self.assertIsNone(self.voir("lecteur")["carte"])

    def test_une_pr_de_plus_se_publie_et_s_installe_d_un_geste(self):
        vu = self.voir("fusion")
        self.assertEqual(vu["carte"], {"chips": ["1 PR de plus que la 0.1.0"], "titres": ["Neuf <i>"], "note": None, "boutons": ["Mettre à jour"]})
        self.assertEqual(vu["fenetre"], {"titre": "Mettre à jour Atboard", "titres": ["Neuf <i>"], "choisi": vu["niveaux"][1], "bouton": "Publier la 0.2.0 et mettre à jour", "eteint": False})
        self.assertEqual(vu["niveaux"], ["Corrective0.1.1Des corrections, rien de neuf à apprendre", "Classique0.2.0Des nouveautés, rien à refaire", "Principale1.0.0Un grand changement"])
        self.assertEqual(vu["change"]["bouton"], "Publier la 1.0.0 et mettre à jour")
        self.assertEqual(vu["envois"], [["publier", {"niveau": "principale", "version": "1.0.0", "commit": "f" * 40}], ["mettre-a-jour", {"version": "1.0.0"}]])
        self.assertEqual((vu["relue"], vu["toast"], vu["erreur"]), (1, "Version 1.0.0 publiée, mise à jour en cours", None))

    def test_main_a_change_rien_ne_s_installe_et_le_choix_reste(self):
        vu = self.voir("refus")
        self.assertEqual((vu["erreur"], [x[0] for x in vu["envois"]], vu["relue"]), ("Pas publiée : main a changé entre-temps", ["publier"], 0))
        self.assertEqual((vu["apres"]["titres"], vu["apres"]["bouton"]), (["Autre", "Neuf <i>"], "Publier la 1.0.0 et mettre à jour"))

    def test_les_tests_de_main_retiennent_la_version(self):
        vu = self.voir("rouge")
        self.assertEqual((vu["carte"]["chips"][1], vu["fenetre"]["eteint"], vu["note"]), ("Les tests de main échouent", True, "Les tests de main échouent : cette version ne se publie pas."))
        vu = self.voir("tests")
        self.assertEqual((vu["carte"]["chips"][1], vu["suivi"], vu["fenetre"]["eteint"]), ("Tests de main en cours", "Les tests de main tournent encore", True))
        self.assertEqual((vu["apres"]["bouton"], vu["apres"]["eteint"]), ("Publier la 0.1.1 et mettre à jour", False))  # la fenêtre a suivi, le choix est resté

    def test_ce_commit_tourne_deja_il_ne_reste_qu_a_publier(self):
        vu = self.voir("deja")
        self.assertEqual((vu["carte"]["boutons"], vu["fenetre"]["titre"], vu["change"]["bouton"]), (["Publier"], "Publier une version", "Publier la 1.0.0"))
        self.assertEqual(([x[0] for x in vu["envois"]], vu["toast"]), (["publier"], "Version 1.0.0 publiée"))

    def test_une_version_publiee_s_installe_et_la_page_se_recharge(self):
        vu = self.voir("version")
        self.assertEqual(vu["carte"], {"chips": ["Version 0.2.0"], "titres": ["Neuf <i>", "Autre", "et 1 autre"], "note": None, "boutons": ["Mettre à jour"]})
        self.assertEqual((vu["envois"], vu["pendant"]["chips"], vu["pendant"]["boutons"]), ([["mettre-a-jour", {"version": "0.2.0"}]], ["Vers la 0.2.0"], []))
        self.assertEqual(vu["relue"], 1)  # le service s'est tu en route : pas une erreur
        self.assertEqual(self.voir("devance")["carte"]["chips"], ["Version 0.2.0"])  # déjà publiée : elle passe avant les PR qui attendent

    def test_ratee_elle_dit_pourquoi_et_se_relance(self):
        vu = self.voir("ratee")
        self.assertEqual((vu["relue"], vu["apres"]["chips"], vu["apres"]["boutons"]), (0, ["Version 0.2.0", "Mise à jour ratée"], ["Réessayer"]))
        self.assertEqual(vu["apres"]["note"], "La page ne répond pas ; l'ancienne version est toujours en service")

    def test_ailleurs_que_sur_la_page_installee_elle_se_dit_sans_bouton(self):
        self.assertEqual([(self.voir(x)["carte"]["boutons"], self.voir(x)["carte"]["note"]) for x in ("essai", "projet")],
                         [([], "Cette page est à l'essai : la mise à jour se fait depuis celle qui est installée."), ([], "La version est fixée par le dépôt du projet : c'est là qu'elle se change.")])  # fmt: skip

    def test_une_page_ouverte_avant_la_mise_a_jour_propose_de_se_recharger(self):
        vu = self.voir("depassee")
        self.assertEqual((vu["carte"]["chips"], vu["carte"]["boutons"], vu["relue"]), (["Mise à jour faite"], ["Recharger la page"], 1))


if __name__ == "__main__":
    unittest.main()
