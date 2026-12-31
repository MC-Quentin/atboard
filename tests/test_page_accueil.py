"""L'accueil de la page (page/js/accueil.js) : ta décision, en cours, à essayer, prêt à livrer, en production ; et les tâches finies hors de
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
        return vu, vu["reponses"]

    def test_cinq_reponses_avant_tout_le_reste_et_chaque_ligne_mene_au_geste(self):
        vu, dit = self.jouer("tout")
        self.assertEqual((vu["premier"], list(dit)), ("accueil", ["decision", "encours", "essai", "livrer", "production"]))
        self.assertEqual({k: x["titre"] for k, x in dit.items()}, {"decision": "Ta décision 3", "encours": "En cours 1", "essai": "À essayer 2", "livrer": "Prêt à livrer 1", "production": "En production"})
        self.assertCountEqual(dit["decision"]["lignes"], [["Question", "Attend ta réponse · <b>Rouge</b> ou bleu", "Répondre"], [TRI, "#43 · Réserves : pas relue, pas essayée", "Fusionner"], ["Poser", "3 commits, sans PR", "Poser"]])
        self.assertEqual(dit["encours"]["lignes"][0][0], EXPORT)
        # Un brouillon à essayer : l'essai est ce qu'on propose, il ne se redit pas en réserve.
        self.assertEqual(dit["essai"]["lignes"], [["Essai", "#45 · Réserves : pas relue", "Essayer"], [TRI, "#43 · Changements visibles, aperçu pas encore ouvert", "Voir"]])
        self.assertEqual((dit["livrer"]["lignes"], dit["production"]["lignes"][0][0]), ([["2 changements sur main", "Tri · Autre", "Livrer"]], "site 1.4.2"))
        self.assertEqual(vu["mene"], {"question": "Question", "fusionner": "Fusionner #43 dans main", "poser": "Poser sur main", "essai": "Valider #45", "encours": EXPORT, "livrer": "Livraison"})

    def test_une_tache_finie_n_est_plus_en_cours(self):
        vu, dit = self.jouer("tout")
        self.assertEqual((vu["finies"], vu["titres"][-1]), (["Finie"], "Finies 1"))
        self.assertNotIn("Finie", str(dit))

    def test_une_livraison_faite_n_est_plus_en_cours_et_ses_notes_se_posent_d_un_geste(self):
        vu, dit = self.jouer("livrees")
        self.assertEqual(vu["finies"], ["Faite", "Retenue", "Notes"])  # échouée, elle se regarde encore
        self.assertEqual([[x[0].split(" · ")[0], x[1]] for x in vu["dites"]], [["Livraison réussie", "Terminer"], ["Livrée, 1 fichier modifié, pas commité", "Voir"], ["Livrée, notes à poser", "Poser"]])
        self.assertEqual([x for x in dit["decision"]["lignes"] if "Livrée" in x[1]], [["Retenue", "Livrée, 1 fichier modifié, pas commité", "Voir"], ["Notes", "Livrée, notes à poser", "Poser"]])
        self.assertEqual((vu["mene"][0], "Notes" in str(dit["encours"])), ("Poser sur main", False))

    def test_ce_qui_est_dans_main_est_fini_et_dit_ce_qui_le_retient(self):
        vu, dit = self.jouer("rangees")
        self.assertEqual((vu["finies"], [x[0] for x in dit["encours"]["lignes"]]), (["Seule", "Gardee"], [EXPORT]))
        self.assertEqual(vu["dites"], [["PR #7 fusionnée · se range seule", "Terminer"], ["tout est déjà sur main · gardée : 1 fichier modifié, pas commité · demande-lui d'y renoncer, ou d'ouvrir une PR", "Voir"]])
        self.assertEqual((vu["fiche"][0], "Son travail est sur main (PR #7 fusionnée)" in vu["fiche"][1]), ("Terminer cette tâche", True))

    def test_rien_a_dire_se_dit(self):
        _, dit = self.jouer("rien")
        self.assertEqual({k: x["vide"] for k, x in dit.items()},
                         {"decision": "Rien ne t'attend.", "encours": "Aucune tâche en route.", "livrer": "Aucune version ni livraison connue.", "production": "Le projet ne dit pas ce qui tourne."})  # fmt: skip

    def test_ce_qui_deborde_se_deroule(self):
        _, dit = self.jouer("beaucoup")
        self.assertEqual((dit["encours"]["titre"], len(dit["encours"]["lignes"]), dit["encours"]["plus"]), ("En cours 5", 5, "et 2 de plus"))

    def test_l_accord_d_une_livraison_avec_ce_que_personne_n_a_verifie(self):
        _, dit = self.jouer("accord")
        self.assertEqual(dit["decision"]["lignes"][0], ["Livraison prête", "Attend ton accord · Réserves : pas essayée", "Lire"])
        self.assertEqual(dit["production"]["lignes"], [["api", "Contenu inconnu : deux dires", None]])
        _, dit = self.jouer("demande")  # une tâche la mène, et le demande dans sa conversation : une seule ligne
        self.assertEqual([x for x in dit["decision"]["lignes"] if "accord" in x[1]], [["Maj", "Livraison prête, attend ton accord · Je bascule le site · Réserves : pas essayée", "Répondre"]])

    def test_une_livraison_en_route_ou_un_projet_qui_publie_des_versions(self):
        _, dit = self.jouer("route")
        self.assertEqual([x[0] for x in dit["livrer"]["lignes"]], ["Livraison : échouée", "Contenu de la production inconnu"])
        _, dit = self.jouer("publie")
        self.assertEqual((dit["livrer"]["lignes"], dit["production"]["lignes"]), ([["3 changements depuis la 0.1.0", "Les tests de main échouent", "Publier"]], [["0.1.0", "Dernière version publiée", None]]))

    def test_un_lecteur_n_a_rien_a_decider(self):
        vu, dit = self.jouer("lecteur")
        self.assertEqual((dit, vu["premier"] == "accueil"), ({}, False))

    def test_une_correction_declaree_ne_passe_jamais_pour_verifiee(self):
        """L'étape disait « Corrigée », en vert, sur la seule parole de l'agent."""
        vu, _ = self.jouer("dites")
        self.assertIn("RelectureÀ revérifier", vu["etapes"])
        self.assertEqual((vu["bilan"], vu["reserves"]), (["1 dit corrigé"], "Réserves 1 correction seulement déclarée · pas essayée"))
        self.assertEqual(vu["fiche"], ["CIréussie sur cette versionRéussi", "Correctionsl'agent dit avoir corrigé 1 remarqueDéclaré", "Ton essaiaucun essai notéPas fait"])


if __name__ == "__main__":
    unittest.main()
