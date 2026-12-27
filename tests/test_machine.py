"""Ce qui tourne sur la machine : lire /proc sans se tromper de programme, de tâche ni d'état.

    python3 -m unittest discover -s tests -t .
"""

import fcntl
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from atboard.machine import autres, courbe, lourdes, mesure, processus, rattachement, releve_github, service, termines
from atboard.socle import commun, reglages, serveur
from tests import NGINX, OUTIL, lire
from tests.aides import UnixConnection
from tests.faux_machine import NODE, TRANCHE, WT, proc, table


class Machine(unittest.TestCase):
    CALME = {"some": {"avg10": 0, "avg60": 0}, "full": {"avg10": 0, "avg60": 0}}

    def etat(self, some=0, full=0, full10=0, cpu=0, dispo=4000, freines=False):
        return mesure.etat_machine({"some": {"avg60": some}, "full": {"avg10": full10, "avg60": full}}, {"some": {"avg60": cpu}, "full": {}}, dispo, freines, 8000)

    def test_les_trois_etats(self):
        self.assertEqual(self.etat(), ("calme", None))
        self.assertEqual(self.etat(some=3.4, full=2.3, cpu=28), ("calme", None))  # une machine qui travaille sans peiner
        self.assertEqual(self.etat(some=9.5, full=5.2), ("chargee", "memoire"))
        self.assertEqual(self.etat(dispo=800), ("chargee", "memoire"))
        self.assertEqual(self.etat(cpu=70), ("chargee", "processeur"))
        self.assertEqual(self.etat(some=47, full=27.6), ("saturee", "memoire"))
        self.assertEqual(self.etat(full10=60), ("saturee", "memoire"))  # elle commence : sans attendre la minute

    def test_les_agents_au_plafond_avec_de_la_memoire_libre(self):
        self.assertEqual(self.etat(some=47, full=41.9, dispo=3400, freines=True), ("saturee", "plafond_agents"))

    def test_la_pression_du_noyau(self):
        lu = mesure.pression("some avg10=1.05 avg60=0.61 avg300=2.51 total=46905417171\nfull avg10=0.64 avg60=0.42 avg300=2.14 total=1\n")
        self.assertEqual((lu["some"]["avg10"], lu["full"]["avg60"]), (1.05, 0.42))
        self.assertEqual(mesure.pression(""), {"some": {}, "full": {}})


class Programmes(unittest.TestCase):
    def genre(self, *argv):
        found = processus.outil(*processus.programme(list(argv)))
        return found and found[0]

    def test_ce_qui_tourne_vraiment(self):
        for attendu, argv in (
            ("types", (NODE, "/w/node_modules/svelte-check/bin/svelte-check", "--tsconfig", "x")),
            ("types", (NODE, "/w/node_modules/.bin/tsc", "--noEmit")),
            ("types", (NODE, "/w/node_modules/typescript/bin/tsc")),
            ("types", (NODE, "/w/node_modules/typescript/lib/_tsc.js", "--noEmit")),
            ("tests", (NODE, "--max-old-space-size=1024", "/w/node_modules/vitest/vitest.mjs", "--run")),
            ("tests", (NODE, "/w/node_modules/.bin/vitest", "related")),
            ("lint", ("npx eslint src/a.ts",)),
            ("lint", ("npm exec eslint src/a.ts",)),
            ("build", (NODE, "--require", "/x.js", "/w/node_modules/vite/bin/vite.js", "build")),
            ("build", ("npm run build --workspace=app",)),
            ("serveur", (NODE, "/w/node_modules/vite/bin/vite.js", "dev", "--port", "5173")),
            ("dependances", (NODE, "/n/lib/node_modules/npm/bin/npm-cli.js", "ci", "--prefer-offline")),
            ("dependances", ("npm ci --prefer-offline",)),
            ("captures", ("/ms-playwright/chromium_headless_shell-1200/chrome-linux/headless_shell", "--headless")),
        ):
            self.assertEqual(self.genre(*argv), attendu, argv)

    def test_parler_d_une_commande_n_est_pas_la_lancer(self):
        for argv in (("/bin/bash", "-c", "npx eslint . && vite build"), ("grep", "-r", "svelte-check"), (NODE, "-e", "vitest"),
                     ("python3", "-"), ("npm run dev",),
                     (NODE, "--max-old-space-size=3072", f"{reglages.DOMICILE}/.vscode-server/extensions/node_modules/typescript/lib/tsserver.js", "--serverMode"),
                     (NODE, "/x/node_modules/typescript/lib/typingsInstaller.js"), (reglages.CLAUDE, "-w", "vitest"), (NODE, "scripts/construire.mjs"), ()):  # fmt: skip
            self.assertIsNone(self.genre(*argv), argv)

    def test_les_libelles_du_verrou(self):
        """Le protocole du verrou (machine/lourdes.py) : un genre annoncé, une ligne de commande, ou un texte affiché tel quel."""
        self.assertEqual(lourdes.lourde("build : le site"), ("build", "Build · le site"))
        self.assertEqual(lourdes.lourde("Tests: site, serveur"), ("tests", "Tests · site, serveur"))
        self.assertEqual(lourdes.lourde("types"), ("types", "Types"))
        self.assertEqual(lourdes.lourde("env NODE_OPTIONS=--max-old-space-size=2560 nice -n 10 timeout 600 npx eslint src/a.ts"), ("lint", "ESLint"))
        self.assertEqual(lourdes.lourde("npm run build --workspace=app"), ("build", "Build"))
        self.assertEqual(lourdes.lourde("lourd.sh npx eslint src/a.ts"), ("lint", "ESLint"))  # le script du projet s'est nommé devant sa commande
        self.assertEqual(lourdes.lourde("lourd.sh scripts/banc.py"), ("autre", "lourd.sh scripts/banc.py"))
        self.assertEqual(lourdes.lourde("python3 scripts/banc.py --x"), ("autre", "python3 scripts/banc.py --x"))
        self.assertEqual(lourdes.lourde("Graphe du code : mise à jour"), ("autre", "Graphe du code : mise à jour"))
        self.assertEqual(lourdes.lourde("x" * 90), ("autre", "x" * 40))
        self.assertEqual(lourdes.lourde("types : " + "x" * 90)[1], "Types · " + "x" * 32)
        self.assertEqual(lourdes.lourde(" \n"), ("autre", "Tâche lourde"))

    def test_aucune_commande_n_est_sue_d_avance(self):
        """Le verrou est un protocole : la machine ne nomme ni un script ni une commande d'un projet."""
        for module in ("lourdes", "autres", "termines", "processus"):
            code = re.sub(r'"""(?:.|\n)*?"""', "", lire(f"atboard/machine/{module}.py"))
            self.assertNotRegex(code, rf"{reglages.PREFIXE}-\w|\.sh\b|\.mjs\b", module)


