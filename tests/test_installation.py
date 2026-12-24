"""L'installation, sans toucher à la machine : le rendu des gabarits ; `install.sh --a-blanc` et `essai.sh --a-blanc`, lancés
pour de bon avec de faux programmes en tête du PATH ; et l'installateur lui-même dans une racine d'essai, où ce qu'il écrit
reste sous un dossier temporaire et où ses commandes sont notées au lieu d'être lancées (git excepté, qui ne fait que lire).

Le filet du « tout ou rien » est ici : nginx refuse → rien n'est changé ; la page ne répond pas après son redémarrage →
l'ancienne version reprend. Rien, dans ce module, ne lance `install.sh` sans `--a-blanc` : en root, il installerait.
"""

import glob
import grp
import json
import os
import re
import shlex
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

from atboard.socle import reglages
from installation import crochets, epreuves, installer, machine, prerequis, rendre
from installation.forme import Conf, arbre
from tests import OUTIL, lire

# Un faux programme : il note comment on l'appelle, dit une version, et ne fait rien d'autre.
FAUX = """#!/bin/sh
moi="$(basename "$0")"
echo "$moi $*" >>"$FAUX_JOURNAL"
case "$moi $*" in
  "gh auth status") echo "Token: gho_FAUXJETON"; [ -z "${FAUX_GH_DECONNECTE:-}" ] ;;
  "gh --version") echo "gh version 2.108.0 (2026-01-01)" ;;
  "tmux -V") echo "tmux ${FAUX_TMUX:-3.3a}" ;;
  "claude --version") echo "2.1.353 (Claude Code)" ;;
  "codex --version") echo "codex-cli 0.177.4" ;;
  "nginx -V") echo "nginx version: nginx/1.22.1" >&2 ;;
esac
"""
PROGRAMMES = ("tmux", "gh", "claude", "codex", "nginx", "systemctl", "systemd-run")
GIT = {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null", "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}  # fmt: skip


def git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, env={**os.environ, **GIT}, capture_output=True, text=True, check=True).stdout.strip()


def ecrit(chemin, texte, mode=0o644):
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with open(chemin, "w", encoding="utf-8") as f:
        f.write(texte)
    os.chmod(chemin, mode)


def contenu(racine, sauf=()):
    """{chemin: ce qu'il est} de tout ce que porte ce dossier : le texte d'un fichier et ses droits, la cible d'un lien."""
    vu = {}
    for dossier, sous, fichiers in os.walk(racine):
        for nom in (*sous, *fichiers):
            chemin = os.path.join(dossier, nom)
            relatif = os.path.relpath(chemin, racine)
            if "/.git/" in f"/{relatif}/" and "/hooks/pre-push" not in f"/{relatif}" or relatif in sauf or "__pycache__" in relatif:
                continue
            if os.path.islink(chemin):
                vu[relatif] = "→ " + os.readlink(chemin)
            elif os.path.isfile(chemin):
                with open(chemin, "rb") as f:
                    vu[relatif] = (f.read(), stat.S_IMODE(os.stat(chemin).st_mode))
            else:
                vu[relatif] = stat.S_IMODE(os.stat(chemin).st_mode)
    return vu


def poses(racine):
    """Les fichiers et les liens de ce dossier, sans ses dossiers : un dossier parent créé au passage et laissé vide ne compte pas."""
    return {nom: quoi for nom, quoi in contenu(racine).items() if not isinstance(quoi, int)}


# ── Les gabarits et leur rendu ─────────────────────────────────────────────────────────────────


class Gabarits(unittest.TestCase):
    def test_une_marque_une_liste_un_bloc(self):
        gabarit = "a @UN@ @UN@\n# @SI OUI@\nallow @LISTE@;\n# @SI !OUI@\njamais\n# @FIN OUI@\n# @FIN OUI@\n<!-- @SI NON@ -->\nnon plus @INCONNUE@\n<!-- @FIN NON@ -->\nvide @VIDE@;\nfin"
        rendu = rendre.rendre(gabarit, {"UN": 1, "LISTE": ["x", "y"], "VIDE": []}, {"OUI": True, "NON": False})
        self.assertEqual(rendu, "a 1 1\nallow x;\nallow y;\nfin")  # une liste : une ligne par élément, aucune si elle est vide

    def test_ce_qui_ne_se_rend_pas_est_une_erreur_jamais_un_blanc(self):
        for gabarit in ("@INCONNUE@", "# @SI INCONNU@\n# @FIN INCONNU@", "# @SI OUI@\njamais fermé", "# @FIN OUI@", "@LISTE@ et @UN@", "# @SI OUI@\n# @SI NON@\n# @FIN OUI@\n# @FIN NON@"):
            with self.assertRaises(rendre.Erreur, msg=gabarit):
                rendre.rendre(gabarit, {"UN": 1, "LISTE": ["x"]}, {"OUI": True, "NON": False})

    def test_rendre_py_ecrit_tout_dans_le_dossier_qu_on_lui_donne_et_rien_ailleurs(self):
        with tempfile.TemporaryDirectory() as tmp:
            fait = subprocess.run([sys.executable, "-B", f"{OUTIL}/installation/rendre.py", "--sortie", f"{tmp}/rendu", "--nginx"], capture_output=True, text=True, cwd=tmp)
            self.assertEqual((fait.returncode, fait.stderr), (0, ""))
            ecrits = contenu(f"{tmp}/rendu")
            self.assertEqual(sorted(fait.stdout.split()), sorted(f"{tmp}/rendu/{nom}" for nom, quoi in ecrits.items() if isinstance(quoi, tuple)))
            self.assertEqual({nom: quoi[0].decode() for nom, quoi in ecrits.items() if isinstance(quoi, tuple)},
                             {"nginx.conf": rendre.nginx(), **{f"systemd/{n}": t for n, t in rendre.unites().items()}, **{f"pages/{n}": t for n, t in rendre.pages().items()}})  # fmt: skip
            self.assertEqual({quoi[1] for quoi in ecrits.values() if isinstance(quoi, tuple)}, {0o644})
            self.assertEqual(os.listdir(tmp), ["rendu"])
            liste = subprocess.run([sys.executable, "-B", f"{OUTIL}/installation/rendre.py", "--lister"], capture_output=True, text=True, cwd=tmp)
            self.assertEqual((liste.stdout.split(), os.listdir(tmp)), ([n for n in sorted(ecrits) if n.startswith("systemd/")] + [n for n in sorted(ecrits) if n.startswith("pages/")], ["rendu"]))

    def rate(self, toml):
        """Pourquoi ces réglages ne se rendent pas (la sortie d'erreur de rendre.py)."""
        with tempfile.TemporaryDirectory() as tmp:
            ecrit(f"{tmp}/projet.toml", toml)
            fait = subprocess.run([sys.executable, "-B", f"{OUTIL}/installation/rendre.py", "--sortie", f"{tmp}/rendu", "--nginx"], capture_output=True, text=True,
                                  env={**os.environ, "ATBOARD_CONFIG": f"{tmp}/projet.toml"})  # fmt: skip
            self.assertEqual((fait.returncode, fait.stdout, os.path.exists(f"{tmp}/rendu")), (1, "", False), toml)
            return fait.stderr

    def test_un_reglage_qui_ne_s_ecrit_pas_tel_quel_est_refuse(self):
        """Ce qui vient des réglages s'écrit dans des unités et dans nginx : rien n'y entre qui pourrait y ajouter une ligne."""
        projet = '[projet]\ndepot = "/srv/projet"\ndomaine = "example.org"\n'
        for toml, mot in (('[projet]\ndepot = "/srv/mon projet"\ndomaine = "example.org"\n', "depot"), ('[projet]\ndepot = "/srv/projet"\n', "localhost"),
                          (projet + '[page]\nreseaux = ["10.0.0.0/8; allow all"]\n', "reseaux"), (projet + "[page]\nreseaux = []\n", "reseaux"),
                          (projet + '[apercu]\nmain = "https://ailleurs.example.org"\n', "main"), (projet + '[apercu]\nmain = "http://127.0.0.1:5173"\nport = 443\n', "ports"),
                          (projet + '[page]\ncertificat = "/etc/x.pem;"\ncle = "/etc/x.key"\n', "certificat"), (projet + '[machine]\ntranche = "agents"\n', "tranche"),
                          (projet.replace("example.org", "example.org/x"), "domaine"), (projet + '[chemins]\nrc = "/run/x y"\n', "[chemins] rc")):  # fmt: skip
            erreur = self.rate(toml)
            self.assertTrue(erreur.startswith("✗ ") and mot in erreur and "Traceback" not in erreur, (toml, erreur))


