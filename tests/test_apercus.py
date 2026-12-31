"""Plusieurs aperçus à la fois (atboard/apercu/ouverts.py, commande.py) : le protocole, l'éviction, deux demandes simultanées, et le module
d'un seul commit, qui continue comme avant. Le module d'exemple sert pour de vrai ; seul systemd est joué (`Machine`).

    python3 -m unittest tests.test_apercus
"""

import contextlib
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from unittest import mock

from atboard.apercu import bornes, commande, etat, ouverts
from atboard.machine import autres, releve_github
from atboard.pr import github, rendu
from atboard.socle import commun, modules, reglages
from atboard.versions import apercus, lancer
from tests import OUTIL, lire

sys.path.insert(0, f"{OUTIL}/exemples")
from module_apercu import apercu as exemple  # noqa: E402

A, B, C, D = ("a" * 40, "b" * 40, "c" * 40, "d" * 40)


def port_libre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Machine(unittest.TestCase):
    """Une machine sans systemd : une unité est un cgroup écrit ici. `serveurs` : les processus lancés pour de bon."""

    MAX = 3

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp, self.serveurs, self.arrets, self.prepares = tmp.name, {}, [], []
        for nom, valeur in {"CGROUPS": f"{self.tmp}/cg", "APERCU_STATE": f"{self.tmp}/run/apercu.json", "APERCU_ACTIF": f"{self.tmp}/actif", "APERCU_DUREES": f"{self.tmp}/durees.json", "APERCU_PORT": port_libre(),
                            "STATE": f"{self.tmp}/etat", "AJUSTES": "", "APERCU_MAX": self.MAX, "APP_MAIN": "http://127.0.0.1:5173"}.items():  # fmt: skip
            self.poser(reglages, nom, valeur)
        self.poser(modules, "plusieurs_apercus", lambda: ("tests.test_apercus:preparer", "tests.test_apercus:ranger"))
        self.poser(ouverts, "tetes_de_main", lambda: set())
        self.poser(bornes, "qui", lambda: (bornes.PERSONNE, ""))  # ces tests peuvent être lancés par un agent, depuis son worktree
        self.poser(commun, "run", self.run_)
        Machine.ici = self
        self.addCleanup(lambda: [self.arreter(u) for u in list(self.serveurs)])  # en dernier, donc joué AVANT que CGROUPS redevienne le vrai

    def poser(self, ou, nom, valeur):
        patch = mock.patch.object(ou, nom, valeur)
        patch.start()
        self.addCleanup(patch.stop)

    def run_(self, cmd, **_):
        self.assertEqual(cmd[:2], ["systemctl", "stop"])
        self.arrets.append(cmd[2])
        self.arreter(cmd[2])

    def peupler(self, unite, *pids):
        dossier = f"{reglages.CGROUPS}/{reglages.SLICE}/{unite}"
        os.makedirs(dossier, exist_ok=True)
        commun.ecrire(f"{dossier}/cgroup.events", f"populated {int(bool(pids))}\n")
        commun.ecrire(f"{dossier}/cgroup.procs", "".join(f"{p}\n" for p in pids))

    def arreter(self, unite):
        if unite in self.serveurs:
            serveur = self.serveurs.pop(unite)
            if isinstance(serveur, socket.socket):
                serveur.close()
            else:
                serveur.kill()
                serveur.wait()
        self.peupler(unite)

    def servir(self, sha, ou=None):
        """Le serveur de ce commit écoute, à son adresse (ou `ou`), et sa préparation finit."""
        prise = socket.create_server((ou or "127." + self.x(sha)["adresse"], ouverts.port()))
        prepare, serveur = ouverts.unites(sha)
        self.serveurs[serveur] = prise
        self.peupler(serveur, os.getpid())
        return prepare

    def x(self, sha):
        return json.loads(lire_(reglages.APERCU_STATE))["apercus"].get(sha)

    def ouvrir(self, sha, **options):
        """Un aperçu demandé, puis prêt."""
        ouverts.demander(sha, **options)
        prepare = self.servir(sha)
        self.assertTrue(ouverts.noter(sha, etat="pret"))
        self.peupler(prepare)

    def vieillir(self, sha, secondes, personne=False):
        with ouverts._changer() as state:
            for cle in ("regarde", *(["personne"] if personne else [])):
                state["apercus"][sha][cle] -= secondes

    def servis(self):
        return {x["sha"] for x in ouverts.constater()["apercus"] if x["etat"] == "pret"}

    def temoins(self):
        return set(os.listdir(reglages.APERCU_ACTIF)) if os.path.isdir(reglages.APERCU_ACTIF) else set()


