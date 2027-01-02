"""Le Lab par le service de la page : qui a le droit, ce qu'un relevé reçu devient, et la sonde dans Node.

    python3 -m unittest tests.test_lab_page
"""

import copy
import json
import os
import subprocess
import unittest
from unittest import mock

from atboard.apercu import ouverts
from atboard.lab import cibles, missions, programme, recevoir, releves, routes
from atboard.socle import declaration, modules, reglages
from atboard.versions import lab, service
from tests import NODE, OUTIL
from tests.test_lab import CIBLES
from tests.test_page import AvecService

APPAREIL = {"appareil": "0123456789abcdef", "systeme": "iphone", "navigateur": "safari", "version": 26, "largeur": 390, "hauteur": 844, "densite": 3, "coeurs": 6, "page": "/clients/42"}
PASSAGE = {"mesures": {"images_app": 60, "cls": 0, "octets": 120.5, "octets_script": 100, "requetes": 4, "elements": 900}, "absents": {"inp": "aucun_geste"}, "muettes": 2}


class Service(AvecService):
    def setUp(self):
        super().setUp()
        self.lances = []
        for cible, nom, valeur in (
            (reglages, "STATE", self.tmp.name), (reglages, "LAB", True), (reglages, "LAB_CIBLES", dict(CIBLES)), (reglages, "LAB_PASSAGES", 2),
            (modules, "_routes", []), (modules, "_lab", []), (modules, "_charges", True), (service.lancer, "in_unit", lambda *a: self.lances.append(a)), (routes, "_lancer", None),
        ):  # fmt: skip
            patch = mock.patch.object(cible, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)

    def allumer(self):
        lab.brancher()

    def app(self, methode, quoi, data=None, token="proprietaire-0123456789", vue="main", **entetes):
        entetes = {service.VUE: vue, "Origin": reglages.APP_SERVIE, **entetes}
        return self.demander(methode, f"/__vue/lab/{quoi}", token, None if data is None else json.dumps(data), **entetes)

    def ici(self, quoi, data=None, token="proprietaire-0123456789"):
        return self.ask("GET" if data is None else "POST", f"lab/{quoi}", token, None if data is None else json.dumps(data), Origin=reglages.ORIGIN)

    def demande(self, scenario="repos"):
        """Une mesure demandée depuis la page : ce que la sonde en voit."""
        code, dit = self.ici("mesurer", {"cible": "app", "scenario": scenario})
        self.assertEqual(code, 202, dit)
        return self.app("GET", "mission?page=/")[1]["mission"]

    def envoi(self, jeton, **change):
        return {"jeton": jeton, "conditions": dict(APPAREIL), "passages": [copy.deepcopy(PASSAGE) for _ in range(2)], "ajoutees": {}, "refaits": 0, "cout": 0.1, **change}


class Eteint(Service):
    def test_rien_n_est_servi(self):
        with mock.patch.object(reglages, "LAB", False):
            self.allumer()
        self.assertEqual(modules._routes, [])
        self.assertEqual({self.ici(quoi)[0] for quoi in ("etat", "suivi")} | {self.app("GET", quoi)[0] for quoi in ("sonde.js", "mission")}, {404})
        self.assertEqual(self.ici("mesurer", {"cible": "tri"})[0], 404)
        self.assertEqual(self.app("POST", "prendre", {"id": "x"})[0], 403)  # une adresse inconnue suit les gardes de la page : l'origine d'abord

    def test_la_page_l_allume_et_l_eteint_sans_redemarrer(self):
        with mock.patch.object(reglages, "AJUSTES", f"{self.tmp.name}/ajustes.json"), mock.patch.object(reglages, "LAB", False):
            regler = lambda voulu: self.ask("POST", "ajuster", body=json.dumps({"valeurs": {"lab.actif": voulu}}), Origin=reglages.ORIGIN)[0]  # noqa: E731
            vus = [self.ici("etat")[0]]
            for voulu in (True, True, False, False, True):
                vus += [(regler(voulu), self.ici("etat")[0], self.app("GET", "mission?page=/")[0], len(modules._routes), '"lab": true' in declaration.module_js())]
        self.assertEqual(vus, [404, *[(200, 200, 200, 9, True)] * 2, *[(200, 404, 404, 0, False)] * 2, (200, 200, 200, 9, True)])  # les 5 du Lab, et les 4 de « Tester », que sa sonde charge