# ── `install.sh --a-blanc` et `essai.sh --a-blanc`, pour de bon ────────────────────────────────


class ABlanc(unittest.TestCase):
    """Les deux programmes, tels qu'on les lance, avec les réglages d'une installation inventée dans un dossier temporaire."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        ecrit(f"{self.tmp}/faux", FAUX, 0o755)
        os.mkdir(f"{self.tmp}/bin")
        for nom in PROGRAMMES:
            os.symlink(f"{self.tmp}/faux", f"{self.tmp}/bin/{nom}")
        git("init", "-q", "-b", "main", f"{self.tmp}/depot")
        git("remote", "add", "origin", "https://jeton-secret@github.com/exemple/projet.git", cwd=f"{self.tmp}/depot")
        for nom in ("cert.pem", "cle.pem", "journal"):
            ecrit(f"{self.tmp}/{nom}", "")
        self.config = f"{self.tmp}/projet.toml"
        self.regler("")

    def regler(self, plus):
        ecrit(self.config, f"""prefixe = "essai-test"
[projet]
nom = "Projet"
depot = "{self.tmp}/depot"
domaine = "example.org"
[comptes.principal]
[machine]
domicile = "{self.tmp}"
groupe_socket = "{grp.getgrgid(os.getgid()).gr_name}"
[outils]
claude = "{self.tmp}/bin/claude"
codex = "{self.tmp}/bin/codex"
commande = "{self.tmp}/pose/bin/atboard"
[chemins]
installation = "{self.tmp}/pose/lib"
libexec = "{self.tmp}/pose/libexec"
etat = "{self.tmp}/pose/etat"
etat_discord = "{self.tmp}/pose/discord"
[page]
certificat = "{self.tmp}/cert.pem"
cle = "{self.tmp}/cle.pem"
{plus}""")

    def lance(self, programme, *args, **env):
        """(code, sortie, erreur, ce que les faux programmes ont reçu) ; rien d'autre n'a changé dans le dossier de l'essai."""
        # Le garde-fou de ce module : sans `--a-blanc`, seulement `install.sh` sans réglages, qu'il refuse (ceux des tests,
        # ATBOARD_CONFIG, ne lui parviennent jamais). En root, il installerait ; et `essai.sh` trouve seul les réglages
        # d'une machine qui n'a qu'une installation.
        self.assertTrue("--a-blanc" in args or (programme == "install.sh" and not any(a.startswith("--config") for a in args)), args)
        propre = {cle: valeur for cle, valeur in os.environ.items() if not cle.startswith("ATBOARD_") and cle != "PORT"}
        ecrit(f"{self.tmp}/journal", "")
        avant = contenu(self.tmp, sauf=("journal",))
        fait = subprocess.run([f"{OUTIL}/{programme}", *args], capture_output=True, text=True, cwd=self.tmp, timeout=120,
                              env={**propre, **GIT, "PATH": f"{self.tmp}/bin:{os.environ['PATH']}", "FAUX_JOURNAL": f"{self.tmp}/journal", **env})  # fmt: skip
        self.assertEqual(contenu(self.tmp, sauf=("journal",)), avant)
        with open(f"{self.tmp}/journal", encoding="utf-8") as f:
            return fait.returncode, fait.stdout, fait.stderr, sorted(set(f.read().splitlines()))

    def test_il_dit_tout_ce_qu_il_ferait_et_ne_fait_rien(self):
        code, sortie, erreur, appels = self.lance("install.sh", "--config", self.config, "--a-blanc", "--nginx")
        self.assertEqual((code, erreur), (0, ""), sortie)
        # Seules des questions ont été posées aux programmes : leur version, et si `gh` est connecté. Ni systemd, ni `nginx -t`.
        self.assertEqual(appels, ["claude --version", "codex --version", "gh --version", "gh auth status", "nginx -V", "tmux -V"])
        unites = [f"essai-test-{os.path.basename(g)}" for g in glob.glob(f"{OUTIL}/installation/systemd/*")]
        for attendu in (*(f"· /etc/systemd/system/{u}" for u in unites), "· nginx -t", "· systemctl daemon-reload", f"· {self.tmp}/pose/lib/courant → {self.tmp}/pose/lib/",
                        f"· {self.tmp}/pose/bin/atboard → {self.tmp}/pose/lib/courant/bin/atboard", "· systemctl restart essai-test-versions.service essai-test-traitements.service",
                        "· systemctl reload nginx", "· systemctl enable --now essai-test-sync-main.timer essai-test-suivi-pr.timer essai-test-jetons.timer essai-test-menage.timer",
                        f"· {self.tmp}/pose/etat/ (0700)", f"· {self.tmp}/depot/.claude/settings.json", f"· {self.tmp}/depot/.git/hooks/pre-push", "· systemctl enable essai-test-rc@principal.service",
                        "claude` ; accepte de faire confiance au dossier, puis /login", "`codex login`", "`gh auth login`", "`atboard acces`", "https://dev.example.org", "systemctl enable --now essai-test-brief.timer"):  # fmt: skip
            self.assertIn(attendu, sortie)
        self.assertTrue(sortie.rstrip().endswith("À blanc : rien n'a été changé."), sortie[-300:])
        # `[projet] github` manque : lu dans l'adresse d'`origin` et DIT, sans rien réécrire ; ni le jeton de l'adresse ni celui de `gh` ne paraissent.
        self.assertIn("`origin` mène à « exemple/projet »", sortie)
        self.assertEqual([secret for secret in ("jeton-secret", "gho_FAUXJETON") if secret in sortie + erreur], [])
        self.assertEqual(glob.glob("/etc/systemd/system/essai-test-*") + glob.glob("/etc/nginx/*/essai-test.conf"), [])  # ni dans le dossier de l'essai, ni sur la machine

    def test_une_version_jamais_essayee_avertit_et_ce_qui_manque_arreterait(self):
        code, sortie, _, _ = self.lance("install.sh", "--config", self.config, "--a-blanc", FAUX_TMUX="3.5a")
        self.assertEqual(code, 0, sortie)
        self.assertIn("⚠ tmux 3.5a : cette version de l'outil a été essayée avec 3.3a", sortie)
        self.assertNotIn("nginx", sortie.split("À faire toi-même")[0])  # sans `--nginx`, nginx n'est ni regardé ni touché
        self.regler('[codex]\nactif = false\n[acces]\nmode = "delegue"\n[inconnue]\ncle = 1\n')
        code, sortie, erreur, appels = self.lance("install.sh", "--config", self.config, "--a-blanc", FAUX_GH_DECONNECTE="1")
        self.assertEqual((code, erreur), (1, ""))
        self.assertIn("✗ gh n'est pas connecté à GitHub : `gh auth login`, par toi", sortie)
        self.assertIn("⚠ réglage inconnue : inconnu de l'outil", sortie)
        self.assertIn("· systemctl daemon-reload", sortie)  # il dit quand même tout ce qu'il ferait
        self.assertTrue(sortie.rstrip().endswith("la vraie installation s'arrêterait avant de rien changer."), sortie[-300:])
        self.assertEqual(([a for a in appels if a.startswith("codex")], "codex login" in sortie, "acces`" in sortie), ([], False, False))  # ni Codex, ni mot de passe : rien à en dire

    def test_sans_reglages_ou_avec_un_mot_de_trop_il_refuse_avant_tout(self):
        for args, mot in (((), "--config"), (("--config", f"{self.tmp}/absent.toml", "--a-blanc"), "ne se lit pas"), (("--config", self.config, "--a-blanc", "--force"), "--force")):
            code, sortie, erreur, appels = self.lance("install.sh", *args)
            self.assertEqual((code, sortie, appels), (2, "", []), args)
            self.assertTrue(erreur.startswith("✗ ") and mot in erreur and erreur.rstrip().endswith("; rien n'est changé."), erreur)
        ecrit(self.config, "[projet\n")
        code, _, erreur, _ = self.lance("install.sh", "--config", self.config, "--a-blanc")
        self.assertEqual((code != 0, "réglages illisibles" in erreur, "Traceback" in erreur), (True, True, False))

    def test_un_essai_a_ses_unites_ses_sockets_et_son_adresse(self):
        config = f"{OUTIL}/tests/config.toml"
        code, sortie, erreur, appels = self.lance("essai.sh", "--config", config, "--port", "9453", "--a-blanc")
        self.assertEqual((code, erreur, appels), (0, "", []), sortie)
        unites = re.findall(r"--unit=(\S+)", sortie)
        self.assertEqual(unites, ["atboard-essai-9453-page", "atboard-essai-9453-nginx", "atboard-essai-9453-traitements"])
        self.assertTrue(reglages.ESSAI_UNITE.match(unites[0] + ".service"))  # ce nom ouvre à la page à l'essai ce que demandent ses sessions
        page, _, releve = [ligne for ligne in sortie.splitlines() if "systemd-run" in ligne]
        for attendu in ("--slice=system.slice", "RuntimeMaxSec=12h", f"--setenv=ATBOARD_CONFIG={config}", "--setenv=ATBOARD_PAGE_ORIGINE=https://dev.example.org:9453",
                        "--setenv=ATBOARD_APP_ORIGINE=https://dev.example.org:9454", "--setenv=ATBOARD_VERSIONS_SOCKET=/run/atboard-essai-9453/page.sock",
                        f"--setenv=ATBOARD_COMMANDE={OUTIL}/bin/atboard", f"{rendre.PYTHON} {OUTIL}/bin/atboard-versions"):  # fmt: skip
            self.assertIn(attendu, page)
        self.assertIn("--setenv=ATBOARD_TRAITEMENTS_JOURNAL=/run/atboard-essai-9453/traitements.jsonl", releve)  # son journal à lui
        self.assertNotIn("ATBOARD_TRAITEMENTS_JOURNAL", page)
        self.assertIn("https://dev.example.org:9453 (la page), https://dev.example.org:9454 (l'app du projet)", sortie)
        self.assertFalse(os.path.exists("/run/atboard-essai-9453"))
        code, sortie, _, appels = self.lance("essai.sh", "--config", config, "--a-blanc", "stop", PORT="9453")
        self.assertEqual((code, appels, "· systemctl stop atboard-essai-9453-page" in sortie, "systemd-run" in sortie), (0, [], True, False))
        self.assertEqual(self.lance("essai.sh", "--config", config, "--port", "80", "--a-blanc")[0], 2)

    def test_le_nginx_d_un_essai_est_entier_et_a_part(self):
        code = ("import json; from installation import essai, rendre; e = essai.Essai(9443); "
                "print(json.dumps([essai.configuration(e, 'www-data'), rendre.nginx(pages=e.run + '/www', journaux=e.run + '/', cache=e.run + '/session')]))")
        env = {**os.environ, "ATBOARD_PAGE_ORIGINE": "https://dev.example.org:9443", "ATBOARD_APP_ORIGINE": "https://dev.example.org:9444",
               "ATBOARD_VERSIONS_SOCKET": "/run/atboard-essai/page.sock", "ATBOARD_TRAITEMENTS_SOCKET": "/run/atboard-essai/traitements.sock"}  # fmt: skip
        entiere, site = json.loads(subprocess.run([sys.executable, "-B", "-c", code], cwd=OUTIL, env=env, capture_output=True, text=True, check=True).stdout)
        lu = arbre(entiere)
        self.assertEqual([nom for nom, _, _ in lu], ["user", "worker_processes", "pid", "error_log", "events", "http"])
        self.assertEqual((lu[0][1], lu[2][1]), (["www-data", reglages.SOCKET_GROUP], ["/run/atboard-essai/nginx.pid"]))
        http, du_site = lu[-1][2], arbre(site)
        self.assertEqual((http[-len(du_site):], Conf(site).fautes()), (du_site, []))  # le site de rendre.py, entier, et rien après
        autour = [(nom, args[0]) for nom, args, _ in http[: -len(du_site)]]
        self.assertEqual(autour[:4], [("include", "/etc/nginx/mime.types"), ("default_type", "application/octet-stream"), ("server_tokens", "off"), ("gzip", "on")])
        self.assertEqual(autour[4:], [(f"{nom}_temp_path", f"/run/atboard-essai/tmp-{nom}") for nom in ("client_body", "proxy", "fastcgi", "uwsgi", "scgi")])
        ecoutes = sorted({args[0] for nom, _, serveur in du_site if nom == "server" for n, args, _ in serveur if n == "listen"})
        self.assertEqual(ecoutes, ["9443", "9444", "[::]:9443", "[::]:9444"])  # ni 80 ni 443 : ceux de la page en service
        ecrits = re.findall(r"(?m)^\s*(?:pid|error_log|access_log|proxy_cache_path|\w+_temp_path)\s+([^\s;]+)", entiere)
        self.assertGreaterEqual(len(ecrits), 10)  # son pid, ses journaux, ses tampons, ses verdicts de session
        self.assertEqual([chemin for chemin in ecrits if chemin != "off" and not chemin.startswith("/run/atboard-essai/")], [])


