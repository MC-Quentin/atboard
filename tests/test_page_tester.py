"""Le bouton « Tester » dans la vraie page, avec Node seul (tests/page_tester.cjs).

    python3 -m unittest tests.test_page_tester
"""

import unittest

from tests import NODE
from tests.test_page_modules import PAGE, node


@unittest.skipUnless(NODE, "node absent")
class Bouton(unittest.TestCase):
    def test_il_n_est_qu_au_proprietaire_et_lab_allume(self):
        for parcours in ("eteint", "lecteur"):
            self.assertEqual(node("page_tester.cjs", PAGE, parcours), {"main": None, "tache": None})

    def test_il_ouvre_un_onglet_dans_le_geste_et_dit_ou_en_est_le_test(self):
        vu = node("page_tester.cjs", PAGE, "proprietaire")
        self.assertEqual((vu["main"], vu["repos"], vu["main_intact"]), ("Tester main dans un onglet", "Tester", "Tester main dans un onglet"))
        # un vrai formulaire vers un nouvel onglet : aucun script entre le toucher et l'ouverture
        self.assertEqual(vu["formulaire"], ["post", "/__versions/tester/ouvrir", "_blank", "noopener"])
        self.assertEqual((vu["champ"], vu["de_main"]), (["tache", True], "main"))
        self.assertEqual(vu["demande"], ["Tester · l'agent attend", "btn"])
        self.assertEqual(vu["actif"], "L'agent agit jusqu'à HH:MM · Arrêter")
        self.assertEqual((vu["envois"], vu["fini"], vu["gras"]), ([["tester/arreter", {"id": "<b>1"}]], "Tester · arrêté par le propriétaire", 0))


if __name__ == "__main__":
    unittest.main()