class Gardes(Service):
    def setUp(self):
        super().setUp()
        self.allumer()

    def test_au_proprietaire_seul_lecture_comprise(self):
        for token, code in (("autre-admis-0123456789", 403), ("membre-0123456789abc", 403), ("inconnu-0123456789", 401)):
            self.assertEqual({self.ici(quoi, token=token)[0] for quoi in ("etat", "suivi", "demandes", "releve/dernier")}, {code})
            self.assertEqual({self.ici(quoi, {}, token=token)[0] for quoi in ("mesurer", "arreter", "reference", "effacer", "pret", "ouvrir")}, {code})
            self.assertEqual({self.app("POST", quoi, {}, token=token)[0] for quoi in ("prendre", "etape", "releve", "renoncer", "fini")}, {code})
        self.demande()
        self.assertEqual(self.app("GET", "mission?page=/", token="autre-admis-0123456789"), (200, {"mission": None}))

    def test_la_sonde_se_tait_pour_un_autre_compte(self):
        for token, attendu in (("proprietaire-0123456789", True), ("autre-admis-0123456789", False)):
            with mock.patch.object(json, "loads", lambda corps: corps.decode()):
                code, texte = self.app("GET", "sonde.js", token=token)
            self.assertEqual((code, "atboardLab" in texte), (200, attendu))

    def test_l_origine_de_l_app_pour_la_sonde_celle_de_la_page_pour_le_reste(self):
        for origine in (reglages.ORIGIN, "https://example.com", "null"):
            self.assertEqual(self.app("POST", "prendre", {"id": "x"}, Origin=origine)[0], 403)
        self.assertEqual(self.app("POST", "prendre", {"id": "x"}, vue="")[0], 403)  # pas passée par nginx
        self.assertEqual(self.ask("POST", "lab/mesurer", body="{}", Origin=reglages.APP_SERVIE)[0], 403)  # le code d'un aperçu ne lance rien
        self.assertEqual(self.lances, [])

    def test_la_page_ne_nomme_qu_une_cible_declaree(self):
        for data in ({"cible": "ls"}, {"cible": "tri; ls"}, {"cible": ["tri"]}, {"cible": "tri", "scenario": "repos"}, {"commande": ["ls"]}):
            self.assertEqual(self.ici("mesurer", data)[0], 400, data)
        self.assertEqual(self.lances, [])
        code, dit = self.ici("mesurer", {"cible": "tri", "scenario": "execution", "commande": ["ls"], "duree": 9999})
        self.assertEqual((code, dit["machine"]["etat"]), (202, "lancee"))
        self.assertEqual(self.lances, [(f"{reglages.PREFIXE}-lab", "lab", "mesurer", "tri", "--scenario", "execution")])
        self.assertEqual(self.ici("mesurer", {"cible": "tri"})[0], 409)  # une à la fois

    def test_une_unite_refusee_se_dit(self):
        with mock.patch.object(routes, "_lancer", lambda *a: "refusé"):
            self.assertEqual(self.ici("mesurer", {"cible": "tri"}), (400, {"erreur": "refusé"}))
        self.assertEqual(programme.constater()["etat"], "echec")


