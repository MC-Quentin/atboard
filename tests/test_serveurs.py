"""Le serveur des sessions ouvertes depuis l'app de l'éditeur : oui ou non, au choix du propriétaire, pour une installation et pas une autre.
Rien ne touche à la machine : systemctl est faux ; les processus comptés, eux, sont vrais."""

import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from atboard.outil import nouveaute
from atboard.socle import commun, reglages, systeme
from atboard.taches import rc
from atboard.versions import cartes, connexions, gardees, parametres, quotas
from installation import rendre
from tests import NODE, OUTIL, test_installation, test_page

UNITE = reglages.RC_UNITE.format("principal")


class Avec(unittest.TestCase):
    """Une installation en service, dans un dossier à elle, et un systemd qui note ce qu'on lui demande."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp, self.appels, self.rend = tmp.name, [], (0, "")
        for nom, valeur in (("RC_ETEINTS", f"{self.tmp}/etat/serveurs-eteints"), ("CGROUPS", f"{self.tmp}/cgroup"), ("INSTALLE", True), ("ESSAI", False)):
            self.remplacer(reglages, nom, valeur)
        self.remplacer(rc.subprocess, "run", self.systemctl)

    def remplacer(self, objet, nom, valeur):
        p = mock.patch.object(objet, nom, valeur)
        p.start()
        self.addCleanup(p.stop)

    def systemctl(self, commande, **_):
        self.appels.append(" ".join(commande))
        if self.rend is None:
            raise subprocess.TimeoutExpired(commande, 1)
        return subprocess.CompletedProcess(commande, self.rend[0], "", self.rend[1])


class OuiOuNon(Avec):
    def test_oui_sans_rien_dire_et_le_choix_de_la_page_passe_devant_le_fichier(self):
        self.assertEqual([systeme.serveur_voulu(c) for c in ("principal", "codex", "personne")], [True, None, None])
        rc.regler("principal", False)
        self.assertEqual((systeme.serveur_voulu("principal"), systeme.serveur_voulu("second"), self.appels), (False, True, [f"systemctl disable --now {UNITE}"]))
        with mock.patch.object(reglages, "RC_CAPACITY", {**reglages.RC_CAPACITY, "principal": 6}):
            self.assertIs(systeme.serveur_voulu("principal"), False)
        with mock.patch.object(reglages, "RC_CAPACITY", {**reglages.RC_CAPACITY, "principal": 0}):  # ses réglages n'en veulent pas : rien à choisir
            self.assertEqual((systeme.serveur_voulu("principal"), rc.etat("principal")), (None, None))
        rc.regler("principal", True)
        self.assertEqual((systeme.serveur_voulu("principal"), self.appels[1:]), (True, [f"systemctl enable --now {UNITE}"]))

    def test_seul_un_compte_connu_arrive_a_systemd(self):
        for compte in ("codex", "personne", "../principal", "principal.service nginx", ""):
            with self.assertRaisesRegex(ValueError, "pas de serveur"):
                rc.regler(compte, False)
        for nom, valeur in (("ESSAI", True), ("INSTALLE", False), ("RC_CAPACITY", {**reglages.RC_CAPACITY, "principal": 0})):  # l'unité est celle de l'installation en service
            with mock.patch.object(reglages, nom, valeur), self.assertRaises(ValueError):
                rc.regler("principal", False)
        self.assertEqual((self.appels, os.path.exists(reglages.RC_ETEINTS)), ([], False))

    def test_si_systemd_refuse_ou_tarde_le_choix_reste_et_la_raison_se_dit(self):
        self.rend = (1, "Unit introuvable\n")
        with self.assertRaisesRegex(RuntimeError, "ne s'arrête pas : Unit introuvable"):
            rc.regler("principal", False)
        self.assertIs(systeme.serveur_voulu("principal"), False)  # rien ne le rallumera
        self.rend = None
        with self.assertRaisesRegex(RuntimeError, "ne démarre pas encore, systemd tarde"):
            rc.regler("principal", True)

    def test_le_lanceur_refuse_un_serveur_eteint_et_sait_toujours_le_fermer(self):
        rc.regler("principal", False)
        self.appels.clear()
        dits = []
        with mock.patch.object(commun, "dire", dits.append), mock.patch.object(reglages, "RC_DIR", f"{self.tmp}/rc"):
            with self.assertRaises(SystemExit):
                rc.main(["principal", "start"])
            self.assertEqual(self.appels, [])
            self.assertIn("éteint dans « Réglages »", dits[0])
            self.assertEqual(rc.main(["principal", "stop"]), 0)
            self.assertIn("kill-server", self.appels[0])
            self.appels.clear()
            for argv in (["ancien", "start"], ["../ancien", "stop"]):
                with self.assertRaises(SystemExit):
                    rc.main(argv)
            self.assertEqual(self.appels, [])
            self.assertEqual(rc.main(["ancien", "stop"]), 0)  # un compte que les réglages n'ont plus : systemd doit pouvoir l'arrêter
        self.assertEqual(self.appels, [f"tmux -S {self.tmp}/rc/ancien.sock kill-server"])


class SesSessions(Avec):
    """De vrais processus nommés comme les vrais : le serveur, deux sessions, et ce que chacune lance."""

    def setUp(self):
        super().setUp()
        for nom, texte in (("remote-control", "(exec -a claude bash session) & (exec -a claude bash session) & sleep 60 & wait"), ("session", "(exec -a claude sleep 60) & wait")):
            with open(f"{self.tmp}/{nom}", "w", encoding="utf-8") as f:
                f.write(texte)
        self.serveur = subprocess.Popen(["claude", "remote-control", "--capacity", "4"], executable="/bin/bash", cwd=self.tmp, start_new_session=True)
        self.addCleanup(self.serveur.wait)
        self.addCleanup(os.killpg, self.serveur.pid, signal.SIGKILL)
        for _ in range(200):
            siens = [self.serveur.pid, *(p for p, _ in systeme.descendance(self.serveur.pid))]
            if sum(commun.lire(f"/proc/{p}/cmdline").startswith("claude\0") for p in siens) == 5:
                break
            time.sleep(0.02)
        groupe = f"{reglages.CGROUPS}/{reglages.SLICE}/{UNITE}"  # ce que le noyau dirait de son unité
        for nom, texte in (("cgroup.procs", "\n".join(map(str, siens))), ("cgroup.events", "populated 1\nfrozen 0\n"), ("memory.current", "41943040\n"), ("memory.swap.current", "1048576\n")):
            commun.ecrire(f"{groupe}/{nom}", texte)

    def test_ses_sessions_se_comptent_sans_lui_ni_ce_qu_elles_lancent(self):
        self.assertEqual(rc.etat("principal"), {"voulu": True, "tourne": True, "sessions": 2, "memoire": 42991616})
        self.assertEqual(rc.etat("second"), {"voulu": True, "tourne": False, "sessions": 0, "memoire": 0})

    def test_jamais_coupees_sans_que_le_proprietaire_l_ait_vu(self):
        for vues in (0, 1):
            with self.assertRaisesRegex(rc.Ouvertes, "2 sessions de l'app se fermeraient") as refus:
                rc.regler("principal", False, vues)
            self.assertEqual((refus.exception.nombre, self.appels, systeme.serveur_voulu("principal")), (2, [], True))
        rc.regler("principal", True)  # déjà allumé : rien à fermer, rien à confirmer
        rc.regler("principal", False, 2)
        self.assertEqual([a.split()[1] for a in self.appels], ["enable", "disable"])
        self.assertEqual(rc.etat("principal")["voulu"], False)


class CeQuiS_enMontre(Avec):
    def test_eteint_expres_il_n_est_ni_une_panne_ni_un_service_qui_manque(self):
        procs = [(reglages.WT_PREFIXES[0] + "x", "principal", ["claude"])]
        with mock.patch.object(quotas, "quotas", return_value={}), mock.patch.object(cartes.releve, "lire", return_value={}):
            vu = lambda: {k: v for k, v in cartes.agents_info(procs, False)["comptes"]["principal"].items() if k != "conso"}  # noqa: E731
            self.assertEqual(vu(), {"sessions": 1, "capacite": 4, "serveur": False})  # voulu, et arrêté : là, c'en est une
            rc.regler("principal", False)
            self.assertEqual(vu(), {"sessions": 1, "capacite": 0, "serveur": False})
        self.assertEqual([nom for nom, _ in nouveaute._unites() if "app" in nom], ["Sessions de l'app Claude · Second"])

    def test_les_reglages_n_en_parlent_que_la_ou_il_y_en_a_un(self):
        self.assertEqual(connexions.identite("principal")["serveur"], {"voulu": True, "tourne": False, "sessions": 0, "memoire": 0})
        self.assertNotIn("serveur", connexions.identite("codex"))
        with mock.patch.object(reglages, "ESSAI", True):
            self.assertNotIn("serveur", connexions.identite("principal"))

    def test_l_unite_ne_demarre_pas_quand_son_compte_est_eteint(self):
        """Ce que systemd lit lui-même : au démarrage de la machine, après une mise à jour, ou si quelqu'un la démarre à la main."""
        with mock.patch.object(reglages, "RC_ETEINTS", "/var/lib/essai-taches/serveurs-eteints"):
            unite = rendre.unites()[reglages.RC_UNITE.format("")]
        entete = unite.partition("[Service]")[0]
        self.assertIn("\nConditionPathExists=!/var/lib/essai-taches/serveurs-eteints/%i\n", entete)


