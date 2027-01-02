"""« Tester » par le service et par la commande : qui a le droit, ce qu'un accord couvre, ce que devient ce que rend un onglet.

    python3 -m unittest tests.test_tester
"""

import base64
import contextlib
import io
import json
import os
import re
import threading
import time
from unittest import mock

from atboard.jumelage import registre, regards
from atboard.lab import visee
from atboard.socle import modules, reglages
from atboard.tester import commande, essais, machine, recevoir, resume, routes
from atboard.versions import apercus, lab, service, tester
from tests import NGINX, lire
from tests.test_lab_file import Depot
from tests.test_lab_page import APPAREIL, Service

MOI, AUTRE = "proprietaire-0123456789", "autre-admis-0123456789"
VUE, ONGLET = "apercu.1.2.1", "ab" * 8


class Tests(Depot, Service):
    def setUp(self):
        super().setUp()
        self.planter()
        for ou, nom, valeur in ((registre, "machines", lambda *_: {}), (apercus, "choose_preview", lambda sha, *_, **__: (f"{reglages.TEMOIN_VUE}=apercu.{self.servir(sha)['adresse']}; Path=/", None)),
                                (apercus, "start_preview", lambda sha, **_: (self.servir(sha, "preparation") and sha, None))):  # fmt: skip
            self.poser(ou, nom, valeur)
        lab.brancher()
        tester.brancher()

    def brut(self, methode, chemin, corps=None, token=MOI, **entetes):
        """(code, texte, entêtes)."""
        from tests.test_page import UnixConnection

        conn = UnixConnection(self.path)
        conn.request(methode, chemin, body=corps, headers={"Cookie": f"{reglages.TEMOIN_VUE}=main; sid={token}", **entetes})
        res = conn.getresponse()
        texte, dits = res.read().decode(), dict(res.getheaders())
        res.close()
        conn.close()
        return res.status, texte, dits

    def toucher(self, corps="tache=ma-tache", **plus):
        return self.brut("POST", "/__versions/tester/ouvrir", corps, **{"Origin": reglages.ORIGIN, **plus})

    def page(self, quoi, data, token=MOI):
        return self.ask("POST", f"tester/{quoi}", token, json.dumps(data), Origin=reglages.ORIGIN)

    def onglet(self, quoi, data=None, vue=VUE, token=MOI, onglet=ONGLET, **plus):
        return self.demander("POST", f"/__vue/tester/{quoi}", token, json.dumps({"jeton": self.jeton, "onglet": onglet, **(data or {})}), **{service.VUE: vue, "Origin": reglages.APP_SERVIE, **plus})

    def accorder(self, corps="tache=ma-tache", vue=VUE):
        """Un toucher, l'aperçu prêt, l'app ouverte : l'onglet est là."""
        code, html, _ = self.toucher(corps)
        self.assertEqual(code, 200, html)
        depart = dict(re.findall(r'data-(id|depart)="([^"]+)"', html))
        for x in self.apercus:
            self.servir(x["sha"])
        code, dit = self.page("partir", depart)
        if code == 202:
            for x in self.apercus:
                self.servir(x["sha"])
            code, dit = self.page("partir", depart)
        self.assertEqual(code, 200, dit)
        self.jeton = dit["ouvrir"].partition("#atboard-tester=")[2]
        code, dit = self.onglet("arriver", vue=vue)
        self.assertEqual(code, 200, dit)
        return depart["id"]

    def demande(self, ident, sorte="voir", demande=None, delai=5):
        """Un travail demandé, pendant qu'on joue l'onglet : [ce qu'il a rendu, ou l'exception]."""
        rendu = []

        def faire():
            try:
                rendu.append(essais.faire(ident, sorte, demande or {}, delai, pas=0.02))
            except RuntimeError as exc:
                rendu.append(exc)

        fil = threading.Thread(target=faire)
        fil.start()
        self.addCleanup(fil.join)
        return fil, rendu

    def agent(self, *argv):
        sortie = io.StringIO()
        dits = []
        with contextlib.redirect_stdout(sortie), mock.patch.object(commande, "_dire", dits.append):
            code = commande.cmd_tester(list(argv))
        return code, sortie.getvalue(), dits


