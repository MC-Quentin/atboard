"""« Où part le temps » dans la page : ses calculs, qui sont ceux du service, le graphe d'un gros profil, et la fenêtre (tests/page_profil.cjs).

    python3 -m unittest tests.test_page_profil
"""

import json
import os
import subprocess
import unittest

from atboard.lab import classer, profils, recevoir_profil
from tests import NODE, OUTIL, lire
from tests.test_lab import AvecLab
from tests.test_page_modules import PAGE, node

CAS = json.loads(lire("tests/profils.json"))["classement"]
PIEGE = "<img src=x>"
APPAREIL = {"appareil": "0123456789abcdef", "systeme": "iphone", "navigateur": "safari", "version": 26, "largeur": 390, "hauteur": 844, "densite": 3, "coeurs": 6, "page": "/"}


@unittest.skipUnless(NODE, "node absent")
class Calculs(unittest.TestCase):
    def test_la_page_et_le_service_classent_pareil(self):
        vu = node("page_profil.cjs", PAGE, "connus")
        for par in ("nom", "famille", "module", "bibliotheque", "reste"):
            self.assertEqual(vu[par], CAS[par], par)
        self.assertAlmostEqual(vu["somme"], 1)
        self.assertEqual((vu["triés"], vu["cherché"]), (["image", "trier"], ["physique"]))
        self.assertEqual(vu["lus"], ["12,4 ms", "0,4 µs", "850 µs", "12 s", "3,2 Mo", "absent", "< 0,1 %"])

    def test_un_bloc_est_large_comme_ce_qu_il_prend(self):
        vu = node("page_profil.cjs", PAGE, "connus")
        self.assertEqual(vu["plein"], [[1, 0, 0, 0.58], [7, 0, 0.58, 0.3], [-2, 0, 0.88, 0.12], [2, 1, 0, 0.48], [5, 1, 0.48, 0.05], [4, 2, 0, 0.15], [3, 2, 0.15, 0.14], [6, 3, 0.15, 0.04]])
        for vue in ("plein", "nomme"):
            rangs = {}
            for _, rang, x, large in vu[vue]:
                self.assertGreaterEqual(x + 1e-6, rangs.get(rang, 0))  # aucun recouvrement
                rangs[rang] = x + large
            self.assertTrue(all(x <= 1.001 for x in rangs.values()))
        self.assertAlmostEqual(sum(large for _, rang, _, large in vu["plein"] if rang == 0), 1, places=3)  # le repos et le non attribué compris
        self.assertEqual([x for x in vu["nomme"] if x[1] == 0], [[1, 0, 0, 1]])
        self.assertEqual(vu["dedans"][0], [2, 0, 0.8276])  # agrandi, tout se rapporte à lui

    def test_un_bloc_etroit_ne_montre_aucune_lettre(self):
        # Sur 328 points : 197, 66, 33, 20 et 13. Son nom reste dit à qui ne voit pas l'écran.
        self.assertEqual(node("page_profil.cjs", PAGE, "etroit"), [["image", "image", False], ["physique", "physique", False], ["contacts", "", True], ["ombres", "", True], ["peau", "", True]])

    def test_un_gros_profil_ne_dessine_pas_plus_de_blocs(self):
        for x in node("page_profil.cjs", PAGE, "gros"):
            self.assertLessEqual(max(x["blocs"], x["large"]), 1300, x)
            self.assertLess(x["classement"] + x["graphe"], 3000, x)


