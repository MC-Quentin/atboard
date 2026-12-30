"""Dans la page : la fiche d'une tâche, ce que saura l'agent qui prend la suite, un seul fil à travers les agents, et les tâches finies.

    python3 -m unittest tests.test_page_contexte
"""

import unittest

from atboard.socle import reglages
from tests import NODE
from tests.test_page_modules import PAGE, A, node


@unittest.skipUnless(NODE, "node absent")
class Contexte(unittest.TestCase):
    def jouer(self, parcours):
        return node("page_contexte.cjs", PAGE, parcours)

    def test_un_seul_fil_un_repere_au_changement_d_agent_et_plus_ancien(self):
        vu = self.jouer("fil")
        repere = f"{reglages.NOMS_COMPTES['principal']} prend la suite"
        fin = ["Et sur mobile ?", "Aussi.", repere, "Garde la deuxième", "Fait."]
        self.assertEqual(vu["avant"][: len(fin) + 1], ["Plus ancien", *fin])
        self.assertEqual(vu["remonte"][: len(fin) + 2], ["Trie la liste", "Deux pistes.", *fin])  # rien en double, plus rien avant
        self.assertEqual(vu["relu"][: len(fin) + 3], ["Trie la liste", "Deux pistes.", *fin, "Merci"])  # une relecture garde ce qu'il a remonté
        self.assertEqual(vu["recus"], [f"echanges/{A}/m3"])

    def test_voir_ce_qui_sera_transmis_puis_revenir_a_son_message(self):
        vu = self.jouer("transmis")
        nom = reglages.NOMS_COMPTES["second"]
        self.assertEqual((vu["sans"], vu["cout"]), (False, f"Nouvelle conversation avec {nom} Voir ce qu'il saura"))
        self.assertEqual((vu["titre"], vu["texte"], vu["gras"]), (f"Ce que recevra {nom}", "Tu reprends la tâche\n<fiche>\nD1 <b>", False))
        self.assertEqual(vu["retour"], ["Applique la deuxième", "second", vu["cout"]])
        self.assertEqual(vu["envois"], [])

    def test_lire_et_corriger_la_fiche(self):
        vu = self.jouer("fiche")
        self.assertEqual(vu["titres"], ["Décisions", "Contrôles faits", "Reste à vérifier"])
        self.assertFalse(vu["gras"])
        for debut, sceau in (("CI de la PR #7", "Constaté par Atboard"), ("Le tri marche", "Déclaré, pas vérifié"), ("npm test", "Test en échec, code 1")):
            self.assertTrue(any(x.startswith(debut) and sceau in x for x in vu["points"]), debut)
        self.assertEqual((vu["champ"], vu["garde"]), (["On garde <b>SQLite</b>", False], "On garde SQLite, en lecture"))
        self.assertEqual(vu["refus"], ["Pas enregistré : une phrase de 3 à 400 caractères", "On garde SQLite, en lecture"])
        self.assertEqual(vu["note"], [False, True])
        corrige = {"tache": A, "geste": "corriger", "ref": "D1", "genre": "decision", "texte": "On garde SQLite, en lecture"}
        self.assertEqual(vu["envois"], [corrige, corrige, {"tache": A, "geste": "verifier", "ref": "R1", "genre": "reste", "texte": "Un vrai téléphone"},
                                        {"tache": A, "geste": "ajouter", "ref": "", "genre": "reste", "texte": "La migration"}])  # fmt: skip

    def test_relire_une_tache_finie(self):
        vu = self.jouer("finies")
        self.assertEqual(vu["bouton"], "Tâches finies (2)")
        self.assertTrue(vu["liste"][0].startswith("Le panneau des filtresPR #42 · "), vu["liste"])
        self.assertEqual((vu["titre"], vu["fil"], vu["images"]), ("Le panneau des filtres", ["Plus ancien", "Range le panneau", "Un autre agent prend la suite", "Rangé."], False))  # ses images sont parties
        self.assertEqual(vu["remonte"], ["Bonjour", "Range le panneau", "Un autre agent prend la suite", "Rangé."])
        self.assertEqual(vu["fiche"], [3, False, False])  # elle se lit, elle ne se récrit plus
        self.assertEqual(vu["commits"], ["panneau-filtres", "onglet-semaine", None])

    def test_rien_de_tout_cela_pour_un_autre_compte(self):
        vu = self.jouer("autre")
        self.assertEqual((vu["bouton"], vu["fiche"], vu["recus"]), (False, False, []))


if __name__ == "__main__":
    unittest.main()
