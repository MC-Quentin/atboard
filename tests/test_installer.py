"""L'installation suivie : le dépôt du PROJET décrit comment l'outil s'installe pour lui, et une fusion qui y touche se met
en service au geste du propriétaire (outil/version.py, outil/installer.py).

Un dépôt « GitHub » inventé, l'arbre principal qui le suit, et l'installateur DU PROJET : un faux, qui note son passage,
« pose » ce que le dépôt décrit dans un dossier de l'essai, et sait échouer, attendre ou tamponner la version qu'il pose.
Fusionner, installer, échouer, recommencer. L'installateur de l'outil lui-même (install.sh) ne tourne pas ici.

Une installation lancée dans un fil se termine AVANT que l'essai rende les vrais chemins, même s'il échoue (`Machine.lancer`) :
un fil resté seul écrirait son échec dans l'état de la vraie machine. Et tant que ce module tourne, les vrais chemins
n'existent pas (`setUpModule`).
"""

import contextlib
import glob
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from unittest import mock

from atboard.outil import installer, version
from atboard.pr import github, regles, rendu
from atboard.socle import cache, commun, depot, reglages
from atboard.taches import synchro
from atboard.versions import echanges, fusion, installation, lancer
from tests import OUTIL
from tests.aides import TETE, pr

# Ce que le dépôt du projet inventé a de suivi (`[outil] chemins`), et son installateur (`[outil] installer`).
CHEMINS = r"^(outil/|infra/nginx\.conf$)(?!.*\.md$)"
INSTALLATEUR = "outil/install.sh"
# L'installateur du projet. Ce que le dépôt contient décide de ce qu'il fait : `outil/REFUSE` (il échoue en disant pourquoi),
# `outil/MUET` (il échoue sans un mot), `outil/TAMPONNE` (il pose lui-même une version de l'outil, et la tamponne).
# Un fichier `pannes/attendre` dans le dossier de l'essai le fait patienter.
FAUX = r"""#!/usr/bin/env bash
set -euo pipefail
R="$ATBOARD_ESSAI"
ICI="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
echo "installe $(git -C "$ICI" rev-parse HEAD) config=${ATBOARD_CONFIG:-} dans=$PWD" >>"$R/appels"
while [ -e "$R/pannes/attendre" ]; do sleep 0.02; done
echo "étape 1 : vérification"
if [ -e "$ICI/outil/MUET" ]; then exit 3; fi
if [ -e "$ICI/outil/REFUSE" ]; then
  echo "✗ nginx refuse la configuration : l'ancienne version est toujours en service."
  echo "(détail après la raison)"
  exit 1
fi
mkdir -p "$R/en-service"
cp "$ICI/outil/reglages.toml" "$R/en-service/reglages.toml"
if [ -e "$ICI/outil/TAMPONNE" ]; then
  VERSION="$R/installees/v$(date +%s%N)"
  mkdir -p "$VERSION"
  PYTHONPATH="$ATBOARD_OUTIL" python3 -c 'import sys; from atboard.outil import version; version.tamponner(*sys.argv[1:])' "$ICI" "$VERSION"
  ln -sfn "$VERSION" "$R/installees/courant"
fi
echo "✓ installé"
"""
GIT = {"GIT_CONFIG_GLOBAL": "/dev/null", **{f"GIT_{q}_{k}": "t@t" for q in ("AUTHOR", "COMMITTER") for k in ("NAME", "EMAIL")}}


def setUpModule():
    """Hors d'un essai, ces réglages mènent nulle part : un oubli ne trouve ni l'arbre principal, ni l'état, ni la version en service."""
    for nom in ("MAIN", "STATE", "INSTALLATION"):
        patch = mock.patch.object(reglages, nom, "/nonexistent/atboard-essai")
        patch.start()
        unittest.addModuleCleanup(patch.stop)


