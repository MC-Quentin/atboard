"""La fenêtre « Livraison » de la page, jouée dans Node devant un service inventé (page_livraison.cjs)."""

import json
import subprocess
import unittest

from tests import NODE, OUTIL


@unittest.skipUnless(NODE, "Node absent")
class Livraison(unittest.TestCase):
    maxDiff = None

    def jouer(self, parcours):
        fait = subprocess.run([NODE, f"{OUTIL}/tests/page_livraison.cjs", f"{OUTIL}/page", parcours], capture_output=True, text=True, timeout=60)
        self.assertEqual(fait.returncode, 0, fait.stderr[-2000:])
        return json.loads(fait.stdout.splitlines()[-1])

    def test_choisir_puis_preparer(self):
        vu = self.jouer("choix")
        dix7, notes, dix4, sans, douze = "Connexion par clé de sécurité", "<b>le brouillon</b> ne se perd plus", "Enregistrer ses filtres", "2 commits sans PR", "Filtres par étiquette"
        self.assertEqual(vu["entree"], ["Mise à jour · 5 changements", "Mise à jour possible : 5 changements de plus qu'en production"])
        groupes, pied, injecte = vu["tout"]
        self.assertEqual((groupes["Part dans cette mise à jour"], groupes["Restera à livrer"], pied, injecte), ([dix7, notes, dix4, sans, douze], [], ["Continuer avec tout (5)"], False))
        self.assertEqual(groupes["À fusionner d'abord"], ["Tri par colonne"])
        self.assertEqual(vu["conflit"], [[douze], "#14 ne s'applique pas sans #12", ["Inclure aussi #12", "Laisser #14 de côté"]])
        self.assertEqual(vu["inclus"], [[], ["Continuer avec tout (5)"]])
        self.assertEqual(vu["ecartes"], [[dix4, douze], ["Continuer avec 3 sur 5"]])
        titre, groupes, haut, suite, pied = vu["recap"]
        self.assertEqual((titre, groupes["Part"], groupes["Restera à livrer"]), ("Préparer la mise à jour ?", [f"#17{dix7}", f"#15{notes}", sans], [f"#14{dix4}", f"#12{douze}"]))
        self.assertEqual((haut, pied), (f"Risque élevé : #17 {dix7}", ["Donner mon accord et préparer la mise à jour"]))
        self.assertIn("Rien ne part en production à ce geste.", suite)
        self.assertEqual(vu["envoi"], ["livraison-preparer", {"choix": ["sans", "pr:15", "pr:17"], "marque": "m1", "commit": "d" * 40, "t": 1000, "accord": True}])
        self.assertEqual(vu["fin"][:2], ["Mise à jour préparée", ["Commitddddddd", "Brancherelease/2026-12-19-ddddddd"]])

    def test_main_qui_bouge_fait_relire_et_garde_ce_qui_etait_ecarte(self):
        vu = self.jouer("bouge")
        self.assertEqual((vu["titre"], vu["erreur"]), ("Livraison", "Main ou la production ont changé : relis ce qui part"))
        self.assertEqual((vu["groupes"]["Restera à livrer"], vu["groupes"]["Part dans cette mise à jour"][0]), (["Connexion par clé de sécurité"], "Arrivée entre-temps"))
        self.assertEqual((vu["pied"], vu["essai"][1]["marque"]), (["Continuer avec 5 sur 6"], "m2"))

    def test_un_contenu_inconnu_se_dit_et_ne_liste_rien(self):
        vu = self.jouer("inconnu")
        self.assertEqual((vu["entree"], vu["cases"], vu["pied"]), (["Livraison · contenu inconnu", "Livraison, contenu de la production inconnu"], 0, ["Continuer avec tout main"]))
        self.assertTrue(vu["alerte"].startswith("Contenu inconnu"))
        self.assertEqual((vu["envoi"][1]["choix"], vu["envoi"][1]["commit"]), ([], "a" * 40))

    def test_un_module_qui_bascule_le_dit_sur_le_bouton(self):
        vu = self.jouer("bascule")
        self.assertEqual((vu["titre"], vu["pied"]), ("Mettre en production ?", ["Donner mon accord et mettre en production"]))
        self.assertIn("Sera retiré de la production : Urgence. main ne le contient pas.", vu["alertes"])
        self.assertIn("C'est ton accord.", vu["suite"])

    def test_composants_divergents_et_preparation_depassee(self):
        vu = self.jouer("divers")
        self.assertTrue(vu["figees"])
        self.assertIn("ont divergé", vu["note"])
        self.assertIn("La branche principale a avancé depuis : elle est à refaire.", vu["prep"])

    def test_une_livraison_se_suit_composant_par_composant(self):
        vu = self.jouer("suivi")
        self.assertEqual((vu["chip"], vu["passees"], vu["injecte"]), (["Livraison · en partie livrée"], 1, False))
        partielle, retenue, retour = vu["ops"]
        for mot in ("En partie livrée", "#12 et des commits sans PR", "accord : propriétaire", "site 1.5.0 réussie", "api échouée, production intacte", "<b>port</b> occupé"):
            self.assertIn(mot, partielle)
        self.assertIn("Sa tâche reste ouverte : 1 commit pas sur main.", retenue)
        self.assertIn("accord non noté", retour)
        self.assertIn("1.4.2 tourne de nouveau", retour)
        self.assertEqual(vu["boutons"], ["Voir la tâche", "Voir la tâche"])

    def test_l_accord_se_donne_sur_la_page_apres_avoir_relu_les_controles(self):
        vu = self.jouer("accord")
        self.assertEqual(vu["entree"], ["Livraison · ton accord", "Livraison, attend ton accord"])
        self.assertEqual(vu["op"][1], ["Mettre en production"])
        self.assertEqual(vu["relu"], ["Mettre en production ?", ["testsconstaté par le projetRéussi", "taille+12 %Échoué", "Ton essaipas fait : #12Pas fait"], "1 contrôle en échec.", ["Donner mon accord et mettre en production"]])
        self.assertEqual((vu["envoi"][1], vu["apres"]), ({"id": "x-1", "maj": 900, "t": 1000, "accord": True}, ["En cours", []]))

    def test_deux_dires_qui_se_contredisent_ne_donnent_aucune_liste(self):
        vu = self.jouer("doute")
        self.assertEqual((vu["production"], vu["injecte"]), (["site · contenu inconnu"], False))
        self.assertIn("ne se lit pas", vu["alertes"][0])
        self.assertIn("site, le projet dit 1.4 aaaaaaa, le registre d'Atboard dit 1.5", vu["alertes"][1])

    def test_les_composants_a_atteindre_se_choisissent(self):
        vu = self.jouer("composants")  # seul « site » manque des éléments : l'autre les a déjà
        self.assertEqual((vu["sur"], vu["aucun"], vu["envoi"]), ([["site", True], ["api", False]], True, ["site"]))

    def test_une_suite_qui_ne_part_pas_se_retente(self):
        self.assertEqual(self.jouer("echec"), {"dit": "La tâche n'est pas partie : plein", "pied": ["Réessayer"]})

    def test_une_branche_de_livraison_dit_ou_elle_en_est_et_ce_qu_elle_porte(self):
        lignes, dites = self.jouer("branches")
        self.assertEqual([x.split(" · ")[0] for x in lignes], ["en production (site) : #11 et #13", "livraison préparée : #15 et 2 commits sans PR", "ancienne livraison : #9"])
        self.assertNotIn("hors de main", " ".join(lignes))
        self.assertEqual(dites, ["", "livraison", "livraison : #1, #2, #3, #4, 2 PR de plus et 1 commit sans PR"])

    def test_revenir_en_arriere_montre_ce_qui_revient_et_demande_l_accord(self):
        vu = self.jouer("retour")
        titre, blocs, dits, retires, pied, images = vu["vu"]
        self.assertEqual((vu["boutons"], titre, blocs), (["Revenir en arrière"], "Revenir en arrière ?", ["Revient", "À la place de", "Sera retiré de la production", "Ce qui va se passer"]))
        self.assertRegex(dits[0], r"^site 1\.4\.1 \(fffffff\), en production le ")
        self.assertEqual((dits[1], retires, pied, images), ("site 1.4.2 (bbbbbbb)", ["#13<img src=x>", "Réglage"], ["Donner mon accord et revenir à 1.4.1"], 0))
        for bout in ("Main ne change pas", "Les données déjà enregistrées ne reviennent pas en arrière", "C'est ton accord."):
            self.assertIn(bout, dits[2])
        # Ce qui tourne a changé entre-temps : rien n'est parti, l'état neuf se relit, et l'accord se redonne.
        self.assertEqual(vu["change"], ["Ce qui tourne a changé : relis ce qui revient", "Un contenu inconnu : rien de sûr", "Impossible à dire : ce qui tourne n'est pas sûr.", pied])
        self.assertEqual(vu["envois"], [{"composant": "site", "de": "b" * 40, "vers": "f" * 40, "t": 1000, "accord": True}, {"composant": "site", "de": None, "vers": "f" * 40, "t": 1100, "accord": True}])
        titre, carte, boutons = vu["apres"]
        self.assertEqual((titre, boutons), ("Livraison", ["Journal"]))
        for bout in ("Retour en cours", "site revient à 1.4.1", "accord : propriétaire"):
            self.assertIn(bout, carte)

    def test_un_retour_impossible_dit_pourquoi_et_n_offre_rien(self):
        vu = self.jouer("refus")
        self.assertEqual((vu["vu"][4], vu["dit"]), ([], "Pas possible pour site : aucune n'a été notée <b>avant</b>.Rien n'a changé en production."))
        self.assertEqual(vu["panne"], "Service en panneRéessayer")

    def test_le_journal_se_suit_puis_s_arrete(self):
        vu = self.jouer("direct")
        self.assertEqual(vu["entree"], ["Livraison · retour en cours", "Livraison, retour en cours"])
        self.assertEqual(vu["debut"], ["Journal de la livraison", "Retour en cours Se suit en direct", ["<img src=x> ligne"], 0])
        self.assertEqual(vu["fin"], ["Retour réussi", ["Copie", "… 5 ko retirés ici : ce journal était trop long …", "fin"]])  # resserré entre deux lectures, il se relit du début
        self.assertEqual(vu["demandes"], [f"journal?id=x-9&tour={t}&depuis={d}" for t, d in ((0, 0), (1, 10), (1, 20), (2, 9))])

    def test_une_livraison_en_route_avance_sans_toucher_au_choix(self):
        vu = self.jouer("recharge")
        self.assertIn("site retour en cours", vu["avant"])
        for bout in ("Retour annulé", "site n'est pas revenu : 1.4.2 tourne toujours", "Pas de réponse", "Identité : sha256:<b>"):
            self.assertIn(bout, vu["apres"])
        self.assertEqual((vu["reste"], vu["injecte"]), (["Connexion par clé de sécurité"], False))

    def test_l_entree_n_est_qu_au_proprietaire_et_qu_avec_des_livraisons(self):
        self.assertEqual(self.jouer("autre"), [False, False])


if __name__ == "__main__":
    unittest.main()
