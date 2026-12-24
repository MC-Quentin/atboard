"""La fenêtre du Lab : la vraie page, dans Node seul (tests/page_lab.cjs).

    python3 -m unittest tests.test_page_lab
"""

import unittest

from tests import NODE
from tests.test_page_modules import PAGE, node


@unittest.skipUnless(NODE, "node absent")
class FenetreDuLab(unittest.TestCase):
    def voir(self, parcours):
        return node("page_lab.cjs", PAGE, parcours)

    def test_eteint_rien_ne_se_charge(self):
        self.assertEqual(self.voir("eteint"), {"charge": [], "bouton": False})

    def test_un_autre_compte_n_en_voit_pas_le_bouton(self):
        self.assertEqual(self.voir("lecteur"), {"charge": ["js/lab.js"], "apres": "reglages", "cache": True, "offre": None})  # styles/lab.css le cache avec les réglages

    def test_sans_cible_elle_dit_quoi_faire(self):
        self.assertIn("déclare une cible", self.voir("vide")["dit"])

    def test_lancer_suivre_lire_comparer(self):
        vu = self.voir("programme")
        self.assertEqual(vu["cibles"], ["L'app (page web)", "API <img src=x> (service)"])
        self.assertEqual((vu["scenarios"], vu["repos"]), (["Au repos", "Au chargement"], 0))  # rien en cours : rien ne se demande
        self.assertIn("2 à surveiller", vu["releves"][0])
        self.assertIn("référence", vu["releves"][1])
        self.assertEqual(vu["envois"], [["lab/mesurer", {"cible": "api", "scenario": "repos"}]])
        self.assertEqual(vu["images"], 0)  # ce qu'écrit un agent reste du texte
        self.assertIn("<img src=x>", vu["entete"])
        self.assertEqual(vu["prudence"], "Attention : machine chargée.")
        self.assertEqual(vu["surveiller"], ["!Mémoire : 150 Mo (budget du projet : 120 Mo au plus)"])
        self.assertEqual(vu["ecarts"], ["Mémoiremoins bien (+50 %)100 Mo → 150 Mo", "Processuspas de différence nette100 Mo → 150 Mo"])
        self.assertEqual(vu["mesures"], ["Mémoire!150 Mo", "Processus3"])  # sans repère ni budget : aucun avis
        self.assertEqual(vu["absents"], ["Réseau reçu : l'unité ne compte pas"])
        self.assertEqual(vu["points"], 2)
        self.assertTrue(vu["point"].startswith("100 Mo "))
        self.assertEqual([x[0][-4:] for x in vu["contre"]], ["aaaa", "cccc"])
        self.assertEqual(vu["incomparables"], "Ces deux relevés ne se comparent pas : deux appareils différents.")
        self.assertEqual(vu["efface"], [False, "Effacer pour de bon"])
        self.assertTrue(vu["sans_suivi"])  # finie : plus rien ne se demande

    def test_une_page_propose_d_ouvrir_l_app_et_s_arrete(self):
        vu = self.voir("page")
        self.assertEqual(vu["lien"], "https://dev.example.org:8443/")
        self.assertEqual([x[0] for x in vu["envois"]], ["lab/mesurer", "lab/arreter"])
        self.assertEqual(vu["raison"], "Pas de relevé : arrêtée.")

    def test_le_dernier_releve_s_ajoute_a_la_bande(self):
        vu = self.voir("bande")
        self.assertEqual((vu["offre"], vu["avant"]), ("Dernier relevéLab", [False, 0]))  # proposé derrière le « + » : rien ne se demande avant
        self.assertRegex(vu["tuile"], r"^API <img src=x>, au repos2 à surveiller5 janv\. .* · <img src=x>$")
        self.assertEqual((vu["lus"], vu["images"]), (1, 0))
        self.assertIn("API <img src=x> · au repos", vu["ouvert"])
        self.assertEqual(self.voir("retenue"), {"gardee": ["lab", "machine"], "lus": 1})  # le Lab arrive après la page : sa place l'attendait

    def test_un_refus_ou_un_echec_se_lit(self):
        self.assertEqual(self.voir("occupee")["erreur"], "Pas lancée : une autre mesure est en cours")
        vu = self.voir("rate")
        self.assertEqual((vu["raison"], vu["relancer"]), ("Pas de relevé : mon-api.service ne tourne pas.", True))


if __name__ == "__main__":
    unittest.main()
