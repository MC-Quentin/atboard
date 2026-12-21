"""Le module d'exemple (exemples/module_exemple) : chargé pour de bon par le mécanisme des modules.

Les modules se chargent d'après les réglages, lus une fois par programme. Chaque cas lance donc la VRAIE commande
dans un processus neuf, avec un fichier de réglages écrit ici et le dépôt d'un projet inventé : rien de la machine
n'est lu, et les modules du processus des tests restent vides (les autres tests y comptent).

    python3 -m unittest tests.test_exemple
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

from tests import OUTIL

EXEMPLES = os.path.join(OUTIL, "exemples")
# Ce que fait le service de la page à la fin de chaque calcul de ses données (atboard/versions/donnees.py).
DONNEES = ("import json; from atboard.socle import modules; "
           "d = {'commits': []}; modules.appeler('donnees', d); print(json.dumps(d))")  # fmt: skip


def propre(**env):
    """L'environnement d'un processus neuf : rien des réglages du processus des tests."""
    return {**{k: v for k, v in os.environ.items() if not k.startswith("ATBOARD_") and k != "HEAVY_LOCK"}, **env}


class ModuleExemple(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.depot = f"{tmp.name}/projet"

        def git(*args, jour=1):
            # Une date par geste : l'ordre des étiquettes ne tient pas à la seconde où le test tourne.
            date = f"2001-01-0{jour}T12:00:00+0000"
            # Rien des réglages git de la machine (une signature exigée, un modèle de dépôt) : ceux du test seulement.
            env = propre(GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null", GIT_AUTHOR_DATE=date,
                         GIT_COMMITTER_DATE=date)  # fmt: skip
            qui = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
            cmd = ["git", *qui, *args]
            return subprocess.run(cmd, cwd=tmp.name, env=env, check=True, capture_output=True, text=True).stdout.strip()

        git("init", "-q", "-b", "main", cls.depot)
        git("-C", cls.depot, "commit", "-q", "--allow-empty", "-m", "un début")
        git("-C", cls.depot, "tag", "v0.1.0")  # légère : le commit lui-même
        git("-C", cls.depot, "tag", "arbre", "HEAD^{tree}")  # ne désigne pas un commit : la page n'en ferait rien
        cls.premier = git("-C", cls.depot, "rev-parse", "HEAD")
        git("-C", cls.depot, "commit", "-q", "--allow-empty", "-m", "une suite", jour=2)
        git("-C", cls.depot, "tag", "-a", "v0.2.0", "-m", "annotée : un objet à part, qui désigne le commit", jour=2)
        git("-C", cls.depot, "tag", "essai", jour=2)  # deux étiquettes sur le même commit
        cls.second = git("-C", cls.depot, "rev-parse", "HEAD")
        cls.sans_modules = cls.reglages(tmp.name, "sans", cls.depot, [])
        cls.avec = cls.reglages(tmp.name, "avec", cls.depot, ["module_exemple"])
        cls.sans_depot = cls.reglages(tmp.name, "sans-depot", f"{tmp.name}/absent", ["module_exemple"])
        cls.bancal = cls.reglages(tmp.name, "bancal", cls.depot, ["module_absent", "module_exemple"])

    @staticmethod
    def reglages(dossier, nom, depot, modules):
        """Le fichier de réglages d'une installation inventée, comme docs/modules.md dit de l'écrire."""
        chemin = f"{dossier}/{nom}.toml"
        with open(chemin, "w", encoding="utf-8") as f:
            f.write(f'[projet]\nnom = "Mon projet"\ndepot = {json.dumps(depot)}\n')
            if modules:
                f.write(f"\n[modules]\nchemins = [{json.dumps(EXEMPLES)}]\nnoms = {json.dumps(modules)}\n")
        return chemin

    def lance(self, reglages, *args, code=None):
        """La commande `atboard` de ce dépôt (ou ce code Python), dans un processus neuf réglé par ce fichier."""
        cmd = [sys.executable, "-B", "-c", code] if code else [sys.executable, "-B", f"{OUTIL}/bin/atboard", *args]
        env = propre(ATBOARD_CONFIG=reglages)
        return subprocess.run(cmd, cwd=OUTIL, env=env, capture_output=True, text=True, timeout=60)

    def test_l_aide_liste_la_commande_du_module(self):
        fait = self.lance(self.avec, "aide")
        self.assertEqual((fait.returncode, fait.stderr), (0, ""))
        self.assertIn("\nCommandes des modules du projet :\n  atboard jalons", fait.stdout)
        des_modules = fait.stdout.rsplit("Commandes des modules du projet :", 1)[1]
        self.assertIn("les étiquettes (tags) du projet et leur commit", des_modules)

    def test_la_commande_dit_les_etiquettes_et_leur_commit(self):
        fait = self.lance(self.avec, "jalons")
        self.assertEqual((fait.returncode, fait.stderr), (0, ""))
        lignes = fait.stdout.splitlines()
        # Les plus récentes d'abord ; et pas « arbre », qui ne désigne aucun commit.
        self.assertEqual(sorted(lignes[:2]), [f"{self.second[:12]}  essai", f"{self.second[:12]}  v0.2.0"])
        self.assertEqual(lignes[2:], [f"{self.premier[:12]}  v0.1.0"])

    def test_la_page_recoit_les_jalons(self):
        """Le point « donnees » : la clé que lit la page (page/js/trace.js), aux noms de ses commits (12 caractères)."""
        fait = self.lance(self.avec, code=DONNEES)
        self.assertEqual((fait.returncode, fait.stderr), (0, ""))
        recu = json.loads(fait.stdout)
        self.assertEqual(set(recu), {"commits", "jalons"})
        self.assertEqual({commit: sorted(noms) for commit, noms in recu["jalons"].items()},
                         {self.premier[:12]: ["v0.1.0"], self.second[:12]: ["essai", "v0.2.0"]})  # fmt: skip

    def test_sans_reglage_rien_n_est_charge(self):
        """La commande et la donnée ne viennent que de `[modules]` : sans lui, l'outil est nu."""
        fait = self.lance(self.sans_modules, "jalons")
        self.assertEqual(fait.returncode, 2)  # commande inconnue : l'aide, et rien d'autre
        self.assertNotIn("Commandes des modules du projet", fait.stdout)
        self.assertEqual(json.loads(self.lance(self.sans_modules, code=DONNEES).stdout), {"commits": []})

    def test_un_depot_qui_ne_repond_pas_ne_casse_rien(self):
        fait = self.lance(self.sans_depot, "jalons")
        self.assertEqual((fait.returncode, fait.stderr), (0, ""))
        self.assertRegex(fait.stdout, r"^Aucune étiquette dans .*/absent\.\n$")
        fait = self.lance(self.sans_depot, code=DONNEES)
        # Aucune étiquette : la clé n'est pas ajoutée.
        self.assertEqual((fait.returncode, fait.stderr, json.loads(fait.stdout)), (0, "", {"commits": []}))

    def test_un_module_qui_ne_se_charge_pas_se_dit_et_les_autres_restent(self):
        fait = self.lance(self.bancal, "aide")
        self.assertEqual(fait.returncode, 0)
        self.assertIn("module « module_absent » pas chargé : ModuleNotFoundError", fait.stderr)
        self.assertIn("  atboard jalons", fait.stdout)


if __name__ == "__main__":
    unittest.main()
