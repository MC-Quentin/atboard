"""L'arbre des branches et la liste de l'historique, côte à côte ou chacun dans sa case ; et les cartes, sans réponses rapides
(page_arbre.cjs). Leur alignement à l'écran et leur défilement commun ne se vérifient que dans un navigateur.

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

    def test_sur_un_ordinateur_l_arbre_a_sa_case_et_rien_ne_le_borde(self):
        vu = self.jouer("ordinateur")
        self.en_deux_colonnes(vu["colonnes"])
        self.assertEqual((vu["ou"], vu["colonnes"]["cadre"]), ("arbre", "10px"))  # la liste n'a plus que la marge de son titre
        self.assertEqual((vu["boutons"], vu["texte"]), (0, ""))  # ni numéro de PR, ni nom : la liste les dit, à la même hauteur
        self.assertEqual(vu["fonds"], vu["passees"])  # le fond d'une PR passée va d'une case à l'autre
        self.assertRegex(vu["compte"][0], r"^\d+ commits depuis le ")
        self.assertNotIn("commits", vu["compte"][1])

    def test_sur_un_ordinateur_la_recherche_garde_le_rond_de_chaque_resultat(self):
        vu = self.jouer("ordinateur")["recherche"]
        self.en_deux_colonnes(vu)
        self.assertGreater(vu["lignes"], 0)

    def test_la_fenetre_retrecit_et_l_arbre_revient_devant_sa_liste(self):
        vu = self.jouer("ordinateur")["retour"]
        self.en_deux_colonnes(vu["colonnes"])
        self.assertEqual((vu["ou"], vu["colonnes"]["cadre"], vu["colonnes"]["dessin"]), ("historique", "66px", "122px"))
        self.assertRegex(vu["compte"], r"\d+ commits depuis le ")

    def test_les_hauteurs_du_trace_sont_celles_des_styles(self):
        """L'arbre et la liste ne sont alignés que par elles."""
        trace, styles = lire("page/js/trace.js"), lire("page/styles/arbre.css")
        for nom, classe in (("ROW", "row"), ("DAY", "day"), ("TRAIT", "trait"), ("PLI", "pli")):
            haut = re.search(rf"\b{nom} = (\d+)", trace)[1]
            self.assertRegex(styles, rf"(?m)^\.{classe}\{{[^}}]*\bheight:{haut}px", nom)
