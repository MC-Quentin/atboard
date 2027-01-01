"""Les réglages que la page ajuste (socle/ajustes.py) : la page avant le fichier, le fichier avant le défaut, et ce qui est refusé.

    python3 -m unittest tests.test_ajustes"""

import json
import os
import tempfile
import unittest
from unittest import mock

from atboard.lab import accord
from atboard.pr import decider
from atboard.socle import ajustes, commun, declaration, reglages
from atboard.taches import lancement
from atboard.versions import donnees
from tests import test_page
from tests.aides import pr

ALERTE, ARRET = "seuils.alerte", "seuils.arret"
JAMAIS = ("chemin", "depot", "dossier", "commande", "programme", "acces", "jeton", "token", "adresse", "domaine", "url", "port", "socket", "fichier", "passe")


class AvecAjustes(unittest.TestCase):
    """Une installation à elle, dans un dossier provisoire. `ecrit` : ce que dit son fichier de réglages, {(section, clé): valeur}."""

    def setUp(self):
        super().setUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp, self.ecrit = tmp.name, {}
        for nom, valeur in (("AJUSTES", f"{self.tmp}/ajustes.json"), ("SEUILS", f"{self.tmp}/seuils.json"), ("REGISTRE", f"{self.tmp}/taches"),
                            ("est_ecrit", lambda section, cle, genre: type(self.ecrit.get((section, cle))) is genre)):  # fmt: skip
            self.poser(reglages, nom, valeur)

    def poser(self, objet, nom, valeur):
        patch = mock.patch.object(objet, nom, valeur)
        patch.start()
        self.addCleanup(patch.stop)

    def au_fichier(self, constante, cle, valeur):
        self.ecrit[tuple(cle.split("."))] = valeur
        self.poser(reglages, constante, valeur)

    def vu(self, cle):
        return next(x for x in ajustes.dire() if x["cle"] == cle)


class Mecanisme(AvecAjustes):
    def test_la_page_avant_le_fichier_avant_le_defaut(self):
        self.assertEqual((ajustes.valeur(ALERTE), self.vu(ALERTE)["source"], self.vu(ALERTE)["retour"]), (50, "defaut", None))
        self.au_fichier("SEUIL_ALERTE", ALERTE, 30)
        self.assertEqual((ajustes.valeur(ALERTE), self.vu(ALERTE)["source"], self.vu(ALERTE)["retour"]), (30, "fichier", None))
        ajustes.regler({ALERTE: 80})
        self.assertEqual((ajustes.valeur(ALERTE), self.vu(ALERTE)["source"], self.vu(ALERTE)["retour"]), (80, "page", {"valeur": 30, "source": "fichier"}))
        ajustes.regler({ALERTE: None})
        self.assertEqual((ajustes.valeur(ALERTE), self.vu(ALERTE)["source"], commun.lire_json(reglages.AJUSTES)), (30, "fichier", {}))

    def test_redire_la_valeur_en_cours_laisse_le_fichier_en_decider(self):
        ajustes.regler({ALERTE: 50, ARRET: 120})
        self.assertEqual(commun.lire_json(reglages.AJUSTES), {ARRET: 120})
        ajustes.regler({ARRET: 0})  # le défaut, tapé à la main : c'est y revenir
        self.assertEqual((commun.lire_json(reglages.AJUSTES), self.vu(ARRET)["source"]), ({}, "defaut"))

    def test_ce_qui_est_refuse_ne_change_rien(self):
        ajustes.regler({ARRET: 120})
        for voulus, dit in (({ALERTE: "50"}, "nombre entier"), ({ALERTE: 12.5}, "nombre entier"), ({ALERTE: True}, "nombre entier"), ({ALERTE: -1}, "va de 0 à 10000"), ({ALERTE: 10_001}, "0 : éteint"),
                            ({ALERTE: 200}, "« Arrêt » (120 $) ne peut pas être sous « Alerte » (200 $)"), ({ARRET: 40}, "ne peut pas être sous"), ({ALERTE: 60, ARRET: "x"}, "nombre entier"),
                            ({"outils.claude": "/bin/sh"}, "ne s'ajuste pas"), ({}, "ne s'ajuste pas"), (None, "ne s'ajuste pas"), ([ALERTE], "ne s'ajuste pas")):  # fmt: skip
            with self.assertRaises(ValueError) as refus:
                ajustes.regler(voulus)
            self.assertIn(dit, str(refus.exception), voulus)
        self.assertEqual(commun.lire_json(reglages.AJUSTES), {ARRET: 120})

    def test_eteindre_l_un_ne_gene_pas_l_autre(self):
        ajustes.regler({ALERTE: 0, ARRET: 5})
        self.assertEqual((ajustes.valeur(ALERTE), ajustes.valeur(ARRET)), (0, 5))

    def test_un_etat_abime_ou_d_une_autre_version_ne_compte_pas(self):
        for contenu in ('{"seuils.alerte": "beaucoup", "partie.ailleurs": 3}', '{"seuils.alerte": 99999999}', "[1]", "{"):
            with open(reglages.AJUSTES, "w", encoding="utf-8") as f:
                f.write(contenu)
            self.assertEqual((ajustes.valeur(ALERTE), self.vu(ALERTE)["source"]), (50, "defaut"), contenu)

    def test_le_fichier_est_ramene_a_ses_bornes(self):
        self.au_fichier("SEUIL_ALERTE", ALERTE, -4)
        self.assertEqual(ajustes.valeur(ALERTE), 0)

    def test_ce_qui_est_propose_suit_l_alerte(self):
        self.assertEqual(self.vu(ARRET)["propose"], 100)
        ajustes.regler({ALERTE: 90})
        self.assertEqual(self.vu(ARRET)["propose"], 180)
        ajustes.regler({ALERTE: 0})
        self.assertEqual(self.vu(ARRET)["propose"], 100)

    def test_un_oui_ou_non_se_regle_aussi(self):
        """Le mécanisme n'est pas propre aux seuils : une ligne dans la liste suffit."""
        with mock.patch.dict(ajustes.LISTE, {"pr.toujours": ajustes.Ajuste("TOUJOURS_PR", "Toujours une PR")}):
            ajustes.regler({"pr.toujours": True})
            self.assertEqual((ajustes.valeur("pr.toujours"), reglages.TOUJOURS_PR), (True, False))
            with self.assertRaisesRegex(ValueError, "oui ou non"):
                ajustes.regler({"pr.toujours": 1})

    def test_ceux_du_projet_changent_ce_que_fait_l_outil(self):
        """`[pr] validation` et `[lab]`, lus par `valeur` partout où ils comptent : la page qui les règle passe avant le fichier."""
        self.au_fichier("LAB", "lab.actif", True)
        brouillon = pr(isDraft=True, baseRefName="autre")
        dit = lambda: ("sans gh pr ready" in lancement.accueil("t"), " lab " in lancement.accueil("t"), "ne vise pas" in decider.pas_a_essayer(brouillon, []),  # noqa: E731
                       json.loads(declaration.module_js().split("INSTALLATION = ")[1].rstrip(";\n"))["validation"], accord.minutes())  # fmt: skip
        self.assertEqual(dit(), (True, True, True, True, 60))
        ajustes.regler({"pr.validation": False, "lab.actif": False, "lab.accord": 15})
        self.assertEqual(dit(), (False, False, False, False, 15))
        self.assertEqual([(x["source"], x["retour"]["source"]) for x in map(self.vu, ("pr.validation", "lab.actif"))], [("page", "defaut"), ("page", "fichier")])
        with self.assertRaisesRegex(ValueError, "va de 5 à 480"):
            ajustes.regler({"lab.accord": 0})

    def test_a_l_essai_ou_sans_etat_rien_ne_se_garde(self):
        for nom, valeur in (("ESSAI", True), ("AJUSTES", "")):
            with mock.patch.object(reglages, nom, valeur), self.assertRaises(ValueError):
                ajustes.regler({ALERTE: 5})
        self.assertFalse(os.path.exists(reglages.AJUSTES))

    def test_la_liste_ne_porte_que_des_nombres_et_des_oui_ou_non(self):
        for cle, x in ajustes.LISTE.items():
            self.assertIn(type(getattr(reglages, x.constante)), (int, bool), cle)
            self.assertFalse([mot for mot in JAMAIS if mot in cle], cle)


