"""Les tests d'une PR ailleurs que chez GitHub (atboard/ci/, atboard/pr/tests.py) : la copie exacte, l'enveloppe, l'issue, et ce qui est refusé.

Rien n'est lancé par systemd ici : le programme de l'enveloppe tourne pour de vrai, sans elle (`NUE`). Elle-même s'essaie sur la machine jetable de la
CI (tests/installation_reelle.py).

    python3 -m unittest tests.test_passages"""

import contextlib
import io
import os
import subprocess
import tempfile
import time
import unittest
from unittest import mock

from atboard.ci import commande, copie, enveloppe, lieux, passages, passer
from atboard.pr import github, tests as pr_tests
from atboard.socle import commun, depot, modules, reglages, systeme
from tests import aides
from tests.test_pr import regler

NUE = ["python3", "-I", "-c", enveloppe.AMORCE]
AUTRE = "b" * 40


class AvecDepot(unittest.TestCase):
    """Un vrai dépôt de deux commits, un état à soi, et les tests du projet sur cette machine."""

    def setUp(self):
        dossier = tempfile.TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        self.tmp = dossier.name
        for nom in ("projet", "etat", "base"):
            os.mkdir(f"{self.tmp}/{nom}")
        self.main = f"{self.tmp}/projet"
        regler(self, STATE=f"{self.tmp}/etat", TESTS=f"{self.tmp}/etat/tests.json", MAIN=self.main, RELECTURE_TMP=self.tmp, TESTS_COMMANDE=("sh", "verifier.sh"), WT_PREPARER=())
        for objet, nom, valeur in ((enveloppe, "BASE", f"{self.tmp}/base"), (commun, "dire", lambda *_: None)):
            self.poser(objet, nom, valeur)
        self.git("init", "-q", "-b", "main")
        self.git("remote", "add", "origin", "https://jeton@example.org/projet.git")
        self.vieux = self.commit(verifier_sh="echo ancien\n", garde=".gitattributes")
        self.sha = self.commit(verifier_sh="echo neuf\n")
        lieux.choisir(lieux.ICI)

    def poser(self, objet, nom, valeur):
        patch = mock.patch.object(objet, nom, valeur)
        patch.start()
        self.addCleanup(patch.stop)

    def git(self, *args):
        env = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_AUTHOR_NAME": "a", "GIT_AUTHOR_EMAIL": "a@example.org", "GIT_COMMITTER_NAME": "a", "GIT_COMMITTER_EMAIL": "a@example.org"}
        return subprocess.run(["git", "-C", self.main, *args], check=True, capture_output=True, text=True, env=env).stdout.strip()

    def commit(self, verifier_sh, garde=""):
        with open(f"{self.main}/verifier.sh", "w", encoding="utf-8") as f:
            f.write(verifier_sh)
        if garde:
            with open(f"{self.main}/{garde}", "w", encoding="utf-8") as f:
                f.write("verifier.sh export-ignore\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")
        return self.git("rev-parse", "HEAD")

    def pr(self, **plus):
        return aides.pr(**{"number": 7, "title": "t", "url": "https://example.org/pr/7", "headRefName": "tache/tri", "headRefOid": self.sha, **plus})

    def passer(self, script=None, preparer=(), ligne=NUE, **voulue):
        """Fait passer ce script comme le ferait l'unité, l'enveloppe en moins ; (l'issue, le journal)."""
        sha = self.commit(script) if script is not None else self.sha
        passages.ouvrir(sha, pr=7, lieu=lieux.ICI)
        passages.noter(sha, pid=os.getpid(), depart=systeme.depart(os.getpid()))
        rendu = passer.passer(sha, commande.Voulue(("sh", "verifier.sh"), preparer, **voulue), ligne)
        return rendu, passages.lire_journal(sha)


