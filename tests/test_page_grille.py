"""La grille de la page : chaque widget à sa place et à sa taille sur chaque écran, et le rangement qu'on en fait. La vraie page,
dans Node seul (tests/page_grille.cjs) ; ce qui se voit (les bords, le défilement) ne se vérifie que dans un navigateur.

    python3 -m unittest tests.test_page_grille
"""

import json
import re
import unittest

from tests import NODE, lire
from tests.test_page_modules import PAGE, node

ORDINATEUR, TABLETTE, TELEPHONE = 1440, 800, 390
# Chaque case d'une vue : le widget, sa taille, sa première colonne, sa largeur en colonnes ; « boîte » : elle défile chez elle.
D_ORDINATEUR = {
    "travaux": [["accueil", "t", 1, 12], ["encours", "t", 1, 12]], "projet": [["portes", "t", 1, 12]],
    "versions": [["main", "t", 1, 12], ["historique", "t", 1, 12, "boîte"]], "plus": [["bandeau", "t", 1, 12], ["menu", "x", 1, 8], ["outil", "g", 9, 4]],
}  # fmt: skip


def d_un_bloc(taille, large):  # sur un écran étroit : une case par rangée, et c'est la page qui défile
    return {nom: [[x[0], taille, 1, large] for x in cases] for nom, cases in D_ORDINATEUR.items()}


D_TABLETTE, DE_TELEPHONE = d_un_bloc("x", 8), d_un_bloc("g", 4)
D_ORIGINE = {ORDINATEUR: D_ORDINATEUR, TABLETTE: D_TABLETTE, TELEPHONE: DE_TELEPHONE}
ORDRE = ["accueil", "apercu", "encours", "portes", "main", "historique", "bandeau", "menu", "outil"]


def jouer(parcours, largeur, garde=None):
    return node("page_grille.cjs", PAGE, parcours, str(largeur), *([json.dumps(garde)] if garde is not None else []))


@unittest.skipUnless(NODE, "node absent")
class Origine(unittest.TestCase):
    """Ce que montre la page tant que personne n'a rien rangé."""

    def test_chaque_ecran_a_ses_colonnes_et_ses_tailles(self):
        for largeur, cols in ((ORDINATEUR, "12"), (TABLETTE, "8"), (TELEPHONE, "4")):
            with self.subTest(largeur):
                vu = jouer("origine", largeur)
                self.assertEqual((vu["cols"], vu["vues"]), (cols, D_ORIGINE[largeur]))

    def test_un_widget_a_sa_section_et_sa_ligne(self):
        """Une section sans ligne resterait hors du rangement ; une ligne sans section casserait la page."""
        declares = re.findall(r"^  (\w+): \['([^']+)', '([gxt]+)', '([gxt]+)', '(\w+)'\],?(?: //.*)?$", lire("page/js/grille.js"), re.M)
        self.assertEqual([[nom, titre] for nom, titre, *_ in declares], jouer("origine", ORDINATEUR)["widgets"])
        self.assertEqual([nom for nom, *_ in declares], ORDRE)
        self.assertEqual({vue for *_, vue in declares}, set(D_ORDINATEUR))  # une vue, une seule, et aucune vue vide
        for nom, _, tailles, origine, _ in declares:
            self.assertEqual((len(origine), set(origine) - set(tailles)), (3, set()), nom)  # une par écran, parmi les siennes

    def test_la_feuille_et_le_script_comptent_les_memes_lignes(self):
        ligne, ecart = re.search(r"LIGNE = (\d+), ECART = (\d+)", lire("page/js/grille.js")).groups()
        self.assertIn(f"{{--ecart:{ecart}px;grid-auto-rows:{ligne}px}}", lire("page/styles/grille.css"))

    def test_sans_l_outil_rien_ne_reste_a_sa_place(self):
        self.assertEqual(jouer("sans_outil", ORDINATEUR)["vues"]["plus"], D_ORDINATEUR["plus"][:2])

    def test_l_outil_a_installer_prend_sa_propre_rangee(self):
        for largeur, large in ((ORDINATEUR, 12), (TELEPHONE, 4)):
            self.assertEqual(jouer("attente", largeur)["vues"]["plus"], [*D_ORIGINE[largeur]["plus"][:2], ["outil", "g", 1, large]])

    def test_un_apercu_vient_sous_l_accueil_et_nulle_part_ailleurs(self):
        vues = jouer("apercu", ORDINATEUR)["vues"]
        self.assertEqual(vues, {**D_ORDINATEUR, "travaux": [D_ORDINATEUR["travaux"][0], ["apercu", "t", 1, 12], D_ORDINATEUR["travaux"][1]]})