class Machine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """Un modèle, fait une fois : main, l'arbre principal, et une première installation notée."""
        cls.modele = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, cls.modele)
        cls.preparer(cls.modele)

    @classmethod
    def preparer(cls, r):
        travail = f"{r}/travail"
        for d in ("pannes", "etat", "installees", "travail/outil", "travail/infra", "travail/scripts", "travail/app"):
            os.makedirs(f"{r}/{d}")
        with open(f"{r}/reglages.toml", "w", encoding="utf-8") as f:  # ceux que reçoit l'installateur (ATBOARD_CONFIG)
            f.write(f"[outil]\nchemins = '{CHEMINS}'\ninstaller = \"{INSTALLATEUR}\"\n")
        for chemin, texte in ((INSTALLATEUR, FAUX), ("scripts/installer.sh", FAUX), ("outil/reglages.toml", "# départ\n"), ("outil/README.md", "x\n"),
                              ("infra/nginx.conf", "# départ\n"), ("app/x.ts", "x();\n"), ("README.md", "x\n")):  # fmt: skip
            with open(f"{travail}/{chemin}", "w", encoding="utf-8") as f:
                f.write(texte)
        for args in (("init", "-q", "-b", "main"), ("add", "-A"), ("commit", "-q", "-m", "départ (#1)"), ("clone", "-q", "--bare", ".", f"{r}/github"), ("remote", "add", "origin", "../github")):
            cls.dans(travail, *args)
        cls.dans(r, "clone", "-q", "github", "projet")
        cls.dans(f"{r}/projet", "remote", "set-url", "origin", "../github")  # relatif : le modèle se copie
        # Posée une première fois, il y a une heure, par un installateur qui ne tamponne rien : `atboard installer` l'a noté.
        with mock.patch.multiple(reglages, MAIN=f"{r}/projet", STATE=f"{r}/etat", OUTIL_INSTALLE=re.compile(CHEMINS)):
            version.noter_posee()
            note = commun.lire_json(version._note())
            commun.ecrire_json(version._note(), {**note, "t": note["t"] - 3600})

    @staticmethod
    def dans(ou, *args):
        return subprocess.run(["git", *args], cwd=ou, check=True, capture_output=True, text=True, env={**os.environ, **GIT}).stdout.strip()

    def setUp(self):
        self.r = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.r)
        shutil.copytree(self.modele, self.r, symlinks=True, dirs_exist_ok=True)
        self.main, self.installees = f"{self.r}/projet", f"{self.r}/installees"
        for module, nom, valeur in (
            (reglages, "MAIN", self.main), (reglages, "STATE", f"{self.r}/etat"), (reglages, "INSTALLATION", self.installees), (reglages, "CONFIG", f"{self.r}/reglages.toml"),
            (reglages, "OUTIL_INSTALLE", re.compile(CHEMINS)), (reglages, "OUTIL_INSTALLER", INSTALLATEUR),
            (cache, "cached", lambda cle, duree, calcul: calcul()), (commun, "dire", lambda *_: None), (installer, "PAUSE", 0.02), (installer, "ARRIVEE", 3),
            (installer, "commit_de", lambda numero: self.fusions.get(numero)),
        ):  # fmt: skip
            self.remplacer(mock.patch.object(module, nom, valeur))
        self.remplacer(mock.patch.dict(os.environ, {**GIT, "ATBOARD_ESSAI": self.r, "ATBOARD_OUTIL": OUTIL}))
        self.fusions = {}
        self.depart = self.dans(self.main, "rev-parse", "HEAD")

    def remplacer(self, patch):
        patch.start()
        self.addCleanup(patch.stop)

    def fusionner(self, numero, fichiers, retires=()):
        """Une PR fusionnée sur GitHub ; l'arbre principal n'en sait encore rien."""
        travail = f"{self.r}/travail"
        for chemin, texte in fichiers.items():
            os.makedirs(os.path.dirname(f"{travail}/{chemin}"), exist_ok=True)
            with open(f"{travail}/{chemin}", "a", encoding="utf-8") as f:
                f.write(texte)
        for chemin in retires:
            os.unlink(f"{travail}/{chemin}")
        self.dans(travail, "add", "-A")
        self.dans(travail, "commit", "-q", "-m", f"feat(outil): fusion {numero} (#{numero})")
        self.dans(travail, "push", "-q", "origin", "main")
        self.fusions[numero] = self.dans(travail, "rev-parse", "HEAD")

    def lancer(self, numero):
        """Une installation dans un fil ; quoi qu'il arrive, elle est finie avant que les chemins de l'essai soient rendus."""
        fil = threading.Thread(target=installer.installer, args=(numero,))
        fil.start()
        self.addCleanup(fil.join)
        self.addCleanup(self.reparer)
        return fil

    def reparer(self):
        for panne in glob.glob(f"{self.r}/pannes/*"):
            os.unlink(panne)

    def relever(self):
        """Ce que voit la page : elle va chercher main à chaque relevé."""
        self.dans(self.main, "fetch", "-q", "origin")
        return version.constater()

    def appels(self):
        """Les passages de l'installateur du projet : « installe <commit> config=<réglages> dans=<dossier> »."""
        try:
            with open(f"{self.r}/appels", encoding="utf-8") as f:
                return [x.strip() for x in f]
        except OSError:
            return []

    def en_service(self):
        """Ce que l'installateur a posé des réglages du projet."""
        with open(f"{self.r}/en-service/reglages.toml", encoding="utf-8") as f:
            return f.read()

    def note(self):
        return commun.lire_json(version._note())


