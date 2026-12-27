"""La documentation dit vrai : ce qu'elle cite (un lien, une commande, un réglage, une unité, un chemin, une version) existe
dans le dépôt. Elle ne montre ni image ni badge, et ne nomme aucune adresse de ce dépôt (il peut changer de main)."""

import glob
import os
import re
import unittest

from atboard import commandes
from atboard.socle import modules
from installation import exemple, prerequis
from tests import OUTIL, lire

DOCUMENTS = ["README.md", "README.en.md", "MODE_EMPLOI.md", "CHANGELOG.md", "CONTRIBUTING.md", "SECURITY.md",
             *sorted(os.path.relpath(chemin, OUTIL) for chemin in glob.glob(f"{OUTIL}/docs/*.md"))]  # fmt: skip
# Des commandes que l'outil n'a pas : celle du module d'exemple, et celles qu'un module de projet apporte (docs/modules.md).
DES_MODULES = {"jalons", "capture"}


def code(texte):
    """Ce qui est écrit comme du code : les blocs, et ce qui est entre accents graves."""
    blocs = re.findall(r"```[a-z]*\n(.*?)```", texte, flags=re.S)
    return "\n".join(blocs + re.findall(r"`([^`\n]+)`", re.sub(r"```.*?```", "", texte, flags=re.S)))


class Documentation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.textes = {nom: lire(nom) for nom in DOCUMENTS}

    def test_les_liens_menent_a_un_fichier(self):
        for nom, texte in self.textes.items():
            for cible in re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", texte):
                if not cible.startswith(("http://", "https://")):
                    self.assertTrue(os.path.exists(os.path.normpath(f"{OUTIL}/{os.path.dirname(nom)}/{cible}")), f"{nom} : lien mort vers {cible}")

    def test_ni_image_ni_badge_ni_adresse_de_ce_depot(self):
        for nom, texte in self.textes.items():
            self.assertIsNone(re.search(r"!\[|<img|shields\.io|github\.com/", texte), nom)

    def test_les_commandes_citees_existent(self):
        connues = set(commandes.COMMANDES) | set(commandes.ACCENTS) | {"aide"} | DES_MODULES
        for nom, texte in self.textes.items():
            citees = set(re.findall(r"(?:^|[\s/])atboard ([a-zé][a-zé-]+)", code(texte), flags=re.M))
            self.assertEqual(citees - connues, set(), nom)

    def test_les_reglages_cites_existent_et_tous_sont_documentes(self):
        complet = {section: next(iter(cles.values())) if section in ("comptes", "connecteurs") else cles for section, cles in exemple.complet().items()}  # le compte et le connecteur de l'exemple
        table = lambda section: complet.get(section.removesuffix(".<nom>")) or {}  # noqa: E731
        for nom, texte in self.textes.items():
            for section, cle in set(re.findall(r"`\[([a-z_.<>]+)\] ([a-z_]+)", texte)):
                self.assertIn(cle, table(section), f"{nom} : [{section}] {cle}")
        reglages = self.textes["docs/reglages.md"]
        for section, cles in complet.items():
            for cle in cles if isinstance(cles, dict) else ():
                self.assertIn(f"`{cle}`", reglages, f"[{section}] {cle} n'est pas documenté")

    def test_les_unites_sont_toutes_dites_et_celles_citees_existent(self):
        unites = sorted(os.listdir(f"{OUTIL}/installation/systemd"))
        fonctionnement = self.textes["docs/fonctionnement.md"]
        for unite in unites:
            self.assertIn("atboard-" + unite.split(".")[0].rstrip("@"), fonctionnement, unite)
        existent = {"atboard-" + unite.replace("@.", f"@{compte}.") for unite in unites for compte in ("", "<compte>", "*")}
        existent.add("atboard-apercu.service")  # celle que lance le module d'un projet qui sert un aperçu (`reglages.APERCU_UNIT`)
        for nom, texte in self.textes.items():
            self.assertEqual(set(re.findall(r"atboard-[a-z0-9@<>*-]+\.(?:service|timer)", texte)) - existent, set(), nom)

    def test_les_chemins_cites_existent(self):
        for nom, texte in self.textes.items():
            for chemin in set(re.findall(r"`((?:atboard|installation|page|tests|bin|docs|exemples|\.github)/[A-Za-z0-9_./@-]*)`", texte)):
                self.assertTrue(os.path.exists(f"{OUTIL}/{chemin.rstrip('/')}"), f"{nom} : {chemin}")

    def test_les_versions_essayees_sont_celles_de_l_installation(self):
        for programme, version in prerequis.essayees().items():
            for nom in ("README.md", "README.en.md"):
                self.assertIn(version, self.textes[nom], f"{nom} : {programme} {version}")

    def test_l_interface_des_modules_est_dite_en_entier(self):
        guide = self.textes["docs/modules.md"]
        for mot in (*modules.POINTS, *modules.ORIGINES, *modules.CAPACITES, *modules.LAB):
            self.assertIn(f'`"{mot}"`', guide)
        for fonction in ("commande", "brancher", "route", "declarer", "livraison", "lab"):
            self.assertIn(f"modules.{fonction}(", guide)


if __name__ == "__main__":
    unittest.main()
