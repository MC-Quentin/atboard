"""« Tester » de bout en bout : la vraie commande d'un agent, le vrai service sur sa socket, et un onglet de papier (tests/tester_onglet.cjs) où tournent la vraie
sonde et le vrai pilote.

    python3 -m unittest tests.test_tester_bout
"""

import contextlib
import glob
import io
import json
import os
import subprocess
import threading
import unittest

from atboard.jumelage import registre
from atboard.socle import reglages
from atboard.tester import commande, essais
from atboard.versions import apercus, lab, tester
from tests import NODE, OUTIL
from tests.test_lab_file import Depot
from tests.test_lab_page import Service

SAISI = "phrase-que-personne-ne-relit"


@unittest.skipUnless(NODE, "node absent")
class BoutEnBout(Depot, Service):
    def setUp(self):
        super().setUp()
        self.planter()
        for ou, nom, valeur in ((registre, "machines", lambda *_: {}), (essais, "PARTI", 1), (apercus, "choose_preview", lambda sha, *_, **__: (f"{reglages.TEMOIN_VUE}=apercu.{self.servir(sha)['adresse']}; Path=/", None)),
                                (apercus, "start_preview", self.preparer)):  # fmt: skip
            self.poser(ou, nom, valeur)
        lab.brancher()
        tester.brancher()
        self.sha = self.tache("ma-tache")

    def preparer(self, sha, **_):
        """L'aperçu se prépare : prêt un instant après."""
        self.prepares.append(sha)
        self.servir(sha, "preparation", etape="construction")
        threading.Timer(0.1, self.servir, (sha,)).start()
        return sha, None

    def onglet(self, parcours="agent"):
        p = subprocess.Popen([NODE, "--experimental-vm-modules", "--no-warnings", f"{OUTIL}/tests/tester_onglet.cjs", self.path, parcours, SAISI], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(p.communicate)
        self.addCleanup(p.kill)
        self.node = p
        return p

    def agent(self, *argv):
        """(code, ce que l'agent lit)."""
        sortie = io.StringIO()
        with contextlib.redirect_stdout(sortie):
            code = commande.cmd_tester(["--attendre", "20", *argv])
        return code, sortie.getvalue().replace("\u00a0", " ").replace("\u202f", " ")

    def fin(self, p, arreter=True):
        if arreter:
            self.agent("arreter")
        sortie, erreurs = p.communicate(timeout=25)
        self.assertEqual(p.returncode, 0, erreurs)
        return json.loads(sortie)

    def rendu(self, attendu, *argv):
        code, lu = self.agent(*argv)
        if code != attendu:
            self.node.kill()
            self.fail(f"{code} : {lu}" + "\n".join(self.node.communicate()))
        return lu

    def ecrit(self):
        """Tout ce que « Tester » a laissé sur le disque."""
        lot = b""
        for c in glob.glob(f"{reglages.STATE}/{reglages.A_PART}/tester/*"):
            self.assertEqual(os.stat(c).st_mode & 0o077 if not c.endswith(".verrou") else 0, 0, c)
            with open(c, "rb") as f:
                lot += f.read()
        self.assertIn(b"ma-tache", lot)  # un dossier vide ne prouverait rien
        return lot.decode("utf-8", "replace")


class UnToucher(BoutEnBout):
    def test_puis_l_agent_joue_regarde_et_mesure(self):
        p = self.onglet()
        lu = self.rendu(0, "--page", "/carte", "toucher", "#jouer", "+", "glisser", "100,300", "200,300", "120", "+", "pincer", "#carte", "2", "+", "molette", "#carte", "240", "+", "remplacer", "[name=nom]", SAISI)
        for dit in ("Mac · Chrome 140", "version ma-tache (", "premier affichage 90 ms", "1  toucher #jouer", "5  saisir [name=nom] …", "geste 1 : construireCarte", "Erreurs : 1\n│ Error: carte illisible", "Chrome et Edge seulement", "│ Partie lancée", "Mémoire de JavaScript : 40 Mo"):
            self.assertIn(dit, lu)
        self.assertLessEqual(lu.count("\n"), 34)
        self.assertIn("construireCarte", self.rendu(0, "detail", "fonctions"))
        vu = self.rendu(0, "voir")
        self.assertIn("80,642  button « Jouer »  #jouer", vu)
        court = json.loads(self.rendu(0, "detail", "--json"))
        self.assertEqual((court["mesure"], court["vu"]["titre"]), (None, ""))  # « voir » n'a rien mesuré
        ecrit, dit = self.ecrit(), self.fin(p)
        # ce que l'app a reçu : des gestes simulés, et rien d'autre
        recu = [x[0] for x in dit["recu"]]
        self.assertEqual(dit["recu"][0], ["click", False])
        self.assertEqual((recu.count("pointerdown"), recu.count("pointerup"), {x[2] for x in dit["recu"] if x[0] == "wheel"}), (1, 1, {"ctrl", ""}))
        self.assertGreater(recu.count("pointermove"), 5)
        # le jeton quitte l'adresse avant l'app, l'accord se dit avant le premier geste, et finit avec l'onglet
        self.assertEqual([x[2] for x in dit["charges"]], [False, False])
        self.assertEqual(self.prepares, [self.sha])
        self.assertIn("avec ta session", dit["attente"])
        self.assertIn("La version se prépare (construction)… Elle s'ouvrira ici.", dit["dits"])
        self.assertIn("« ma-tache » agit avec ta session, version ma-tache", dit["bandeaux"][0])
        self.assertEqual((dit["garde"], dit["bandeaux"][-1][:9]), ("", "Test fini"))
        # ce qui a été saisi, et le mot de passe déjà tapé, ne sont nulle part
        for ou in (lu, vu, ecrit, "".join(dit["images"]), dit["garde"]):
            self.assertNotIn(SAISI, ou)
            self.assertNotIn("motdepasse-tape", ou)
        self.assertIn("<button", dit["images"][0])


class Comparer(BoutEnBout):
    def test_main_puis_la_version_dans_le_meme_onglet(self):
        p = self.onglet()
        lu = self.rendu(5, "--comparer", "--page", "/carte", "toucher", "#jouer")
        for dit in ("main → ma-tache (", "Moins bien, au-delà du bruit :", "Réponse à un geste", "Erreurs que ta version ajoute :\n│ Error: carte illisible", "construireCarte", "Verdict : au moins une mesure est moins bonne."):
            self.assertIn(dit, lu)
        self.assertLessEqual(lu.count("\n"), 34)
        self.assertIn("Sans écart net :", self.rendu(0, "detail"))
        vues = [x[1] for x in self.fin(p)["charges"]]
        self.assertEqual(vues, ["apercu.1.2.1", *["main"] * 4, *["apercu.1.2.1"] * 4])


class Arret(BoutEnBout):
    def test_le_bouton_du_bandeau_arrete_tout(self):
        p = self.onglet("arreter")
        self.assertEqual(self.agent("toucher", "#carte", "+", "attendre", "3000", "+", "toucher", "#jouer")[0], 4)
        dit = self.fin(p, arreter=False)
        self.assertNotIn("click", [x[0] for x in dit["recu"]])
        self.assertEqual(essais.de("ma-tache"), None)
        self.assertEqual(dit["garde"], "")

    def test_fermer_l_onglet_aussi(self):
        p = self.onglet("fermer")
        self.assertEqual(self.agent("toucher", "#carte", "+", "attendre", "9000")[0], 4)
        self.fin(p, arreter=False)
        self.assertIn("fermé", essais.publics()["essais"][-1]["fin"])


class Ailleurs(BoutEnBout):
    def test_sur_main_sans_rien_preparer(self):
        p = self.onglet("main")
        self.assertIn("version main", self.rendu(0, "--main", "toucher", "#jouer"))
        self.assertEqual(([x[1] for x in self.fin(p)["charges"]], self.prepares), (["main"], []))

    def test_un_geste_manque_arrete_la_suite_et_le_dit(self):
        p = self.onglet()
        lu = self.rendu(1, "saisir", "#jouer", "x", "+", "toucher", "#jouer")
        self.assertIn("MANQUÉ, ce n'est pas un champ où l'on écrit. 1 geste après lui, pas joué", lu)
        self.fin(p)

    def test_un_onglet_en_arriere_plan_se_dit(self):
        p = self.onglet("cache")
        self.assertIn("PAS FAIT : l'onglet est en arrière-plan", self.rendu(1, "toucher", "#jouer"))
        self.fin(p)


del BoutEnBout  # ce qui précède s'en sert ; seule, elle n'essaie rien


if __name__ == "__main__":
    unittest.main()
