"""Les machines associées (atboard/ci/machines.py) : ajoutées par leur nom ssh, vérifiées, puis un passage pour de vrai à travers un faux ssh.

Ce faux ssh relit la ligne comme le ferait la machine d'en face (un shell), et note ses options. Rien ne sort de la machine.

    python3 -m unittest tests.test_machines"""

import os
import shutil
import subprocess
from unittest import mock

from atboard.ci import commande, enveloppe, lieux, machines, passages
from atboard.pr import tests as pr_tests
from atboard.socle import systeme
from tests.test_passages import AvecDepot
from tests.test_pr import regler

SSH = """#!/bin/sh
echo "$@" >>"$0.appels"
env >"$0.env"
if [ -f "$0.panne" ]; then cat "$0.panne" >&2; exit 255; fi
for derniere; do :; done
exec sh -c "$derniere"
"""
SUDO = '#!/bin/sh\n[ "$1" = -n ] && shift\nexec "$@"\n'
# Ce que ferait systemd-run, l'enveloppe en moins : ce qui suit ses options.
SYSTEMD_RUN = '#!/bin/sh\necho "$@" >>"$0.appels"\nwhile [ "$1" != python3 ]; do shift; done\nexec "$@"\n'
SYSTEMCTL = '#!/bin/sh\necho "$@" >>"$0.appels"\n[ "$1" = --version ] && echo "systemd 252 (252.39)"\nexit 0\n'


class AvecMachine(AvecDepot):
    def setUp(self):
        super().setUp()
        self.bin = f"{self.tmp}/bin"
        os.mkdir(self.bin)
        for nom, texte in (("ssh", SSH), ("sudo", SUDO), ("systemd-run", SYSTEMD_RUN), ("systemctl", SYSTEMCTL)):
            self.programme(nom, texte)
        self.poser(enveloppe, "PATH", f"{self.bin}:{enveloppe.PATH}")
        env = mock.patch.dict(os.environ, {"PATH": f"{self.bin}:{os.environ['PATH']}", "GH_TOKEN": "secret-de-l-outil"})
        env.start()
        self.addCleanup(env.stop)
        regler(self, TESTS_MEMOIRE="10M")
        self.poser(machines, "PLACE", 1)

    def programme(self, nom, texte):
        with open(f"{self.bin}/{nom}", "w", encoding="utf-8") as f:
            f.write(texte)
        os.chmod(f"{self.bin}/{nom}", 0o755)

    def panne(self, texte=""):
        with open(f"{self.bin}/ssh.panne", "w", encoding="utf-8") as f:
            f.write(texte)

    def appels(self, nom):
        with open(f"{self.bin}/{nom}.appels", encoding="utf-8") as f:
            return f.read()


class Ajouter(AvecMachine):
    def test_prete_elle_devient_un_lieu(self):
        machines.ajouter("atelier")
        vue = lieux.machines()["atelier"]
        self.assertEqual((vue["manque"], vue["coeurs"] > 0, vue["memoire"] > 0, vue["place"] > 0), ([], True, True, True))
        self.assertEqual(lieux.connus()["ssh:atelier"], "atelier")
        lieux.choisir("ssh:atelier")
        self.assertEqual((lieux.du_projet(), lieux.nom("ssh:atelier")), (("ssh:atelier", "page"), "atelier"))

    def test_ssh_ne_demande_ni_ne_transmet_rien(self):
        machines.ajouter("atelier")
        appel = self.appels("ssh")
        for option in ("BatchMode=yes", "ForwardAgent=no", "ForwardX11=no", "ClearAllForwardings=yes"):
            self.assertIn(option, appel)
        self.assertNotIn("StrictHostKeyChecking", appel)  # son empreinte se vérifie à la main, jamais acceptée d'ici
        with open(f"{self.bin}/ssh.env", encoding="utf-8") as f:
            self.assertNotIn("secret-de-l-outil", f.read())

    def test_un_nom_n_est_jamais_une_option_ni_une_commande(self):
        for nom in ("-oProxyCommand=id", "a b", "a;id", "$(id)", "", "moi@la", None, 3, "a\n"):
            with self.subTest(nom), self.assertRaises(ValueError):
                machines.ajouter(nom)
        self.assertFalse(os.path.exists(f"{self.bin}/ssh.appels"))
        self.assertEqual(lieux.machines(), {})

    def test_ce_qui_manque_se_dit_et_elle_ne_se_choisit_pas(self):
        regler(self, TESTS_COMMANDE=("outil-introuvable", "test"), TESTS_MEMOIRE="900T")
        self.programme("systemd-run", "#!/bin/sh\nexit 1\n")
        machines.ajouter("atelier")
        manque = " | ".join(lieux.machines()["atelier"]["manque"])
        self.assertIn("outil-introuvable n'y est pas installé", manque)
        self.assertIn("900T de mémoire", manque)
        with self.assertRaisesRegex(ValueError, "atelier n'est pas prête : outil-introuvable"):
            lieux.choisir("ssh:atelier")
        regler(self, TESTS_COMMANDE=("sh", "verifier.sh"), TESTS_MEMOIRE="10M")
        machines.ajouter("atelier")
        self.assertIn("elle refuse l'enveloppe", lieux.machines()["atelier"]["manque"][0])

    def test_injoignable_elle_ne_s_ajoute_pas_et_dit_pourquoi(self):
        for dit, attendu in (("Host key verification failed.", "« ssh atelier »"), ("root@atelier: Permission denied (publickey).", "elle refuse la connexion"),
                             ("ssh: Could not resolve hostname atelier", "configuration ssh"), ("une panne inconnue", "une panne inconnue")):  # fmt: skip
            self.panne(dit + "\n")
            with self.subTest(dit), self.assertRaisesRegex(ValueError, attendu):
                machines.ajouter("atelier")
        self.assertEqual(lieux.machines(), {})

    def test_deja_la_une_panne_la_dit_pas_prete_sans_l_oublier(self):
        machines.ajouter("atelier")
        lieux.choisir("ssh:atelier")
        self.panne("ssh: connect to host atelier port 22: Connection timed out\n")
        machines.ajouter("atelier")
        self.assertEqual(lieux.machines()["atelier"]["manque"], ["elle ne répond pas"])
        self.assertEqual(lieux.du_projet()[0], "ssh:atelier")  # le choix reste : un passage dira pourquoi il n'a pas tourné

    def test_retiree_ce_qui_la_nommait_revient_a_github(self):
        machines.ajouter("atelier")
        lieux.choisir("ssh:atelier")
        lieux.choisir_pr(8, "ssh:atelier")
        passages.ouvrir(self.sha, pr=7, lieu="ssh:atelier")
        with self.assertRaisesRegex(ValueError, "arrête-les d'abord"):
            machines.retirer("atelier")
        pr_tests.arreter(self.sha)
        machines.retirer("atelier")
        self.assertEqual((lieux.du_projet()[0], lieux.lire()), ("github", {"prs": {}, "machines": {}}))