class Copie(AvecDepot):
    def test_le_commit_exact_sans_rien_de_ce_depot(self):
        with open(f"{self.main}/verifier.sh", "w", encoding="utf-8") as f:
            f.write("echo pas commité\n")
        with copie.de(self.vieux) as projet:
            self.assertEqual(sorted(os.listdir(projet)), [".git", ".gitattributes", "verifier.sh"])  # `export-ignore` ne le retire pas
            self.assertEqual(commun.lire(f"{projet}/verifier.sh"), "echo ancien\n")
            tout = "".join(commun.lire(os.path.join(ici, nom)) for ici, _, noms in os.walk(f"{projet}/.git") for nom in noms if not ici.endswith("objects"))
            self.assertNotIn("jeton", tout)
            self.assertNotIn(self.main, tout)
            self.assertFalse(os.path.exists(f"{projet}/.git/hooks"))
        self.assertFalse(os.path.exists(projet))

    def test_un_commit_inconnu_ne_part_pas(self):
        with self.assertRaises(RuntimeError), copie.de(AUTRE):
            pass
        self.assertEqual(sorted(os.listdir(self.tmp)), ["base", "etat", "projet"])


class Issue(AvecDepot):
    def test_reussi(self):
        rendu, journal = self.passer("pwd; ls; git log --oneline | wc -l; echo fini\n")
        self.assertEqual((rendu["etat"], rendu["code"], rendu["dit"]), (passages.REUSSI, 0, ""))
        self.assertIn("verifier.sh\n1\nfini\n", journal)
        self.assertIn(f"{self.tmp}/base/tests-", journal)
        vu = passages.lire(self.git("rev-parse", "HEAD"))
        self.assertEqual((vu["etat"], vu["phase"]), (passages.EN_COURS, "tests"))  # l'issue, c'est l'unité qui l'écrit
        self.assertGreater(vu["debut"], 0)

    def test_echoue(self):
        for script, code, dit in (("echo rate >&2; exit 3\n", 3, "code 3"), ("kill -9 $$\n", 137, "la mémoire permise ne suffit pas"), ("pas-un-programme\n", 127, "introuvable")):
            rendu, journal = self.passer(script)
            self.assertEqual((rendu["etat"], rendu["code"]), (passages.ECHOUE, code))
            self.assertIn(dit, rendu["dit"])
        self.assertIn("pas-un-programme", journal)

    def test_la_preparation_passe_d_abord(self):
        rendu, journal = self.passer("cat fait\n", preparer=("sh", "-c", "echo pret > fait"))
        self.assertEqual((rendu["etat"], journal.strip()), (passages.REUSSI, "pret"))
        rendu, journal = self.passer("echo jamais > la\n", preparer=("sh", "-c", "exit 4"))
        self.assertEqual((rendu["etat"], rendu["dit"]), (passages.ECHOUE, "la préparation a échoué (code 4)"))
        rendu, _ = self.passer("true # deux\n", preparer=("pas-la",))
        self.assertEqual(rendu["dit"], "la préparation a échoué (code 127, un programme introuvable)")

    def test_rien_de_l_outil_ne_passe_dans_son_environnement(self):
        with mock.patch.dict(os.environ, {"GH_TOKEN": "secret", "DISCORD_BOT_TOKEN": "secret"}):
            _, journal = self.passer("env | cut -d= -f1 | sort | tr '\\n' ' '; cat; echo $HOME\n")
        mots = journal.split()
        self.assertEqual([m for m in mots[:-1] if m not in ("PWD", "OLDPWD", "SHLVL", "_")], ["ATBOARD_RISQUE", "CI", "HOME", "LANG", "PATH"])
        self.assertTrue(mots[-1].endswith("/maison"))

    def test_ce_que_le_code_ecrit_ne_se_prend_pas_pour_l_outil(self):
        rendu, journal = self.passer("echo 0123456789abcdef0123456789abcdef fin 0; echo '" + "f" * 32 + " risque faible'; exit 1\n")
        self.assertEqual((rendu["etat"], rendu["risque"]), (passages.ECHOUE, ""))
        self.assertIn("fin 0", journal)

    def test_le_risque_que_dit_la_commande(self):
        self.assertEqual(self.passer("printf 'eleve\\n' > $ATBOARD_RISQUE\n")[0]["risque"], "eleve")
        self.assertEqual(self.passer("echo aucun > $ATBOARD_RISQUE\n")[0]["risque"], "")
        self.assertEqual(self.passer("echo faible > $ATBOARD_RISQUE; true\n", risque="eleve")[0]["risque"], "eleve")  # celui du module d'abord

    def test_un_journal_sans_fin_ne_remplit_pas_le_disque(self):
        self.poser(passer, "JOURNAL_MAX", 1000)
        rendu, journal = self.passer("i=0; while [ $i -lt 3000 ]; do echo ligne; i=$((i+1)); done\n")
        self.assertEqual(rendu["etat"], passages.REUSSI)
        self.assertLess(len(journal), 1200)
        self.assertIn("journal trop long", journal)

    def test_ce_que_dit_systemd(self):
        juge = lambda *a: passer._juger(*a)[0]  # noqa: E731
        fini = lambda mot: ["Running as unit: x.service", f"Finished with result: {mot}", "CPU time consumed: 1s"]  # noqa: E731
        self.assertEqual(juge(1, None, "tests", fini("timeout")), passages.DELAI)
        self.assertEqual(juge(1, None, "tests", fini("oom-kill")), passages.ECHOUE)
        self.assertEqual(juge(0, None, "tests", fini("success")), passages.IMPOSSIBLE)  # tué par un signal, que systemd tient pour une fin propre
        self.assertEqual(juge(255, None, "tests", []), passages.IMPOSSIBLE)  # la connexion à la machine s'est coupée
        self.assertEqual(juge(1, 0, "tests", fini("exit-code")), passages.ECHOUE)
        self.assertEqual(passer._juger(1, None, "", ["Failed to start transient service unit: Access denied"]), (passages.IMPOSSIBLE, "rien n'a tourné : Failed to start transient service unit: Access denied"))
        self.assertEqual(self.passer("true # trois\n", ligne=["false"])[0]["etat"], passages.IMPOSSIBLE)


