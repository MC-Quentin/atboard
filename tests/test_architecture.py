"""La carte du code tient : des fichiers qu'on lit en entier, des dépendances à sens unique (le tableau `DEPEND`, plus bas,
fait foi), et des commandes qui mènent toutes à une fonction et à leur aide."""

import ast
import glob
import os
import re
import unittest

from atboard import commandes
from tests import OUTIL, lire

LIGNES = 600  # au-delà, un fichier porte deux sujets ; repère : 400
# Chaque sujet (un dossier de atboard/) et ceux dont il a le droit de dépendre. Le socle : tout le monde, et lui de personne.
# Un sujet qu'un projet ajoute pour lui (servir un aperçu, prendre des captures) n'est pas ici : c'est un de ses modules
# (socle/modules.py), que l'outil charge sans le connaître.
DEPEND = {
    "socle": set(),
    "jetons": set(),
    "moteurs": set(),
    "conversations": {"moteurs"},
    "contexte": {"conversations", "pr", "relecture"},
    "chantiers": {"contexte"},
    "apercu": {"pr"},
    "captures": set(),
    "discord": {"jetons", "moteurs"},
    "relecture": {"discord", "moteurs"},
    "seuils": {"conversations", "discord", "jetons", "moteurs"},
    "pr": {"captures", "conversations", "discord", "relecture", "seuils"},
    "taches": {"apercu", "captures", "chantiers", "contexte", "conversations", "discord", "memoire", "moteurs", "pr", "seuils"},
    "livraison": {"contexte", "discord", "pr", "taches"},
    "machine": {"apercu", "jetons"},
    "lab": {"apercu", "machine"},
    "memoire": {"contexte", "pr"},
    "impact": {"memoire"},
    "outil": {"taches"},
    "versions": {"apercu", "captures", "chantiers", "contexte", "conversations", "impact", "jetons", "lab", "livraison", "memoire", "moteurs", "outil", "pr", "relecture", "seuils", "taches"},
}
# Ce qui se lit : le code de l'outil, la page, l'installation, les lanceurs et les tests.
SOURCES = ("atboard/**/*.py", "atboard/**/*.js", "page/**/*.js", "page/**/*.css", "page/*.html", "installation/**/*.py", "installation/*.conf", "installation/*.toml", "bin/*", "*.sh", "tests/*.py", "tests/*.cjs")


def modules():
    for chemin in sorted(glob.glob(f"{OUTIL}/atboard/**/*.py", recursive=True)):
        yield os.path.relpath(chemin, OUTIL), chemin


def importes(chemin):
    """Les modules de l'outil qu'un fichier importe : « pr.github »."""
    for n in ast.walk(ast.parse(lire(chemin))):
        if isinstance(n, ast.ImportFrom) and (n.module or "").split(".")[0] == "atboard":
            for a in n.names:
                yield ".".join([*n.module.split("."), a.name][1:])
        elif isinstance(n, ast.Import):
            for a in n.names:
                if a.name.split(".")[0] == "atboard":
                    yield a.name.partition(".")[2]


class Taille(unittest.TestCase):
    def test_un_fichier_se_lit_en_entier(self):
        sources = sorted({c for motif in SOURCES for c in glob.glob(f"{OUTIL}/{motif}", recursive=True) if os.path.isfile(c)})
        self.assertGreater(len(sources), 150)
        longs = {os.path.relpath(c, OUTIL): n for c in sources if (n := lire(os.path.relpath(c, OUTIL)).count("\n")) > LIGNES}
        self.assertEqual(longs, {})