class UneMesure(Service):
    def setUp(self):
        super().setUp()
        self.allumer()

    def test_de_la_demande_au_releve(self):
        mission = self.demande()
        self.assertEqual((mission["cible"], mission["titre"], mission["sans_gestes"]), ("L'app", "Au repos", True))
        jeton = self.app("POST", "prendre", {"id": mission["id"]})[1]["jeton"]
        self.assertGreaterEqual(len(jeton), 32)
        self.assertIsNone(self.app("GET", "mission?page=/")[1]["mission"])  # prise : plus personne ne se la voit proposer
        self.assertEqual(self.app("POST", "prendre", {"id": mission["id"]})[0], 409)
        self.assertEqual(self.app("POST", "etape", {"jeton": jeton, "passage": 1}), (200, {"continuer": True}))
        suivi = self.ici("suivi")[1]
        self.assertEqual((suivi["mission"]["etat"], suivi["mission"]["passage"]), ("en_cours", 1))
        self.assertNotIn("jeton", suivi["mission"])
        with open(f"{self.tmp.name}/lab/demandes.json", encoding="utf-8") as f:
            self.assertNotIn(jeton, f.read())  # son empreinte seule
        code, dit = self.app("POST", "releve", self.envoi(jeton))
        self.assertEqual(code, 200, dit)
        self.assertEqual(self.app("POST", "releve", self.envoi(jeton))[0], 409)  # à usage unique
        vu = self.ici(f"releve/{dit['releve']}")[1]
        self.assertEqual(vu["releve"]["mesures"]["images_app"]["passages"], [60, 60])
        self.assertEqual(vu["releve"]["mesures"]["cls"]["valeur"], 0)
        self.assertIn("Chrome et Edge", vu["releve"]["absents"]["fil_bloque"])
        self.assertIn("2 requêtes vers un autre site", vu["releve"]["avertissements"][0])
        self.assertEqual(vu["releve"]["conditions"]["nom"], "iPhone · Safari 26")
        self.assertIsNone(vu["comparaison"])
        self.assertEqual([x["mesure"] for x in vu["synthese"]["va"]], ["cls"])
        self.assertEqual([r["id"] for r in self.ici("etat")[1]["releves"]], [dit["releve"]])

    def test_un_jeton_faux_d_un_autre_appareil_ou_perime(self):
        jeton = self.app("POST", "prendre", {"id": self.demande()["id"]})[1]["jeton"]
        for change in ({"jeton": "x" * 32}, {"jeton": ""}, {"jeton": None}):
            self.assertEqual(self.app("POST", "releve", {**self.envoi(jeton), **change})[0], 409, change)
        self.assertEqual(self.app("POST", "releve", self.envoi(jeton), vue="apercu.1.2.3")[0], 409)  # une autre version de l'app
        with mock.patch.object(missions.time, "time", lambda vrai=missions.time.time: vrai() + 3600):
            self.assertEqual(self.app("POST", "releve", self.envoi(jeton))[0], 409)
            self.assertIn("n'a pas rendu", self.ici("suivi")[1]["mission"]["erreur"])
        self.assertEqual(releves.liste(), [])

    def test_l_arret_vaut_a_tout_moment(self):
        self.demande()
        self.assertEqual(self.ici("arreter", {})[0], 200)
        self.assertIsNone(self.app("GET", "mission?page=/")[1]["mission"])
        jeton = self.app("POST", "prendre", {"id": self.demande()["id"]})[1]["jeton"]
        self.assertEqual(self.ici("mesurer", {"cible": "app", "scenario": "usage"})[0], 202)  # une à la fois : elle attend son tour
        self.assertIsNone(self.app("GET", "mission?page=/")[1]["mission"])
        self.assertEqual(self.ici("arreter", {})[0], 200)  # celle qui se mesure d'abord
        self.assertEqual({self.app("POST", quoi, self.envoi(jeton))[0] for quoi in ("etape", "releve")}, {409})
        self.assertEqual([self.ici("arreter", {})[0] for _ in range(2)], [200, 409])

    def test_l_appareil_renonce_avec_une_raison_prise_dans_une_liste(self):
        ident = self.demande()["id"]
        self.assertEqual(self.app("POST", "renoncer", {"id": ident, "raison": "refus"})[0], 200)
        self.assertEqual(self.ici("suivi")[1]["mission"]["erreur"], "refusée sur l'appareil")
        jeton = self.app("POST", "prendre", {"id": self.demande()["id"]})[1]["jeton"]
        self.app("POST", "renoncer", {"jeton": jeton, "raison": "<b>un texte à elle</b>"})
        self.assertEqual(self.ici("suivi")[1]["mission"]["erreur"], "la sonde a rencontré une erreur")

    def test_une_page_precise_ne_se_propose_que_la(self):
        self.ici("mesurer", {"cible": "recherche", "scenario": "chargement"})
        self.assertIsNone(self.app("GET", "mission?page=/")[1]["mission"])
        self.assertTrue(self.app("GET", "mission?page=/recherche/")[1]["mission"]["recharge"])

    def test_la_version_vient_de_nginx_jamais_de_l_app(self):
        servi = {"apercus": [{"sha": "b" * 40, "adresse": "1.2.3", "branche": "x", "pr": None}]}
        with mock.patch.object(ouverts, "constater", lambda: servi):
            jeton = self.app("POST", "prendre", {"id": self.demande()["id"]}, vue="apercu.1.2.3")[1]["jeton"]
        ident = self.app("POST", "releve", self.envoi(jeton, version={"commit": "c" * 40}), vue="apercu.1.2.3")[1]["releve"]
        self.assertEqual(releves.lire(ident)["version"], {"commit": "b" * 40, "modifie": False, "vue": "apercu"})

    def test_deux_releves_leur_ecart_et_leur_serie(self):
        idents = []
        for quand, images in ((1_767_603_600, 60), (1_767_603_700, 5)):
            jeton = self.app("POST", "prendre", {"id": self.demande()["id"]})[1]["jeton"]
            envoi = self.envoi(jeton)
            for p in envoi["passages"]:
                p["mesures"]["images_app"] = images
            with mock.patch.object(releves, "neuf", lambda _, q=quand: f"20260105-{q % 1_000_000:06d}-0000"):
                idents.append(self.app("POST", "releve", envoi)[1]["releve"])
        vu = self.ici(f"releve/{idents[1]}")[1]
        self.assertEqual({x["mesure"]: x["verdict"] for x in vu["comparaison"]["lignes"]}["images_app"], "mieux")
        self.assertEqual([x["valeurs"]["images_app"] for x in vu["serie"]], [[60, "60/s"], [5, "5/s"]])
        self.assertEqual({x["mesure"]: x["dits"] for x in vu["comparaison"]["lignes"]}["octets"], ["120\u00a0Ko", "120\u00a0Ko"])
        self.assertEqual(vu["dits"]["images_app"], ["5/s"] * 3)
        self.assertEqual(self.ici("reference", {"releve": idents[0]})[1]["references"], {"app/repos/0123456789abcdef": idents[0]})
        self.assertTrue(self.ici(f"comparer/{idents[0]}/{idents[1]}")[1]["comparaison"]["comparable"])
        self.assertEqual(self.ici("effacer", {"releve": idents[0]})[0], 200)
        self.assertEqual((self.ici("etat")[1]["references"], self.ici(f"releve/{idents[0]}")[0]), ({}, 404))
        self.assertEqual({self.ici(x)[0] for x in ("releve/..%2f..%2fcle", "releve/", "comparer/a", "ailleurs")}, {404})


