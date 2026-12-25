"""Une tâche qui n'ouvre pas de PR : poser son commit sur main, la terminer, ou contribuer à la PR d'une autre.

Seul git tourne, entre un « GitHub », un dépôt principal et des worktrees inventés le temps de l'essai.

    python3 -m unittest tests.test_sans_pr
"""

import contextlib
import io
import json
import os
import subprocess
import tempfile
import time
import unittest
from unittest import mock

from atboard import conversations
from atboard.apercu import etat
from atboard.pr import github
from atboard.socle import commun, depot, reglages, systeme
from atboard.taches import menage, registre, rejoindre, terminer, worktrees
from atboard.versions import donnees, echanges, poser, service
from installation import crochets, machine
from tests import test_page
from tests.aides import TETE

QUI = {f"GIT_{q}_{k}": v for q in ("AUTHOR", "COMMITTER") for k, v in (("NAME", "Ada"), ("EMAIL", "ada@example.org"))}


class SansPR(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp, self.main, self.prs = tmp.name, f"{tmp.name}/projet", []
        self.remplacer(os, "environ", {**os.environ, **QUI, "GIT_CONFIG_GLOBAL": "/dev/null"})
        for nom, valeur in (("MAIN", self.main), ("WT_ROOT", f"{self.tmp}/wt"), ("WT_RACINES", (f"{self.tmp}/wt",)), ("WT_PREFIXES", (f"{self.tmp}/wt/",)),
                            *((nom, f"{self.tmp}/etat/{nom.lower()}") for nom in ("REGISTRE", "DEPARTS", "JOINTES", "BROUILLONS", "CAPTURES"))):  # fmt: skip
            self.remplacer(reglages, nom, valeur)
        self.vivantes, self.lances = set(), []
        for module, nom, valeur in (
            (github, "github_prs", lambda: self.prs), (github, "prs", lambda: {pr["headRefName"]: pr for pr in self.prs}),
            (systeme, "processes", lambda: ([], False)), (systeme, "session_alive", lambda path, procs=None: os.path.basename(path) in self.vivantes),
            (conversations, "fermer", lambda nom, attente=0: "absente"), (conversations, "resume", lambda path, vif: {"dernier": self.dernier}),
            (conversations.restes, "balayer", lambda path: None), (conversations.restes, "menage", lambda racines: None),
            (echanges, "close_conversation", lambda pr: "close"), (poser, "_suivre", lambda: self.lances.append("sync-main")),
        ):
            self.remplacer(module, nom, valeur)
        self.dernier = time.time()
        self.git("init", "-q", "--bare", "-b", "main", f"{self.tmp}/github", cwd=self.tmp)
        self.git("init", "-q", "-b", "main", self.main, cwd=self.tmp)
        self.git("remote", "add", "origin", f"{self.tmp}/github")
        self.commit("base", {"a.txt": "un\ndeux\ntrois\n"})
        self.git("push", "-q", "-u", "origin", "main")

    def remplacer(self, module, nom, valeur):
        patch = mock.patch.dict(module.environ, valeur) if nom == "environ" else mock.patch.object(module, nom, valeur)
        patch.start()
        self.addCleanup(patch.stop)

    def git(self, *args, cwd=None):
        return subprocess.run(["git", *args], cwd=cwd or self.main, check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, message, fichiers, cwd=None):
        for nom, texte in fichiers.items():
            with open(f"{cwd or self.main}/{nom}", "w", encoding="utf-8") as f:
                f.write(texte)
        self.git("add", "-A", cwd=cwd)
        self.git("commit", "-q", "-m", message, cwd=cwd)
        return self.git("rev-parse", "HEAD", cwd=cwd)

    def tache(self, nom, titre="Tri de la liste"):
        path = f"{self.tmp}/wt/{nom}"
        self.git("worktree", "add", "-q", "--no-track", "-b", f"tache/{nom}", path, "origin/main")
        registre.reg_write(nom, {"nom": nom, "titre": titre})
        return path

    def pousser(self, path, vers="HEAD"):
        self.git("push", "-q", "origin", vers, cwd=path)

    def lire(self, ref):
        return self.git("--git-dir", f"{self.tmp}/github", "log", "--format=%s", ref).splitlines()

    def dire(self, commande, *args, cwd=None):
        """(son code, ce qu'elle dit) ; lancée depuis ce dossier."""
        sortie = io.StringIO()
        with contextlib.redirect_stdout(sortie), contextlib.redirect_stderr(sortie), mock.patch.object(os, "getcwd", lambda: cwd or self.main):
            try:
                code = commande(list(args))
            except SystemExit as exc:
                code = exc.code
        return code, sortie.getvalue()


class PoserSurMain(SansPR):
    def test_un_commit_garde_son_message_et_son_auteur_meme_si_main_a_avance(self):
        path = self.tache("t")
        tete = self.commit("fix: le tri\n\nIl partait à l'envers.", {"b.txt": "b\n"}, cwd=path)
        self.pousser(path)
        ailleurs = self.commit("feat: autre chose", {"c.txt": "c\n"})
        self.git("push", "-q", "origin", "main")
        fait, err = poser.poser("t", tete[:12])
        self.assertIsNone(err)
        self.assertEqual((fait["conversation"], self.lire("main")), ("close", ["fix: le tri", "feat: autre chose", "base"]))
        pose = self.git("rev-parse", "origin/main")
        self.assertEqual((pose[:12], self.git("rev-parse", f"{pose}^")), (fait["commit"], ailleurs))
        self.assertEqual(self.git("show", "-s", "--format=%an|%ae|%b", pose), "Ada|ada@example.org|Il partait à l'envers.")
        self.assertEqual(self.git("ls-remote", "--heads", "origin", "tache/t"), "")  # restée, elle passerait pour un travail en cours
        self.assertEqual((registre.reg_read("t")["posee"]["tete"], self.lances), (tete, ["sync-main"]))
        self.assertEqual((worktrees.unpushed_work(path), self.git("status", "--porcelain")), ([], ""))  # plus rien à perdre ; le dépôt principal n'a pas bougé

    def test_plusieurs_commits_n_en_font_qu_un_au_nom_de_la_tache(self):
        path = self.tache("t")
        self.commit("un", {"b.txt": "b\n"}, cwd=path)
        tete = self.commit("deux", {"c.txt": "c\n"}, cwd=path)  # jamais poussés : la machine les a, cela suffit
        self.assertIsNone(poser.poser("t", tete)[1])
        self.assertEqual((self.lire("main"), self.git("show", "-s", "--format=%b", "origin/main")), (["Tri de la liste", "base"], "- un\n- deux"))

    def refus(self, attendu, tete, nom="t"):
        avant = self.lire("main")
        fait, err = poser.poser(nom, tete)
        self.assertIsNone(fait)
        self.assertIn(attendu, err)
        self.assertEqual(self.lire("main"), avant)  # rien n'est parti

    def test_ce_qui_ne_part_pas(self):
        path = self.tache("t")
        tete = self.commit("fix: le tri", {"b.txt": "b\n"}, cwd=path)
        self.pousser(path)
        self.refus("inconnue", tete, "autre")
        self.refus("changé", "b" * 40)
        self.prs = None
        self.refus("GitHub ne répond pas", tete)
        self.prs = [{"number": 7, "headRefName": "tache/t", "state": "OPEN"}]
        self.refus("c'est elle qui se fusionne", tete)
        self.prs = []
        with open(f"{path}/b.txt", "a", encoding="utf-8") as f:
            f.write("pas fini\n")
        self.refus("pas commitées", tete)
        self.git("checkout", "-q", "b.txt", cwd=path)
        autre = f"{self.tmp}/ailleurs"
        self.git("clone", "-q", "-b", "tache/t", f"{self.tmp}/github", autre, cwd=self.tmp)
        self.commit("d'une autre machine", {"d.txt": "d\n"}, cwd=autre)
        self.pousser(autre)
        self.refus("la machine n'a pas", tete)

    def test_un_projet_qui_passe_toujours_par_une_pr_ne_pose_rien(self):
        path = self.tache("t")
        tete = self.commit("fix: le tri", {"b.txt": "b\n"}, cwd=path)
        with mock.patch.object(reglages, "TOUJOURS_PR", True):
            self.refus("passe toujours par une PR", tete)
            (_, garde_fou, _), notes = crochets._pre_push(machine.Machine())  # ce que lit un agent qui pousse main
        self.assertEqual((notes, "Le propriétaire fusionne sa PR." in garde_fou, "pose sur main" in garde_fou), ([], True, False))
        self.assertIsNone(poser.poser("t", tete)[1])  # éteint : comme avant

    def test_un_conflit_se_dit_et_nomme_le_fichier(self):
        path = self.tache("t")
        tete = self.commit("fix: deux", {"a.txt": "un\nDEUX\ntrois\n"}, cwd=path)
        self.commit("feat: 2", {"a.txt": "un\n2\ntrois\n"})
        self.git("push", "-q", "origin", "main")
        self.refus("conflit avec main (a.txt)", tete)

    def test_ce_que_main_a_deja(self):
        path = self.tache("t")
        tete = self.commit("fix: le tri", {"b.txt": "b\n"}, cwd=path)
        self.commit("fix: le tri, ailleurs", {"b.txt": "b\n"})
        self.git("push", "-q", "origin", "main")
        self.refus("contient déjà", tete)

    def test_github_refuse_tout_ou_rien(self):
        path = self.tache("t")
        tete = self.commit("fix: le tri", {"b.txt": "b\n"}, cwd=path)
        self.pousser(path)
        crochet = f"{self.tmp}/github/hooks/update"
        with open(crochet, "w", encoding="utf-8") as f:
            f.write('#!/bin/sh\n[ "$1" != refs/heads/main ] || { echo "branche protégée" >&2; exit 1; }\n')
        os.chmod(crochet, 0o755)
        self.refus("rien n'est parti", tete)
        self.assertEqual(self.lire("tache/t")[0], "fix: le tri")  # sa branche est restée
        self.assertNotIn("posee", registre.reg_read("t"))


class Rejoindre(SansPR):
    def setUp(self):
        super().setUp()
        self.porteuse = self.tache("liste")
        self.tete = self.commit("feat: la liste", {"b.txt": "b\n"}, cwd=self.porteuse)
        self.pousser(self.porteuse)
        self.pousser(self.porteuse, "HEAD:refs/pull/12/head")
        self.prs = [{"number": 12, "headRefName": "tache/liste", "headRefOid": self.tete, "state": "OPEN", "title": "La liste"}]
        self.path = self.tache("filtres")

    def test_deux_conversations_pour_une_pr(self):
        code, dit = self.dire(rejoindre.cmd_rejoindre, "#12", cwd=self.path)
        self.assertEqual((code, self.git("rev-parse", "HEAD", cwd=self.path)), (0, self.tete))
        self.assertIn("git push origin HEAD:tache/liste", dit)
        self.assertEqual(registre.reg_read("filtres")["rejointe"], {"numero": 12, "branche": "tache/liste"})
        self.assertEqual(worktrees.unpushed_work(self.path), [])
        suite = self.commit("feat: les filtres", {"c.txt": "c\n"}, cwd=self.path)
        self.assertEqual(worktrees.unpushed_work(self.path), ["1 commit(s) non poussé(s)"])
        self.assertIn("travaille pour une PR", poser.poser("filtres", suite)[1])
        self.pousser(self.path, "HEAD:tache/liste")
        self.pousser(self.path, "HEAD:refs/pull/12/head")
        self.assertEqual((self.lire("tache/liste")[0], worktrees.unpushed_work(self.path)), ("feat: les filtres", []))

    def test_ce_qui_ne_se_rejoint_pas(self):
        self.assertIn("déjà la PR", self.dire(rejoindre.cmd_rejoindre, "12", cwd=self.porteuse)[1])
        self.assertIn("n'est pas ouverte", self.dire(rejoindre.cmd_rejoindre, "13", cwd=self.path)[1])
        mien = self.commit("à moi", {"c.txt": "c\n"}, cwd=self.path)
        self.assertIn("du travail à elle", self.dire(rejoindre.cmd_rejoindre, "12", cwd=self.path)[1])
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=self.path), mien)

    def test_la_page_ne_lui_compte_que_ses_commits_a_elle(self):
        ouverte, fermee = {**self.prs[0]}, {"number": 13, "state": "CLOSED"}
        wts = {"tache/filtres": {"rejointe": 12}, "tache/liste": {"rejointe": None}, "tache/vieille": {"rejointe": 13}}
        self.assertEqual(donnees.prs_rejointes([ouverte, fermee], wts), {"tache/filtres": ouverte})
        self.assertEqual(donnees.prs_rejointes(None, wts), {})


