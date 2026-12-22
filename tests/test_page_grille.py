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
AGENTS = ["compte-principal", "compte-second", "compte-codex", "machine"]  # les carrés du projet inventé
# Chaque case : le widget, sa taille, sa première colonne, sa largeur en colonnes ; « boîte » : elle défile chez elle.
D_ORDINATEUR = [*([c, "m", 1 + 2 * i, 2] for i, c in enumerate(AGENTS)), ["main", "m", 9, 2], ["outil", "m", 11, 2], ["encours", "x", 1, 8, "boîte"], ["historique", "g", 9, 4, "boîte"]]
D_TABLETTE = [*([c, "m", 1 + 2 * i, 2] for i, c in enumerate(AGENTS)), ["main", "g", 1, 4], ["outil", "g", 5, 4], ["encours", "x", 1, 8], ["historique", "x", 1, 8]]
DE_TELEPHONE = [*([c, "p", 1 + i, 1] for i, c in enumerate(AGENTS)), ["main", "m", 1, 2], ["outil", "m", 3, 2], ["encours", "g", 1, 4], ["historique", "g", 1, 4]]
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

    def test_les_carres_remplissent_leurs_rangees_quel_que_soit_leur_nombre(self):
        """Quatre par rangée ; ceux qui restent s'élargissent. `(sa colonne, sa largeur)`, dans l'ordre."""
        quatre, deux, trois = [(1, 1), (2, 1), (3, 1), (4, 1)], [(1, 2), (3, 2)], [(1, 1), (2, 1), (3, 2)]
        for comptes, attendu in ((1, deux), (2, trois), (3, quatre), (4, trois + deux), (5, quatre + deux), (6, quatre + trois), (7, quatre * 2)):
            with self.subTest(comptes):
                vu = {ecran: [tuple(x[2:4]) for x in vue[: comptes + 1]] for ecran, vue in jouer("carres", TELEPHONE, comptes).items()}
                self.assertEqual(vu, {"telephone": attendu, "tablette": [(2 * col - 1, 2 * large) for col, large in attendu]})

    def test_un_widget_a_sa_section_et_sa_ligne(self):
        """Une section sans ligne resterait hors du rangement ; une ligne sans section casserait la page."""
        declares = re.findall(r"^  (\w+): \['([^']+)', '([pmgx]+)', (.+?)\],?(?: //.*)?$", lire("page/js/grille.js"), re.M)
        carres = [["compte-principal", "Principal"], ["compte-second", "Second"], ["compte-codex", "ChatGPT"], ["machine", "Machine"]]
        self.assertEqual([*carres, *([nom, titre] for nom, titre, _, _ in declares)], jouer("origine", ORDINATEUR)["widgets"])
        for nom, _, tailles, origine in declares:
            for trois in re.findall(r"'([pmgx]+)'", origine):
                self.assertEqual((len(trois), set(trois) - set(tailles)), (3, set()), nom)  # une par écran, parmi les siennes

    def test_la_feuille_et_le_script_comptent_les_memes_lignes(self):
        ligne, ecart = re.search(r"LIGNE = (\d+), ECART = (\d+)", lire("page/js/grille.js")).groups()
        self.assertIn(f"{{--ecart:{ecart}px;grid-auto-rows:{ligne}px}}", lire("page/styles/grille.css"))

    def test_sans_l_outil_main_prend_sa_place(self):
        for largeur, attendu in ((ORDINATEUR, ["main", "g", 9, 4]), (TABLETTE, ["main", "x", 1, 8]), (TELEPHONE, ["main", "g", 1, 4])):
            self.assertEqual(jouer("sans_outil", largeur)["vue"][4], attendu)

    def test_l_outil_a_installer_prend_son_bloc_et_main_avec(self):
        for largeur, col in ((ORDINATEUR, 9), (TELEPHONE, 1)):
            vue = jouer("attente", largeur)["vue"]
            self.assertEqual(vue, [*D_ORIGINE[largeur][:4], ["main", "m", col, 4], ["outil", "m", col, 4], *D_ORIGINE[largeur][6:]])

    def test_un_apercu_se_glisse_sans_rien_changer_de_cote(self):
        vue = jouer("apercu", ORDINATEUR)["vue"]
        self.assertEqual(vue, [*D_ORDINATEUR[:6], ["apercu", "x", 1, 8], *D_ORDINATEUR[6:]])