class Enveloppe(AvecDepot):
    def options(self, **reglages_):
        regler(self, **reglages_)
        ligne = enveloppe.argv("atboard-tests-env-1", "atboard-tests-1.service")
        return ligne, [ligne[i + 1] for i, x in enumerate(ligne) if x == "-p"]

    def test_ce_qui_l_isole(self):
        ligne, options = self.options(CONFIG="/etc/atboard/projet.toml", WT_RACINES=("/srv/projet-worktrees",))
        for voulue in ("DynamicUser=yes", "ProtectHome=tmpfs", "ProtectSystem=strict", "PrivateTmp=yes", "NoNewPrivileges=yes", "CapabilityBoundingSet=", "MemoryMax=2G", "RuntimeMaxSec=1800",
                       "BindsTo=atboard-tests-1.service", f"InaccessiblePaths=-{self.main}", f"InaccessiblePaths=-{reglages.STATE}", "InaccessiblePaths=-/etc/atboard", "InaccessiblePaths=-/srv/projet-worktrees"):  # fmt: skip
            self.assertIn(voulue, options)
        self.assertNotIn("PrivateNetwork=yes", options)
        self.assertEqual(ligne[-4:], NUE)
        self.assertFalse([x for x in ligne if x.startswith("--setenv")])
        self.assertIn("PrivateNetwork=yes", self.options(TESTS_RESEAU=False)[1])

    def test_un_outil_range_chez_un_compte_se_montre_seul(self):
        _, options = self.options(WT_PREPARER_PATH="/root/.nvm/v22/bin:/opt/py/bin:/root:/home/a/../b/bin")
        self.assertEqual([x for x in options if x.startswith("BindReadOnly")], ["BindReadOnlyPaths=-/root/.nvm/v22/bin", "BindReadOnlyPaths=-/root/.nvm/v22/lib", "BindReadOnlyPaths=-/home/b/bin", "BindReadOnlyPaths=-/home/b/lib"])

    def test_des_reglages_a_la_racine_ne_cachent_pas_la_machine(self):
        _, options = self.options(CONFIG="/etc/projet.toml")
        self.assertNotIn("InaccessiblePaths=-/etc", options)


