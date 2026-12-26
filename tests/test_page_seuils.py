"""Les seuils de dépense dans la page : leur réglage, ce que disent la carte, la fiche et la saisie (tests/page_seuils.cjs, dans Node seul).

    python3 -m unittest tests.test_page_seuils"""

import unittest

from tests import NODE
from tests.test_page_modules import PAGE, node

ARRETE, CONTINUER = "Arrêté : seuil atteint", "Continuer, 100 $ de plus"
MONTANT, ACCORDE = "104 $ pour un arrêt à 100 $.", "Lui écrire accorde 100 $ de plus."


def voir(parcours):
    return node("page_seuils.cjs", PAGE, parcours)


@unittest.skipUnless(NODE, "node absent")
class Reglage(unittest.TestCase):
    def test_regler_revenir_eteindre(self):
        vu = voir("reglage")
        self.assertEqual(vu["champs"], [["Alerte", "50", "Par défaut", []], ["Arrêt", "", "Par défaut", ["Mettre 100 $"]]])
        self.assertIn("8,12 $ en médiane, 74 $ pour la plus chère, sur 24 tâches", vu["notes"][1])
        for mot in ("pas une facture", "un arrêt peut venir un peu après le seuil", "les seuils ne s'y appliquent pas"):
            self.assertIn(mot, vu["notes"][2])
        self.assertEqual(vu["propose"], ["100", 0])  # dans le champ seulement
        self.assertEqual(vu["sous"], ["Pas enregistré : « Arrêt » (20 $) ne peut pas être sous « Alerte » (50 $)", "20"])
        self.assertEqual(vu["mot"], ["« Arrêt » veut un nombre entier, ou rien pour l'éteindre", 1])
        self.assertEqual(vu["garde"], [["ajuster", {"valeurs": {"seuils.alerte": 60, "seuils.arret": 1200}}],
                                       [["Alerte", "60", "Réglé ici", ["Revenir à 50 $"]], ["Arrêt", "1200", "Réglé ici", ["Éteindre"]]], None, "Enregistré"])  # fmt: skip
        self.assertEqual(vu["rendu"], [["ajuster", {"valeurs": {"seuils.alerte": None}}], ["Alerte", "50", "Par défaut", []], "Alerte : 50 $"])
        self.assertEqual(vu["eteint"], [["ajuster", {"valeurs": {"seuils.alerte": 50, "seuils.arret": 0}}], ["Arrêt", "", "Par défaut", ["Mettre 100 $"]]])

    def test_un_reglage_par_oui_ou_non(self):
        """Les seuils n'en ont pas : le mécanisme est prêt pour ceux qui suivront."""
        self.assertEqual(voir("ouinon"), [["Oui", "Non"], "1", "Revenir à non", ["ajuster", {"valeurs": {"seuils.essai": False}}]])

    def test_sans_tache_recente_ni_reponse_du_service_le_volet_tient(self):
        neuf, muet = voir("neuf"), voir("muet")
        self.assertEqual((len(neuf["notes"]), len(neuf["champs"]), neuf["graphes"]), (2, 2, True))
        self.assertEqual((muet["notes"], muet["champs"], muet["graphes"]), ([], [], True))


@unittest.skipUnless(NODE, "node absent")
class Tache(unittest.TestCase):
    def test_l_alerte_se_voit_et_n_attend_rien(self):
        vu = voir("alerte")
        self.assertEqual((vu["chips"], vu["carte"], vu["attend"], vu["saisie"]), (["Alerte : 50 $ passés"], [], None, []))
        self.assertEqual(vu["fiche"], ["Seuils de dépenseSeuil d'alerte passé : 50 $.Ses sous-agents : 42 % du coût."])

    def test_arretee_elle_attend_et_continue_d_un_geste(self):
        vu = voir("arrete")
        self.assertEqual((vu["carte"], vu["boutons"][0], vu["attend"], vu["contour"]), ([ARRETE + MONTANT], [CONTINUER, False], "1 t'attend", True))
        self.assertNotIn("Poser sur main", [x[0] for x in vu["boutons"]])  # son tour n'est pas allé au bout
        self.assertIn(f"Seuil d'arrêt atteint : {MONTANT}", vu["fiche"][0])
        self.assertEqual(vu["saisie"], [f"{ARRETE}, {MONTANT} {ACCORDE}{CONTINUER}"])  # dit avant l'envoi
        self.assertEqual((vu["envoi"], vu["apres"]), (["continuer", {"tache": "export-csv"}], [[], None, "100 $ de plus accordés"]))

    def test_refusee_elle_reste_arretee(self):
        self.assertEqual(voir("refus")["apres"][:2], [[ARRETE + MONTANT], "Pas relancé : un brouillon occupe déjà la saisie"])

    def test_un_arret_qui_n_a_pas_pris_ne_se_dit_pas_arrete(self):
        rate, repart = voir("rate"), voir("repart")
        self.assertEqual(rate["carte"], [f"Seuil atteint{MONTANT} L'arrêt n'a pas pris, il se retente au prochain relevé : l'arrêt n'est pas <confirmé>."])
        self.assertEqual(repart["carte"], [f"Seuil atteint{MONTANT} L'agent s'est remis au travail : l'arrêt se retente au prochain relevé."])
        self.assertEqual((rate["attend"], repart["attend"]), ("1 t'attend", "1 t'attend"))

    def test_devant_une_demande_repondre_passe_avant(self):
        vu = voir("demande")
        self.assertEqual([x for x in vu["boutons"] if x[0]], [["Autoriser", False], [CONTINUER, True]])
        self.assertIn("Il attend ta réponse, et s'arrêtera ensuite.", vu["carte"][0])

    def test_un_message_pas_lu_se_dit_dans_la_saisie(self):
        self.assertIn("Ton dernier message n'avait pas été lu : renvoie-le.", voir("rendu")["saisie"][0])

    def test_au_repos_au_dela_du_seuil_la_saisie_dit_ce_qu_un_message_accorde(self):
        vu = voir("repos")
        self.assertEqual((vu["carte"], vu["attend"], vu["saisie"]), ([], None, [f"Seuil d'arrêt atteint : {MONTANT} {ACCORDE}"]))

    def test_corriger_ses_points_le_dit_avant_aussi(self):
        vu = voir("points")
        self.assertEqual(vu["pied"], [f"{ARRETE}, 4,74 $ pour un arrêt à 100 $. {ACCORDE}", "Tout corriger · 1"])
        self.assertEqual((vu["bouton"][0], "Corriger · 1" in vu["bouton"]), (CONTINUER, True))

    def test_sans_prix_ou_sans_seuil(self):
        sans, rien = voir("sansprix"), voir("rien")
        self.assertEqual((sans["chips"], sans["note"]), ([], ["Seuils de dépense : sans effet ici, ce modèle n'a pas de prix connu."]))
        self.assertEqual([rien[x] for x in ("chips", "carte", "fiche", "note", "saisie")], [[]] * 5)


if __name__ == "__main__":
    unittest.main()
