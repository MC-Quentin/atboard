"""La page : qui agit, sur quelle origine, et ce que le service refuse.

    python3 -m unittest discover -s tests -t .
"""

import glob
import json
import os
import re
import shutil
import socket
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
from unittest import mock

from atboard import conversations
from atboard.apercu import etat
from atboard.socle import commun, declaration, depot, modules, reglages
from atboard.versions import acces, apercus, donnees, echanges, fusion, installation, lancer, page, service
from tests import OUTIL, lire, lire_page
from tests.aides import TETE, UnixConnection


class Apercu(unittest.TestCase):
    PRET = {"etat": "pret", "sha": TETE, "adresse": "12.34.56"}

    def choose(self, state, sha=TETE, proprietaire=True):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(apercus.rendu, "OUVERTS", f"{tmp}/o.json"), \
                mock.patch.object(etat, "constater", return_value=state), mock.patch.object(modules, "capacites", lambda: frozenset({"apercu"})):  # fmt: skip
            cookie, err = apercus.choose_preview(sha, proprietaire)
            return cookie, err, apercus.previews_opened()

    def test_le_commit_du_bouton_et_lui_seul(self):
        cookie, err, opened = self.choose(self.PRET)
        self.assertEqual(reglages.TEMOIN_VUE, "__Host-atboard_vue")  # le préfixe de l'installation ; `__Host-` : cet hôte seul, en HTTPS
        self.assertTrue(cookie.startswith(f"{reglages.TEMOIN_VUE}=apercu.12.34.56; Path=/; ") and "Domain" not in cookie and "HttpOnly" in cookie)
        self.assertIsNone(err)
        self.assertIn(TETE, opened)
        for sha in ("b" * 40, "", TETE[:12]):
            cookie, err, opened = self.choose(self.PRET, sha=sha)
            self.assertIsNone(cookie)
            self.assertIn("remplacé", err)
            self.assertEqual(opened, {})

    def test_compte_comme_ouvert_seulement_pret_et_par_le_proprietaire(self):
        self.assertEqual(self.choose(self.PRET, proprietaire=False)[2], {})
        cookie, _, opened = self.choose({**self.PRET, "etat": "echec", "servi": True})  # « Ouvrir quand même »
        self.assertIsNotNone(cookie)
        self.assertEqual(opened, {})

    def test_pas_pret_ou_sans_adresse(self):
        for change in ({"etat": "preparation"}, {"etat": "arrete"}, {"etat": "echec"}, {"adresse": None}, {"adresse": "1.2.3; x=y"}):
            self.assertIsNone(self.choose({**self.PRET, **change})[0])

    def lances(self, capacites):
        """Ce que les routes d'aperçu lancent, selon que le projet a branché de quoi servir un commit ou non."""
        lances = []
        with mock.patch.object(modules, "capacites", lambda: frozenset(capacites)), mock.patch.object(etat, "constater", return_value=self.PRET), \
                mock.patch.object(lancer, "run_atboard", side_effect=lambda *a, **k: (lances.append(a), (0, "", ""))[1]), \
                mock.patch.object(depot, "has_commit", return_value=True), mock.patch.object(depot, "git", return_value=TETE):  # fmt: skip
            return apercus.constater(), apercus.choose_preview("b" * 40, True), apercus.start_preview(TETE[:12]), apercus.stop_preview(), lances

    def test_sans_module_qui_en_serve_il_n_y_a_pas_d_apercu(self):
        vu, choisi, lance, _, lances = self.lances(())
        self.assertEqual(vu, {"etat": "aucun"})  # quoi qu'il reste d'écrit dans le fichier d'état
        self.assertEqual((choisi, lance), ((None, apercus.SANS), (None, apercus.SANS)))
        self.assertEqual(lances, [])  # ni préparé, ni éteint : la commande `atboard apercu` n'existe pas ici

    def test_avec_lui_la_page_passe_par_sa_commande(self):
        vu, choisi, lance, _, lances = self.lances(("apercu",))
        self.assertEqual((vu, choisi[1], lance), (self.PRET, "cet aperçu a été remplacé", (TETE, None)))
        self.assertEqual(lances, [("apercu", TETE, "--detache"), ("apercu", "stop")])


class Origines(unittest.TestCase):
    """La page et l'app à deux origines : le service et la page disent la même chose (nginx : les tests de l'installation)."""

    def test_l_app_a_son_origine_et_la_page_la_tient_de_l_installation(self):
        self.assertEqual((reglages.ORIGIN, reglages.APP_SERVIE), ("https://dev.example.org", "https://dev.example.org:8443"))
        with mock.patch.dict(page._lue, signature=None):
            servi = page.contenu()[1]["js/installation.js"].decode()
        self.assertIn(f'"app": "{reglages.APP_SERVIE}"', servi)
        self.assertNotIn(reglages.APP_ORIGIN, lire_page().replace(lire("page/js/installation.js"), ""))  # écrite nulle part ailleurs

    def test_se_connecter_et_se_deconnecter_passent_par_la_porte_de_la_page(self):
        """Les deux adresses du service (versions/acces.py) que la page connaît ; ce qu'elles font : tests/test_acces.py."""
        texte = lire_page()
        self.assertTrue(acces.CONNEXION in texte and acces.DECONNEXION in texte and "Session expirée" in texte)
        self.assertNotIn("Session requise", texte)

    def test_les_ecrans_ou_l_on_n_entre_pas_ne_se_confondent_pas(self):
        """Les pages que nginx sert lui-même sont lisibles sans session, parfois par tout Internet : pas un mot du réseau privé
        ni du DNS, et jamais « Session expirée », le mot de la page pour qui est du bon côté mais sans session."""
        servies = sorted(glob.glob(f"{OUTIL}/installation/pages/*.html"))
        self.assertTrue(servies)
        for chemin in servies:
            ecran = lire(os.path.relpath(chemin, OUTIL))
            for mot in ("tailscale", "tailnet", "dns", "vpn", "réseau"):
                self.assertNotIn(mot, ecran.lower(), chemin)
            self.assertNotIn("Session expirée", ecran, chemin)
        texte = lire_page()
        self.assertNotIn("tailscale", texte.lower())  # ni à l'écran ni ailleurs dans la page
        self.assertNotIn("Session introuvable", texte)


