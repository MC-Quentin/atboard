"""La bande des visualisations, en haut de la page : ce qu'elle montre, ce que son « + » ajoute, range et retire, et ses graphiques. La
vraie page, dans Node seul (tests/page_bandeau.cjs).

    python3 -m unittest tests.test_page_bandeau
"""

import json
import re
import unittest

from tests import NODE, lire
from tests.test_page_modules import PAGE, node

ORIGINE = ["compte-principal", "compte-second", "compte-codex", "machine", "charge"]
AUTRES = [f"{quoi}-{compte}" for compte in ("principal", "second", "codex") for quoi in ("limites", "usage")]
PLUS = "ouvrir"  # la dernière case


def jouer(parcours, garde=None):
    return node("page_bandeau.cjs", PAGE, parcours, *([json.dumps(garde)] if garde is not None else []))


@unittest.skipUnless(NODE, "node absent")
class Bande(unittest.TestCase):
    def test_d_origine_les_comptes_la_machine_sa_charge_et_le_plus_au_bout(self):
        vu = jouer("origine")
        self.assertEqual(vu["cases"], [*ORIGINE, PLUS])
        self.assertEqual((vu["offertes"], vu["ici"]), (AUTRES, ORIGINE))
        self.assertEqual(vu["eteints"], [["monter", ORIGINE[0]], ["descendre", ORIGINE[-1]]])
        self.assertEqual((vu["usage"], vu["courbes"]), (0, 1))  # ce que la bande ne montre pas ne se demande pas
        self.assertEqual(vu["glisse"], [True, True])  # rien ne dépasse : aucun bouton

    def test_la_charge_se_trace_sans_combler_les_trous(self):
        vu = jouer("origine")
        self.assertEqual(vu["charge"], "Charge · 24 hProcesseur 80 %Mémoire 72 %")
        self.assertEqual([len(re.findall("M", d)) for d in vu["traits"]], [1, 1])
        self.assertEqual([re.findall(r"[ML][\d.]+ (\d+)", d) for d in vu["traits"]], [["80", "60", "40", "20"], ["50", "50", "30", "28"]])

    def test_ajouter_met_la_tuile_avant_le_plus_et_la_retient(self):
        vu = jouer("ajouter")
        self.assertEqual((vu["cases"], vu["fiche"]), ([*ORIGINE, "limites-principal", PLUS], [True, False]))
        self.assertEqual(vu["dit"], "Principal, limites en jauges : ajoutée")
        self.assertRegex(vu["limites"], r"^Limites de Principal : 5 h \d+\s%, Semaine \d+\s%$")
        self.assertEqual(vu["usage"], "Pri14 jours60 $")  # vingt jours, c'est trop vieux
        self.assertEqual(vu["barres"], [14, "height:100.0%", "height:50.0%", "height:0.0%"])
        self.assertEqual(vu["retenu"], {"vues": [*ORIGINE, "limites-principal", "usage-principal"], "retirees": []})
        self.assertEqual(vu["deroule"], [True, ["compte-principal", "limites-principal"]])
        self.assertEqual(vu["volet"], "Consommation")
        self.assertEqual(jouer("relu", vu["retenu"])["cases"], [*vu["retenu"]["vues"], PLUS])  # la page rouverte

    def test_ranger_et_retirer(self):
        vu = jouer("ranger")
        self.assertEqual(vu["descendue"], ["compte-second", "compte-principal", *ORIGINE[2:], PLUS])
        self.assertEqual(vu["clavier"], ["descendre", "compte-principal"])  # le bouton touché garde le clavier
        self.assertEqual(vu["remontee"], [*ORIGINE, PLUS])
        reste = [x for x in ORIGINE if x != "compte-second"]
        self.assertEqual((vu["avant"], vu["apres"]), (True, [False, [*reste, PLUS], True]))  # son détail part avec elle
        self.assertEqual(vu["retenu"], {"vues": reste, "retirees": ["compte-second"]})
        self.assertEqual(vu["vide"], [PLUS])
        self.assertEqual(jouer("relu", {"vues": [], "retirees": ORIGINE})["cases"], [PLUS])  # une bande vidée le reste

    def test_la_machine_retiree_ne_laisse_pas_son_detail_ouvert(self):
        """Pendant une coupure elle se montre, retirée ou non, et se touche ; au retour des données, plus aucune tuile ne refermerait son détail."""
        garde = {"vues": ORIGINE[:3], "retirees": ["machine", "charge"]}
        vu = jouer("coupure", garde)
        self.assertEqual((vu["ouverte"][:2], vu["coupee"], vu["revenue"]), (["compte-principal", False], ["machine", True, "1"], ["compte-principal", False, ""]))
        self.assertEqual(jouer("deroulee", garde)["ouverte"], ["compte-principal", False, ""])  # déroulée avant d'être retirée, page rouverte
        reste = {"vues": [*ORIGINE[:3], "charge"], "retirees": ["machine"]}
        self.assertEqual(jouer("coupure", reste)["revenue"], ["compte-principal", True, "1"])  # sa charge, elle, la referme

    def test_une_bande_abimee_ou_ancienne_se_complete(self):
        """Une visualisation disparue, un doublon ; un compte arrivé depuis se montre après celui qui le précède."""
        garde = {"vues": ["machine", "parti", "machine", 7, "constructor", "compte-principal"], "retirees": ["charge"]}
        self.assertEqual(jouer("relu", garde)["cases"], ["machine", "compte-principal", "compte-second", "compte-codex", PLUS])
        for garde in ({"vues": "?"}, [], 3):
            self.assertEqual(jouer("relu", garde)["cases"], [*ORIGINE, PLUS])

    def test_qui_ne_fait_que_lire_n_a_pas_la_consommation(self):
        """Le service la refuserait : elle n'est pas proposée, et une tuile gardée d'avant ne la demande pas."""
        vu = jouer("lecture_seule", {"vues": ["usage-principal"]})
        self.assertEqual((vu["usage"], vu["offertes"]), (0, [x for x in AUTRES if x.startswith("limites")]))

    def test_le_grand_graphique_de_la_charge(self):
        vu = jouer("charge")
        self.assertEqual((vu["deroule"], vu["cache"]), ([True, ["machine", "charge"]], True))
        self.assertEqual((vu["dernier"], vu["avant"], vu["pointe"]), ("80 %Processeur72 %Mémoire", "60 %Processeur70 %Mémoire", "20 %Processeur50 %Mémoire"))
        self.assertEqual((vu["quitte"], vu["replie"]), (True, ""))
        self.assertEqual(vu["chiffres"][-1], "20 %50 %")

    def test_les_hauteurs_de_la_feuille_et_du_script_s_accordent(self):
        """La grille compte deux lignes pour la bande sans la mesurer : ses tuiles doivent y tenir juste."""
        ligne, ecart, bande = map(int, re.search(r"LIGNE = (\d+), ECART = (\d+), MINI = \d+, BANDE = (\d+)", lire("page/js/grille.js")).groups())
        self.assertIn(f"min-height:{bande * ligne + (bande - 1) * ecart}px;", lire("page/styles/bandeau.css"))


if __name__ == "__main__":
    unittest.main()
