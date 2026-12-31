"""La CI du dépôt : ce qu'elle lance, avec quels droits ; et l'installation réelle, qui ne part que là."""

import contextlib
import glob
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from tests import OUTIL, installation_reelle, lire, parts, preuve


class Travaux(unittest.TestCase):
    PRETE = "(github.event_name == 'push' || !github.event.pull_request.draft)"

    def setUp(self):
        self.ci = lire(".github/workflows/tests.yml")
        self.travaux = dict(re.findall(r"(?m)^  ([a-z]+):\n((?:    .*\n|\n)+)", self.ci.partition("\njobs:\n")[2]))

    def test_la_ci_du_depot(self):
        ci = self.ci
        self.assertIn("\npermissions:\n  contents: read\n", ci)
        # Lire le dépôt, rien d'autre ; et, pour le seul travail qui cherche une preuve, les passages.
        self.assertEqual(re.findall(r"(?m)^( *)permissions:\n((?:\1  .*\n)+)", ci), [("", "  contents: read\n"), ("    ", "      contents: read\n      actions: read\n")])
        self.assertIn("actions: read", self.travaux["preuve"])
        # Une fois par version d'une PR prête, une fois sur main : ni les branches, ni les étiquettes, ni les brouillons n'en relancent.
        self.assertRegex(ci, r"(?m)^on:\n  push:\n    branches: \[main\]\n  pull_request:\n    types: \[opened, synchronize, reopened, ready_for_review\]\n\n")
        self.assertEqual({nom: re.search(r"^    name: (.+)\n", t)[1] for nom, t in self.travaux.items()}, {"preuve": "Preuve", "parts": "Tests ${{ matrix.part }}", "python": "Python 3.11", "installation": "Installation"})
        joue = f"needs.preuve.outputs.deja != 'oui' && !cancelled() && {self.PRETE}"
        self.assertEqual({nom: re.search(r"(?m)^    if: (.+)$", t)[1] for nom, t in self.travaux.items()}, {"preuve": "github.event_name == 'push'", "parts": joue, "python": f"always() && {self.PRETE}", "installation": joue})
        self.assertEqual((re.findall(r'python-version: "(.+)"', ci), re.findall(r"node-version: (\S+)", ci), ci.count("runs-on: ubuntu-latest\n"), len(re.findall(r"(?m)^    timeout-minutes: \d+$", ci))), (["3.11"], ["22"], 4, 4))
        self.assertEqual(set(re.findall(r"uses: (\S+)", ci)), {"actions/checkout@v4", "actions/setup-node@v4", "actions/setup-python@v5", "actions/upload-artifact@v4"})  # une version majeure, jamais une branche
        self.assertEqual(ci.count("persist-credentials: false"), ci.count("actions/checkout@"))  # le jeton de la CI ne reste pas dans le clone

    def test_chaque_fichier_de_tests_est_joue_une_fois_et_une_seule(self):
        dans_la_ci = re.search(r"part: \[(.+)\]", self.travaux["parts"])[1]
        self.assertEqual(dans_la_ci, ", ".join(str(n + 1) for n in range(parts.PARTS)))
        self.assertIn("- run: python -m tests.parts ${{ matrix.part }}\n", self.travaux["parts"])
        ecrits = sorted(os.path.relpath(f, OUTIL)[:-3].replace(os.sep, ".") for f in glob.glob(f"{OUTIL}/tests/**/test*.py", recursive=True))
        self.assertEqual(sorted(m for part in parts.parts() for m in part), ecrits)
        self.assertEqual({f"tests.test_{nom}" for nom in parts.DUREES} - set(ecrits), set())  # un fichier renommé emporte sa durée
        durees = [sum(map(parts.duree, part)) for part in parts.parts()]
        self.assertLess(max(durees), 1.1 * min(durees))

    def test_une_part_inconnue_ne_passe_pas_pour_verte(self):
        for args in ([], ["0"], [str(parts.PARTS + 1)], ["1", "2"]):
            fait = subprocess.run([sys.executable, "-B", "-m", "tests.parts", *args], cwd=OUTIL, capture_output=True, text=True, timeout=60)
            self.assertEqual((fait.returncode, "usage" in fait.stderr), (1, True), args)

    def test_le_verdict_ne_passe_que_si_tout_a_ete_joue_ou_deja_verifie(self):
        verdict = re.search(r"(?m)^        run: (test .+)$", self.travaux["python"])[1]
        for evenement, deja, resultat, vert in (("pull_request", "", "success", True), ("push", "non", "success", True), ("push", "", "success", True), ("push", "oui", "skipped", True),
                                                ("push", "non", "skipped", False), ("push", "", "skipped", False), ("pull_request", "", "skipped", False), ("pull_request", "oui", "skipped", False),
                                                ("push", "oui", "failure", False), ("push", "oui", "cancelled", False), ("pull_request", "", "failure", False), ("pull_request", "", "cancelled", False), ("push", "oui", "", False)):  # fmt: skip
            fait = subprocess.run(["sh", "-e", "-c", verdict], env={"PATH": os.environ["PATH"], "GITHUB_EVENT_NAME": evenement, "DEJA": deja, "PARTS": resultat}, timeout=60)
            self.assertEqual(fait.returncode == 0, vert, (evenement, deja, resultat))