class LaPageServie(unittest.TestCase):
    """`js/installation.js` : ce que dit l'installation (socle/declaration.py), pas le fichier du dépôt."""

    def test_le_module_de_l_installation_vient_des_reglages_et_compte_dans_l_empreinte(self):
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copytree(f"{OUTIL}/page", f"{tmp}/page")
            with open(f"{tmp}/page/js/installation.js", "w", encoding="utf-8") as f:
                f.write("export const INSTALLATION = { projet: 'celui du dépôt' };\n")
            with mock.patch.object(page, "DOSSIER", f"{tmp}/page"), mock.patch.dict(page._lue, signature=None):
                empreinte, fichiers = page.contenu()
                self.assertEqual(fichiers["js/installation.js"].decode(), declaration.module_js())
                corps, genre, garde = page.fichier(f"{page.ROUTE}{empreinte}/js/installation.js")
                self.assertEqual((corps.decode(), genre, "immutable" in garde), (declaration.module_js(), "text/javascript; charset=utf-8", True))
                with mock.patch.object(reglages, "PROJET", "Un autre projet"):  # un réglage change : le navigateur redemande tout
                    autre, fichiers = page.contenu()
                    self.assertNotEqual(autre, empreinte)
                    self.assertIn('"projet": "Un autre projet"', fichiers["js/installation.js"].decode())
                with mock.patch.object(modules, "capacites", lambda: frozenset({"apercu"})):  # un module branché aussi
                    self.assertNotEqual(page.contenu()[0], empreinte)
                self.assertEqual(page.contenu()[0], empreinte)
                os.remove(f"{tmp}/page/js/installation.js")  # absent du dépôt, il est servi quand même, et rien n'a changé
                self.assertEqual((page.contenu()[0], page.contenu()[1]["js/installation.js"].decode()), (empreinte, declaration.module_js()))

    def test_a_l_essai_il_dit_l_adresse_de_l_app_a_l_essai(self):
        with mock.patch.object(reglages, "APP_SERVIE", "https://dev.example.org:9474"), mock.patch.dict(page._lue, signature=None):
            self.assertIn('"app": "https://dev.example.org:9474"', page.contenu()[1]["js/installation.js"].decode())
        with mock.patch.object(reglages, "APP_MAIN", ""), mock.patch.dict(page._lue, signature=None):  # pas d'app : rien à ouvrir
            self.assertIn('"app": ""', page.contenu()[1]["js/installation.js"].decode())