class Installation(Machine):
    def test_reussite(self):
        self.assertEqual(self.relever()["etat"], "a_jour")
        self.fusionner(14, {"outil/reglages.toml": "# neuf\n", "infra/nginx.conf": "# neuf\n"})
        vu = self.relever()
        self.assertEqual((vu["etat"], vu["commit"], vu["fusions"]), ("attente", self.depart[:8], [{"numero": 14, "titre": "feat(outil): fusion 14"}]))
        self.assertTrue(installer.installer(14))
        vu = self.relever()
        self.assertEqual((vu["etat"], vu["commit"], vu["fusions"]), ("a_jour", self.fusions[14][:8], []))
        self.assertIn("# neuf", self.en_service())
        # Le commit fusionné, depuis l'arbre principal, avec les réglages de CETTE installation.
        self.assertEqual(self.appels(), [f"installe {self.fusions[14]} config={reglages.CONFIG} dans={self.main}"])
        self.assertEqual(commun.lire_json(version._etat())["etat"], "ok")

    def rate(self, numero, fichiers, *mots):
        """Une fusion qui ne s'installe pas : la raison se lit, et rien n'est noté comme posé."""
        avant = self.note()
        self.fusionner(numero, fichiers)
        self.assertFalse(installer.installer(numero))
        vu = self.relever()
        self.assertEqual((vu["etat"], vu["commit"]), ("echec", self.depart[:8]))
        for mot in mots:
            self.assertIn(mot, vu["raison"])
        self.assertEqual(self.note(), avant)
        self.assertFalse(os.path.exists(f"{self.r}/en-service"))
        return vu["raison"]

    def test_l_installateur_echoue_sa_raison_se_lit(self):
        raison = self.rate(15, {"outil/REFUSE": "x\n"}, "nginx refuse la configuration", "l'ancienne version est toujours en service")
        self.assertEqual((raison[0], raison[-1]), ("n", "e"))  # la ligne « ✗ … », sans sa marque ni son point ; pas la dernière ligne
        self.assertEqual(len(self.appels()), 1)

    def test_un_echec_sans_un_mot_dit_sa_derniere_ligne(self):
        self.assertEqual(self.rate(16, {"outil/MUET": "x\n"}), "étape 1 : vérification")

    def test_apres_un_echec_la_fusion_suivante_s_installe(self):
        self.rate(17, {"outil/REFUSE": "x\n"})
        self.fusionner(18, {"outil/reglages.toml": "# corrigé\n"}, retires=["outil/REFUSE"])
        self.assertEqual(self.relever()["etat"], "attente")  # l'échec d'avant ne parle pas de cette version
        self.assertTrue(installer.installer(18))
        self.assertEqual(self.relever()["etat"], "a_jour")
        self.assertIn("# corrigé", self.en_service())

    def attendre(self, quoi):
        fin = time.monotonic() + 20
        while not quoi():
            self.assertLess(time.monotonic(), fin)
            time.sleep(0.01)

    def test_deux_fusions_rapprochees(self):
        """La seconde arrive pendant que la première s'installe : elle attend son tour, et rien ne se croise."""
        open(f"{self.r}/pannes/attendre", "w").close()
        self.fusionner(20, {"outil/reglages.toml": "# vingt\n"})
        fils = [self.lancer(20)]
        self.attendre(self.appels)  # l'installateur est lancé
        self.assertEqual(version.constater()["etat"], "en_cours")
        self.fusionner(21, {"outil/reglages.toml": "# vingt et un\n"})
        self.assertEqual(synchro.cmd_sync_main([]), 0)  # le minuteur passe : l'arbre qu'on installe ne bouge pas
        self.assertNotEqual(self.dans(self.main, "rev-parse", "HEAD"), self.fusions[21])
        fils.append(self.lancer(21))
        self.assertEqual(len(self.appels()), 1)
        self.assertEqual(self.relever()["etat"], "en_cours")
        self.reparer()
        for fil in fils:
            fil.join(60)
            self.assertFalse(fil.is_alive())
        self.assertEqual(self.relever()["etat"], "a_jour")
        self.assertEqual([x.split()[1] for x in self.appels()], [self.fusions[20], self.fusions[21]])  # deux versions, l'une après l'autre
        self.assertIn("# vingt et un", self.en_service())

    def test_la_seconde_trouve_la_sienne_deja_installee(self):
        self.fusionner(20, {"outil/reglages.toml": "# vingt\n"})
        self.fusionner(21, {"outil/reglages.toml": "# vingt et un\n"})
        self.assertTrue(installer.installer(20) and installer.installer(21))
        self.assertEqual([x.split()[1] for x in self.appels()], [self.fusions[21]])
        self.assertEqual(self.relever()["etat"], "a_jour")

    def test_rien_ne_part_d_une_poussee_sur_main(self):
        """Une fusion faite dans l'app GitHub, ou une poussée : l'arbre suit, l'installation attend le geste."""
        self.fusionner(22, {"outil/reglages.toml": "# vingt-deux\n"})
        with mock.patch.object(lancer, "in_unit", side_effect=AssertionError):
            self.assertEqual(synchro.cmd_sync_main([]), 0)
        self.assertEqual(self.dans(self.main, "rev-parse", "HEAD"), self.fusions[22])
        vu = self.relever()
        self.assertEqual((vu["etat"], [x["numero"] for x in vu["fusions"]]), ("attente", [22]))
        self.assertEqual(self.appels(), [])

    def test_ce_qui_n_est_pas_suivi_ne_demande_rien(self):
        self.fusionner(23, {"app/x.ts": "y();\n", "README.md": "y\n", "outil/README.md": "y\n", "infra/autre.conf": "y\n", "scripts/installer.sh": "# y\n", "tests/test_x.py": "y\n"})
        self.assertEqual(self.relever()["etat"], "a_jour")
        self.assertTrue(installer.installer(23))  # demandée quand même : rien à poser, l'installateur ne part pas
        self.assertEqual(self.appels(), [])

    def test_la_fusion_se_fait_attendre_ou_l_arbre_est_modifie(self):
        self.fusionner(24, {"outil/reglages.toml": "# vingt-quatre\n"})
        self.fusions[24] = "f" * 40  # GitHub l'annonce, main ne l'a pas encore
        with mock.patch.object(installer, "ARRIVEE", 0.1):
            self.assertFalse(installer.installer(24))
        self.assertIn("#24 n'est pas arrivée", self.relever()["raison"])
        with open(f"{self.main}/infra/nginx.conf", "a", encoding="utf-8") as f:
            f.write("# en cours\n")
        self.assertFalse(installer.installer())
        self.assertIn("infra/nginx.conf est modifié", self.relever()["raison"])
        self.assertEqual(self.appels(), [])  # l'installateur n'est jamais parti

    def test_interrompue_ou_jamais_partie(self):
        self.fusionner(25, {"outil/reglages.toml": "# vingt-cinq\n"})
        version.noter("en_cours", pr=25)  # la machine a redémarré : personne ne tient plus le verrou
        self.assertEqual((self.relever()["etat"], self.relever()["raison"]), ("echec", "l'installation s'est interrompue"))
        with mock.patch.object(lancer, "in_unit", return_value="systemd occupé"):
            self.assertEqual(installation.demander(25), "systemd occupé")
        self.assertIn("systemd occupé", self.relever()["raison"])
        with mock.patch.object(lancer, "in_unit", return_value=None) as unite:
            self.assertIsNone(installation.demander(25))
        (nom, *args), options = unite.call_args
        self.assertTrue(nom.startswith(f"{reglages.PREFIXE}-installation-"))
        self.assertEqual((args, options), (["installer", "--pr=25"], {"tranche": "system.slice"}))  # dans son unité, pas avec les agents
        self.assertEqual(self.relever()["etat"], "en_cours")

    def test_un_agent_ne_l_installe_pas(self):
        dit = []
        with mock.patch.object(installer, "installer", side_effect=AssertionError), mock.patch.object(commun, "dire", dit.append), self.assertRaises(SystemExit):
            installer.cmd_installer([])
        self.assertIn("au geste du propriétaire", dit[0])
        unite = f"0::/system.slice/{reglages.PREFIXE}-installation-17.service\n"
        with mock.patch.object(commun, "lire", return_value=unite), mock.patch.object(installer, "installer", return_value=True) as fait:
            self.assertEqual(installer.cmd_installer(["--pr", "17"]), 0)
        fait.assert_called_once_with(17)
        with mock.patch.object(commun, "lire", return_value=unite.replace("installation", "clore")), mock.patch.object(installer, "installer", side_effect=AssertionError), \
                self.assertRaises(SystemExit):  # fmt: skip
            installer.cmd_installer(["--pr", "17"])  # l'unité d'autre chose n'est pas la sienne

    def test_sans_reponse_de_git_l_etat_est_inconnu(self):
        with mock.patch.object(depot, "essayer", return_value=None):
            self.assertEqual(version.constater()["etat"], "inconnu")
        with mock.patch.object(version, "occupe", side_effect=OSError):
            self.assertEqual(version.constater()["etat"], "inconnu")


