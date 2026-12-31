"""Où passent les tests d'une PR, dans la page (page_lieux.cjs).

    python3 -m unittest tests.test_page_lieux
"""

import json
import subprocess
import unittest

from tests import NODE, OUTIL


@unittest.skipUnless(NODE, "node absent")
class Lieux(unittest.TestCase):
    def jouer(self, parcours):
        fait = subprocess.run([NODE, "--no-warnings", f"{OUTIL}/tests/page_lieux.cjs", f"{OUTIL}/page", parcours], capture_output=True, text=True, timeout=60)
        self.assertEqual(fait.returncode, 0, fait.stderr[-1500:])
        return json.loads(fait.stdout)

    def test_un_refus_de_github_n_est_pas_un_echec(self):
        vu = self.jouer("refus")
        self.assertIn("CIPas lancée", vu["etapes"])
        self.assertEqual(vu["dit"], ["GitHub n'a pas lancé les testsplus de minutes de CI, ou un <paiement> refusé. Le code n'y est pour rien."])
        self.assertEqual((vu["bilan"], [x for x in vu["boutons"] if "Corriger" in x or "Fusionner" in x]), ([], []))

    def test_le_lieu_du_projet_se_choisit_dans_les_reglages(self):
        vu = self.jouer("projet")
        self.assertEqual((vu["avant"], vu["source"]), (["[GitHub]", "Cette machine", "atelier <b>"], "Par défaut"))
        self.assertEqual(vu["refus"], ["Pas changé : cette page est à l'essai", vu["avant"]])
        self.assertEqual((vu["apres"], vu["dit"]), (["GitHub", "[Cette machine]", "atelier <b>"], "Tests : Cette machine"))
        self.assertEqual(vu["envois"], [["tests/lieu", {"lieu": "ici"}]] * 2)

    def test_une_pr_peut_avoir_le_sien(self):
        vu = self.jouer("pr")
        self.assertEqual((vu["avant"], vu["apres"]), (["[GitHub]", "Cette machine", "atelier <b>"], ["GitHub", "[Cette machine]", "atelier <b>"]))
        self.assertEqual((vu["note"], vu["rendu"]), ("Comme le projet. Un autre choix ne vaudra que pour cette PR.",) * 2)
        self.assertEqual(vu["propre"], "Pour cette PR seulement ; le projet : GitHub.")
        self.assertEqual(vu["envois"], [["tests/lieu", {"pr": 43, "lieu": "ici"}], ["tests/lieu", {"pr": 43, "lieu": None}]])

    def test_la_pr_d_un_fork_n_a_pas_le_choix(self):
        self.assertFalse(self.jouer("fork")["la"])


if __name__ == "__main__":
    unittest.main()
