"""Le worktree d'une tâche : ses fichiers locaux, la préparation que règle l'installation, les modules du projet, son retrait.

    python3 -m unittest tests.test_worktrees
"""

import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from atboard.pr import github
from atboard.socle import commun, modules, reglages
from atboard.taches import depart, registre, trouver, worktrees
from tests import OUTIL

# Un dépôt jetable : git sans les réglages de qui lance les tests.
GIT = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t", "GIT_CONFIG_GLOBAL": "/dev/null"}


class Preparation(unittest.TestCase):
    """Le worktree d'une tâche, dans un vrai dépôt jetable : ses fichiers locaux, la préparation que règle l'installation, ce
    que les modules du projet y font. Rien n'est supposé du projet : ni ses fichiers, ni ses commandes."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = os.path.realpath(tmp.name)
        self.main, self.racine, self.dits, self.appels, self.prs = f"{self.tmp}/depot", f"{self.tmp}/wt", [], [], {}
        patch = mock.patch.dict(os.environ, GIT)
        patch.start()
        self.addCleanup(patch.stop)
        os.environ.pop("CLAUDE_CONFIG_DIR", None)  # le compte de qui lance les tests n'est pas celui de la session qu'on joue
        commun.run(["git", "init", "-q", "--bare", f"{self.tmp}/origin"], cwd=self.tmp)
        commun.run(["git", "init", "-q", "-b", "main", self.main], cwd=self.tmp)
        self.git("remote", "add", "origin", f"{self.tmp}/origin")
        self.ecrire("app/code.txt", "versionné")
        self.git("add", "app/code.txt")
        self.git("commit", "-q", "-m", "base")
        self.git("push", "-q", "origin", "main")
        for local in (".env", "app/.env", "local/reglages.toml"):  # ce que le dépôt principal a pour lui, jamais versionné
            self.ecrire(local, "LOCAL=1")
        etat = f"{self.tmp}/etat"
        for module, nom, valeur in (
            (reglages, "MAIN", self.main), (reglages, "WT_ROOT", self.racine), (reglages, "WT_RACINES", (self.racine,)), (reglages, "WT_PREFIXES", (self.racine + "/",)),
            (reglages, "STATE", etat), *((reglages, nom, f"{etat}/{nom.lower()}") for nom in ("REGISTRE", "DEPARTS", "JOINTES", "CAPTURES")),
            (reglages, "WT_LIENS", (".env", "app/.env", "absent.txt")), (reglages, "WT_PREPARER", ()), (reglages, "WT_PREPARER_PATH", ""),
            (os, "geteuid", lambda: 1000),  # jamais une vraie tranche de systemd : la préparation tourne ici, telle quelle
            (modules, "appeler", lambda point, *args: self.appels.append((point, *args))), (commun, "dire", self.dits.append),
            (github, "prs", lambda: self.prs),
        ):  # fmt: skip
            self.remplacer(module, nom, valeur)

    def remplacer(self, module, nom, valeur):
        patch = mock.patch.object(module, nom, valeur)
        patch.start()
        self.addCleanup(patch.stop)

    def git(self, *args):
        return commun.run(["git", *args], cwd=self.main)

    def ecrire(self, chemin, texte):
        os.makedirs(os.path.dirname(f"{self.main}/{chemin}"), exist_ok=True)
        with open(f"{self.main}/{chemin}", "w", encoding="utf-8") as f:
            f.write(texte)

    def journal(self, nom):
        with open(f"{reglages.STATE}/logs/{nom}.preparation.log", encoding="utf-8") as f:
            return f.read()

    def crochet(self, commande, **donnees):
        """Un crochet de Claude Code : ce qu'il lit sur son entrée ; son code, et ce qu'il écrit sur sa sortie."""
        sortie = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(json.dumps(donnees))), contextlib.redirect_stdout(sortie), contextlib.redirect_stderr(io.StringIO()):
            return commande([]), sortie.getvalue()

    def deps(self, nom):
        with contextlib.redirect_stdout(io.StringIO()) as sortie:
            return worktrees.cmd_deps([nom]), sortie.getvalue()

    def test_un_worktree_neuf_est_relie_prepare_puis_montre_aux_modules(self):
        self.remplacer(reglages, "WT_PREPARER", ("sh", "-c", 'pwd; echo "$PATH"; ls -A app; echo fait > prepare.txt'))
        self.remplacer(reglages, "WT_PREPARER_PATH", "/outils/du/projet/bin")
        vus = []
        self.remplacer(modules, "appeler", lambda point, chemin: vus.append((point, chemin, sorted(os.listdir(chemin)))))
        chemin, branche = worktrees.create_worktree("t")
        self.assertEqual((chemin, branche), (f"{self.racine}/t", "tache/t"))
        self.assertEqual([os.readlink(f"{chemin}/{rel}") for rel in (".env", "app/.env")], [f"{self.main}/.env", f"{self.main}/app/.env"])  # reliés, jamais copiés
        self.assertFalse(os.path.lexists(f"{chemin}/absent.txt"))  # ce que le dépôt principal n'a pas ne se relie pas
        dossier, path, *fichiers = self.journal("t").splitlines()
        self.assertEqual((dossier, path.split(":")[0], sorted(fichiers)), (chemin, "/outils/du/projet/bin", [".env", "code.txt"]))  # dans son dossier, ses fichiers locaux déjà là
        self.assertEqual(os.stat(f"{reglages.STATE}/logs/t.preparation.log").st_mode & 0o777, 0o644)
        self.assertEqual(vus, [("worktree_cree", chemin, [".env", ".git", "app", "prepare.txt"])])  # les modules passent après elle
        self.assertRegex(self.dits[-1], r"^atboard : worktree préparé en \d+ s\.$")

    def test_les_liens_restent_dans_le_depot(self):
        self.remplacer(reglages, "WT_LIENS", (".env", "./local//reglages.toml", "app/code.txt", " ", ".", "/ailleurs/secret", "../dehors", "app/../../dehors"))
        self.assertEqual(worktrees.liens(), [".env", "local/reglages.toml", "app/code.txt"])
        chemin = worktrees.create_worktree("t")[0]
        self.assertEqual(os.readlink(f"{chemin}/local/reglages.toml"), f"{self.main}/local/reglages.toml")  # son dossier est créé au besoin
        self.assertFalse(os.path.islink(f"{chemin}/app/code.txt"))  # ce que la branche a déjà n'est jamais remplacé
        self.assertEqual(sorted(os.listdir(chemin)), [".env", ".git", "app", "local"])

    def test_sans_preparation_reglee_rien_ne_tourne(self):
        self.assertIsNone(worktrees.preparer(self.main))
        chemin = worktrees.create_worktree("t")[0]
        self.assertEqual((self.dits, os.path.exists(f"{reglages.STATE}/logs")), ([], False))
        self.assertTrue(os.path.islink(f"{chemin}/.env"))
        self.assertEqual(self.appels, [("worktree_cree", chemin)])

    def test_une_preparation_manquee_laisse_le_worktree_et_dit_comment_la_refaire(self):
        self.remplacer(reglages, "WT_PREPARER_DELAI", 0.2)
        for nom, commande, code, trace in (("a", ("sh", "-c", "echo raté; exit 3"), 3, "raté\n"), ("b", ("une-commande-que-cette-machine-n-a-pas",), 127, "n'a pas pu être lancé"),
                                           ("c", ("sleep", "30"), 124, "arrêtée après 0.2 s.")):  # fmt: skip
            self.remplacer(reglages, "WT_PREPARER", commande)
            chemin = worktrees.create_worktree(nom)[0]
            self.assertTrue(os.path.isdir(chemin))
            self.assertEqual(self.dits[-1], f"atboard : la préparation du worktree a échoué (code {code}, journal {reglages.STATE}/logs/{nom}.preparation.log) — `atboard deps` pour réessayer.")
            self.assertIn(trace, self.journal(nom))
            self.assertEqual(self.appels[-1], ("worktree_cree", chemin))  # les modules du projet le reçoivent quand même

    def test_lancee_par_root_la_preparation_vit_dans_la_tranche_des_agents(self):
        self.remplacer(reglages, "WT_PREPARER", ("make", "dependances"))
        self.remplacer(reglages, "WT_PREPARER_PATH", "/outils/du/projet/bin")
        lances = []

        def faux(commande, **options):
            lances.append((commande, options))
            return subprocess.CompletedProcess(commande, 0)

        with mock.patch.object(os, "geteuid", lambda: 0), mock.patch.object(shutil, "which", lambda nom: f"/usr/bin/{nom}"), mock.patch.object(subprocess, "run", faux):
            code, _, journal = worktrees.preparer(self.main)
        ((commande, options),) = lances
        self.assertEqual(commande, ["systemd-run", "--scope", "--quiet", "--collect", f"--slice={reglages.SLICE}", "-p", "MemoryMax=2G", "-p", "MemorySwapMax=256M",
                                    "--", "nice", "-n", "10", "make", "dependances"])  # fmt: skip
        self.assertEqual((code, options["cwd"], options["timeout"], options["env"]["PATH"].split(":")[0]), (0, self.main, reglages.WT_PREPARER_DELAI, "/outils/du/projet/bin"))
        self.assertEqual(journal, f"{reglages.STATE}/logs/depot.preparation.log")

    def test_le_crochet_de_creation_rend_le_chemin_et_lui_seul(self):
        self.remplacer(reglages, "WT_PREPARER", ("sh", "-c", "echo la préparation écrit aussi"))
        self.remplacer(modules, "appeler", lambda point, *args: print("un module du projet écrit sur sa sortie"))
        os.environ["CLAUDE_CONFIG_DIR"] = reglages.PROFILS["second"] + "/"
        chemin = f"{self.racine}/ma-tache"
        self.assertEqual(self.crochet(worktrees.cmd_hook_create, name="Ma tâche", session_id="abc", cwd=self.main), (0, chemin + "\n"))  # Claude Code y lit le dossier de sa session
        fiche = registre.reg_read("ma-tache")
        self.assertEqual({k: v for k, v in fiche.items() if k != "cree"}, {"nom": "ma-tache", "chemin": chemin, "branche": "tache/ma-tache", "compte": "second", "session_claude": "abc"})
        del os.environ["CLAUDE_CONFIG_DIR"]
        self.assertEqual(self.crochet(worktrees.cmd_hook_create, name="Ma tâche", cwd=self.main)[1], chemin + "-2\n")  # un nom pris n'est pas redonné
        self.assertEqual(registre.reg_read("ma-tache-2")["compte"], reglages.COMPTE_DEFAUT)  # le dossier natif de Claude Code ne se nomme pas
        with self.assertRaises(SystemExit):  # appelé d'un autre dépôt : il ne crée rien
            self.crochet(worktrees.cmd_hook_create, name="x", cwd=f"{self.tmp}/origin")
        self.assertEqual(sorted(os.listdir(self.racine)), ["ma-tache", "ma-tache-2"])

    def test_un_worktree_retire_ne_laisse_rien_et_les_modules_le_savent(self):
        for nom, etat_pr, branche in (("t", "MERGED", ""), ("u", "OPEN", "tache/u"), ("v", None, "tache/v")):
            chemin = worktrees.create_worktree(nom)[0]
            registre.reg_write(nom, {"nom": nom})
            depart.ouvrir(nom)
            self.prs = {f"tache/{nom}": {"number": 7, "state": etat_pr}} if etat_pr else {}
            worktrees.remove_worktree(chemin)
            self.assertEqual((os.path.exists(chemin), registre.reg_read(nom), depart.lire(nom)), (False, {}, {}))
            self.assertEqual(self.git("branch", "--list", f"tache/{nom}", "--format=%(refname:short)"), branche)  # sa branche part avec sa PR, pas avant
            self.assertEqual(self.appels[-2:], [("worktree_cree", chemin), ("worktree_retire", nom)])

    def test_le_crochet_de_retrait_garde_ce_qui_serait_perdu(self):
        chemin = worktrees.create_worktree("t")[0]
        with open(f"{chemin}/neuf.txt", "w", encoding="utf-8") as f:
            f.write("du travail")
        self.assertEqual(self.crochet(worktrees.cmd_hook_remove, worktree_path=chemin)[0], 1)
        self.assertEqual(self.dits[-1], f"atboard : worktree gardé (1 fichier(s) modifié(s) non commité(s)) : {chemin}. `atboard menage` le retirera après la fusion.")
        os.unlink(f"{chemin}/neuf.txt")
        self.assertEqual(worktrees.dirty_files(chemin), [])  # ses fichiers reliés ne sont pas du travail, même si aucun .gitignore ne les couvre
        self.assertEqual((self.crochet(worktrees.cmd_hook_remove, worktree_path=chemin)[0], os.path.exists(chemin)), (0, False))
        self.assertEqual(self.appels[-1], ("worktree_retire", "t"))

    def test_deps_refait_la_preparation(self):
        chemin = worktrees.create_worktree("t")[0]
        os.unlink(f"{chemin}/.env")
        taches = {"t": {"nom": "t", "chemin": chemin, "branche": "tache/t"}, "7": {"pr": {"number": 7}, "branche": "tache/x"}, "depot": {"nom": "depot", "chemin": self.main}}
        self.remplacer(trouver, "find_task", taches.get)
        self.assertEqual(self.deps("t"), (0, "Aucune préparation n'est réglée pour les worktrees de ce projet (`[worktree] preparer`) : rien à refaire.\n"))
        self.assertTrue(os.path.islink(f"{chemin}/.env"))  # un fichier local retiré est relié de nouveau
        self.remplacer(reglages, "WT_PREPARER", ("sh", "-c", "echo encore; exit 4"))
        code, dit = self.deps("t")
        self.assertEqual(code, 4)
        self.assertRegex(dit, rf"^Préparation : code 4 en \d+ s \(journal {re.escape(reglages.STATE)}/logs/t\.preparation\.log\)\.\n$")
        self.assertEqual(self.journal("t"), "encore\n")
        for ailleurs, raison in (("7", "la PR #7 n'a pas de worktree ici."), ("depot", "à lancer dans un worktree de tâche")):  # le dépôt principal garde les siennes
            with self.assertRaises(SystemExit):
                self.deps(ailleurs)
            self.assertIn(raison, self.dits[-1])


MODULE = '''"""Le module d'un projet inventé : il écrit là où il ne faut pas, lui et une commande qu'il lance."""
import subprocess

from atboard.socle import modules

print("le module se charge", flush=True)


def cree(chemin):
    print("le module écrit sur sa sortie", flush=True)
    subprocess.run(["sh", "-c", "echo sa commande aussi; echo vu > module.txt"], cwd=chemin, check=True)


def brancher():
    modules.brancher("worktree_cree", cree)
'''


class Crochet(unittest.TestCase):
    """Le vrai `atboard hook-create`, lancé comme Claude Code le lance : les réglages d'un fichier à lui, un module du projet."""

    def test_sa_sortie_est_le_chemin_du_worktree_et_lui_seul(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = os.path.realpath(tmp)
            depot, env = f"{tmp}/depot", {**GIT, "PATH": os.environ["PATH"], "HOME": tmp, "ATBOARD_CONFIG": f"{tmp}/reglages.toml"}
            for commande, dossier in ((["init", "-q", "--bare", f"{tmp}/origin"], tmp), (["init", "-q", "-b", "main", depot], tmp), (["remote", "add", "origin", f"{tmp}/origin"], depot),
                                      (["commit", "-q", "--allow-empty", "-m", "base"], depot), (["push", "-q", "origin", "main"], depot)):  # fmt: skip
                subprocess.run(["git", *commande], cwd=dossier, env=env, check=True, capture_output=True)
            os.mkdir(f"{tmp}/modules")
            with open(f"{tmp}/modules/module_du_projet.py", "w", encoding="utf-8") as f:
                f.write(MODULE)
            # Sans préparation : lancée par root, elle irait pour de bon dans une tranche de systemd (elle a ses tests plus haut).
            with open(env["ATBOARD_CONFIG"], "w", encoding="utf-8") as f:
                f.write(f'[projet]\ndepot = "{depot}"\n[chemins]\netat = "{tmp}/etat"\n[modules]\nchemins = ["{tmp}/modules"]\nnoms = ["module_du_projet"]\n')
            recu = json.dumps({"name": "Ma tâche", "cwd": depot, "session_id": "abc"})
            fait = subprocess.run([sys.executable, f"{OUTIL}/bin/atboard", "hook-create"], input=recu, capture_output=True, text=True, timeout=120, cwd=depot, env=env)
            chemin = f"{depot}-worktrees/ma-tache"
            self.assertEqual((fait.returncode, fait.stdout), (0, chemin + "\n"), fait.stderr)
            for dit in ("le module se charge", "le module écrit sur sa sortie", "sa commande aussi", f"atboard : tâche « ma-tache » — {chemin}, branche tache/ma-tache."):
                self.assertIn(dit, fait.stderr)
            self.assertEqual(sorted(os.listdir(chemin)), [".git", "module.txt"])
            with open(f"{tmp}/etat/taches/ma-tache.json", encoding="utf-8") as f:
                self.assertEqual(json.load(f)["session_claude"], "abc")


if __name__ == "__main__":
    unittest.main()
