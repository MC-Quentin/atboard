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
# Chaque case : le widget, sa taille, sa première colonne, sa largeur en colonnes ; « boîte » : elle défile chez elle.
D_ORDINATEUR = [["comptes", "m", 1, 2], ["main", "p", 3, 1], ["outil", "p", 4, 1], ["encours", "g", 1, 4, "boîte"], ["historique", "m", 5, 2, "boîte"]]
D_TABLETTE = [["comptes", "g", 1, 4], ["main", "m", 1, 2], ["outil", "m", 3, 2], ["encours", "g", 1, 4], ["historique", "g", 1, 4]]
DE_TELEPHONE = [["comptes", "m", 1, 2], ["main", "p", 1, 1], ["outil", "p", 2, 1], ["encours", "m", 1, 2], ["historique", "m", 1, 2]]


def jouer(parcours, largeur, garde=None):
    return node("page_grille.cjs", PAGE, parcours, str(largeur), *([json.dumps(garde)] if garde is not None else []))


@unittest.skipUnless(NODE, "node absent")
class Origine(unittest.TestCase):
    """Ce que montre la page tant que personne n'a rien rangé."""

    def test_chaque_ecran_a_ses_colonnes_et_ses_tailles(self):
        for largeur, cols, attendu in ((ORDINATEUR, "6", D_ORDINATEUR), (TABLETTE, "4", D_TABLETTE), (TELEPHONE, "2", DE_TELEPHONE)):
            with self.subTest(largeur):
                vu = jouer("origine", largeur)
                self.assertEqual((vu["cols"], vu["vue"]), (cols, attendu))

    def test_un_widget_a_sa_section_et_sa_ligne(self):
        """Une section sans ligne resterait hors du rangement ; une ligne sans section casserait la page."""
        declares = re.findall(r"^  (\w+): \['([^']+)', '([pmg]+)', (.+?)\],?(?: //.*)?$", lire("page/js/grille.js"), re.M)
        self.assertEqual([[nom, titre] for nom, titre, _, _ in declares], jouer("origine", ORDINATEUR)["widgets"])
        for nom, _, tailles, origine in declares:
            for trois in re.findall(r"'([pmg]+)'", origine):
                self.assertEqual((len(trois), set(trois) - set(tailles)), (3, set()), nom)  # une par écran, parmi les siennes

    def test_la_feuille_et_le_script_comptent_les_memes_lignes(self):
        ligne, ecart = re.search(r"LIGNE = (\d+), ECART = (\d+)", lire("page/js/grille.js")).groups()
        self.assertIn(f"{{--ecart:{ecart}px;grid-auto-rows:{ligne}px}}", lire("page/styles/grille.css"))

    def test_sans_l_outil_main_prend_sa_place(self):
        self.assertEqual(jouer("sans_outil", ORDINATEUR)["vue"][1], ["main", "m", 3, 2])
        self.assertEqual(jouer("sans_outil", TELEPHONE)["vue"][1], ["main", "m", 1, 2])

    def test_un_petit_qui_a_plus_a_montrer_s_elargit_et_son_voisin_avec(self):
        self.assertEqual(jouer("attente", ORDINATEUR)["vue"][1:3], [["main", "p", 3, 2], ["outil", "p", 5, 2]])

    def test_un_apercu_se_glisse_sans_rien_changer_de_cote(self):
        vue = jouer("apercu", ORDINATEUR)["vue"]
        self.assertEqual(vue, [*D_ORDINATEUR[:3], ["apercu", "g", 1, 4], *D_ORDINATEUR[3:]])


@unittest.skipUnless(NODE, "node absent")
class Caler(unittest.TestCase):
    def test_ce_qu_on_deroule_pousse_vers_le_bas_et_rien_ne_change_de_cote(self):
        vu = jouer("deroule", ORDINATEUR)
        self.assertEqual((vu["avant"], vu["apres"]), (D_ORDINATEUR, D_ORDINATEUR))
        self.assertEqual(vu["lignes"], 13)  # 600 px : treize lignes de 36 et leurs écarts

    def test_une_hauteur_est_un_nombre_entier_de_lignes(self):
        """Deux petits de front ont la même ; une longue liste s'arrête au bas de l'écran."""
        self.assertEqual(jouer("hauteurs", ORDINATEUR), {"comptes": 3, "main": 3, "outil": 3, "encours": 18, "historique": 18})

    def test_changer_de_largeur_change_de_rangement(self):
        self.assertEqual(jouer("ecrans", ORDINATEUR)["suite"], [D_ORDINATEUR, D_TABLETTE, DE_TELEPHONE, D_ORDINATEUR])