class LigneDeCommande(unittest.TestCase):
    def test_un_programme_qui_en_devient_un_autre_du_meme_nom(self):
        """La ligne de commande ne se relit pas à chaque fois ; un `python3` lancé par un `python3` garderait celle de qui l'a lancé."""
        devient = "import os, sys; sys.stdin.readline(); os.execv(sys.executable, [sys.executable, '-c', 'import sys; sys.stdin.read()', 'apres'])"
        with subprocess.Popen([sys.executable, "-c", devient, "avant"], stdin=subprocess.PIPE, text=True) as p:
            for mot in ("avant", "apres"):
                fin = time.monotonic() + 20
                while mot not in commun.lire(f"/proc/{p.pid}/cmdline").split("\0") and time.monotonic() < fin:
                    time.sleep(0.01)
                self.assertEqual(processus.processus()[p.pid].argv[-1], mot)
                p.stdin.write("\n")
                p.stdin.flush()


class Taches(unittest.TestCase):
    def setUp(self):
        for patch in (mock.patch.dict(releve_github._github, {"prs": {"tache/route": {"numero": 9, "titre": "feat(route): rouvre la page sur l'onglet quitté"}}}),
                      mock.patch.object(rattachement, "titre_tache", {"neuve": "Titre de neuve"}.get),
                      mock.patch.object(rattachement, "branche_de", lambda path: {WT + "route": "tache/route", reglages.MAIN: "main"}.get(path, "tache/neuve"))):  # fmt: skip
            patch.start()
            self.addCleanup(patch.stop)

    def test_le_depot_d_un_chemin(self):
        self.assertEqual(rattachement.dossier_de(WT + "route/app/src"), WT + "route")
        self.assertEqual(rattachement.dossier_de(f"{reglages.WT_FALLBACK}/x/app"), f"{reglages.WT_FALLBACK}/x")
        self.assertEqual(rattachement.dossier_de(f"{reglages.MAIN}/app"), reglages.MAIN)
        for path in (reglages.WT_ROOT, f"{reglages.MAIN}-monitoring", reglages.DOMICILE, None, ""):
            self.assertIsNone(rattachement.dossier_de(path))

    def test_un_processus_sans_dossier_a_lui_est_a_qui_l_a_lance(self):
        procs, fils = table(proc(1, 0, "claude"), proc(2, 1, "bash"), proc(3, 2, "node"), proc(4, 3, "esbuild"))
        self.assertEqual(rattachement.dossier(3, procs, fils, {1: WT + "route", 2: "/tmp", 3: "/tmp", 4: "/"}.get), WT + "route")
        self.assertEqual(rattachement.dossier(3, procs, fils, {1: WT + "route", 3: reglages.MAIN, 4: WT + "autre/app"}.get), WT + "autre")
        self.assertEqual(rattachement.dossier(3, procs, fils, {1: reglages.MAIN, 3: "/"}.get), reglages.MAIN)
        self.assertIsNone(rattachement.dossier(3, procs, fils, {}.get))

    def test_le_nom_de_la_tache_puis_sa_pr_puis_main(self):
        with mock.patch.dict(releve_github._github["prs"], {"tache/neuve": {"numero": 10, "titre": "feat: un autre titre"}}):  # sa PR ne la renomme pas
            self.assertEqual(rattachement.appartenance(WT + "neuve"), {"tache": "neuve", "branche": "tache/neuve", "titre": "Titre de neuve", "pr": 10})
        self.assertEqual(rattachement.appartenance(WT + "route"), {"tache": "route", "branche": "tache/route", "titre": "Rouvre la page sur l'onglet quitté", "pr": 9})
        self.assertEqual(rattachement.appartenance(WT + "neuve"), {"tache": "neuve", "branche": "tache/neuve", "titre": "Titre de neuve", "pr": None})
        self.assertEqual(rattachement.appartenance(reglages.MAIN), {"tache": None, "branche": "main", "titre": "main", "pr": None})
        self.assertEqual(rattachement.appartenance(), {"tache": None, "branche": None, "titre": None, "pr": None})

    def test_un_titre_se_coupe_entre_deux_mots(self):
        self.assertEqual(commun.court("a" * 50 + " " + "b" * 50), "a" * 50 + "…")
        self.assertEqual(commun.sans_prefixe("feat(versions): dev.example.org ouvre la page"), "dev.example.org ouvre la page")