class Installateur(Machine):
    """Ce qui s'exécute est un fichier que main contient, intact : jamais autre chose, même hors des chemins suivis."""

    def refuse(self, mot, **reglage):
        for nom, valeur in reglage.items():
            self.remplacer(mock.patch.object(reglages, nom, valeur))
        self.assertFalse(installer.installer())
        vu = self.relever()
        self.assertEqual((vu["etat"], mot in vu["raison"], self.appels()), ("echec", True, []), vu["raison"])
        self.assertFalse(os.path.exists(f"{self.r}/en-service"))

    def test_non_regle_absent_ou_hors_du_depot(self):
        self.fusionner(30, {"outil/reglages.toml": "# trente\n"})
        self.refuse("aucun installateur n'est réglé", OUTIL_INSTALLER="")
        self.refuse("outil/absent.sh n'est pas dans main", OUTIL_INSTALLER="outil/absent.sh")
        self.refuse("outil n'est pas dans main", OUTIL_INSTALLER="outil")  # un dossier
        for ailleurs in ("/bin/true", "../travail/outil/install.sh", "outil/../outil/install.sh", "--version"):
            self.refuse("doit être un fichier du dépôt du projet", OUTIL_INSTALLER=ailleurs)

    def test_un_lien_n_est_pas_un_fichier_du_depot(self):
        os.symlink("/bin/true", f"{self.r}/travail/outil/lien.sh")
        self.fusionner(31, {"outil/reglages.toml": "# trente et un\n"})
        self.refuse("doit être un fichier du dépôt du projet", OUTIL_INSTALLER="outil/lien.sh")

    def test_retouche_ou_pose_la_sans_etre_commite(self):
        self.fusionner(32, {"outil/reglages.toml": "# trente-deux\n"})
        self.remplacer(mock.patch.object(reglages, "OUTIL_INSTALLER", "scripts/installer.sh"))  # hors des chemins suivis : vérifié quand même
        with open(f"{self.main}/scripts/installer.sh", "a", encoding="utf-8") as f:
            f.write("echo retouché\n")
        self.refuse("scripts/installer.sh est modifié")
        self.dans(self.main, "checkout", "-q", "scripts/installer.sh")
        shutil.copy(f"{self.main}/scripts/installer.sh", f"{self.main}/scripts/neuf.sh")
        self.refuse("scripts/neuf.sh n'est pas dans main", OUTIL_INSTALLER="scripts/neuf.sh")
        self.remplacer(mock.patch.object(reglages, "OUTIL_INSTALLER", "scripts/installer.sh"))
        self.assertTrue(installer.installer())  # intact : il part
        self.assertEqual((self.relever()["etat"], len(self.appels())), ("a_jour", 1))