@unittest.skipUnless(NODE, "node absent")
class Organiser(unittest.TestCase):
    ORDRE = ["comptes", "main", "outil", "apercu", "encours", "historique"]

    def test_une_taille_se_touche_et_se_retient_pour_cet_ecran(self):
        vu = jouer("taille", ORDINATEUR, {"telephone": [["encours", "m"]]})
        self.assertEqual((vu["barre"], vu["inertes"]), (True, True))  # pendant ce temps, rien de la page ne se touche
        self.assertEqual(vu["tailles"], {"comptes": "p m* g", "main": "p* m g", "outil": "p* m g", "encours": "m g*", "historique": "m* g"})
        self.assertEqual((vu["choisie"], vu["vue"][-1]), (["g"], ["historique", "g", 1, 4, "boîte"]))
        self.assertEqual((dict(vu["retenu"]["ordinateur"])["historique"], vu["retenu"]["telephone"]), ("g", [["encours", "m"]]))
        self.assertEqual(vu["fini"], [True, 0, False])
        self.assertEqual(jouer("relu", ORDINATEUR, vu["retenu"])["vue"], vu["vue"])  # la page rouverte

    def test_un_telephone_ne_propose_pas_deux_tailles_pareilles(self):
        self.assertEqual(jouer("clavier", TELEPHONE)["tailles"], {"comptes": "p m*", "main": "p* m", "outil": "p* m", "encours": "", "historique": ""})

    def test_les_fleches_deplacent_sans_perdre_la_poignee(self):
        vu = jouer("clavier", TABLETTE)
        montres = [x for x in self.ORDRE if x != "apercu"]  # une case vide se franchit sans qu'on la voie
        self.assertEqual(vu["avance"], [[*montres[:3], "historique", "encours"], "encours", "En cours : 5 sur 5"])
        self.assertEqual((vu["bout"], vu["recule"]), (vu["avance"][0], montres))

    def test_tirer_au_doigt_par_la_poignee_seulement(self):
        vu = jouer("tirer", TELEPHONE)
        self.assertIsNone(vu["acote"])
        self.assertEqual(vu["pendant"], [self.ORDRE, 1, 0, True])  # l'ordre du document attend que le doigt se lève
        self.assertEqual((vu["apres"], vu["styles"]), (["historique", *self.ORDRE[:-1]], ["", False]))
        self.assertEqual([x[0] for x in vu["retenu"]["telephone"]], vu["apres"])

    def test_un_historique_qui_n_est_pas_dernier_defile_dans_sa_case(self):
        """Il s'allonge à mesure qu'on le lit : sinon, on n'atteindrait jamais ce qui le suit."""
        vue = jouer("relu", TELEPHONE, {"telephone": [["historique", "m"]]})["vue"]
        self.assertEqual((vue[0], vue[-1]), (["comptes", "m", 1, 2], DE_TELEPHONE[-1]))
        vue = jouer("relu", TELEPHONE, {"telephone": [["comptes", "m"], ["main", "p"], ["outil", "p"], ["apercu", "m"], ["historique", "m"], ["encours", "m"]]})["vue"]
        self.assertEqual(vue[-2:], [["historique", "m", 1, 2, "boîte"], ["encours", "m", 1, 2]])

    def test_un_rangement_abime_ou_ancien_se_complete(self):
        """Un widget retiré, une taille qu'il n'a pas, un doublon, un widget arrivé depuis : la page se range quand même."""
        garde = {"ordinateur": [["parti", "m"], ["historique", "p"], ["encours", "m"], ["encours", "g"], 7, ["constructor", "m"], ["comptes", "g"]]}
        self.assertEqual([x[:2] for x in jouer("relu", ORDINATEUR, garde)["vue"]], [["encours", "m"], ["historique", "m"], ["comptes", "g"], ["main", "p"], ["outil", "p"]])
        for garde in ({"ordinateur": "?"}, [], 3):
            self.assertEqual(jouer("relu", ORDINATEUR, garde)["vue"], D_ORDINATEUR)

    def test_par_defaut_ne_reprend_que_cet_ecran(self):
        vu = jouer("origine_reprise", ORDINATEUR, {"ordinateur": [["encours", "m"]], "telephone": [["encours", "m"]]})
        self.assertEqual((vu["vue"], vu["retenu"]), (D_ORDINATEUR, {"telephone": [["encours", "m"]]}))


if __name__ == "__main__":
    unittest.main()
