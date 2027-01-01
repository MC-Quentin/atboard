"""Ce que touche une PR, dans la page : ses adresses par le vrai service, et la vue dans Node seul (tests/page_impact.cjs).

    python3 -m unittest tests.test_page_impact
"""

import json
import time
import unittest
import urllib.parse
from unittest import mock

from atboard.impact import calcul, graphe, routes
from atboard.memoire import arbre
from atboard.socle import cache, modules, reglages
from tests import NODE
from tests.test_impact import PROJET_INVENTE
from tests.test_notes import Depot
from tests.test_page import AvecService
from tests.test_page_modules import PAGE, node

AUTRE, MEMBRE, INCONNU = "autre-admis-0123456789", "membre-0123456789abc", "inconnu-0123456789"


class Adresses(AvecService):
    enregistrer, git, tache, NOTES = Depot.enregistrer, Depot.git, Depot.tache, PROJET_INVENTE

    def setUp(self):
        AvecService.setUp(self)
        for cible, nom, valeur in ((modules, "_routes", []), (modules, "_charges", True), (calcul, "_faits", cache.Recents(9)), (calcul, "_departs", cache.Recents(9)), (calcul, "_rates", cache.Recents(9)), (graphe, "_gardes", {}), (calcul, "prevenir", []), (reglages, "STATE", self.tmp.name)):
            patch = mock.patch.object(cible, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)
        Depot.setUp(self)
        routes.brancher()
        self.tache("une", {"api/base.py": "x = 2\n"})
        self.tete = self.git("rev-parse", "tache/une")

    def lire(self, quoi, token="proprietaire-0123456789", **demande):
        return self.ask("GET", f"impact/{quoi}{'?' + urllib.parse.urlencode(demande) if demande else ''}", token)

    def test_au_proprietaire_seul(self):
        for quoi in (f"resumes?tetes={self.tete}", f"detail?tete={self.tete}", "rien"):
            with self.subTest(quoi=quoi):
                self.assertEqual([self.lire(quoi, token)[0] for token in (AUTRE, MEMBRE, INCONNU)], [403, 403, 401])
        self.assertEqual((len(graphe._gardes), len(calcul._faits)), (0, 0))  # rien n'a été lu pour eux

    def test_lire(self):
        code, vu = self.lire("resumes", tetes=f"{self.tete},{'a' * 40},--help,{self.tete[:12]}")
        self.assertEqual((code, set(vu["resumes"]) | set(vu["attend"])), (200, {self.tete, "a" * 40}))
        code, vu = self.lire("detail", tete=self.tete)
        self.assertEqual((code, vu["resume"]), (200, {"directs": 1, "indirects": 1, "supposes": 0, "tests": 1}))
        fin = time.monotonic() + 20
        while (vu := self.lire("resumes", tetes=f"{self.tete},{'a' * 40}")[1])["attend"] and time.monotonic() < fin:
            time.sleep(.02)
        self.assertEqual(vu, {"resumes": {self.tete: {"directs": 1, "indirects": 1, "supposes": 0, "tests": 1}, "a" * 40: None}, "attend": []})

    def test_pas_encore_pret_se_dit(self):
        with mock.patch.object(routes, "PATIENCE", 0), mock.patch.object(calcul, "_mesurer", lambda *_: time.sleep(.2)):
            self.assertEqual(self.lire("detail", tete=self.tete), (202, {"etat": "en_cours"}))
            with calcul._signal:  # né dans la même seconde, le dépôt du test suivant a les mêmes commits : il attendrait ce faux calcul
                self.assertTrue(calcul._signal.wait_for(lambda: not calcul._file, 10))

    def test_un_controle_a_la_main_se_coche_pour_une_version(self):
        dits, prevenus = {"composants": {"API": "api"}, "controles": {"API": ["Essai  sur un vrai téléphone"], "Autre": ["Jamais touché"]}}, []
        with mock.patch.object(modules, "branches", lambda _: True), mock.patch.object(modules, "rassembler", lambda *_, **__: [dits]):
            routes.brancher(lambda: prevenus.append(1))
            code, vu = self.lire("detail", tete=self.tete, pr=7)
        self.assertEqual((code, [(x["nom"], x["composants"], x["fait"], x["avant"]) for x in vu["controles"]], len(prevenus)), (200, [("Essai sur un vrai téléphone", ["API"], None, False)], 1))
        demande = {"pr": 7, "tete": self.tete, "cle": vu["controles"][0]["cle"], "fait": True}
        poster = lambda dit, token="proprietaire-0123456789": self.ask("POST", "impact/cocher", token, json.dumps(dit), Origin=reglages.ORIGIN)  # noqa: E731
        self.assertEqual([poster(demande, token)[0] for token in (AUTRE, MEMBRE, INCONNU)], [403, 403, 401])
        for faux in ({"pr": "7"}, {"pr": 0}, {"tete": "a" * 40}, {"tete": [self.tete]}, {"cle": "main-autre"}, {"fait": 1}):
            self.assertEqual(poster({**demande, **faux})[0], 400, faux)
        self.assertIsNone(self.lire("detail", tete=self.tete, pr=7)[1]["controles"][0]["fait"])
        self.assertAlmostEqual(poster(demande)[1]["controles"][0]["fait"], time.time(), delta=5)
        self.assertTrue(self.lire("detail", tete=self.tete, pr=7)[1]["controles"][0]["fait"])
        self.assertIsNone(self.lire("detail", tete=self.tete, pr=8)[1]["controles"][0]["fait"])  # une autre PR
        self.assertIsNone(poster({**demande, "fait": False})[1]["controles"][0]["fait"])
        self.assertEqual(len(prevenus), 3)

    def test_une_adresse_fabriquee_ne_lit_rien(self):
        for tete in ("", "HEAD", "tache/une", "--help", self.tete[:12], self.tete.upper(), self.tete + "\n", "b" * 40 + "^", "../" * 13 + "a"):
            with self.subTest(tete=tete):
                self.assertEqual(self.lire("detail", tete=tete)[0], 404)
        self.assertEqual([self.lire(quoi)[0] for quoi in ("", "x", "detail/x", "detail")], [404] * 4)
        self.assertEqual(self.lire("resumes"), (200, {"resumes": {}, "attend": []}))

    def test_git_muet_se_dit_sans_rien_reveler(self):
        def muet(*_):
            raise RuntimeError("fatal: /un/chemin/de/la/machine")

        with mock.patch.object(arbre, "tete", muet):
            self.assertEqual(self.lire("resumes", tetes=self.tete), (500, {"erreur": "le dépôt ne se lit pas pour l'instant"}))
        with mock.patch.object(arbre, "fichiers", muet):
            self.assertEqual(self.lire("detail", tete=self.tete), (500, {"erreur": "le dépôt ne se lit pas pour l'instant"}))