# ── L'installateur dans une racine d'essai ─────────────────────────────────────────────────────


class Banc(unittest.TestCase):
    """Une racine d'essai avec le dépôt du projet : ce qui s'écrit y va, ce qui se lance est noté (`self.appels`)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        env = mock.patch.dict(os.environ, GIT)
        env.start()
        self.addCleanup(env.stop)
        self.depot = self.tmp + reglages.MAIN
        git("init", "-q", "-b", "main", self.depot)
        self.appels, self.lignes, self.pannes = [], [], {}

    def faux(self, cmd, **options):
        if cmd[0] == "git":
            return machine.lancer(cmd, **options)
        self.appels.append(" ".join(cmd).replace(self.tmp, ""))
        panne = next((p for debut, p in self.pannes.items() if self.appels[-1].startswith(debut)), (0, "", ""))
        if isinstance(panne, BaseException):
            raise panne
        return panne

    def machine(self, **options):
        return machine.Machine(racine=self.tmp, sortie=self.lignes.append, lancer=self.faux, **options)

    def poser(self, nginx=False, repond=(), **options):
        """Une installation ; `repond` : ce que la page répond à chaque fois qu'on lui demande (puis oui)."""
        m, reponses = self.machine(**options), iter(repond)
        with mock.patch.object(installer, "_repondent", lambda _m: next(reponses, True)):
            installer.poser(m, nginx, crochets.prevoir(m)[0])

    def rate(self, **options):
        """L'échec d'une installation, et ce qu'elle a lancé."""
        debut = len(self.appels)
        with self.assertRaises(installer.Echec) as echec:
            self.poser(**options)
        return echec.exception, self.appels[debut:]

    def ici(self, chemin):
        return self.tmp + chemin

    def en_service(self):
        return os.path.basename(os.readlink(self.ici(f"{reglages.INSTALLATION}/courant")))