def lire_(chemin):
    with open(chemin, encoding="utf-8") as f:
        return f.read()


def preparer(sha, adresse):
    Machine.ici.prepares.append((sha, adresse))
    Machine.ici.peupler(ouverts.unites(sha)[0], os.getpid())


def ranger(sha):
    Machine.ici.prepares.append(("range", sha))


class Protocole(Machine):
    def test_ouvrir_un_apercu_n_eteint_pas_les_autres(self):
        self.ouvrir(A)
        self.ouvrir(B)
        self.assertEqual((self.servis(), self.arrets), ({A, B}, []))
        self.assertEqual(self.temoins(), {self.x(A)["adresse"], self.x(B)["adresse"]})  # deux adresses relayées à la fois
        self.assertEqual([x["sha"] for x in ouverts.constater()["apercus"]], [B, A])  # le dernier regardé d'abord

    def test_l_etat_de_chacun_va_de_la_demande_a_pret(self):
        x = ouverts.demander(A, libelle="Tri", branche="tache/tri", pr=7)
        self.assertEqual([x[k] for k in ("etat", "etape", "sha", "libelle", "branche", "pr", "servi")], ["preparation", "version", A, "Tri", "tache/tri", 7, False])
        self.assertRegex(x["adresse"], reglages.ADRESSE_RE)
        self.assertTrue(ouverts.noter(A, etape="construction"))
        self.assertEqual((ouverts.constater()["apercus"][0]["etape"], self.temoins()), ("construction", set()))
        self.servir(A)
        ouverts.noter(A, servi=True)  # ouvrable avant d'être prêt
        (x,) = ouverts.constater()["apercus"]
        self.assertEqual((x["etat"], x["servi"], self.temoins()), ("preparation", True, {x["adresse"]}))
        ouverts.noter(A, etat="pret")
        (x,) = ouverts.constater()["apercus"]
        self.assertTrue(x["etat"] == "pret" and x["pret"] and x["debut"] and x["maj"])
        self.assertEqual(set(x), set(ouverts.PUBLICS))
        for faux in ({"etat": "parti"}, {"adresse": "1.2.3"}, {"regarde": 0}):
            with self.assertRaises(ValueError):
                ouverts.noter(A, **faux)
        self.assertFalse(ouverts.noter(B, etat="echec"))  # fermé, ou jamais demandé : le module s'arrête

    def test_une_adresse_n_est_jamais_a_deux_commits(self):
        self.ouvrir(A)
        adresse = self.x(A)["adresse"]
        ouverts.fermer(A)
        self.assertEqual((self.temoins(), ouverts.constater()["apercus"]), (set(), []))
        self.poser(ouverts.hashlib, "sha256", lambda octets: mock.Mock(digest=lambda: bytes([9, 9, int(octets.rpartition(b":")[2])])))  # deux commits au même tirage
        state = {"adresses": {}}
        premiere, seconde = ouverts._adresse(state, A), ouverts._adresse(state, B)
        self.assertNotEqual(premiere, seconde)
        self.assertEqual((ouverts._adresse(state, A), ouverts._adresse(state, B)), (premiere, seconde))
        self.assertRegex(adresse, reglages.ADRESSE_RE)

    def test_le_meme_commit_rouvert_reprend_son_adresse(self):
        self.ouvrir(A)
        adresse = self.x(A)["adresse"]
        ouverts.fermer(A)
        self.ouvrir(B)
        self.ouvrir(A)
        self.assertEqual(self.x(A)["adresse"], adresse)

    def test_qui_ecoute_partout_ne_repond_pas_pour_un_autre(self):
        """Le code d'un aperçu peut écouter sur toutes les adresses locales : aucun témoin ne naît sur sa réponse."""
        ouverts.demander(A)
        self.servir(A, "0.0.0.0")
        with self.assertRaisesRegex(RuntimeError, "n'écoute pas"):
            ouverts.noter(A, etat="pret")
        self.assertEqual((self.temoins(), ouverts.constater()["apercus"][0]["etat"]), (set(), "preparation"))

    def test_l_adresse_tenue_par_un_autre_apercu_ne_compte_pas(self):
        ouverts.demander(A)
        self.servir(A)
        self.peupler(ouverts.unites(A)[1], 1)  # la prise est à un processus d'ailleurs
        with self.assertRaises(RuntimeError):
            ouverts.noter(A, servi=True)

    def test_un_serveur_mort_ne_se_relaie_plus(self):
        self.ouvrir(A)
        self.arreter(ouverts.unites(A)[1])
        self.assertEqual((ouverts.constater()["apercus"], self.temoins(), ouverts.prets()), ([], set(), set()))
        ouverts.demander(A)  # redemandé : préparé de nouveau
        self.assertEqual([s for s, _ in self.prepares if s == A], [A, A])

    def test_une_preparation_morte_a_echoue_et_ne_repart_qu_a_la_demande(self):
        ouverts.demander(A)
        self.peupler(ouverts.unites(A)[0])
        self.assertEqual([ouverts.constater()["apercus"][0][k] for k in ("etat", "message")], ["echec", "préparation interrompue"])
        self.assertEqual((ouverts.demander(A)["etat"], len(self.prepares)), ("echec", 1))  # un agent qui redemande lit l'échec, sans boucle
        self.assertEqual(ouverts.demander(A, refaire=True)["etat"], "preparation")

    def test_un_module_qui_casse_donne_son_erreur(self):
        self.poser(modules, "plusieurs_apercus", lambda: ("tests.test_apercus:absente", ""))
        x = ouverts.demander(A)
        self.assertEqual((x["etat"], "absente" in x["message"]), ("echec", True))

    def test_construit_d_avance(self):
        ouverts.construits([A, B])
        self.assertEqual(ouverts.constater(), {"apercus": [], "construits": [A, B], "max": 3})
        ouverts.construits([B])
        self.assertEqual(ouverts.constater()["construits"], [B])
        with self.assertRaises(ValueError):
            ouverts.construits(["abc1234"])

    def test_les_unites_que_lance_l_outil(self):
        ouverts.demander(A)
        lances = []
        self.poser(commun, "run", lambda cmd, **_: lances.append(cmd))
        ouverts.lancer_preparation(A, ["outil", "$x"], dossier="/d", env={"K": "v"}, proprietes=["MemoryMax=2G"])
        ouverts.lancer_serveur(A, ["serveur"])
        prepare, sert = lances
        self.assertTrue({f"--unit=atboard-apercu-prep-{A[:12]}.service", f"--slice={reglages.SLICE}", "--property=MemoryMax=2G", "--working-directory=/d", "--setenv=K=v"} <= set(prepare))
        self.assertEqual(prepare[-2:], ["outil", "$$x"])
        self.assertIn(f"--unit=atboard-apercu-{A[:12]}.service", sert)
        self.assertIn(f"--property=ExecStopPost=+/bin/rm -f {reglages.APERCU_ACTIF}/{self.x(A)['adresse']}", sert)  # `+` : en root, quel que soit le compte du serveur
        with self.assertRaises(RuntimeError):
            ouverts.lancer_serveur(B, ["serveur"])  # fermé entre-temps

    def test_l_etat_de_l_autre_protocole_ne_se_melange_pas(self):
        commun.ecrire_json(reglages.APERCU_STATE, {"etat": "pret", "sha": A, "adresse": "1.2.3"})
        etat.set_active_address("1.2.3")
        self.peupler(reglages.APERCU_UNIT, os.getpid())
        self.assertEqual((ouverts.constater()["apercus"], ouverts.ecrits()), ([], False))
        ouverts.demander(B)  # le module vient de passer à plusieurs : ce que l'ancien servait s'éteint
        self.assertEqual((self.arrets, self.temoins(), etat.constater()), ([reglages.APERCU_UNIT], set(), {"etat": "aucun"}))

    def test_la_machine_en_montre_une_ligne_chacun(self):
        self.poser(autres, "cgroup_mo", lambda *unites: len(unites))
        with mock.patch.dict(releve_github._github, {"prs": {}}):
            self.ouvrir(A, branche="tache/a")
            ouverts.demander(B, branche="tache/b")
            self.assertEqual([(x["genre"], x["branche"]) for x in autres.apercu()], [("preparation", "tache/b"), ("apercu", "tache/a")])
        self.assertTrue(all(ouverts.UNITE_RE.search(f"/{reglages.SLICE}/{u}") for u in ouverts.unites(A)))
        self.assertIsNone(ouverts.UNITE_RE.search(f"/{reglages.SLICE}/{reglages.APERCU_UNIT}"))


