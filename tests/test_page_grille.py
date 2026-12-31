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
D_ORDINATEUR = [["accueil", "t", 1, 12], ["bandeau", "x", 1, 8], ["main", "m", 9, 2], ["outil", "m", 11, 2], ["encours", "g", 1, 4, "boîte"], ["historique", "x", 5, 8, "boîte"]]
D_TABLETTE = [["accueil", "x", 1, 8], ["bandeau", "x", 1, 8], ["main", "g", 1, 4], ["outil", "g", 5, 4], ["encours", "x", 1, 8], ["historique", "x", 1, 8]]
DE_TELEPHONE = [["accueil", "g", 1, 4], ["bandeau", "g", 1, 4], ["main", "m", 1, 2], ["outil", "m", 3, 2], ["encours", "g", 1, 4], ["historique", "g", 1, 4]]
D_ORIGINE = {ORDINATEUR: D_ORDINATEUR, TABLETTE: D_TABLETTE, TELEPHONE: DE_TELEPHONE}


def jouer(parcours, largeur, garde=None):
    return node("page_grille.cjs", PAGE, parcours, str(largeur), *([json.dumps(garde)] if garde is not None else []))


@unittest.skipUnless(NODE, "node absent")
class Origine(unittest.TestCase):
    """Ce que montre la page tant que personne n'a rien rangé."""

    def test_chaque_ecran_a_ses_colonnes_et_ses_tailles(self):
        for largeur, cols in ((ORDINATEUR, "12"), (TABLETTE, "8"), (TELEPHONE, "4")):
            with self.subTest(largeur):
                vu = jouer("origine", largeur)
                self.assertEqual((vu["cols"], vu["vue"]), (cols, D_ORIGINE[largeur]))

    def test_un_widget_a_sa_section_et_sa_ligne(self):
        """Une section sans ligne resterait hors du rangement ; une ligne sans section casserait la page."""
        declares = re.findall(r"^  (\w+): \['([^']+)', '([pmgxt]+)', (.+?)\],?(?: //.*)?$", lire("page/js/grille.js"), re.M)
        self.assertEqual([[nom, titre] for nom, titre, _, _ in declares], jouer("origine", ORDINATEUR)["widgets"])
        for nom, _, tailles, origine in declares:
            for trois in re.findall(r"'([pmgxt]+)'", origine):
                self.assertEqual((len(trois), set(trois) - set(tailles)), (3, set()), nom)  # une par écran, parmi les siennes

    def test_la_feuille_et_le_script_comptent_les_memes_lignes(self):
        ligne, ecart = re.search(r"LIGNE = (\d+), ECART = (\d+)", lire("page/js/grille.js")).groups()
        self.assertIn(f"{{--ecart:{ecart}px;grid-auto-rows:{ligne}px}}", lire("page/styles/grille.css"))

    def test_sans_l_outil_main_prend_sa_place(self):
        for largeur, attendu in ((ORDINATEUR, ["main", "g", 9, 4]), (TABLETTE, ["main", "x", 1, 8]), (TELEPHONE, ["main", "g", 1, 4])):
            self.assertEqual(jouer("sans_outil", largeur)["vue"][2], attendu)

    def test_l_outil_a_installer_prend_son_bloc_et_main_avec(self):
        """Sur un ordinateur, sa propre rangée : sous main seul, il décalerait une liste et pas l'autre."""
        for largeur, main, outil in ((ORDINATEUR, [9, 4], [1, 12]), (TELEPHONE, [1, 4], [1, 4])):
            vue = jouer("attente", largeur)["vue"]
            self.assertEqual(vue, [*D_ORIGINE[largeur][:2], ["main", "m", *main], ["outil", "m", *outil], *D_ORIGINE[largeur][4:]])

    def test_un_apercu_se_glisse_sans_rien_changer_de_cote(self):
        vue = jouer("apercu", ORDINATEUR)["vue"]
        self.assertEqual(vue, [*D_ORDINATEUR[:4], ["apercu", "t", 1, 12], *D_ORDINATEUR[4:]])


