"""Jumeler une machine (atboard/jumelage/) : le vrai service, et le vrai compagnon dans un processus à lui, qui se parlent sur 127.0.0.1.

Simulé, donc : aucun Mac ni PC ici, et ni nginx ni https entre les deux. Le dossier du compagnon est à l'essai, jamais celui du compte.

    python3 -m unittest tests.test_jumelage"""

import ast
import json
import os
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock

from atboard.ci import lieux
from atboard.jumelage import capacites, compagnon, infos, porte, registre
from atboard.pr import tests as pr_tests
from atboard.socle import ajustes, commun, modules, reglages
from atboard.versions import jumelage, service
from tests import OUTIL, lire
from tests.test_page import AvecService
from tests.test_pr import regler

COMPAGNON = f"{OUTIL}/atboard/jumelage/compagnon.py"
JETON = "j" * 43
AUTRE = "autre-admis-0123456789"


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
        self.ecouter()

    def ecouter(self, port=0):
        self.tcp = ThreadingHTTPServer(("127.0.0.1", port), service.Handler)
        self.tcp.daemon_threads = True
        threading.Thread(target=self.tcp.serve_forever, args=(0.05,), daemon=True).start()
        self.adresse = f"http://127.0.0.1:{self.tcp.server_port}"
        self.addCleanup(self.tcp.server_close)
        self.addCleanup(self.tcp.shutdown)

    def lancer(self, *argv, entree=""):
        enfant = subprocess.Popen([sys.executable, COMPAGNON, *argv], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                  env={"PATH": os.environ["PATH"], "HOME": self.tmp.name, "ATBOARD_COMPAGNON": self.maison, "PYTHONIOENCODING": "utf-8"})  # fmt: skip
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


