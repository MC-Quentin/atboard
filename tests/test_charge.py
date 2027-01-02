"""La charge que porte la machine (`[charge]`) : combien de sessions, combien de traitements lourds, et quand elle peine.

    python3 -m unittest tests.test_charge

De vraies commandes passent derrière un vrai verrou, dans un dossier à elles ; aucune session d'agent n'est ouverte."""

import contextlib
import fcntl
import io
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from atboard import conversations
from atboard.machine import autres, lourdes, mesure, passage, processus, rattachement, service, termines
from atboard.pr import suivi
from atboard.socle import commun, depot, reglages
from atboard.outil import projets
from atboard.taches import lancement, place, registre
from installation import installer, machine, rendre, retirer, verifier
from installation.prerequis import ATTENTION, OK
from tests import OUTIL
from tests.faux_machine import NODE, proc, table

REGLAGES = """prefixe = "charge"
[projet]
depot = "{ici}/depot"
[chemins]
verrou = "{ici}/lourd.lock"
etat = "{ici}/etat"
[charge]
lourds = {lourds}
reserve = {reserve}
"""
ENORME = 900_000  # Mo


class Seuils(unittest.TestCase):
    def etat(self, some=0, full=0, full10=0, cpu=0, dispo=4000, total=8000, **regles):
        with contextlib.ExitStack() as pile:
            for nom, valeur in regles.items():
                pile.enter_context(mock.patch.object(reglages, nom, valeur))
            return mesure.etat_machine({"some": {"avg60": some}, "full": {"avg10": full10, "avg60": full}}, {"some": {"avg60": cpu}, "full": {}}, dispo, False, total)

    def test_la_memoire_libre_suit_la_taille_de_la_machine(self):
        self.assertEqual((self.etat(dispo=3000, total=16000), self.etat(dispo=1900, total=16000)), (("calme", None), ("chargee", "memoire")))
        self.assertEqual(self.etat(dispo=600, total=4000), ("calme", None))  # une petite machine n'est pas chargée de naissance
        self.assertEqual(self.etat(dispo=600, total=4000, ALERTE_LIBRE=1000), ("chargee", "memoire"))
        self.assertEqual(self.etat(dispo=1900, total=16000, ALERTE_LIBRE=500), ("calme", None))

    def test_chaque_seuil_est_un_reglage(self):
        for mesures, regle, etat in (({"some": 9}, {"ALERTE_ATTENTE": 10}, "calme"), ({"some": 3}, {"ALERTE_ATTENTE": 2}, "chargee"), ({"cpu": 70}, {"ALERTE_PROCESSEUR": 80}, "calme"),
                                     ({"cpu": 30}, {"ALERTE_PROCESSEUR": 25}, "chargee"), ({"full": 12}, {"ALERTE_BLOCAGE": 10}, "saturee"), ({"full10": 60}, {"ALERTE_BLOCAGE": 40}, "calme")):  # fmt: skip
            self.assertEqual(self.etat(**mesures, **regle)[0], etat, (mesures, regle))

    def test_un_gros_programme_se_montre_a_partir_du_reglage(self):
        procs = table(proc(5, 1, "python3", "scripts/calcul.py", mo=600))
        with mock.patch.object(rattachement, "appartenance", lambda path=None, branche=None: {"tache": path}), mock.patch.object(rattachement, "dossier", lambda *a: None):
            self.assertEqual([x["nom"] for x in autres.hors_verrou(*procs, set())], ["calcul.py"])
            with mock.patch.object(reglages, "GROS", 900):
                self.assertEqual(autres.hors_verrou(*procs, set()), [])


class Programmes(unittest.TestCase):
    def vu(self, *argv):
        return processus.outil(*processus.programme(list(argv)))

    def test_quel_que_soit_le_langage_du_projet(self):
        for attendu, *argv in (
            ("tests", "python3", "-m", "pytest", "-q"), ("tests", "/srv/projet/.venv/bin/python3.12", "/srv/projet/.venv/bin/pytest"), ("tests", "python3", "-m", "unittest", "discover"),
            ("types", "/usr/bin/python3", "/usr/local/bin/mypy", "src"), ("lint", "ruff", "check", "."), ("tests", "cargo", "test", "--workspace"), ("types", "cargo", "check"),
            ("lint", "cargo", "clippy"), ("build", "go", "build", "./..."), ("tests", "go", "test", "./..."), ("tests", "make", "-j4", "test"), ("build", "/w/gradlew", "assemble"),
            ("tests", "mvn", "test"), ("tests", "dotnet", "test"), ("dependances", "pip", "install", "-r", "x.txt"), ("dependances", "uv", "sync"), ("dependances", "composer", "install"),
            ("tests", "pnpm", "test"), ("build", "yarn", "build"), ("build", "pnpm", "run", "build:site"), ("build", NODE, "/w/node_modules/next/dist/bin/next", "build"), ("tests", "phpunit"),
            ("serveur", NODE, "/w/node_modules/next/dist/bin/next", "dev"), ("tests", NODE, "/w/node_modules/jest/bin/jest.js"), ("tests", "npx", "playwright", "test"),
        ):  # fmt: skip
            self.assertEqual((self.vu(*argv) or [None])[0], attendu, argv)

    def test_ce_qui_ne_pese_pas_n_est_pas_nomme(self):
        for argv in (("make", "propre"), ("cargo", "--version"), ("go", "env"), ("pip", "list"), ("yarn", "run", "dev"), ("ng", "generate", "component"), ("make",)):
            self.assertIsNone(self.vu(*argv), argv)

    def test_le_projet_dit_les_siens(self):
        self.assertIsNone(self.vu("bazel", "build", "//..."))
        with mock.patch.object(reglages, "PROGRAMMES_LOURDS", {"bazel": "build : tout", "calcul.py": "Calcul de nuit", "make": "tests"}):
            self.assertEqual([self.vu("bazel", "build", "//..."), self.vu("python3", "scripts/calcul.py"), self.vu("make", "propre")],
                             [("build", "Build · tout"), ("autre", "Calcul de nuit"), ("tests", "Tests")])  # fmt: skip