class Preuve(unittest.TestCase):
    """tests/preuve.py : ce qui évite de rejouer un contenu déjà vérifié, et tout ce qui n'en est pas une preuve."""

    ARBRE = "a" * 40

    def dit(self, artefact=(), vu=(), travaux=("Tests 1", *preuve.COMPLET), rate="", erreur=None):
        """« oui » ou « non », avec ces écarts à une bonne preuve ; `rate` : ce travail-là n'a pas réussi."""
        artefact = {"name": f"arbre-{self.ARBRE}", "expired": False, "workflow_run": {"id": 7, "repository_id": 1, "head_repository_id": 1}, **dict(artefact)}
        vu = {"id": 7, "event": "pull_request", "path": preuve.WORKFLOW, "status": "completed", "conclusion": "success", "repository": {"id": 1}, "head_repository": {"id": 1}, **dict(vu)}

        def run(commande, **_):
            if commande[0] == "git":
                return subprocess.CompletedProcess(commande, 0, self.ARBRE + "\n", "")
            if erreur:
                raise erreur
            route = commande[2].removeprefix("repos/exemple/projet/actions/")
            rendu = {f"artifacts?name=arbre-{self.ARBRE}&per_page=100": {"artifacts": [artefact]}, "runs/7": vu,
                     "runs/7/jobs?per_page=100": {"jobs": [{"name": t, "conclusion": "failure" if t == rate else "success"} for t in travaux]}}[route]  # fmt: skip
            return subprocess.CompletedProcess(commande, 0, json.dumps(rendu), "")

        with tempfile.NamedTemporaryFile("r", encoding="utf-8") as sortie, mock.patch.object(preuve.subprocess, "run", run), \
                mock.patch.dict(os.environ, {"GITHUB_REPOSITORY": "exemple/projet", "GITHUB_OUTPUT": sortie.name}), contextlib.redirect_stdout(io.StringIO()):  # fmt: skip
            preuve.main()
            return sortie.read().strip().removeprefix("deja=")

    def test_le_meme_arbre_verifie_en_entier_ne_se_rejoue_pas(self):
        self.assertEqual(self.dit(), "oui")

    def test_au_moindre_doute_tout_se_joue(self):
        fork = {"workflow_run": {"id": 7, "repository_id": 1, "head_repository_id": 2}}
        for cas in ({"artefact": {"name": "arbre-" + "b" * 40}}, {"artefact": {"expired": True}}, {"artefact": fork}, {"vu": {"head_repository": {"id": 2}}}, {"vu": {"head_repository": None}},
                    {"vu": {"event": "push"}}, {"vu": {"path": ".github/workflows/autre.yml"}}, {"vu": {"status": "in_progress", "conclusion": None}}, {"vu": {"conclusion": "cancelled"}}, {"vu": {"conclusion": "failure"}},
                    {"travaux": ("Python 3.11",)}, {"rate": "Installation"}, {"rate": "Python 3.11"}, {"artefact": {"workflow_run": None}},
                    {"erreur": subprocess.CalledProcessError(1, "gh")}, {"erreur": subprocess.TimeoutExpired("gh", 30)}, {"erreur": FileNotFoundError("gh")}, {"erreur": ValueError("pas du JSON")}):  # fmt: skip
            self.assertEqual(self.dit(**cas), "non", cas)

    def test_la_preuve_se_pose_apres_le_verdict_et_au_nom_que_l_on_cherche(self):
        ci = lire(".github/workflows/tests.yml")
        self.assertLess(ci.index("run: test "), ci.index("actions/upload-artifact@"))
        self.assertIn("name: arbre-${{ steps.arbre.outputs.arbre }}\n", ci)
        for nom in preuve.COMPLET:
            self.assertIn(f"\n    name: {nom}\n", ci)


class InstallationReelle(unittest.TestCase):
    """tests/installation_reelle.py installe l'outil, le met à jour et le retire : lancé ailleurs que sur une machine jetable, il ne fait rien."""

    CI = {"GITHUB_ACTIONS": "true", "ATBOARD_ESSAI_REEL": "oui"}

    def refus(self, env, uid=0, traces=()):
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(os, "geteuid", return_value=uid), mock.patch.object(installation_reelle.glob, "glob", side_effect=lambda motif: [x for x in traces if x == motif]):
            return installation_reelle.refus()

    def test_seulement_sur_la_machine_jetable_de_la_ci(self):
        for env in ({}, {"GITHUB_ACTIONS": "true"}, {"ATBOARD_ESSAI_REEL": "oui"}, {**self.CI, "ATBOARD_ESSAI_REEL": "1"}):
            self.assertIn("--verifier", self.refus(env), env)  # et dit ce qui vérifie une vraie machine
        self.assertIn("root", self.refus(self.CI, uid=1000))
        self.assertIn("/etc/atboard", self.refus(self.CI, traces=("/etc/atboard",)))
        self.assertEqual(self.refus(self.CI), "")

    def test_refuse_il_ne_fait_rien(self):
        with mock.patch.object(installation_reelle, "refus", return_value="non"), mock.patch.object(installation_reelle, "sh") as sh, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(installation_reelle.main(), 2)
        sh.assert_not_called()
        # Lancé à la main, sans rien de la CI : jamais avec ses deux variables, qui le feraient partir pour de bon.
        fait = subprocess.run([sys.executable, "-B", f"{OUTIL}/tests/installation_reelle.py"], env={"PATH": os.environ["PATH"]}, capture_output=True, text=True, timeout=60)
        self.assertEqual((fait.returncode, fait.stdout), (2, ""))
        self.assertIn("machine jetable", fait.stderr)

    def test_un_cas_par_agent(self):
        """Chaque agent que l'outil connaît y est une fois le seul de sa machine, et un agent déclaré avec eux."""
        from atboard.socle import connecteurs

        connus = {nom for nom, c in connecteurs.CONNECTEURS.items() if not c.lignes}
        self.assertEqual({cas.connecteur for cas in installation_reelle.CAS}, connus | {"interne"})
        self.assertEqual(len({cas.programme for cas in installation_reelle.CAS}), len(installation_reelle.CAS))


if __name__ == "__main__":
    unittest.main()