@unittest.skipUnless(NODE, "node absent")
class Caler(unittest.TestCase):
    def test_ce_qu_une_tuile_deroule_vient_sous_la_bande_et_rien_ne_change_de_cote(self):
        """Sur toute la largeur, juste après elle : le clavier y entre depuis la tuile."""
        for largeur, large in ((ORDINATEUR, 12), (TABLETTE, 8), (TELEPHONE, 4)):
            vu = jouer("deroule", largeur)
            self.assertEqual((vu["avant"], vu["apres"]), (D_ORIGINE[largeur]["plus"], D_ORIGINE[largeur]["plus"]))
            self.assertEqual(vu["vus"], [["bandeau", 1, large]] * 3)
            self.assertEqual(vu["lignes"], 13)  # 600 px : treize lignes de 36 et leurs écarts

    def test_une_bande_rangee_a_droite_deroule_sur_la_meme_largeur(self):
        vu = jouer("droite", ORDINATEUR, {"ordinateur": [["outil", "g"], ["bandeau", "x"]]})
        self.assertEqual((next(x for x in vu["vue"] if x[0] == "bandeau")[2:4], vu["ou"]), ([5, 8], ["bandeau", 1, 12]))

    def test_une_hauteur_est_un_nombre_entier_de_lignes(self):
        """Une rangée a une seule hauteur ; une longue liste s'arrête au bas de l'écran."""
        self.assertEqual(jouer("hauteurs", ORDINATEUR), {"bandeau": 2, "menu": 3, "outil": 3, "main": 2, "historique": 18})

    def test_changer_de_largeur_change_de_rangement(self):
        self.assertEqual(jouer("ecrans", ORDINATEUR)["suite"], [d["versions"] for d in (D_ORDINATEUR, D_TABLETTE, DE_TELEPHONE, D_ORDINATEUR)])

    def test_sans_donnees_la_bande_reste_seule_avec_la_machine(self):
        vu = jouer("panne", ORDINATEUR)
        entiere = ["compte-principal", "compte-second", "compte-codex", "machine", "charge"]
        self.assertEqual((vu["avant"], vu["pendant"], vu["apres"]), (["grille", "grille", True, False, entiere, False], ["avant", "avant", False, True, ["machine"], True, True], ["grille", "grille", True, False, entiere, False]))
        self.assertEqual(vu["vue"], D_ORDINATEUR["plus"])


@unittest.skipUnless(NODE, "node absent")
class Organiser(unittest.TestCase):
    def test_une_taille_se_touche_et_se_retient_pour_cet_ecran(self):
        vu = jouer("taille", ORDINATEUR, {"telephone": [["encours", "g"]]})
        self.assertEqual((vu["barre"], vu["inertes"]), (True, True))  # pendant ce temps, rien de cette vue ne se touche
        self.assertEqual(vu["tailles"], {"main": "g x t*", "historique": "g x t*"})
        self.assertEqual((vu["choisie"], vu["vue"][-1]), (["g"], ["historique", "g", 1, 4, "boîte"]))
        self.assertEqual((dict(vu["retenu"]["ordinateur"])["historique"], vu["retenu"]["telephone"]), ("g", [["encours", "g"]]))
        self.assertEqual(vu["fini"], [True, 0, False])
        self.assertEqual(jouer("relu", ORDINATEUR, vu["retenu"])["vues"], {**D_ORDINATEUR, "versions": vu["vue"]})  # la page rouverte

    def test_un_telephone_ne_propose_que_ce_qui_y_tient(self):
        self.assertEqual(jouer("clavier", TELEPHONE)["tailles"], {"bandeau": "", "menu": "", "outil": ""})

    def test_les_fleches_deplacent_dans_la_vue_sans_perdre_la_poignee(self):
        vu = jouer("clavier", TABLETTE)
        self.assertEqual(vu["avance"], [["bandeau", "outil", "menu"], "menu", "Outils : 3 sur 3"])
        self.assertEqual((vu["bout"], vu["recule"]), (vu["avance"][0], ["bandeau", "menu", "outil"]))
        self.assertIn("En cours", vu["ailleurs"])  # changer de vue pendant ce temps : elle se range aussi

    def test_tirer_au_doigt_par_la_poignee_seulement(self):
        vu = jouer("tirer", TELEPHONE)
        self.assertIsNone(vu["acote"])
        self.assertEqual(vu["pendant"], [ORDRE, 7, 6, True])  # l'ordre du document attend que le doigt se lève
        self.assertEqual((vu["apres"], vu["styles"]), ([*ORDRE[:6], "outil", "bandeau", "menu"], ["", False]))
        self.assertEqual([x[0] for x in vu["retenu"]["telephone"]], vu["apres"])

    def test_un_historique_qui_n_est_pas_dernier_defile_dans_sa_case(self):
        """Il s'allonge à mesure qu'on le lit : sinon, on n'atteindrait jamais ce qui le suit."""
        self.assertEqual(jouer("relu", TELEPHONE, {"telephone": [["main", "g"], ["historique", "g"]]})["vues"], DE_TELEPHONE)
        vues = jouer("relu", TELEPHONE, {"telephone": [["historique", "g"], ["main", "g"]]})["vues"]
        self.assertEqual(vues["versions"], [["historique", "g", 1, 4, "boîte"], ["main", "g", 1, 4]])

    def test_un_rangement_abime_ou_ancien_se_complete(self):
        """Un widget retiré, une taille qu'il n'a pas, un doublon, un widget arrivé depuis : la page se range quand même."""
        garde = {"ordinateur": [["parti", "g"], ["historique", "p"], ["outil", "x"], ["outil", "g"], 7, ["constructor", "g"], ["menu", "g"]]}
        vues = jouer("relu", ORDINATEUR, garde)["vues"]
        self.assertEqual(vues, {**D_ORDINATEUR, "plus": [["bandeau", "t", 1, 12], ["outil", "x", 1, 8], ["menu", "g", 9, 4]]})
        for garde in ({"ordinateur": "?"}, [], 3):
            self.assertEqual(jouer("relu", ORDINATEUR, garde)["vues"], D_ORDINATEUR)

    def test_par_defaut_ne_reprend_que_cet_ecran(self):
        vu = jouer("origine_reprise", ORDINATEUR, {"ordinateur": [["outil", "x"]], "telephone": [["encours", "g"]]})
        self.assertEqual((vu["vue"], vu["retenu"]), (D_ORDINATEUR["plus"], {"telephone": [["encours", "g"]]}))


if __name__ == "__main__":
    unittest.main()