class Libelle(unittest.TestCase):
    def test_ce_que_la_page_dira(self):
        for argv, attendu in (
            (["npm", "test"], ("tests", ["npm", "test"])), (["--quoi", "tests : site", "make"], ("tests : site", ["make"])), (["--quoi=Le calcul", "--", "x", "-v"], ("Le calcul", ["x", "-v"])),
            (["scripts/calcul.py", "--cle", "secret"], ("calcul.py", ["scripts/calcul.py", "--cle", "secret"])), ([], ("", [])), (["--quoi", "x"], ("x", [])),
        ):  # fmt: skip
            self.assertEqual(lourdes.dite(argv), attendu, argv)

    def test_ce_qu_elle_dit_de_sa_memoire_et_de_sa_duree(self):
        for argv, attendu in (
            (["npm", "test"], ("tests", 0, False)), (["--memoire", "1500", "npm", "test"], ("tests", 1500, False)), (["--court", "--memoire=2G", "--quoi", "types : app", "--", "tsc"], ("types : app", 2048, True)),
            (["--quoi", "x", "--memoire", "700 Mo", "--court", "y", "--court"], ("x", 700, True)), (["--memoire", "beaucoup", "x"], ("x", None, False)), (["--memoire"], ("", None, False)),
            (["x", "--memoire", "9"], ("x", 0, False)),
        ):  # fmt: skip
            dit = lourdes.demande(argv)
            self.assertEqual((dit.quoi, dit.memoire, dit.court), attendu, argv)

    # /traitements.json se lit sans session, et le journal garde ce libellé : ni une variable, ni un argument, ni le texte donné à un interpréteur.
    SECRETS = {
        "construire": (["env", "JETON=secret", "./construire", "secret"], ["/usr/bin/env", "-i", "JETON=secret", "/x/construire"], ["env", "-u", "secret", "construire"],
                       ["nice", "-n", "10", "/x/construire", "secret"], ["nice", "-n10", "construire"], ["timeout", "-k", "5", "10m", "construire", "secret"], ["timeout", "-s", "secret", "9", "construire"],
                       ["bash", "-eu", "./construire", "secret"], ["bash", "-o", "secret", "construire"], ["python3", "-m", "construire", "secret"], ["python3", "-Imconstruire", "secret"],
                       ["node", "-r", "secret", "/x/node_modules/construire/bin.js"], ["construire --jeton secret"]),
        "bash": (["bash", "-c", "deployer --jeton secret"], ["bash", "-lc", "deployer --jeton secret"], ["bash", "-euo", "pipefail", "-c", "x secret"], ["bash", "-lc", "deployer --dans /srv/secret"],
                 ["bash", "-s", "secret"], ["bash", "-es", "--", "secret"], ["bash", "--rcfile", "x", "-c", "secret"], ["bash", "+x", "-c", "x secret"], ["env", "A=b", "bash", "-lc", "x secret"],
                 ["nice", "-n", "10", "bash", "-xec", "x secret"], ["timeout", "10m", "bash", "-lc", "x secret"], ["bash", "JETON=secret"], ["bash", "x secret", "y"]),
        "python3": (["python3", "-Ic", "jeton='secret'"], ["python3", "-W", "ignore", "-Bc", "x secret"], ["python3", "-", "secret"]),
        "node": (["node", "-pe", "'secret'"], ["node", "--eval=x", "secret"], ["node", "--no-warnings", "--print", "secret"]),
        "Tâche lourde": (["env", "JETON=secret"], ["env", "-S", "JETON=secret x"], ["env", "-iS", "x secret", "y"], ["env", "--split-string=x secret", "secret"], ["x --jeton /a/secret", "y"],
                         ["--jeton", "secret"]),
    }  # fmt: skip

    def test_jamais_la_ligne_de_commande(self):
        for attendu, lignes in self.SECRETS.items():
            for argv in lignes:
                self.assertEqual(lourdes.dite(argv)[0], attendu, argv)

    def test_ni_pendant_l_attente(self):
        """Qui attend n'a rien annoncé : la page lit sa ligne de commande, celle que `flock` lancera comprise."""
        with mock.patch.object(lourdes, "_table", lambda verrou: ([], [9] if verrou == reglages.VERROU else [])), \
                mock.patch.object(rattachement, "appartenance", lambda *a, **k: {}), mock.patch.object(rattachement, "dossier", lambda *a: None):  # fmt: skip
            attend = lambda *argv: lourdes.en_attente(*table(proc(9, 1, *argv)), set())[0]["nom"]  # noqa: E731
            for attendu, lignes in self.SECRETS.items():
                for argv in lignes:
                    self.assertEqual(attend("python3", "/usr/local/bin/atboard", "lourd", *argv), attendu, argv)
                    self.assertEqual(attend("flock", reglages.VERROU, *argv), "flock" if attendu == "Tâche lourde" else attendu, argv)
            for texte, attendu in (("JETON='un mot secret' ./construire", "construire"), ("JETON='un mot secret", "flock"), ("env CI=1 npx vitest", "Tests")):
                self.assertEqual(attend("flock", reglages.VERROU, "-c", texte), attendu, texte)