class Terminer(SansPR):
    def test_une_reponse_rendue_s_en_va(self):
        path = self.tache("question")
        self.assertEqual(self.dire(terminer.cmd_terminer, "question")[0], 0)
        self.assertFalse(os.path.isdir(path))
        self.assertEqual((registre.reg_read("question"), self.git("branch", "--list", "tache/question")), ({}, ""))

    def test_rien_ne_part_s_il_reste_quelque_chose(self):
        path = self.tache("t")
        with open(f"{path}/neuf.txt", "w", encoding="utf-8") as f:
            f.write("x")
        self.assertEqual(self.dire(terminer.cmd_terminer, "t")[0], 1)
        self.commit("pas poussé", {}, cwd=path)
        self.assertIn("1 commit(s) non poussé(s)", self.dire(terminer.cmd_terminer, "t")[1])
        self.pousser(path)
        self.prs = [{"number": 7, "headRefName": "tache/t", "headRefOid": TETE, "state": "OPEN"}]
        self.assertIn("PR ouverte", self.dire(terminer.cmd_terminer, "t")[1])
        self.prs = []
        self.vivantes = {"t"}
        self.assertIn("session ouverte", self.dire(terminer.cmd_terminer, "t")[1])
        self.assertTrue(os.path.isdir(path))

    def test_le_menage_compte_depuis_le_dernier_echange(self):
        path, vieux = self.tache("question"), time.time() - 72 * 3600
        os.utime(path, (vieux, vieux))
        self.assertIn("Gardé : question", self.dire(menage.cmd_menage, "--oui")[1])  # on s'y parlait à l'instant
        self.dernier = vieux
        self.assertIn("Retiré : question", self.dire(menage.cmd_menage, "--oui")[1])
        self.assertFalse(os.path.isdir(path))

    def test_le_menage_retire_ce_qui_est_pose_sur_main(self):
        path = self.tache("t")
        tete = self.commit("fix: le tri", {"b.txt": "b\n"}, cwd=path)
        self.assertIsNone(poser.poser("t", tete)[1])
        vieux = self.dernier = time.time() - 72 * 3600
        os.utime(path, (vieux, vieux))
        self.assertIn("Retiré : t", self.dire(menage.cmd_menage, "--oui")[1])
        self.commit("un travail à garder", {"c.txt": "c\n"}, cwd=self.tache("u"))
        self.assertIn("Gardé : u (pas de PR)", self.dire(menage.cmd_menage, "--oui")[1])


