"""Ce que touche une PR, dans la page : ses adresses par le vrai service, et la vue dans Node seul (tests/page_impact.cjs).

    python3 -m unittest tests.test_page_impact
"""

import time
import unittest
import urllib.parse
from unittest import mock

from atboard.impact import calcul, graphe, routes
from atboard.memoire import arbre
from atboard.socle import cache, modules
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
        for cible, nom, valeur in ((modules, "_routes", []), (modules, "_charges", True), (calcul, "_faits", cache.Recents(9)), (calcul, "_departs", cache.Recents(9)), (calcul, "_rates", cache.Recents(9)), (graphe, "_gardes", {})):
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
        for quoi in (f"resumes?tetes={self.tete}", f"detail?tete={self.tete}", f"fichier?tete={self.tete}&chemin=api/base.py", "rien"):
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
        code, vu = self.lire("fichier", tete=self.tete, chemin="api/base.py")
        self.assertEqual((code, [x["chemin"] for x in vu["utilise_par"]]), (200, ["api/routes.py"]))

    def test_pas_encore_pret_se_dit(self):
        with mock.patch.object(routes, "PATIENCE", 0), mock.patch.object(calcul, "_mesurer", lambda *_: time.sleep(.2)):
            self.assertEqual(self.lire("detail", tete=self.tete), (202, {"etat": "en_cours"}))

    def test_une_adresse_fabriquee_ne_lit_rien(self):
        for tete in ("", "HEAD", "tache/une", "--help", self.tete[:12], self.tete.upper(), self.tete + "\n", "b" * 40 + "^", "../" * 13 + "a"):
            with self.subTest(tete=tete):
                self.assertEqual([self.lire("detail", tete=tete)[0], self.lire("fichier", tete=tete, chemin="api/base.py")[0]], [404, 404])
        for chemin in ("../../../etc/passwd", "/etc/passwd", "api", "api/", "api/./base.py", "HEAD:api/base.py", "api/base.py\0", ""):
            with self.subTest(chemin=chemin):
                self.assertEqual(self.lire("fichier", tete=self.tete, chemin=chemin)[0], 404)
        self.assertEqual([self.lire(quoi)[0] for quoi in ("", "x", "detail/x", "detail", "fichier")], [404] * 5)
        self.assertEqual(self.lire("resumes"), (200, {"resumes": {}, "attend": []}))

    def test_git_muet_se_dit_sans_rien_reveler(self):
        def muet(*_):
            raise RuntimeError("fatal: /un/chemin/de/la/machine")

        with mock.patch.object(arbre, "tete", muet):
            self.assertEqual(self.lire("resumes", tetes=self.tete), (500, {"erreur": "le dépôt ne se lit pas pour l'instant"}))
        with mock.patch.object(arbre, "fichiers", muet):
            self.assertEqual([self.lire("detail", tete=self.tete), self.lire("fichier", tete=self.tete, chemin="api/base.py")], [(500, {"erreur": "le dépôt ne se lit pas pour l'instant"})] * 2)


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

    def test_un_fichier_et_le_retour(self):
        vu = self.voir("fichier")
        self.assertEqual(vu["blocs"], ["Utilisé par303<img src=x>.pyapi/a.pyseul/supposé trouvé par son nom seulementfile.shdit par le projet : lit <img src=x>Et 300 fichiers de plus.", "Utilise0Aucun autre fichier du dépôt"])
        self.assertEqual((vu["puces"], vu["dossier"], vu["images"]), (["Python", "test"], "ui/paquets/supposé importe ce paquet, sans qu'on sache quel fichier", 0))
        self.assertRegex(vu["github"], r"^https://github\.com/exemple/depot/blob/\w+/api/base\.py$")
        self.assertIn("Go ne se lit pas ici", vu["go"])
        self.assertNotIn("Utilise0", vu["go"])  # inconnu ne se dit pas « rien »
        self.assertEqual(vu["suite"], ["base.py", "<img src=x>.py", "base.py", "Ce que touche cette PR", "main.go", "Un clic sur l'en-tête trie la colonne"])
        self.assertTrue(vu["ouvert"])  # le retour rend le détail comme on l'a laissé


if __name__ == "__main__":
    unittest.main()