class AvecService(unittest.TestCase):
    """Le service sur une socket à lui, en accès délégué : le serveur du projet y est joué par COMPTES (un rôle est exigé
    pour entrer : le propriétaire et un autre compte l'ont, « membre » non)."""

    COMPTES = {"proprietaire-0123456789": ("ok", "id-proprietaire"), "autre-admis-0123456789": ("ok", "id-autre"),
               "membre-0123456789abc": ("forbidden", None)}  # fmt: skip

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.calls = []
        for module, name, value in (
            (acces, "ask_project", lambda token: self.COMPTES.get(token, ("anonymous", None))),
            (reglages, "ACCES_MODE", "delegue"), (reglages, "ACCES_TEMOIN", "sid"), (reglages, "ACCES_ROLE", "admis"), (reglages, "PROPRIETAIRE", "id-proprietaire"),
            (echanges, "launch_task", lambda *a, fichiers=(), cle="", brouillon="": (self.calls.append(("tache", *a, *([fichiers, cle] if cle else []))), ({"tache": "route", "titre": "Corrige"}, None))[1]),
            (echanges, "write_to_task", lambda *a, fichiers=(), compte="": (self.calls.append(("ecrire", *a, *([fichiers] if fichiers else []), *([compte] if compte else []))), ("envoye", None))[1]),
            (echanges, "answer", lambda *a: (self.calls.append(("repondre", *a)), (None, "déjà répondue ailleurs, rien n'a été changé") if a[1] == "vieille" else ({"etat": "repondue", "mot_pas_parti": None}, None))[1]),
            (echanges, "interrupt", lambda *a: (self.calls.append(("interrompre", *a)), ("agent", None) if a[0] == "route" else (None, "l'agent ne travaille plus"))[1]),
            (echanges, "read_subagent", lambda *a: (self.calls.append(("sous-agent", *a)), {"id": a[1]} if a[1] == "a1" else None)[1]),
            (echanges, "read_actions", lambda *a: (self.calls.append(("actions", *a)), {"actions": []} if a[1] == "fin" else None)[1]),
            (fusion, "merge_pr", lambda *a: (self.calls.append(("fusionner", *a)), ({"conversation": "close", "installation": None}, None))[1]),
            (installation, "demander", lambda *a: self.calls.append(("installer", *a))),
            (echanges, "read_conversation", lambda name: (self.calls.append(("conversation", name)), {"tache": name} if name == "route" else None)[1]),
            (commun, "dire", lambda *_: None),
            (service.version, "constater", lambda: {"etat": "inconnu"}),  # la version installée de l'outil : celle de la machine, pas le sujet
            (apercus, "choose_preview", lambda *a: (self.calls.append(("choisir", *a)), (f"{reglages.TEMOIN_VUE}=apercu.1.2.3", None))[1]),
        ):
            patch = mock.patch.object(module, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.path = f"{self.tmp.name}/page.sock"
        with mock.patch.object(shutil, "chown"):
            self.server = service.serveur.ServeurUnix(self.path, service.Handler)
        threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()  # l'arrêter n'attend pas une demi-seconde
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def demander(self, method, chemin, token="proprietaire-0123456789", body=None, **headers):
        conn = UnixConnection(self.path)
        conn.request(method, chemin, body=body, headers={"Cookie": f"{reglages.TEMOIN_VUE}=main; sid={token}", **headers})
        res = conn.getresponse()
        data = json.loads(res.read())
        res.close()  # la socket appartient à la réponse dès que le serveur ferme la connexion
        conn.close()
        return res.status, data

    def ask(self, method, route, token="proprietaire-0123456789", body=None, **headers):
        return self.demander(method, f"/__versions/{route}", token, body, **headers)

    def post(self, route, data, token="proprietaire-0123456789", origin=reglages.ORIGIN):
        return self.ask("POST", route, token, json.dumps(data), **({"Origin": origin} if origin else {}))[0]


class Acces(AvecService):
    """Les actions, par la socket : origine, session, compte. Aucune n'est réellement exécutée."""

    def test_la_socket_est_reservee(self):
        self.assertEqual(os.stat(self.path).st_mode & 0o777, 0o660)

    def test_l_origine_d_un_apercu_est_refusee(self):
        self.assertEqual((reglages.ORIGIN, reglages.APP_ORIGIN), ("https://dev.example.org", "https://dev.example.org:8443"))
        for origin in (reglages.APP_ORIGIN, "https://example.org", "null", None):
            for route in ("tache", "ecrire", "repondre", "interrompre", "veille", "fusionner", "installer", "compte", "projet", "poser", "terminer", "classer", "choisir", "voir", "arreter"):
                self.assertEqual(self.post(route, {}, origin=origin), 403)
        self.assertEqual(self.calls, [])

    def test_le_compte_du_proprietaire_seulement(self):
        for token, status in (("autre-admis-0123456789", 403), ("membre-0123456789abc", 403), ("inconnu-0123456789", 401)):
            for route in ("tache", "ecrire", "repondre", "interrompre", "veille", "fusionner", "installer", "compte", "projet", "poser", "terminer", "classer"):
                self.assertEqual(self.post(route, {}, token=token), status)
        with mock.patch.object(reglages, "PROPRIETAIRE", ""):
            self.assertEqual(self.post("fusionner", {"pr": 7}), 403)
        self.assertEqual(self.calls, [])

    def test_un_faux_jeton_pose_a_cote_ne_bloque_pas(self):
        self.assertEqual(acces.verdict_for("sid=faux-0123456789abcdef; sid=proprietaire-0123456789"), ("ok", "id-proprietaire"))
        self.assertEqual(acces.verdict_for("sid=faux-0123456789abcdef"), ("anonymous", None))
        self.assertEqual(acces.verdict_for(""), ("anonymous", None))
        faux = "; ".join(f"sid=faux-0123456789abcd{i}" for i in range(6))  # chemins plus longs : envoyés avant
        self.assertEqual(acces.verdict_for(f"{faux}; sid=proprietaire-0123456789; sid=faux-apres-0123456789")[0], "ok")
        self.assertEqual(acces.verdict_for("x=" + "y" * 9000 + "; sid=proprietaire-0123456789")[0], "ok")

    def test_choisir_un_apercu(self):
        self.assertEqual(self.post("choisir", {"sha": TETE}, token="membre-0123456789abc"), 403)
        self.assertEqual(self.post("choisir", {"sha": TETE}, token="autre-admis-0123456789"), 200)
        self.assertEqual(self.post("choisir", {"sha": TETE}), 200)
        self.assertEqual(self.calls, [("choisir", TETE, False), ("choisir", TETE, True)])

    def test_preparer_ou_eteindre_l_apercu_quand_tout_compte_du_projet_entre(self):
        """Un rôle exigé : ceux qui entrent ont été choisis, ils préparent et éteignent l'aperçu qu'ils regardent. Sans rôle,
        tout compte connecté du projet entre : il consulte et choisit ce qu'il regarde, mais ne fait pas travailler la machine."""
        lances, autre = [], "autre-admis-0123456789"
        with mock.patch.object(lancer, "run_atboard", side_effect=lambda *a, **k: (lances.append(a), (0, "", ""))[1]), \
                mock.patch.object(modules, "capacites", lambda: frozenset({"apercu"})), mock.patch.object(depot, "has_commit", return_value=True), \
                mock.patch.object(depot, "git", return_value=TETE):  # fmt: skip
            self.assertEqual([self.post("voir", {"cible": TETE}, autre), self.post("arreter", {}, autre)], [202, 200])
            with mock.patch.object(reglages, "ACCES_ROLE", ""):
                self.assertEqual([self.post("voir", {"cible": TETE}, autre), self.post("arreter", {}, autre), self.post("choisir", {"sha": TETE}, autre)], [403, 403, 200])
                self.assertEqual([self.post("voir", {"cible": TETE}), self.post("arreter", {})], [202, 200])  # le propriétaire, toujours
        self.assertEqual(lances, [("apercu", TETE, "--detache"), ("apercu", "stop")] * 2)

    def test_la_conversation_est_au_proprietaire_seul(self):
        for token, status in (("autre-admis-0123456789", 403), ("membre-0123456789abc", 403), ("inconnu-0123456789", 401)):
            self.assertEqual(self.ask("GET", "conversation/route", token)[0], status)
        with mock.patch.object(reglages, "PROPRIETAIRE", ""):
            self.assertEqual(self.ask("GET", "conversation/route")[0], 403)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.ask("GET", "conversation/route"), (200, {"tache": "route"}))
        self.assertEqual(self.ask("GET", "conversation/autre")[0], 404)
        with mock.patch.object(echanges, "read_conversation", side_effect=ValueError("mot du propriétaire")):
            self.assertEqual(self.ask("GET", "conversation/route"), (500, {"erreur": "conversation illisible"}))

    def test_un_autre_compte_ne_lit_pas_la_conversation_dans_les_donnees(self):
        conversation = {"etat": "attend", "question": "Je pousse ?", "extrait": "Fini.", "attentes": [{"genre": "autorisation", "extrait": "rm -rf build"}], "nb_sous_agents": 2}
        a_lui = dict.fromkeys(("points", "publication", "chantiers", "discussions", "finies", "tests"), {})  # ses tâches, ses machines
        body = json.dumps({**a_lui, "branches": [{"tache": {"titre": "Ma demande", "conversation": conversation}, "pr": {"tests": {}, "verifications": []}}, {"tache": {"conversation": None}}, {"tache": None}]}).encode()
        with mock.patch.object(donnees, "data_payload", return_value=body), mock.patch.object(etat, "constater", return_value={}):
            data = self.ask("GET", "donnees")[1]
            self.assertEqual((data["moi"]["proprietaire"], data["branches"][0]["tache"]["conversation"]), (True, conversation))
            data = self.ask("GET", "donnees", "autre-admis-0123456789")[1]
            self.assertEqual((data["moi"]["proprietaire"], a_lui.keys() & data.keys()), (False, set()))
            self.assertEqual(data["branches"][0], {"tache": {"conversation": {"etat": "attend"}}, "pr": {}})

    def test_ce_que_fait_l_agent_n_est_qu_au_proprietaire(self):
        for route in ("conversation/route/a1", "actions/route/fin", "actions/route/fin/a1"):
            self.assertEqual(self.ask("GET", route, "autre-admis-0123456789")[0], 403)
            self.assertEqual(self.ask("GET", route, "inconnu-0123456789")[0], 401)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.ask("GET", "conversation/route/a1"), (200, {"id": "a1"}))
        self.assertEqual(self.ask("GET", "conversation/route/a9")[0], 404)
        self.assertEqual(self.ask("GET", "actions/route/fin/a1"), (200, {"actions": []}))
        self.assertEqual(self.ask("GET", "actions/route/m1")[0], 404)
        self.assertEqual(self.calls, [("sous-agent", "route", "a1"), ("sous-agent", "route", "a9"), ("actions", "route", "fin", "a1"), ("actions", "route", "m1", "")])

    def test_arreter_l_agent(self):
        self.assertEqual(self.ask("POST", "interrompre", body=json.dumps({"tache": "route"}), Origin=reglages.ORIGIN), (200, {"etat": "agent"}))
        self.assertEqual(self.ask("POST", "interrompre", body="{}", Origin=reglages.ORIGIN), (409, {"erreur": "l'agent ne travaille plus"}))

    def test_repondre_a_une_demande(self):
        vise = {"tache": "route", "id": "0123456789abcdef", "empreinte": "e" * 64}
        self.assertEqual(self.post("repondre", {**vise, "decision": "oui", "mot": "vas-y", "reponses_de_trop": 1}), 200)
        self.assertEqual(self.post("repondre", {**vise, "reponses": [{"choix": [1], "autre": ""}], "decision": "oui"}), 200)  # une question ne s'autorise pas
        self.assertEqual(self.ask("POST", "repondre", body=json.dumps({**vise, "id": "vieille", "decision": "non"}), Origin=reglages.ORIGIN),
                         (409, {"erreur": "déjà répondue ailleurs, rien n'a été changé"}))  # fmt: skip
        self.assertEqual(self.post("repondre", {}), 200)  # rien de visé : `answer` refuse, voir test_echanges
        self.assertEqual(self.calls, [("repondre", "route", vise["id"], vise["empreinte"], {"decision": "oui", "mot": "vas-y"}),
                                      ("repondre", "route", vise["id"], vise["empreinte"], {"reponses": [{"choix": [1], "autre": ""}]}),
                                      ("repondre", "route", "vieille", vise["empreinte"], {"decision": "non", "mot": ""}),
                                      ("repondre", "", "", "", {"decision": None, "mot": ""})])  # fmt: skip

    def joindre(self, place, corps, token="proprietaire-0123456789", origin=reglages.ORIGIN, nom=""):
        return self.ask("POST", f"joindre/{place}", token, body=corps, Origin=origin, **({"X-atboard-Nom": urllib.parse.quote(nom)} if nom else {}))

    def telecharger(self, chemin, **headers):
        conn = UnixConnection(self.path)
        conn.request("GET", f"/__versions/{chemin}", headers={"Cookie": "sid=proprietaire-0123456789", **headers})
        res = conn.getresponse()
        corps = res.read()
        res.close()
        conn.close()
        return res, corps

    def dossiers(self):
        for nom in ("JOINTES", "BROUILLONS"):
            patch = mock.patch.object(reglages, nom, f"{self.tmp.name}/{nom.lower()}")
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch.object(echanges, "task_path", lambda nom: "/wt/route" if nom == "route" else None)
        patch.start()
        self.addCleanup(patch.stop)

    def test_un_fichier_se_joint_et_se_relit_par_le_proprietaire_seul(self):
        self.dossiers()
        image, profil = b"\xff\xd8\xff" + b"x" * 64, b"\x1f\x8b" + os.urandom(3 << 20)
        for refus in ({"token": "autre-admis-0123456789"}, {"token": "membre-0123456789abc"}, {"origin": reglages.APP_ORIGIN}, {"origin": "null"}):
            self.assertEqual(self.joindre("route", profil, **refus)[0], 403)
        self.assertEqual(self.joindre("route", image, token="inconnu-0123456789")[0], 401)
        self.assertEqual(self.joindre("absente", image), (400, {"erreur": "tâche inconnue"}))
        self.assertEqual(os.listdir(self.tmp.name), ["page.sock"])  # refusé, rien n'a touché le disque
        for place in ("route", "~"):
            code, dit = self.joindre(place, image)
            self.assertEqual((code, dit["image"]), (200, dit["nom"]))  # `image` : une page ouverte avant l'installation
            res, corps = self.telecharger(f"jointe/{place}/{dit['nom']}")
            self.assertEqual((res.status, corps, res.getheader("Content-Type"), res.getheader("Content-Disposition")), (200, image, "image/jpeg", None))
            self.assertEqual(self.ask("GET", f"jointe/{place}/{dit['nom']}", "autre-admis-0123456789")[0], 403)
        dit = self.joindre("route", profil, nom="Profil d'été.json.gz")[1]
        res, corps = self.telecharger(f"jointe/route/{dit['nom']}")
        self.assertEqual((res.status, corps == profil, res.getheader("Content-Type"), res.getheader("X-Content-Type-Options")), (200, True, "application/octet-stream", "nosniff"))
        self.assertEqual(res.getheader("Content-Disposition"), "attachment; filename*=UTF-8''Profil%20d%27%C3%A9t%C3%A9.json.gz")
        self.assertIn("sandbox", res.getheader("Content-Security-Policy"))
        self.assertEqual(self.telecharger(f"jointe/route/{dit['nom']}", **{"If-None-Match": res.getheader("ETag")})[0].status, 304)
        self.assertEqual(self.ask("GET", "jointe/route/0123456789abcdef.gz")[0], 404)

    def test_une_page_n_est_jamais_montree_par_le_navigateur(self):
        self.dossiers()
        dit = self.joindre("route", b"<script>alert(1)</script>", nom="page.html")[1]
        res, _ = self.telecharger(f"jointe/route/{dit['nom']}")
        self.assertEqual((res.getheader("Content-Type"), res.getheader("Content-Disposition")), ("application/octet-stream", "attachment; filename*=UTF-8''page.html"))

    def test_un_fichier_refuse_est_lu_et_le_service_repond_encore(self):
        self.dossiers()
        self.assertEqual(self.joindre("route", b"\0" * (5 << 20), nom="x.bin")[1]["erreur"], conversations.jointes.SORTES)
        self.assertEqual(self.joindre("route", b"x" * (conversations.OCTETS_FICHIER + 1)), (400, {"erreur": "25 Mo au plus"}))
        self.assertEqual(self.ask("POST", "joindre/route", Origin=reglages.ORIGIN, **{"Content-Length": "beaucoup"})[0], 400)
        self.assertEqual(self.joindre("route", b"12:00 ok", nom="a.log")[0], 200)

    def test_les_brouillons_ne_sont_qu_au_proprietaire(self):
        self.dossiers()
        garde = {"id": "0123456789abcdef", "version": 0, "texte": "Ma demande", "titre": "", "compte": reglages.COMPTE_DEFAUT, "reglages": {}, "fichiers": []}
        for token, code in (("autre-admis-0123456789", 403), ("membre-0123456789abc", 403), ("inconnu-0123456789", 401)):
            self.assertEqual([self.post("brouillon", garde, token), self.post("brouillon-retirer", garde, token), self.ask("GET", "brouillons", token)[0]], [code] * 3)
        self.assertEqual(self.post("brouillon", garde, origin=reglages.APP_ORIGIN), 403)
        self.assertEqual(self.ask("GET", "brouillons"), (200, {"brouillons": []}))
        self.assertEqual(self.post("brouillon", garde), 200)
        ici = self.ask("GET", "brouillons")[1]["brouillons"]
        self.assertEqual([b["texte"] for b in ici], ["Ma demande"])
        code, dit = self.ask("POST", "brouillon", body=json.dumps({**garde, "texte": "Autre"}), Origin=reglages.ORIGIN)
        self.assertEqual((code, dit["brouillon"]["texte"]), (409, "Ma demande"))  # un autre appareil l'avait déjà écrit
        self.assertEqual(self.post("brouillon", {**garde, "texte": 7}), 400)
        self.assertEqual(self.post("brouillon-retirer", garde), 409)  # vu avant d'être gardé, il a une version : il reste
        self.assertEqual(self.post("brouillon-retirer", {**garde, "version": ici[0]["version"]}), 200)
        self.assertEqual(self.ask("GET", "brouillons")[1], {"brouillons": []})
        with mock.patch.object(donnees, "data_payload", return_value=b'{"branches": []}'), mock.patch.object(etat, "constater", return_value={}):
            self.assertNotIn("brouillon", json.dumps(self.ask("GET", "donnees")[1]))

    def test_les_commandes_d_une_tache_sont_au_proprietaire(self):
        with mock.patch.object(echanges, "task_commands", lambda nom: [{"nom": "compact", "description": "Résumer"}]):
            self.assertEqual(self.ask("GET", "commandes/route"), (200, {"commandes": [{"nom": "compact", "description": "Résumer"}]}))
            self.assertEqual(self.ask("GET", "commandes/route", "autre-admis-0123456789")[0], 403)

    def test_ecrire_dit_ou_le_message_est_parti(self):
        body = json.dumps({"tache": "route", "message": "é" * 12000}, ensure_ascii=False).encode()
        code, dit = self.ask("POST", "ecrire", body=body, Origin=reglages.ORIGIN)
        self.assertEqual((code, dit["etat"]), (202, "envoye"))
        self.assertAlmostEqual(dit.pop("t"), time.time(), delta=5)  # l'heure d'ici : la page y compare celle des réponses
        self.assertEqual(dit, {"etat": "envoye"})
        self.assertEqual(self.calls, [("ecrire", "route", "é" * 12000, "", "")])
        self.post("ecrire", {"tache": "route", "message": "go", "modele": "fable", "effort": "max"})
        self.assertEqual(self.calls[1], ("ecrire", "route", "go", "fable", "max"))
        self.post("tache", {"consigne": "corrige", "effort": "max"})
        self.assertEqual(self.calls[2], ("tache", "corrige", reglages.COMPTE_DEFAUT, "", "", "max"))  # sans choix : le premier compte
        for cle in ("fichiers", "images"):  # la seconde : une page restée ouverte depuis la version d'avant
            self.post("ecrire", {"tache": "route", "message": "", cle: ["0123456789abcdef.jpg", 7, "b.gz"]})
            self.assertEqual(self.calls[-1][1:], ("route", "", "", "", ["0123456789abcdef.jpg", "b.gz"]))  # des noms seulement
        code, dit = self.ask("POST", "tache", body=json.dumps({"consigne": "corrige", "fichiers": ["b.gz"], "cle": "c1"}), Origin=reglages.ORIGIN)
        self.assertEqual((code, dit["tache"], dit["titre"]), (202, "route", "Corrige"))  # la page suit cette tâche
        self.assertEqual(self.calls[-1], ("tache", "corrige", reglages.COMPTE_DEFAUT, "", "", "", ["b.gz"], "c1"))
        with mock.patch.object(echanges, "write_to_task", return_value=(None, "refus")):
            self.assertEqual(self.ask("POST", "ecrire", body=body, Origin=reglages.ORIGIN), (400, {"erreur": "refus"}))
        with mock.patch.object(echanges, "write_to_task", return_value=("non_regle", "pas réglé")):  # la page propose d'envoyer sans changer
            self.assertEqual(self.ask("POST", "ecrire", body=body, Origin=reglages.ORIGIN), (400, {"erreur": "pas réglé", "sans_reglage": True}))

    def test_la_page_et_ses_fichiers_se_lisent_sans_session_et_rien_de_plus(self):
        conn = UnixConnection(self.path)
        conn.request("GET", "/")
        html = conn.getresponse().read().decode()
        conn.close()
        adresse = re.search(r'src="([^"]+/js/main\.js)"', html)[1]
        for chemin, attendu in ((adresse, 200), (adresse.replace("main", "absent"), 404), ("/__versions/donnees", 401)):
            conn = UnixConnection(self.path)
            conn.request("GET", chemin)
            res = conn.getresponse()
            self.assertEqual(res.status, attendu, chemin)
            if attendu == 200:
                self.assertEqual((res.getheader("Content-Type"), "immutable" in res.getheader("Cache-Control")), ("text/javascript; charset=utf-8", True))
            res.read()
            conn.close()

    def test_un_corps_trop_long_se_refuse_entier(self):
        for size in (service.MAX_BODY + 1, 1 << 20):
            body = json.dumps({"tache": "route", "message": "x" * size})
            self.assertEqual(self.ask("POST", "ecrire", body=body, Origin=reglages.ORIGIN), (413, {"erreur": "message trop long"}))
        for length in ("-1", "beaucoup"):
            self.assertEqual(self.ask("POST", "ecrire", Origin=reglages.ORIGIN, **{"Content-Length": length})[0], 400)
        self.assertEqual(self.calls, [])

    def test_un_appareil_qui_coupe_ne_laisse_aucune_trace(self):
        erreurs, demandee, parti, fils = [], threading.Event(), threading.Event(), []

        def lentes():  # la requête est en cours quand l'appareil s'en va
            fils.append(threading.current_thread())
            demandee.set()
            parti.wait(5)
            return json.dumps({"branches": [], "gros": "x" * (4 << 20)}).encode()

        with mock.patch.object(self.server, "handle_error", lambda *a: erreurs.append(sys.exc_info()[1])), \
                mock.patch.object(donnees, "data_payload", lentes), mock.patch.object(etat, "constater", return_value={}), \
                mock.patch.object(commun, "dire", erreurs.append):  # fmt: skip
            client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            client.connect(self.path)
            client.sendall(b"GET /__versions/donnees HTTP/1.1\r\nHost: x\r\nCookie: sid=proprietaire-0123456789\r\n\r\n")
            self.assertTrue(demandee.wait(5))
            client.close()
            parti.set()
            fils[0].join(5)
            self.assertFalse(fils[0].is_alive())
            self.assertEqual(self.ask("GET", "etat")[0], 200)  # le service répond toujours
        self.assertEqual(erreurs, [])

    def test_la_fusion_transmet_la_tete_confirmee(self):
        merge = json.dumps({"pr": 7, "tete": TETE, "accord": False, "installer": True})
        self.assertEqual(self.ask("POST", "fusionner", body=merge, Origin=reglages.ORIGIN), (200, {"etat": "fusionnee", "conversation": "close", "installation": None}))
        self.assertEqual(self.calls, [("fusionner", 7, TETE, False, True, None)])

    def test_confier_des_points_a_l_agent(self):
        with mock.patch.object(service.lancer, "run_atboard", side_effect=lambda *a, **k: (self.calls.append(a), (0, "", ""))[1]):
            self.assertEqual(self.post("corriger", {"pr": 7, "points": ["R1", "R12"]}, "autre-admis-0123456789"), 403)
            for mauvais in ({"pr": 7}, {"pr": 7, "points": []}, {"pr": "7", "points": ["R1"]}, {"pr": True, "points": ["R1"]}, {"pr": 7, "points": ["--annuler"]}, {"pr": 7, "points": ["R1; ls"]}):
                self.assertEqual(self.post("corriger", mauvais), 400, mauvais)
            self.assertEqual(self.calls, [])
            self.assertEqual(self.post("corriger", {"pr": 7, "points": ["R1", "R12"]}), 200)
        self.assertEqual(self.calls, [("corrige", "7", "R1", "R12", "--en-cours")])

    def test_installer_est_le_geste_du_proprietaire(self):
        self.assertEqual(self.ask("POST", "installer", body="{}", Origin=reglages.ORIGIN), (202, {"etat": "lancee"}))
        self.assertEqual(self.calls, [("installer",)])
        with mock.patch.object(installation, "demander", return_value="refusé"):
            self.assertEqual(self.ask("POST", "installer", body="{}", Origin=reglages.ORIGIN), (400, {"erreur": "refusé"}))

    def test_sans_module_d_apercu_ses_routes_le_disent_sans_rien_lancer(self):
        with mock.patch.object(lancer, "run_atboard", side_effect=lambda *a, **k: self.calls.append(a)), \
                mock.patch.object(etat, "constater", return_value={"etat": "pret", "sha": TETE}), mock.patch.object(donnees, "data_payload", return_value=b"{}"):  # fmt: skip
            self.assertEqual(self.ask("GET", "etat"), (200, {"etat": "aucun"}))
            self.assertEqual(self.ask("GET", "donnees")[1]["apercu"], {"etat": "aucun"})
            self.assertEqual(self.ask("POST", "voir", body=json.dumps({"cible": TETE}), Origin=reglages.ORIGIN), (400, {"erreur": "ce projet n'a pas d'aperçu"}))
            self.assertEqual(self.ask("POST", "arreter", body="{}", Origin=reglages.ORIGIN), (200, {"etat": "aucun"}))
        self.assertEqual(self.calls, [])


