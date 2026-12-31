"""L'explorateur, dans la page : la vraie page dans Node seul, devant un service inventé (tests/page_explorateur.cjs).

    python3 -m unittest tests.test_page_explorateur
"""

import functools
import unittest

from tests import NODE
from tests.test_page_modules import PAGE, node

PIEGE = "<img src=x>"
A, B = "tache/export-csv", "tache/tri-colonnes"


@unittest.skipUnless(NODE, "node absent")
class Vue(unittest.TestCase):
    maxDiff = None

    @staticmethod
    @functools.cache
    def voir(parcours):  # un parcours sert à plusieurs tests : il ne se joue qu'une fois
        return node("page_explorateur.cjs", PAGE, parcours)

    def test_au_proprietaire_seul(self):
        self.assertEqual(self.voir("lecteur"), {"bouton": False, "demandes": []})

    def test_un_refus_se_lit_et_se_redemande(self):
        dit = "le dépôt ne se lit pas pour l'instantRéessayer"
        self.assertEqual(self.voir("panne"), {"avant": dit, "apres": dit, "demandes": 2})

    def test_les_dossiers_la_recherche_et_une_branche(self):
        vu = self.voir("dossiers")
        self.assertEqual((vu["titre"], vu["volets"], vu["choix"][0], len(vu["choix"]), vu["sansRetour"]), ("Explorateur", ["Fichiers", "Composants"], "main", 3, True))
        self.assertEqual(vu["rangs"], ["api9000", f"{PIEGE}1", "LISEZMOI.md", "lienlien"])
        self.assertEqual((vu["api"], vu["fil"], vu["plus"]), (["base.py", f"{PIEGE}.py"], "Racine/api", "Et 120 de plus : cherche par le nom."))
        self.assertEqual((vu["pendant"], vu["trouves"], vu["autres"]), ("Recherche", ["long.jsweb/", f"{PIEGE}.pyapi/"], "88 autres : précise ta recherche."))
        self.assertEqual((vu["fichier"], vu["retrouve"]), ("long.js", ["long", 2]))  # « Retour » rend la recherche
        self.assertEqual((vu["choisi"], vu["changes"], vu["images"], vu["envois"]), (B, ["base.pyapi/changé", "vieux.pyretiré"], 0, []))
        self.assertEqual(vu["retire"], [["Texte", "Changé", "Commits"], "x = 1"])
        self.assertEqual(vu["demandes"][:3], [["dossier", "branche principale", ""], ["dossier", "a", "api"], ["recherche", "a", "long"]])  # tout l'écran parle du même commit
        self.assertIn(["dossier", f"branche {B}", ""], vu["demandes"])

    def test_un_fichier_et_ce_qu_il_y_a_autour(self):
        vu = self.voir("fichier")
        self.assertEqual((vu["titre"], vu["volets"], vu["numeros"], vu["images"]), ("base.py", ["Texte", "Liens", "Commits"], "1\n2\n3", 0))
        self.assertEqual(vu["texte"], f'# une remarque "{PIEGE}\ndef f(x):\n    return \'a\' + 12  # U+202Efin')  # du texte, et rien de caché
        self.assertEqual([c for c, _ in vu["couleurs"]], ["r", "m", "m", "t", "n", "r"])
        self.assertRegex(vu["github"], r"^https://github\.com/exemple/depot/blob/A/api/base\.py$")
        self.assertEqual(vu["pied"], ["Retour", "Créer une tâche", "Ajouter à la conversation"])
        self.assertEqual(vu["liens"], [f"Utilisé par3{PIEGE}.pyapi/a.pyseul/supposé trouvé par son nom seulementfile.godit par le projet : lit {PIEGE}", "Utilise1ui/paquets/supposé importe ce paquet, sans qu'on sache quel fichier", f"Notes qui le citent1Le plan {PIEGE}docs/plan.md"])
        self.assertEqual((vu["noeuds"], vu["traits"]), ([[f"{PIEGE}.pyapi", "a.pyseul", "file.go"], ["base.py"], ["uipaquets"]], ["", "doute", "", "doute"]))
        self.assertEqual((vu["puces"], vu["note"], vu["retour"]), (["api", "Python"], "Le plan", ["base.py", "Liens"]))
        self.assertIn(PIEGE, vu["histoire"])

    def test_un_long_fichier_et_beaucoup_de_voisins(self):
        vu = self.voir("fichier")
        self.assertEqual(vu["long"], [1500, "Une ligne très longue est coupée.", "Voir la suite (100 lignes)", 1600, False])
        etages, notes = vu["groupes"]
        self.assertEqual(etages, [["p05 fichiers", "p15 fichiers", "p25 fichiers"], ["p35 fichiers", "p45 fichiers", "p55 fichiers"], ["long.js"]])  # par composant, jamais cinq cents nœuds
        self.assertIn("Non dessinés : 2 de plus au-dessus. La liste les donne.", notes)
        self.assertIn("Et 460 fichiers de plus.", notes)

    def test_ce_qui_ne_s_ouvre_pas_se_dit(self):
        vu = self.voir("fichier")
        self.assertEqual(vu["fermes"], [
            ["Fichier binaire (20 ko) : il ne s'ouvre pas ici", ["Texte", "Liens", "Commits"]], ["Très gros fichier (5,0 Mo) : il ne s'ouvre pas ici", ["Texte", "Liens", "Commits"]],
            ["Un lien ou un sous-module : il ne s'ouvre pas ici", ["Texte"]], ["Ce n'est pas dans cette version", []],
        ])  # fmt: skip
        self.assertEqual(vu["prose"], [True, True])
        self.assertIn("Go ne se lit pas ici", vu["muet"])
        self.assertNotIn("Utilise0", vu["muet"])  # inconnu ne se dit pas « rien »

    def test_un_secret_attend_ton_accord_a_chaque_fois(self):
        vu = self.voir("secret")
        self.assertEqual(vu["avant"], "Ce fichier a l'air de porter un secretUn mot de passe ou une clé, ligne 3. Rien ne s'affiche sans ton accord : regarde qui voit ton écran.Afficher quand même")
        self.assertEqual((vu["cache"], vu["montre"], vu["encore"]), (True, "MOT=devine", True))

    def test_vers_un_agent_rien_ne_part_seul(self):
        vu = self.voir("agent")
        self.assertEqual((vu["titre"], A in vu["choix"], B in vu["choix"]), ("À quelle conversation ?", True, True))
        self.assertEqual(vu["saisie"], "déjà écrit\n\nÀ propos de `api/base.py` : ")
        self.assertEqual((vu["change"], vu["diff"]), ([["Texte", "Changé", "Liens", "Commits"], "Texte"], [["span", "def f(x):"], ["del", PIEGE], ["ins", "bU+200B"], ["hr", ""]]))
        self.assertEqual(vu["directe"], "À propos de `api/base.py` : ")
        self.assertEqual(vu["neuve"], ["À propos de `api/base.py` : ", True])
        self.assertEqual(vu["envois"], [])

    def test_les_composants_et_leurs_liens(self):
        vu = self.voir("composants")
        self.assertEqual(vu["etages"], [["site4 fichiers"], ["api9 fichiers"], ["commun2 fichiers"]])
        self.assertEqual(vu["traits"], ["", "", "boucle", "doute"])
        self.assertEqual(vu["liste"][0], "api29 fichiers · Python · en utilise 1 · utilisé par 2")
        self.assertTrue(any(n.startswith("En haut, ce qui utilise") and "pointillé" in n and "orange" in n for n in vu["notes"]))
        self.assertIn("Pas lu : Go (3). Un lien qui y passe ne se voit pas ici.", vu["notes"])
        self.assertEqual((vu["titre"], vu["puces"]), ("api", ["mon-api", "Python", "9 fichiers", "2 dans cette branche"]))
        self.assertEqual(vu["voisins"], [["site7 liens", "commun1 lien"], ["api"], ["commun3 liens · 1 supposé"]])
        self.assertEqual(vu["entre"], ["site utilise", "api", f"Par ces fichiers90a.pysite/utilise api/base.pyb.pysite/supposé utilise api/, dit en dépendre, sans import lu : {PIEGE}Et 88 autres."])
        self.assertEqual((vu["dossier"], vu["images"]), ("Racine/api", 0))

    def test_jamais_tout_le_projet_d_un_coup(self):
        vu = self.voir("grand")
        self.assertLessEqual((vu["noeuds"], vu["large"]), (12, 3))
        self.assertLessEqual(vu["traits"], 24)
        self.assertTrue(vu["notes"][0].startswith("Seulement les 12 composants les plus reliés, sur 150"))
        self.assertIn("Et 50 autres, moins reliés.", vu["notes"])
        self.assertEqual(vu["combien"], 150)

    def test_pas_encore_pret_se_redemande(self):
        self.assertEqual(self.voir("attente"), {"demandes": ["dossier", "composants", "composants"], "etages": 3})

    def test_les_couleurs_ne_changent_pas_une_lettre(self):
        self.assertEqual(self.voir("couleurs"), {"memes": True, "vite": True, "rust": ["fn"]})


if __name__ == "__main__":
    unittest.main()