class Tampons(Machine):
    """Ce qui est posé se sait par un tampon : celui de la version que l'installateur pose, ou celui que note `atboard installer`."""

    def poser(self, **tampon):
        """Une version de l'outil posée à la main, avec ce tampon."""
        dossier = f"{self.installees}/v1"
        os.makedirs(dossier, exist_ok=True)
        if not os.path.islink(f"{self.installees}/courant"):
            os.symlink(dossier, f"{self.installees}/courant")
        commun.ecrire_json(f"{dossier}/{version.TAMPON}", tampon)
        return dossier

    def test_l_installateur_qui_ne_tamponne_rien_est_note(self):
        self.fusionner(40, {"outil/reglages.toml": "# quarante\n"})
        self.assertTrue(installer.installer(40))
        self.assertEqual((self.note()["commit"], self.note()["modifie"], os.listdir(self.installees)), (self.fusions[40], False, []))
        self.assertEqual(self.note()["empreinte"], version.empreinte(self.fusions[40]))

    def test_l_installateur_qui_pose_et_tamponne_sa_version(self):
        avant = self.note()
        self.fusionner(41, {"outil/TAMPONNE": "x\n"})
        self.assertTrue(installer.installer(41))
        self.assertEqual(self.note(), avant)  # rien à noter : la version posée dit d'où elle vient
        self.assertEqual((version.posee()["commit"], self.relever()["etat"], self.relever()["commit"]), (self.fusions[41], "a_jour", self.fusions[41][:8]))
        os.unlink(f"{self.installees}/courant")  # revenue à la version d'avant : son tampon s'en va avec elle
        self.assertEqual((version.posee()["commit"], self.relever()["etat"]), (self.depart, "attente"))

    def test_le_plus_recent_des_deux_et_la_note_a_egalite(self):
        note = self.note()
        for ecart, attendu in ((-1, note["commit"]), (0, note["commit"]), (1, "c" * 40)):
            self.poser(commit="c" * 40, empreinte="une autre", modifie=False, t=note["t"] + ecart)
            self.assertEqual(version.posee()["commit"], attendu, ecart)
        self.assertEqual(self.relever()["etat"], "attente")
        self.assertEqual(version.posee(f"{self.installees}/absente"), note)

    def test_une_version_posee_d_un_depot_modifie_n_est_jamais_a_jour(self):
        dossier = self.poser()
        version.tamponner(self.main, dossier)
        self.assertEqual((version.posee()["modifie"], self.relever()["etat"]), (False, "a_jour"))
        with open(f"{self.main}/infra/nginx.conf", "a", encoding="utf-8") as f:
            f.write("# en cours\n")
        version.tamponner(None, dossier)  # sans source : l'arbre principal des réglages
        self.assertEqual((version.posee()["modifie"], version.posee()["commit"], self.relever()["etat"]), (True, self.depart, "attente"))
        os.unlink(f"{dossier}/{version.TAMPON}")
        os.unlink(version._note())  # posée avant tout tampon, ou à la main
        self.assertEqual((version.posee(), self.relever()["etat"], self.relever()["fusions"]), ({}, "attente", []))

    def test_l_empreinte_ne_lit_que_les_chemins_suivis(self):
        avant = version.empreinte("HEAD")
        self.fusionner(42, {"app/x.ts": "y();\n", "outil/README.md": "y\n"})
        self.dans(self.main, "fetch", "-q", "origin")
        self.assertEqual(version.empreinte("origin/main"), avant)
        self.fusionner(43, {"infra/nginx.conf": "# y\n"})
        self.dans(self.main, "fetch", "-q", "origin")
        self.assertNotEqual(version.empreinte("origin/main"), avant)
        self.assertEqual([x["numero"] for x in version.en_attente(self.depart, "origin/main")], [43])
        self.assertIsNone(version.empreinte("f" * 40))  # git ne connaît pas ce commit


