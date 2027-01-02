"""La suite, en parts jouées en même temps par la CI (.github/workflows/tests.yml) : `python3 -m tests.parts 1` joue la première.

Chaque fichier de tests va dans une part et une seule, sans rien à déclarer : du plus long au plus court, à la part la moins chargée."""

import glob
import os
import sys
import unittest

PARTS = 3
# Les plus longs, en secondes, pour des parts de même durée ; un fichier absent d'ici compte pour `AUTRE`. Rien n'en dépend que l'équilibre :
# à remesurer quand une part traîne derrière les autres.
DUREES = {
    "page_modules": 32, "epreuves": 20, "ecoute": 16, "page": 13, "page_grille": 13, "livraison": 11, "lab_file": 11, "page_secours": 10, "voisins": 10,
    "parametres": 9, "livraisons_notees": 8, "retour": 14, "journal": 2, "page_memoire": 14, "lab_page": 8, "lab_programme": 8, "page_installation": 8, "attentes": 8, "charge": 25, "isolement": 7, "page_accueil": 7, "moteurs": 6, "maj_par_pr": 6,
    "page_arbre": 6, "installation": 5, "page_bandeau": 5, "sans_pr": 5, "page_vivante": 5, "acces": 5, "installer": 5,
    "contexte": 5, "page_livraison": 14, "livraison_tache": 4, "page_impact": 8, "impact": 4, "page_explorateur": 11, "explorateur": 11, "rust": 5, "notes": 3, "memoire_poser": 20, "memoire_regles": 4,
    "chantiers": 6, "discussions": 4, "page_chantiers": 9, "page_conseil": 5, "ensemble": 3,
    "tester": 15, "tester_bout": 22, "page_tester": 3, "sessions": 2, "profils": 2, "profils_page": 4, "profils_import": 6, "finies": 14, "bornes": 3, "passages": 5, "page_lieux": 5, "machines": 4, "jumelage": 8, "navigateur": 16, "page_machines": 4, "page_vues": 9, "traces": 9, "profils_compares": 8,
}  # fmt: skip
AUTRE = 1.5


def fichiers():
    """« tests.test_x » de chaque fichier que trouve `python3 -m unittest discover -s tests -t .`."""
    return sorted("tests." + os.path.basename(f)[:-3] for f in glob.glob(f"{os.path.dirname(os.path.abspath(__file__))}/test*.py"))


def duree(module):
    return DUREES.get(module.removeprefix("tests.test_"), AUTRE)


def parts():
    faites = [[] for _ in range(PARTS)]
    for module in sorted(fichiers(), key=lambda m: (-duree(m), m)):
        min(faites, key=lambda part: sum(map(duree, part))).append(module)
    return faites


if __name__ == "__main__":
    if sys.argv[1:] not in [[str(n)] for n in range(1, PARTS + 1)]:
        sys.exit(f"usage : python3 -m tests.parts <1 à {PARTS}>")
    unittest.main(module=None, argv=["python3 -m unittest", *parts()[int(sys.argv[1]) - 1]])