class Commande(AvecDepot):
    def module(self, dit):
        modules._branches["tests"].append(lambda commit, fichiers: dit)
        self.addCleanup(modules._branches["tests"].clear)

    def test_le_module_passe_devant_le_reglage(self):
        regler(self, WT_PREPARER=("npm", "ci"))
        self.assertEqual(commande.pour(self.sha, []), (("sh", "verifier.sh"), ("npm", "ci"), ""))
        self.module({"commande": ["make", "test"], "preparer": [], "risque": "eleve"})
        self.assertEqual(commande.pour(self.sha, []), (("make", "test"), (), "eleve"))

    def test_ce_qu_un_module_dit_de_travers_ne_compte_pas(self):
        self.module({"commande": "make test", "risque": "enorme"})
        self.assertEqual(commande.pour(self.sha, None), (("sh", "verifier.sh"), (), ""))

    def test_la_commande_a_ecrire(self):
        def avec(**fichiers):
            for nom, texte in fichiers.items():
                with open(f"{self.main}/{nom.replace('__', '.')}", "w", encoding="utf-8") as f:
                    f.write(texte)
            return commande.conseil()

        self.assertEqual(avec(), ["./tests.sh"])
        self.assertEqual(avec(Cargo__toml=""), ["cargo", "test"])
        self.assertEqual(avec(Makefile="tout: test\ntest: a\n"), ["make", "test"])
        self.assertEqual(avec(package__json="{"), ["make", "test"])
        self.assertEqual(avec(package__json='{"scripts": {"test": "vitest"}}'), ["npm", "run", "test"])
        self.assertEqual(commande.a_ecrire(), '[tests]\ncommande = ["npm", "run", "test"]')


