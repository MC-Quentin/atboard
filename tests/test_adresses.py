"""Un projet, une adresse : le menu que toutes les pages de la machine montrent, le passage d'une installation « montrée chez une autre »
à « sa propre page », et les nginx de deux adresses côte à côte.

Les réglages sont dans un dossier de l'essai. `nginx -t` est lancé pour de bon s'il est là, sur des fichiers jetables et d'autres ports."""

import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import unittest
from unittest import mock

from atboard.socle import reglages, voisins
from installation import prerequis, rendre
from installation.forme import Conf
from tests import lire, test_installation
from tests.test_reglages import APP, PROJET, RENDRE, lance
from tests.test_voisins import ecrit


class Menu(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.etc = os.path.realpath(tmp.name)
        dossier = mock.patch.object(reglages, "DOSSIER_CONFIG", self.etc)
        dossier.start()
        self.addCleanup(dossier.stop)
        self.installer("un", 'nom = "Mon projet"\ndomaine = "example.org"')
        self.installer("deux", 'nom = "Second"\ndomaine = " Example.COM. "')

    def installer(self, prefixe, projet="", page="", fichier=None):
        ecrit(f"{self.etc}/{fichier or prefixe}.toml", f'prefixe = "{prefixe}"\n[projet]\n{projet}\n[page]\n{page}\n')

    def chez(self, qui):
        return f'chez = "{self.etc}/{qui}.toml"'

    def menu(self, depuis, chez=""):
        """[(nom, adresse)] du menu vu de cette installation."""
        with mock.patch.object(reglages, "CONFIG", f"{self.etc}/{depuis}.toml"), mock.patch.object(reglages, "CHEZ", chez and f"{self.etc}/{chez}.toml"):
            return [(p["nom"], p["adresse"]) for p in voisins.projets()]

    def test_deux_installations_a_deux_adresses_menent_l_une_a_l_autre(self):
        self.assertEqual(self.menu("un"), [("Mon projet", "/"), ("Second", "https://dev.example.com/")])
        self.assertEqual(self.menu("deux"), [("Mon projet", "https://dev.example.org/"), ("Second", "/")])

    def test_les_deux_facons_vivent_ensemble_et_le_menu_est_le_meme_de_partout(self):
        self.installer("trois", 'nom = "Atelier"\ndomaine = "ignore.example.net"', self.chez("deux"))  # montré chez « Second » : son domaine ne compte pas
        self.assertEqual(self.menu("un"), [("Mon projet", "/"), ("Second", "https://dev.example.com/"), ("Atelier", "https://dev.example.com/__versions/?projet=trois")])
        la = [("Mon projet", "https://dev.example.org/"), ("Second", "/"), ("Atelier", "/__versions/?projet=trois")]
        self.assertEqual((self.menu("deux"), self.menu("trois", "deux")), (la, la))
        self.assertEqual({tuple(nom for nom, _ in self.menu(*d)) for d in (("un",), ("deux",), ("trois", "deux"))}, {("Mon projet", "Second", "Atelier")})

    def test_seul_il_n_y_a_pas_de_menu(self):
        os.unlink(f"{self.etc}/deux.toml")
        self.assertEqual(self.menu("un"), [])

    def test_une_installation_cassee_ou_sans_page_ne_casse_pas_le_menu(self):
        attendu = self.menu("un")
        for nom, texte in (("casse", b"[projet\n"), ("latin", 'prefixe = "latin"\n[projet]\nnom = "Été"\n'.encode("latin-1")), ("types", b'projet = 3\npage = "x"\n'), ("vide", b"")):
            with open(f"{self.etc}/{nom}.toml", "wb") as f:
                f.write(texte)
        os.mkdir(f"{self.etc}/dossier.toml")
        self.installer("sans", 'nom = "Sans domaine"')
        self.installer("perdu", 'nom = "Chez personne"\ndomaine = "example.net"', self.chez("absent"))
        self.installer("chaine", 'nom = "Chez qui est chez"', self.chez("perdu"))
        self.installer("Mauvais Préfixe", 'nom = "Mal nommé"\ndomaine = "example.net"', fichier="mauvais")
        self.assertEqual(self.menu("un"), attendu)

    def test_un_domaine_mal_ecrit_ne_devient_jamais_un_lien(self):
        for faux in ("example.org/x", "example.org:8443", "moi@example.org", "exa mple.org", "example..org", "-x.example.org", "x-.example.org", "exemplé.org", "a.1", "javascript:alert(1)", "\\u000aexample.org\\u000dx", "x" * 64 + ".org", "a." * 125 + "org"):
            self.installer("deux", f'nom = "Second"\ndomaine = "{faux}"')
            self.assertEqual(self.menu("un"), [], faux)
        self.installer("deux", 'nom = "Second"\ndomaine = 3')
        self.assertEqual(self.menu("un"), [])
        for juste in ("example.com", "a.b-c.example.com", "xn--exempl-gva.org", "interne"):
            self.installer("deux", f'nom = "Second"\ndomaine = "{juste}"')
            self.assertEqual(self.menu("un")[1][1], f"https://dev.{juste}/")

    def test_l_adresse_est_celle_que_l_installation_se_donne(self):
        """Le menu d'un autre et l'installation elle-même la tirent du même réglage : elles ne peuvent pas se contredire."""
        with open(f"{self.etc}/deux.toml", encoding="utf-8") as f:
            sienne = json.loads(lance("import json; from atboard.socle import reglages as r; print(json.dumps(r.ADRESSE_PAGE))", f.read()).stdout)
        self.assertEqual(self.menu("un")[1][1], sienne + "/")

    def test_hors_du_menu_des_autres(self):
        self.installer("deux", 'nom = "Second"\ndomaine = "example.com"', "menu = false")
        self.assertEqual((self.menu("un"), self.menu("deux")), ([], [("Mon projet", "https://dev.example.org/"), ("Second", "/")]))
        self.installer("trois", 'nom = "Atelier"', f"{self.chez('un')}\nmenu = false")  # dans la même page, il n'y a pas d'autre chemin que le menu
        self.assertEqual([nom for nom, _ in self.menu("un")], ["Mon projet", "Atelier"])

    def test_des_reglages_hors_du_dossier_commun_ne_montrent_personne(self):
        with mock.patch.object(reglages, "CONFIG", "/ailleurs/un.toml"), mock.patch.object(reglages, "CHEZ", ""):
            self.assertEqual(voisins.projets(), [])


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
