"""Un service au jumelage allumé, et le vrai compagnon, tel qu'il est servi, dans un processus à lui. Aucun test ici : les bases de test_jumelage.py et de
test_navigateur.py."""

import json
import os
import subprocess
import sys
import threading
import time
import types
from http.server import ThreadingHTTPServer
from unittest import mock

from atboard.jumelage import capacites, porte, registre
from atboard.socle import ajustes, modules, reglages
from atboard.versions import jumelage, service
from tests.test_page import AvecService
from tests.test_pr import regler

JETON = "j" * 43


class AvecJumelage(AvecService):
    def setUp(self):
        super().setUp()
        regler(self, JUMELAGE=f"{self.tmp.name}/etat/jumelage.json", AJUSTES=f"{self.tmp.name}/ajustes.json", ACCES_ROLE="admis")
        for objet, nom, valeur in ((porte, "ATTENDRE", 0.3), (porte, "PAS", 0.05), (modules, "_charges", True), (modules, "_routes", []), (capacites, "_branchees", {})):
            patch = mock.patch.object(objet, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)
        self.decal = 0
        horloge = mock.patch.object(registre, "time", types.SimpleNamespace(time=lambda: time.time() + self.decal))
        horloge.start()
        self.addCleanup(horloge.stop)
        ajustes.regler({"jumelage.actif": True})
        jumelage.brancher()

    def page(self, geste, **data):
        code, vu = self.ask("POST", f"jumelage/{geste}", body=json.dumps(data), Origin=reglages.ORIGIN)
        self.assertEqual(code, 200, vu)
        return vu

    def etat(self):
        return self.ask("GET", "jumelage/etat")[1]

    def jumelee(self, duree="toujours", jeton=JETON, **dit):
        """Une machine jumelée sans compagnon ; son identifiant."""
        registre.demander(registre.inviter(duree), registre.empreinte(jeton), {"nom": "Portable", **dit})
        ident = next(i for i, m in registre.machines().items() if m["jeton"] == registre.empreinte(jeton))
        registre.confirmer(ident)
        return ident


class AvecCompagnon(AvecJumelage):
    def setUp(self):
        super().setUp()
        self.maison = f"{self.tmp.name}/maison"
        self.compagnon = f"{self.tmp.name}/compagnon.py"
        with open(self.compagnon, "w", encoding="utf-8") as f:
            f.write(porte.assembler())
        self.plus = {}  # ce que l'environnement du compagnon a de plus
        self.ecouter()

    def ecouter(self, port=0):
        self.tcp = ThreadingHTTPServer(("127.0.0.1", port), service.Handler)
        self.tcp.daemon_threads = True
        threading.Thread(target=self.tcp.serve_forever, args=(0.05,), daemon=True).start()
        self.adresse = f"http://127.0.0.1:{self.tcp.server_port}"
        self.addCleanup(self.tcp.server_close)
        self.addCleanup(self.tcp.shutdown)

    def lancer(self, *argv, entree=""):
        enfant = subprocess.Popen([sys.executable, self.compagnon, *argv], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                  env={"PATH": os.environ["PATH"], "HOME": self.tmp.name, "ATBOARD_COMPAGNON": self.maison, "PYTHONIOENCODING": "utf-8", **self.plus})  # fmt: skip
        self.addCleanup(enfant.stdout.close)
        self.addCleanup(enfant.wait)
        self.addCleanup(enfant.kill)
        enfant.stdin.write(entree)
        enfant.stdin.close()
        return enfant

    def jusqu_a(self, enfant, mot):
        """Ce qu'il écrit, jusqu'à la ligne qui contient ce mot."""
        garde = threading.Timer(20, enfant.kill)
        garde.start()
        try:
            lu = ""
            for ligne in enfant.stdout:
                lu += ligne
                if mot in ligne:
                    return lu
            self.fail(f"« {mot} » jamais écrit :\n{lu}")
        finally:
            garde.cancel()

    def finir(self, enfant):
        garde = threading.Timer(20, enfant.kill)
        garde.start()
        try:
            return enfant.stdout.read(), enfant.wait()
        finally:
            garde.cancel()

    def jumeler(self, duree="toujours"):
        """Le parcours entier, jusqu'à « Jumelée » des deux côtés ; le compagnon tourne encore."""
        enfant = self.lancer("jumeler", self.adresse, self.page("inviter", duree=duree)["code"], entree="o\n")
        self.jusqu_a(enfant, "« Confirmer »")
        [m] = [m for m in self.etat()["machines"] if m["etat"] == "attente"]
        self.assertEqual(self.jusqu_a(enfant, " ").strip(), m["nombre"])
        self.page("confirmer", id=m["id"])
        self.jusqu_a(enfant, "Ctrl+C arrête tout")
        return enfant, m["id"]

    def garde(self):
        return os.path.exists(f"{self.maison}/compagnon.json")


del AvecService  # ses tests sont les siens
