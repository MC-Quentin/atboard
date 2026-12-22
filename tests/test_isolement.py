"""Un dépôt imposé ou détourné : ni les tests, ni l'outil n'écrivent dans un dépôt qui n'est pas le leur.

GIT_DIR et GIT_WORK_TREE dans l'environnement (un crochet git les pose) mènent tout `git` au dépôt qu'ils nomment. Un `git init`
lancé ainsi écrit `core.worktree` dans la configuration de ce dépôt : git, lancé ensuite dans son arbre, en regarde un autre. Tout
se rejoue ici dans des dépôts jetables."""

import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from atboard.discord import annonces
from atboard.outil import installer
from atboard.socle import commun, depot, reglages
from atboard.taches import synchro
from installation import machine, prerequis
from tests import OUTIL

GIT = {"GIT_CONFIG_GLOBAL": "/dev/null", **{f"GIT_{q}_{k}": "t@t" for q in ("AUTHOR", "COMMITTER") for k in ("NAME", "EMAIL")}}


def git(ou, *args, **env):
    return subprocess.run(["git", *args], cwd=ou, check=True, capture_output=True, text=True, env={**os.environ, **GIT, **env}).stdout.strip()


def lu(chemin):
    with open(chemin, encoding="utf-8") as f:
        return f.read()


class Impose(unittest.TestCase):
    """Le dépôt que nomme l'environnement ressort intact."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.vrai = os.path.realpath(tmp.name)
        git(self.vrai, "init", "-q", "-b", "main")
        self.avant = lu(f"{self.vrai}/.git/config")
        self.env = {**os.environ, "GIT_DIR": f"{self.vrai}/.git", "GIT_WORK_TREE": self.vrai}

    def intact(self):
        self.assertEqual(lu(f"{self.vrai}/.git/config"), self.avant)
        self.assertEqual(git(self.vrai, "for-each-ref"), "")

    def test_les_tests_qui_creent_un_depot(self):
        for module in ("tests.test_rendu", "tests.test_worktrees", "tests.test_historique"):
            fait = subprocess.run([sys.executable, "-m", "unittest", module], cwd=OUTIL, env=self.env, capture_output=True, text=True, timeout=300)
            self.assertEqual(fait.returncode, 0, fait.stderr[-1500:])
            self.intact()

    def test_l_outil(self):
        """Son `git` regarde le dossier où il le lance, pas le dépôt de qui l'appelle."""
        with tempfile.TemporaryDirectory() as autre:
            git(autre, "init", "-q")
            script = "import sys; from atboard.socle import depot; print(depot.git('rev-parse', '--show-toplevel', cwd=sys.argv[1]))"
            fait = subprocess.run([sys.executable, "-c", script, autre], cwd=OUTIL, env=self.env, capture_output=True, text=True, timeout=60)
            self.assertEqual(fait.stdout.strip(), os.path.realpath(autre), fait.stderr)


class Detourne(unittest.TestCase):
    """`core.worktree` est resté dans la configuration de l'arbre principal : constaté, dit, rien de touché."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        r = self.r = os.path.realpath(tmp.name)
        self.main, self.ailleurs, self.dit, self.annonces = f"{r}/projet", f"{r}/ailleurs", [], []
        for d in ("travail", "ailleurs", "etat"):
            os.makedirs(f"{r}/{d}")
        git(f"{r}/travail", "init", "-q", "-b", "main")
        self.commit("un")
        git(r, "clone", "-q", "--bare", "travail", "github")
        git(r, "clone", "-q", "github", "projet")
        self.commit("deux")
        git(f"{r}/travail", "push", "-q", f"{r}/github", "main")
        for cible, nom, valeur in ((reglages, "MAIN", self.main), (reglages, "STATE", f"{r}/etat"), (commun, "dire", self.dit.append),
                                   (annonces, "publish", lambda salon, texte: self.annonces.append((salon, texte)))):  # fmt: skip
            remplace = mock.patch.object(cible, nom, valeur)
            remplace.start()
            self.addCleanup(remplace.stop)
        git(self.main, "config", "core.worktree", self.ailleurs)

    def commit(self, texte):
        with open(f"{self.r}/travail/f", "w", encoding="utf-8") as f:
            f.write(texte)
        git(f"{self.r}/travail", "add", "f")
        git(f"{self.r}/travail", "commit", "-qm", texte)

    def intouches(self):
        self.assertEqual((os.listdir(self.ailleurs), lu(f"{self.main}/f")), ([], "un"))
        self.assertNotEqual(git(self.main, "rev-parse", "main"), git(f"{self.r}/github", "rev-parse", "main"))

    def test_le_suivi_de_main_le_dit_une_fois_et_ne_touche_a_rien(self):
        self.assertEqual([synchro.cmd_sync_main([]), synchro.cmd_sync_main([])], [1, 1])
        self.intouches()
        self.assertEqual([salon for salon, _ in self.annonces], ["alertes"])
        for attendu in (self.ailleurs, "git config --local --unset core.worktree", "Rien n'est touché"):
            self.assertIn(attendu, self.annonces[0][1])
        self.assertNotIn("Une session y a des modifications", self.annonces[0][1])  # la fausse piste
        git(self.main, "config", "--local", "--unset", "core.worktree")
        self.assertEqual((synchro.cmd_sync_main([]), lu(f"{self.main}/f")), (0, "deux"))
        git(self.main, "config", "core.worktree", self.ailleurs)  # une seconde fois : elle se dit aussi
        self.assertEqual((synchro.cmd_sync_main([]), len(self.annonces)), (1, 2))

    def test_un_dossier_disparu(self):
        git(self.main, "config", "core.worktree", f"{self.r}/disparu")
        self.assertEqual(synchro.cmd_sync_main([]), 1)
        self.assertIn("core.worktree", self.annonces[0][1])
        self.intouches()

    def test_l_installation_que_decrit_le_projet_s_arrete_tout_de_suite(self):
        with mock.patch.object(synchro, "avancer", side_effect=AssertionError), self.assertRaises(installer.Rate) as rate:
            installer.suivre_main(None)
        self.assertIn(self.ailleurs, str(rate.exception))
        self.assertIn("rien n'est touché", str(rate.exception))

    def test_l_installation_de_l_outil_ne_commence_pas(self):
        m = machine.Machine(sortie=lambda _: None)
        self.assertEqual(prerequis.detourne(m), self.ailleurs)
        git(self.main, "config", "--local", "--unset", "core.worktree")
        self.assertIsNone(prerequis.detourne(m))

    def test_un_arbre_ordinaire_un_lien_et_un_worktree_ne_sont_pas_detournes(self):
        git(self.main, "config", "--local", "--unset", "core.worktree")
        self.assertIsNone(depot.detourne())
        os.symlink(self.main, f"{self.r}/lien")
        git(self.main, "worktree", "add", "-q", f"{self.r}/arbre", "-b", "arbre")
        for ici in ("lien", "arbre"):
            with mock.patch.object(reglages, "MAIN", f"{self.r}/{ici}"):
                self.assertIsNone(depot.detourne(), ici)