class SansSuivi(Machine):
    """`[outil] chemins` vide : le dépôt du projet ne décrit pas l'installation de l'outil. Rien n'est suivi, rien ne s'installe d'ici."""

    def setUp(self):
        super().setUp()
        self.remplacer(mock.patch.object(reglages, "OUTIL_INSTALLE", None))

    def test_la_page_n_en_dit_rien_et_git_n_est_pas_interroge(self):
        self.fusionner(50, {"outil/reglages.toml": "# cinquante\n"})
        with mock.patch.object(depot, "essayer", side_effect=AssertionError), mock.patch.object(depot, "has_commit", side_effect=AssertionError):
            self.assertEqual(version.constater(), {"etat": "non_suivie", "commit": None, "date": None, "fusions": [], "raison": None})
            self.assertEqual((version.suivie(), version.empreinte("HEAD"), version.modifies(), version.en_attente(self.depart, "origin/main")), (False, None, [], []))
        self.assertFalse(regles.installe(["outil/reglages.toml", INSTALLATEUR]))
        version.constater()["fusions"].append("x")  # chaque relevé a sa réponse : rien ne s'y accumule
        self.assertEqual(version.constater()["fusions"], [])

    def test_atboard_installer_le_dit_et_ne_fait_rien(self):
        for unite in ("0::/user.slice/session-1.scope\n", f"0::/system.slice/{reglages.PREFIXE}-installation-17.service\n"):
            with mock.patch.object(commun, "lire", return_value=unite), mock.patch.object(installer, "installer", side_effect=AssertionError), \
                    contextlib.redirect_stdout(io.StringIO()) as dit:  # fmt: skip
                self.assertEqual(installer.cmd_installer(["--pr", "17"]), 0)
            self.assertIn("Rien n'est suivi", dit.getvalue())
        with mock.patch.object(lancer, "in_unit", side_effect=AssertionError):
            self.assertTrue(installation.demander(17))  # le geste de la page, s'il arrivait quand même : refusé, avec sa raison
        self.assertEqual((self.appels(), os.path.exists(version._etat())), ([], False))


