"""La page s'ouvre même quand un de ses fichiers est refusé : la file des deux services les prend tous d'un coup, et la page
redemande ce qui lui manque (page_secours.cjs, avec Node seul).

    python3 -m unittest tests.test_page_secours
"""

import json
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import unittest
from unittest import mock

from atboard.machine import service as machine
from atboard.socle import commun, modules, reglages, serveur
from atboard.versions import acces, automatique, lab, page
from atboard.versions import service as versions
from tests import NODE, OUTIL, lire
from tests.test_reglages import CAS, Conf, lieux, rendre, rendu


class AvecServices(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.chemin = f"{tmp.name}/page.sock"
        for patch in (mock.patch.object(shutil, "chown"), mock.patch.object(commun, "dire"), mock.patch.object(versions, "SOCKET", self.chemin), mock.patch.object(reglages, "SOCKET_MACHINE", self.chemin),
                      mock.patch.object(modules, "charger"), mock.patch.object(lab, "brancher"), mock.patch.object(automatique, "demarrer"), mock.patch.object(acces, "avertissements", lambda: []),
                      mock.patch.object(modules, "_routes", []), mock.patch.dict(modules._branches, {point: [] for point in modules.POINTS}),  # `main` y branche les siennes
                      mock.patch.object(machine, "reponse", lambda: b"{}")):  # fmt: skip
            patch.start()
            self.addCleanup(patch.stop)

    def lance(self, service):
        """Le serveur que lance vraiment `main` ; il ne prend encore aucune connexion."""
        with mock.patch.object(serveur.ServeurUnix, "serve_forever", autospec=True) as sert, mock.patch.object(machine.threading, "Thread"):
            service.main()
        lance = sert.call_args.args[0]
        self.addCleanup(lance.server_close)
        return lance

    def servir(self, lance):
        threading.Thread(target=lance.serve_forever, daemon=True).start()
        self.addCleanup(lance.shutdown)


class File(AvecServices):
    def test_toute_la_page_d_un_coup_et_bien_plus_sans_un_refus(self):
        combien = 4 * len(page.contenu()[1])
        if int(lire("/proc/sys/net/core/somaxconn")) < combien:
            self.skipTest("le noyau de cette machine plafonne la file plus bas")
        for service, adresse in ((versions, f"{page.ROUTE}{page.contenu()[0]}/js/main.js"), (machine, machine.CHEMIN)):
            with self.subTest(service.__name__):
                lance, liens = self.lance(service), []
                for _ in range(combien):  # personne ne les prend encore : la file seule les tient
                    lien = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                    self.addCleanup(lien.close)
                    lien.setblocking(False)
                    lien.connect(self.chemin)  # BlockingIOError (EAGAIN) si elle déborde : le 502 de nginx
                    lien.settimeout(30)
                    liens.append(lien)
                self.servir(lance)
                for lien in liens:
                    lien.sendall(f"GET {adresse} HTTP/1.0\r\n\r\n".encode())
                self.assertEqual({lien.recv(12) for lien in liens}, {b"HTTP/1.0 200"})


class Erreurs(AvecServices):
    def test_aucune_ne_se_garde(self):
        """Ni un fichier inconnu, ni une adresse mal faite : seul un fichier de cette version-ci se garde."""
        self.servir(self.lance(versions))
        empreinte = page.contenu()[0]
        for chemin, code, garde in ((f"{empreinte}/js/main.js", 200, page.GARDE), (f"{'0' * 12}/js/main.js", 200, "no-store"), (f"{empreinte}/js/absent.js", 404, "no-store"), ("x/js/main.js", 404, "no-store"),
                                    (f"~absent/{empreinte}/js/main.js", None, "no-store")):  # fmt: skip
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as lien:
                lien.connect(self.chemin)
                lien.sendall(f"GET {page.ROUTE}{chemin} HTTP/1.0\r\n\r\n".encode())
                entetes = lien.makefile("rb").read().split(b"\r\n\r\n")[0].decode()
            if code:
                self.assertIn(f" {code} ", entetes.splitlines()[0], chemin)
            self.assertEqual(re.findall(r"(?m)^Cache-Control: (.*?)\r?$", entetes), [garde], chemin)

    def test_l_ecran_de_secours_de_nginx_ne_se_garde_pas_a_la_place_d_un_module(self):
        """Il prend la place de tout ce que le service n'a pas rendu, un module compris ; un seul en-tête posé là efface ceux du serveur."""
        poses = lambda directives: {tuple(args) for nom, args, _ in directives if nom == "add_header"}  # noqa: E731
        for rendue in (rendre.nginx(), *(rendu(cas)["nginx"] for cas in CAS)):
            (servie,) = [s for s in Conf(rendue).serveurs if "@page_indisponible" in lieux(s)]
            self.assertEqual(poses(lieux(servie)["@page_indisponible"]), poses(servie) | {("Cache-Control", "no-store", "always")})


@unittest.skipUnless(NODE, "node absent")
class Secours(AvecServices):
    def ouvrir(self, **refus):
        """La vraie page, servie par le vrai service, dont ces fichiers sont refusés les premières fois."""
        self.servir(self.lance(versions))
        dit = json.dumps({nom.replace("_", "."): n for nom, n in refus.items()})
        fait = subprocess.run([NODE, "--no-warnings", "--experimental-vm-modules", f"{OUTIL}/tests/page_secours.cjs", self.chemin, dit], capture_output=True, text=True, timeout=60)
        self.assertEqual(fait.returncode, 0, fait.stderr[-1500:])
        vu = json.loads(fait.stdout)
        self.assertEqual((vu["doubles"], vu["recharges"]), ([], 0))  # aucun module deux fois en marche, et la page ne se recharge jamais seule
        for adresses in vu["essais"].values():
            self.assertEqual(len({*adresses}), len(adresses))  # jamais deux fois l'adresse que le navigateur a en échec
        return vu

    def test_rien_n_est_refuse(self):
        vu = self.ouvrir(version_js=0)
        self.assertEqual((vu["contenu"], vu["etat"], vu["perimee"], len(vu["essais"]["version.js"])), (True, "", False, 1))

    def test_un_module_refuse_a_l_ouverture_puis_la_page_demarre(self):
        for refus, essais in (({"version_js": 1}, 2), ({"main_js": 1}, 2), ({"version_js": 3}, 4)):
            with self.subTest(refus):
                vu = self.ouvrir(**refus)
                self.assertEqual((vu["contenu"], vu["etat"]), (True, ""))
                self.assertGreater(vu["evalues"], 40)
                self.assertEqual([len(x) for x in vu["essais"].values()], [essais])
                self.assertFalse(vu["perimee"])  # l'adresse du nouvel essai n'est pas une version : rien à recharger

    def test_un_style_refuse_revient_a_sa_place(self):
        normales = self.ouvrir(base_css=0)["feuilles"]
        vu = self.ouvrir(cartes_css=1)
        self.assertTrue(vu["contenu"])
        self.assertEqual(len(vu["essais"]["cartes.css"]), 2)
        self.assertEqual([f for i, f in enumerate(vu["feuilles"]) if f not in vu["feuilles"][:i]], normales)
        self.assertEqual(vu["feuilles"][1:3], ["cartes.css", "cartes.css"])  # celle qui a échoué, puis la bonne

    def test_l_echec_qui_dure_le_dit_et_ne_boucle_pas(self):
        for refus in ({"version_js": 999}, {"main_js": 999}):
            with self.subTest(refus):
                vu = self.ouvrir(**refus)
                self.assertEqual((vu["contenu"], vu["evalues"]), (False, 0))
                self.assertTrue(vu["etat"].startswith("La page ne s'est pas chargée") and vu["etat"].endswith("Réessayer"), vu["etat"])
                self.assertEqual([len(x) for x in vu["essais"].values()], [4])  # la première fois, puis trois essais
                self.assertEqual(vu["touche"], 1)  # le bouton, lui, recharge

    def test_un_style_qui_manque_toujours_n_efface_pas_la_page(self):
        vu = self.ouvrir(cartes_css=999)
        self.assertEqual((vu["contenu"], vu["etat"], len(vu["essais"]["cartes.css"])), (True, "", 4))


if __name__ == "__main__":
    unittest.main()
