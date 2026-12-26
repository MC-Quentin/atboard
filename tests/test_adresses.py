"""Un projet, une adresse : ce qu'une page montre des projets de la machine, le passage d'une installation « montrée chez une autre »
à « sa propre page », et les nginx de deux adresses côte à côte.

Les réglages sont dans un dossier de l'essai. `nginx -t` est lancé pour de bon s'il est là, sur des fichiers jetables et d'autres ports."""

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from atboard.socle import commun, reglages, voisins
from installation import prerequis, rendre
from installation.forme import Conf
from tests import OUTIL, lire, test_installation
from tests.test_reglages import APP, PROJET, RENDRE, lance
from tests.test_voisins import ecrit


class Page(unittest.TestCase):
    """Ce qu'une page sait des projets de la machine : les siens."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.etc = os.path.realpath(tmp.name)
        dossier = mock.patch.object(reglages, "DOSSIER_CONFIG", self.etc)
        dossier.start()
        self.addCleanup(dossier.stop)
        self.installer("un", 'nom = "Mon projet"\ndomaine = "example.org"')
        self.installer("deux", 'nom = "Second"\ndomaine = "example.com"')

    def installer(self, prefixe, projet="", page=""):
        ecrit(f"{self.etc}/{prefixe}.toml", f'prefixe = "{prefixe}"\n[projet]\n{projet}\n[page]\n{page}\n')

    def chez(self, qui):
        return f'chez = "{self.etc}/{qui}.toml"'

    def vus(self, depuis, chez=""):
        """[(nom, adresse)] de ce que montre la page de cette installation."""
        with mock.patch.object(reglages, "CONFIG", f"{self.etc}/{depuis}.toml"), mock.patch.object(reglages, "CHEZ", chez and f"{self.etc}/{chez}.toml"):
            return [(p.nom, p.adresse) for p in voisins.d_ici()]

    def test_un_projet_a_son_adresse_ne_parait_dans_la_page_d_aucun_autre(self):
        self.assertEqual((self.vus("un"), self.vus("deux")), ([("Mon projet", "/")], [("Second", "/")]))
        self.installer("trois", 'nom = "Atelier"\ndomaine = "ignore.example.net"', self.chez("deux"))  # montré chez « Second » : son domaine ne compte pas
        la = [("Second", "/"), ("Atelier", "/__versions/?projet=trois")]
        self.assertEqual((self.vus("un"), self.vus("deux"), self.vus("trois", "deux")), ([("Mon projet", "/")], la, la))

    def test_une_installation_cassee_ne_prive_pas_la_page_des_autres(self):
        self.installer("trois", 'nom = "Atelier"', self.chez("un"))
        attendu = self.vus("un")
        for nom, texte in (("casse", b"[projet\n"), ("latin", 'prefixe = "latin"\n[projet]\nnom = "Été"\n'.encode("latin-1")), ("types", b'projet = 3\npage = "x"\n'), ("vide", b"")):
            with open(f"{self.etc}/{nom}.toml", "wb") as f:
                f.write(texte)
        os.mkdir(f"{self.etc}/dossier.toml")
        self.installer("perdu", 'nom = "Chez personne"', self.chez("absent"))
        self.assertEqual((self.vus("un"), attendu), (attendu, [("Mon projet", "/"), ("Atelier", "/__versions/?projet=trois")]))

    def test_des_reglages_hors_du_dossier_commun_ne_montrent_personne(self):
        self.installer("trois", 'nom = "Atelier"', 'chez = "/ailleurs/un.toml"')
        with mock.patch.object(reglages, "CONFIG", "/ailleurs/un.toml"), mock.patch.object(reglages, "CHEZ", ""):
            self.assertEqual(voisins.d_ici(), [])

    def test_un_mot_de_passe_choisi_pour_un_essai_ne_deconnecte_personne(self):
        """`atboard acces` avec des réglages copiés dans un dossier à eux, même s'ils nomment l'état de la page en service."""
        sessions, essai = {"marque": "m", "sessions": {"une": 9999999999}}, f"{self.etc}/essai/atboard.toml"
        commun.ecrire_json(f"{self.etc}/etat/sessions.json", sessions)
        ecrit(essai, f'[chemins]\netat = "{self.etc}/etat"\n')
        propre = {cle: valeur for cle, valeur in os.environ.items() if not cle.startswith("ATBOARD_")}
        fait = subprocess.run([sys.executable, "-B", f"{OUTIL}/bin/atboard", "acces"], input="un mot de passe d'essai\n", env={**propre, "ATBOARD_CONFIG": essai}, capture_output=True, text=True, timeout=60)
        self.assertEqual((fait.returncode, fait.stderr), (0, ""))
        self.assertEqual((commun.lire_json(f"{self.etc}/etat/sessions.json"), os.listdir(f"{self.etc}/etat")), (sessions, ["sessions.json"]))
        self.assertEqual(sorted(os.listdir(f"{self.etc}/essai")), ["atboard.acces", "atboard.sessions.json", "atboard.toml"])


class Bascule(test_installation.Banc):
    """L'installation des tests, montrée chez « porte », puis à son adresse : le même préfixe, le même état."""

    COMPTES = f"{reglages.STATE}/comptes.json"
    POSES = '{"comptes": {"gem": {"connecteur": "gemini", "dossier": "/x", "nom": "Gem", "sigle": "Gem"}}}'

    def setUp(self):
        super().setUp()
        ecrit(self.ici(f"{reglages.DOSSIER_CONFIG}/porte.toml"), 'prefixe = "porte"\n[projet]\ndepot = "/srv/porte"\ndomaine = "example.net"\n')
        ecrit(self.ici("/var/lib/porte-taches/comptes.json"), self.POSES)
        ecrit(self.ici(f"{reglages.STATE}/taches/une.json"), '{"titre": "Une tâche"}')
        with mock.patch.object(reglages, "CHEZ", f"{reglages.DOSSIER_CONFIG}/porte.toml"), mock.patch.object(rendre, "PAGE_ENV", "/etc/porte-versions.env"):
            self.poser()
        self.assertFalse(os.path.exists(self.ici(self.COMPTES)))  # chez l'autre, ce sont les siens

    def lu(self, chemin):
        with open(self.ici(chemin), encoding="utf-8") as f:
            return f.read()

    def test_rien_ne_se_perd_et_les_comptes_regles_dans_la_page_suivent(self):
        for avec_nginx in (True, False):  # et si le projet tient son nginx à la main
            with self.subTest(nginx=avec_nginx):
                self.setUp()
                self.poser(nginx=avec_nginx)
                self.assertEqual((self.lu(self.COMPTES), self.lu(f"{reglages.STATE}/taches/une.json")), (self.POSES, '{"titre": "Une tâche"}'))
                self.assertEqual(os.path.exists(self.ici(f"/etc/nginx/conf.d/{rendre.site()}")), avec_nginx)
                self.assertIn("EnvironmentFile=-/etc/atboard-versions.env", self.lu(f"/etc/systemd/system/{reglages.PAGE_UNITE}"))
                ecrit(self.ici(self.COMPTES), "{}")  # ensuite, ils sont à elle : l'installation suivante n'y touche pas
                self.poser()
                self.assertEqual(self.lu(self.COMPTES), "{}")

    def test_ceux_qu_elle_a_deja_ne_sont_pas_remplaces(self):
        ecrit(self.ici(self.COMPTES), '{"comptes": {}}')
        self.lignes.clear()
        self.poser()
        self.assertEqual((self.lu(self.COMPTES), any("existe déjà" in x for x in self.lignes)), ('{"comptes": {}}', True))

    def test_une_bascule_ratee_remet_tout(self):
        self.rate(repond=[False])
        self.assertFalse(os.path.exists(self.ici(self.COMPTES)))
        self.assertIn("EnvironmentFile=-/etc/porte-versions.env", self.lu(f"/etc/systemd/system/{reglages.PAGE_UNITE}"))

    def test_l_installation_l_accepte(self):
        m = self.machine()
        with mock.patch.object(reglages, "CONFIG", self.ici(f"{reglages.DOSSIER_CONFIG}/atboard.toml")):
            self.assertEqual([texte for niveau, texte in [*prerequis._porte(m, True), *prerequis._voisines(m)] if niveau == prerequis.BLOQUE], [])