class Routes(test_page.AvecService):
    """Ce que la page demande pour finir une tâche sans PR, et pour les points restés ouverts."""

    def test_finir_une_tache_sans_pr(self):
        dire = lambda route, **corps: self.ask("POST", route, body=json.dumps(corps), Origin=reglages.ORIGIN)  # noqa: E731
        with mock.patch.object(service.poser, "poser", side_effect=lambda *a: (self.calls.append(a), ({"commit": "abc", "conversation": None}, None) if a[1] == TETE else (None, "la branche a changé"))[1]):
            self.assertEqual(dire("poser", tache="route", tete=TETE), (200, {"etat": "posee", "commit": "abc", "conversation": None}))
            self.assertEqual(dire("poser", tache="route"), (400, {"erreur": "la branche a changé"}))
        with mock.patch.object(service.lancer, "run_atboard", side_effect=lambda *a, **k: (self.calls.append(a), (1, "", "atboard : « route » a encore 1 commit(s) non poussé(s)") if a[1] == "route" else (0, "", ""))[1]):
            self.assertEqual(dire("terminer", tache="question")[0], 200)
            code, dit = dire("terminer", tache="route")
            self.assertEqual((code, "non poussé" in dit["erreur"]), (400, True))
            self.assertEqual(dire("terminer", tache="--oui; ls")[0], 400)
        self.assertEqual(self.calls, [("route", TETE), ("route", ""), ("terminer", "question"), ("terminer", "route")])

    def test_toujours_une_pr_le_service_refuse_lui_meme(self):
        with mock.patch.object(reglages, "TOUJOURS_PR", True), mock.patch.object(service.poser, "_git", side_effect=AssertionError("rien ne part")):
            code, dit = self.ask("POST", "poser", body=json.dumps({"tache": "route", "tete": TETE}), Origin=reglages.ORIGIN)
        self.assertEqual((code, "passe toujours par une PR" in dit["erreur"]), (400, True))

    def test_fusionner_malgre_un_point_bloquant(self):
        self.assertEqual(self.post("fusionner", {"pr": 7, "tete": TETE, "regarde": True, "malgre": True}), 200)
        self.assertEqual(self.calls, [("fusionner", 7, TETE, True, None, None, True)])

    def test_les_points_ouverts_sont_au_proprietaire(self):
        with mock.patch.object(donnees, "data_payload", return_value=json.dumps({"points": [{"pr": 7}]}).encode()), mock.patch.object(etat, "constater", return_value={}):
            self.assertEqual((self.ask("GET", "donnees")[1]["points"], "points" in self.ask("GET", "donnees", "autre-admis-0123456789")[1]), ([{"pr": 7}], False))
        with mock.patch.object(service.relectures, "classer", side_effect=lambda *a: self.calls.append(a)):
            for mauvais in ({"pr": 7}, {"pr": True, "points": ["R1"]}, {"pr": 7, "points": ["../x"]}):
                self.assertEqual(self.post("classer", mauvais), 400, mauvais)
            self.assertEqual((self.post("classer", {"pr": 7, "points": ["R1"]}), self.post("classer", {"pr": 7, "points": ["R1"], "annuler": True})), (200, 200))
        self.assertEqual(self.calls, [(7, ["R1"], False), (7, ["R1"], True)])


if __name__ == "__main__":
    unittest.main()
