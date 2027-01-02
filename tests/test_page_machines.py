"""Le volet « Machines » des réglages (page_machines.cjs). Les machines jointes par ssh ont leur parcours dans test_page_lieux.py.

    python3 -m unittest tests.test_page_machines
"""

import json
import subprocess
import unittest

from tests import NODE, OUTIL


@unittest.skipUnless(NODE, "node absent")
class Machines(unittest.TestCase):
    def jouer(self, parcours):
        fait = subprocess.run([NODE, "--no-warnings", f"{OUTIL}/tests/page_machines.cjs", f"{OUTIL}/page", parcours], capture_output=True, text=True, timeout=60)
        self.assertEqual(fait.returncode, 0, fait.stderr[-1500:])
        return json.loads(fait.stdout)

    def test_de_jumeler_a_retirer(self):
        vu = self.jouer("parcours")
        self.assertEqual(vu["durees"], ["Jusqu'à ce que je la retire", "Une heure", "Un jour", "Une semaine"])
        self.assertIn("grange PrêtePar ssh, pour les tests · 4 cœurs · 8 Go de mémoire", vu["ssh"])
        self.assertEqual((vu["lignes"], vu["copier"]), (["curl <unix>", "irm windows"],) * 2)
        for attendu in ("Portable <b> demande à être jumelée", "042 137", "Confirmer", "Refuser"):
            self.assertIn(attendu, vu["attente"])
        for attendu in ("En ligne", "macOS 26.4 · Apple M3 · 8 cœurs · 24 Go de mémoire", "Navigateurs : Chrome, Safari", "Rien n'y tourne en ce moment.", "sans limite de temps", "Retirer"):
            self.assertIn(attendu, vu["jumelee"])
        self.assertNotIn("carte graphique Apple M3", vu["jumelee"])  # la même puce : dite une fois
        self.assertEqual((vu["restent"], vu["dit"]), (False, "Son jeton ne vaut plus rien"))
        self.assertIn("Portable <b> : retirée depuis la page", vu["finies"])
        self.assertEqual(vu["envois"], [["jumelage/inviter", {"duree": "jour"}], ["jumelage/confirmer", {"id": "a1"}], ["jumelage/retirer", {"id": "a1"}]])

    def test_en_ligne_arretee_absente_finie(self):
        vu = self.jouer("vues")
        for dit, attendu in zip(vu["machines"], ("En ligne", "Arrêtée sur place", "Hors ligne"), strict=False):
            self.assertIn(attendu, dit)
        self.assertIn("Jumelée jusqu'au", vu["machines"][1])
        self.assertIsNone(vu["machines"][3])
        self.assertIn("sa durée est passée", vu["finies"])
        self.assertFalse(vu["gras"])  # un nom de machine ne fait pas de balise

    def test_un_refus_se_dit_et_un_code_s_annule(self):
        self.assertEqual(self.jouer("refus"), {"erreur": "10 machines au plus", "formulaire": True})
        vu = self.jouer("annuler")
        self.assertEqual((vu["formulaire"], vu["envois"][1]), (True, ["jumelage/annuler", {}]))

    def test_une_capacite_branchee_s_accorde(self):
        vu = self.jouer("capacite")
        self.assertIn("Navigateur : un agent <ouvre>. tu ne le lui as pas accordé. Accorder", vu["vu"])
        self.assertEqual(vu["envois"], [["jumelage/accorder", {"id": "a1", "capacite": "navigateur", "oui": True}]])

    def test_le_navigateur_se_voit_et_s_arrete(self):
        vu = self.jouer("navigateur")
        self.assertNotIn("Rien n'y tourne", vu["active"])
        self.assertIn("Révoquer l’accès", vu["active"])
        for dit, attendu in zip(vu["dits"], ("ma-tache <b> se sert du navigateur, version main, sur https://app.example.org/", "aucun agent ne peut le rouvrir", "relance le compagnon là-bas", "Il reste ton accord sur la machine"), strict=True):
            self.assertIn(attendu, dit)
        self.assertEqual((vu["image"], vu["copier"], vu["gras"][0]), (f"/__versions/jumelage/image/a1/{'f' * 16}", "colle <moi>", "ma-tache <b>"))
        self.assertEqual(vu["envois"], [["jumelage/arreter", {"id": "a1", "oui": True}], ["jumelage/arreter", {"id": "b2", "oui": False}]])

    def test_a_l_essai_les_reglages_se_font_sur_la_page_installee(self):
        vu = self.jouer("essai")
        self.assertEqual((vu["lectures"], vu["activation"], vu["ssh"]), (0, False, True))
        self.assertEqual(vu["lien"], "https://dev.example.org#reglages=machines")
        self.assertEqual(vu["projet"], "https://dev.example.org#reglages=projets")

    def test_eteint_ou_chez_un_autre_projet_rien_n_est_demande(self):
        vu = self.jouer("eteint")
        self.assertIn("aucune machine ne peut joindre Atboard", vu["dit"])
        self.assertEqual((vu["lectures"], vu["ssh"], vu["envois"]), (0, True, [["ajuster", {"valeurs": {"jumelage.actif": True}}]]))
        vu = self.jouer("chez")
        self.assertIn("depuis le premier projet", vu["dit"])
        self.assertEqual((vu["lectures"], vu["ssh"]), (0, True))


if __name__ == "__main__":
    unittest.main()