class Poser(Banc):
    def test_une_premiere_installation_pose_tout_dans_l_ordre(self):
        os.makedirs(self.ici("/etc/nginx/sites-available"))
        os.makedirs(self.ici("/etc/nginx/sites-enabled"))
        self.poser(nginx=True)
        version = self.ici(f"{reglages.INSTALLATION}/{self.en_service()}")
        self.assertEqual(os.readlink(self.ici(f"{reglages.INSTALLATION}/courant")), version)
        self.assertEqual(set(os.listdir(version)) - set(installer.EN_PLUS), {*installer.CODE, installer.SOURCE, "pages"})  # la documentation suit, quand elle est là
        self.assertEqual({nom: stat.S_IMODE(os.stat(f"{version}/bin/{nom}").st_mode) for nom in os.listdir(version + "/bin")}, dict.fromkeys(os.listdir(f"{OUTIL}/bin"), 0o755))
        self.assertEqual((glob.glob(f"{version}/**/__pycache__", recursive=True), sorted(os.listdir(f"{version}/pages"))), ([], sorted(rendre.pages())))
        self.assertEqual(os.readlink(self.ici(reglages.ATBOARD)), self.ici(f"{reglages.INSTALLATION}/courant/bin/atboard"))
        self.assertEqual({nom: os.readlink(self.ici(f"{reglages.LIBEXEC}/{nom}")) for nom in os.listdir(self.ici(reglages.LIBEXEC))},
                         {nom: self.ici(f"{reglages.INSTALLATION}/courant/bin/{nom}") for nom in ("atboard-rc", "atboard-traitements", "atboard-versions")})  # fmt: skip
        self.assertEqual([stat.S_IMODE(os.stat(self.ici(d)).st_mode) for d in (reglages.STATE, reglages.STATE_DISCORD)], [0o700, 0o700])
        self.assertEqual({nom: lire(self.ici(f"{installer.SYSTEMD}/{nom}")) for nom in os.listdir(self.ici(installer.SYSTEMD))}, rendre.unites())
        self.assertEqual(lire(self.ici("/etc/nginx/sites-available/atboard.conf")), rendre.nginx())
        self.assertEqual(os.readlink(self.ici("/etc/nginx/sites-enabled/atboard.conf")), self.ici("/etc/nginx/sites-available/atboard.conf"))
        crochet = json.loads(lire(f"{self.depot}/.claude/settings.json"))["hooks"]
        self.assertEqual([(c["command"], c["timeout"]) for e in ("WorktreeCreate", "WorktreeRemove") for g in crochet[e] for c in g["hooks"]],
                         [(f"ATBOARD_CONFIG={shlex.quote(reglages.CONFIG)} {reglages.ATBOARD} hook-create", reglages.WT_PREPARER_DELAI + 60),
                          (f"ATBOARD_CONFIG={shlex.quote(reglages.CONFIG)} {reglages.ATBOARD} hook-remove", 120)])  # fmt: skip
        self.assertEqual((lire(f"{self.depot}/.git/hooks/pre-push"), stat.S_IMODE(os.stat(f"{self.depot}/.git/hooks/pre-push").st_mode)), (lire("installation/pre-push").replace("@BRANCHE@", "main"), 0o755))
        # nginx vérifié AVANT tout ; le code essayé avant la bascule ; nginx rechargé une fois la page debout ; les minuteurs à la fin.
        ordre = [next(i for i, a in enumerate(self.appels) if a.startswith(debut)) for debut in (
            "nginx -t", f"{rendre.PYTHON} -m compileall", f"{reglages.INSTALLATION}/{self.en_service()}/bin/atboard --help", "systemctl daemon-reload",
            f"systemctl enable {reglages.PAGE_UNITE}", f"systemctl restart {reglages.PAGE_UNITE} {reglages.MACHINE_UNITE}", "systemctl reload nginx",
            f"systemctl enable --now {reglages.PREFIXE}-sync-main.timer", f"systemctl enable {reglages.RC_UNITE.format(reglages.COMPTE_DEFAUT)}")]  # fmt: skip
        self.assertEqual(ordre, sorted(ordre), self.appels)
        self.assertEqual([a for a in self.appels if any(nom in a for nom in ("brief", "bilan", "relecture"))], [])  # posés, pas activés : au propriétaire

    def test_la_relancer_ne_refait_que_ce_qui_change(self):
        self.poser(nginx=True)
        premiere, debut, appels = self.en_service(), len(self.lignes), len(self.appels)
        self.poser(nginx=True)
        suite = "\n".join(self.lignes[debut:])
        self.assertNotEqual(self.en_service(), premiere)
        self.assertEqual([mot for mot in (installer.SYSTEMD, "/etc/nginx", "settings.json", "pre-push") if mot in suite], [], suite)  # unités, nginx, crochets : déjà ceux-là
        self.assertNotIn("nginx -t", self.appels[appels:])
        self.assertEqual(len(json.loads(lire(f"{self.depot}/.claude/settings.json"))["hooks"]["WorktreeCreate"]), 1)
        self.assertIn(premiere, os.listdir(self.ici(reglages.INSTALLATION)))  # l'ancienne version reste : on peut y revenir

    def test_nginx_refuse_et_rien_n_est_change(self):
        ecrit(self.ici("/etc/nginx/conf.d/atboard.conf"), "l'ancienne configuration\n")
        avant = contenu(self.tmp)
        self.pannes["nginx -t"] = (1, "", 'nginx: [emerg] 77#77: unknown directive "x" in /etc/nginx/conf.d/atboard.conf:3\nnginx: configuration file /etc/nginx/nginx.conf test failed\n')
        echec, appels = self.rate(nginx=True)
        self.assertEqual((echec.raison, echec.etat), ('nginx refuse la nouvelle configuration (unknown directive "x" in /etc/nginx/conf.d/atboard.conf:3)', "rien n'est changé"))
        self.assertEqual((appels, contenu(self.tmp)), (["nginx -t"], avant))  # l'ancienne configuration est revenue, et rien d'autre n'a été posé ni lancé

    def test_la_page_ne_repond_pas_et_l_ancienne_version_reprend(self):
        self.poser(nginx=True)
        avant = contenu(self.tmp)
        with mock.patch.object(rendre, "unites", lambda: {reglages.PAGE_UNITE: "une unité qui change\n", f"{reglages.PREFIXE}-neuve.service": "une unité de plus\n"}), \
                mock.patch.object(rendre, "nginx", lambda *a, **k: "une configuration qui change\n"):  # fmt: skip
            echec, appels = self.rate(nginx=True, repond=(False,))
            self.assertEqual((echec.etat, "ne répond pas après son redémarrage" in echec.raison), ("l'ancienne version est toujours en service", True))
            relance = f"systemctl restart {reglages.PAGE_UNITE} {reglages.MACHINE_UNITE}"
            self.assertEqual([a for a in appels if a.startswith("systemctl")], ["systemctl daemon-reload", f"systemctl enable {reglages.PAGE_UNITE} {reglages.MACHINE_UNITE}", relance, "systemctl daemon-reload", relance])
            self.assertEqual(contenu(self.tmp), avant)  # unités, configuration de nginx, lien `courant`, version neuve : tout est comme avant
            echec, _ = self.rate(repond=(False, False))
            self.assertEqual((echec.etat, contenu(self.tmp)), (f"⚠ l'ancienne version ne repart pas non plus : journalctl -u {reglages.PAGE_UNITE}", avant))

    def test_une_premiere_installation_ratee_ne_laisse_rien(self):
        avant = poses(self.tmp)
        echec, appels = self.rate(repond=(False,))
        self.assertEqual((echec.etat, poses(self.tmp)), ("rien n'est installé", avant))
        self.assertEqual([d for d in (reglages.INSTALLATION, reglages.LIBEXEC, reglages.STATE, reglages.STATE_DISCORD, reglages.WT_ROOT) if os.path.exists(self.ici(d))], [])
        self.assertEqual(appels[-2:], [f"systemctl disable --now {reglages.PAGE_UNITE} {reglages.MACHINE_UNITE}", "systemctl daemon-reload"])

    def test_un_arret_en_route_remet_tout_nginx_compris(self):
        self.poser(nginx=True)
        avant = contenu(self.tmp)
        self.pannes["systemctl enable --now"] = KeyboardInterrupt()
        with mock.patch.object(rendre, "nginx", lambda *a, **k: "une configuration qui change\n"):
            echec, appels = self.rate(nginx=True)
        self.assertEqual((echec.raison, echec.etat, contenu(self.tmp)), ("arrêtée en route (KeyboardInterrupt)", "l'ancienne version est toujours en service", avant))
        self.assertEqual(appels.count("systemctl reload nginx"), 2)  # il avait pris la nouvelle configuration : il reprend l'ancienne

    def test_ce_qui_est_a_une_autre_installation_n_est_pas_repris(self):
        os.makedirs(os.path.dirname(self.ici(reglages.ATBOARD)))
        os.symlink("/ailleurs/courant/bin/atboard", self.ici(reglages.ATBOARD))
        avant = poses(self.tmp)
        echec, appels = self.rate()
        self.assertEqual((echec.etat, "mène ailleurs" in echec.raison and "[outils] commande" in echec.raison, poses(self.tmp)), ("rien n'est changé", True, avant))
        self.assertFalse(os.path.exists(self.ici(reglages.INSTALLATION)))
        self.assertEqual([a for a in appels if a.startswith("systemctl")], [])

    def test_les_vieilles_versions_ne_partent_qu_une_fois_la_nouvelle_en_service(self):
        for nom in ("20200101-000000-0.0.1", "20200102-000000-0.0.1", "20200103-000000-0.0.1", "20200104-000000-0.0.1", "a-la-main"):
            os.makedirs(self.ici(f"{reglages.INSTALLATION}/{nom}"))
        os.symlink(self.ici(f"{reglages.INSTALLATION}/20200101-000000-0.0.1"), self.ici(f"{reglages.INSTALLATION}/courant"))  # celle en service n'est jamais retirée avant la bascule
        self.poser()
        self.assertEqual(sorted(os.listdir(self.ici(reglages.INSTALLATION))), ["20200103-000000-0.0.1", "20200104-000000-0.0.1", self.en_service(), "a-la-main", "courant"])
        retraits = [i for i, ligne in enumerate(self.lignes) if "retiré : " in ligne]
        self.assertGreater(min(retraits), max(i for i, ligne in enumerate(self.lignes) if "systemctl" in ligne))

    def test_repondre_c_est_rendre_200_pas_seulement_ecouter(self):
        chemin = f"{self.tmp}/s.sock"
        self.assertFalse(epreuves.repond(chemin, "/", delai=0))  # personne
        serveur = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.addCleanup(serveur.close)
        serveur.bind(chemin)
        serveur.listen(2)

        def servir(reponse):
            client, _ = serveur.accept()
            with client:
                demande = client.recv(1024)
                client.sendall(reponse if demande.startswith(b"GET /etat HTTP/1.0\r\n") else b"HTTP/1.0 400 x\r\n\r\n")

        for reponse, attendu in ((b"HTTP/1.0 200 OK\r\n\r\n{}", True), (b"HTTP/1.0 503 Service Unavailable\r\n\r\n", False)):
            fil = threading.Thread(target=servir, args=(reponse,), daemon=True)
            fil.start()
            self.assertEqual(epreuves.repond(chemin, "/etat", delai=0), attendu, reponse)
            fil.join(5)

    def test_a_blanc_rien_n_est_ecrit_ni_lance(self):
        avant = contenu(self.tmp)
        self.poser(nginx=True, a_blanc=True)
        self.assertEqual((contenu(self.tmp), self.appels), (avant, []))
        self.assertEqual({ligne[:4] for ligne in self.lignes if ligne.startswith("  ") and not ligne.startswith("  ⚠")}, {"  · "})


