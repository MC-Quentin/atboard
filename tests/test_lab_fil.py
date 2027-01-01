"""Occupé, libre, inconnu : ce que la sonde dit du fil principal, sur des cas dont la réponse est connue d'avance (tests/lab_fil.cjs).

    python3 -m unittest tests.test_lab_fil
"""

import json
import subprocess
import unittest

from tests import NODE, OUTIL


@unittest.skipUnless(NODE, "node absent")
class CasConnus(unittest.TestCase):
    def test_la_bonne_reponse_a_la_marge_ecrite(self):
        r = subprocess.run([NODE, "--experimental-vm-modules", "--no-warnings", "tests/lab_fil.cjs"], cwd=OUTIL, capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(json.loads(r.stdout)), 9)


if __name__ == "__main__":
    unittest.main()