@unittest.skipUnless(NODE, "node absent")
class Caler(unittest.TestCase):
    def test_ce_qu_une_tuile_deroule_vient_sous_la_bande_et_rien_ne_change_de_cote(self):
        """Sur toute la largeur, juste après elle : le clavier y entre depuis la tuile."""
        for largeur, large in ((ORDINATEUR, 12), (TABLETTE, 8), (TELEPHONE, 4)):
            vu = jouer("deroule", largeur)
            self.assertEqual((vu["avant"], vu["apres"]), (D_ORIGINE[largeur], D_ORIGINE[largeur]))
            self.assertEqual(vu["vus"], [["bandeau", 1, large]] * 3)
            self.assertEqual(vu["lignes"], 13)  # 600 px : treize lignes de 36 et leurs écarts

    def test_une_bande_rangee_a_droite_deroule_sur_la_meme_largeur(self):
        vu = jouer("droite", ORDINATEUR, {"ordinateur": [["main", "g"], ["bandeau", "x"], ["outil", "m"]]})
        self.assertEqual((next(x for x in vu["vue"] if x[0] == "bandeau")[2:4], vu["ou"]), ([5, 8], ["bandeau", 1, 12]))

    def test_une_hauteur_est_un_nombre_entier_de_lignes(self):
        """Une rangée a une seule hauteur ; une longue liste s'arrête au bas de l'écran."""
        self.assertEqual(jouer("hauteurs", ORDINATEUR), {"bandeau": 3, "main": 3, "outil": 3, "encours": 18, "historique": 18})

    def test_les_deux_listes_commencent_a_la_meme_hauteur(self):
        """La plus basse fait descendre l'autre : leurs titres sont sur une ligne."""
        self.assertEqual(jouer("bande", ORDINATEUR), {"inegales": ["5"] * 2, "egales": [""] * 2})

    def test_changer_de_largeur_change_de_rangement(self):
        self.assertEqual(jouer("ecrans", ORDINATEUR)["suite"], [D_ORDINATEUR, D_TABLETTE, DE_TELEPHONE, D_ORDINATEUR])

    def test_sans_donnees_la_bande_reste_seule_avec_la_machine(self):
        vu = jouer("panne", ORDINATEUR)
        entiere = ["compte-principal", "compte-second", "compte-codex", "machine", "charge"]
        self.assertEqual((vu["avant"], vu["pendant"], vu["apres"]), (["grille", "grille", True, False, entiere, False], ["avant", "avant", False, True, ["machine"], True, True], ["grille", "grille", True, False, entiere, False]))
        self.assertEqual(vu["vue"], D_ORDINATEUR)