class Refaire(unittest.TestCase):
    """Un relevé qui arrive d'une page dont on ne sait rien."""

    REPOS, PROTOCOLE = cibles.FOURNIS[0], {"chauffe": 5, "duree": 15, "passages": 2}

    def refaire(self, **change):
        return recevoir.refaire({"conditions": dict(APPAREIL), "passages": [copy.deepcopy(PASSAGE) for _ in range(2)], **change}, self.REPOS, self.PROTOCOLE)

    def test_ce_qui_n_est_pas_attendu_est_ecarte(self):
        intrus = {"texte": "SECRET", "cookie": "SECRET", "position": [48.85, 2.35]}
        passages = [{**PASSAGE, **intrus, "mesures": {**PASSAGE["mesures"], **intrus, "lcp": 12, "elements": "SECRET"}, "absents": {"elements": "SECRET", "inp": ["SECRET"]}}] * 2
        dit = self.refaire(**intrus, passages=passages, conditions={**APPAREIL, **intrus, "systeme": "SECRET", "navigateur": {"SECRET": 1}, "largeur": "SECRET", "page": "/clients/SECRET42/fiche?jeton=SECRET#SECRET"})
        self.assertNotIn("SECRET", json.dumps(dit))
        self.assertNotIn("lcp", dit["mesures"])  # pas une mesure de ce scénario
        self.assertEqual(dit["absents"]["elements"], "le navigateur n'a rien signalé")
        self.assertEqual((dit["conditions"]["nom"], dit["conditions"]["page"]), ("Appareil · navigateur 26", "/clients/:id/fiche"))
        self.assertEqual(set(dit), {"conditions", "mesures", "absents", "avertissements", "cout"})

    def test_un_nombre_incroyable_ne_compte_pas(self):
        for x in (-1, 1e12, float("nan"), float("inf"), "12", True, None, [1], 10**400):
            passages = [copy.deepcopy(PASSAGE), copy.deepcopy(PASSAGE)]
            passages[0]["mesures"]["images_app"] = x
            self.assertEqual(self.refaire(passages=passages)["mesures"]["images_app"]["passages"], [60], x)

    def test_un_releve_incomplet_est_refuse(self):
        for change in ({"passages": []}, {"passages": [PASSAGE]}, {"passages": [PASSAGE] * 3}, {"passages": "deux"}, {"passages": [{}, {}]}, {"conditions": {}}, {"conditions": {"appareil": "Paul"}}):
            with self.assertRaises(ValueError, msg=change):
                self.refaire(**change)

    def test_les_mesures_de_l_app_ont_un_nom_et_une_unite_sans_phrase(self):
        bonne = {"unite": "ms", "sens": "moins", "valeurs": [4, 5]}
        ajoutees = {"temps_gpu": bonne, "Un texte libre": bonne, "phrase": {**bonne, "unite": "un secret"}, "sens": {**bonne, "sens": "neutre"}, "vide": {**bonne, "valeurs": []}, "liste": [1]}
        dit = self.refaire(ajoutees=ajoutees)
        self.assertEqual([x for x in dit["mesures"] if x.startswith("app_")], ["app_temps_gpu"])
        self.assertEqual(dit["mesures"]["app_temps_gpu"]["source"], "l'app elle-même")
        self.assertIn("5 mesures de l'app écartées", dit["avertissements"][-1])
        self.assertEqual(sum(x.startswith("app_") for x in self.refaire(ajoutees={f"m{k}": bonne for k in range(100)})["mesures"]), recevoir.AJOUTEES_MAX)

    def test_le_chemin_ne_designe_personne(self):
        for dit, voulu in {"/": "/", "/a/b": "/a/b", "/u/jean@example.org": "/u/:id", "/c/7f3a": "/c/:id", "/" + "x" * 50: "/:id", "": "/", None: "/", "/é/ok": "/:id/ok"}.items():
            self.assertEqual(recevoir.chemin(dit), voulu, dit)


@unittest.skipUnless(NODE, "Node absent")
class Sonde(unittest.TestCase):
    def test_dans_un_navigateur_de_papier(self):
        fait = subprocess.run([NODE, "--experimental-vm-modules", "--no-warnings", os.path.join(OUTIL, "tests", "lab_sonde.cjs")], capture_output=True, text=True, timeout=60)
        self.assertEqual(fait.returncode, 0, fait.stderr or fait.stdout)


if __name__ == "__main__":
    unittest.main()