class Installer(Banc):
    def installer(self, constats, epreuve=(), **options):
        with mock.patch.object(prerequis, "verifier", lambda m, nginx=False: constats), mock.patch.object(epreuves, "jouer", lambda m: epreuve), mock.patch.object(installer, "_repondent", lambda _m: True):
            return installer.installer(self.machine(**options))

    def test_ce_qui_manque_arrete_tout_avant_de_rien_changer(self):
        avant = contenu(self.tmp)
        with self.assertRaises(installer.Echec) as echec:
            self.installer([(prerequis.OK, "git 2.39"), (prerequis.ATTENTION, "tmux 9"), (prerequis.BLOQUE, "gh n'est pas connecté")])
        self.assertEqual((echec.exception.raison, echec.exception.etat, contenu(self.tmp), self.appels), ("gh n'est pas connecté", "rien n'est changé", avant, []))
        ecrit(f"{self.depot}/.claude/settings.json", "{ pas du JSON")  # un fichier du projet qu'on ne sait pas relire : pareil, et il reste tel quel
        with self.assertRaises(installer.Echec) as echec:
            self.installer([])
        self.assertEqual(("n'est pas du JSON" in echec.exception.raison, lire(f"{self.depot}/.claude/settings.json"), self.appels), (True, "{ pas du JSON", []))

    def test_un_avertissement_n_arrete_rien_et_a_blanc_tout_est_dit(self):
        self.assertEqual(self.installer([(prerequis.ATTENTION, "tmux 9 : jamais essayé")]), 0)
        self.assertIn("  ⚠ tmux 9 : jamais essayé", self.lignes)
        self.assertTrue(os.path.islink(self.ici(f"{reglages.INSTALLATION}/courant")))
        self.assertEqual(self.installer([(prerequis.BLOQUE, "gh n'est pas connecté")], a_blanc=True), 1)  # à blanc : dit, sans s'arrêter

    def test_pour_de_vrai_il_lui_faut_root_et_le_dit_sans_rien_faire(self):
        self.addCleanup(os.umask, os.umask(0o077))  # `main` règle le sien : celui des tests revient
        with mock.patch.object(os, "geteuid", lambda: 1000), mock.patch.object(machine, "Machine", side_effect=AssertionError("rien ne devait partir")), \
                mock.patch.object(sys, "stderr") as erreur:  # fmt: skip
            self.assertEqual(installer.main([]), 1)
        self.assertIn("à lancer en root", "".join(appel.args[0] for appel in erreur.write.call_args_list))