@unittest.skipUnless(NODE, "node absent")
class Organiser(unittest.TestCase):
    ORDRE = ["accueil", "bandeau", "main", "outil", "apercu", "encours", "historique"]

    def test_une_taille_se_touche_et_se_retient_pour_cet_ecran(self):
        vu = jouer("taille", ORDINATEUR, {"telephone": [["encours", "g"]]})
        self.assertEqual((vu["barre"], vu["inertes"]), (True, True))  # pendant ce temps, rien de la page ne se touche
        self.assertEqual(vu["tailles"], {"accueil": "g x t*", "bandeau": "g x* t", "main": "m* g x", "outil": "m* g x", "encours": "g* x", "historique": "g x*"})
        self.assertEqual((vu["choisie"], vu["vue"][-1]), (["g"], ["historique", "g", 5, 4, "boîte"]))
        self.assertEqual((dict(vu["retenu"]["ordinateur"])["historique"], vu["retenu"]["telephone"]), ("g", [["encours", "g"]]))
        self.assertEqual(vu["fini"], [True, 0, False])
        self.assertEqual(jouer("relu", ORDINATEUR, vu["retenu"])["vue"], vu["vue"])  # la page rouverte

    def test_un_telephone_ne_propose_que_ce_qui_y_tient(self):
        self.assertEqual(jouer("clavier", TELEPHONE)["tailles"], {"accueil": "", "bandeau": "", "main": "m* g", "outil": "m* g", "encours": "", "historique": ""})

    def test_les_fleches_deplacent_sans_perdre_la_poignee(self):
        vu = jouer("clavier", TABLETTE)
        montres = [x for x in self.ORDRE if x != "apercu"]  # une case vide se franchit sans qu'on la voie
        self.assertEqual(vu["avance"], [[*montres[:4], "historique", "encours"], "encours", "En cours : 6 sur 6"])
        self.assertEqual((vu["bout"], vu["recule"]), (vu["avance"][0], montres))

    def test_tirer_au_doigt_par_la_poignee_seulement(self):
        vu = jouer("tirer", TELEPHONE)
        self.assertIsNone(vu["acote"])
        self.assertEqual(vu["pendant"], [self.ORDRE, 2, 1, True])  # l'ordre du document attend que le doigt se lève
        self.assertEqual((vu["apres"], vu["styles"]), (["accueil", "historique", *self.ORDRE[1:-1]], ["", False]))
        self.assertEqual([x[0] for x in vu["retenu"]["telephone"]], vu["apres"])

    def test_un_historique_qui_n_est_pas_dernier_defile_dans_sa_case(self):
        """Il s'allonge à mesure qu'on le lit : sinon, on n'atteindrait jamais ce qui le suit."""
        origine = [[x[0], x[1]] for x in DE_TELEPHONE]
        self.assertEqual(jouer("relu", TELEPHONE, {"telephone": origine})["vue"], DE_TELEPHONE)
        vue = jouer("relu", TELEPHONE, {"telephone": [*origine[:-2], origine[-1], origine[-2]]})["vue"]
        self.assertEqual(vue[-2:], [["historique", "g", 1, 4, "boîte"], ["encours", "g", 1, 4]])

    def test_un_rangement_abime_ou_ancien_se_complete(self):
        """Un widget retiré, une taille qu'il n'a pas, un doublon, un widget arrivé depuis : la page se range quand même."""
        garde = {"ordinateur": [["parti", "m"], ["historique", "p"], ["encours", "g"], ["encours", "x"], 7, ["constructor", "m"], ["outil", "g"]]}
        self.assertEqual([x[:2] for x in jouer("relu", ORDINATEUR, garde)["vue"]], [["accueil", "t"], ["bandeau", "x"], ["main", "m"], ["encours", "g"], ["historique", "x"], ["outil", "g"]])
        for garde in ({"ordinateur": "?"}, [], 3):
            self.assertEqual(jouer("relu", ORDINATEUR, garde)["vue"], D_ORDINATEUR)

    def test_un_rangement_ou_l_arbre_avait_sa_case_garde_l_historique_a_cote_des_taches(self):
        """L'arbre en très grand prenait deux emplacements et poussait la liste dessous. Sa case écartée, l'historique, qui le contient,
        prend la place que laissent les tâches, quelles que soient les tailles et l'ordre d'avant."""
        debut = [[x[0], x[1]] for x in D_ORDINATEUR[1:4]]  # sans l'accueil, arrivé bien après : il se met en tête
        a_gauche, a_droite = D_ORDINATEUR[-2:], [["historique", "x", 1, 8, "boîte"], ["encours", "g", 9, 4, "boîte"]]
        for listes, attendu in (
            ([["encours", "g"], ["arbre", "x"], ["historique", "g"]], a_gauche),
            ([["encours", "g"], ["arbre", "g"], ["historique", "g"]], a_gauche),
            ([["arbre", "m"], ["encours", "g"], ["historique", "x"]], a_gauche),
            ([["historique", "g"], ["arbre", "g"], ["encours", "g"]], a_droite),
            ([["encours", "x"], ["arbre", "g"], ["historique", "x"]], [["encours", "x", 1, 8, "boîte"], ["historique", "g", 9, 4, "boîte"]]),
        ):
            with self.subTest(listes):
                self.assertEqual(jouer("relu", ORDINATEUR, {"ordinateur": [*debut, *listes]})["vue"], [*D_ORDINATEUR[:4], *attendu])
        tablette = [["encours", "g"], ["arbre", "x"], ["historique", "g"]]  # l'arbre y était déjà dans l'historique : rien à rendre
        self.assertEqual(jouer("relu", TABLETTE, {"tablette": [["bandeau", "x"], *tablette]})["vue"][-2:], [["encours", "g", 1, 4], ["historique", "g", 5, 4]])

    def test_un_rangement_des_premieres_versions_prend_les_tailles_d_aujourd_hui(self):
        """Les tâches y tenaient d'origine deux tiers de l'écran. Une taille choisie depuis, elle, reste."""
        ancien = [["outil", "g"], ["apercu", "x"], ["encours", "x"], ["historique", "g"]]
        vue = jouer("relu", ORDINATEUR, {"ordinateur": ancien})["vue"]
        self.assertEqual((vue[2][:2], vue[-2:]), (["main", "m"], D_ORDINATEUR[-2:]))
        choisi = [*([x[0], x[1]] for x in D_ORDINATEUR[1:4]), ["encours", "x"], ["historique", "g"]]
        self.assertEqual(jouer("relu", ORDINATEUR, {"ordinateur": choisi})["vue"][-2:], [["encours", "x", 1, 8, "boîte"], ["historique", "g", 9, 4, "boîte"]])

    def test_par_defaut_ne_reprend_que_cet_ecran(self):
        vu = jouer("origine_reprise", ORDINATEUR, {"ordinateur": [["encours", "g"]], "telephone": [["encours", "g"]]})
        self.assertEqual((vu["vue"], vu["retenu"]), (D_ORDINATEUR, {"telephone": [["encours", "g"]]}))


if __name__ == "__main__":
    unittest.main()