class Eviction(Machine):
    MAX = 2

    def test_cede_celui_qui_n_a_pas_ete_regarde_depuis_le_plus_longtemps(self):
        self.ouvrir(A)
        self.ouvrir(B)
        self.assertTrue(ouverts.regarder(A))
        adresse = self.x(B)["adresse"]
        ouverts.demander(C)
        self.assertEqual((self.servis(), self.arrets), ({A}, [ouverts.unites(B)[1]]))
        self.assertNotIn(adresse, self.temoins())
        self.assertIn(("range", B), self.prepares)

    def test_ni_main_ni_celui_qu_une_personne_vient_d_ouvrir(self):
        self.ouvrir(A)
        self.ouvrir(B)
        self.vieillir(A, 7200)
        self.poser(ouverts, "tetes_de_main", lambda: {A})
        ouverts.regarder(B, personne=True)
        with self.assertRaisesRegex(RuntimeError, "2 aperçus déjà ouverts"):
            ouverts.demander(C)
        self.assertEqual((self.servis(), self.arrets, self.x(C)), ({A, B}, [], None))
        self.vieillir(B, ouverts.RECENT + 1, personne=True)  # ouvert il y a plus d'une heure : il cède, main toujours pas
        ouverts.demander(C)
        self.assertEqual(self.servis(), {A})

    def test_une_preparation_ne_cede_pas(self):
        ouverts.demander(A)
        ouverts.demander(B)
        with self.assertRaises(RuntimeError):
            ouverts.demander(C)
        self.assertEqual(ouverts.demander(A)["etat"], "preparation")  # déjà ouvert : rien à céder

    def test_ce_qui_ne_tourne_plus_ne_prend_pas_de_place(self):
        self.ouvrir(A)
        ouverts.demander(B)
        self.peupler(ouverts.unites(B)[0])  # échec
        ouverts.demander(C)
        self.assertEqual((self.servis(), self.arrets), ({A}, []))

    def test_un_apercu_qui_ne_s_eteint_pas_se_dit_et_ne_se_relaie_plus(self):
        self.ouvrir(A)
        self.poser(commun, "run", lambda *a, **k: None)
        with self.assertRaisesRegex(RuntimeError, "ne s'éteint pas"):
            ouverts.fermer(A)
        self.assertEqual((ouverts.constater()["apercus"][0]["etat"], self.temoins()), ("echec", set()))