@unittest.skipUnless(NODE, "node absent")
class Caler(unittest.TestCase):
    def test_ce_qu_un_carre_deroule_vient_sous_lui_et_rien_ne_change_de_cote(self):
        """Sur la largeur des tâches, juste après lui : le clavier y entre depuis le carré."""
        for largeur, large in ((ORDINATEUR, 8), (TABLETTE, 8), (TELEPHONE, 4)):
            vu = jouer("deroule", largeur)
            self.assertEqual((vu["avant"], vu["apres"]), (D_ORIGINE[largeur], D_ORIGINE[largeur]))
            self.assertEqual(vu["vus"], [[c, 1, large] for c in ("compte-principal", "compte-codex", "machine")])
            self.assertEqual(vu["lignes"], 13)  # 600 px : treize lignes de 36 et leurs écarts

    def test_un_carre_du_bloc_de_droite_deroule_de_son_cote(self):
        garde = {"ordinateur": [[x[0], x[1]] for x in (*D_ORDINATEUR[:3], *D_ORDINATEUR[4:6], D_ORDINATEUR[3])]}
        vu = jouer("droite", ORDINATEUR, garde)
        self.assertEqual((next(x for x in vu["vue"] if x[0] == "machine")[2:4], vu["ou"]), ([11, 2], ["machine", 9, 4]))

    def test_une_hauteur_est_un_nombre_entier_de_lignes(self):
        """Une rangée a une seule hauteur ; une longue liste s'arrête au bas de l'écran."""
        self.assertEqual(jouer("hauteurs", ORDINATEUR), {"compte-principal": 3, "machine": 3, "main": 3, "outil": 3, "encours": 18, "historique": 18})

    def test_changer_de_largeur_change_de_rangement(self):
        self.assertEqual(jouer("ecrans", ORDINATEUR)["suite"], [D_ORDINATEUR, D_TABLETTE, DE_TELEPHONE, D_ORDINATEUR])

    def test_sans_donnees_la_machine_reste_seule_puis_reprend_sa_case(self):
        vu = jouer("panne", ORDINATEUR)
        self.assertEqual((vu["avant"], vu["pendant"], vu["apres"]), (["grille", "grille", True, False], ["avant", "avant", False, True, True], ["grille", "grille", True, False]))
        self.assertEqual(vu["vue"], D_ORDINATEUR)


@unittest.skipUnless(NODE, "node absent")
class Organiser(unittest.TestCase):
    ORDRE = [*AGENTS, "main", "outil", "apercu", "encours", "historique"]

    def test_une_taille_se_touche_et_se_retient_pour_cet_ecran(self):
        vu = jouer("taille", ORDINATEUR, {"telephone": [["encours", "g"]]})
        self.assertEqual((vu["barre"], vu["inertes"]), (True, True))  # pendant ce temps, rien de la page ne se touche
        self.assertEqual(vu["tailles"], {**dict.fromkeys(AGENTS, "p m* g"), "main": "m* g x", "outil": "m* g x", "encours": "g x*", "historique": "g* x"})
        self.assertEqual((vu["choisie"], vu["vue"][-1]), (["x"], ["historique", "x", 1, 8, "boîte"]))
        self.assertEqual((dict(vu["retenu"]["ordinateur"])["historique"], vu["retenu"]["telephone"]), ("x", [["encours", "g"]]))
        self.assertEqual(vu["fini"], [True, 0, False])
        self.assertEqual(jouer("relu", ORDINATEUR, vu["retenu"])["vue"], vu["vue"])  # la page rouverte

    def test_un_telephone_ne_propose_que_ce_qui_y_tient(self):
        self.assertEqual(jouer("clavier", TELEPHONE)["tailles"], {**dict.fromkeys(AGENTS, "p* m"), "main": "m* g", "outil": "m* g", "encours": "", "historique": ""})

    def test_les_fleches_deplacent_sans_perdre_la_poignee(self):
        vu = jouer("clavier", TABLETTE)
        montres = [x for x in self.ORDRE if x != "apercu"]  # une case vide se franchit sans qu'on la voie
        self.assertEqual(vu["avance"], [[*montres[:6], "historique", "encours"], "encours", "En cours : 8 sur 8"])
        self.assertEqual((vu["bout"], vu["recule"]), (vu["avance"][0], montres))

    def test_tirer_au_doigt_par_la_poignee_seulement(self):
        vu = jouer("tirer", TELEPHONE)
        self.assertIsNone(vu["acote"])
        self.assertEqual(vu["pendant"], [self.ORDRE, 1, 0, True])  # l'ordre du document attend que le doigt se lève
        self.assertEqual((vu["apres"], vu["styles"]), (["historique", *self.ORDRE[:-1]], ["", False]))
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
        self.assertEqual([x[:2] for x in jouer("relu", ORDINATEUR, garde)["vue"]], [*([c, "m"] for c in AGENTS), ["main", "m"], ["encours", "g"], ["historique", "g"], ["outil", "g"]])
        for garde in ({"ordinateur": "?"}, [], 3):
            self.assertEqual(jouer("relu", ORDINATEUR, garde)["vue"], D_ORDINATEUR)

    def test_par_defaut_ne_reprend_que_cet_ecran(self):
        vu = jouer("origine_reprise", ORDINATEUR, {"ordinateur": [["encours", "g"]], "telephone": [["encours", "g"]]})
        self.assertEqual((vu["vue"], vu["retenu"]), (D_ORDINATEUR, {"telephone": [["encours", "g"]]}))


if __name__ == "__main__":
    unittest.main()