class Routes(AvecAjustes, test_page.AvecService):
    def test_au_proprietaire_seul(self):
        self.assertEqual([self.ask("GET", route, "autre-admis-0123456789")[0] for route in ("seuils", "ajustes")], [403, 403])
        for route in ("ajuster", "continuer"):
            self.assertEqual(self.post(route, {}, "autre-admis-0123456789"), 403, route)
            self.assertEqual(self.post(route, {}, origin="https://ailleurs.example.org"), 403, route)

    def test_regler_depuis_la_page(self):
        corps = lambda valeurs: json.dumps({"valeurs": valeurs})  # noqa: E731
        code, rendu = self.ask("POST", "ajuster", body=corps({ARRET: 70}), Origin=reglages.ORIGIN)
        self.assertEqual((code, [(x["cle"], x["valeur"], x["source"]) for x in rendu["ajustes"]]), (200, [("taches.menage", 2, "defaut"), (ALERTE, 50, "defaut"), (ARRET, 70, "page"), ("pr.validation", True, "defaut"), ("apercu.seul", True, "defaut"), ("apercu.agent_delai", 10, "defaut"), ("apercu.agent_par_jour", 10, "defaut"), ("charge.reserve", 1500, "defaut"), ("tests.delai", 30, "defaut"), ("minutes.alerte", 80, "defaut"), ("minutes.incluses", 2000, "defaut"), ("lab.actif", False, "defaut"), ("jumelage.actif", False, "defaut"), ("lab.accord", 60, "defaut")]))
        self.assertEqual((self.ask("GET", "ajustes")[1], self.ask("GET", "seuils")[1]["ajustes"]), (rendu, [x for x in rendu["ajustes"] if x["cle"] in (ALERTE, ARRET)]))
        code, rendu = self.ask("POST", "ajuster", body=corps({ARRET: 20}), Origin=reglages.ORIGIN)
        self.assertEqual((code, rendu), (400, {"erreur": "« Arrêt » (20 $) ne peut pas être sous « Alerte » (50 $)"}))
        self.assertEqual(self.post("ajuster", {}), 400)

    def test_le_seuil_d_une_tache_n_est_dit_qu_au_proprietaire(self):
        dites = json.dumps({"branches": [{"tache": {"nom": "t", "seuil": {"alerte": 50}}}]}).encode()
        with mock.patch.object(donnees, "data_payload", return_value=dites), mock.patch("atboard.versions.apercus.constater", return_value={}):
            self.assertIn("seuil", self.ask("GET", "donnees")[1]["branches"][0]["tache"])
            self.assertNotIn("seuil", self.ask("GET", "donnees", "autre-admis-0123456789")[1]["branches"][0]["tache"])


if __name__ == "__main__":
    unittest.main()