class Passer(unittest.TestCase):
    """`atboard lourd`, lancé pour de vrai."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ici = os.path.realpath(tmp.name)
        for dossier in ("depot", "etat"):
            os.mkdir(f"{self.ici}/{dossier}")
        for nom, valeur in (("VERROU", f"{self.ici}/lourd.lock"), ("DETENTEUR", f"{self.ici}/lourd.holder"), ("TRAITEMENTS", f"{self.ici}/etat/traitements.jsonl"), ("MAIN", f"{self.ici}/depot")):
            patch = mock.patch.object(reglages, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)
        self.regler(1)

    def regler(self, lourds, reserve=0):
        """`reserve` : 0, ce que cette machine-ci a de libre ne change aucun essai ; `ENORME`, il n'y en a jamais assez."""
        with open(f"{self.ici}/r.toml", "w", encoding="utf-8") as f:
            f.write(REGLAGES.format(ici=self.ici, lourds=lourds, reserve=reserve))
        patch = mock.patch.object(reglages, "LOURDS", lourds)
        patch.start()
        self.addCleanup(patch.stop)

    def lancer(self, *argv, **options):
        env = {k: v for k, v in os.environ.items() if k not in ("HEAVY_LOCK", passage.DEDANS)}
        p = subprocess.Popen([sys.executable, f"{OUTIL}/bin/atboard", "lourd", *argv], env={**env, "ATBOARD_CONFIG": f"{self.ici}/r.toml", "ATBOARD_COMPTES": ""},
                             **{"cwd": f"{self.ici}/depot", "stdout": subprocess.PIPE, "stderr": subprocess.PIPE, "text": True, **options})  # fmt: skip
        self.addCleanup(lambda: (p.kill(), p.wait(), p.stdout.close(), p.stderr.close()))
        return p

    def attendre(self, essai, delai=10):
        fin = time.monotonic() + delai
        while not (vu := essai()) and time.monotonic() < fin:
            time.sleep(0.05)
        return vu

    def releve(self):
        procs = processus.processus()
        fils = processus.enfants(procs)
        tiennent, pris = lourdes.taches_lourdes(procs, fils)
        return sorted(x["nom"] for x in tiennent), [x["nom"] for x in lourdes.en_attente(procs, fils, pris)]

    def finis(self):
        return [(x["genre"], x["nom"], x["resultat"]) for x in termines.lire_finis()]

    def test_sa_sortie_son_code_et_sa_ligne_au_journal(self):
        p = self.lancer("--quoi", "tests : site", "sh", "-c", "pwd; exit 3")
        sortie, erreur = p.communicate(timeout=20)
        self.assertEqual((p.returncode, sortie, erreur), (3, f"{self.ici}/depot\n", ""))
        self.assertEqual(self.finis(), [("tests", "Tests · site", "echec")])
        (ligne,) = [json.loads(x) for x in commun.lire(reglages.TRAITEMENTS).splitlines()]
        self.assertEqual((ligne["pid"], ligne["dossier"], ligne["code"]), (p.pid, f"{self.ici}/depot", 3))
        absente = self.lancer("absente-de-partout")
        self.assertEqual((absente.communicate(timeout=20)[1], absente.returncode), ("absente-de-partout : No such file or directory\n", 127))
        self.assertEqual((self.lancer("--aide").wait(20), self.lancer().wait(20)), (2, 2))

    def test_le_texte_donne_a_un_shell_ne_s_ecrit_nulle_part(self):
        p = self.lancer("bash", "-lc", f"cat {reglages.DETENTEUR} # --jeton secret")
        self.assertEqual((p.communicate(timeout=20)[0].split("\t")[2], p.returncode), ("bash\n", 0))  # ce que lit la page pendant qu'elle tourne
        self.assertEqual(json.loads(commun.lire(reglages.TRAITEMENTS))["quoi"], "bash")

    def test_une_a_la_fois_puis_deux(self):
        """Ce que le réglage promet, sur de vrais processus : jamais plus à la fois, et tous passent."""
        for lourds in (1, 2):
            with self.subTest(lourds=lourds):
                self.regler(lourds)
                journal = f"{self.ici}/{lourds}.txt"
                quatre = [self.lancer("--quoi", f"essai {lourds}", "sh", "-c", f"echo + >> {journal}; sleep 0.5; echo - >> {journal}") for _ in range(4)]
                self.assertEqual([p.wait(30) for p in quatre], [0] * 4)
                ici, plus = 0, 0
                for signe in commun.lire(journal).split():
                    ici += 1 if signe == "+" else -1
                    plus = max(plus, ici)
                self.assertEqual(plus, lourds)

    def test_la_page_voit_qui_passe_et_qui_attend(self):
        self.regler(2)
        passent = [self.lancer("--quoi", f"build : {n}", "sleep", "20") for n in (1, 2)]
        self.assertTrue(self.attendre(lambda: len(self.releve()[0]) == 2))
        attendent = []
        for n in (3, 4):  # l'un cherche une place, l'autre attend derrière lui : la page montre les deux
            attendent.append(self.lancer("--quoi", f"tests : {n}", "true"))
            self.assertTrue(self.attendre(lambda: len(self.releve()[1]) == len(attendent)))
        self.assertEqual(self.releve(), (["Build · 1", "Build · 2"], ["Tests · 3", "Tests · 4"]))
        self.assertIn("En attente de son tour, 2 à la fois ici : Build · ", attendent[0].stderr.readline())
        passent[1].send_signal(signal.SIGTERM)  # la seconde place se libère : la file avance sans attendre la première
        self.assertEqual([p.wait(20) for p in (passent[1], *attendent)], [143, 0, 0])
        self.assertEqual(self.releve(), (["Build · 1"], []))
        self.assertEqual(self.finis()[-1], ("build", "Build · 2", "coupe"))

    def test_un_script_qui_ne_connait_que_la_premiere_place(self):
        """Le protocole d'avant, suivi à la lettre par un script du projet, tient toujours : il attend la première."""
        self.regler(2)
        script = self.lancer("--quoi", "build : 1", "sleep", "20")
        self.assertTrue(self.attendre(lambda: self.releve()[0]))
        attend = subprocess.Popen(["flock", reglages.VERROU, "npm", "test"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: (attend.kill(), attend.wait()))
        self.assertTrue(self.attendre(lambda: self.releve()[1]))
        self.assertEqual(self.releve(), (["Build · 1"], ["Tests"]))
        self.assertIsNone(script.poll())

    def test_celui_d_un_autre_projet_n_est_pas_mis_au_compte_de_celui_ci(self):
        """La file est à toute la machine : ce qui y passe d'ailleurs se montre, sans que la branche principale d'ici semble y travailler."""
        ici, ailleurs = f"{self.ici}/depot", f"{self.ici}/etat"  # l'arbre principal de ce projet ; un dossier qui n'est pas à lui
        for dossier, branche in ((ici, "main"), (ailleurs, None)):
            with self.subTest(dossier=dossier), mock.patch.object(rattachement, "branche_de", lambda path: "main"):
                # Le verrou est visible avant le lancement du fils. Arrêté à cet instant, le parent sort avec 143 sans rien avoir à noter.
                tient = self.lancer("--quoi", "build : le site", "sh", "-c", "echo prêt; exec sleep 20", cwd=dossier)
                self.assertEqual(tient.stdout.readline(), "prêt\n")
                self.assertTrue(self.attendre(lambda: self.releve()[0]))
                attend = self.lancer("--quoi", "tests : api", "true", cwd=dossier)
                self.assertTrue(self.attendre(lambda: self.releve()[1]))
                procs = processus.processus()
                fils = processus.enfants(procs)
                (un,), pris = lourdes.taches_lourdes(procs, fils)
                self.assertEqual([(x["nom"], x["branche"]) for x in (un, *lourdes.en_attente(procs, fils, pris))], [("Build · le site", branche), ("Tests · api", branche)])
                tient.send_signal(signal.SIGTERM)
                self.assertEqual([p.wait(20) for p in (tient, attend)], [143, 0])
                finis = termines.lire_finis()[:2]
                self.assertEqual([x["pid"] for x in finis], [attend.pid, tient.pid])
                self.assertEqual([x["dossier"] for x in finis], [dossier if branche else None] * 2)

    def test_qui_arrive_ne_passe_pas_devant_qui_attend(self):
        """Une place s'est libérée, et celui qui cherche ne l'a pas encore vue : la commande qui arrive attend derrière lui."""
        self.regler(2)
        with open(lourdes.file_d_attente(), "w") as file:
            fcntl.flock(file, fcntl.LOCK_EX)  # il tient la file, et regarde les places une fois par seconde
            arrive = self.lancer("true")
            self.assertIn("En attente de son tour, 2 à la fois ici", arrive.stderr.readline())
            self.assertTrue(self.attendre(lambda: "true" in self.releve()[1]))
            self.assertIsNone(arrive.poll())
        self.assertEqual(arrive.wait(20), 0)
        self.assertEqual(self.lancer("true").communicate(timeout=20), ("", ""))  # rien devant elle : elle passe sans rien dire

    def occuper(self, *quoi):
        """Une commande longue par nom, qui tient sa place."""
        longues = []
        for nom in quoi:
            longues.append(self.lancer("--quoi", nom, "sleep", "30"))
            self.assertTrue(self.attendre(lambda: len(self.releve()[0]) == len(longues)))
        return longues

    def test_la_seconde_place_attend_la_memoire(self):
        self.regler(2, ENORME)
        (longue,) = self.occuper("build : 1")  # la première place ne regarde rien, même sans mémoire
        attend, derriere = self.lancer("--quoi", "tests : 2", "true"), None
        dit = attend.stderr.readline()
        self.assertRegex(dit, rf"^Une place est libre, mais pas la mémoire : \d+ Mo disponibles, et il en faut {ENORME}\. Elle partira dès qu'il y en aura assez, ou quand la première")
        self.assertEqual(self.releve(), (["Build · 1"], ["Tests · 2"]))
        derriere = self.lancer("--quoi", "tests : 3", "true")
        self.assertIn("En attente de son tour, 2 à la fois ici : Build · 1", derriere.stderr.readline())
        longue.send_signal(signal.SIGTERM)  # plus personne au travail : elles passent, l'une après l'autre
        self.assertEqual([p.wait(20) for p in (longue, attend, derriere)], [143, 0, 0])

    def test_l_estimation_de_la_commande(self):
        self.regler(2)
        self.occuper("build : 1")
        self.assertEqual(self.lancer("--memoire", "1", "true").wait(20), 0)  # assez : elle passe à côté
        attend = self.lancer("--memoire", f"{ENORME}", "true")
        self.assertIn(f"et il en faut {ENORME}.", attend.stderr.readline())
        self.assertEqual(self.lancer("--memoire", "beaucoup", "true").wait(20), 2)

    def test_ce_que_l_autre_a_annonce_et_pas_encore_pris(self):
        """Deux suites lancées ensemble : la première n'a encore rien pris, la mémoire a l'air libre."""
        self.regler(2)
        premiere = self.lancer("--memoire", f"{ENORME}", "--quoi", "tests : 1", "sleep", "30")
        self.assertTrue(self.attendre(lambda: self.releve()[0]))
        self.assertRegex(self.lancer("--memoire", "1", "true").stderr.readline(), r"Mo disponibles, dont \d+ attendus par ce qui tourne, et il en faut 1\.")
        self.assertIsNone(premiere.poll())

    def test_une_courte_ne_reste_pas_derriere_les_longues(self):
        self.regler(2)
        self.occuper("build : 1", "build : 2")
        attend = self.lancer("--quoi", "tests : tout", "true")
        self.assertIn("En attente de son tour, 2 à la fois ici", attend.stderr.readline())
        courte = self.lancer("--quoi", "types : app", "--court", "sleep", "30")
        self.assertTrue(self.attendre(lambda: len(self.releve()[0]) == 3))
        self.assertEqual(self.releve(), (["Build · 1", "Build · 2", "Types · app"], ["Tests · tout"]))  # la page la montre comme les autres
        suivante = self.lancer("--quoi", "lint : app", "--court", "true")  # une à la fois en plus : la suivante attend la courte
        self.assertIn("En attente de son tour, 2 à la fois ici", suivante.stderr.readline())
        self.assertEqual(sorted(self.releve()[1]), ["Lint · app", "Tests · tout"])
        courte.send_signal(signal.SIGTERM)
        self.assertEqual((suivante.wait(20), attend.poll()), (0, None))

    def test_une_courte_se_reconnait_a_son_habitude_et_attend_la_memoire(self):
        self.regler(2)
        for n in range(3):
            termines.noter(n + 1, time.time() - 10 * n - 5, "types : app", self.ici, 0)
            termines.noter(n + 10, time.time() - 1000 * n - 900, "tests : tout", self.ici, 0)
        self.occuper("build : 1", "build : 2")
        self.assertEqual(self.lancer("--quoi", "types : app", "true").wait(20), 0)
        self.assertIn("En attente de son tour", self.lancer("--quoi", "tests : tout", "true").stderr.readline())
        self.regler(2, ENORME)
        self.assertIn("pas la mémoire", self.lancer("--quoi", "types : app", "true").stderr.readline())

    def test_avec_une_seule_place_rien_ne_change(self):
        self.regler(1, ENORME)
        (longue,) = self.occuper("build : 1")
        attend = [self.lancer("--court", "true"), self.lancer("--memoire", "1", "true")]
        for p in attend:
            self.assertIn("En attente de son tour, 1 à la fois ici : Build · 1", p.stderr.readline())
        self.assertEqual((lourdes.toutes(), sorted(os.listdir(self.ici))), ([(reglages.VERROU, reglages.DETENTEUR)], ["depot", "etat", "lourd.holder", "lourd.lock", "r.toml"]))
        longue.send_signal(signal.SIGTERM)
        self.assertEqual([p.wait(20) for p in attend], [0, 0])

    def test_ce_qu_elle_lance_a_deja_sa_place(self):
        """`atboard lourd npm test`, dont le script dit lui aussi `atboard lourd` : il s'attendrait lui-même."""
        p = self.lancer("sh", "-c", f"{sys.executable} {OUTIL}/bin/atboard lourd echo dedans")
        self.assertEqual((p.communicate(timeout=20)[0], p.returncode), ("dedans\n", 0))
        self.assertEqual(len(self.finis()), 1)

    def test_deux_fins_a_la_meme_seconde(self):
        """Avec une seule place comme avec plusieurs, l'une ne cache pas l'autre ; et ce qui s'est noté seul ne l'est pas deux fois."""
        for lourds in (1, 2):
            with self.subTest(lourds=lourds):
                self.regler(lourds)
                debut = time.time() - 5 * lourds
                termines.noter(10 * lourds, debut, "tests : a", self.ici, 0)
                termines.noter(10 * lourds + 1, debut + 0.4, "tests : b", self.ici, 1)
                termines.noter(10 * lourds + 1, debut + 0.4, "tests : b", self.ici)  # le service de la machine, qui l'a vue finir
                self.assertEqual(self.finis()[:2], [("tests", "Tests · b", "echec"), ("tests", "Tests · a", "ok")])
                self.assertEqual(len(self.finis()), 2 * lourds)
        with open(reglages.TRAITEMENTS, "a", encoding="utf-8") as f:  # un script qui n'écrit pas son numéro, ou l'écrit en texte
            f.write(json.dumps({"debut": debut + 60, "fin": debut + 61, "quoi": "lint", "code": 0}) + "\n" + json.dumps({"pid": "31", "debut": debut + 90, "fin": debut + 91, "quoi": "types", "code": 0}) + "\n")
        avant = self.finis()
        termines.noter(30, debut + 60, "lint", self.ici)
        termines.noter(31, debut + 90, "types", self.ici)
        self.assertEqual(self.finis(), avant)

    def test_deux_commandes_courtes_a_la_suite(self):
        """La seconde échoue dans la seconde où la première a réussi : son résultat est au journal."""
        self.assertEqual([self.lancer("--quoi", "tests : a", "sh", "-c", f"exit {code}").wait(20) for code in (0, 3)], [0, 3])
        self.assertEqual([x[2] for x in self.finis()], ["echec", "ok"])

    def test_chaque_place_a_qui_la_suit(self):
        self.regler(3)
        base = f"{self.ici}/lourd"
        self.assertEqual(lourdes.places(), [(f"{base}.lock", f"{base}.holder"), (f"{base}-2.lock", f"{base}-2.holder"), (f"{base}-3.lock", f"{base}-3.holder")])
        with mock.patch.object(service.serveur, "ServeurUnix"), mock.patch.object(service.threading, "Thread") as fil, mock.patch.object(commun, "dire"):
            service.main()
        self.assertEqual([x.kwargs["args"] for x in fil.call_args_list if x.kwargs["target"] is termines.veiller], [*lourdes.places(), (f"{base}-court.lock", f"{base}-court.holder")])


class Plafond(unittest.TestCase):
    """`[charge] memoire` : ce que `install.sh` pose sur la tranche des agents."""

    GO = 1 << 30

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.appels, self.montre = [], ""
        self.m = machine.Machine(racine=tmp.name, sortie=lambda texte: None, lancer=self.lancer)
        self.fichier = f"{installer.SYSTEMD}/{reglages.SLICE}.d/{reglages.PREFIXE}.conf"
        for nom, valeur in (("CONFIG", "/etc/atboard/projet.toml"), ("MEMOIRE_AGENTS", "")):
            patch = mock.patch.object(reglages, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)

    def lancer(self, cmd, **options):
        self.appels.append(" ".join(cmd))
        return 0, self.montre if "show" in cmd else "", ""

    def poser(self, memoire):
        with mock.patch.object(reglages, "MEMOIRE_AGENTS", memoire):
            installer._unites(self.m, mock.Mock())
        return self.m.lire(self.fichier)

    def test_une_taille_ou_une_part_de_la_machine(self):
        for ecrit, attendu in (("", None), ("6G", ("6144M", "6758M")), ("6144M", ("6144M", "6758M")), ("75%", ("75%", "82%")), ("100%", ("100%", "100%")), ("5%", ("5%", "6%"))):
            with mock.patch.object(reglages, "MEMOIRE_AGENTS", ecrit):
                self.assertEqual(rendre.plafond(), attendu, ecrit)
        for faux in ("6 Go", "0G", "120%", "-1G", "infinity", "6G\nExecStart=/bin/x"):
            with mock.patch.object(reglages, "MEMOIRE_AGENTS", faux), self.assertRaises(rendre.Erreur, msg=faux):
                rendre.plafond()

    def test_pose_changee_puis_enlevee(self):
        self.assertEqual(self.poser("6G").splitlines()[1:], ["[Slice]", "MemoryHigh=6144M", "MemoryMax=6758M"])
        self.assertIn("systemctl daemon-reload", self.appels)  # systemd l'applique alors à la tranche, sans arrêter personne
        self.assertIn("MemoryHigh=75%", self.poser("75%"))
        self.m.retours.clear()
        self.assertIsNone(self.poser(""))
        self.assertTrue(self.m.defaire())  # l'installation a échoué plus loin : le plafond d'avant revient
        self.assertIn("MemoryHigh=75%", self.m.lire(self.fichier))
        with mock.patch.object(retirer.crochets, "garde_fou_pose", lambda m: None), mock.patch.object(retirer.voisins, "d_ici", list):
            self.assertEqual(retirer.retirer(self.m), 0)
        self.assertIsNone(self.m.lire(self.fichier))

    def dire(self, memoire="", installe=True, frein="infinity", limite="infinity", **regles):
        self.montre = f"MemoryHigh={frein}\nMemoryMax={limite}\n"
        with mock.patch.object(reglages, "MEMOIRE_AGENTS", memoire), mock.patch.object(os, "sysconf", {"SC_PHYS_PAGES": 2 << 20, "SC_PAGE_SIZE": 4096}.get), contextlib.ExitStack() as pile:
            for nom, valeur in regles.items():
                pile.enter_context(mock.patch.object(reglages, nom, valeur))
            return list(verifier.la_charge(self.m, installe))

    def test_la_verification_dit_ce_que_la_machine_portera(self):
        (_, une), (niveau, frein) = self.dire()
        self.assertIn("8192 Mo de mémoire", une)
        self.assertIn("autant de sessions que de tâches et 1 traitement lourd à la fois", une)
        self.assertEqual((niveau, "rien ne limite la mémoire des agents" in frein), (verifier.NEUTRE, True))
        self.assertIn("4 sessions de tâche au plus et 3 traitements lourds", self.dire(SESSIONS_MAX=4, LOURDS=3)[0][1])

    def test_le_plafond_demande_est_celui_qui_s_applique(self):
        frein, limite, demande = 6 * self.GO, 6758 << 20, "freinés à 6144 Mo et arrêtés à 6758 Mo"
        self.assertEqual(self.dire("6G", frein=frein, limite=limite)[1], (OK, f"les agents sont {demande}"))
        self.assertEqual(self.dire("75%", frein=frein - 4096, limite=8 * self.GO * 82 // 100 - 4096)[1][0], OK)
        self.assertEqual(self.dire("6G", installe=False)[1], (verifier.NEUTRE, f"les agents seront {demande}"))
        # Un autre plafond passe devant, en tout ou en partie, ou l'installation n'a pas été relancée.
        for vus, dit in ((("infinity", "infinity"), "sans frein ni limite"), ((3 * self.GO, limite), "freinés à 3072 Mo et arrêtés à 6758 Mo"),
                         ((frein, "infinity"), "freinés à 6144 Mo, sans limite"), ((frein, 8 * self.GO), "freinés à 6144 Mo et arrêtés à 8192 Mo"), (("infinity", limite), "sans frein, arrêtés à 6758 Mo")):  # fmt: skip
            niveau, texte = self.dire("6G", frein=vus[0], limite=vus[1])[1]
            self.assertEqual((niveau, texte.partition(" : ")[0]), (ATTENTION, f"les agents sont {dit}, et `[charge] memoire` les demande {demande}"))
        self.assertEqual(self.dire(frein=3 * self.GO)[1], (OK, "les agents sont freinés à 3072 Mo, sans limite, posés hors de ces réglages"))
        self.assertEqual(self.dire(limite=3 * self.GO)[1][0], OK)
        self.assertEqual(len(self.dire("101%")), 1)  # prerequis.py l'a refusé : rien de plus à en dire

    def test_un_projet_de_plus_partage_la_machine(self):
        """La même file, au même nombre de places ; le plafond reste à celle qui l'a posé, car la tranche est commune."""
        ici = {"charge": {"lourds": 2, "sessions": 3, "memoire": "6G"}}
        with mock.patch.object(projets, "_tous", lambda: [(os.path.realpath(reglages.CONFIG), ici)]):
            ecrit = projets.reglages_de("jeu", "Jeu", "/srv/jeu", "exemple/jeu")
        self.assertIn("\n[charge]\nlourds = 2\nsessions = 3\n", ecrit)
        self.assertNotIn("6G", ecrit)


class Sessions(unittest.TestCase):
    """`[charge] sessions` : la place d'une session de plus."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ouvertes, self.fermees, self.occupees = {}, [], set()
        for module, nom, valeur in (
            (reglages, "SOCK_DIR", f"{tmp.name}/sessions"), (reglages, "REGISTRE", f"{tmp.name}/registre"), (reglages, "SESSIONS_MAX", 2),
            (suivi, "sessions_tmux", lambda: dict.fromkeys(self.ouvertes, 1)), (depot, "worktrees", lambda: [{"nom": n, "chemin": f"/wt/{n}"} for n in self.ouvertes]),
            (conversations, "resume", lambda chemin, vivante: self.ouvertes[os.path.basename(chemin)]), (conversations, "endormir", self.endormir),
        ):  # fmt: skip
            patch = mock.patch.object(module, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)

    def endormir(self, nom, avant):
        if nom in self.occupees:  # un brouillon, un programme laissé en marche : elle garde sa place
            return False
        self.fermees.append(nom)
        del self.ouvertes[nom]
        return True

    def ouvrir(self, **sessions):
        self.ouvertes.update({nom: {"etat": etat, "dernier": dernier} for nom, (etat, dernier) in sessions.items()})

    def faire(self, nom):
        with contextlib.redirect_stdout(io.StringIO()) as self.dit:
            return place.faire(nom)

    def test_celle_qui_se_tait_depuis_le_plus_longtemps_laisse_la_sienne(self):
        self.ouvrir(ancienne=("attend", 100), recente=("attend", 500))
        self.assertEqual((self.faire("neuve"), self.fermees), ("", ["ancienne"]))
        self.assertIn("ancienne", self.dit.getvalue())
        self.assertTrue(registre.reg_read("ancienne")["veille"])

    def test_une_session_qui_travaille_garde_la_sienne(self):
        self.ouvrir(une=("travaille", 100), deux=("attend", 500))
        self.assertEqual((self.faire("neuve"), self.fermees), ("", ["deux"]))
        place.rendre("neuve")
        self.ouvrir(neuve=("travaille", 900))
        self.assertIn("2 session(s) au travail, et cette installation en garde 2 à la fois", self.faire("encore"))
        self.occupees = {"trois"}
        self.ouvertes = {}
        self.ouvrir(une=("travaille", 100), trois=("attend", 50))
        self.assertTrue(self.faire("encore"))

    def test_celle_qui_vient_de_repondre_a_le_temps_de_se_taire(self):
        """Une session ne se ferme qu'après quelques secondes de silence : la suivante les attend, sans dire au travail un agent qui a fini."""
        self.ouvrir(une=("attend", time.time()), deux=("travaille", 500))
        self.occupees = {"une"}
        with mock.patch.object(place.time, "sleep", side_effect=lambda _: self.occupees.clear()) as attend:
            self.assertEqual((self.faire("neuve"), self.fermees), ("", ["une"]))
            place.rendre("neuve")
            self.ouvrir(neuve=("attend", time.time() - 60))  # celle-là garde sa place depuis longtemps : un brouillon, un programme en marche
            self.occupees = {"neuve"}
            self.assertTrue(self.faire("encore"))
        attend.assert_called_once()

    def test_la_reprendre_ne_compte_pas_deux_fois(self):
        self.ouvrir(une=("travaille", 100), deux=("travaille", 500))
        self.assertEqual(self.faire("deux"), "")

    def test_deux_departs_au_meme_instant(self):
        """Aucune des deux sessions n'existe encore : la première a retenu sa place, la suivante la voit."""
        self.ouvrir(une=("travaille", 100))
        self.assertEqual(self.faire("a"), "")
        self.assertTrue(self.faire("b"))
        place.rendre("a")  # elle n'est pas partie
        self.assertEqual(self.faire("b"), "")

    def test_une_session_qui_s_ouvre_pendant_le_compte(self):
        """La première ouvre sa session PUIS rend sa place, sans verrou : pour la seconde, qui lit l'une puis l'autre, elle est toujours quelque part."""

        def sessions():
            vues = dict.fromkeys(self.ouvertes, 1)
            self.ouvrir(a=("travaille", 100))  # juste après la lecture
            place.rendre("a")
            return vues

        with mock.patch.object(reglages, "SESSIONS_MAX", 1):
            self.assertEqual(self.faire("a"), "")
            with mock.patch.object(suivi, "sessions_tmux", sessions):
                self.assertIn("1 session(s) au travail", self.faire("b"))

    def test_une_place_retenue_vaut_le_temps_de_preparer_le_worktree(self):
        self.assertGreater(place.PROMISE, reglages.WT_PREPARER_DELAI)

    def test_zero_ne_limite_rien(self):
        self.ouvrir(**{f"t{n}": ("travaille", n) for n in range(9)})
        with mock.patch.object(reglages, "SESSIONS_MAX", 0):
            self.assertEqual((self.faire("neuve"), os.path.exists(reglages.SOCK_DIR)), ("", False))

    def test_une_tache_de_trop_ne_part_pas_et_ne_laisse_rien(self):
        self.ouvrir(une=("travaille", 100), deux=("travaille", 500))
        with mock.patch.object(lancement, "exiger_programme"), mock.patch.object(lancement, "exiger_crochet"), mock.patch.object(lancement, "launch_hidden") as lance, \
                mock.patch.object(lancement.worktrees, "create_worktree") as cree:  # fmt: skip
            for compte in ("principal", "codex"):
                with self.assertRaisesRegex(lancement.Echec, r"\[charge\] sessions"):
                    lancement.lancer_tache("neuve", "consigne", compte, "", "")
        lance.assert_not_called()
        cree.assert_not_called()


if __name__ == "__main__":
    unittest.main()