class Crochets(Banc):
    def test_ce_qui_est_deja_dans_les_reglages_de_claude_code_reste(self):
        autres = {"model": "opus", "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "x"}]}], "WorktreeCreate": [
            {"hooks": [{"type": "command", "command": "/usr/local/bin/atboard hook-create", "timeout": 300}]}, {"matcher": "", "hooks": [{"type": "command", "command": "echo autre"}]}]}}  # fmt: skip
        fusion, notes = crochets.fusionner(autres)
        self.assertEqual((fusion["model"], fusion["hooks"]["Stop"], len(notes)), ("opus", autres["hooks"]["Stop"], 1))
        self.assertEqual([c["command"] for g in fusion["hooks"]["WorktreeCreate"] for c in g["hooks"]], ["echo autre", crochets.commande("hook-create")])  # le nôtre, d'avant, est remplacé
        self.assertEqual(crochets.fusionner(fusion)[0], fusion)
        for faux in ([], {"hooks": []}, {"hooks": {"WorktreeCreate": {"x": 1}}}):
            with self.assertRaises(machine.Refus):
                crochets.fusionner(faux)

    def test_un_fichier_versionne_du_projet_n_est_pas_touche(self):
        ecrit(f"{self.depot}/.claude/settings.json", '{"model": "opus"}\n')
        git("add", ".claude/settings.json", cwd=self.depot)
        (reglages_de_claude, _), notes = crochets.prevoir(self.machine())
        self.assertEqual((reglages_de_claude[0], len(notes)), (f"{reglages.MAIN}/.claude/settings.local.json", 1))
        self.poser()
        self.assertEqual((lire(f"{self.depot}/.claude/settings.json"), git("status", "--porcelain", "--", ".claude/settings.json", cwd=self.depot)), ('{"model": "opus"}\n', "A  .claude/settings.json"))
        self.assertIn("WorktreeCreate", json.loads(lire(f"{self.depot}/.claude/settings.local.json"))["hooks"])

    def test_le_garde_fou_ne_remplace_pas_le_crochet_d_un_autre(self):
        ecrit(f"{self.depot}/.git/hooks/pre-push", "#!/bin/sh\n# celui du projet\n", 0o755)
        fichiers, notes = crochets.prevoir(self.machine())
        self.assertEqual(([f[0] for f in fichiers], len(notes)), ([f"{reglages.MAIN}/.claude/settings.json"], 1))
        ecrit(f"{self.depot}/.git/hooks/pre-push", f"#!/bin/sh\n{crochets.MARQUE} — une version d'avant\n", 0o755)  # le nôtre se met à jour
        self.assertEqual(crochets.prevoir(self.machine())[0][1][:2], (f"{reglages.MAIN}/.git/hooks/pre-push", lire("installation/pre-push").replace("@BRANCHE@", "main")))
        git("config", "core.hooksPath", ".husky", cwd=self.depot)
        self.assertEqual(len(crochets.prevoir(self.machine())[0]), 1)

    def test_depuis_le_worktree_d_une_tache_on_ne_pousse_jamais_main(self):
        git("commit", "-q", "--allow-empty", "-m", "un", cwd=self.depot)
        git("worktree", "add", "-q", "-b", "tache/x", f"{self.tmp}/tache", cwd=self.depot)

        self.poser()

        def pousse(ou, ref, **env):
            fait = subprocess.run(["sh", f"{self.depot}/.git/hooks/pre-push", "origin", "adresse"], cwd=ou, input=f"refs/heads/x {'a' * 40} {ref} {'b' * 40}\n", capture_output=True, text=True, env={**os.environ, "ATBOARD_PUSH_MAIN": "0", **env})
            return fait.returncode, fait.stderr

        self.assertEqual([pousse(f"{self.tmp}/tache", "refs/heads/tache/x")[0], pousse(self.depot, "refs/heads/main")[0], pousse(f"{self.tmp}/tache", "refs/heads/main", ATBOARD_PUSH_MAIN="1")[0]], [0, 0, 0])
        code, erreur = pousse(f"{self.tmp}/tache", "refs/heads/main")
        self.assertEqual((code, "ne pousse jamais main" in erreur, "git push -u origin HEAD" in erreur), (1, True, True))


