"""La page pendant qu'un aperçu se prépare, la mise en veille d'un geste, un conflit découvert en fusionnant (page_vivante.cjs).

    python3 -m unittest tests.test_page_vivante
"""

import json
import subprocess
import unittest

from tests import NODE, OUTIL

A, B = "export-csv", "tri-colonnes"  # les tâches du projet inventé (tests/page_donnees.cjs)
DEVANT = "Tu peux continuer à te servir de la page : elle te préviendra."


@unittest.skipUnless(NODE, "node absent")
class Vivante(unittest.TestCase):
    def jouer(self, parcours):
        fait = subprocess.run([NODE, "--no-warnings", f"{OUTIL}/tests/page_vivante.cjs", f"{OUTIL}/page", parcours], capture_output=True, text=True, timeout=60)
        self.assertEqual(fait.returncode, 0, fait.stderr[-1500:])
        return json.loads(fait.stdout)

    def test_mettre_en_veille(self):
        vu = self.jouer("veille")
        self.assertEqual((vu["travail"], vu["carte"]), ("Arrêter et mettre en veille", "AgentTravaille"))
        self.assertEqual(vu["refusee"], ["Pas en veille : un brouillon attend dans sa saisie"])
        self.assertEqual(vu["reste"], ["2 programmes tournent encore et s'arrêteraient avec elle : node serveur.js, Attendre la CI", "Mettre en veille quand même"])
        self.assertEqual([(route, x["tache"], x["malgre"]) for route, x in vu["envois"]], [("veille", A, False), ("veille", A, False), ("veille", A, True)])
        self.assertEqual((vu["toast"], vu["apres"]), ("En veille, ton message est revenu", [False, "AgentEn veille", None]))  # le service répondait encore « au travail »
        self.assertEqual((vu["revenu"], vu["ensuite"]), ("Le fichier s'ouvre mal dans le tableur, regarde.", "AgentTravaille"))

    def test_le_reste_de_la_page_garde_son_rythme(self):
        """Les PR, la CI et les agents se relisaient seulement une fois l'aperçu prêt : la page paraissait figée."""
        vu = self.jouer("rythme")
        etats, donnees = vu["pendant"]  # en cent secondes
        self.assertGreater(etats, 15)
        self.assertIn(donnees, range(3, 9))
        self.assertGreater(vu["tardent"], 4)  # des données qui tardent ne retiennent pas l'état de l'aperçu
        self.assertGreater(vu["relire"], 3)  # GitHub calcule encore ce qui se fusionne : toutes les 4 s
        self.assertEqual(vu["calme"], 0)  # plus rien ne se prépare : plus rien à en demander

    def test_une_reponse_ancienne_ne_fait_pas_reculer_l_apercu(self):
        etapes = self.jouer("croisees")["etapes"]
        self.assertEqual(etapes[etapes.index("Démarrage"):], ["Démarrage"], etapes)

    def test_devant_sa_preparation_elle_s_ouvre_seule(self):
        vu = self.jouer("ouvrir")
        self.assertEqual(vu["carte"], ["Version · 0 s", DEVANT])
        self.assertEqual((vu["demandes"], vu["envois"], vu["avis"], vu["retenu"]), (1, ["voir", "choisir"], None, None))  # un second « Voir » n'a rien relancé

    def test_occupe_ailleurs_un_avis_le_previent(self):
        vu = self.jouer("prevenir")
        self.assertEqual((vu["avis"], vu["envois"], vu["fiche"]), (f"Aperçu prêt : #43 · {B}Ouvrir×", ["voir"], True))
        self.assertTrue(vu["retenu"])  # la page quittée maintenant le redirait
        self.assertEqual((vu["apres"][0][0], vu["apres"][1:]), ("choisir", [None, None]))

    def test_preparee_d_avance_elle_ne_derange_personne(self):
        vu = self.jouer("davance")
        self.assertEqual((vu["avant"], vu["prete"][0], vu["prete"][2:]), ([None, None, 0], None, ["Voirprête", 0]))
        self.assertTrue(vu["prete"][1].endswith("· préparé d'avance"), vu["prete"][1])
        self.assertEqual((vu["envois"], vu["retenu"]), (["voir"], True))

    def test_quitter_la_page_ne_perd_pas_la_demande(self):
        vu = self.jouer("revenir")
        self.assertEqual((vu["encore"][0], vu["encore"][2]), (None, 0))
        self.assertTrue(vu["encore"][1])
        self.assertEqual((vu["manquee"], vu["apres"]), (f"Aperçu impossible : #43 · {B}Pourquoi×", [None, None]))

    def test_la_duree_habituelle_et_celle_qui_n_est_plus_normale(self):
        vu, tard = self.jouer("duree"), "la préparation est peut-être bloquée."
        self.assertEqual(vu["habituelle"], ["Construction · 40 s · d'habitude 2 min", "Arrêter"])
        self.assertEqual(vu["sans"], ["Construction · 40 s", "Arrêter"])  # jamais mesurée : rien d'inventé
        self.assertEqual(vu["tard"], ["Construction · 3 min 20 · d'habitude 1 min", f"Bien plus long que d'habitude : {tard}", "Recommencer", "Arrêter"])
        self.assertEqual(vu["sans_fin"][1:], [f"Plus de dix minutes : {tard}", "Recommencer", "Arrêter"])
        self.assertEqual(vu["plusieurs"], vu["tard"][:3])
        self.assertEqual([route for route, _ in vu["envois"]], ["arreter", "voir"])

    def test_un_conflit_se_confie_d_un_geste(self):
        vu = self.jouer("conflit")
        self.assertEqual(vu["dit"], ["Pas fusionnée : elle est en conflit avec main (liste.ts, tri.ts)", "Faire régler par l'agent"])
        self.assertEqual((vu["envois"], vu["carte"], vu["fusionner"]), (["fusionner"], "FusionConflit", False))  # rien n'est parti sans le geste
        route, parti = vu["parti"]
        self.assertEqual((route, parti["tache"], vu["onglet"]), ("ecrire", B, "conversation"))
        self.assertIn("La branche est en conflit avec main (bloquant) — liste.ts, tri.ts", parti["message"])
        self.assertIn("fusionne origin/main dans ta branche", parti["message"])


if __name__ == "__main__":
    unittest.main()