class Simultane(Machine):
    def test_deux_demandes_du_meme_commit_n_en_preparent_qu_un(self):
        """Deux processus, ou deux fils : le verrou est le même. La seconde rend l'aperçu de la première."""
        lent = threading.Event()

        def preparer_lentement(chemin, *args):
            lent.wait(0.2)
            preparer(*args)

        self.poser(ouverts, "_appeler", preparer_lentement)
        vus, fils = [], []
        for _ in range(6):
            fils.append(threading.Thread(target=lambda: vus.append(ouverts.demander(A))))
            fils[-1].start()
        time.sleep(0.05)
        self.assertEqual(ouverts.constater()["apercus"][0]["etat"], "preparation")  # la page lit pendant ce temps : ni échec, ni attente
        for fil in fils:
            fil.join(10)
        self.assertEqual((len(self.prepares), {x["etat"] for x in vus}, len({x["adresse"] for x in vus}), len(vus)), (1, {"preparation"}, 1, 6))

    def test_deux_commits_a_la_fois_ne_perdent_rien(self):
        fils = [threading.Thread(target=ouverts.demander, args=(sha,)) for sha in (A, B, C)]
        for fil in fils:
            fil.start()
        for fil in fils:
            fil.join(10)
        self.assertEqual({x["sha"] for x in ouverts.constater()["apercus"]}, {A, B, C})


