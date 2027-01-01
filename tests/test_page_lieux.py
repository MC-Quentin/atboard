"""Où passent les tests d'une PR, dans la page (page_lieux.cjs).

    python3 -m unittest tests.test_page_lieux
"""

import json
import subprocess
import unittest

from tests import NODE, OUTIL


@unittest.skipUnless(NODE, "node absent")
class Lieux(unittest.TestCase):
    def jouer(self, parcours):
        fait = subprocess.run([NODE, "--no-warnings", f"{OUTIL}/tests/page_lieux.cjs", f"{OUTIL}/page", parcours], capture_output=True, text=True, timeout=60)
        self.assertEqual(fait.returncode, 0, fait.stderr[-1500:])
        return json.loads(fait.stdout)

    def test_un_refus_de_github_n_est_pas_un_echec(self):
        vu = self.jouer("refus")
        self.assertIn("CIPas lancée", vu["etapes"])
        self.assertEqual(vu["dit"], ["GitHub n'a pas lancé les testsplus de minutes de CI, ou un <paiement> refusé. Le code n'y est pour rien."])
        self.assertEqual([x for x in vu["boutons"] if "lancer" in x], ["Les lancer sur cette machine", "Les lancer sur atelier <b>"])
        self.assertEqual([(route, corps["pr"], corps["lieu"], len(corps["tete"]) >= 12) for route, corps in vu["envois"]], [("tests/lancer", 43, "ici", True)])
        self.assertEqual(vu["dite"], "Tests de la #43 : ils partent sur cette machine")
        self.assertEqual((vu["bilan"], [x for x in vu["boutons"] if "Corriger" in x or "Fusionner" in x]), ([], []))

    def test_le_lieu_du_projet_se_choisit_dans_les_reglages(self):
        vu = self.jouer("projet")
        self.assertEqual((vu["avant"], vu["source"]), (["[GitHub]", "Cette machine", "atelier <b>"], "Par défaut"))
        self.assertIn('À écrire dans /etc/atboard/<p>.toml, puis relance l\'installation :[tests] commande = ["npm", "run", "test"]Copier', vu["commande"])
        self.assertEqual(vu["delai"], "30")
        self.assertEqual(vu["refus"], ["Pas changé : cette page est à l'essai", vu["avant"]])
        self.assertEqual((vu["apres"], vu["dit"]), (["GitHub", "[Cette machine]", "atelier <b>"], "Tests : Cette machine"))
        self.assertEqual(vu["envois"], [["tests/lieu", {"lieu": "ici"}]] * 2)

    def test_une_pr_peut_avoir_le_sien(self):
        vu = self.jouer("pr")
        self.assertEqual((vu["avant"], vu["apres"]), (["[GitHub]", "Cette machine", "atelier <b>"], ["GitHub", "[Cette machine]", "atelier <b>"]))
        self.assertEqual((vu["note"], vu["rendu"]), ("Comme le projet. Un autre choix ne vaudra que pour cette PR.",) * 2)
        self.assertEqual(vu["propre"], "Pour cette PR seulement ; le projet : GitHub.")
        self.assertEqual(vu["envois"], [["tests/lieu", {"pr": 43, "lieu": "ici"}], ["tests/lieu", {"pr": 43, "lieu": None}]])

    def test_un_passage_se_lance_s_arrete_et_se_relance(self):
        vu = self.jouer("passage")
        self.assertEqual(vu["avant"], ["Pas encore lancés sur cette version", ["Lancer les tests"]])
        self.assertEqual((vu["parti"], vu["arrete"]), (["Ils attendent leur tour", ["Arrêter"]], ["Arrêtés", ["Relancer"]]))
        self.assertEqual([route for route, _ in vu["envois"]], ["tests/lancer", "tests/arreter"])
        self.assertNotIn("lieu", vu["envois"][0][1])

    def test_son_journal_se_suit_jusqu_a_la_fin(self):
        vu = self.jouer("journal")
        self.assertEqual((vu["titre"], vu["texte"], vu["fin"], vu["etat"]), ("Tests de la #43", "ligne <1>", "ligne <1>\nfin", "Réussis"))
        self.assertIn("npm run test", vu["note"])
        self.assertEqual(len(vu["demandes"]), 2)  # fini : il ne se redemande plus

    def test_la_fenetre_fusionner_dit_d_ou_vient_l_issue(self):
        vu = self.jouer("fusion")
        self.assertIn("TestsRéussis", vu["etapes"])  # jamais « CI »
        self.assertEqual(vu["controles"][0], "Tests, cette machineont réussi sur cette machine ; GitHub ne les a pas vérifiésRéussi")
        self.assertEqual(vu["mots"][1:], ["Ses tests ont tourné sur cette version, pas sur sa fusion avec main, qui a avancé depuis.",
                                          "Ses tests n'ont pas dit le niveau de risque, que ton projet attend de sa CI : à toi d'en juger."])  # fmt: skip
        self.assertEqual(vu["geste"], "Donner mon accord et fusionner")

    def test_en_echec_ailleurs_l_agent_a_de_quoi_corriger(self):
        vu = self.jouer("casses")
        self.assertEqual((vu["etapes"][0], vu["boutons"][0]), ("TestsEn échec", "Corriger · 1"))

    def test_coupes_ils_se_relancent_sans_rien_corriger(self):
        vu = self.jouer("coupes")
        self.assertEqual((vu["etapes"][0], vu["dit"], vu["boutons"][0]), ("TestsPas lancés", ["Les tests n'ont pas tourné sur cette machinecoupés <net>"], "Relancer les tests"))
        self.assertEqual([route for route, _ in vu["envois"]], ["tests/lancer"])

    def test_une_machine_s_ajoute_dit_ce_qui_lui_manque_et_se_retire(self):
        vu = self.jouer("machines")
        self.assertEqual(vu["vide"], 0)
        self.assertIn("Allumer le jumelage", vu["jumelage"])  # éteint par défaut : la page ne demande rien à une adresse qui n'existe pas
        for attendu in ("grange Pas prête", "4 cœurs · 8 Go de mémoire · 40 Go libres · vérifiée", "git n'y est pas <installé>", "Vérifier", "Retirer"):
            self.assertIn(attendu, vu["ligne"])
        self.assertEqual((vu["choix"], vu["dit"]), (["[GitHub]", "Cette machine", "grange"], "grange n'est pas encore prête"))
        self.assertEqual(vu["apres"], [False, ["[GitHub]", "Cette machine"]])
        self.assertEqual(vu["envois"], [["tests/machine", {"nom": "grange"}], ["tests/machine", {"nom": "grange", "retirer": True}]])

    def test_les_minutes_et_ce_qui_manque_pour_le_vrai_compteur(self):
        vu = self.jouer("minutes")
        self.assertEqual(len(vu["accueil"]), 1)
        self.assertIn("Environ 85 % des minutes de CI du mois utilisées", vu["accueil"][0])
        self.assertEqual((vu["titre"], vu["dit"][0]), ("Minutes de CI chez GitHub compte", "Environ 85 % 1 700 utilisées sur 2 000, 300 restantes"))
        for attendu in ("Remise à zéro le 1 févr. 2030", "Estimation, d'après les travaux du mois dans 2 dépôts privés", "3 passages encore à lire", "GitHub ne dit pas la formule", "Relevé il y a 11 min"):
            self.assertIn(attendu, vu["dit"][1])
        self.assertEqual((vu["dit"][2], vu["commande"]), ("Pour le vrai compteur, il manque un <droit> au jeton de gh : user. À lancer toi-même sur cette machine :", "gh auth refresh -h github.com -s user"))
        self.assertEqual((vu["seuil"], vu["ailleurs"]), ("80", True))
        self.assertEqual((vu["public"], vu["champ"], vu["envois"]), (["Dépôt public : ses tests ne consomment aucune minute."], False, [["tests/minutes", {}]]))

    def test_la_pr_d_un_fork_n_a_pas_le_choix(self):
        self.assertFalse(self.jouer("fork")["la"])


if __name__ == "__main__":
    unittest.main()
