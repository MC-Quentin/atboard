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
        self.assertEqual(self.voir("lecteur"), {"charge": ["js/lab.js"], "apres": "conso", "cache": True, "offre": None})  # styles/lab.css le cache avec les réglages

    def test_sans_cible_elle_dit_quoi_faire(self):
        self.assertIn("déclare une cible", self.voir("vide")["dit"])

    def test_lancer_suivre_lire_comparer(self):
        vu = self.voir("programme")
        self.assertEqual((vu["choix"], vu["repos"]), (0, 0))  # aucun parcours ni durée à choisir ; rien en cours : rien ne se demande
        self.assertRegex(vu["servir"], r"Ouvrir l'app et enregistrer Ici, tu sauras quand\.$")
        self.assertEqual(vu["machines"], ["API <img src=x>service, au repos MesurerOù part le temps"])
        self.assertEqual(vu["replies"], [["Mesurer pour les agents", False], ["Mesurer la machine (1)", False], ["Place et import : 0,7 Mo sur 60 au plus", False]])
        self.assertEqual([x[:16] for x in vu["gardes"]], ["API <img src=x>,", "Session dans l'a", "API <img src=x>,", "API <img src=x>,"])  # une seule liste, par date
        self.assertIn("2 à surveiller", vu["gardes"][2])
        self.assertIn("référence", vu["gardes"][3])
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
        self.assertEqual([x[0] for x in vu["envois"]], ["lab/arreter"])

    def test_effacer_demande_une_fois_puis_efface(self):
        vu = self.voir("vider")
        self.assertEqual((vu["demande"], vu["envois"]), (["Tout effacer pour de bon", 0], [["lab/vider", {"tout": True}]]))

    def test_ce_que_demandent_les_agents_se_voit_et_s_ouvre_d_un_toucher(self):
        vu = self.voir("agents")
        self.assertEqual(vu["avis"], "Mesure demandée : tache-<img src=x>main · 2 min environ · 1 autre en attente Ouvrir")
        self.assertEqual(vu["demandes"], ["1. tache-<img src=x>Main · 2 scénarios, 2 min environ OuvrirRetirer", "2. tache-<img src=x>Sa version, 1a2b3c4 · 2 scénarios, 2 min environ OuvrirRetirer"])
        self.assertEqual(vu["images"], 0)
        self.assertEqual(vu["envois"], [["lab/arreter", {"id": "d1"}], *[["lab/ouvrir", {"id": "d2"}]] * 3])  # tant que son aperçu se prépare, puis l'app

    def test_un_appareil_pret_qui_revient_de_l_app_enchaine(self):
        vu = self.voir("suite")
        self.assertEqual(vu["envois"], [["lab/ouvrir", {"id": "d1"}]] * 3)

    def test_le_dernier_releve_s_ajoute_a_la_bande(self):
        vu = self.voir("bande")
        self.assertEqual((vu["offre"], vu["avant"]), ("Dernière mesureLab", [False, 0]))  # proposé derrière le « + » : rien ne se demande avant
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