class Parcours(AvecCompagnon):
    def test_jumelee_vue_puis_retiree_depuis_la_page(self):
        enfant, ident = self.jumeler()
        [m] = self.etat()["machines"]
        self.assertEqual((m["id"], m["etat"], m["en_ligne"], m["fin"], m["en_cours"], m["capacites"]), (ident, "jumelee", True, None, [], []))
        self.assertEqual((m["infos"]["famille"], m["infos"]["coeurs"]), ("linux", os.cpu_count()))
        self.assertEqual(stat.S_IMODE(os.stat(f"{self.maison}/compagnon.json").st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(reglages.JUMELAGE).st_mode), 0o600)
        with open(f"{self.maison}/compagnon.json", encoding="utf-8") as f:
            jeton = json.load(f)["jeton"]
        self.assertNotIn(jeton, lire(reglages.JUMELAGE))
        self.page("retirer", id=ident)
        dit, code = self.finir(enfant)
        self.assertIn("n'est plus jumelée : retirée depuis la page", dit)
        self.assertEqual((code, self.garde()), (0, False))
        self.assertIn("fin : retirée depuis la page", lire(f"{self.maison}/journal.txt"))
        self.assertEqual([mot for _, mot in self.etat()["machines"][0]["journal"]], ["a rendu son code", "jumelée", "retirée depuis la page"])

    def test_temporaire_elle_finit_seule(self):
        enfant, _ = self.jumeler("heure")
        self.assertAlmostEqual(self.etat()["machines"][0]["fin"], time.time() + 3600, delta=30)
        self.decal = 3601
        self.assertIn("sa durée est passée", self.finir(enfant)[0])
        self.assertEqual((self.garde(), self.etat()["machines"][0]["dit"]), (False, "sa durée est passée"))

    def test_la_duree_se_compte_aussi_sur_la_machine(self):
        """Un serveur détourné ne l'allonge pas : elle n'appelle même plus."""
        os.makedirs(self.maison)
        commun.ecrire_json(f"{self.maison}/compagnon.json", {"adresse": self.adresse, "jeton": JETON, "duree": 3600, "fin": time.time() - 1})
        self.jumelee()
        self.assertIn("sa durée est passée", self.finir(self.lancer())[0])
        self.assertFalse(self.garde())

    def test_ctrl_c_arrete_sans_retirer_puis_elle_reprend(self):
        enfant, ident = self.jumeler()
        enfant.send_signal(signal.SIGINT)
        dit, code = self.finir(enfant)
        self.assertIn("Arrêtée. Elle reste jumelée.", dit)
        vue = self.etat()["machines"][0]
        self.assertEqual((code, self.garde(), vue["etat"], vue["arretee"], vue["en_ligne"]), (0, True, "jumelee", True, False))
        reprise = self.lancer()
        self.jusqu_a(reprise, "Ctrl+C arrête tout")
        self.assertTrue(self.etat()["machines"][0]["en_ligne"])
        self.assertEqual(self.etat()["machines"][0]["id"], ident)

    def test_retiree_depuis_la_machine(self):
        enfant, _ = self.jumeler()
        dit, code = self.finir(self.lancer("quitter"))
        self.assertEqual((code, self.garde()), (0, False))
        self.assertIn("Atboard le sait", dit)
        self.assertIn("retirée depuis la machine", self.finir(enfant)[0])  # celui qui tournait encore s'arrête aussi
        self.assertEqual(self.etat()["machines"][0]["dit"], "retirée depuis la machine")
        self.assertIn("n'est pas jumelée", self.finir(self.lancer())[0])

    def test_sans_reseau_elle_se_retire_quand_meme_et_le_dit(self):
        os.makedirs(self.maison)
        commun.ecrire_json(f"{self.maison}/compagnon.json", {"adresse": "http://127.0.0.1:9", "jeton": JETON, "duree": None, "fin": None})
        dit, code = self.finir(self.lancer("quitter"))
        self.assertIn("retire-la aussi dans la page", dit)
        self.assertEqual((code, self.garde()), (0, False))

    def test_le_serveur_coupe_elle_reessaie_seule(self):
        self.jumelee()
        port = self.tcp.server_port
        os.makedirs(self.maison)
        commun.ecrire_json(f"{self.maison}/compagnon.json", {"adresse": self.adresse, "jeton": JETON, "duree": None, "fin": None})
        self.tcp.shutdown()
        self.tcp.server_close()
        enfant = self.lancer()
        self.jusqu_a(enfant, "Nouvel essai tout seul")
        self.ecouter(port)
        self.jusqu_a(enfant, "Ctrl+C arrête tout")

    def test_sans_accord_sur_la_machine_rien_ne_part(self):
        code = self.page("inviter", duree="jour")["code"]
        for entree in ("n\n", "\n", ""):
            dit, sortie = self.finir(self.lancer("jumeler", self.adresse, code, entree=entree))
            self.assertIn("Rien n'est parti", dit)
            self.assertEqual(sortie, 1)
        self.assertEqual((self.etat()["machines"], bool(self.etat()["invitation"]), self.garde()), ([], True, False))

    def test_un_code_refuse_se_dit_la_bas(self):
        code = self.page("inviter", duree="jour")["code"]
        self.decal = registre.DELAI + 1
        dit, sortie = self.finir(self.lancer("jumeler", self.adresse, code, entree="o\n"))
        self.assertIn("Pas jumelée : ce code a expiré", dit)
        self.assertEqual((sortie, self.garde()), (1, False))

    def test_refusee_dans_la_page(self):
        enfant = self.lancer("jumeler", self.adresse, self.page("inviter", duree="jour")["code"], entree="o\n")
        self.jusqu_a(enfant, "« Confirmer »")
        self.page("retirer", id=self.etat()["machines"][0]["id"])
        self.assertIn("refusée dans la page", self.finir(enfant)[0])
        self.assertFalse(self.garde())

    def test_eteint_elle_le_dit(self):
        ajustes.regler({"jumelage.actif": False})
        jumelage.brancher()
        self.assertIn("le jumelage y est éteint", self.finir(self.lancer("jumeler", self.adresse, "ABCDEFGH", entree="o\n"))[0])


