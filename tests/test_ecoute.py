"""nginx après son rechargement (installation/ecoute.py) : l'installation ne se dit faite qu'une fois ses ports ouverts.

De vraies sockets, sur des ports libres de la machine ; aucun nginx n'est lancé ni rechargé, et `ss` est remplacé, sauf pour le lire une fois."""

import shutil
import socket
import threading
import time
import unittest
from unittest import mock

from atboard.socle import reglages
from installation import ecoute, installer, machine, rendre
from tests import test_installation

LIGNE = '{etat} 0 511 {ou}:{port} 0.0.0.0:* users:(("{programme}",pid=77,fd=6),("{programme}",pid=78,fd=6))\n'
MUETS = ecoute.muets  # celui de l'installateur : le Banc le remplace


class Nginx(unittest.TestCase):
    """Une machine dont `systemctl reload` fait ce que dit l'essai (`self.recharge`), et `ss` ce qu'il a posé (`self.ss`)."""

    def setUp(self):
        self.appels, self.lignes, self.ouvertes, self.recharge, self.ss = [], [], [], lambda fois: None, None
        self.port = self.prendre().getsockname()[1]
        self.ouvertes.pop().close()
        for nom, valeur in (("ATTENTE", 1.5), ("PAS", 0.02), ("ports", lambda _: [self.port])):
            patch = mock.patch.object(ecoute, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(lambda: [s.close() for s in self.ouvertes])

    def prendre(self, port=0, ecouter=True):
        s = socket.socket()
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("127.0.0.1", port))
        if ecouter:
            s.listen()
        self.ouvertes.append(s)
        return s

    def lancer(self, cmd, **_):
        if cmd[0] == "ss":
            return (127, "", "ss : introuvable") if self.ss is None else (0, self.ss(cmd[1]), "")
        self.appels.append(" ".join(cmd))
        self.recharge(len(self.appels))
        return 0, "", ""

    def recharger(self, **options):
        ecoute.recharger(machine.Machine(sortie=self.lignes.append, lancer=self.lancer, **options), "")

    def refus(self):
        with self.assertRaises(machine.Refus) as refus:
            self.recharger()
        return str(refus.exception)

    def plus_tard(self, delai, geste):
        fil = threading.Timer(delai, geste)
        fil.start()
        self.addCleanup(fil.join)

    def test_un_port_qui_s_ouvre_en_retard_est_attendu(self):
        """Ce qui faisait échouer la CI : le rechargement réussit tout de suite, nginx n'ouvre son port qu'à son troisième essai."""
        self.recharge = lambda _: self.plus_tard(0.4, lambda: self.prendre(self.port))
        debut = time.monotonic()
        self.recharger()
        self.assertGreaterEqual(time.monotonic() - debut, 0.4)
        socket.create_connection(("127.0.0.1", self.port), timeout=2).close()  # dit fait : la page répond
        self.assertEqual((self.appels, self.lignes[1:]), (["systemctl reload nginx"], [f"  le port {self.port} ne s'ouvre pas : nginx réessaie"]))

    def test_nginx_a_renonce_il_se_recharge_de_nouveau(self):
        self.recharge = lambda fois: self.prendre(self.port) if fois == 2 else None
        self.recharger()
        self.assertEqual(self.appels, ["systemctl reload nginx"] * 2)

    def test_un_port_qui_ne_s_ouvre_jamais_est_un_refus_qui_dit_par_qui(self):
        self.assertIn(f"nginx n'écoute pas : le port {self.port} ne s'ouvre pas. /var/log/nginx/error.log", self.refus())
        self.assertEqual(len(self.appels), ecoute.RECHARGEMENTS)
        self.prendre(self.port)  # un autre y écoute, et répond : ce n'est toujours pas nginx
        self.ss = lambda _: LIGNE.format(etat="LISTEN", ou="0.0.0.0", port=self.port, programme="intrus")
        self.assertIn(f"le port {self.port} est tenu par « intrus » (0.0.0.0)", self.refus())

    def test_nginx_doit_ecouter_partout_et_non_pour_un_autre_site(self):
        ecoutes = lambda ou: LIGNE.format(etat="LISTEN", ou=ou, port=self.port, programme="nginx")  # noqa: E731
        self.ss = lambda _: ecoutes("0.0.0.0") + ecoutes("[::]")
        self.recharger()
        self.assertEqual(len(self.appels), 1)
        # Son autre site tient une adresse, et une connexion d'un tiers le port : elle ne se voit pas parmi ce qui écoute.
        self.ss = lambda quoi: ecoutes("10.0.0.1") + (LIGNE.format(etat="ESTAB", ou="10.0.0.1", port=self.port, programme="curl") if "a" in quoi else "")
        self.assertIn("est tenu par « curl » (10.0.0.1)", self.refus())

    def test_a_blanc_rien_n_est_attendu(self):
        self.recharger(a_blanc=True)
        self.assertEqual((self.appels, self.lignes), ([], ["  · systemctl reload nginx"]))

    @unittest.skipUnless(shutil.which("ss"), "ss absent")
    def test_ce_que_dit_le_vrai_ss(self):
        m = machine.Machine(sortie=self.lignes.append)
        self.assertEqual(ecoute.tenants(m, self.port), [])
        self.prendre(self.port)
        ((adresse, _),) = ecoute.tenants(m, self.port)
        self.assertEqual(adresse, "127.0.0.1")


class DansLInstallation(test_installation.Banc):
    def test_les_ports_sont_ceux_de_la_configuration(self):
        with mock.patch.object(reglages, "APP_MAIN", ""):
            self.assertEqual(ecoute.ports(rendre.nginx()), [80, 443])
        with mock.patch.object(reglages, "APP_MAIN", "http://127.0.0.1:5173"):
            self.assertEqual(ecoute.ports(rendre.nginx()), [80, 443, int(reglages.APP_SERVIE.rpartition(":")[2])])

    def test_sans_ses_ports_l_installation_echoue_et_tout_revient(self):
        self.poser(nginx=True)
        avant = test_installation.contenu(self.tmp)
        self.pannes["ss -H"] = (0, LIGNE.format(etat="LISTEN", ou="0.0.0.0", port=443, programme="intrus"), "")
        with mock.patch.object(ecoute, "muets", MUETS), mock.patch.object(ecoute, "ATTENTE", 0.05), mock.patch.object(rendre, "nginx", lambda *a, **k: "listen 443 ssl;\n"):
            echec, appels = self.rate(nginx=True)
        self.assertIsInstance(echec, installer.Echec)
        self.assertEqual((echec.raison.partition(". ")[0], echec.etat), ("nginx n'écoute pas : le port 443 est tenu par « intrus » (0.0.0.0)", "l'ancienne version est toujours en service"))
        self.assertEqual(test_installation.contenu(self.tmp), avant)
        self.assertEqual(appels.count("systemctl reload nginx"), ecoute.RECHARGEMENTS + 1)  # la dernière : il reprend l'ancienne


if __name__ == "__main__":
    unittest.main()
