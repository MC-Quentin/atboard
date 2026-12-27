"""La CI du dépôt : ce qu'elle lance, avec quels droits ; et l'installation réelle, qui ne part que là."""

import contextlib
import io
import os
import re
import subprocess
import sys
import unittest
from unittest import mock

from tests import OUTIL, installation_reelle, lire


class Travaux(unittest.TestCase):
    def test_la_ci_du_depot(self):
        ci = lire(".github/workflows/tests.yml")
        self.assertIn("\npermissions:\n  contents: read\n", ci)
        self.assertEqual(re.findall(r"(?m)^ *permissions:\n((?:  .*\n)+)", ci), ["  contents: read\n"])  # lire le dépôt, rien d'autre
        self.assertIn("- run: python -m unittest discover -s tests -t .\n", ci)
        # Une fois par version d'une PR prête, une fois sur main : ni les branches, ni les étiquettes, ni les brouillons n'en relancent.
        self.assertRegex(ci, r"(?m)^on:\n  push:\n    branches: \[main\]\n  pull_request:\n    types: \[opened, synchronize, reopened, ready_for_review\]\n\n")
        travaux = re.findall(r"(?m)^  ([a-z]+):\n    name: (.+)\n    if: (.+)\n    runs-on: (.+)\n    timeout-minutes: \d+\n", ci)
        prete = "github.event_name == 'push' || !github.event.pull_request.draft"
        self.assertEqual(travaux, [("tests", "Python ${{ matrix.python }}", prete, "ubuntu-latest"), ("installation", "Installation", prete, "ubuntu-latest")])
        self.assertEqual((re.findall(r"python: \[(.*)\]", ci), re.findall(r"node-version: (\S+)", ci), ci.count("runs-on:")), (['"3.11", "3.13"'], ["22"], 2))
        self.assertEqual(sorted(re.findall(r"uses: (\S+)", ci)), ["actions/checkout@v4"] * 2 + ["actions/setup-node@v4", "actions/setup-python@v5"])  # une version majeure, jamais une branche
        self.assertEqual(ci.count("persist-credentials: false"), 2)  # le jeton de la CI ne reste pas dans le clone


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