class Installer(test_installation.Banc):
    """Une réinstallation, une mise à jour : la même suite de gestes."""

    def test_ce_qui_est_eteint_dans_la_page_le_reste(self):
        os.makedirs(self.ici(reglages.RC_ETEINTS))
        with open(self.ici(f"{reglages.RC_ETEINTS}/principal"), "w"):
            pass
        self.poser()
        self.assertEqual([a for a in self.appels if UNITE in a], [f"systemctl is-enabled --quiet {UNITE}", f"systemctl disable --now {UNITE}"])
        self.assertTrue(any("« principal » reste éteint" in x for x in self.lignes))
        self.assertIn(f"systemctl enable {reglages.RC_UNITE.format('second')}", self.appels)


class DeuxInstallations(unittest.TestCase):
    def test_une_autre_installation_de_la_machine_garde_son_choix(self):
        with tempfile.NamedTemporaryFile("w", suffix=".toml", encoding="utf-8") as f:
            f.write('prefixe = "second-projet"\n[projet]\ndepot = "/srv/second"\n')
            f.flush()
            dit = "from atboard.socle import reglages as r; print(r.RC_ETEINTS, r.RC_UNITE.format('x'))"
            vu = subprocess.run([sys.executable, "-c", dit], capture_output=True, text=True, cwd=OUTIL, env={**os.environ, "ATBOARD_CONFIG": f.name}, timeout=60)
        self.assertEqual(vu.stdout.split(), ["/var/lib/second-projet-taches/serveurs-eteints", "second-projet-rc@x.service"], vu.stderr)


