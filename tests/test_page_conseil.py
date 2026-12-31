"""Dans la page : quel compte prendre, le quota d'une tâche qui arrive au bout, à qui confier une relecture (tests/page_conseil.cjs).

    python3 -m unittest tests.test_page_conseil"""

import unittest

from atboard.socle import reglages
from tests import NODE
from tests.test_page_modules import PAGE, node


def voir(parcours):
    return node("page_conseil.cjs", PAGE, parcours)


@unittest.skipUnless(NODE, "node absent")
class Conseil(unittest.TestCase):
    def test_au_lancement_la_phrase_suit_le_depart_le_modele_et_le_compte(self):
        vu, second, codex = voir("neuve"), reglages.NOMS_COMPTES["second"], reglages.NOMS_COMPTES["codex"]
        self.assertEqual((vu["depart"], vu["gras"]), ([f"Il reste <plus> à second.Prendre {second}"], False))
        self.assertEqual((vu["reponse"], vu["commit"]), ([f"Moins cher ailleurs.Prendre {codex}"], []))
        self.assertEqual((vu["pr"], vu["fable"]), ([], [f"Fable est au bout.Prendre {second}"]))
        self.assertEqual((vu["choisi"], vu["apres"], vu["envois"]), ("second", [], []))  # choisi, pas parti

    def test_quota_bientot_epuise_la_passation_est_prete_et_rien_ne_part(self):
        vu, second = voir("tache"), reglages.NOMS_COMPTES["second"]
        self.assertEqual(vu["puces"], [])  # au repos, rien ne s'arrêtera
        self.assertRegex(vu["saisie"][0], rf"^Quota bientôt épuisé : .+ a utilisé 92 % de ses 5 heures, remise à zéro .+ à \d\d:\d\d\. Second a de la place\.Passer la main à {second}$")
        self.assertEqual((vu["compte"], vu["message"]), ("second", "Reprends là où l'agent d'avant s'est arrêté, et finis ce qui était en cours."))
        self.assertEqual((vu["cout"], vu["apres"]), (f"Nouvelle conversation avec {second} Voir ce qu'il saura", []))
        self.assertEqual((vu["garde"], vu["envois"]), ("Garde mon texte", []))

    def test_au_travail_la_carte_le_dit_et_l_arret_vient_d_abord(self):
        vu = voir("travaille")
        self.assertEqual(vu["puces"], ["Quota : 92 %"])
        self.assertIn("L'agent travaille encore : arrête-le d'abord, ou attends qu'il ait fini.", vu["saisie"][0])

    def test_sans_autre_compte_et_pour_un_autre_que_le_proprietaire(self):
        seul, autre = voir("seul"), voir("autre")
        self.assertRegex(seul["saisie"][0], r"^Quota épuisé : .+ Aucun autre compte n'a de place connue\.$")
        self.assertEqual((autre["puces"], autre["saisie"]), ([], []))


@unittest.skipUnless(NODE, "node absent")
class Relecture(unittest.TestCase):
    def test_un_autre_fournisseur_est_conseille_et_les_corrections_se_verifient_seules(self):
        vu, nom = voir("relecture"), reglages.NOMS_COMPTES["principal"]
        self.assertEqual((vu["conseille"], vu["notes"][0]), (["principal"], "Codex a écrit <ce> code."))
        self.assertTrue(any(x.startswith(nom) and x.endswith("conseillé") for x in vu["relecteurs"]), vu["relecteurs"])
        self.assertEqual(vu["verifier"], ["Vérifier la correction"])
        self.assertTrue(vu["notes"][1].startswith(f"Avec {nom}. Seuls les points corrigés seront relus"), vu["notes"])
        self.assertEqual(vu["envois"], [["relire", {"pr": 43, "relecteur": "principal", "corriges": True}]])
        self.assertTrue(any(x.startswith(nom) and x.endswith("demandée") for x in vu["apres"]), vu["apres"])

    def test_deja_relue_par_lui_ou_en_cours(self):
        relue, encours = voir("dejalue"), voir("encours")
        self.assertEqual(relue["conseille"], [])
        self.assertIn(f"corrections vérifiées par {reglages.NOMS_COMPTES['principal']}", relue["kicker"])
        self.assertEqual((encours["conseille"], encours["verifier"]), ([], []))
        self.assertTrue(any("vérifie · " in x for x in encours["relecteurs"]), encours["relecteurs"])

    def test_un_refus_se_dit(self):
        self.assertEqual(voir("refus")["erreur"], "Vérification pas demandée : aucun point corrigé")


if __name__ == "__main__":
    unittest.main()