class Codes(AvecJumelage):
    def refus(self, code):
        with self.assertRaises(registre.Refus) as vu:
            registre.demander(code, registre.empreinte(JETON), {})
        return vu.exception.raison

    def test_une_fois_dix_minutes_et_le_dernier_seulement(self):
        self.assertEqual(self.refus("ABCD-EFGH"), "inconnu")  # aucune invitation
        premier, code = registre.inviter("jour"), registre.inviter("jour")
        self.assertEqual(self.refus(premier), "inconnu")
        self.decal = registre.DELAI + 1
        self.assertEqual((self.refus(code), registre.invitation()), ("expire", None))
        self.decal = 0
        self.assertEqual(registre.demander(code.lower().replace("-", " "), registre.empreinte(JETON), {}), 86400)  # recopié à la main
        self.assertEqual((self.refus(code), registre.invitation(), len(registre.machines())), ("utilise", None, 1))

    def test_on_n_en_essaie_pas_des_milliers(self):
        code = registre.inviter("jour")
        self.assertEqual([self.refus("ZZZZ-ZZZZ") for _ in range(registre.ESSAIS)], ["inconnu"] * registre.ESSAIS)
        self.assertEqual(self.refus(code), "epuise")

    def test_annulee_ou_illisible(self):
        code = registre.inviter("jour")
        for faux in ((None, registre.empreinte(JETON)), (code, "x"), (code, None), ("A" * 500, registre.empreinte(JETON))):
            self.assertRaises(registre.Refus, registre.demander, *faux, {})
        registre.annuler()
        self.assertEqual(self.refus(code), "inconnu")
        self.assertRaises(ValueError, registre.inviter, "un siècle")

    def test_pas_confirmee_a_temps_elle_n_entre_plus(self):
        registre.demander(registre.inviter("jour"), registre.empreinte(JETON), {})
        [ident] = registre.machines()
        self.decal = registre.DELAI + 1
        self.assertRaisesRegex(ValueError, "n'attend plus", registre.confirmer, ident)
        self.assertEqual(registre.suivre(JETON)["dit"], "pas confirmée à temps")

    def test_pas_plus_de_dix_machines_ni_de_lignes_finies(self):
        for n in range(registre.AU_PLUS):
            self.jumelee(jeton=f"{n}" * 43)
        self.assertRaisesRegex(ValueError, "10 machines au plus", registre.inviter, "jour")
        for ident in list(registre.machines()):
            registre.retirer(ident)
        self.jumelee()
        registre.retirer(next(iter(registre.machines("jumelee"))))
        self.assertEqual(len(registre.machines("finie")), registre.FINIES)


class Porte(AvecJumelage):
    def machine(self, geste, jeton=JETON, **dit):
        return self.demander("POST", f"/__machine/{geste}", "aucun", json.dumps(dit), **({"Authorization": f"Bearer {jeton}"} if jeton else {}))

    def test_eteint_aucune_adresse(self):
        self.jumelee()
        ajustes.regler({"jumelage.actif": False})
        jumelage.brancher()
        self.assertEqual(modules._routes, [])
        self.assertEqual([self.demander("GET", a)[0] for a in ("/__machine/compagnon.py", "/__versions/jumelage/etat")], [404, 404])
        self.assertEqual((self.machine("vivre")[0], self.machine("jumeler")[0]), (403, 403))
        self.assertFalse(ajustes.LISTE["jumelage.actif"].maximum or reglages.JUMELAGE_ACTIF)  # et c'est le défaut

    def test_ni_dans_la_page_d_un_autre_ni_a_l_essai(self):
        for cle, valeur in (("CHEZ", "/etc/atboard/un.toml"), ("ESSAI", True)):
            modules.oublier_routes(*jumelage.ADRESSES)
            with mock.patch.object(reglages, cle, valeur):
                jumelage.brancher()
                self.assertEqual(modules._routes, [], cle)

    def test_un_navigateur_n_y_ecrit_pas(self):
        ident = self.jumelee()
        for entete in ({"Origin": reglages.ORIGIN}, {"Origin": "https://example.org"}, {"Sec-Fetch-Site": "cross-site"}):
            self.assertEqual(self.demander("POST", "/__machine/quitter", body="{}", Authorization=f"Bearer {JETON}", **entete), (403, {"erreur": "origine"}))
        self.assertEqual(registre.machines()[ident]["etat"], "jumelee")

    def test_un_jeton_ne_donne_que_sa_machine(self):
        self.jumelee()
        self.assertEqual(self.machine("vivre")[1]["etat"], "jumelee")
        for route in ("donnees", "jumelage/etat"):  # rien de la page
            self.assertEqual(self.ask("GET", route, "aucun", Authorization=f"Bearer {JETON}")[0], 401)
        for faux in ("k" * 43, "", "court", registre.empreinte(JETON)):  # l'empreinte que garde le serveur n'ouvre rien
            self.assertEqual((self.machine("vivre", faux)[0], self.machine("quitter", faux)[0]), (401, 401), faux)

    def test_retiree_son_jeton_ne_vaut_plus_rien(self):
        ident = self.jumelee()
        registre.retirer(ident)
        avant = registre.machines()[ident]
        code, vu = self.machine("vivre", infos={"nom": "Revenue"})
        self.assertEqual((code, vu["etat"], vu["dit"]), (200, "finie", "retirée depuis la page"))
        self.assertEqual(registre.machines()[ident], avant)  # rien de ce qu'elle dit n'est plus noté
        self.assertRaises(ValueError, registre.confirmer, ident)

    def test_la_reponse_attend_un_changement_et_pas_plus(self):
        ident = self.jumelee()
        marque = self.machine("vivre")[1]["marque"]
        with mock.patch.object(porte, "ATTENDRE", 10):
            threading.Timer(0.3, registre.retirer, [ident]).start()
            debut = time.monotonic()
            self.assertEqual(self.machine("vivre", marque=marque)[1]["etat"], "finie")
        self.assertLess(time.monotonic() - debut, 5)

    def test_absente_elle_est_hors_ligne_et_le_reste_jumelee(self):
        ident = self.jumelee()
        self.machine("vivre")
        self.assertTrue(registre.en_ligne(registre.machines()[ident]))
        self.decal = registre.EN_LIGNE + 1
        vue = self.etat()["machines"][0]
        self.assertEqual((vue["en_ligne"], vue["arretee"], vue["etat"]), (False, False, "jumelee"))

    def test_ce_qui_etait_en_route_ne_defait_pas_un_arret(self):
        ident = self.jumelee()
        self.machine("vivre", tour="un", arret=True)
        self.machine("vivre", tour="un")  # parti avant l'arrêt, arrivé après
        self.assertTrue(registre.machines()[ident]["arretee"])
        self.machine("vivre", tour="deux")
        self.assertFalse(registre.machines()[ident]["arretee"])

    def test_une_demande_illisible_ne_casse_rien(self):
        for corps in ("[", "[]", "3", '{"code": 3, "empreinte": []}', "{}"):
            self.assertIn(self.demander("POST", "/__machine/jumeler", "aucun", corps)[0], (400, 403))
        self.assertEqual(self.demander("POST", "/__machine/jumeler", "aucun", "x" * 20000)[0], 413)
        self.assertEqual([self.machine("executer")[0], self.demander("GET", "/__machine/../etat", "aucun")[0]], [404, 404])


