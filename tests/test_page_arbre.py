"""L'arbre des branches et la liste de l'historique, côte à côte dans la même case ; et les cartes, sans réponses rapides
(page_arbre.cjs). Leur alignement à l'écran ne se vérifie que dans un navigateur.

    python3 -m unittest tests.test_page_arbre
"""

import re
import unittest

from tests import NODE, lire
from tests.test_page_modules import PAGE, A, B, node


@unittest.skipUnless(NODE, "node absent")
class Arbre(unittest.TestCase):
    def jouer(self, parcours):
        return node("page_arbre.cjs", PAGE, parcours)

    def en_deux_colonnes(self, vu):
        """Autant de commits dessinés que de lignes, et plus rien du dessin dans le texte."""
        self.assertEqual((vu["noeuds"], vu["dessins"]), (vu["lignes"], 0))

    def test_les_reponses_rapides_sont_dans_la_conversation_seule(self):
        vu = self.jouer("cartes")
        self.assertEqual((vu["carte"], vu["boutons"]), (0, 2))  # « Fusionner » et la conversation restent sur la carte
        self.assertEqual(vu["fiche"], ["Que regarder ?", "Relis-toi", "Faire le point"])

    def test_peu_de_branches_prennent_leur_place_et_pas_plus(self):
        vu = self.jouer("deux")
        self.en_deux_colonnes(vu)
        self.assertEqual((vu["cadre"], vu["dessin"]), ("52px", "52px"))
        self.assertEqual((vu["traits"], vu["jours"]), (4, 4))

    def test_au_telephone_quatre_branches_et_le_reste_glisse(self):
        vu = self.jouer("sept")
        for quand in ("repos", "apres"):
            self.en_deux_colonnes(vu[quand])
            self.assertEqual((vu[quand]["cadre"], vu[quand]["dessin"]), ("66px", "122px"))
        self.assertEqual((vu["cote"], vu["dit"]), ("+4 ›", "Arbre : 4 branches à droite, hors du cadre"))
        self.assertEqual((vu["apres"]["lignes"] - vu["repos"]["lignes"], vu["glisse"]), (1, 42))  # un commit de plus, l'arbre où on l'a mis

    def test_une_pr_mise_en_avant_puis_l_arbre_ou_il_etait(self):
        vu = self.jouer("mise")
        self.en_deux_colonnes(vu["ouverte"])
        self.en_deux_colonnes(vu["fermee"])
        self.assertEqual((vu["ouverte"]["lignes"], vu["ligne"], vu["fermee"]["lignes"], vu["glisse"]), (5, "true", 25, 14))
        self.assertGreater(vu["plis"], 0)

    def test_la_recherche_n_a_pas_d_arbre(self):
        vu = self.jouer("recherche")
        self.assertEqual((vu["cadre"], vu["noeuds"], vu["dessins"]), ("0px", 0, vu["lignes"]))
        self.assertGreater(vu["lignes"], 0)

    def test_sur_un_ordinateur_l_arbre_prend_un_emplacement_au_plus(self):
        """Trente-huit branches : 542 px de dessin. Un emplacement en fait 456 sur une page de 1392 ; au-delà, l'arbre glisse."""
        vu = self.jouer("ordinateur")
        for case, cadre in (("large", "456px"), ("immense", "542px")):  # sur un très grand écran, juste ce qu'il lui faut
            with self.subTest(case):
                self.en_deux_colonnes(vu[case])
                self.assertEqual((vu[case]["cadre"], vu[case]["dessin"]), (cadre, "542px"))
        self.assertEqual(vu["ou"], "historique")
        self.assertRegex(vu["compte"], r"^\d+ commits depuis le ")

    def test_dans_une_case_etroite_l_arbre_cede_avant_la_liste(self):
        """Elle garde 320 px, de quoi lire un titre, et lui au moins quatre branches."""
        vu = self.jouer("ordinateur")
        self.assertEqual((vu["etroite"]["cadre"], vu["minuscule"]["cadre"]), ("136px", "66px"))

    def test_la_fenetre_retrecit_et_l_arbre_reprend_la_largeur_du_telephone(self):
        vu = self.jouer("ordinateur")
        self.assertEqual((vu["recherche"]["cadre"], vu["recherche"]["dessins"]), ("0px", vu["recherche"]["lignes"]))
        self.en_deux_colonnes(vu["telephone"])
        self.assertEqual(vu["telephone"]["cadre"], "66px")

    def test_les_hauteurs_du_trace_sont_celles_des_styles(self):
        """L'arbre et la liste ne sont alignés que par elles."""
        trace, styles = lire("page/js/trace.js"), lire("page/styles/arbre.css")
        for nom, classe in (("ROW", "row"), ("DAY", "day"), ("TRAIT", "trait"), ("PLI", "pli")):
            haut = re.search(rf"\b{nom} = (\d+)", trace)[1]
            self.assertRegex(styles, rf"(?m)^\.{classe}\{{[^}}]*\bheight:{haut}px", nom)