class DepuisLaPage(unittest.TestCase):
    """Fusionner une PR qui change l'installation : elle part si le bouton le disait, et son échec ne défait pas la fusion."""

    def fusionner(self, fichiers, *installer_, panne=None, suivi=CHEMINS):
        vue = mock.Mock(returncode=0, stdout=json.dumps({**pr("eleve"), "headRefName": "tache/t"}), stderr="")
        demande = mock.Mock(return_value=panne) if not isinstance(panne, Exception) else mock.Mock(side_effect=panne)
        with mock.patch.object(subprocess, "run", return_value=vue), mock.patch.object(subprocess, "Popen"), mock.patch.object(regles, "merge_refusal", return_value=None), \
                mock.patch.object(github, "pr_files", return_value=fichiers), mock.patch.object(github, "fetch_pr_head", return_value=TETE), mock.patch.object(rendu, "examiner", return_value=None), \
                mock.patch.object(echanges, "close_conversation", return_value=None), mock.patch.object(installation, "demander", demande), mock.patch.object(commun, "dire"), \
                mock.patch.object(reglages, "OUTIL_INSTALLE", re.compile(suivi) if suivi else None):  # fmt: skip
            suite, err = fusion.merge_pr(7, TETE, True, True, *installer_)
        self.assertIsNone(err)
        return suite["installation"], demande.call_count

    def test_seulement_si_le_bouton_le_disait(self):
        outil = ["outil/reglages.toml"]
        self.assertEqual(self.fusionner(outil, True), ("lancee", 1))
        for muet in ((), (False,), (None,), ("oui",)):
            self.assertEqual(self.fusionner(outil, *muet), ("attente", 0))
        self.assertEqual(self.fusionner(["outil/README.md", "infra/autre.conf", "app/src/x.ts"], True), (None, 0))
        self.assertEqual(self.fusionner(outil, True, panne="refusé"), ("ratee", 1))
        self.assertEqual(self.fusionner(outil, True, panne=OSError("x")), ("ratee", 1))

    def test_jamais_pour_un_projet_qui_ne_suit_pas_l_installation(self):
        self.assertEqual(self.fusionner(["outil/reglages.toml", INSTALLATEUR], True, suivi=None), (None, 0))


if __name__ == "__main__":
    unittest.main()