@unittest.skipUnless(NODE, "node absent")
class Vue(unittest.TestCase):
    maxDiff = None
    LIGNE = "Touche 4 composants, dont 2 par dépendance (1 supposé)"

    def voir(self, parcours):
        return node("page_impact.cjs", PAGE, parcours)

    def test_la_ligne_arrive_sur_place(self):
        self.assertEqual(self.voir("attente"), {"avant": ["Ce qu'elle touche lecture…"], "apres": [self.LIGNE], "demandes": ["resumes", "resumes"]})

    def test_un_autre_compte_ne_demande_rien(self):
        self.assertEqual(self.voir("lecteur"), {"lignes": [], "demandes": []})

    def test_un_refus_se_lit(self):
        self.assertEqual(self.voir("panne"), {"ligne": "Ce qu'elle touche pas lu", "dit": "le dépôt ne se lit pas pour l'instantRéessayer"})

    def test_depuis_les_deux_fenetres_et_retour(self):
        for parcours, titre in (("fusionner", "Fusionner #43 dans main"), ("valider", "Valider #43")):
            with self.subTest(parcours=parcours):
                vu = self.voir(parcours)
                verifie, carte = vu.pop("verifie"), vu.pop("carte")
                self.assertEqual(vu, {"fenetre": titre, "ligne": self.LIGNE, "detail": "Ce que touche cette PR", "retour": titre, "demandes": ["resumes", "detail"], "garde": True})
                self.assertIn("Relecturepersonne ne l'a reluePas fait", verifie)  # la liste de contrôles est au-dessus de la ligne, et y reste au retour
                self.assertEqual(carte, ["reserves", "touche", "actions"])

    def test_le_detail(self):
        vu = self.voir("detail")
        self.assertEqual((vu["titre"], vu["dit"], vu["images"]), ("Ce que touche cette PR", self.LIGNE, 0))
        self.assertEqual(vu["composants"], ["api3 fichiers · 3 tests y passent", "Racine du dépôt<img src=x> · 1 fichier", "tachespar api · 3 fichiers", "<img src=x> supposépar api · 1 fichier", "3 fichiers de testsles plus proches du changement d'abord"])
        self.assertEqual(vu["fichiers"], [["base.pyapi/", False], ["<img src=x>.pyapi/ajouté", False], ["vieux.pyapi/retiré", True]])
        self.assertEqual(vu["chemin"], ["base.pyapi/changé par cette PR", "… 4 fichiers entre les deux …", "nuit.pytaches/utilise le précédent"])
        self.assertEqual(vu["doute"][1], "a.pyseul/trouvé par son nom seulement : <img src=x>")
        self.assertEqual(vu["encore"], "Retiré, mais encore importéapi/vieux.py, par api/<img src=x>.py et 2 de plus")
        self.assertEqual(vu["sans"], "Aucun test relié par un import : Racine du dépôt.")
        for bout in ("Pas lu dans cette PR : Go (1).", "Pas lu dans le dépôt : Rust (2).", "nom calculé, impossible à suivre, dans api/charge.py", "2 commits de retard", "« Supposé »"):
            self.assertIn(bout, vu["savoir"])

    def test_les_controles_a_la_main_se_cochent_pour_cette_version(self):
        vu = self.voir("main")
        self.assertEqual((vu["ligne"], vu["images"]), (self.LIGNE + " · 2 contrôles à la main", 0))
        self.assertEqual(vu["avant"], [["Essai <img src=x>api, taches · fait sur une version d'avant, à refaire", "Temps de chargementapi · pas fait"], [False, False]])
        self.assertRegex(vu["faite"][0][0], r"api, taches · fait le \d+ .* à \d\d:\d\d$")
        self.assertEqual((vu["faite"][1], vu["refusee"]), ([True, False], [[True, False], "relis la PR"]))  # refusée, la case se décoche
        self.assertEqual(vu["coches"], [{"pr": vu["numero"], "tete": True, "cle": f"main-{i}", "fait": True} for i in (1, 2)])

    def test_un_fichier_s_ouvre_dans_l_explorateur_et_le_retour(self):
        vu = self.voir("fichier")
        self.assertEqual((vu["suite"], vu["premiere"]), (["<img src=x>.py", "Ce que touche cette PR"], True))  # ouverte depuis la carte : rien avant elle
        self.assertEqual((vu["demande"], vu["images"], vu["ouvert"]), ([vu["tete"], "api/<img src=x>.py"], 0, True))  # à la version de la PR ; le retour rend le détail comme on l'a laissé


if __name__ == "__main__":
    unittest.main()
