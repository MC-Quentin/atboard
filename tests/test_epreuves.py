"""Les épreuves de la machine (installation/epreuves.py), jouées pour de vrai sur une installation inventée : un vrai git, un vrai tmux, de
vrais verrous et de vraies sockets, dans un dossier de passage. Ce qui toucherait la machine est un faux programme, en tête du PATH que les
services auraient : `systemd-run` (il range son unité dans un faux dossier de cgroups), `gh`, `systemd-analyze` et l'agent.

Chaque panne est provoquée, et doit se dire à son niveau, avec ce qui la règle : une vérification qui ne sait pas échouer ne vérifie rien."""

import grp
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from installation import epreuves, installer, machine, prerequis, verifier
from tests import OUTIL, lire

GIT = {"GIT_CONFIG_SYSTEM": "/dev/null", **{f"GIT_{q}_{k}": "t@example.invalid" for q in ("AUTHOR", "COMMITTER") for k in ("NAME", "EMAIL")}}
# Ce que fait `systemd-run --scope` : une unité dans la tranche, rangée comme systemd le fait (un tiret : une tranche dans une autre).
SYSTEMD_RUN = """#!{python}
import os, sys
options, reste = {{}}, sys.argv[1:]
while reste[0].startswith("-"):
    mot = reste.pop(0)
    cle, _, valeur = (reste.pop(0) if mot == "-p" else mot.lstrip("-")).partition("=")
    options[cle] = valeur
tranche = options["slice"]
ici = "/".join(["{t}/cgroups", *([tranche.split("-")[0] + ".slice"] if "-" in tranche else []), tranche, options["unit"]])
os.makedirs(ici)
open(ici + "/cgroup.events", "w").write("populated 1\\n")
open(ici + "/memory.max", "w").write("max" if os.path.exists("{t}/sans-plafond") else options["MemoryMax"])
os.execvp(reste[0], reste)
"""
PILOTE = """
import json, os, sys
from atboard.socle import commun, reglages
from installation import epreuves, machine
voulues, uid, reglages.CGROUPS, psi, epreuves.DELAI = sys.argv[1].split(","), int(sys.argv[2]), sys.argv[3], sys.argv[4], float(sys.argv[5])
os.geteuid, vraie = (lambda: uid), commun.lire
commun.lire = lambda chemin, *n: psi if chemin == "/proc/pressure/memory" else vraie(chemin, *n)
epreuves.EPREUVES = {nom: f for nom, f in epreuves.EPREUVES.items() if nom in voulues or voulues == [""]}
print(json.dumps(list(epreuves.jouer(machine.Machine()))))
"""
OK, ATTENTION, BLOQUE = prerequis.OK, prerequis.ATTENTION, prerequis.BLOQUE