class Dependances(unittest.TestCase):
    def test_le_tableau_nomme_les_sujets_qui_existent_et_eux_seuls(self):
        sujets = {nom for nom in os.listdir(f"{OUTIL}/atboard") if os.path.isfile(f"{OUTIL}/atboard/{nom}/__init__.py")}
        self.assertEqual(set(DEPEND), sujets)  # un sujet parti quitte le tableau, un sujet neuf y entre
        self.assertEqual({(sujet, autre) for sujet, autres in DEPEND.items() for autre in autres if autre not in DEPEND or autre in ("socle", sujet)}, set())

    def test_chaque_sujet_ne_depend_que_de_ceux_qu_il_declare(self):
        fautes, servis = [], set()
        for nom, chemin in modules():
            sujet = nom.split("/")[1]
            if sujet.endswith(".py"):  # commandes.py assemble tout
                continue
            for module in importes(chemin):
                autre = module.split(".")[0]
                servis.add((sujet, autre))
                if autre not in (sujet, "socle") and autre not in DEPEND[sujet]:
                    fautes.append(f"{nom} → {module}")
        self.assertEqual(fautes, [])
        # Et le tableau ne promet rien de trop : une dépendance qui n'existe plus se retire, elle ne reste pas permise.
        self.assertEqual({(sujet, autre) for sujet, autres in DEPEND.items() for autre in autres} - servis, set())

    def test_aucune_boucle_entre_sujets_ni_entre_fichiers(self):
        def sans_boucle(vers):
            finis, en_cours = set(), []

            def suivre(nom):
                self.assertNotIn(nom, en_cours, " → ".join([*en_cours, nom]))
                if nom not in finis and nom in vers:
                    en_cours.append(nom)
                    for autre in sorted(vers[nom]):
                        suivre(autre)
                    finis.add(en_cours.pop())

            for nom in vers:
                suivre(nom)

        sans_boucle(DEPEND)
        noms = {nom.removeprefix("atboard/").removesuffix(".py").replace("/", ".").removesuffix(".__init__"): chemin for nom, chemin in modules()}
        sans_boucle({nom: {m if m in noms else m.rpartition(".")[0] for m in importes(chemin)} - {nom, ""} for nom, chemin in noms.items()})

    def test_l_installation_ne_depend_que_du_socle(self):
        """installation/ pose l'outil : elle lit ses réglages (et où est Codex), jamais ses sujets."""
        vus = {module for chemin in glob.glob(f"{OUTIL}/installation/*.py") for module in importes(os.path.relpath(chemin, OUTIL))}
        self.assertEqual({module.split(".")[0] for module in vus}, {"socle"})


class Commandes(unittest.TestCase):
    def test_chaque_commande_mene_a_une_fonction_et_a_son_aide(self):
        for nom in commandes.COMMANDES:
            self.assertTrue(callable(commandes.trouver(nom)), nom)
            self.assertIn(f"atboard {nom}", commandes.__doc__)
        self.assertIs(commandes.trouver("décrire"), commandes.trouver("decrire"))
        self.assertIsNone(commandes.trouver("inconnue"))

    def test_l_aide_ne_promet_que_des_commandes_qui_existent(self):
        promises = set(re.findall(r"(?m)^  atboard ([a-z][a-z-]*)", commandes.__doc__))
        self.assertEqual(promises, set(commandes.COMMANDES))
        self.assertEqual({accent: nom for accent, nom in commandes.ACCENTS.items() if nom in commandes.COMMANDES and commandes.trouver(accent) is not commandes.trouver(nom)}, {})

    def test_chaque_lanceur_mene_au_code_de_son_dossier(self):
        lanceurs = sorted(os.listdir(f"{OUTIL}/bin"))
        self.assertEqual(lanceurs, ["atboard", "atboard-rc", "atboard-traitements", "atboard-versions"])
        for nom in lanceurs:
            texte = lire(f"bin/{nom}")
            self.assertTrue(texte.startswith("#!/usr/bin/python3\n"), nom)
            self.assertIn("sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.realpath(__file__))))", texte, nom)  # la version installée, par son lien
            for module in importes(f"bin/{nom}"):
                self.assertTrue(os.path.exists(f"{OUTIL}/atboard/{module.replace('.', '/')}.py"), f"{nom} : {module}")


if __name__ == "__main__":
    unittest.main()