class Fenetre(AvecLab):
    def profil(self, contacts, quand):
        noms = [["(petits postes)", "", "", 0], ["image", "boucle", "", 0], [f"physique {PIEGE}", "moteur", "src/moteur.js", 12], ["contacts", "moteur", "", 0]]
        passages = [{"duree": 10_000_000, "images": 600, "cout": 0.2, "perdues": 0, "chevauches": 0, "muets": 0, "absents": {}, "noms": noms,
                     "pistes": [{"id": "fil", "arbre": [0, 1, 1_000_000, 600, 1, 2, 2_000_000, 600, 2, 3, contacts + k, 1200]}, {"id": "memoire-app", "arbre": [0, 1, 4_000_000, 0]}]} for k in range(2)]  # fmt: skip
        dit = recevoir_profil.refaire({"conditions": APPAREIL, "passages": passages}, {"passages": 2})
        return profils.ranger(profils.construire("app", "usage", {"chauffe": 0, "duree": 10, "passages": 2}, genre="page", quand=quand, note=PIEGE, **dit))

    @unittest.skipUnless(NODE, "node absent")
    def test_du_classement_au_graphe_et_a_la_comparaison(self):
        avant, apres = self.profil(3_000_000, 1_767_603_600), self.profil(4_000_000, 1_767_603_700)
        entree = json.dumps({"profils": [avant, apres], "comparaison": classer.comparaison(avant, apres, noeuds=True)})
        fait = subprocess.run([NODE, os.path.join(OUTIL, "tests", "page_profil.cjs"), PAGE, "fenetre"], input=entree, capture_output=True, text=True, timeout=60)
        self.assertEqual(fait.returncode, 0, fait.stderr or fait.stdout)
        vu = json.loads(fait.stdout)
        self.assertEqual(vu["images"], 0)
        self.assertEqual(vu["attend"], "Où part le temps : L'app, pendant que je m'en sers")
        self.assertEqual(vu["postes"][0], "1contactsmoteur40 % propre 4 s · total 4 s · 1 200 × · 6,7 ms par image")
        self.assertIn(PIEGE, vu["postes"][1])  # ce que dit une page reste du texte
        self.assertEqual(vu["sansNom"], ["Non attribué : du temps écoulé que rien ne nomme30 %3 s"])
        # À l'ouverture : la ressource, le fil, le choix de la vue, puis le classement seul. Le reste est replié.
        self.assertTrue(vu["ordre"])
        self.assertEqual((vu["ouverte"], vu["avant"], vu["plus"]), (["#lab-trier", "#lab-classement", "#lab-cherche"], 0, ["Comparer, chercher", False]))
        self.assertEqual(vu["graphe"], ["#lab-flammes"])
        self.assertEqual(vu["flammes"], [["image", "f2"], ["(non attribué)", "rien"], [f"physique {PIEGE}", "f1"], ["contacts", "f1"]])  # la couleur suit la famille
        self.assertEqual((vu["agrandi"], vu["tetes"]), ([[f"physique {PIEGE}", "f1"], ["contacts", "f1"]], ["Tout", "image"]))
        self.assertEqual(vu["detail"], "imageboucleTemps total7 s 70 % Temps propre1 s 10 %Appels600")
        self.assertTrue(vu["revenu"])
        self.assertEqual((vu["depuisLeClassement"], vu["retrouve"]), (["contacts", ["#lab-flammes"]], 240))
        self.assertIn("contacts", vu["replie"])  # replié, il dit ce qui est cherché
        self.assertEqual((vu["parTotal"][0], vu["cherche"], set(vu["familles"])), ("image", ["contacts"], {"moteur", "boucle"}))
        self.assertIn("absentaucun navigateur", vu["ressources"]["carte_graphique"])
        self.assertIn("Déclaré par l'app, pas mesuré ici", vu["ressources"]["memoire"])
        self.assertIn("contactsa grossi30 % → 40 %", vu["ecarts"])
        self.assertEqual({nom: cls for nom, cls in vu["couleurs"]}["contacts"], "grossi")
        self.assertIn("À garder en tête", vu["reserves"])
        self.assertTrue(vu["compare"].startswith("Comparé avec "), vu["compare"])
        self.assertFalse(vu["efface"])  # une première fois, il demande
        self.assertEqual([x[0] for x in vu["envois"]][0::3], ["lab/profiler", "joindre/~lab-profil"])


if __name__ == "__main__":
    unittest.main()