class Banc(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.t = t = os.path.realpath(tmp.name)
        for dossier in ("bin", "cgroups"):
            os.makedirs(f"{t}/{dossier}")
        self.ecrire("cgroups/cgroup.controllers", "cpu io memory pids\n")
        self.ecrire(".gitconfig", "[user]\n\tname = Moi\n\temail = moi@example.invalid\n")
        self.programme("systemd-run", SYSTEMD_RUN.format(python=sys.executable, t=t))
        self.programme("systemd-analyze", '#!/bin/sh\ncase "$*" in *Nulle/Part*) echo "Failed to parse calendar expression \'x Nulle/Part\': Invalid argument" >&2; exit 1 ;; esac\n')
        self.programme("gh", "#!/bin/sh\nexit 0\n")
        self.programme("agent", '#!/bin/sh\necho "agent 3.1.4"\n')
        self.git("init", "-q", "-b", "main", f"{t}/depot")
        self.ecrire("depot/page.txt", "x" * 3_000_000)
        self.git("add", "-A", ici=f"{t}/depot")
        self.git("commit", "-q", "-m", "base", ici=f"{t}/depot")
        self.git("clone", "-q", "--bare", f"{t}/depot", f"{t}/github")
        self.git("remote", "add", "origin", f"{t}/github", ici=f"{t}/depot")

    def git(self, *args, ici=None):
        subprocess.run(["git", *args], cwd=ici or self.t, env={**os.environ, **GIT, "HOME": self.t}, check=True, capture_output=True)

    def ecrire(self, chemin, texte, mode=0o644):
        with open(f"{self.t}/{chemin}", "w", encoding="utf-8") as f:
            f.write(texte)
        os.chmod(f"{self.t}/{chemin}", mode)

    def programme(self, nom, texte):
        self.ecrire(f"bin/{nom}", texte, 0o755)

    def reglages(self, projet="", machine="", reste=""):
        t = self.t
        self.ecrire("projet.toml", f'''prefixe = "essai"
[projet]
depot = "{t}/depot"
domaine = "example.org"
{projet}
[machine]
domicile = "{t}"
groupe_socket = "{grp.getgrgid(os.getgid()).gr_name}"
{machine}
[chemins]
installation = "{t}/lib"
etat = "{t}/etat"
verrou = "{t}/essai-heavy.lock"
[connecteurs.interne]
agent = "Mon agent"
programme = "{t}/bin/agent"
commencer = ["{{message}}"]
[comptes.principal]
connecteur = "interne"
{reste}
''')

    def jouer(self, *voulues, uid=0, psi="some avg10=0.00", delai=20, **ecrits):
        """[(niveau, texte)] de ces épreuves (toutes, sans rien), dans un processus à elles. `delai` : court quand la panne est attendue."""
        self.reglages(**ecrits)
        env = {**{k: v for k, v in os.environ.items() if not k.startswith(("ATBOARD_", "GIT_"))}, "ATBOARD_CONFIG": f"{self.t}/projet.toml", "ATBOARD_COMPTES": ""}
        fait = subprocess.run([sys.executable, "-B", "-c", PILOTE, ",".join(voulues), str(uid), f"{self.t}/cgroups", psi, str(delai)], cwd=OUTIL, env=env, capture_output=True, text=True, timeout=120)
        self.assertEqual((fait.returncode, fait.stderr), (0, ""))
        return [tuple(x) for x in json.loads(fait.stdout)]

    def une(self, *voulues, **options):
        """Le seul défaut que disent ces épreuves : (niveau, texte)."""
        defauts = [x for x in self.jouer(*voulues, **options) if x[0] != OK]
        self.assertEqual(len(defauts), 1, defauts)
        return defauts[0]

    def dit(self, defaut, niveau, *mots):
        self.assertEqual((defaut[0], [mot for mot in mots if mot not in defaut[1]]), (niveau, []), defaut[1])


@unittest.skipUnless(shutil.which("tmux"), "tmux n'est pas sur cette machine")
class UneMachineSaine(Banc):
    def test_tout_y_passe_et_rien_n_en_reste(self):
        avant = {d: set(os.listdir(d)) for d in ("/run", self.t) if os.path.isdir(d)}
        vus = self.jouer(projet='worktrees = "%s/copies"' % self.t, reste='[worktree]\npreparer = ["agent", "ci"]')
        if os.geteuid() != 0:  # donner une socket à un groupe et l'ouvrir d'un autre compte : root seul
            vus = [x for x in vus if not x[1].startswith("la socket de la page")]
        self.assertEqual([x for x in vus if x[0] != OK], [])
        dits = " | ".join(texte for _, texte in vus)
        for mot in ("se charge en entier", "la machine se mesure", "son plafond de mémoire tient", "reçoit un message et se relit", f"un worktree se crée dans {self.t}", "trouve « agent »",
                    "une branche s'y pousserait", "gh lit les PR", "Mon agent démarre d'un service (3.1.4)", "l'heure de chaque minuteur", "une copie du projet en prend 2 Mo"):  # fmt: skip
            self.assertIn(mot, dits)
        for dossier, la in avant.items():
            self.assertEqual([x for x in set(os.listdir(dossier)) - la if "epreuve" in x], [], dossier)
        self.assertEqual(subprocess.run(["git", "-C", f"{self.t}/github", "branch"], capture_output=True, text=True).stdout.split(), ["*", "main"])  # rien n'a été poussé

    def test_sans_root_l_essentiel_se_joue_et_le_reste_se_dit(self):
        self.programme("systemd-run", "#!/bin/sh\necho 'interdit sans root' >&2\nexit 1\n")
        (niveau, texte), = self.jouer("une session cachée", uid=1000)
        self.assertEqual((niveau, "elle ne s'essaie qu'en root" in texte), (OK, True))


class LeNoyau(Banc):
    def test_ce_qui_manque_au_noyau(self):
        self.dit(self.une("le noyau", psi=""), ATTENTION, "/proc/pressure", "psi=1")
        self.ecrire("cgroups/cgroup.controllers", "")
        self.dit(self.une("le noyau"), BLOQUE, "cgroups v2", "systemd.unified_cgroup_hierarchy=1")

    def test_le_code_de_l_outil_ne_se_charge_pas(self):
        """Une bibliothèque standard découpée en paquets par la distribution, ou un module du projet qui casse."""
        self.dit(self.une("le code de l'outil", reste='[modules]\nchemins = ["/nulle/part"]\nnoms = ["absent"]'), ATTENTION, "`[modules]`", "« absent » pas chargé")
        with mock.patch.object(epreuves, "TOUT", "import un_module_que_la_distribution_a_retire"):
            (niveau, texte), = epreuves._code(machine.Machine())
        self.dit((niveau, texte), BLOQUE, "ne se charge pas avec /usr/bin/python3", "un_module_que_la_distribution_a_retire")


@unittest.skipUnless(shutil.which("tmux"), "tmux n'est pas sur cette machine")
class LesSessions(Banc):
    def test_l_unite_et_son_plafond(self):
        self.ecrire("sans-plafond", "")
        self.dit(self.une("une session cachée"), ATTENTION, "plafond de mémoire", "cgroup_enable=memory")
        # systemd range « mon-projet.slice » dans « mon.slice » : l'outil la chercherait en vain.
        self.dit(self.une("une session cachée", machine='tranche = "mon-projet.slice"', delai=0.5), BLOQUE, "mon-projet.slice", "sans tiret")

    def test_une_configuration_de_tmux_qui_empeche_de_lire(self):
        self.ecrire(".tmux.conf", "set -g default-shell /bin/false\n")
        self.dit(self.une("une session cachée", delai=0.5), BLOQUE, "n'en revient pas tel quel", ".tmux.conf")

    def test_systemd_refuse(self):
        self.programme("systemd-run", "#!/bin/sh\necho 'Failed to start transient scope unit: Access denied' >&2\nexit 1\n")
        self.dit(self.une("une session cachée"), BLOQUE, "ne s'ouvre pas", "Access denied")


class GitEtGitHub(Banc):
    def test_les_worktrees(self):
        self.dit(self.une("un worktree", projet='worktrees = "/proc/copies"'), BLOQUE, "rien ne s'écrit dans /proc", "`[projet] worktrees`")
        self.ecrire(".gitconfig", "[user]\n\tname = Moi\n\temail = moi@example.invalid\n[commit]\n\tgpgsign = true\n[gpg]\n\tprogram = /bin/false\n")
        self.dit(self.une("un worktree"), ATTENTION, "hors d'un terminal", "failed to sign")
        self.ecrire(".gitconfig", "")
        self.dit(self.une("un worktree"), ATTENTION, "git n'a pas d'identité", "git config --global user.name")

    def test_la_preparation_trouve_son_programme_ou_pas(self):
        self.dit(self.une("sa préparation", reste='[worktree]\npreparer = ["pas-la", "ci"]'), ATTENTION, "« pas-la »", "[worktree] path")
        self.ecrire("depot/preparer.sh", "#!/bin/sh\n", 0o755)
        os.makedirs(f"{self.t}/ailleurs")
        self.ecrire("ailleurs/pas-la", "#!/bin/sh\n", 0o755)
        for regle in ('preparer = ["./preparer.sh"]', f'preparer = ["pas-la"]\npath = "{self.t}/ailleurs"'):
            self.assertEqual([niveau for niveau, _ in self.jouer("sa préparation", reste=f"[worktree]\n{regle}")], [OK], regle)
        self.assertEqual(self.jouer("sa préparation"), [])  # rien à préparer, rien à dire

    def test_un_chemin_relatif_se_dit_et_l_epreuve_finit(self):
        """Remonté dossier par dossier, il devient vide, et le reste : la vérification tournait sans fin."""
        for voulue in ("un worktree", "la place"):
            self.dit(self.une(voulue, projet='worktrees = "copies"'), ATTENTION, "« copies » n'est pas un chemin absolu")
        for chemin, attendu in (("/", "/"), (f"{self.t}/pas/encore/la", self.t), (self.t, self.t), ("//nulle/part", "//")):
            self.assertEqual(epreuves.existant(machine.Machine(), chemin), attendu)

    def test_origin_vu_d_un_service(self):
        depot = f"{self.t}/depot"
        self.dit(self.une("`origin`", projet='branche = "stable"'), BLOQUE, "pas de branche « stable »", "git push -u origin stable", "`[projet] branche`")
        self.git("remote", "set-url", "--push", "origin", f"{self.t}/interdit", ici=depot)
        self.dit(self.une("`origin`"), ATTENTION, "n'y pousserait pas", "interdit")
        self.git("remote", "set-url", "origin", "https://x:jeton-secret@127.0.0.1:1/depot.git", ici=depot)
        niveau, texte = self.une("`origin`")
        self.assertEqual((niveau, "un service ne lit pas `origin`" in texte, "jeton-secret" in texte), (ATTENTION, True, False), texte)

    def test_ce_qu_un_refus_dit_de_lui(self):
        for dit, attendu in (("git@github.com: Permission denied (publickey).\nfatal: Could not read from remote repository.\n\nPlease make sure you have the correct access rights\nand the repository exists.\n", "git@github.com: Permission denied (publickey)."),
                             ("env: 'node': No such file or directory\nenv: use -[v]S to pass options in shebang lines\n", "env: 'node': No such file or directory"),
                             ("Traceback (most recent call last):\n  File x\nModuleNotFoundError: No module named 'tomllib'\n", "ModuleNotFoundError: No module named 'tomllib'"), ("", "il ne dit pas pourquoi")):  # fmt: skip
            self.assertEqual(epreuves.raison(dit), attendu)

    def test_gh(self):
        self.programme("gh", "#!/bin/sh\necho 'un jeton' >&2\nexit 4\n")
        self.dit(self.une("GitHub"), ATTENTION, "gh ne lit pas les PR", f"cd {self.t}/depot")


class LesAgentsEtLaPlace(Banc):
    def test_un_agent_dont_l_interpreteur_n_est_pas_celui_des_services(self):
        self.programme("agent", "#!/usr/bin/env un-node-du-terminal\n")
        self.dit(self.une("les agents"), BLOQUE, "Mon agent ne démarre pas d'un service", "un-node-du-terminal")
        self.programme("autre", "#!/bin/sh\necho 'autre: unrecognized option --version' >&2\nexit 2\n")  # il ne la connaît pas, mais il démarre
        reste = f'[connecteurs.second]\nagent = "L\'autre"\nprogramme = "{self.t}/bin/autre"\ncommencer = ["{{message}}"]\n[comptes.second]\nconnecteur = "second"'
        self.assertEqual([(niveau, texte[:9]) for niveau, texte in self.jouer("les agents", reste=reste)], [(ATTENTION, "Mon agent"), (OK, "L'autre d")])  # un des deux suffit

    def test_un_agent_qui_echoue_n_a_pas_demarre(self):
        """Une bibliothèque lui manque : il sort avec 1, comme il le fera à chaque tâche."""
        self.programme("agent", "#!/bin/sh\necho 'Traceback (most recent call last):\n  File \"/x/usage.py\", line 3\nModuleNotFoundError: No module named httpx' >&2\nexit 1\n")
        self.dit(self.une("les agents"), BLOQUE, "Mon agent ne démarre pas d'un service", "No module named httpx", "à `--version`")
        refuse = ("usage: agent [-h] message\nagent: error: unrecognized arguments: --version", "agent: usage: agent <message>", "error: unexpected argument '--version' found",
                  "Error: unknown flag: --version", "flag provided but not defined: -version", "Error: No such option: --version", "option inconnue : --version")  # fmt: skip
        for code, dit, attendu in (*((2, x, True) for x in refuse), (0, "", True), (0, "2.1.353", True), (1, "", False), (2, "", False), (1, "Error: Cannot find module '/x/usage.js'", False),
                                   (125, "env: unrecognized option '-S'", False), (127, "usage", False), (-11, "usage", False)):  # fmt: skip
            self.assertIs(epreuves._demarre(code, "", dit), attendu, (code, dit))
            self.assertIs(epreuves._demarre(code, dit, ""), attendu, (code, dit))

    def test_le_fuseau_des_minuteurs(self):
        self.dit(self.une("les minuteurs", machine='fuseau = "Nulle/Part"'), BLOQUE, "[machine] fuseau", "Failed to parse")

    def test_la_place(self):
        disque = lambda libre: mock.patch.object(shutil, "disk_usage", lambda chemin: mock.Mock(free=libre * epreuves.MO))  # noqa: E731
        for libre, niveaux in ((50_000, [OK]), (1500, [ATTENTION]), (100, [BLOQUE])):
            with disque(libre), mock.patch.object(epreuves, "_taille", lambda m: 3), mock.patch.object(epreuves, "existant", lambda m, chemin: "/"):  # un seul disque : dit une fois
                self.assertEqual([niveau for niveau, _ in epreuves._place(machine.Machine())], niveaux, libre)
        with disque(3000), mock.patch.object(epreuves, "_taille", lambda m: 900), mock.patch.object(epreuves, "existant", lambda m, chemin: "/"):
            (niveau, texte), = epreuves._place(machine.Machine())  # un gros projet en demande davantage
        self.dit((niveau, texte), ATTENTION, "900 Mo")

    def test_une_epreuve_qui_casse_le_dit_et_laisse_les_autres_se_faire(self):
        def casse(m):
            yield OK, "le début"
            raise OSError("le disque a disparu")

        with mock.patch.object(epreuves, "EPREUVES", {"la première": casse, "la seconde": lambda m: iter([(OK, "faite")])}):
            self.assertEqual([x[0] for x in epreuves.jouer(machine.Machine())], [OK, ATTENTION, OK])


class DansLInstallation(unittest.TestCase):
    """Ce que l'installation fait de ce qu'elles disent."""

    def installer(self, deja, **options):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(epreuves, "jouer", lambda m: iter([(OK, "bien"), (BLOQUE, "tmux ne se relit pas")])):
            lignes, m = [], machine.Machine(racine=t, sortie=lambda x: lignes.append(x.strip()), **options)
            if deja:
                os.makedirs(m.ici(f"{installer.reglages.INSTALLATION}/courant"))
            return installer._epreuves(m), lignes[1:]

    def test_une_panne_arrete_une_premiere_installation_pas_une_mise_a_jour(self):
        self.assertEqual(self.installer(False), (["tmux ne se relit pas"], ["✓ bien", "✗ tmux ne se relit pas"]))
        self.assertEqual(self.installer(True), ([], ["✓ bien", "⚠ tmux ne se relit pas"]))  # l'outil y tourne déjà : la mise à jour est parfois ce qui le répare
        manques, lignes = self.installer(False, a_blanc=True)
        self.assertEqual((manques, len(lignes), "--verifier" in lignes[0]), ([], 1, True))


@unittest.skipUnless(shutil.which("tmux"), "tmux n'est pas sur cette machine")
class Verifier(Banc):
    """`install.sh --verifier` et `atboard verifier` : le même programme, avant et après l'installation."""

    def lancer(self, *cmd, **ecrits):
        self.reglages(**ecrits)
        propre = {k: v for k, v in os.environ.items() if not k.startswith(("ATBOARD_", "GIT_"))}
        return subprocess.run(cmd, cwd=self.t, env={**propre, "PATH": f"{self.t}/bin:{os.environ['PATH']}", "ATBOARD_CONFIG": f"{self.t}/projet.toml"}, capture_output=True, text=True, timeout=120)

    def test_avant_l_installation_tout_se_dit_et_rien_ne_se_pose(self):
        self.programme("systemctl", "#!/bin/sh\necho $1 >>%s/appels\n" % self.t)
        fait = self.lancer(f"{OUTIL}/install.sh", "--config", f"{self.t}/projet.toml", "--verifier")
        self.assertEqual(fait.stderr, "")
        for titre in ("Ce qu'il faut à la machine", "essayé pour de vrai", "Les comptes"):
            self.assertIn(f"\n{titre}" if titre[0] == "C" else titre, fait.stdout)
        # Ses réglages ne sont pas dans /etc/atboard : la vraie installation s'arrêterait, et c'est la seule raison.
        croix = [ligne for ligne in fait.stdout.splitlines() if ligne.startswith("  ✗")]
        self.assertTrue(croix and "n'est pas dans /etc/atboard/" in croix[0], fait.stdout)
        self.assertEqual((fait.returncode, os.path.exists(f"{self.t}/lib")), (1, False))
        with open(f"{self.t}/appels", encoding="utf-8") as f:
            self.assertEqual(set(f.read().split()), {"show"})  # à systemd, elle ne demande que ce qu'il sait de la tranche
        self.assertNotIn("Ce qui est en service", fait.stdout)
        self.assertEqual(self.lancer(f"{OUTIL}/install.sh", "--config", f"{self.t}/projet.toml", "--verifier", "--a-blanc").returncode, 2)

    def test_un_plafond_qui_ne_se_lit_pas_est_une_croix(self):
        fait = self.lancer(sys.executable, "-B", f"{OUTIL}/installation/verifier.py", reste='[charge]\nmemoire = "101%"')
        siennes = [ligne.strip() for ligne in fait.stdout.splitlines() if "101%" in ligne]
        self.assertEqual((fait.returncode, len(siennes), siennes[0][:19], "n'a pas pu finir" in fait.stdout), (1, 1, "✗ `[charge] memoire", False), fait.stdout)

    def test_apres_les_services_et_les_comptes_comptent(self):
        m = machine.Machine(sortie=(lignes := []).append)
        etats = [{"nom": "Page", "etat": "ok"}, {"nom": "Suivi des PR", "etat": "echec"}, {"nom": "Ménage", "etat": "absent"}]
        connus = [{"id": "principal", "connecte": True, "absent": None, "inconnu": None}, {"id": "second", "connecte": False, "absent": None, "inconnu": None},
                  {"id": "codex", "connecte": None, "absent": None, "inconnu": True}, {"id": "github", "connecte": True, "absent": None, "inconnu": None}]  # fmt: skip
        with mock.patch.object(verifier, "_demander", lambda m, programme, delai: etats if programme == verifier.SERVICES else connus), mock.patch.object(os, "geteuid", lambda: 0), \
                mock.patch.object(epreuves, "repond", lambda chemin, *_: "versions" in chemin), mock.patch.object(epreuves, "jouer", lambda m: iter([(OK, "bien")])), \
                mock.patch.object(prerequis, "verifier", lambda m, nginx: [(OK, "tmux")]), mock.patch.object(m, "existe", lambda chemin: chemin.endswith("/courant")):  # fmt: skip
            self.assertEqual(verifier.verifier(m), 1)
        dit = "\n".join(lignes)
        for attendu in ("✓ « principal » (Claude Code) est connecté", "⚠ « second » (Claude Code) n'est pas connecté : `cd /srv/projet && CLAUDE_CONFIG_DIR=/root/.claude-second claude`", "· « codex » (Codex) : son programme ne dit pas",
                        "⚠ « Suivi des PR » est en échec", "✗ « Ménage » n'est pas posé", "✓ la page répond", "✗ le relevé de la machine ne répond pas", "✗ 2 chose(s) à régler"):  # fmt: skip
            self.assertIn(attendu, dit)
        self.assertNotIn("github", dit)

    def test_l_adresse_de_la_page(self):
        self.dit(verifier.adresse("page.invalid"), ATTENTION, "page.invalid", "DNS")
        self.dit(verifier.adresse("127.0.0.1", 1), ATTENTION, "ne répond pas d'ici", "refused")

    def test_la_commande_et_son_programme(self):
        self.assertIn('installation/verifier.py"', lire("atboard/outil/verifier.py"))
        fait = subprocess.run([sys.executable, "-B", f"{OUTIL}/bin/atboard", "verifier", "--de-trop"], cwd=OUTIL, env={**os.environ, "ATBOARD_CONFIG": "tests/config.toml"}, capture_output=True, text=True, timeout=60)
        self.assertEqual((fait.returncode, "--de-trop" in fait.stderr), (2, True))


if __name__ == "__main__":
    unittest.main()