class Prerequis(Banc):
    def test_les_versions_essayees_et_ce_qui_leur_ressemble(self):
        self.assertEqual(prerequis.essayees(), {"claude": "2.1.353", "codex": "0.177.4", "tmux": "3.3a", "git": "2.39", "gh": "2.108"})
        self.assertEqual([prerequis.version_dans(t) for t in ("tmux 3.3a", "git version 2.39.5", "gh version 2.108.0 (2026-01-01)", "2.1.353 (Claude Code)", "rien")], ["3.3a", "2.39.5", "2.108.0", "2.1.353", None])
        self.assertEqual([prerequis.convient(vue, "2.39") for vue in ("2.39", "2.39.5", "2.390", "2.4", "3.39")], [True, True, False, False, False])

    def test_le_depot_github_se_lit_dans_l_adresse_d_origin_et_rien_d_autre(self):
        self.assertIsNone(prerequis.depot_github(self.machine()))  # pas d'`origin`
        git("remote", "add", "origin", "x", cwd=self.depot)
        for adresse, attendu in (("https://github.com/exemple/projet.git", "exemple/projet"), ("git@github.com:exemple/projet", "exemple/projet"), ("https://jeton@github.com/ex-emple/pro.jet/", "ex-emple/pro.jet"),
                                 ("ssh://git@github.com/exemple/projet.git", "exemple/projet"), ("https://ailleurs.example.org/exemple/projet.git", None), ("/srv/depots/projet.git", None)):  # fmt: skip
            git("remote", "set-url", "origin", adresse, cwd=self.depot)
            self.assertEqual(prerequis.depot_github(self.machine()), attendu, adresse)

    def test_deux_installations_ne_partagent_rien(self):
        """Une autre installation de la machine (un autre fichier de /etc/atboard) qui aurait le même préfixe, le même dépôt ou la
        même commande : rien ne s'installe. Avec son préfixe à elle : rien à dire, sa commande par défaut porte son préfixe."""
        moi = prerequis.ressources(reglages.CONFIG)
        self.assertEqual(set(moi), {*prerequis.A_SOI, "CHEZ"})
        ecrit(self.ici(f"{reglages.DOSSIER_CONFIG}/jumelle.toml"), lire("tests/config.toml"))
        ecrit(self.ici(f"{reglages.DOSSIER_CONFIG}/voisine.toml"), 'prefixe = "voisine"\n[projet]\ndepot = "/srv/voisine"\ndomaine = "example.net"\n')
        ecrit(self.ici(f"{reglages.DOSSIER_CONFIG}/bonne.toml"), 'prefixe = "bonne"\n[projet]\ndepot = "/srv/bonne"\ndomaine = "example.com"\n[outils]\ncommande = "/usr/local/bin/bonne"\n')
        ecrit(self.ici(f"{reglages.DOSSIER_CONFIG}/cassee.toml"), "[projet\n")
        vus = list(prerequis._voisines(self.machine()))
        par_fichier = {nom: [texte for _, texte in vus if f"/{nom}.toml" in texte] for nom in ("jumelle", "voisine", "bonne", "cassee")}
        self.assertEqual((len(par_fichier["jumelle"]), len(par_fichier["voisine"]), len(par_fichier["bonne"]), len(par_fichier["cassee"])), (len(prerequis.A_SOI), 0, 0, 1))
        self.assertEqual(prerequis.ressources(self.ici(f"{reglages.DOSSIER_CONFIG}/voisine.toml"))["ATBOARD"], "/usr/local/bin/atboard-voisine")
        self.assertEqual({niveau for niveau, texte in vus if "cassee" not in texte}, {prerequis.BLOQUE})
        autre = prerequis.ressources(self.ici(f"{reglages.DOSSIER_CONFIG}/bonne.toml"))
        self.assertEqual({nom for nom in prerequis.A_SOI if moi[nom] == autre[nom]}, set())

    def test_des_reglages_lus_hors_du_dossier_commun_arretent_la_vraie_installation(self):
        """La commande `atboard`, tapée dans un terminal, ne les trouverait pas : à blanc, c'est dit sans arrêter."""
        ailleurs = f"{reglages.CONFIG} n'est pas dans {reglages.DOSSIER_CONFIG}/"
        self.assertEqual([niveau for niveau, texte in prerequis._reglages(self.machine()) if texte.startswith(ailleurs)], [prerequis.BLOQUE])
        self.assertEqual([niveau for niveau, texte in prerequis._reglages(self.machine(a_blanc=True)) if texte.startswith(ailleurs)], [prerequis.ATTENTION])


