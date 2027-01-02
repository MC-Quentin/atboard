"""L'accueil de la page (page/js/accueil.js) : recherche, décisions et production ; et les tâches finies hors de
« En cours ». La vraie page, dans Node seul (tests/page_accueil.cjs).

    python3 -m unittest tests.test_page_accueil
"""

import unittest

from tests import NODE
from tests.test_page_modules import PAGE, node

TRI = "Un clic sur l'en-tête trie la colonne"
EXPORT = "Export CSV de la liste"


@unittest.skipUnless(NODE, "node absent")
class Accueil(unittest.TestCase):
    def jouer(self, parcours):
        vu = node("page_accueil.cjs", PAGE, parcours)
        self.assertFalse(vu["injecte"])  # ce qu'écrit un agent se lit, et ne devient jamais du code de la page
        return vu

    def test_une_ligne_par_tache_et_chaque_geste_ouvre_sa_fiche(self):
        vu = self.jouer("tout")
        self.assertEqual((vu["premier"], vu["branche"]), ("accueil", "Voir main"))
        self.assertEqual(vu["lignes"], [TRI, "Essai", "Question", "Poser", EXPORT])
        self.assertEqual(vu["etats"], ["À fusionner", "À essayer", "Question", "À poser", "Travaille"])
        self.assertEqual(vu["question"], "<b>Rouge</b> ou bleu")
        self.assertEqual(vu["reserves"], ["Réserves pas relue · pas essayée", "Réserves pas relue"])
        self.assertEqual(vu["essai"][:2], ["Voir", "Valider"])
        self.assertIn("site 1.4.2 depuis le", vu["production"])
        self.assertIn("2 changements de main à livrer", vu["production"])
        self.assertEqual(vu["mene"], {"question": "Question", "fusionner": "Fusionner #43 dans main", "poser": "Poser sur main", "essai": "Valider #45", "encours": EXPORT, "livrer": "Livraison"})

    def test_recherche_et_decisions_se_combinent_et_survivent_a_la_relecture(self):
        vu = self.jouer("tout")
        self.assertEqual((vu["appel"], vu["filtre"]), ("4", [TRI, "Essai", "Question", "Poser"]))
        self.assertEqual(vu["cherche"], [["Essai"], [TRI], [], "Aucune tâche ne correspond."])
        self.assertEqual((vu["retrouve"], vu["relu"]), ([EXPORT], [[EXPORT], True]))

    def test_une_discussion_a_l_instant_passe_devant_des_commits_plus_recents(self):
        """Sans commit, une tâche porte la date de la branche principale : elle quittait les dix conversations récentes."""
        vu = self.jouer("tri")
        travaux = [f"Travail-{i}" for i in range(1, 11)]
        self.assertEqual(vu["raccourcis"], [EXPORT, TRI, "Fil", *travaux[:7]])  # au travail, puis par dernier message ou commit
        self.assertEqual((vu["tri"], vu["lignes"]), ("priorite", [TRI, *travaux, EXPORT, "Fil"]))  # « À poser » l'attend : devant

    def test_le_tri_choisi_range_la_liste_et_se_retrouve(self):
        vu = self.jouer("tri")
        travaux = [f"Travail-{i}" for i in range(1, 11)]
        self.assertEqual(vu["tris"]["activite"], [EXPORT, TRI, "Fil", *travaux])
        self.assertEqual(vu["tris"]["recentes"], [TRI, *travaux, "Fil", EXPORT])
        self.assertEqual(vu["tris"]["anciennes"], [EXPORT, "Fil", *reversed(travaux), TRI])
        self.assertEqual(vu["tris"]["nom"], [EXPORT, "Fil", *travaux, TRI])  # « Travail-10 » après « Travail-9 »
        self.assertEqual((vu["deplie"], vu["garde"]), (True, "nom"))
        garde = self.jouer("tri-garde")
        self.assertEqual((garde["tri"], garde["lignes"]), ("nom", vu["tris"]["nom"]))
        inconnu = self.jouer("tri-inconnu")
        self.assertEqual((inconnu["tri"], inconnu["lignes"]), ("priorite", vu["lignes"]))

    def test_une_tache_finie_quitte_aussi_les_raccourcis(self):
        vu = self.jouer("tout")
        self.assertEqual((vu["finies"], vu["titres"][-1]), (["Finie"], "Finies 1"))
        self.assertCountEqual(vu["raccourcis"], vu["lignes"])

    def test_une_livraison_faite_n_est_plus_en_cours_et_ses_notes_se_posent_d_un_geste(self):
        vu = self.jouer("livrees")
        self.assertEqual(vu["finies"], ["Faite", "Retenue", "Notes"])  # échouée, elle se regarde encore
        self.assertEqual([[x[0].split(" · ")[0], x[1]] for x in vu["dites"]], [["Livraison réussie", "Terminer"], ["Livrée, 1 fichier modifié, pas commité", "Voir"], ["Livrée, notes à poser", "Poser"]])
        self.assertEqual((vu["mene"], vu["appel"]), ("Poser sur main", "3"))
        self.assertNotIn("Notes", vu["lignes"])

    def test_ce_qui_est_dans_main_est_fini_et_dit_ce_qui_le_retient(self):
        vu = self.jouer("rangees")
        self.assertEqual((vu["finies"], vu["lignes"]), (["Seule", "Gardee"], [TRI, EXPORT]))
        self.assertEqual(vu["dites"], [["PR #7 fusionnée · se range seule", "Terminer"], ["tout est déjà sur main · gardée : 1 fichier modifié, pas commité · demande-lui d'y renoncer, ou d'ouvrir une PR", "Voir"]])
        self.assertEqual((vu["fiche"][0], "Son travail est sur main (PR #7 fusionnée)" in vu["fiche"][1]), ("Terminer cette tâche", True))

    def test_rien_a_dire_et_liste_longue(self):
        vu = self.jouer("rien")
        self.assertEqual((vu["lignes"], vu["creation"]), ([], True))
        self.assertIn("Non renseignée", vu["production"])
        vu = self.jouer("beaucoup")
        self.assertEqual((vu["titres"], len(vu["lignes"])), (["En cours 5"], 5))

    def test_l_accord_de_livraison_ne_compte_qu_une_fois(self):
        vu = self.jouer("accord")
        for mot in ("api", "deux dires", "en attente de ton accord", "pas essayée"):
            self.assertIn(mot, vu["production"])
        # Une PR à fusionner et une livraison, que sa conversation demande l'accord ou non.
        self.assertEqual((vu["appel"], self.jouer("demande")["appel"]), ("2", "2"))

    def test_publication_et_production_sont_distinctes(self):
        route = self.jouer("route")["production"]
        self.assertIn("Échouée", route)
        self.assertIn("Écart inconnu", route)
        publie = self.jouer("publie")["production"]
        self.assertNotIn("Production", publie)
        for mot in ("Version publiée", "0.1.0", "Tests en échec", "3 changements à publier"):
            self.assertIn(mot, publie)

    def test_sans_app_les_fichiers_ou_l_historique_selon_le_compte(self):
        self.assertEqual(self.jouer("sans")["branche"], "Fichiers de stable")
        vu = self.jouer("lecteur")
        self.assertEqual((vu["branche"], vu["premier"]), ("Historique de stable", "encours"))
        self.assertEqual((vu["production"], vu["raccourcis"], vu["appel"], vu["creation"]), ("", [], "", False))

    def test_une_correction_declaree_ne_passe_jamais_pour_verifiee(self):
        """L'étape disait « Corrigée », en vert, sur la seule parole de l'agent."""
        vu = self.jouer("dites")
        self.assertIn("RelectureÀ revérifier", vu["etapes"])
        self.assertEqual((vu["bilan"], vu["reserves"]), (["1 dit corrigé"], "Réserves 1 correction seulement déclarée · pas essayée"))
        self.assertEqual(vu["fiche"], ["CIréussie sur cette versionRéussi", "Correctionsl'agent dit avoir corrigé 1 remarqueDéclaré", "Ton essaiaucun essai notéPas fait"])


if __name__ == "__main__":
    unittest.main()
