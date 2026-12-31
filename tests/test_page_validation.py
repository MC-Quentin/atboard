"""La page d'un projet qui fait valider ses PR avant leur CI (page_validation.cjs) : à essayer, « Valider », la relecture d'un brouillon.

    python3 -m unittest tests.test_page_validation
"""

import json
import subprocess
import unittest

from tests import NODE, OUTIL

A, B = "export-csv", "tri-colonnes"  # les tâches du projet inventé (tests/page_donnees.cjs)


@unittest.skipUnless(NODE, "node absent")
class Validation(unittest.TestCase):
    def jouer(self, parcours):
        fait = subprocess.run([NODE, "--no-warnings", f"{OUTIL}/tests/page_validation.cjs", f"{OUTIL}/page", parcours], capture_output=True, text=True, timeout=60)
        self.assertEqual(fait.returncode, 0, fait.stderr[-1500:])
        return json.loads(fait.stdout)

    def test_un_brouillon_a_essayer_puis_valide(self):
        vu = self.jouer("essai")
        self.assertEqual((vu["titre"], vu["premiere"], vu["cernee"]), ("En cours 2 · 1 t'attend", f"tache/{B}", True))
        self.assertEqual(vu["etapes"], ["EssaiÀ essayer", "RelectureFacultative", "CIEnsuite", "FusionPas encore"])
        self.assertEqual(vu["boutons"][:2], ["Voir", "Valider"])
        self.assertEqual((vu["tete"][0], vu["fiche"][:2]), ("À essayer", ["Valider", "Voir"]))
        titre, lignes, mots = vu["valider"]
        self.assertEqual((titre, lignes), ("Valider #43", ["Aperçu ouvertpas encore", "Relecturepersonne ne l'a reluePas fait"]))
        self.assertEqual(mots[1], "Cette version passe en prête : sa CI part. Il te restera à fusionner.")
        self.assertEqual((mots[2], vu["gestes"]), ("Changements visibles : regarde l'aperçu.", ["Voir", "Valider"]))  # un conseil : « Valider » reste à côté
        self.assertEqual((vu["manque"], vu["toast"], vu["ouverte"]), ("Pas validée : la PR a changé depuis", "#43 validée · sa CI part", False))
        self.assertEqual([(route, x["pr"], len(x["tete"]) >= 12) for route, x in vu["envois"]], [("valider", 43, True)] * 2)

    def test_les_reponses_toutes_faites_d_un_brouillon_a_essayer(self):
        rapides = self.jouer("essai")["rapides"]
        self.assertFalse({"Terminer", "Reprendre"} & set(rapides["liste"]))
        self.assertTrue(rapides["regarder"].startswith("Avant que je valide : "))
        self.assertIn("laisse la PR en brouillon", rapides["relis"])

    def test_un_brouillon_en_travail_ne_se_valide_pas(self):
        vu = self.jouer("travail")
        self.assertEqual((vu["cernee"], vu["valider"], vu["etapes"][-2:]), (False, 0, ["PRBrouillon", "FusionPas encore"]))
        self.assertNotIn("Valider", vu["boutons"])
        for texte in (vu["terminer"], vu["ouvrir"]):
            self.assertIn("Laisse la PR en brouillon et arrête-toi", texte)
            self.assertNotIn("passe la PR en prête", texte)
            self.assertNotIn("passe-la en prête", texte)
        self.assertIn("laisse-la en brouillon", vu["depart"])

    def test_la_relecture_d_un_brouillon_a_essayer(self):
        vu = self.jouer("relire")
        self.assertEqual((vu["relecteurs"] > 0, vu["kicker"]), (True, "Relire avec"))
        (relire, demande), (ecrire, message) = vu["envois"][:2]
        self.assertEqual((relire, demande, ecrire), ("relire", {"pr": 43, "relecteur": "codex"}, "ecrire"))
        self.assertIn("Pousse, sans passer la PR en prête", message["message"])
        self.assertNotIn("attends la CI", message["message"])

    def test_un_conflit_se_dit_avant_de_valider(self):
        vu = self.jouer("conflit")
        self.assertEqual((vu["boutons"][0], "Aperçu" in "".join(vu["lignes"])), ("Valider", False))  # ce projet ne sert pas d'aperçu
        self.assertIn("Conflit avec mainà régler par l'agent, avant sa CI", vu["lignes"])
        self.assertEqual((vu["msg"][-53:], vu["toast"]), ("une fois le conflit réglé. Il te restera à fusionner.", "#43 validée · sa CI partira une fois le conflit réglé"))

    def test_une_ci_qui_tourne_sur_les_brouillons_ou_pas_de_ci_du_tout(self):
        """Ni l'une ni l'autre ne retient « Valider », et la page ne promet pas une CI qui ne viendra pas."""
        for parcours, etape, suite in (("verte", "CIRéussie", "sa CI a déjà réussi"), ("casse", "CIEn échec", "sa CI a échoué, l'agent en sera averti"), ("sansci", "CIEnsuite", "sa CI part, si le projet en a une")):
            vu = self.jouer(parcours)
            self.assertEqual((etape in vu["etapes"], "Valider" in vu["boutons"], vu["msg"], vu["toast"]), (True, True, f"Cette version passe en prête : {suite}. Il te restera à fusionner.", f"#43 validée · {suite}"))

    def test_une_pr_validee_dont_la_tete_a_change(self):
        vu = self.jouer("validee")
        self.assertIn("Validée à une autre version", vu["puces"])
        self.assertIn("AperçuOuvert", vu["etapes"])
        self.assertEqual((vu["titre"], vu["geste"]), ("En cours 2 · 1 t'attend", "Fusionner"))  # le second geste, sans « Rendu vérifié »
        self.assertIn("Ton essaitu avais validé eeeeeee, le code a changé depuisÀ refaire", vu["lignes"])
        self.assertIn("Ce qui se voitinchangé depuis ton essai", vu["lignes"])
        self.assertIn("remets-la en brouillon (gh pr ready 43 --undo) AVANT de pousser", vu["envois"][0][1]["message"])

    def test_sa_ci_en_echec_se_corrige_sur_la_pr_prete(self):
        vu = self.jouer("rouge")
        self.assertIn("Validée", vu["puces"])
        message = vu["envois"][0][1]["message"]
        self.assertIn("Pousse, attends la CI", message)
        self.assertNotIn("brouillon", message)

    def test_sans_le_reglage_rien_ne_change(self):
        vu = self.jouer("eteint")
        self.assertEqual((vu["titre"], vu["etapes"][-2:]), ("En cours 2", ["PRBrouillon", "FusionPas encore"]))
        self.assertEqual([x for x in vu["boutons"] if x], ["Voir"])
        self.assertIn("passe la PR en prête et attends la CI", vu["terminer"])
        self.assertNotIn("Points", vu["onglets"])


if __name__ == "__main__":
    unittest.main()