class DeuxNginx(unittest.TestCase):
    """Deux adresses sur les mêmes ports : chacune son fichier, tel que `install.sh --nginx` le pose."""

    PORTS = {"80": "28080", "443": "28443", "8443": "28444"}

    @classmethod
    def setUpClass(cls):
        cls.textes = []
        for prefixe, domaine in (("un", "example.org"), ("mon-second", "example.com")):
            fait = lance(RENDRE, f'prefixe = "{prefixe}"\n' + PROJET.replace("example.org", domaine) + APP)
            assert fait.returncode == 0, fait.stderr
            cls.textes.append(json.loads(fait.stdout)["nginx"])

    def test_deux_noms_d_hote_et_rien_en_commun(self):
        un, deux = (Conf(t) for t in self.textes)
        noms = lambda conf: {args[0] for s in conf.serveurs for nom, args, _ in s if nom == "server_name"}  # noqa: E731
        self.assertEqual((noms(un), noms(deux)), ({"dev.example.org"}, {"dev.example.com"}))
        ecoutes = lambda conf: sorted(" ".join(args) for s in conf.serveurs for nom, args, _ in s if nom == "listen")  # noqa: E731
        self.assertEqual(ecoutes(un), ecoutes(deux))  # les mêmes options sur un même port : nginx le demande
        self.assertEqual(len(ecoutes(un)), len(set(ecoutes(un))))
        self.assertNotIn("default_server", "".join(self.textes))
        self.assertEqual(Conf("\n".join(self.textes)).fautes(), [])  # ensemble : aucune variable définie deux fois

    @unittest.skipUnless(shutil.which("nginx") and shutil.which("openssl"), "nginx ou openssl absent")
    def test_nginx_les_accepte_ensemble(self):
        try:
            socket.socket(socket.AF_INET6).close()
        except OSError:
            self.skipTest("pas d'IPv6 ici")
        with tempfile.TemporaryDirectory() as t:
            subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-days", "1", "-subj", "/CN=essai", "-keyout", f"{t}/cle", "-out", f"{t}/cert"], check=True, capture_output=True)

            def essayer(*textes):
                sites = "\n".join(textes)
                sites = re.sub(r"(listen (?:\[::\]:)?)(\d+)", lambda m: m[1] + self.PORTS[m[2]], sites)
                sites = re.sub(r"/etc/letsencrypt/live/\S+/fullchain\.pem", f"{t}/cert", sites)
                sites = re.sub(r"/etc/letsencrypt/live/\S+/privkey\.pem", f"{t}/cle", sites)
                sites = sites.replace("/var/log/nginx/", f"{t}/").replace("proxy_cache_path /run/", f"proxy_cache_path {t}/")
                tampons = "".join(f"{nom}_temp_path {t}/{nom};\n" for nom in ("client_body", "proxy", "fastcgi", "uwsgi", "scgi"))
                with open(f"{t}/nginx.conf", "w", encoding="utf-8") as f:
                    f.write(f"pid {t}/pid;\nerror_log {t}/erreurs;\nevents {{}}\nhttp {{\naccess_log off;\n{tampons}{sites}\n}}\n")
                fait = subprocess.run(["nginx", "-t", "-c", f"{t}/nginx.conf"], capture_output=True, text=True, timeout=60)
                return fait.returncode, fait.stderr

            code, dit = essayer(*self.textes)
            self.assertEqual((code, "conflicting" in dit), (0, False), dit)
            self.assertNotEqual(essayer(self.textes[0], self.textes[0])[0], 0)  # deux fois la même : c'est bien nginx qui regarde


if __name__ == "__main__":
    unittest.main()
