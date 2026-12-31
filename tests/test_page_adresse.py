"""Ce qu'une adresse demande à la page, dans la vraie page et Node seul (tests/page_adresse.cjs) : `#tache=…` prépare une tâche sans rien
en envoyer, `#ouvrir=…` mène à une conversation.

    python3 -m unittest tests.test_page_adresse
"""

import unittest

from tests import NODE
from tests.test_page_modules import PAGE, A, node


@unittest.skipUnless(NODE, "node absent")
class Adresse(unittest.TestCase):
    def voir(self, parcours):
        vu = node("page_adresse.cjs", PAGE, parcours)
        self.assertEqual(vu["fuites"], [], parcours)  # rien de ce texte n'est parti au service
        self.assertNotIn("tache=", vu["avant"]["adresse"])
        return vu

    def test_le_texte_est_dans_la_saisie_tel_quel_et_l_adresse_est_nue(self):
        vu = self.voir("texte")
        self.assertEqual((vu["avant"]["saisie"], vu["avant"]["images"]), (vu["attendu"], 0))  # du texte, jamais du HTML
        self.assertEqual((vu["avant"]["adresse"], vu["avant"]["onglet"]), ("https://dev.example.org/?projet=x", []))
        self.assertEqual((vu["textes"], vu["avant"]["toast"]), (1, "Texte venu d'un lien : relis-le avant d'envoyer"))
        self.assertEqual(self.voir("plus")["avant"]["saisie"], "Trier la liste")

    def test_un_texte_deja_commence_reste_et_se_dit(self):
        vu = self.voir("deja")
        self.assertEqual((vu["avant"]["saisie"], vu["textes"]), (vu["attendu"], 2))
        self.assertEqual(vu["avant"]["toast"], "Texte venu d'un lien ; le tien est gardé dans Brouillons")

    def test_un_second_lien_la_page_ouverte(self):
        vu = self.voir("touche")
        self.assertEqual((vu["apres"]["saisie"], vu["textes"]), ("Un second lien", 2))
        self.assertIn("gardé dans Brouillons", vu["apres"]["toast"])

    def test_sans_session_il_attend_la_connexion_dans_l_onglet(self):
        vu = self.voir("connexion")
        self.assertIsNone(vu["avant"]["saisie"])
        self.assertEqual(len(vu["avant"]["onglet"]), 1)
        self.assertEqual((vu["apres"]["saisie"], vu["apres"]["onglet"]), (vu["attendu"], []))

    def test_ce_qui_ne_s_ouvre_pas_le_dit_et_ne_reste_nulle_part(self):
        for parcours, dit in (("long", "Lien trop long : une consigne a 12 000 caractères au plus"), ("illisible", "Lien illisible : rien n'est ouvert"), ("vide", ""),
                              ("lecteur", "Réservé au compte du propriétaire"), ("ouvrir_absente", "Cette tâche n'est plus là"), ("autre", "")):  # fmt: skip
            with self.subTest(parcours):
                vu = self.voir(parcours)
                self.assertEqual((vu["avant"]["saisie"], vu["avant"]["onglet"], vu["textes"], vu["avant"]["toast"]), (None, [], 0, dit))
        self.assertEqual(vu["avant"]["adresse"], "https://dev.example.org/#ailleurs")  # un fragment qui n'est pas à nous

    def test_un_caractere_cache_ne_passe_pas(self):
        self.assertEqual(self.voir("cache")["avant"]["saisie"], "Ajoute un filtre\nici")

    def test_le_lien_d_une_tache_mene_a_sa_conversation(self):
        vu = self.voir("ouvrir")
        self.assertEqual((vu["fiche"], vu["avant"]["adresse"]), (f"tache/{A}", f"https://dev.example.org/?projet=x#ouvrir={A}"))  # la sienne : elle se partage


if __name__ == "__main__":
    unittest.main()