class Titres(unittest.TestCase):
    def test_la_consigne_du_proprietaire_ne_sort_jamais(self):
        """/traitements.json se lit sans session : un titre déclaré, ou le nom de la tâche."""
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(reglages, "REGISTRE", tmp), mock.patch.dict(releve_github._github, {"prs": {}}):
            for nom, reg in (("ma-tache", {"consigne": "Phrase privée du propriétaire."}), ("dite", {"consigne": "Phrase privée.", "titre": "Titre déclaré"})):
                with open(f"{tmp}/{nom}.json", "w", encoding="utf-8") as f:
                    json.dump(reg, f)
            self.assertEqual([rattachement.appartenance(WT + nom)["titre"] for nom in ("ma-tache", "dite", "sans-fiche")], ["ma tache", "Titre déclaré", "sans fiche"])
        for module in glob.glob(f"{OUTIL}/atboard/machine/*.py"):
            self.assertNotRegex(lire(module), r"import .*\bconversations\b", module)


class Verrou(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for module, name, value in (
            (reglages, "VERROU", f"{self.tmp.name}/v.lock"), (reglages, "DETENTEUR", f"{self.tmp.name}/v.holder"), (reglages, "TRAITEMENTS", f"{self.tmp.name}/j.jsonl"),
            (rattachement, "appartenance", lambda path=None, branche=None: {"tache": path}), (rattachement, "dossier", lambda *a: WT + "route"),
        ):  # fmt: skip
            patch = mock.patch.object(module, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    SCRIPT = ("python3", f"{reglages.MAIN}/scripts/lourd.py")  # un script du projet, quel qu'il soit

    def prendre(self, pid, libelle):
        fd = os.open(reglages.VERROU, os.O_WRONLY | os.O_CREAT, 0o644)
        fcntl.flock(fd, fcntl.LOCK_EX)
        with open(reglages.DETENTEUR, "w", encoding="utf-8") as f:
            f.write(f"{pid}\t21:03:30\t{libelle}\n")
        return fd

    def test_le_fichier_du_detenteur_survit_au_verrou(self):
        procs, fils = table(proc(7, 1, *self.SCRIPT), proc(8, 7, NODE, "/w/node_modules/vite/bin/vite.js", "build", mo=900, cpu=60))
        fd = self.prendre(7, "build : le site")
        tient, pris = lourdes.tache_lourde(procs, fils)
        self.assertEqual((tient["genre"], tient["nom"], tient["etat"], tient["mo"], tient["cpu_s"], tient["verrou"], pris), ("build", "Build · le site", "tourne", 910, 61, True, {7, 8}))
        os.close(fd)
        self.assertEqual(lourdes.tache_lourde(procs, fils), (None, set()))

    def test_le_verrou_pris_sans_s_annoncer(self):
        """Rien ne dit qui le tient, ni pour quel projet de la machine : une ligne quand même, sans tâche, sans durée ni mémoire."""
        fd = os.open(reglages.VERROU, os.O_WRONLY | os.O_CREAT, 0o644)
        self.addCleanup(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_EX)
        anonyme = {"genre": "autre", "nom": "Tâche lourde", "ou": "machine", "etat": "tourne", "depuis": None, "verrou": True, "pids": [], "mo": 0, "cpu_s": 0, "tache": None}
        self.assertEqual(lourdes.tache_lourde(*table(proc(7, 1, *self.SCRIPT))), (anonyme, set()))
        with open(reglages.DETENTEUR, "w", encoding="utf-8") as f:
            f.write("9\t21:03:30\ttests : site, serveur\n")  # l'annonce d'un autre, fini depuis : ni son libellé ni son heure
        self.assertEqual(lourdes.tache_lourde(*table(proc(7, 1, *self.SCRIPT))), (anonyme, set()))

    def test_le_verrou_pris_sans_rien_calculer(self):
        """« mémoire ? » : ni un fils au travail, ni un calcul à lui. Le nom du détenteur n'y fait rien."""
        os.close(self.prendre(7, "build : le site"))
        fd = self.prendre(7, "build : le site")
        self.addCleanup(os.close, fd)
        etat = lambda *procs: lourdes.tache_lourde(*table(*procs))[0]["etat"]  # noqa: E731
        self.assertEqual(etat(proc(7, 1, *self.SCRIPT, cpu=0)), "tourne")  # il vient de le prendre : on ne sait pas encore
        os.utime(reglages.DETENTEUR, (time.time() - 60, time.time() - 60))
        self.assertEqual(etat(proc(7, 1, *self.SCRIPT, cpu=0)), "attend_memoire")
        self.assertEqual(etat(proc(7, 1, *self.SCRIPT, cpu=0.4), proc(8, 7, "sleep", "2", cpu=0)), "attend_memoire")  # il patiente
        self.assertEqual(etat(proc(7, 1, *self.SCRIPT, cpu=0), proc(8, 7, NODE, "/w/node_modules/.bin/eslint", "x", cpu=0)), "tourne")
        self.assertEqual(etat(proc(7, 1, *self.SCRIPT, cpu=40)), "tourne")  # il travaille lui-même, sans fils
        self.assertEqual(etat(proc(7, 1, NODE, "/w/node_modules/.bin/eslint", "x", cpu=12)), "tourne")  # le script est DEVENU la commande (exec)
        self.assertEqual(etat(proc(9, 1, *self.SCRIPT, cpu=0)), "tourne")  # le détenteur n'est plus là : rien à en dire

    def test_ceux_qui_attendent(self):
        """Bloqués sur le verrou, d'après le noyau : le plus ancien d'abord, et ce que chacun lancera."""
        procs, fils = table(
            proc(7, 1, *self.SCRIPT), proc(8, 7, "flock", "9"),
            proc(20, 1, "bash", "scripts/lourd.sh", "npx", "eslint", "a.ts", debut=30.0), proc(21, 20, "flock", "-w", "1800", "9"),
            proc(30, 1, "/usr/bin/python3", "scripts/verifier.py", "app/src/x.ts", debut=20.0),
            proc(40, 1, "flock", reglages.VERROU, "npm", "run", "test", debut=40.0),
            proc(50, 1, "flock", "-x", reglages.VERROU, "-c", "npx tsc --noEmit", debut=50.0),
            proc(60, 1, "bash", "-c", "scripts/lourd.sh x"), proc(70, 1, "bash", "scripts/lourd.sh", "x"))  # fmt: skip
        attendent = lambda *pids: mock.patch.object(lourdes, "_table", lambda chemin: ([1], list(pids)) if chemin == reglages.VERROU else ([], []))  # noqa: E731
        with attendent(8, 21, 30, 40, 50, 99):
            found = lourdes.en_attente(procs, fils, {7, 8})
        self.assertEqual([(x["genre"], x["nom"], x["etat"], x["pids"]) for x in found],
                         [("autre", "verifier.py", "attend", [30]), ("lint", "ESLint", "attend", [20]), ("tests", "Tests", "attend", [40]), ("types", "Types", "attend", [50])])  # fmt: skip
        # Le projet a donné à son script le libellé à montrer pendant l'attente ([machine] scripts) : il passe avant son nom.
        with attendent(30, 21), mock.patch.object(reglages, "SCRIPTS_LOURDS", {"verifier.py": "types : app", "absent.sh": "build", "lourd.sh": " "}):
            self.assertEqual([(x["genre"], x["nom"]) for x in lourdes.en_attente(procs, fils, set())], [("types", "Types · app"), ("lint", "ESLint")])
        with attendent():  # en parler, ou tourner sans le demander, n'est pas l'attendre
            self.assertEqual(lourdes.en_attente(procs, fils, {7, 8}), [])

    def test_le_noyau_nomme_qui_tient_et_qui_attend(self):
        """Un vrai processus bloqué sur le verrou : la table du noyau se lit comme le protocole le promet."""
        lu = lambda: lourdes._table(reglages.VERROU)  # noqa: E731
        self.assertEqual(lu(), ([], []))  # personne n'a encore créé le verrou
        fd = self.prendre(os.getpid(), "tests")
        self.addCleanup(os.close, fd)
        self.assertEqual(lu(), ([os.getpid()], []))
        attend = subprocess.Popen([sys.executable, "-c", "import fcntl, sys\nwith open(sys.argv[1], 'a') as f:\n    fcntl.flock(f, fcntl.LOCK_EX)", reglages.VERROU])
        self.addCleanup(attend.wait)
        self.addCleanup(attend.kill)
        for _ in range(100):
            if lu()[1]:
                break
            time.sleep(0.1)
        self.assertEqual(lu(), ([os.getpid()], [attend.pid]))
        procs, fils = table(proc(attend.pid, 1, "python3", "scripts/verifier.py", debut=20.0))
        self.assertEqual([(x["genre"], x["nom"], x["etat"], x["depuis"]) for x in lourdes.en_attente(procs, fils, set())], [("autre", "verifier.py", "attend", 20)])

    def test_un_script_qui_suit_le_protocole(self):
        """La docstring de machine/lourdes.py, suivie à la lettre : la page voit le traitement, puis son résultat."""
        ecrit = json.loads(re.search(r'^ +(\{"pid".+\})$', lourdes.__doc__, re.M)[1])
        self.assertEqual(list(ecrit), ["pid", "debut", "fin", "quoi", "dossier", "code"])
        for nom in ("VERROU", "DETENTEUR", "TRAITEMENTS"):
            self.assertIn(f"reglages.{nom} ", lourdes.__doc__)
        moi, procs = os.getpid(), table(proc(os.getpid(), 1, "python3", "scripts/verifier.py"))
        with open(reglages.VERROU, "a") as verrou:
            fcntl.flock(verrou, fcntl.LOCK_EX)  # 1. attendre son tour
            with open(reglages.DETENTEUR + ".tmp", "w", encoding="utf-8") as f:  # 2. s'annoncer
                f.write(f"{moi}\t{time.strftime('%H:%M:%S', time.gmtime())}\t{ecrit['quoi']}\n")
            os.replace(reglages.DETENTEUR + ".tmp", reglages.DETENTEUR)
            debut = os.stat(reglages.DETENTEUR).st_mtime
            tient, pris = lourdes.tache_lourde(*procs)  # 3. travailler
            self.assertEqual((tient["genre"], tient["nom"], tient["etat"], tient["depuis"], pris), ("tests", "Tests · site, serveur", "tourne", int(debut), {moi}))
            with open(reglages.TRAITEMENTS, "a", encoding="utf-8") as f:  # 4. noter sa fin
                f.write(json.dumps({**ecrit, "pid": moi, "debut": debut, "fin": debut + 82, "dossier": WT + "route/app"}) + "\n")
        self.assertEqual(lourdes.tache_lourde(*procs), (None, set()))
        termines.noter(moi, debut, ecrit["quoi"], WT + "route")  # le service de la machine l'a vu finir : rien à ajouter
        self.assertEqual([(x["genre"], x["nom"], x["duree_s"], x["resultat"], x["dossier"]) for x in termines.lire_finis()], [("tests", "Tests · site, serveur", 82, "ok", WT + "route")])

    def test_hors_du_verrou_le_plus_haut_et_les_gros(self):
        vite = "/w/node_modules/vite/bin/vite.js"
        procs, fils = table(
            proc(1, 0, "claude", mo=900), proc(2, 1, "npm run build"), proc(3, 2, NODE, vite, "build", mo=700), proc(4, 3, "esbuild", mo=50),
            proc(5, 1, "python3", "scripts/calcul.py", mo=600), proc(6, 1, "python3", "scripts/petit.py"),
            proc(7, 1, NODE, vite, "dev", cgroup="/system.slice/site-dev.service"), proc(8, 1, NODE, "/w/node_modules/.bin/vitest"))  # fmt: skip
        found = autres.hors_verrou(procs, fils, {8})
        self.assertEqual([(x["genre"], x["nom"], x["mo"], x["verrou"]) for x in found], [("build", "Build", 760, False), ("autre", "calcul.py", 600, False)])

    def test_un_service_de_la_machine_n_est_pas_un_traitement(self):
        """Le serveur de développement que tient une unité, l'aperçu et les conteneurs, comptés à part : aucun nom d'unité
        d'un projet n'est su d'avance."""
        vite = "/w/node_modules/vite/bin/vite.js"
        genres = lambda *procs: [x["genre"] for x in autres.hors_verrou(*table(*procs), set())]  # noqa: E731
        self.assertEqual(genres(proc(1, 0, NODE, vite, "dev", cgroup="/system.slice/site-dev.service")), [])
        self.assertEqual(genres(proc(1, 0, NODE, vite, "dev")), ["serveur"])  # lancé par un agent : il pèse sur les autres
        self.assertEqual(genres(proc(1, 0, NODE, vite, "dev", cgroup="/user.slice/user-0.slice/session-3.scope")), ["serveur"])
        self.assertEqual(genres(proc(1, 0, NODE, vite, "build", cgroup="/system.slice/nuit.service")), ["build"])  # un build reste un build
        self.assertEqual(genres(proc(1, 0, "python3", "x.py", mo=900, cgroup="/system.slice/base.service")), [])  # un gros service : pas une session
        for unite in (reglages.APERCU_UNIT, f"{reglages.APERCU_PREP}.service"):
            self.assertEqual(genres(proc(1, 0, NODE, vite, "build", cgroup=f"{TRANCHE}/{unite}"), proc(2, 0, "npm ci", cgroup=f"{TRANCHE}/{unite}")), [], unite)
        self.assertEqual(genres(proc(1, 0, "npm ci", cgroup=f"{TRANCHE}/docker-abc.scope")), [])

    def test_noter_une_seule_fois(self):
        debut = time.time() - 80
        termines.noter(7, debut, "npx eslint a.ts", WT + "route")
        termines.noter(7, debut, "npx eslint a.ts", WT + "route")  # le script l'a déjà notée lui-même
        self.assertEqual([(x["genre"], x["duree_s"], x["resultat"], x["dossier"]) for x in termines.lire_finis()], [("lint", 80, None, WT + "route")])

    def test_le_journal_et_ses_resultats(self):
        with open(reglages.TRAITEMENTS, "w", encoding="utf-8") as f:
            f.write('coupée au début"}\n')
            for k, code in enumerate((0, 1, 137, 75, 143, None, 5)):
                f.write(json.dumps({"pid": 1, "debut": 100 * k, "fin": 100 * k + 50, "quoi": "build : le site", "dossier": WT + "route/app", "code": code}) + "\n")
            f.write(json.dumps({"pid": 1, "debut": 900, "fin": 950, "quoi": "tests : api", "dossier": "/ailleurs", "code": 5}) + "\n")
        finis = termines.lire_finis()
        self.assertEqual([x["resultat"] for x in finis], ["vide", "echec", None, "coupe", "memoire", "memoire", "echec", "ok"])  # 5 : aucun test, pour des tests seulement
        self.assertEqual([(x["genre"], x["nom"], x["dossier"]) for x in finis[:2]], [("tests", "Tests · api", None), ("build", "Build · le site", WT + "route")])

    def test_bien_plus_long_que_d_habitude(self):
        finis = [{"genre": "build", "nom": "Build · site", "resultat": "ok", "duree_s": d} for d in (100, 120, 110)]
        finis += [{"genre": "build", "nom": "Build · site", "resultat": "coupe", "duree_s": 5}] * 3  # interrompus : ils ne disent rien
        connues = termines.habitudes(finis)
        self.assertEqual(connues, {"build:Build · site": 110})
        x = lambda depuis, genre="build", nom="Build · site", etat="tourne": rattachement.ligne(genre, nom, depuis, etat=etat)  # noqa: E731
        lignes = [x(1000 - 230), x(1000 - 200), x(1000 - 900, etat="attend_memoire"), x(100, "ci", "CI"), x(1000 - 250, "types", "Types · site")]
        termines.juger(lignes, connues, 1000)
        self.assertEqual([y["long"] for y in lignes], [True, False, False, False, True])


class Github(unittest.TestCase):
    def test_en_cours_en_file_et_finies(self):
        run = lambda status, conclusion=None, **k: {"workflowName": "CI", "headBranch": "tache/x", "status": status, "conclusion": conclusion,  # noqa: E731
                                                   "startedAt": "2026-01-01T10:00:00Z", "updatedAt": "2026-01-01T10:03:00Z", "url": "https://github.com/a/b/actions/runs/1", **k}  # fmt: skip
        cours, file, finies = autres.passes_ci([run("in_progress"), run("queued"), run("completed", "success"), run("completed", "skipped"), run("completed", "failure", url="javascript:x")])
        self.assertEqual((len(cours), cours[0]["ou"], len(file), file[0]["etat"]), (1, "github", 1, "attend"))
        self.assertEqual([(x["resultat"], x["duree_s"], bool(x["url"])) for x in finies], [("ok", 180, True), ("echec", 180, False)])

    def test_jamais_a_chaque_affichage(self):
        with mock.patch.dict(releve_github._github, {"essai": 0.0}), mock.patch.object(threading, "Thread") as fil:
            for _ in range(5):
                releve_github.demander_github()
            self.assertEqual(fil.call_count, 1)


class Reponse(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = f"{self.tmp.name}/page.sock"
        for patch in (mock.patch.object(releve_github, "demander_github", lambda: None), mock.patch.dict(service._mesure, {"liste": service.VIDE, "quand": -100.0, "cours": None, "debut": 0.0}),
                      mock.patch.object(commun, "dire", lambda *_: None), mock.patch.object(reglages, "A_DECIDER", f"{self.tmp.name}/a_decider.json")):  # fmt: skip
            patch.start()
            self.addCleanup(patch.stop)
        with mock.patch.object(shutil, "chown"):
            server = serveur.ServeurUnix(self.path, service.Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

    def ask(self, path=service.CHEMIN):
        conn = UnixConnection(self.path)
        conn.request("GET", path)
        res = conn.getresponse()
        data = json.loads(res.read())
        res.close()
        conn.close()
        return res.status, data

    def test_ce_qui_attend_le_proprietaire_sans_un_mot_de_ce_qui_se_dit(self):
        """Lue sans session : des champs choisis un à un, même si le relevé en portait d'autres un jour."""
        self.assertEqual({k: self.ask()[1][k] for k in ("a_decider", "a_decider_releve")}, {"a_decider": [], "a_decider_releve": None})  # pas encore relevé : la liste vide ne dit rien
        dire = lambda genre, depuis, **plus: {"genre": genre, "tache": "x", "titre": "Titre", "pr": None, "depuis": depuis, "lien": "https://dev.example.org", **plus}  # noqa: E731
        commun.ecrire_json(reglages.A_DECIDER, {"t": 950, "prs": 900, "elements": [dire("pr", 300, pr=7, conseil="aperçu conseillé"), dire("question", 200, texte="SECRET ?", consigne="SECRET"), "SECRET"]})
        data = self.ask()[1]
        self.assertEqual((data["a_decider"], data["a_decider_releve"]), ([dire("question", 200), dire("pr", 300, pr=7, conseil="aperçu conseillé")], 900))

    def test_une_vraie_mesure_courte_et_versionnee(self):
        status, data = self.ask()
        self.assertEqual((status, data["v"]), (200, 1))
        self.assertEqual(set(data), {"v", "t", "machine", "releve", "taches", "en_cours", "attente", "termines", "github_releve", "a_decider", "a_decider_releve"})
        self.assertIn(data["machine"]["etat"], ("calme", "chargee", "saturee"))
        self.assertLess(len(json.dumps(data)), 16000)
        groupes = {g["groupe"] for g in data["taches"]}
        self.assertTrue(all(x["groupe"] in groupes and "pids" not in x for x in data["en_cours"] + data["attente"]))
        self.assertEqual(os.stat(self.path).st_mode & 0o777, 0o660)
        self.assertEqual(self.ask("/__versions/donnees")[0], 404)

    def test_une_liste_bloquee_ne_fige_pas_l_etat_de_la_machine(self):
        lent = threading.Event()
        self.addCleanup(lent.set)
        etat = {"etat": "calme"}
        with mock.patch.object(mesure, "machine", lambda: dict(etat)):
            with mock.patch.object(service, "construire", lambda: {"releve": 5, "taches": []}):
                self.assertEqual(self.ask()[1]["machine"], {"etat": "calme"})
            service._mesure["quand"] = -100.0
            etat["etat"] = "saturee"
            with mock.patch.object(service, "construire", lambda: lent.wait(30) and {"releve": 6, "taches": []}):
                for attente in (4, 1):  # la première demande laisse 2 s à la liste, les suivantes ne l'attendent plus
                    began = time.monotonic()
                    status, data = self.ask()
                    self.assertLess(time.monotonic() - began, attente)
                    self.assertEqual((status, data["machine"], data["releve"]), (200, {"etat": "saturee"}, 5))
                    self.assertLess(abs(data["t"] - time.time()), 5)
                en_route = service._mesure["cours"]
                lent.set()  # la mesure bloquée finit ICI : plus tard, elle écrirait sa liste dans le test suivant
                self.assertTrue(en_route.wait(10))

    def test_une_liste_en_echec_laisse_l_etat(self):
        with mock.patch.object(service, "construire", side_effect=RuntimeError("x")):
            status, data = self.ask()
            self.assertEqual((status, data["releve"], data["taches"]), (200, None, []))
            self.assertIn("etat", data["machine"])
        with mock.patch.object(mesure, "machine", side_effect=RuntimeError("x")):
            self.assertEqual(self.ask()[0], 503)


    def test_la_courbe_se_demande_seule(self):
        with mock.patch.object(service, "construire", side_effect=AssertionError("la liste n'a pas à être lue")):
            status, data = self.ask(f"{service.CHEMIN}?courbe=1")
        self.assertEqual((status, set(data), set(data["courbe"])), (200, {"v", "t", "courbe"}, {"pas", "fin", "processeur", "memoire", "maintenant"}))
        self.assertEqual({len(data["courbe"][k]) for k in ("processeur", "memoire")}, {courbe.POINTS})
        self.assertLess(len(json.dumps(data)), 5000)


class Courbe(unittest.TestCase):
    """Vingt-quatre heures de charge, un point toutes les cinq minutes."""

    T = 1_800_000_000  # un multiple du pas

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.stat, self.dispo = (1000, 9000), 4000
        for patch in (mock.patch.object(reglages, "CHARGE", f"{tmp.name}/etat/charge.json"), mock.patch.dict(courbe._points, clear=True), mock.patch.dict(courbe._compteurs, {"avant": self.stat}),
                      mock.patch.object(courbe, "compteurs", lambda _: self.stat), mock.patch.object(mesure, "machine", lambda: {"dispo_mo": self.dispo, "memoire_mo": 8000})):  # fmt: skip
            patch.start()
            self.addCleanup(patch.stop)

    def passer(self, occupe, total):
        self.stat = (self.stat[0] + occupe, self.stat[1] + total)

    def test_un_point_est_la_moyenne_depuis_le_precedent(self):
        self.passer(30000, 120000)
        courbe.noter(self.T)
        self.passer(90000, 120000)
        self.dispo = 2000
        courbe.noter(self.T + courbe.PAS + 0.2)
        self.passer(100, 200)  # deux secondes plus tard : trop peu pour une moyenne
        lue = courbe.lire(self.T + courbe.PAS + 2)
        self.assertEqual((lue["fin"], lue["processeur"][-3:], lue["memoire"][-3:], lue["maintenant"]), (self.T + courbe.PAS, [None, 25, 75], [None, 50, 75], [None, 75]))

    def test_un_arret_laisse_un_trou_et_un_jour_efface_le_precedent(self):
        for apres in (0, 3, courbe.POINTS):
            self.passer(600, 1200)
            courbe.noter(self.T + apres * courbe.PAS)
        lue = courbe.lire(self.T + courbe.POINTS * courbe.PAS)
        self.assertEqual([i for i, x in enumerate(lue["processeur"]) if x is not None], [2, courbe.POINTS - 1])
        self.assertEqual(len(courbe._points), 2)

    def test_elle_survit_a_un_redemarrage_et_a_un_fichier_abime(self):
        self.passer(600, 1200)
        courbe.noter(self.T)
        courbe._points.clear()
        courbe.reprendre()
        self.assertEqual(courbe.lire(self.T)["processeur"][-1], 50)
        for abime in ("", "{", "7", '{"a": 1}', "[[1, 2]]", '[[1, "x", 2]]', "[[1, 200, 2]]"):
            commun.ecrire(reglages.CHARGE, abime)
            courbe.reprendre()
            self.assertEqual(courbe._points, {}, abime)

    def test_attendre_le_disque_n_est_pas_travailler(self):
        self.assertEqual(COMPTEURS("cpu  100 0 50 800 40 0 10 0 0 0\ncpu0 1 1 1 1 1"), (160, 1000))
        self.assertEqual(COMPTEURS(""), (0, 0))


COMPTEURS = courbe.compteurs  # la vraie : les essais ci-dessus donnent la leur
GABARIT = re.compile(r"@\w+@")  # ce qu'un gabarit de l'installation laisse au rendu


class Nginx(unittest.TestCase):
    def test_les_reseaux_de_la_page_seuls_et_aucun_autre_site(self):
        """/traitements.json se lit sans session : nginx ne l'ouvre qu'aux réseaux de la page, et à aucun autre site. La
        configuration est un gabarit de l'installation : ce qu'il écrit en clair est comparé aux réglages, ce qu'il laisse
        au rendu (`@…@`) se vérifie là où il est rendu."""
        conf = lire(NGINX)
        bloc = conf.split("location = /traitements.json {", 1)[1].split("\n    }\n", 1)[0]
        relais = re.findall(r"^\s*proxy_pass http://unix:([^;:\s]+)", conf, re.M)
        cible = re.search(r"^\s*proxy_pass http://unix:([^;:\s]+)", bloc, re.M)[1]
        self.assertEqual(relais.count(cible), 1)  # la socket de la machine ne sert qu'à cela
        self.assertTrue(cible == reglages.SOCKET_MACHINE or GABARIT.fullmatch(cible), cible)
        regles = re.findall(r"^\s*(allow|deny) ([^;]+);", re.sub(r"\{[^{}]*\}", "", bloc), re.M)  # les siennes, pas celles d'un bloc qu'il contient
        ouverts = [adresse for regle, adresse in regles if regle == "allow" and not GABARIT.fullmatch(adresse)]
        self.assertLessEqual(set(ouverts), set(reglages.PAGE_RESEAUX), ouverts)
        self.assertEqual(regles[-1:], [("deny", "all")], "ses règles d'accès finissent par « deny all; », écrit dans le gabarit")
        self.assertNotIn("Access-Control", bloc)


class Service(unittest.TestCase):
    def test_son_nom_et_sa_socket_viennent_des_reglages(self):
        self.assertEqual(f"{service.NOM}.service", reglages.MACHINE_UNITE)
        with mock.patch.object(serveur, "ServeurUnix") as ouvre, mock.patch.object(threading, "Thread"), mock.patch.object(commun, "dire"):
            service.main()
        self.assertEqual(ouvre.call_args.args, (reglages.SOCKET_MACHINE, service.Handler))

    def test_un_verrou_tenu_sans_annonce_ne_fige_pas_la_liste(self):
        """N'importe quel script peut prendre le verrou, et oublier de s'annoncer : la liste se construit quand même, sur la
        vraie machine. Une annonce restée d'un autre, déjà fini, n'est pas la sienne ; et rien ne dit qu'il travaille pour ce projet."""
        fini = subprocess.Popen([sys.executable, "-c", "pass"])
        fini.wait()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(reglages, "VERROU", f"{tmp}/v.lock"), mock.patch.object(reglages, "DETENTEUR", f"{tmp}/v.holder"), \
                mock.patch.object(reglages, "TRAITEMENTS", f"{tmp}/j.jsonl"), mock.patch.object(reglages, "PROFILS", {c: f"{tmp}/{c}" for c in reglages.PROFILS}), \
                mock.patch.object(rattachement, "branche_de", lambda path: "main"), mock.patch.dict(releve_github._github, {"prs": {}, "runs": []}), \
                open(f"{tmp}/v.lock", "a") as verrou:  # fmt: skip
            fcntl.flock(verrou, fcntl.LOCK_EX)
            for annonce in ("", f"{fini.pid}\t10:00:00\ttests : site, serveur\n"):
                with open(reglages.DETENTEUR, "w", encoding="utf-8") as f:
                    f.write(annonce)
                liste = service.construire()
                (tient,) = [x for x in liste["en_cours"] if x.get("verrou")]
                self.assertEqual((tient["genre"], tient["nom"], tient["etat"], tient["depuis"], tient["mo"], tient["groupe"]), ("autre", "Tâche lourde", "tourne", None, 0, "Tâche lourde"), annonce)
                self.assertEqual([(g["branche"], g["titre"]) for g in liste["taches"] if g["groupe"] == tient["groupe"]], [(None, None)])

    def test_l_apercu_se_mesure_dans_la_tranche_des_agents(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(reglages, "CGROUPS", tmp), mock.patch.object(reglages, "APERCU_STATE", f"{tmp}/apercu.json"), \
                mock.patch.dict(releve_github._github, {"prs": {}}):  # fmt: skip
            self.assertEqual(autres.apercu(), [])  # aucun module du projet ne prépare d'aperçu : rien
            for unite, octets in ((f"{reglages.APERCU_PREP}.service", 300 << 20), (reglages.APERCU_UNIT, 200 << 20)):
                os.makedirs(f"{tmp}/{reglages.SLICE}/{unite}")
                for nom, texte in (("cgroup.events", "populated 1\nfrozen 0\n"), ("memory.current", str(octets))):
                    with open(f"{tmp}/{reglages.SLICE}/{unite}/{nom}", "w", encoding="utf-8") as f:
                        f.write(texte)
            commun.ecrire_json(reglages.APERCU_STATE, {"branche": "tache/route", "debut": "2026-01-01T10:00:00Z"})
            (ligne,) = autres.apercu()
        self.assertEqual((ligne["genre"], ligne["mo"], ligne["verrou"], ligne["branche"]), ("preparation", 500, False, "tache/route"))

    def test_la_charge_se_lit_dans_la_tranche_des_agents(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(reglages, "CGROUPS", tmp), mock.patch.object(reglages, "SLICE", "robots.slice"):
            os.makedirs(f"{tmp}/robots.slice")
            for nom, octets in (("memory.current", 3900 << 20), ("memory.high", 4096 << 20)):
                with open(f"{tmp}/robots.slice/{nom}", "w", encoding="utf-8") as f:
                    f.write(str(octets))
            lue = mesure.machine()
        self.assertEqual((lue["agents_mo"], lue["agents_frein_mo"]), (3900, 4096))


if __name__ == "__main__":
    unittest.main()