class Droits(Tests):
    def test_au_proprietaire_seul_et_depuis_sa_page_seule(self):
        self.tache("ma-tache")
        self.jeton = "x" * 43
        self.assertEqual(self.toucher(Origin=reglages.APP_SERVIE)[0], 403)  # le code d'un aperçu ne peut pas donner l'accord
        self.assertEqual(self.brut("GET", "/__versions/tester/ouvrir")[0], 404)
        self.assertEqual(self.toucher(token=AUTRE)[0], 403)
        self.assertEqual({self.ask("GET", q, AUTRE)[0] for q in ("tester/etat", "tester/attente.js")}, {403})
        self.assertEqual({self.onglet(q, token=AUTRE)[0] for q in ("arriver", "suite", "rendu", "version")}, {403})
        self.assertEqual(self.brut("GET", "/__vue/tester/pilote.js", token=AUTRE, **{service.VUE: "main", "Sec-Fetch-Site": "same-origin"})[0], 403)
        self.assertEqual(essais.publics()["essais"], [])

    def test_eteint_rien_n_est_servi(self):
        with mock.patch.object(reglages, "LAB", False):
            tester.brancher()
        self.assertEqual((self.ask("GET", "tester/etat")[0], self.onglet_eteint()), (404, 403))
        with mock.patch.object(reglages, "APP_MAIN", ""):
            tester.brancher()
        self.assertIsNone(modules.trouver_route("GET", "/__versions/tester/"))

    def onglet_eteint(self):
        self.jeton = ""
        return self.onglet("arriver")[0]  # une adresse inconnue suit les gardes de la page

    def test_le_toucher_rend_une_page_qui_dit_ce_qu_il_accorde(self):
        sha = self.tache("ma-tache")
        code, html, dits = self.toucher()
        self.assertEqual((code, dits["Content-Type"]), (200, "text/html; charset=utf-8"))
        for dit in (f"Tester ma-tache ({sha[:8]})", "avec ta session", "Une demi-heure au plus"):
            self.assertIn(dit, html)
        self.assertIn("script-src 'self'", dits["Content-Security-Policy"])
        code, html, _ = self.toucher("tache=%3Cimg%3E")
        self.assertEqual((code, "<img" in html), (400, False))

    def test_les_scripts_sont_ceux_du_depot_et_la_liste_est_fermee(self):
        vers = lambda q: self.brut("GET", f"/__vue/tester/{q}", **{service.VUE: "main", "Sec-Fetch-Site": "same-origin"})  # noqa: E731
        for nom in routes.SCRIPTS:
            self.assertEqual(vers(nom)[:2], (200, lire(f"atboard/tester/{nom}")))
        self.assertIn(regards.SCRIPTS["lire"], vers("regards.js")[1])
        self.assertEqual({vers(q)[0] for q in ("essais.py", "../lab/sonde.js", "attente.js", "")}, {404})
        codes = [lire(f"atboard/tester/{nom}") for nom in (*routes.SCRIPTS, "attente.js")]
        self.assertEqual([m for c in codes for m in re.findall(r"\beval\(|new Function|import\((?!')", c)], [])  # rien de ce qui arrive ne s'exécute
        self.assertIn(f"client_max_body_size {routes.ENVOI >> 20}m", lire(NGINX))