class Passer(AvecMachine):
    def setUp(self):
        super().setUp()
        machines.ajouter("atelier")
        lieux.choisir("ssh:atelier")

    def passage(self, script):
        sha = self.commit(script)
        passages.ouvrir(sha, pr=7, lieu="ssh:atelier")
        passages.noter(sha, pid=os.getpid(), depart=systeme.depart(os.getpid()))
        return sha, machines.passer_sur("atelier", sha, commande.Voulue(("sh", "verifier.sh")))

    def test_la_copie_part_et_l_issue_revient(self):
        sha, rendu = self.passage("echo \"d'ici\"; test -z \"$GH_TOKEN\"\n")
        self.assertEqual((rendu["etat"], rendu["code"], passages.lire_journal(sha).strip()), (passages.REUSSI, 0, "d'ici"))
        ligne = self.appels("systemd-run").splitlines()[-1]
        self.assertIn("DynamicUser=yes", ligne)
        self.assertNotIn("BindsTo", ligne)  # l'unité d'ici n'existe pas là-bas
        self.assertNotIn("stop", self.appels("systemctl"))
        self.assertEqual(self.passage("exit 3\n")[1]["etat"], passages.ECHOUE)

    def test_coupee_en_route_ce_qui_y_tourne_s_arrete(self):
        self.programme("systemd-run", "#!/bin/sh\necho 'connexion perdue' >&2\nexit 255\n")
        sha, rendu = self.passage("exit 0\n")
        self.assertEqual((rendu["etat"], rendu["dit"]), (passages.IMPOSSIBLE, "rien n'a tourné : connexion perdue"))
        self.assertIn(f"tests-env-{sha[:12]}.service", self.appels("systemctl"))

    def test_l_unite_du_passage_va_ou_il_a_ete_demande(self):
        for lieu, attendu in (("ssh:atelier", "atelier"), ("ici", None)):
            with mock.patch.object(pr_tests, "relire", lambda n: self.pr()), mock.patch.object(pr_tests.github, "fetch_pr_head", lambda pr: self.sha), \
                 mock.patch.object(pr_tests.github, "pr_files", lambda sha: []), mock.patch.object(pr_tests.machines, "passer_sur", lambda nom, *_: nom), \
                 mock.patch.object(pr_tests.passer, "ici", lambda *_: None):  # fmt: skip
                self.assertEqual(pr_tests._faire("7", self.sha, lieu), attendu)


class Script(AvecMachine):
    def test_il_se_lit_partout(self):
        for shell in filter(shutil.which, ("sh", "dash", "bash")):
            self.assertEqual(subprocess.run([shell, "-n"], input=machines.SCRIPT, text=True, capture_output=True).stderr, "")


del AvecDepot, AvecMachine  # leurs tests sont ceux de qui en hérite