class Route(test_page.AvecService):
    def test_au_proprietaire_seul_et_ce_qu_elle_rend(self):
        recus = []
        self.assertEqual(self.post("serveur", {"compte": "principal", "voulu": False}, "autre-admis-0123456789"), 403)
        self.assertEqual(self.post("serveur", {"compte": "principal", "voulu": False}, origin="https://ailleurs.example.org"), 403)
        with mock.patch.object(rc, "regler", lambda *x: recus.append(x)), mock.patch.object(rc, "etat", lambda compte: {"voulu": False}), mock.patch.object(gardees, "expire_payload"):
            rend = lambda corps: self.ask("POST", "serveur", body=json.dumps(corps), Origin=reglages.ORIGIN)  # noqa: E731
            self.assertEqual(rend({"compte": "principal", "voulu": False, "sessions": 2}), (200, {"serveur": {"voulu": False}}))
            for faux in ({"compte": "principal"}, {"compte": "principal", "voulu": "non"}, {"compte": "principal", "voulu": 0}):
                self.assertEqual(rend(faux)[0], 400)
        self.assertEqual(recus, [("principal", False, 2)])

    def test_ce_qui_se_fermerait_revient_avec_son_nombre(self):
        with mock.patch.object(rc, "regler", side_effect=rc.Ouvertes(1)), mock.patch.object(gardees, "expire_payload"):
            self.assertEqual(parametres.regler_serveur({"compte": "principal", "voulu": False}), (409, {"erreur": "une session de l'app se fermerait avec lui", "sessions": 1}))
        with mock.patch.object(gardees, "expire_payload"):
            self.assertEqual(parametres.regler_serveur({"compte": "nginx", "voulu": False}), (400, {"erreur": "ce compte n'a pas de serveur à régler ici"}))


@unittest.skipUnless(NODE, "node absent")
class DansLaPage(unittest.TestCase):
    def test_oui_ou_non_et_rien_ne_se_coupe_sans_le_dire(self):
        fait = subprocess.run([NODE, f"{OUTIL}/tests/page_parametres.cjs", f"{OUTIL}/page", "serveur"], capture_output=True, text=True, timeout=60)
        self.assertEqual(fait.returncode, 0, fait.stderr[-2000:])
        vu = json.loads(fait.stdout)
        self.assertEqual(vu["titre"], "Sessions depuis l'app Claude")
        self.assertEqual([h for h in vu["blocs"] if "app" in h], ["Sessions depuis l'app Claude"])  # rien pour un connecteur qui n'a pas ce service
        for mot in ("un secours si cette page ne répond plus", "de la mémoire en permanence", "que pour ce projet"):
            self.assertIn(mot, vu["note"])
        self.assertNotRegex(vu["note"], r"\d")  # aucun chiffre qui n'ait été mesuré
        self.assertEqual(vu["rangs"], [["Principal", "Allumé · 41 Mo en ce moment · 2 sessions ouvertes", "Oui"], ["Second", "Arrêté : « Oui » le relance", "Oui"], ["Troisième", "Arrêté : connecte d'abord ce compte", "Oui"]])
        self.assertIn("ferme les 2 sessions ouvertes depuis l'app Claude", vu["demande"][0])
        self.assertEqual((vu["demande"][1:], vu["garde"]), ([["Éteindre", "Annuler"], 0], [0, 0, "Oui"]))
        self.assertIn("les 3 sessions ouvertes", vu["encore"][0])
        self.assertEqual(vu["encore"][1], ["serveur", {"compte": "principal", "voulu": False, "sessions": 2}])
        self.assertEqual(vu["eteint"], [["Principal", "Éteint", "Non"], ["serveur", {"compte": "principal", "voulu": False, "sessions": 3}], 0])
        self.assertEqual(vu["rallume"], [["Principal", "Allumé · 20 Mo en ce moment", "Oui"], ["serveur", {"compte": "principal", "voulu": True, "sessions": 0}]])
        self.assertEqual(vu["rate"], ["Le serveur ne démarre pas : essaie", "Arrêté : « Oui » le relance"])


if __name__ == "__main__":
    unittest.main()