class Accord(Tests):
    def test_il_ne_vaut_que_pour_sa_version(self):
        self.tache("ma-tache")
        ident = self.accorder()
        self.assertEqual(self.onglet("battre")[0], 200)
        self.assertEqual(self.onglet("version", {"cote": "main"})[0], 409)  # aucun travail ne le demande
        self.assertEqual(self.onglet("battre", vue="apercu.9.9.9")[0], 409)
        self.assertEqual(essais.trouver(ident)["etat"], essais.FINI)
        self.assertEqual(self.onglet("battre")[0], 409)  # et il ne revient pas
        self.assertIn("autre version", essais.trouver(ident)["fin"])

    def test_il_ne_vaut_que_pour_un_onglet_et_le_dernier_arrive_l_est(self):
        self.tache("ma-tache")
        self.accorder()
        self.assertEqual(self.onglet("arriver", onglet="cd" * 8)[0], 200)
        code, dit = self.onglet("battre")
        self.assertEqual((code, dit["erreur"]), (409, "le test continue dans un autre onglet"))
        self.assertEqual(self.onglet("battre", onglet="cd" * 8)[0], 200)

    def test_main_est_dans_l_accord_quand_l_agent_compare(self):
        self.tache("ma-tache")
        ident = self.accorder()
        fil, rendu = self.demande(ident, "aller", {"page": "/x", "cote": "main"})
        code, dit = self.onglet("suite")
        self.assertEqual((code, dit["travail"]), (200, {"n": 1, "sorte": "aller", "page": "/x", "cote": "main"}))
        self.assertEqual(self.onglet("version", {"cote": "version"})[0], 409)  # seulement celle que le travail demande
        code, _, dits = self.brut("POST", "/__vue/tester/version", json.dumps({"jeton": self.jeton, "onglet": ONGLET, "cote": "main"}), **{service.VUE: VUE, "Origin": reglages.APP_SERVIE})
        self.assertEqual((code, dits["Set-Cookie"].split(";")[0]), (200, f"{reglages.TEMOIN_VUE}=main"))
        self.assertEqual(self.onglet("arriver", vue="main")[1]["en_cours"], 1)
        self.assertEqual(self.onglet("rendu", {"n": 1}, vue="main")[0], 200)
        fil.join()
        self.assertEqual(rendu[0]["cote"], "main")

    def test_il_finit_seul(self):
        self.tache("ma-tache")
        ident = self.accorder()
        vrai = time.time
        for avance, raison in ((essais.SILENCE + 1, "ne répond plus"), (essais.DUREE + 1, "demi-heure")):
            with mock.patch.object(essais.time, "time", lambda plus=avance: vrai() + plus):
                self.assertIn(raison, essais.trouver(ident)["fin"])
        self.onglet("partie")
        self.assertEqual(essais.trouver(ident)["fin"], "")  # elle se recharge peut-être
        with mock.patch.object(essais.time, "time", lambda: vrai() + essais.PARTI + 1):
            self.assertIn("fermé", essais.trouver(ident)["fin"])
        self.onglet("arreter")
        self.assertEqual(essais.trouver(ident)["fin"], essais.ARRET)

    def test_un_toucher_de_plus_remplace_le_premier(self):
        self.tache("ma-tache")
        premier = self.accorder()
        second = self.accorder()
        self.assertEqual((essais.trouver(premier)["fin"], essais.de("ma-tache")["id"]), ("remplacé par un test plus récent", second))

    def test_un_apercu_qui_echoue_se_dit_et_ne_repart_pas_seul(self):
        sha = self.tache("ma-tache")
        depart = dict(re.findall(r'data-(id|depart)="([^"]+)"', self.toucher()[1]))
        self.assertEqual(self.page("partir", {**depart, "depart": "faux"})[0], 409)
        self.assertEqual(self.page("partir", depart)[0], 202)
        self.servir(sha, "echec", message="le port est pris")
        code, dit = self.page("partir", depart)
        self.assertEqual((code, dit["erreur"]), (409, "l'aperçu n'a pas pu se préparer : le port est pris"))
        self.assertEqual(self.page("partir", depart)[0], 409)

    def test_sur_main_le_toucher_sert_la_tache_qui_l_a_demande(self):
        self.tache("ma-tache")
        essais.demander("ma-tache", visee.de_main())
        self.assertEqual([(x["tache"], x["main"]) for x in self.ask("GET", "tester/etat")[1]["demandes"]], [("ma-tache", True)])
        ident = self.accorder("main=1", vue="main")
        self.assertEqual((essais.trouver(ident)["tache"], essais.trouver(ident)["vues"], self.apercus), ("ma-tache", {"main": "main"}, []))
        self.assertEqual(essais.publics()["demandes"], [])
        essais.arreter(ident)
        self.assertEqual(essais.trouver(self.accorder("main=1", vue="main"))["tache"], "")  # personne n'attendait : il n'est prêté à aucune tâche

    def test_la_page_ne_recoit_aucune_empreinte(self):
        self.tache("ma-tache")
        self.accorder()
        self.assertEqual(set(self.ask("GET", "tester/etat")[1]["essais"][0]), {"id", "tache", "version", "main", "etat", "jusqu", "fin", "maj", "occupe"})
        with open(f"{essais.dossier()}/etat.json", encoding="utf-8") as f:
            self.assertNotIn(self.jeton, f.read())