class Lancer(AvecDepot):
    def setUp(self):
        super().setUp()
        self.partis, self.coupes = [], []
        self.poser(passer, "demarrer", lambda *a: self.partis.append(a))
        self.poser(passer, "couper", self.coupes.append)
        self.vue = self.pr()
        self.poser(depot, "gh", lambda *a, **k: self.vue)
        self.poser(github, "pr_files", lambda oid: ["app/a.py"])

    def unite(self):
        """Ce que fait l'unité, l'enveloppe en moins."""
        with mock.patch.object(passer, "_ici", lambda sha, quoi: NUE), contextlib.redirect_stderr(io.StringIO()):
            return pr_tests.cmd_tests_passer(["7", self.sha])

    def test_du_depart_a_l_issue(self):
        pr_tests.lancer(self.vue)
        self.assertEqual(self.partis, [(self.sha, "tests-passer", "7", self.sha)])
        self.assertEqual(pr_tests.etat(self.vue)["etat"], passages.ATTEND)
        self.assertRaisesRegex(ValueError, "tournent déjà", pr_tests.lancer, self.vue)
        self.unite()
        vu = pr_tests.etat(self.vue)
        self.assertEqual((vu["etat"], vu["commande"], vu["lieu"], vu["pr"]), (passages.REUSSI, "sh verifier.sh", lieux.ICI, 7))
        self.assertGreaterEqual(vu["fin"], vu["debut"])
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):  # l'unité ne se rejoue pas à la main
            pr_tests.cmd_tests_passer(["7", self.sha])
        self.assertEqual(pr_tests.etat(self.pr(headRefOid=AUTRE)), {})  # un commit neuf n'a rien
        lieux.choisir(lieux.GITHUB)
        self.assertEqual(pr_tests.etat(self.vue), {})  # ce qu'un lieu a dit ne vaut pas pour un autre

    def test_jamais_pour_un_fork(self):
        for plus, dit in (({"isCrossRepository": True}, "fork"), ({"state": "CLOSED"}, "plus ouverte")):
            self.assertRaisesRegex(ValueError, dit, pr_tests.lancer, self.pr(**plus))
        self.assertEqual(self.partis, [])
        pr_tests.lancer(self.vue)
        self.vue = self.pr(isCrossRepository=True)  # l'unité le redemande à GitHub avant de rien lancer
        with mock.patch.object(passer, "passer") as passe:
            self.unite()
        passe.assert_not_called()
        self.assertEqual((passages.lire(self.sha)["etat"], "fork" in passages.lire(self.sha)["dit"]), (passages.IMPOSSIBLE, True))

    def test_une_version_depassee_ou_un_github_muet_n_en_lance_aucun(self):
        for vue, dit in ((self.pr(), "plus récente"), (None, "ne répond pas")):
            self.vue = self.pr()
            pr_tests.lancer(self.vue)
            self.vue = vue and {**vue, "headRefOid": AUTRE}
            self.unite()
            self.assertEqual((passages.lire(self.sha)["etat"], dit in passages.lire(self.sha)["dit"]), (passages.IMPOSSIBLE, True))

    def test_sans_commande_la_carte_le_dit(self):
        regler(self, TESTS_COMMANDE=())
        self.assertRaisesRegex(ValueError, "quelle commande", pr_tests.lancer, self.vue)
        self.assertEqual((self.partis, pr_tests.etat(self.vue)["etat"]), ([], passages.IMPOSSIBLE))
        self.assertEqual(pr_tests.tenir([self.vue]), [])  # noté : le suivi ne recommence pas à chaque tour

    def test_arreter(self):
        pr_tests.lancer(self.vue)
        self.assertTrue(pr_tests.arreter(self.sha))
        self.assertEqual((self.coupes, pr_tests.etat(self.vue)["etat"]), ([self.sha], passages.ARRETE))
        passages.noter(self.sha, etat=passages.REUSSI)  # l'unité, en finissant, ne le contredit pas
        self.assertEqual(pr_tests.etat(self.vue)["etat"], passages.ARRETE)
        self.assertFalse(pr_tests.arreter(self.sha))
        pr_tests.lancer(self.vue)  # et ils se relancent
        self.assertEqual(pr_tests.etat(self.vue)["etat"], passages.ATTEND)

    def test_le_tour_du_suivi(self):
        self.assertEqual(pr_tests.tenir([self.pr(isDraft=True)]), [])
        self.assertEqual([pr_tests.tenir([self.vue]) for _ in range(2)], [[7], []])
        neuve = self.pr(headRefOid=AUTRE)
        pr_tests.tenir([neuve], lues=time.time() - 60)  # ces PR ont été lues avant qu'il parte : elles ne connaissent pas encore sa version
        self.assertEqual(self.coupes, [])
        passages.noter(AUTRE, etat=passages.REUSSI)
        pr_tests.tenir([neuve])
        self.assertEqual((self.coupes, passages.lire(self.sha)["dit"]), ([self.sha], "une version plus récente est arrivée"))
        lieux.choisir(lieux.GITHUB)
        self.assertEqual(pr_tests.tenir([self.pr(headRefOid="c" * 40)]), [])

    def test_un_programme_disparu_ne_tourne_pas_pour_toujours(self):
        pr_tests.lancer(self.vue)
        passages.noter(self.sha, pid=os.getpid(), depart="pas le même")
        self.assertEqual(pr_tests.etat(self.vue)["etat"], passages.IMPOSSIBLE)
        pr_tests.lancer(self.vue)
        with mock.patch.object(passages.time, "time", lambda: 9e9):  # son unité ne s'est jamais annoncée
            self.assertEqual(passages.lire(self.sha)["etat"], passages.IMPOSSIBLE)

    def test_les_vieux_passages_s_en_vont(self):
        self.poser(passages, "GARDES", 2)
        for n, sha in enumerate(("1" * 40, "2" * 40, "3" * 40)):
            passages.ouvrir(sha, lieu=lieux.ICI)
            os.utime(f"{passages.dossier()}/{sha}.json", (n, n))
        passages.ouvrir(self.sha, lieu=lieux.ICI)
        self.assertEqual({x for x in os.listdir(passages.dossier()) if x.endswith(".json")}, {f"{'3' * 40}.json", f"{self.sha}.json"})
        self.assertEqual(oct(os.stat(passages._fichier(self.sha)).st_mode)[-3:], "600")

    def test_la_commande_de_l_outil(self):
        def dire(*args):
            sortie = io.StringIO()
            with contextlib.redirect_stdout(sortie), contextlib.redirect_stderr(sortie):
                try:
                    code = pr_tests.cmd_tests(list(args))
                except SystemExit as exc:
                    code = exc.code
            return code, sortie.getvalue()

        self.assertIn("aucun n'a encore tourné sur cette version", dire("7")[1])
        self.assertEqual(dire("7", "--lancer"), (0, "PR #7 : les tests partent sur cette machine.\n"))
        self.unite()
        self.assertEqual(dire("#7"), (0, "PR #7 : les tests de cette version ont réussi sur cette machine (`sh verifier.sh`).\n"))
        self.assertEqual(dire("7", "--journal")[1].strip(), "neuf")
        self.assertIn("rien ne tournait", dire("7", "--arreter")[1])
        self.assertEqual((dire("sept")[0], dire("7", "--reussi")[0]), (2, 2))
        lieux.choisir(lieux.GITHUB)
        self.assertEqual((dire("7", "--lancer")[0], "chez GitHub" in dire("7")[1]), (1, True))


if __name__ == "__main__":
    unittest.main()