class Page(AvecJumelage):
    def test_au_proprietaire_seul(self):
        self.assertEqual([self.ask("GET", "jumelage/etat", qui)[0] for qui in (AUTRE, "inconnu-0123456789", "proprietaire-0123456789")], [403, 401, 200])
        for geste in ("inviter", "annuler", "confirmer", "retirer", "accorder"):
            self.assertEqual([self.post(f"jumelage/{geste}", {"duree": "jour"}, *x) for x in ((AUTRE,), ("proprietaire-0123456789", reglages.APP_ORIGIN), ("proprietaire-0123456789", None))], [403] * 3)
        self.assertFalse(os.path.exists(reglages.JUMELAGE))

    def test_les_lignes_a_coller(self):
        vu = self.page("inviter", duree="jour")
        for ligne in vu["lignes"].values():
            self.assertIn(f"{reglages.ORIGIN}/__machine/compagnon.py", ligne)
            self.assertTrue(ligne.endswith(f"jumeler {reglages.ORIGIN} {vu['code']}"))
        self.assertEqual(subprocess.run(["sh", "-n"], input=vu["lignes"]["unix"], text=True, capture_output=True).stderr, "")
        self.assertNotIn(vu["code"].replace("-", ""), lire(reglages.JUMELAGE).replace("-", ""))
        self.assertNotIn("code", self.etat())  # il ne se relit pas

    def test_ce_qui_est_refuse(self):
        self.assertEqual([self.post(f"jumelage/{g}", d) for g, d in (("inviter", {}), ("confirmer", {"id": "x"}), ("retirer", {"id": ["x"]}), ("accorder", {"id": "x", "capacite": "tests", "oui": True}), ("autre", {}))], [400] * 4 + [404])