# ── Le dépôt ───────────────────────────────────────────────────────────────────────────────────


class Depot(unittest.TestCase):
    def test_les_programmes_se_lisent(self):
        for interprete, programme in (("bash", "install.sh"), ("bash", "essai.sh"), ("sh", "installation/pre-push")):
            fait = subprocess.run([interprete, "-n", f"{OUTIL}/{programme}"], capture_output=True, text=True)
            self.assertEqual((fait.returncode, fait.stderr), (0, ""), programme)
        for programme in ("install.sh", "essai.sh"):
            self.assertIn("--a-blanc", subprocess.run([f"{OUTIL}/{programme}", "--help"], capture_output=True, text=True, check=True).stdout)
        self.assertIn("la v0.1 tourne en root", lire("install.sh").split("set -euo pipefail")[0])  # dit en tête, avec la raison

    def test_les_lanceurs_sont_executables_dans_git(self):
        """Le droit que Git porte, pas celui du disque : un checkout neuf aurait les siens."""
        fait = subprocess.run(["git", "-C", OUTIL, "ls-files", "-s", "bin", "install.sh", "essai.sh"], capture_output=True, text=True)
        droits = {ligne.split("\t")[1]: ligne.split()[0] for ligne in fait.stdout.splitlines()}
        if not droits:
            self.skipTest("pas un dépôt git")
        self.assertEqual(droits, dict.fromkeys(["install.sh", "essai.sh", *(f"bin/{nom}" for nom in os.listdir(f"{OUTIL}/bin"))], "100755"))

    def test_la_ci_du_depot(self):
        ci = lire(".github/workflows/tests.yml")
        self.assertIn("\npermissions:\n  contents: read\n", ci)
        self.assertEqual(re.findall(r"(?m)^permissions:\n((?:  .*\n)+)", ci), ["  contents: read\n"])  # lire le dépôt, rien d'autre
        self.assertIn("- run: python -m unittest discover -s tests -t .\n", ci)
        # Une fois par version d'une PR prête, une fois sur main : ni les branches, ni les étiquettes, ni les brouillons n'en relancent.
        self.assertRegex(ci, r"(?m)^on:\n  push:\n    branches: \[main\]\n  pull_request:\n    types: \[opened, synchronize, reopened, ready_for_review\]\n\n")
        self.assertIn("    if: github.event_name == 'push' || !github.event.pull_request.draft\n", ci)
        self.assertEqual((re.findall(r'python: \[(.*)\]', ci), re.findall(r"node-version: (\S+)", ci), re.findall(r"runs-on: (\S+)", ci)), (['"3.11", "3.13"'], ["22"], ["ubuntu-latest"]))
        self.assertEqual(sorted(re.findall(r"uses: (\S+)", ci)), ["actions/checkout@v4", "actions/setup-node@v4", "actions/setup-python@v5"])  # une version majeure, jamais une branche

    def test_l_installation_ne_lit_ni_n_ecrit_aucun_identifiant(self):
        """Elle ne nomme aucun des fichiers où Claude Code, Codex, GitHub, Discord et la page gardent ce qui connecte, et ne
        demande à `gh` que s'il est connecté, en jetant ce qu'il répond."""
        sources = {nom: lire(nom) for nom in ("install.sh", "essai.sh", *(os.path.relpath(c, OUTIL) for c in glob.glob(f"{OUTIL}/installation/*.py")), "installation/pre-push")}
        for interdit in (".credentials", "auth.json", "hosts.yml", "auth token", "--show-token", "ACCES_FICHIER", "DISCORD_ENV", "DISCORD_BOT_TOKEN", "GH_TOKEN", "ANTHROPIC_API_KEY", "password", "getpass"):
            self.assertEqual([nom for nom, texte in sources.items() if interdit in texte], [], interdit)
        self.assertEqual(set(re.findall(r'\["gh", [^\]]*\]', "".join(sources.values()))), {'["gh", "--version"]', '["gh", "auth", "status"]', '["gh", "pr", "list", "--limit", "1", *depot.depot_gh()]'})
        self.assertIn('m.sonder(["gh", "auth", "status"], env=_environnement(), delai=30, muet=True)', sources["installation/prerequis.py"])
        self.assertEqual(machine.lancer(["sh", "-c", "echo secret; echo secret >&2; exit 3"], muet=True), (3, "", ""))  # `muet` : rien n'en est lu ni gardé


if __name__ == "__main__":
    unittest.main()