class Travail(Tests):
    def test_un_texte_saisi_passe_sans_toucher_le_disque(self):
        self.tache("ma-tache")
        ident = self.accorder()
        suite = [{"sorte": "saisir", "ou": "#a", "texte": "phrase-secrète", "remplacer": False}, {"sorte": "saisir", "ou": "#b", "texte": "et-l-autre", "remplacer": False}]
        fil, _ = self.demande(ident, "jouer", {"suite": suite})
        while not essais.trouver(ident)["travail"]:
            time.sleep(0.01)
        lots = [x.path for x in os.scandir(essais.dossier()) if x.is_file()]
        for chemin in lots:
            with open(chemin, encoding="utf-8") as f:
                self.assertNotIn("phrase-secrète", f.read(), chemin)
        self.assertEqual([g["texte"] for g in self.onglet("suite")[1]["travail"]["suite"]], ["phrase-secrète", "et-l-autre"])
        self.onglet("rendu", {"n": 1, "erreur": "rien"})
        fil.join()
        self.assertEqual([x.name for x in os.scandir(essais.dossier()) if x.name.startswith(("boite", "rendu"))], [])

    def test_un_travail_ne_se_rend_qu_une_fois_et_pas_deux_a_la_fois(self):
        self.tache("ma-tache")
        ident = self.accorder()
        fil, rendu = self.demande(ident)
        self.assertEqual(self.onglet("suite")[1]["travail"]["sorte"], "voir")
        with self.assertRaisesRegex(RuntimeError, "déjà un travail"):
            essais.faire(ident, "voir", {}, 1)
        self.assertEqual([self.onglet("rendu", {"n": n})[0] for n in (7, 1, 1)], [409, 200, 409])
        fil.join()
        self.assertEqual(rendu[0]["tache"], "ma-tache")

    def test_arreter_rend_la_main_a_l_agent_et_le_dit(self):
        self.tache("ma-tache")
        ident = self.accorder()
        fil, rendu = self.demande(ident)
        self.onglet("suite")
        self.assertEqual(self.page("arreter", {"id": ident})[0], 200)
        fil.join()
        self.assertIsInstance(rendu[0], essais.Arrete)
        self.assertTrue(rendu[0].voulu)
        self.assertEqual(self.page("arreter", {"id": ident})[0], 409)

    def test_une_image_attendue_et_rien_d_autre(self):
        self.tache("ma-tache")
        ident = self.accorder()
        fil, _ = self.demande(ident)
        self.onglet("suite")
        envoyer = lambda octets, n=1: self.onglet("image", {"n": n, "octets": base64.b64encode(octets).decode()})[0]  # noqa: E731
        self.assertEqual([envoyer(b"<svg onload=x>"), envoyer(b"\xff\xd8\xff", 9), envoyer(b"\xff\xd8\xffphoto")], [409, 409, 200])
        self.assertEqual(self.onglet("image", {"n": 1, "octets": "é"})[0], 400)
        self.assertEqual(os.stat(essais.image(ident, 1)).st_mode & 0o777, 0o600)
        self.onglet("rendu", {"n": 1})
        fil.join()

    def test_la_place_est_bornee(self):
        for k in range(essais.FICHIERS + 5):
            essais.retenir("ma-tache", {"k": k})
        self.assertEqual(len([x for x in os.scandir(essais.dossier()) if x.name.startswith("resume-")]), essais.FICHIERS)
        with self.assertRaisesRegex(RuntimeError, "rien n'a encore été mesuré"):
            essais.dernier("une-autre")  # celui d'une tâche n'est pas à une autre