class Capacites(AvecJumelage):
    def test_la_liste_est_fermee(self):
        for nom, gestes in (("commande", {"lancer": dict}), ("navigateur", {"executer": dict}), ("tests", {})):
            self.assertRaises(ValueError, capacites.brancher, nom, gestes)
        self.assertEqual((compagnon.CAPACITES, set(capacites.LISTE)), ((), {"navigateur", "tests"}))

    def test_aucune_n_est_branchee_et_aucun_travail_ne_part(self):
        ident = self.jumelee()
        self.assertRaisesRegex(ValueError, "pas encore possible", capacites.controler, ident, "tests", "passer", {})
        self.assertEqual(list(lieux.connus()), [lieux.GITHUB, lieux.ICI])
        with mock.patch.object(pr_tests, "relire", lambda n: {"headRefOid": "a" * 40}), mock.patch.object(pr_tests, "refus", lambda pr: None), \
             mock.patch.object(pr_tests.github, "fetch_pr_head", lambda pr: True), mock.patch.object(pr_tests.github, "pr_files", lambda sha: []), \
             mock.patch.object(pr_tests.passer, "ici", lambda *a: self.fail("passés ici")), mock.patch.object(pr_tests.passages, "noter", lambda *a, **k: None), \
             mock.patch.object(pr_tests.commande, "pour", lambda *a: pr_tests.commande.Voulue(("make",))):  # fmt: skip
            self.assertRaisesRegex(ValueError, "rien ne s'exécute encore", pr_tests._faire, 7, "a" * 40, lieux.JUMELEE + ident)

    def test_branchee_il_faut_encore_les_deux_accords_et_sa_presence(self):
        def refaire(demande):
            if not str(demande.get("adresse")).startswith("https://example.org/"):
                raise ValueError("pas une adresse du projet")
            return {"adresse": demande["adresse"]}

        capacites.brancher("navigateur", {"ouvrir": refaire})
        ident = self.jumelee()
        essai = lambda geste="ouvrir", adresse="https://example.org/a": capacites.controler(ident, "navigateur", geste, {"adresse": adresse, "commande": "id"})  # noqa: E731
        self.assertRaisesRegex(ValueError, "pas accordé", essai)
        self.page("accorder", id=ident, capacite="navigateur", oui=True)
        self.assertRaisesRegex(ValueError, "pas accepté de son côté", essai)
        registre.contact(JETON, accepte=["navigateur"])
        self.assertEqual(essai(), {"adresse": "https://example.org/a"})  # refaite : rien de plus que ce que ce geste connaît
        self.assertRaisesRegex(ValueError, "adresse du projet", essai, adresse="file:///etc/passwd")
        self.assertRaisesRegex(ValueError, "ce geste n'existe pas", essai, "agir")
        registre.contact(JETON, accepte=["navigateur"], arret=True)
        self.assertRaisesRegex(ValueError, "arrêtée sur place", essai)
        registre.contact(JETON, accepte=["navigateur"])
        self.decal = registre.EN_LIGNE + 1
        self.assertRaisesRegex(ValueError, "hors ligne", essai)
        registre.retirer(ident)
        self.assertRaisesRegex(ValueError, "plus jumelée", essai)

    def test_le_choix_du_lieu_est_pret_a_la_recevoir(self):
        regler(self, TESTS=f"{self.tmp.name}/tests.json")
        capacites.brancher("tests", {"passer": dict})
        ident = self.jumelee()
        lieu = lieux.JUMELEE + ident
        self.assertEqual((lieux.connus()[lieu], lieux.nom(lieu)), ("Portable", "Portable"))
        self.assertRaisesRegex(ValueError, "Portable n'est pas prête : tu ne le lui as pas accordé", lieux.choisir, lieu)
        registre.accorder(ident, "tests", True)
        registre.contact(JETON, accepte=["tests"])
        lieux.choisir(lieu)
        self.assertEqual(lieux.du_projet(), (lieu, "page"))
        registre.retirer(ident)
        self.assertEqual(lieux.du_projet()[0], lieux.GITHUB)  # retirée : la règle la plus stricte


