"""Les comptes : N dossiers de Claude Code, aucun nom particulier ; le programme de Codex ; le serveur Remote Control d'un compte.

    python3 -m unittest tests.test_comptes
"""

import glob
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from atboard.socle import commun, reglages, systeme
from atboard.taches import lancement, rc, trouver
from tests import OUTIL, lire

# Une installation à trois comptes, nommés autrement que ceux des réglages des tests : rien ne tient à un nom, ni à leur nombre.
TROIS = {"alpha": reglages.CLAUDE_NATIF, "beta": "/comptes/beta", "gamma": "/comptes/avec espace"}
AUTRE = {"PROFILS": TROIS, "COMPTE_DEFAUT": "alpha", "COMPTE_CLAUDE": "alpha", "RC_CAPACITY": {"alpha": 3, "beta": 1, "gamma": 8},
         "MODELES": {nom: ("opus", "sonnet") for nom in TROIS}, "NOMS_COMPTES": {"alpha": "Alpha", "beta": "Bêta", "gamma": "Gamma"}, "AUTRES": {}}  # fmt: skip


class Remplace(unittest.TestCase):
    def remplacer(self, module, nom, valeur):
        patch = mock.patch.object(module, nom, valeur)
        patch.start()
        self.addCleanup(patch.stop)

    def autre_installation(self):
        for nom, valeur in AUTRE.items():
            self.remplacer(reglages, nom, valeur)

    def dossier(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return os.path.realpath(tmp.name)


class Comptes(Remplace):
    def setUp(self):
        self.autre_installation()

    def test_un_compte_est_un_dossier_de_claude_code(self):
        self.assertIsNone(systeme.dossier_claude("alpha"))  # le dossier natif : Claude Code le prend de lui-même
        self.assertEqual(systeme.dossier_claude("beta"), "/comptes/beta")
        dossiers = (None, "", reglages.CLAUDE_NATIF + "/", "/comptes/beta", "/comptes/avec espace/", "/comptes/beta-ancien", "/ailleurs")
        self.assertEqual([systeme.compte_du_dossier(d) for d in dossiers], ["alpha", "alpha", "alpha", "beta", "gamma", "alpha", "alpha"])
        with self.assertRaises(KeyError):
            systeme.dossier_claude("delta")

    def test_le_compte_d_un_processus_se_lit_dans_son_environnement(self):
        environ = lambda **variables: b"\0".join(f"{k}={v}".encode() for k, v in variables.items()) + b"\0"  # noqa: E731
        self.assertEqual(systeme.compte_de_l_environnement(environ(HOME="/x", CLAUDE_CONFIG_DIR="/comptes/beta", PATH="/bin")), "beta")
        self.assertEqual(systeme.compte_de_l_environnement(environ(CLAUDE_CONFIG_DIR="/comptes/avec espace/")), "gamma")
        for sans in (environ(HOME="/x"), b"", environ(CLAUDE_CONFIG_DIR="")):
            self.assertEqual(systeme.compte_de_l_environnement(sans), "alpha")
        # Ni une variable d'un autre nom, ni une valeur qui en parle, ni le dossier voisin.
        for faux in (environ(MON_CLAUDE_CONFIG_DIR="/comptes/beta"), environ(NOTE="CLAUDE_CONFIG_DIR=/comptes/beta"), environ(CLAUDE_CONFIG_DIR="/comptes/beta-ancien")):
            self.assertEqual(systeme.compte_de_l_environnement(faux), "alpha")

    def test_l_environnement_d_une_session_ne_garde_rien_de_qui_la_lance(self):
        herite = {"CLAUDE_CONFIG_DIR": "/un/autre", "ANTHROPIC_API_KEY": "celle-du-lanceur", "TMUX": "/s,1,0", "BASH_ENV": "/x", "ENV": "/y", "HOME": "/ailleurs", "GARDEE": "oui"}
        with mock.patch.dict(os.environ, herite):
            natif, autre = systeme.claude_env("alpha"), systeme.claude_env("gamma")
        for env in (natif, autre):
            self.assertEqual((env["HOME"], env["GARDEE"]), (reglages.DOMICILE, "oui"))
            self.assertEqual({"ANTHROPIC_API_KEY", "TMUX", "BASH_ENV", "ENV"} & set(env), set())
        self.assertNotIn("CLAUDE_CONFIG_DIR", natif)
        self.assertEqual(autre["CLAUDE_CONFIG_DIR"], "/comptes/avec espace")

    def test_un_compte_inconnu_se_dit_avec_ceux_de_l_installation(self):
        dits = []
        with mock.patch.object(commun, "dire", dits.append):
            self.assertEqual(systeme.exiger_compte("beta"), "beta")
            with self.assertRaises(SystemExit) as arret:
                systeme.exiger_compte("delta", qui="atboard-rc", parmi=TROIS)
            with mock.patch.object(reglages, "CONFIG", None), self.assertRaises(SystemExit):  # un outil nu, sans fichier de réglages
                systeme.exiger_compte("delta")
        self.assertEqual(arret.exception.code, 2)
        self.assertRegex(dits[0], r"^atboard-rc : compte « delta » inconnu : cette installation a alpha, beta, gamma \(`\[comptes\.<nom>\]` de .*config\.toml\)\.$")
        self.assertEqual(dits[1], "atboard : compte « delta » inconnu : cette installation a alpha, beta, gamma (aucun fichier de réglages).")
        self.assertEqual([systeme.compte_connu(c) for c in ("gamma", "delta", None)], ["gamma", "alpha", "alpha"])  # une fiche d'avant

    def test_claude_code_se_reconnait_a_son_programme(self):
        self.remplacer(reglages, "CLAUDE", "/x/outils/claude-code")
        self.assertEqual([systeme.est_claude(p) for p in (["claude"], ["/x/bin/claude", "-p"], ["/x/outils/claude-code"], ["node", "/n/bin/claude", "-w"], ["node"], ["cat", "/x/claude"], ["/x/claude-code"], [])],
                         [True, True, True, True, False, False, False, False])  # fmt: skip

    @unittest.skipUnless(os.path.isdir("/proc/self") and shutil.which("sleep"), "ni /proc, ni sleep")
    def test_les_sessions_vivantes_et_leur_compte(self):
        """Un vrai processus nommé « claude », dans un dossier à lui : ce que le noyau en dit. Seuls ceux de ce dossier sont
        comparés : un échec ne doit rien montrer des sessions de la machine."""
        ici = self.dossier()
        ici_seulement = lambda: [p for p in systeme.processes()[0] if p[0] == ici]  # noqa: E731
        for compte, variables in (("beta", {"CLAUDE_CONFIG_DIR": "/comptes/beta"}), ("alpha", {})):
            faux = subprocess.Popen([f"{ici}/claude", "60"], executable=shutil.which("sleep"), cwd=ici, env={"PATH": os.environ["PATH"], **variables})
            try:
                attendu, fin = [(ici, compte, [f"{ici}/claude", "60"])], time.monotonic() + 5
                while (vu := ici_seulement()) != attendu and time.monotonic() < fin:
                    time.sleep(0.01)  # le noyau met un instant à dire la ligne de commande d'un processus qui vient de naître
                self.assertEqual(vu, attendu)
                self.assertTrue(systeme.session_alive(ici, vu))
            finally:
                faux.kill()
                faux.wait()
        self.assertEqual(ici_seulement(), [])


class Codex(Remplace):
    """Le programme de Codex se cherche ; absent, il vaut None et rien ne s'en sert."""

    def setUp(self):
        self.ici = self.dossier()
        self.remplacer(reglages, "DOMICILE", self.ici)
        self.remplacer(reglages, "CODEX", "")
        os.mkdir(f"{self.ici}/chemin")
        patch = mock.patch.dict(os.environ, {"PATH": f"{self.ici}/chemin"})
        patch.start()
        self.addCleanup(patch.stop)

    def poser(self, chemin, droits=0o755):
        chemin = f"{self.ici}/{chemin}"
        os.makedirs(os.path.dirname(chemin), exist_ok=True)
        with open(chemin, "w") as f:
            f.write("#!/bin/sh\n")
        os.chmod(chemin, droits)
        return chemin

    def test_absent_il_vaut_none(self):
        self.assertIsNone(systeme.codex())
        self.poser(".local/bin/codex", 0o644)  # un fichier qui ne se lance pas n'est pas un programme
        self.assertIsNone(systeme.codex())

    def test_celui_du_path_puis_le_plus_recent_des_endroits_habituels(self):
        ancien, recent = (self.poser(f".nvm/versions/node/{v}/bin/codex") for v in ("v9.11.2", "v22.4.0"))
        ailleurs = self.poser(".local/bin/codex")
        self.assertEqual(systeme.codex(), recent)  # 22 après 9 : par les nombres, pas par les lettres
        os.unlink(recent)
        self.assertEqual(systeme.codex(), ancien)
        os.unlink(ancien)
        self.assertEqual(systeme.codex(), ailleurs)
        du_path = self.poser("chemin/codex")
        self.assertEqual(systeme.codex(), du_path)  # celui que le PATH connaît passe devant

    def test_celui_des_reglages_et_aucun_autre(self):
        self.poser("chemin/codex")
        regle = self.poser("ailleurs/codex-a-moi")
        self.remplacer(reglages, "CODEX", regle)
        self.assertEqual(systeme.codex(), regle)
        os.unlink(regle)
        self.assertIsNone(systeme.codex())  # réglé mais absent : on ne devine pas un autre programme à sa place


class Sessions(Remplace):
    """`atboard tache` et `atboard reprendre` : le compte demandé, celui par défaut, jamais un nom écrit dans le code."""

    def setUp(self):
        self.autre_installation()

    def script(self, compte):
        """Le script de lancement d'une session de ce compte, et la commande passée à tmux."""
        ici = self.dossier()
        with mock.patch.object(reglages, "SOCK_DIR", ici), mock.patch.object(commun, "run") as run, mock.patch.object(os, "geteuid", lambda: 0), \
                mock.patch.object(shutil, "which", lambda nom: f"/usr/bin/{nom}"):  # fmt: skip
            lancement.launch_hidden("t", "/", ["claude", "-w", "t"], compte)
        with open(f"{ici}/t.lancement", encoding="utf-8") as f:
            return f.read(), run.call_args

    def test_le_script_porte_le_dossier_du_compte_et_lui_seul(self):
        debut = 'rm -f "$0"\nexec env -u ANTHROPIC_API_KEY -u CLAUDE_CONFIG_DIR '
        self.assertEqual(self.script("alpha")[0], debut + "claude -w t\n")  # le dossier natif ne se nomme pas
        self.assertEqual(self.script("beta")[0], debut + "CLAUDE_CONFIG_DIR=/comptes/beta claude -w t\n")
        self.assertEqual(self.script("gamma")[0], debut + "CLAUDE_CONFIG_DIR='/comptes/avec espace' claude -w t\n")

    def test_le_tmux_des_sessions_nait_dans_la_tranche_des_agents(self):
        appel = self.script("beta")[1]
        commande, env = appel.args[0], appel.kwargs["env"]
        self.assertEqual(commande[:6], ["systemd-run", "--scope", "--quiet", "--collect", f"--slice={reglages.SLICE}", f"--description={reglages.PREFIXE} — sessions des tâches"])
        self.assertEqual(commande[6:9], ["tmux", "-S", reglages.SOCK])
        self.assertEqual((env["HOME"], env["CLAUDE_CONFIG_DIR"]), (reglages.DOMICILE, "/comptes/beta"))

    def test_un_compte_inconnu_ne_lance_rien(self):
        dits = []
        with mock.patch.object(commun, "dire", dits.append), mock.patch.object(lancement, "reserver") as retenu, \
                mock.patch.object(lancement, "launch_hidden") as lance, mock.patch.object(trouver, "find_task") as cherche:  # fmt: skip
            for commande, argv in ((lancement.cmd_tache, ["--compte", "delta", "corrige la page"]), (lancement.cmd_reprendre, ["t", "--compte=delta"])):
                with self.assertRaises(SystemExit) as arret:
                    commande(argv)
                self.assertEqual(arret.exception.code, 2)
        for mouchard in (retenu, lance, cherche):
            mouchard.assert_not_called()
        self.assertEqual(len(dits), 2)
        for dit in dits:
            self.assertIn("compte « delta » inconnu : cette installation a alpha, beta, gamma", dit)

    def test_un_modele_refuse_nomme_le_compte_comme_la_page(self):
        dits = []
        with mock.patch.object(commun, "dire", dits.append), self.assertRaises(SystemExit):
            lancement.reglage("beta", "fable", None)
        self.assertEqual(dits, ["atboard : modèle « fable » refusé sur Bêta : opus, sonnet."])
        self.assertEqual(lancement.reglage("beta", "opus", "max"), ["--model", "opus", "--effort", "max"])


class RemoteControl(Remplace):
    """`atboard-rc <compte> start|stop` : la commande de Claude Code, le tmux caché, le numéro que suit l'unité. Ni tmux ni Claude."""

    def setUp(self):
        self.ici = self.dossier()
        self.remplacer(reglages, "RC_DIR", f"{self.ici}/rc")
        self.appels, self.reponses, self.dits, self.absent = [], {"display-message": (0, "4242\n", "")}, [], False
        self.remplacer(commun, "dire", self.dits.append)

    def faux_tmux(self, commande, **options):
        if self.absent:
            raise FileNotFoundError(2, "No such file or directory", "tmux")
        self.appels.append(commande)
        code, sortie, erreur = self.reponses.get(commande[3], (0, "", ""))
        return subprocess.CompletedProcess(commande, code, sortie, erreur)

    def lance(self, *argv):
        with mock.patch.object(subprocess, "run", self.faux_tmux):
            return rc.main(list(argv))

    def test_la_commande_de_chaque_compte(self):
        for compte, dossier in reglages.PROFILS.items():
            commande = rc.commande(compte)
            self.assertEqual(commande[:8], ["env", "-u", "ANTHROPIC_API_KEY", "-u", "CLAUDE_CONFIG_DIR", "-u", "TMUX", f"HOME={reglages.DOMICILE}"])
            self.assertEqual(commande[8:-9], [] if dossier == reglages.CLAUDE_NATIF else [f"CLAUDE_CONFIG_DIR={dossier}"])
            self.assertEqual(commande[-9:], [reglages.CLAUDE, "remote-control", "--spawn", "worktree", "--no-create-session-in-dir",
                                             "--capacity", str(reglages.RC_CAPACITY[compte]), "--remote-control-session-name-prefix", reglages.PREFIXE])  # fmt: skip
        self.assertEqual(len({tuple(rc.commande(c)) for c in reglages.PROFILS}), len(reglages.PROFILS))  # à chacun la sienne

    def test_claude_recoit_l_environnement_du_compte_et_rien_du_lanceur(self):
        """La ligne que tmux lance, lue par un vrai `sh` ; un faux `claude` note ce qu'il reçoit."""
        self.autre_installation()
        with open(f"{self.ici}/claude", "w", encoding="utf-8") as f:
            f.write('#!/bin/sh\n{ printf "%s\\n" "$@" "HOME=$HOME" "DOSSIER=${CLAUDE_CONFIG_DIR-aucun}" "CLE=${ANTHROPIC_API_KEY-aucune}" "TMUX=${TMUX-aucun}"; } > "$0.recu"\n')
        os.chmod(f.name, 0o755)
        self.remplacer(reglages, "CLAUDE", f.name)
        herite = {"PATH": os.environ["PATH"], "HOME": "/ailleurs", "CLAUDE_CONFIG_DIR": "/un/autre", "ANTHROPIC_API_KEY": "celle-du-lanceur", "TMUX": "/s,1,0"}
        for compte, dossier in (("alpha", "aucun"), ("beta", "/comptes/beta"), ("gamma", "/comptes/avec espace")):
            subprocess.run(["sh", "-c", shlex.join(rc.commande(compte))], check=True, env=herite, timeout=30)
            with open(f"{f.name}.recu", encoding="utf-8") as recu:
                recus = recu.read().splitlines()
            self.assertEqual(recus[:8], ["remote-control", "--spawn", "worktree", "--no-create-session-in-dir", "--capacity", str(AUTRE["RC_CAPACITY"][compte]),
                                         "--remote-control-session-name-prefix", reglages.PREFIXE])  # fmt: skip
            self.assertEqual(recus[8:], [f"HOME={reglages.DOMICILE}", f"DOSSIER={dossier}", "CLE=aucune", "TMUX=aucun"])

    def test_demarrer(self):
        self.assertEqual(self.lance("second", "start"), 0)
        tmux = ["tmux", "-S", f"{reglages.RC_DIR}/second.sock"]
        self.assertEqual([a[:4] for a in self.appels], [[*tmux, "kill-server"], [*tmux, "new-session"], [*tmux, "display-message"]])
        self.assertEqual(self.appels[1][4:-1], ["-d", "-s", "rc", "-x", "200", "-y", "50", "-c", reglages.MAIN])
        self.assertEqual(shlex.split(self.appels[1][-1]), rc.commande("second"))
        with open(rc.fichier_pid("second")) as f:
            self.assertEqual(f.read(), "4242\n")  # le tmux lui-même : c'est lui que l'unité suit
        self.assertEqual(os.stat(reglages.RC_DIR).st_mode & 0o777, 0o700)
        self.assertEqual(self.dits, [])
        self.appels.clear()
        self.assertEqual(self.lance("principal"), 0)  # sans action : start
        self.assertEqual([a[3] for a in self.appels], ["kill-server", "new-session", "display-message"])
        self.assertEqual(sorted(os.listdir(reglages.RC_DIR)), ["principal.pid", "second.pid"])

    def test_un_compte_sans_serveur_ici(self):
        with mock.patch.object(reglages, "RC_CAPACITY", {**reglages.RC_CAPACITY, "second": 0}):
            with self.assertRaises(SystemExit):
                self.lance("second", "start")
            self.assertEqual(self.appels, [])
            self.assertIn("capacite = 0", self.dits[0])
            self.assertEqual(self.lance("second", "stop"), 0)  # celui d'avant ce réglage se ferme encore

    def test_arreter(self):
        self.reponses["kill-server"] = (1, "", "no server running")  # rien à fermer n'est pas une erreur
        self.assertEqual(self.lance("second", "stop"), 0)
        self.assertEqual([a[3] for a in self.appels], ["kill-server"])
        self.absent = True
        self.assertEqual(self.lance("second", "stop"), 0)

    def test_un_serveur_qui_ne_part_pas_ne_laisse_pas_de_numero(self):
        self.reponses["new-session"] = (1, "", "duplicate session: rc")
        self.assertEqual(self.lance("second", "start"), 1)
        self.assertEqual([a[3] for a in self.appels], ["kill-server", "new-session"])
        self.assertFalse(os.path.exists(rc.fichier_pid("second")))
        self.assertEqual(self.dits, ["atboard-rc : le serveur de « second » n'a pas démarré : duplicate session: rc"])
        self.reponses = {"display-message": (0, "pas un numéro", "")}
        self.assertEqual(self.lance("second", "start"), 1)
        self.assertFalse(os.path.exists(rc.fichier_pid("second")))

    def test_sans_tmux_il_le_dit(self):
        self.absent = True
        with self.assertRaises(SystemExit) as arret:
            self.lance("second", "start")
        self.assertEqual(arret.exception.code, 1)
        self.assertIn("le serveur de « second » n'a pas démarré : FileNotFoundError", self.dits[0])

    def test_un_compte_ou_une_action_inconnus_ne_touchent_a_rien(self):
        for argv in (["inconnu", "start"], [], ["second", "restart"], ["second", "start", "stop"], ["--help"]):
            with self.assertRaises(SystemExit) as arret:
                self.lance(*argv)
            self.assertEqual(arret.exception.code, 2, argv)
        self.assertEqual((self.appels, os.path.exists(reglages.RC_DIR)), ([], False))
        self.assertIn(f"compte « inconnu » inconnu : cette installation a {', '.join(reglages.PROFILS)}", self.dits[0])
        self.assertEqual(set(self.dits[1:]), {"atboard-rc : usage : atboard-rc <compte> start|stop"})


class Lanceur(unittest.TestCase):
    """bin/atboard-rc : quelques lignes, qui ne savent rien de l'installation."""

    def test_il_ne_porte_ni_compte_ni_chemin(self):
        texte = lire("bin/atboard-rc")
        self.assertIn("rc.main(sys.argv[1:])", texte)
        for mot in (*reglages.PROFILS, reglages.DOMICILE, reglages.RC_DIR, reglages.CLAUDE, reglages.MAIN, "capacity", "tmux"):
            self.assertNotIn(mot, texte)
        self.assertTrue(os.access(f"{OUTIL}/bin/atboard-rc", os.X_OK))

    def test_le_vrai_lanceur_refuse_un_compte_inconnu_avant_de_toucher_a_quoi_que_ce_soit(self):
        fait = subprocess.run([sys.executable, f"{OUTIL}/bin/atboard-rc", "inconnu", "start"], capture_output=True, text=True, timeout=60)
        self.assertEqual((fait.returncode, fait.stdout), (2, ""))
        self.assertIn(f"atboard-rc : compte « inconnu » inconnu : cette installation a {', '.join(reglages.PROFILS)}", fait.stderr)

    def test_de_bout_en_bout_avec_les_reglages_d_une_autre_installation(self):
        """Le vrai lanceur, un fichier de réglages à lui (un autre préfixe, d'autres comptes), et un faux tmux qui note ce qu'on lui demande."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = os.path.realpath(tmp)
            os.mkdir(f"{tmp}/bin")
            with open(f"{tmp}/bin/tmux", "w", encoding="utf-8") as f:
                f.write('#!/bin/sh\nprintf "%s\\n" "$*" >> "$(dirname "$0")/../appels"\ncase "$3" in display-message) echo 4242 ;; esac\n')
            os.chmod(f.name, 0o755)
            with open(f"{tmp}/reglages.toml", "w", encoding="utf-8") as f:
                f.write(f'prefixe = "essai"\n[projet]\ndepot = "{tmp}/depot"\n[machine]\ndomicile = "{tmp}/chez-soi"\n[outils]\nclaude = "{tmp}/claude"\n'
                        f'[chemins]\nrc = "{tmp}/rc"\n[comptes.alpha]\ncapacite = 3\n[comptes.beta]\ndossier = "{tmp}/beta"\n')  # fmt: skip
            env = {"PATH": f"{tmp}/bin:{os.environ['PATH']}", "ATBOARD_CONFIG": f.name, "ANTHROPIC_API_KEY": "celle-du-lanceur"}

            def lance(*argv):
                fait = subprocess.run([sys.executable, f"{OUTIL}/bin/atboard-rc", *argv], capture_output=True, text=True, timeout=60, env=env)
                with open(f"{tmp}/appels", encoding="utf-8") as f:
                    return fait.returncode, fait.stderr, f.read().splitlines()

            claude = f"{tmp}/claude remote-control --spawn worktree --no-create-session-in-dir --capacity %d --remote-control-session-name-prefix essai"
            code, erreur, appels = lance("beta", "start")
            self.assertEqual((code, erreur), (0, ""))
            self.assertEqual(appels, [f"-S {tmp}/rc/beta.sock kill-server",
                                      f"-S {tmp}/rc/beta.sock new-session -d -s rc -x 200 -y 50 -c {tmp}/depot env -u ANTHROPIC_API_KEY -u CLAUDE_CONFIG_DIR -u TMUX "
                                      f"HOME={tmp}/chez-soi CLAUDE_CONFIG_DIR={tmp}/beta {claude % 2}",
                                      f"-S {tmp}/rc/beta.sock display-message -p #{{pid}}"])  # fmt: skip
            code, erreur, appels = lance("alpha")
            self.assertEqual((code, erreur), (0, ""))
            self.assertEqual(appels[4], f"-S {tmp}/rc/alpha.sock new-session -d -s rc -x 200 -y 50 -c {tmp}/depot env -u ANTHROPIC_API_KEY -u CLAUDE_CONFIG_DIR -u TMUX "
                                        f"HOME={tmp}/chez-soi {claude % 3}")  # fmt: skip
            self.assertEqual(sorted(os.listdir(f"{tmp}/rc")), ["alpha.pid", "beta.pid"])
            with open(f"{tmp}/rc/alpha.pid", encoding="utf-8") as f:
                self.assertEqual(f.read(), "4242\n")
            self.assertEqual(lance("alpha", "stop")[::2], (0, [*appels, f"-S {tmp}/rc/alpha.sock kill-server"]))
            code, erreur, encore = lance("principal", "start")  # un compte d'une autre installation
            self.assertEqual((code, len(encore)), (2, len(appels) + 1))
            self.assertIn("compte « principal » inconnu : cette installation a alpha, beta", erreur)


class RienEnDur(unittest.TestCase):
    """Les tâches, le socle et leurs lanceurs : aucun nom de compte, aucun dossier personnel, aucun chemin ni unité d'installation.
    Le code seul : une docstring ou un commentaire a le droit d'en parler."""

    FICHIERS = ("atboard/taches/*.py", "atboard/socle/systeme.py", "atboard/socle/commun.py", "atboard/socle/depot.py", "atboard/socle/cache.py",
                "atboard/socle/serveur.py", "bin/atboard", "bin/atboard-rc")  # fmt: skip
    INTERDITS = (r"/root\b", r"/home/", r"/run/", r"/var/lib/", r"/usr/local", r"/srv/", r"/etc/", r"\.slice\b", r"\.service\b", r"\.timer\b", r"www-data",
                 r"example\.org", r"\bnpm ", r"\.env\b", r"CLAUDE\.md")  # fmt: skip

    def test_ni_compte_ni_chemin_ni_unite(self):
        comptes = [rf"""["']{re.escape(nom)}["']""" for nom in reglages.PROFILS]
        fautes = []
        for chemin in sorted(c for motif in self.FICHIERS for c in glob.glob(f"{OUTIL}/{motif}")):
            code = re.sub(r'"""(?:.|\n)*?"""', "", lire(os.path.relpath(chemin, OUTIL)))
            code = "\n".join(re.sub(r"(^|\s)#.*$", "", ligne) for ligne in code.splitlines())
            fautes += [f"{os.path.relpath(chemin, OUTIL)} : {motif}" for motif in (*comptes, *self.INTERDITS) if re.search(motif, code)]
        self.assertEqual(fautes, [])


if __name__ == "__main__":
    unittest.main()