class RoutesDesModules(AvecService):
    """Ce qu'un module du projet branche sur le service (socle/modules.py) : gardé ICI, selon l'origine qu'il déclare, avant
    que sa fonction soit appelée."""

    APP = reglages.APP_SERVIE

    def setUp(self):
        super().setUp()

        def repond(handler, chemin):
            corps = handler.read_body() if handler.command == "POST" else b""
            if corps is None:
                return None
            self.calls.append((handler.command, chemin, handler.compte, handler.proprietaire, corps.decode()))
            return handler.send(200, {"fait": chemin})

        def casse(handler, chemin):
            raise RuntimeError("le secret du module")

        def refuse(handler, chemin):  # ce qui lui est propre manque : elle répond sans lire ce qu'on lui envoie
            return handler.send(403, {"erreur": "pas d'ici"})

        routes = [("GET", "/__vue/lire", repond, "page"), ("POST", "/__vue/ecrire", repond, "page"), ("POST", "/__vue/envoi", repond, "app"),
                  ("GET", "/__vue/suite/", repond, "app"), ("GET", "/__versions/du-module", repond, "page"), ("GET", "/__vue/casse", casse, "page"),
                  ("POST", "/__versions/tache", repond, "page"), ("GET", "/__versions/etat", repond, "page"), ("POST", "/__vue/connexion", repond, "app"), ("POST", "/__vue/refuse", refuse, "app")]  # fmt: skip
        for cible, nom, valeur in ((modules, "_routes", routes), (modules, "_charges", True)):
            patch = mock.patch.object(cible, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)

    def test_origine_page_une_lecture_demande_une_session(self):
        for token, code in (("inconnu-0123456789", 401), ("membre-0123456789abc", 403)):
            self.assertEqual(self.demander("GET", "/__vue/lire", token)[0], code)
            self.assertEqual(self.demander("GET", "/__versions/du-module", token)[0], code)
        self.assertEqual(self.calls, [])  # refusée sans session : la fonction du module n'a rien su
        self.assertEqual(self.demander("GET", "/__vue/lire?x=1", "autre-admis-0123456789"), (200, {"fait": "/__vue/lire"}))
        self.assertEqual(self.demander("GET", "/__vue/lire"), (200, {"fait": "/__vue/lire"}))
        self.assertEqual(self.demander("GET", "/__versions/du-module")[0], 200)
        # un autre compte admis consulte, comme les lectures de la page ; la fonction sait qui demande
        self.assertEqual(self.calls, [("GET", "/__vue/lire", "id-autre", False, ""), ("GET", "/__vue/lire", "id-proprietaire", True, ""),
                                      ("GET", "/__versions/du-module", "id-proprietaire", True, "")])  # fmt: skip

    def test_origine_page_une_ecriture_passe_les_trois_gardes(self):
        ecrire = lambda **k: self.demander("POST", "/__vue/ecrire", body='{"a": 1}', **k)  # noqa: E731
        for origine in (self.APP, "https://example.org", "null"):  # refusée d'une autre origine, celle de l'app comprise
            self.assertEqual(ecrire(Origin=origine), (403, {"erreur": "origine"}))
        self.assertEqual(ecrire(), (403, {"erreur": "origine"}))
        self.assertEqual(ecrire(token="inconnu-0123456789", Origin=reglages.ORIGIN)[0], 401)  # refusée sans session
        for token in ("membre-0123456789abc", "autre-admis-0123456789"):  # une session ne suffit pas : le propriétaire
            self.assertEqual(ecrire(token=token, Origin=reglages.ORIGIN)[0], 403)
        with mock.patch.object(reglages, "PROPRIETAIRE", ""):
            self.assertEqual(ecrire(Origin=reglages.ORIGIN)[0], 403)
        self.assertEqual(self.calls, [])
        self.assertEqual(ecrire(Origin=reglages.ORIGIN), (200, {"fait": "/__vue/ecrire"}))
        self.assertEqual(self.calls, [("POST", "/__vue/ecrire", "id-proprietaire", True, '{"a": 1}')])

    def test_origine_app_depuis_l_app_du_projet_et_d_aucun_autre_site(self):
        envoi = lambda token="proprietaire-0123456789", **k: self.demander("POST", "/__vue/envoi", token, "image", **{service.VUE: "main", **k})  # noqa: E731
        for entetes in ({}, {"Origin": reglages.ORIGIN}, {"Origin": "https://example.org"}, {"Origin": "null"}, {"Origin": self.APP + "/"},
                        {"Origin": self.APP, "Sec-Fetch-Site": "cross-site"}, {"Origin": self.APP, "Sec-Fetch-Site": "same-site"},
                        {"Sec-Fetch-Site": "same-origin"}):  # fmt: skip
            self.assertEqual(envoi(**entetes), (403, {"erreur": "Demande refusée"}), entetes)  # refusée d'une autre origine, celle de la page comprise
        self.assertEqual(envoi("inconnu-0123456789", Origin=self.APP), (401, {"erreur": "Session expirée"}))  # l'app affiche ce qu'elle reçoit : des mots
        self.assertEqual(envoi("membre-0123456789abc", Origin=self.APP), (403, {"erreur": "Demande refusée"}))
        with mock.patch.object(acces, "verdict_for", lambda cookie: ("unavailable", None)):
            self.assertEqual(envoi(Origin=self.APP), (503, {"erreur": "Demande impossible"}))
        # refusée si elle n'est pas passée par l'adresse de l'app : c'est là que nginx dit ce que ce navigateur regarde
        self.assertEqual(envoi(Origin=self.APP, **{service.VUE: ""}), (403, {"erreur": "Demande refusée"}))
        self.assertEqual(self.calls, [])
        self.assertEqual(envoi(Origin=self.APP), (200, {"fait": "/__vue/envoi"}))
        self.assertEqual(envoi(Origin=self.APP, **{"Sec-Fetch-Site": "same-origin"})[0], 200)
        # une session suffit : ce qui est propre à la route (le propriétaire, un en-tête à elle), sa fonction le vérifie
        self.assertEqual(envoi("autre-admis-0123456789", Origin=self.APP)[0], 200)
        self.assertEqual(self.calls, [("POST", "/__vue/envoi", "id-proprietaire", True, "image")] * 2 + [("POST", "/__vue/envoi", "id-autre", False, "image")])

    def test_origine_app_en_lecture_le_navigateur_doit_dire_qu_il_en_vient(self):
        suite = lambda token="proprietaire-0123456789", **k: self.demander("GET", "/__vue/suite/7", token, **{service.VUE: "apercu.12.0.255", **k})[0]  # noqa: E731
        for entetes in ({}, {"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-site"}, {"Sec-Fetch-Site": "none"}, {"Origin": reglages.ORIGIN},
                        {"Origin": "https://example.org", "Sec-Fetch-Site": "same-origin"}, {"Origin": self.APP, "Sec-Fetch-Site": "cross-site"}):  # fmt: skip
            self.assertEqual(suite(**entetes), 403, entetes)
        self.assertEqual(suite("inconnu-0123456789", **{"Sec-Fetch-Site": "same-origin"}), 401)
        self.assertEqual(self.calls, [])
        self.assertEqual(suite(**{"Sec-Fetch-Site": "same-origin"}), 200)  # à sa propre origine, un navigateur n'envoie pas `Origin` en lecture
        self.assertEqual(suite(Origin=self.APP), 200)
        self.assertEqual(self.calls, [("GET", "/__vue/suite/7", "id-proprietaire", True, "")] * 2)

    def test_origine_app_jamais_ouverte_si_le_projet_ne_sert_pas_d_app(self):
        with mock.patch.object(reglages, "APP_MAIN", ""):
            self.assertEqual(self.demander("POST", "/__vue/envoi", body="image", Origin=self.APP, **{service.VUE: "main"}), (404, {"erreur": "inconnu"}))
            self.assertEqual(self.demander("GET", "/__vue/suite/7", **{"Sec-Fetch-Site": "same-origin", service.VUE: "main"})[0], 404)
            self.assertEqual(self.demander("GET", "/__vue/lire")[0], 200)  # les routes de la page, elles, ne dépendent pas de l'app
        self.assertEqual(self.calls, [("GET", "/__vue/lire", "id-proprietaire", True, "")])

    def test_un_module_ne_remplace_aucune_route_du_service(self):
        self.assertEqual(self.post("tache", {"consigne": "corrige"}), 202)
        self.assertEqual(self.ask("GET", "etat"), (200, {"etat": "aucun"}))
        self.assertEqual(self.demander("POST", acces.CONNEXION, body="{}", Origin=self.APP, **{service.VUE: "main"})[0], 200)  # en accès délégué, la porte n'est pas au service
        with mock.patch.object(reglages, "ACCES_MODE", "proprietaire"), mock.patch.object(acces, "connecter", return_value=(404, {"erreur": "inconnu"})):
            self.assertEqual(self.demander("POST", acces.CONNEXION, body="{}", Origin=reglages.ORIGIN)[0], 404)  # la sienne, sinon
        self.assertEqual(self.calls, [("tache", "corrige", reglages.COMPTE_DEFAUT, "", "", ""), ("POST", acces.CONNEXION, "id-proprietaire", True, "{}")])

    def test_un_module_qui_casse_ne_dit_rien_de_ce_qui_l_a_casse(self):
        dits = []
        with mock.patch.object(commun, "dire", dits.append):
            self.assertEqual(self.demander("GET", "/__vue/casse"), (500, {"erreur": "module du projet"}))
            self.assertEqual(self.demander("GET", "/__vue/casse", "inconnu-0123456789")[0], 401)  # gardée avant d'être appelée
        self.assertEqual(dits, ["module du projet, '/__vue/casse' : RuntimeError"])
        self.assertEqual(self.demander("GET", "/__vue/lire")[0], 200)  # et le service répond toujours

    def test_une_adresse_que_personne_ne_sert(self):
        self.assertEqual(self.demander("GET", "/__vue/absente"), (404, {"erreur": "inconnu"}))
        self.assertEqual(self.demander("GET", "/__versions/absente")[0], 404)
        self.assertEqual(self.demander("GET", "/__versions/absente", "inconnu-0123456789")[0], 401)
        self.assertEqual(self.demander("POST", "/__vue/absente", body="{}", Origin=reglages.ORIGIN)[0], 404)
        self.assertEqual(self.demander("POST", "/__vue/absente", body="{}")[0], 403)
        self.assertEqual(self.demander("POST", "/__vue/lire", body="{}", Origin=reglages.ORIGIN)[0], 404)  # branchée en lecture seulement
        # En accès délégué, la porte n'a rien à recevoir : une écriture comme une autre, gardée, puis inconnue.
        self.assertEqual([self.demander("POST", acces.DECONNEXION, body="{}", **k)[0] for k in ({}, {"token": "inconnu-0123456789", "Origin": reglages.ORIGIN}, {"Origin": reglages.ORIGIN})], [403, 401, 404])

    def test_un_envoi_refuse_est_lu_et_le_service_repond_encore(self):
        gros = "x" * (3 << 20)
        self.assertEqual(self.demander("POST", "/__vue/envoi", body=gros, Origin="https://example.org")[0], 403)
        self.assertEqual(self.demander("POST", "/__vue/ecrire", "inconnu-0123456789", gros, Origin=reglages.ORIGIN)[0], 401)
        self.assertEqual(self.demander("POST", "/__vue/envoi", body=gros, Origin=self.APP, **{service.VUE: "main"}), (413, {"erreur": "message trop long"}))  # la limite que lit la fonction
        self.assertEqual(self.demander("POST", "/__vue/envoi", Origin=self.APP, **{"Content-Length": "beaucoup", service.VUE: "main"})[0], 400)
        self.assertEqual(self.demander("POST", "/__vue/refuse", body=gros, Origin=self.APP, **{service.VUE: "main"}), (403, {"erreur": "pas d'ici"}))  # le service lit ce qu'elle a laissé
        self.assertEqual(self.calls, [])
        self.assertEqual(self.demander("GET", "/__vue/lire")[0], 200)


if __name__ == "__main__":
    unittest.main()