class Depot(Machine):
    """Un dépôt inventé : main, et la tâche « tri »."""

    def setUp(self):
        super().setUp()
        self.depot = f"{self.tmp}/projet"
        propre = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null"}

        def git(*args):
            cmd = ["git", "-C", self.depot, "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args]
            return subprocess.run(cmd, env=propre, check=True, capture_output=True, text=True).stdout.strip()

        os.makedirs(self.depot)
        git("init", "-q", "-b", "main")
        with open(f"{self.depot}/index.html", "w", encoding="utf-8") as f:
            f.write("main")
        git("add", ".")
        git("commit", "-q", "-m", "un")
        self.main = git("rev-parse", "HEAD")
        git("switch", "-q", "-c", "tache/tri")
        with open(f"{self.depot}/index.html", "w", encoding="utf-8") as f:
            f.write("le tri")
        git("commit", "-q", "-a", "-m", "deux")
        self.tri = git("rev-parse", "HEAD")
        git("switch", "-q", "main")
        git("worktree", "add", "-q", f"{self.tmp}/taches/tri", "tache/tri")
        self.vrai = subprocess.run
        self.poser(commun, "run", self.git_ou_systemd)
        for nom, valeur in {"MAIN": self.depot, "WT_PREFIXES": (f"{self.tmp}/taches/",)}.items():
            self.poser(reglages, nom, valeur)
        self.prs = {}
        self.poser(github, "prs", lambda: self.prs)

    def git_ou_systemd(self, cmd, cwd=None, check=True, quiet=False, **_):
        if cmd[0] == "systemctl":
            return self.run_(cmd)
        done = self.vrai(cmd, cwd=cwd or self.depot, capture_output=True, text=True)
        if check and done.returncode:
            raise RuntimeError(done.stderr)
        return done if quiet else done.stdout.strip()

    def dire(self, *argv):
        sortie = io.StringIO()
        with contextlib.redirect_stdout(sortie):
            code = commande.cmd_apercu(list(argv))
        return code, sortie.getvalue()

    def json(self, *argv):
        code, dit = self.dire(*argv, "--json")
        return code, json.loads(dit)


class Commande(Depot):
    """`atboard apercu`, avec un module qui sert plusieurs versions."""

    def test_une_tache_une_pr_une_branche_un_commit_sont_la_meme_version(self):
        self.poser(commande.depot, "gh", lambda *a: {"number": 12, "headRefName": "tache/tri", "headRefOid": self.tri, "isCrossRepository": False})
        for cible in ("tri", "#12", "12", "tache/tri", self.tri, self.tri[:9]):
            self.assertEqual((commande.trouver(cible)["sha"], commande.trouver(cible)["branche"]), (self.tri, "tache/tri"), cible)
        for cible in ("inconnue", "e" * 40):
            with self.assertRaisesRegex(RuntimeError, "ni une tâche"):
                commande.trouver(cible)

    def test_une_branche_a_la_version_de_sa_pr_ouverte(self):
        """Ce que la page montre d'elle, même si le travail local est plus avancé."""
        self.prs["tache/tri"] = {"number": 12, "state": "OPEN", "headRefName": "tache/tri", "headRefOid": self.main, "isCrossRepository": False}
        self.assertEqual((commande.trouver("tri")["sha"], commande.trouver("tri")["pr"]), (self.main, 12))
        self.prs["tache/tri"]["state"] = "MERGED"
        self.assertEqual(commande.trouver("tri")["sha"], self.tri)

    def test_le_geste_prepare_puis_rend_l_adresse(self):
        code, dit = self.json("tri")
        self.assertEqual((code, dit["etat"], dit["adresse"], dit["sha"], dit["libelle"]), (0, "preparation", None, self.tri, "tri"))
        self.peupler(self.servir(self.tri), os.getpid())
        ouverts.noter(self.tri, etat="pret")
        attendu = f"http://127.{self.x(self.tri)['adresse']}:{ouverts.port()}/"
        self.assertEqual([self.json(cible)[1]["adresse"] for cible in ("tri", self.tri)], [attendu, attendu])
        self.assertEqual(len(self.prepares), 1)
        code, dit = self.dire("tri")
        self.assertEqual((code, attendu in dit, "prêt" in dit), (0, True, True))
        self.assertEqual([x["adresse"] for x in self.json()[1]["apercus"]], [attendu])

    def test_main_est_deja_servi_par_l_app(self):
        self.assertEqual([self.json("main")[1][k] for k in ("etat", "adresse", "sha")], ["pret", "http://127.0.0.1:5173", self.main])
        self.assertEqual(self.prepares, [])

    def test_un_echec_se_lit_en_json_et_se_retente(self):
        self.json("tri")
        ouverts.noter(self.tri, etat="echec", message="npm : 1")
        code, dit = self.json("tri")
        self.assertEqual((code, dit["etat"], dit["message"]), (1, "echec", "npm : 1"))
        self.assertIn("--refaire", self.dire("tri")[1])
        self.assertEqual(self.json("tri", "--refaire")[1]["etat"], "preparation")
        code, dit = self.json("inconnue")
        self.assertEqual((code, dit["etat"], dit["sha"]), (1, "echec", None))

    def test_en_eteindre_un_ou_tous(self):
        self.ouvrir(self.tri, branche="tache/tri")
        self.ouvrir(B)
        self.ouvrir(C, branche="tache/autre", pr=12)
        self.assertEqual((self.dire("stop", "#12")[0], self.servis()), (0, {self.tri, B}))  # la PR a pu avancer depuis : c'est l'aperçu ouvert qui se ferme
        with self.assertRaisesRegex(RuntimeError, "dis lequel"):
            self.dire("stop")
        self.assertEqual(self.dire("stop", "tri"), (0, "aperçu éteint\n"))
        self.assertEqual(self.servis(), {B})
        self.dire("stop", "--tout")
        self.assertEqual((self.servis(), self.dire()[1]), (set(), "Aucun aperçu ouvert.\n"))

    def test_l_exemple_de_la_documentation_sert_pour_de_vrai(self):
        """Le module d'exemple : deux versions construites depuis git, servies ensemble, puis rangées."""
        self.poser(modules, "plusieurs_apercus", lambda: ("module_apercu.apercu:preparer", "module_apercu.apercu:ranger"))
        self.poser(exemple, "DOSSIER", f"{self.tmp}/constructions")
        self.poser(reglages, "APP_MAIN", "")  # main aussi se prépare ici : deux versions
        fils = []

        def lancer_(unite, _titre, cmd, _dossier, _env, _proprietes):
            if "-prep-" in unite:
                self.peupler(unite, os.getpid())
                fils.append(threading.Thread(target=lambda: (exemple.cmd_construire(cmd[2:]), self.peupler(unite))))
                fils[-1].start()
            else:
                self.serveurs[unite] = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self.peupler(unite, self.serveurs[unite].pid)

        self.poser(ouverts, "_lancer", lancer_)
        self.json("tri")
        self.json("main")
        for fil in fils:
            fil.join(30)
        lus = {}
        for cible in ("tri", "main"):
            dit = self.json(cible)[1]
            self.assertEqual(dit["etat"], "pret", dit)
            with urllib.request.urlopen(dit["adresse"], timeout=10) as r:
                lus[cible] = r.read().decode()
        self.assertEqual((lus, len(fils)), ({"tri": "le tri", "main": "main"}, 2))
        self.dire("stop", "tri")
        self.assertEqual((ouverts.prets(), sorted(ouverts.constater()["construits"])), ({self.main}, sorted([self.main, self.tri])))

    def test_l_exemple_ecrit_est_celui_qui_tourne(self):
        guide = lire("docs/modules.md")
        for fichier in ("__init__.py", "apercu.py"):
            self.assertIn(f"```python\n{lire(f'exemples/module_apercu/{fichier}')}```", guide)


RECUS = []


def ancienne(argv):
    RECUS.append(argv)
    return 0


class Ancien(Depot):
    """Un module écrit pour un seul commit : sa commande reçoit ce qu'elle a toujours reçu."""

    def setUp(self):
        super().setUp()
        RECUS.clear()
        self.poser(modules, "plusieurs_apercus", lambda: None)
        self.poser(modules, "commandes", lambda: {"apercu": ("tests.test_apercus:ancienne", "")})

    def test_sa_commande_passe_telle_quelle(self):
        for argv in ([A, "--detache"], [A], ["stop"], [], ["--a-lui", "x"], ["stop", "--json"]):
            commande.cmd_apercu(argv)
        self.assertEqual(RECUS, [[A, "--detache"], [A], ["stop"], [], ["--a-lui", "x"], ["stop", "--json"]])

    def test_json_y_ajoute_le_meme_geste(self):
        dit = self.json("tri")[1]
        self.assertEqual([dit[k] for k in ("etat", "adresse", "sha")], ["preparation", None, self.tri])
        self.assertEqual(RECUS, [[self.tri, "--detache"]])
        commun.ecrire_json(reglages.APERCU_STATE, {"etat": "pret", "sha": self.tri, "adresse": "1.2.3", "servi": True})
        self.peupler(reglages.APERCU_UNIT, os.getpid())
        self.assertEqual([self.json("tri")[1][k] for k in ("etat", "adresse")], ["pret", f"http://127.1.2.3:{ouverts.port()}/"])
        self.assertEqual((len(RECUS), len(self.json()[1]["apercus"])), (1, 1))

    def test_sans_module_il_n_y_a_pas_d_apercu(self):
        self.poser(modules, "commandes", dict)
        with self.assertRaisesRegex(RuntimeError, "pas d'aperçu"):
            commande.cmd_apercu([A])


class Page(Machine):
    """Ce que le service de la page en fait."""

    def setUp(self):
        super().setUp()
        self.poser(modules, "capacites", lambda: frozenset({"apercu"}))
        self.poser(rendu, "OUVERTS", f"{self.tmp}/ouverts.json")

    def test_choisir_porte_sur_le_commit_exact_et_servi(self):
        self.ouvrir(A)
        self.ouvrir(B)
        cookie, err = apercus.choose_preview(A, True)
        self.assertTrue(cookie.startswith(f"{reglages.TEMOIN_VUE}=apercu.{self.x(A)['adresse']}; Path=/; ") and err is None)
        self.assertEqual(set(apercus.previews_opened()), {A})  # la fusion demande CE commit : B, servi à côté, n'a pas été ouvert
        self.assertTrue(self.x(A)["personne"] and not self.x(B).get("personne"))
        for sha in (A[:12], C, ""):
            self.assertEqual(apercus.choose_preview(sha, True), (None, "cet aperçu est éteint"))
        ouverts.fermer(A)
        self.assertEqual(apercus.choose_preview(A, True), (None, "cet aperçu est éteint"))

    def test_en_preparation_ou_par_un_autre_ne_compte_pas_comme_ouvert(self):
        ouverts.demander(A)
        self.assertEqual(apercus.choose_preview(A, True), (None, "cet aperçu n'est pas prêt"))
        self.ouvrir(B)
        self.assertIsNone(apercus.choose_preview(B, False)[1])
        self.assertEqual(apercus.previews_opened(), {})

    def test_la_page_passe_par_la_meme_commande(self):
        lances = []
        self.poser(lancer, "run_atboard", lambda *a, **_: (lances.append(a), (0, '{"etat": "preparation"}', "") if A in a else (1, '{"message": "3 aperçus déjà ouverts"}', ""))[1])
        self.poser(apercus.depot, "has_commit", lambda sha: True)
        self.poser(apercus.depot, "git", lambda *a, **_: a[1])
        self.assertEqual((apercus.start_preview(A), apercus.start_preview(B)), ((A, None), (None, "3 aperçus déjà ouverts")))
        self.assertEqual((apercus.stop_preview(A), apercus.stop_preview("--tout"), apercus.stop_preview()), (None, "quel aperçu ?", "quel aperçu ?"))
        self.assertEqual(lances, [("apercu", A, "--json", "--personne", "--refaire"), ("apercu", B, "--json", "--personne", "--refaire"), ("apercu", "stop", A)])


if __name__ == "__main__":
    unittest.main()
