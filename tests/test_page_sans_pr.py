"""La page devant une tâche sans PR, des points restés ouverts, un agent qui attend, et « @ » dans la saisie (page_sans_pr.cjs).

    python3 -m unittest tests.test_page_sans_pr
"""

import json
import subprocess
import unittest

from tests import NODE, OUTIL

A, B, C = "export-csv", "tri-colonnes", "delai-de-frappe"  # les tâches du projet inventé (tests/page_donnees.cjs)


@unittest.skipUnless(NODE, "node absent")
class SansPR(unittest.TestCase):
    def jouer(self, parcours):
        fait = subprocess.run([NODE, "--no-warnings", f"{OUTIL}/tests/page_sans_pr.cjs", f"{OUTIL}/page", parcours], capture_output=True, text=True, timeout=60)
        self.assertEqual(fait.returncode, 0, fait.stderr[-1500:])
        return json.loads(fait.stdout)

    def test_poser_sur_main(self):
        vu = self.jouer("poser")
        self.assertEqual((vu["etapes"], vu["boutons"][0]), (["AgentDisponible", "Commits3", "Sur mainÀ poser"], "Poser sur main"))
        titre, commits, dit = vu["fiche"]
        self.assertEqual((titre, [x[:7] for x in commits]), ("Poser sur main", ["étape 3", "étape 2", "étape 1"]))
        self.assertIn("3 commits, réunis en un seul sur main. Aucune CI n'a vu ce changement", dit[1])
        self.assertEqual((vu["manque"], vu["toast"], vu["ouverte"]), ("Pas posé : conflit avec main (a.txt)", "Sur main · abcdef1 · conversation close", False))
        self.assertEqual([(route, x["tache"], len(x["tete"])) for route, x in vu["envois"]], [("poser", A, 12)] * 2)

    def test_toujours_une_pr_rien_ne_se_pose_sur_main(self):
        vu = self.jouer("toujours")
        self.assertEqual((vu["etapes"], vu["poser"]), (["AgentDisponible", "Commits3", "PRÀ ouvrir"], 0))
        for boutons in (vu["cartes"], vu["fiche"]):
            self.assertNotIn("Poser sur main", boutons)
        self.assertIn("Ouvrir la PR", vu["rapides"])
        self.assertEqual((vu["departs"], vu["rangs"]), (["Plan d'abord", "Enquête", "Avec une PR"], ["0", "1", "3"]))

    def test_une_question_repondue_se_termine_sans_rien_livrer(self):
        vu = self.jouer("terminer")
        # Elle ne traîne pas parmi celles qui avancent : sa ligne est dessous, avec ses deux gestes, la relire et la terminer.
        self.assertEqual((vu["encours"], vu["accueil"], vu["titres"]), (False, 0, ["En cours 1 · 1 t'attend", "Finies 1"]))
        self.assertEqual((len(vu["finie"]), "Rien à livrer" in vu["finie"][0], vu["finie"][0].endswith("Terminer")), (1, False, True))
        self.assertIn("Question ou analyse · s'archive seule dans 2 jours", vu["finie"][0])
        self.assertEqual((vu["envois"], vu["restent"]), ([["terminer", {"tache": A}]], []))

    def test_une_carte_dit_son_parcours_l_etape_la_suivante_et_le_geste(self):
        vu = self.jouer("inacheve")
        dit = ["Petit changement Travail à commiter · ensuite, poser sur main", "À toi demande-lui de commiter ce qu'il a changé, ou d'y renoncer"]
        self.assertEqual((vu["carte"], vu["fiche"], vu["finies"]), (dit, dit, 0))
        self.assertNotIn("Terminer", vu["boutons"])

    def test_ce_qui_attend_le_proprietaire_passe_devant(self):
        vu = self.jouer("attend")
        # la PR à fusionner, puis la question, la plus ancienne pourtant ; celle qui travaille ne l'attend pas
        self.assertEqual((vu["ordre"][:2], [x[1] for x in vu["ordre"][2:]]), ([[f"tache/{B}", True], [f"tache/{A}", True]], [False]))
        self.assertEqual((vu["titre"], vu["question"], vu["bouton"], vu["saisie"]), ("En cours 3 · 2 t'attendent", "Attend ta réponseJe garde les accents ?", "Répondre", True))
        self.assertEqual((vu["contribue"][0][-1], vu["contribue"][1]), ("PR#43", ["Pour la PR #43"]))
        self.assertIn("2 conversations", vu["pr"])

    def test_un_point_bloquant_se_confirme_sans_empecher(self):
        vu = self.jouer("malgre")
        self.assertEqual((vu["boutons"], vu["etapes"][-1]), (["Corriger · 1", "Fusionner"], "FusionÀ confirmer"))
        self.assertEqual(vu["geste"], "Fusionner malgré 1 point bloquant")
        self.assertEqual([(route, x["malgre"]) for route, x in vu["envois"]], [("fusionner", True)])

    def test_les_points_ouverts_se_retrouvent(self):
        vu = self.jouer("ouverts")
        self.assertEqual((vu["resume"], vu["points"]), ("Points ouverts (2) · 1 dit corrigé, à vérifier", ["Filtre perdu", "<b>Libellé</b>", "Filtre perdu"]))
        self.assertEqual((len(vu["classe"]["points"]), vu["classe"]["ouvert"], vu["classe"]["toast"]), (2, True, "Écarté : rien à y faireAnnuler"))
        self.assertEqual((vu["envois"], vu["rouvert"][:18]), ([["classer", {"pr": 42, "points": ["R4"]}], ["classer", {"pr": 42, "points": ["R4"], "annuler": True}]], "Points ouverts (2)"))
        self.assertTrue(vu["neuve"])  # sa tâche est partie : une neuve, dont la consigne se relit avant de partir
        self.assertIn("Corrige ce point resté ouvert de la PR #42 (« le panneau », fusionnée) :\n\n- Filtre perdu (important) — filtres.ts:4", vu["saisie"])
        self.assertIn("corrige 42 <réf>…", vu["saisie"])

    def test_citer_un_element_du_projet(self):
        vu = self.jouer("citer")
        self.assertEqual([x.split(" · ")[0] for x in vu["tout"]][:5], ["Tâche", "PR #43", "PR #42", "PR #41", "PR #40"])  # le travail en cours d'abord
        self.assertEqual([len(vu[k]) for k in ("mail", "rien", "commande")], [0, 0, 0])
        self.assertIn("PR #42 · le panneau des filtres se range sous la recherche", vu["mots"])
        self.assertTrue(vu["accents"][0].endswith("docs: décisions de la semaine"))
        self.assertTrue(vu["numero"][0].startswith("PR #41 · "))
        pose = "Comme PR #41 (« le tri revient à l'ordre d'origine au troisième clic », fusionnée, branche tache/tri-troisieme-clic)"
        self.assertEqual(vu["pose"], [f"{pose} mais en mieux", len(pose) + 1, []])
        self.assertEqual((vu["rang"][:3], "@" in vu["rang"][3], vu["rang"][3].startswith("Voir PR #")), ([True, "1", True], False, True))
        self.assertEqual(vu["echap"], [True, [], True, []])  # Échap ferme la liste, pas la fiche, et elle ne revient pas sous la frappe
        self.assertTrue(vu["apres"])


if __name__ == "__main__":
    unittest.main()