class Recevoir(Tests):
    ENVOI = {"conditions": APPAREIL, "mesure": {"duree": 900, "mesures": {"cadence": 58, "octets": -4, "lcp": 1, "inventee": 3}, "gestes": [{"etat": "fait", "cadence": "vite", "pire": 40, "longues": 1e99}],
             "erreurs": {"nombre": 1, "dites": [{"dit": "raté \x1b[31m https://dev.example.org/x?cle=SECRET qui@example.org"}]}, "reseau": {"requetes": 2, "octets": 10, "lentes": [{"chemin": "/clients/42?nom=SECRET", "duree": 9}], "types": {"script": 5, "x": 1}},
             "attentes": [{"a": 100, "duree": 80, "geste": 7, "causes": [{"nom": "f", "fichier": "https://dev.example.org/src/a.js?v=1", "duree": 70}]}], "memoire": {"avant": None, "apres": 12}}}  # fmt: skip

    def test_tout_est_refait(self):
        dit = recevoir.refaire(self.ENVOI)
        m = dit["mesure"]
        self.assertEqual((m["mesures"], "octets" in m["absents"]), ({"cadence": 58.0}, True))
        self.assertEqual((m["gestes"][0]["cadence"], m["gestes"][0]["longues"], m["gestes"][0]["pire"]), (None, None, 40.0))
        self.assertEqual((m["reseau"]["lentes"][0]["chemin"], m["reseau"]["types"]), ("/clients/:id", {"script": 5}))
        self.assertEqual((m["attentes"][0]["geste"], m["attentes"][0]["causes"][0]["fichier"]), (None, "src/a.js"))
        self.assertNotRegex(json.dumps(dit), "SECRET|u001b|qui@")
        self.assertEqual((m["profil"], m["sans_profil"]), (None, recevoir.SANS_PROFIL))

    def test_un_envoi_absurde_reste_lisible(self):
        for envoi in ({}, {"mesure": [], "vu": 3, "conditions": "x"}, {"mesure": {"gestes": "x", "attentes": [[]], "erreurs": [], "reseau": 1, "profil": {"noms": 1}}, "vu": {"a_toucher": {}, "carte": [], "image": []}, "chargement": {}}):
            dit = recevoir.refaire(envoi)
            b = {"source": "onglet", "version": "main", "conditions": dit["conditions"], "avertissements": [], "suite": [], "image": "", **{k: dit[k] for k in ("chargement", "mesure", "vu", "erreur", "coupe")}}
            self.assertTrue(resume.en_clair(b))

    def test_une_image_noire_ou_incomplete_est_dite(self):
        vu = {"image": {"fait": True, "interface": False, "raison": "ce navigateur n'exporte pas", "unie": True, "manques": {"images": 2}, "surfaces": [{"largeur": 300, "hauteur": 200, "etat": "unie"}]}}
        dit = "\n".join(resume.image(recevoir.regard(vu), "/x.jpg"))
        for mot in ("TOUTE D'UNE COULEUR", "300 × 200 d'une seule couleur, donc sans doute PAS lue", "sans l'interface", "2 image(s) d'un autre site"):
            self.assertIn(mot, dit)
        vu["image"]["fait"] = False
        self.assertIn("ABSENTE", resume.image(recevoir.regard(vu), "/x.jpg")[0])


class Commande(Tests):
    def test_elle_attend_dit_quoi_demander_puis_rend_la_main(self):
        self.tache("ma-tache")
        code, sortie, dits = self.agent("--attendre", "1", "toucher", "#jouer")
        self.assertEqual((code, sortie), (3, ""))
        self.assertIn("la fiche de « ma-tache », « Détails »", dits[0])
        self.assertIn(reglages.ORIGIN, dits[0])
        self.assertIn("ne relance pas en boucle", dits[-1])
        self.assertEqual(essais.publics()["demandes"], [])

    def test_ce_qui_ne_va_pas_se_dit_avant_de_demander_quoi_que_ce_soit(self):
        self.tache("ma-tache")
        cas = ((2, ("courir", "#x")), (2, ("--page", "https://example.org/", "voir")), (2, ("--page", "/__vue/main", "voir")), (2, ("detail", "couleurs")), (1, ("detail",)), (0, ("etat",)), (0, ("arreter",)))
        with mock.patch.object(essais, "demander", side_effect=AssertionError("rien ne doit se demander")):
            self.assertEqual([self.agent(*argv)[0] for _, argv in cas], [c for c, _ in cas])
            with mock.patch.object(reglages, "LAB", False):
                self.assertEqual(self.agent("voir")[0], 1)
            self.commiter(self.dans, "pas poussé")
            self.assertIn("git push", self.agent("voir")[2][-1])

    def test_un_commit_de_plus_demande_un_nouvel_accord(self):
        self.tache("ma-tache")
        self.accorder()
        vieux = essais.de("ma-tache")
        tache = self.tache_ici()
        with open(f"{self.dans}/page.html", "a", encoding="utf-8") as f:
            f.write("en cours\n")
        vise, avertis = commande._visee(tache, vieux, False)
        self.assertEqual((commande._convient(vieux, vise), len(avertis)), (True, 1))  # pas commité : on s'en sert, et on le dit
        self.commiter(self.dans, "un de plus")
        with self.assertRaisesRegex(RuntimeError, "n'est pas poussé"):
            commande._visee(tache, vieux, False)

    def test_une_machine_accordee_passe_devant_sauf_si_l_onglet_est_ouvert(self):
        self.tache("ma-tache")
        with mock.patch.object(machine, "prete", lambda: "m1"):
            self.assertEqual(commande._source("ma-tache"), "m1")
            self.accorder()
            self.assertEqual(commande._source("ma-tache"), "")

