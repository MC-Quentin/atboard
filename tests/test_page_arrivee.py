"""Fusionné n'est pas livré : la page le dit de chaque PR, de chaque commit de la branche principale et de chaque tâche finie (page_arrivee.cjs).

    python3 -m unittest tests.test_page_arrivee
"""

import unittest

from tests import NODE
from tests.test_page_modules import PAGE, node


@unittest.skipUnless(NODE, "Node absent")
class Arrivee(unittest.TestCase):
    def jouer(self, parcours):
        return node("page_arrivee.cjs", PAGE, parcours)

    def test_un_seul_composant(self):
        vu = self.jouer("un")
        self.assertEqual(vu["lignes"], ["#42 à livrer", "#41 livrée", "#40 fermée"])
        self.assertEqual(vu["commits"], {"m14": ["Pas encore en production"], "m13": ["En production"], "m12": ["En production"], "a1": []})  # a1 : sur une branche, pas encore fusionné
        self.assertEqual(vu["liste"], {
            "A": ["PR #42", "pas encore en production"], "B": ["PR #41", "en production"], "C": ["PR #40", "fermée sans fusion"], "D": ["PR #7", "livraison inconnue"], "E": ["en production"],
            "F": [], "G": ["rien à livrer"], "H": ["Discussion"], "I": ["PR #39"]})  # fmt: skip ; F : posée depuis ces données ; I : pas arrivée ici
        self.assertTrue(vu["tete"].endswith("PR #42 · pas encore en production"), vu["tete"])

    def test_composant_par_composant(self):
        vu = self.jouer("plusieurs")
        self.assertEqual(vu["lignes"][:2], ["#42 livrée en partie", "#41 fusionnée dans main"])  # l'un est inconnu : rien ne s'affirme en un mot
        self.assertEqual((vu["commits"]["m14"], vu["commits"]["m13"]), (["En production sur api ; pas encore sur site ; inconnu sur <b>web"], ["En production sur api, site ; inconnu sur <b>web"]))
        self.assertFalse(vu["injecte"])

    def test_un_contenu_inconnu_se_dit_tel(self):
        vu = self.jouer("inconnue")
        self.assertEqual((vu["lignes"][0], vu["commits"]["m14"], vu["liste"]["B"]), ("#42 fusionnée dans main", ["Livraison inconnue"], ["PR #41", "livraison inconnue"]))

    def test_un_projet_qui_publie_des_versions(self):
        vu = self.jouer("publiee")
        self.assertEqual((vu["lignes"][:2], vu["commits"]["m14"], vu["liste"]["E"]), (["#42 à publier", "#41 publiée"], ["Pas encore publié"], ["publié"]))

    def test_sans_livraison_ni_version_rien_ne_change(self):
        vu = self.jouer("rien")
        self.assertEqual((vu["lignes"][:2], vu["commits"]["m14"], vu["liste"]["A"], vu["liste"]["D"]), (["#42 fusionnée dans main", "#41 fusionnée dans main"], [], ["PR #42"], ["PR #7"]))


if __name__ == "__main__":
    unittest.main()
