"""Le module d'exemple du Lab (exemples/module_lab) : chargé par le mécanisme des modules, contre un vrai atelier lancé ici.

    python3 -m unittest tests.test_lab_module
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

from tests import OUTIL
from tests.test_exemple import propre

# Chaque demande coûte 2 ms de processeur, quelle que soit la machine : /proc compte par pas de 10 ms, et sur une machine rapide une demi-seconde
# de demandes qui ne font rien n'en remplit pas un seul.
ATELIER = """
import http.server, time
faites = [0]
class Atelier(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        faites[0] += self.path == "/"
        fin = time.process_time() + 0.002 * (self.path == "/")
        while time.process_time() < fin: pass
        corps = str(faites[0]).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)
    def log_message(self, *a): pass
serveur = http.server.HTTPServer(("127.0.0.1", 0), Atelier)
print(serveur.server_port, flush=True)
serveur.serve_forever()
"""
# Des passages plus courts que ceux de la commande : c'est le module qu'on essaie ici, pas la durée.
MESURER = ("import json; from atboard.lab import cibles, comparer, programme; "
           "r = programme.mesurer(*cibles.choisir('atelier', 'rafale'), {'chauffe': 0, 'duree': 0.5, 'passages': 2}); "
           "print(json.dumps([r, comparer.synthese(r)]))")  # fmt: skip
PROFILER = ("import json; from atboard.lab import cibles, classer, profiler, programme; "
            "p = programme.mesurer(*cibles.choisir('atelier', 'rafale'), {'chauffe': 0, 'duree': 0.5, 'passages': 2}, faire=profiler.faire); "
            "print(json.dumps([p['absents'], {x['id']: classer.postes(p, x) for x in p['pistes']}]))")  # fmt: skip


class ModuleLab(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with open(f"{tmp.name}/atelier.py", "w", encoding="utf-8") as f:
            f.write(ATELIER)
        os.symlink(sys.executable, f"{tmp.name}/python3")  # le motif cherche « python3 », quel que soit celui des tests
        self.atelier = subprocess.Popen([f"{tmp.name}/python3", f"{tmp.name}/atelier.py"], stdout=subprocess.PIPE, text=True)
        self.addCleanup(self.atelier.stdout.close)
        self.addCleanup(self.atelier.wait)
        self.addCleanup(self.atelier.kill)
        port = int(self.atelier.stdout.readline())
        with open(f"{tmp.name}/essai.toml", "w", encoding="utf-8") as f:
            f.write(f'[projet]\nnom = "Mon projet"\ndepot = "{tmp.name}"\n[chemins]\netat = "{tmp.name}/etat"\n[apercu]\nmain = "http://127.0.0.1:5173"\n'
                    f'[modules]\nchemins = ["{OUTIL}/exemples"]\nnoms = ["module_lab"]\n[lab]\nactif = true\n')  # fmt: skip
        self.env = propre(ATBOARD_CONFIG=f"{tmp.name}/essai.toml", MON_ATELIER=f"http://127.0.0.1:{port}")

    def lancer(self, *argv):
        fait = subprocess.run([sys.executable, *argv], cwd=OUTIL, env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(fait.returncode, 0, fait.stderr)
        return json.loads(fait.stdout)

    def test_la_commande_les_annonce(self):
        dites = {c["nom"]: c for c in self.lancer(f"{OUTIL}/bin/atboard", "lab", "cibles", "--json")["cibles"]}
        self.assertEqual(dites["atelier"]["scenarios"], ["repos", "usage", "rafale"])
        self.assertIn("defilement", dites["app"]["scenarios"])

    def test_la_rafale_se_joue_et_se_compte(self):
        releve, synthese = self.lancer("-c", MESURER)
        self.assertGreater(releve["mesures"]["app_demandes"]["valeur"], 2)
        self.assertEqual(releve["mesures"]["app_demandes"]["titre"], "Demandes servies")
        self.assertGreater(releve["mesures"]["processeur"]["valeur"], 0)
        self.assertEqual(releve["mesures"]["processus"]["valeur"], 1)
        self.assertEqual([x["mesure"] for x in synthese["va"]], ["memoire"])  # le budget du module

    def test_ou_part_son_temps_sans_rien_installer(self):
        """Avec ou sans `perf` sur la machine qui teste : le processeur et la mémoire par programme sont toujours là."""
        absents, pistes = self.lancer("-c", PROFILER)
        self.assertEqual(pistes["programmes"][0]["nom"], "python3")
        self.assertGreater(pistes["programmes"][0]["propre"], 0)
        self.assertGreater(pistes["memoire"][0]["propre"], 1 << 20)
        self.assertTrue(len(pistes) > 2 or any("perf" in x["raison"] for x in absents), absents)


if __name__ == "__main__":
    unittest.main()