class CeQuElleDit(unittest.TestCase):
    def test_refait_cle_par_cle(self):
        vu = infos.refaire({"nom": " Mon\n\x1b[31m Mac\u202e ", "famille": "beos", "systeme": ["x"], "processeur": "p" * 500, "coeurs": True, "memoire": -1, "navigateurs": ["Safari", "Netscape", 3], "jeton": "x"})
        self.assertEqual(vu, {"nom": "Mon [31m Mac", "famille": "autre", "systeme": "", "processeur": "p" * 80, "carte": "", "coeurs": None, "memoire": None, "navigateurs": ["Safari"]})
        self.assertEqual(infos.refaire("rien")["nom"], "Machine sans nom")
        self.assertEqual(infos.en_cours(["a", 3, "", *"bcdefg"]), ["a", "b", "c"])

    def simuler(self, systeme, **poses):
        with mock.patch.multiple(compagnon.platform, system=lambda: systeme, node=lambda: "portable.local"), mock.patch.multiple(compagnon, **poses):
            return compagnon.infos()

    def test_un_mac_tel_qu_on_l_imagine(self):
        sorties = {"machdep.cpu.brand_string": "Apple M3", "hw.memsize": str(24 << 30), "-json": json.dumps({"SPDisplaysDataType": [{"_name": "x", "sppci_model": "Apple M3"}]})}
        with mock.patch.object(compagnon.platform, "mac_ver", lambda: ("26.4", ("", "", ""), "arm64")), mock.patch.object(compagnon.os.path, "isdir", lambda p: p == "/Applications/Safari.app"):
            vu = self.simuler("Darwin", _sortie=lambda *c: sorties[c[-1]])
        self.assertEqual({k: vu[k] for k in ("nom", "systeme", "processeur", "memoire", "carte", "navigateurs")},
                         {"nom": "portable", "systeme": "macOS 26.4", "processeur": "Apple M3", "memoire": 24 << 30, "carte": "Apple M3", "navigateurs": ["Safari"]})  # fmt: skip

    def test_un_pc_tel_qu_on_l_imagine_et_ce_qui_manque_reste_vide(self):
        def registre_windows(cle, valeur, racine="HKEY_LOCAL_MACHINE"):
            vues = {"ProcessorNameString": "Un processeur", "DriverDesc": "Une carte"}
            if valeur in vues and not cle.endswith(("0002", "0003", "0004", "0005", "0006", "0007", "0008", "0009")):
                return vues[valeur]
            if cle.endswith("firefox.exe") and racine == "HKEY_CURRENT_USER":
                return "C:\\firefox.exe"
            raise FileNotFoundError

        with mock.patch.object(compagnon.sys, "getwindowsversion", lambda: types.SimpleNamespace(build=26100), create=True):
            vu = self.simuler("Windows", _registre=registre_windows)
        self.assertEqual((vu["systeme"], vu["processeur"], vu["carte"], vu["navigateurs"], vu["memoire"]), ("Windows 11", "Un processeur", "Une carte", ["Firefox"], None))


class Compagnon(unittest.TestCase):
    def test_un_fichier_seul_que_lit_le_python_d_un_mac(self):
        arbre = ast.parse(lire("atboard/jumelage/compagnon.py"), feature_version=(3, 9))
        importes = {a.name.split(".")[0] for n in ast.walk(arbre) if isinstance(n, ast.Import) for a in n.names} | {n.module for n in ast.walk(arbre) if isinstance(n, ast.ImportFrom)}
        self.assertEqual(importes - set(sys.stdlib_module_names), set())

    def test_le_meme_nombre_des_deux_cotes(self):
        self.assertEqual(compagnon.nombre(JETON), registre.nombre(registre.empreinte(JETON)))
        self.assertRegex(compagnon.nombre(JETON), r"^\d{3} \d{3}$")

    def test_jamais_en_clair_ni_ailleurs_que_la_ou_on_l_envoie(self):
        for adresse in ("http://dev.example.org", "https://dev.example.org/x", "https://moi@dev.example.org", "ftp://x", "http://127.0.0.1:80.example.org"):
            self.assertIsNone(compagnon.ADRESSE.fullmatch(adresse), adresse)
        self.assertTrue(compagnon.ADRESSE.fullmatch("https://dev.example.org:8443"))
        self.assertIsNone(compagnon.SansDetour().redirect_request(None, None, 302, "", {}, "https://example.org"))

    def test_ce_que_dit_le_serveur_ne_commande_pas_le_terminal(self):
        self.assertEqual(compagnon.net("fini\x1b]0;x\x07\u202e\n"), "fini]0;x")


del AvecService, AvecJumelage, AvecCompagnon  # leurs tests sont ceux de qui en hérite

if __name__ == "__main__":
    unittest.main()
