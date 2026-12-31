"""Revenir à la version d'avant depuis la page : laquelle est-ce, ce que cela retire, l'accord, le résultat, et le journal qui le raconte.

    python3 -m unittest tests.test_retour

Le parcours est celui de exemples/module_livraison, de bout en bout ; seuls systemd et le réseau sont joués."""

import json
import os
import shutil
import threading
import time
import unittest
from unittest import mock

from atboard.livraison import journal, operations, registre, retour
from atboard.socle import commun, modules, reglages
from atboard.versions import acces, donnees, livrer, revenir, service
from tests import test_livraison
from tests.aides import UnixConnection
from tests.test_livraisons_notees import DeLExemple, DuRegistre


class DepuisLaPage(DeLExemple):
    def livrer(self, *choix):
        """Une version livrée, il y a un moment : ce qui la précède et ce qui la suit ne sont pas de la même seconde."""
        il_y_a = time.time() - 200
        os.utime(f"{self.m.DOSSIER}/actuelle", (il_y_a, il_y_a), follow_symlinks=False)
        self.dire()
        fiche = livrer.preparer(self.demande(*choix))[1]
        self.reponses, op = [True], self.dire()["operations"][0]
        self.assertEqual(livrer.accorder({"id": op["id"], "maj": op["maj"], "t": int(time.time()), "accord": True})[0], 200)
        self.dire()
        with registre._changer() as ops:
            for x in (x for op in ops for x in (*op["composants"].values(), *op["production"])):
                x.update({k: x[k] - 100 for k in ("t", "depuis", "date") if x.get(k)})
        return fiche["commit"]

    def proposer(self):
        self.dire()
        code, vu = revenir.proposer("site")
        self.assertEqual(code, 200, vu)
        return vu["retour"]

    def revenir(self, *reponses, **plus):
        vu, self.reponses = self.proposer(), list(reponses)
        return revenir.revenir({"composant": "site", "de": vu["remplace"]["livre"], "vers": vu["vers"]["livre"], "t": int(time.time()), "accord": True, **plus})

    def op(self):
        return self.dire()["operations"][0]


class Parcours(DepuisLaPage):
    def test_la_version_d_avant_revient_et_le_registre_garde_les_deux(self):
        neuf = self.livrer("pr:1")
        self.assertEqual(self.dire()["suite"], {"module": True, "bascule": False, "accord": True, "retour": True})
        vu = self.proposer()
        self.assertEqual((vu["vers"]["livre"], vu["vers"]["version"], vu["remplace"]["livre"]), (self.livre, self.livre[:7], neuf))
        self.assertEqual(vu["retire"], {"prs": [{"numero": 1, "titre": "Titre du haut"}], "sans": []})
        self.assertEqual(self.m.actuelle(), neuf)  # regarder ne change rien
        code, dit = self.revenir(True)
        self.assertEqual((code, dit["dit"], self.m.actuelle()), (200, "Retour lancé.", self.livre))
        op, avant = self.dire()["operations"][:2]
        self.assertEqual((op["genre"], op["etat"], op["commit"], op["accord"]["par"], op["accord"]["temoin"]), ("retour", "reussie", self.livre, "propriétaire", "page"))
        self.assertEqual((avant["genre"], avant["etat"], avant["commit"]), (None, "reussie", neuf))
        self.assertEqual([(c["cle"], c["etat"]) for c in op["verifications"]][-1], ("production", "reussi"))
        self.assertEqual((self.dire()["production"][0]["livre"], self.lancees), (self.livre, []))
        self.assertIn("aucune n'a été notée avant", self.proposer()["refus"])  # c'était la première : rien avant elle, et surtout pas celle qu'on vient de retirer

    def test_revenir_deux_fois_recule_deux_fois(self):
        un, deux = self.livrer("pr:1"), self.livrer("pr:2")
        self.assertEqual(self.revenir(True)[0], 200)
        self.assertEqual(self.m.actuelle(), un)
        vu = self.proposer()
        self.assertEqual((vu["vers"]["livre"], vu["remplace"]["livre"]), (self.livre, un))
        self.assertNotEqual(deux, vu["vers"]["livre"])
        self.assertEqual(self.revenir(True)[0], 200)
        self.assertEqual(self.m.actuelle(), self.livre)

    def test_un_retour_qui_ne_tient_pas_laisse_celle_qui_tournait(self):
        neuf = self.livrer("pr:1")
        self.assertEqual(self.revenir(False, True)[0], 200)
        op = self.op()
        self.assertEqual((op["etat"], op["composants"][0]["retour"]["vers"], self.m.actuelle()), ("retour", neuf, neuf))
        self.assertIn("celle qui tournait est revenue", op["composants"][0]["message"])
        self.assertEqual((self.dire()["production"][0]["livre"], self.proposer()["vers"]["livre"]), (neuf, self.livre))  # il se retente

    def test_un_retour_echoue_en_route_se_dit_et_se_retente(self):
        self.livrer("pr:1")
        with mock.patch.object(self.m, "RELANCER", ["false"]):
            self.assertEqual(self.revenir()[0], 200)
        with mock.patch.dict(modules._branches, donnees=[]):  # un projet qui n'interroge pas sa production : le registre parle seul
            vu = self.dire_sans_projet()
            self.assertEqual((vu["operations"][0]["etat"], vu["production"][0]["livre"]), ("echouee", None))
            self.assertIn("le dernier retour en arrière a échoué en route", vu["production"][0]["doute"])
            propose = retour.proposer("site", vu, self.livraisons, registre.lire(), self.prs)
        self.assertEqual((propose["vers"]["livre"], propose["remplace"]["livre"], propose["retire"]), (self.livre, None, None))

    def dire_sans_projet(self):
        recu = {"branches": []}
        donnees.dire_livraison(recu, self.prs, self.direct)
        self.livraisons = recu["livraisons"]
        return livrer.constater()

    def test_une_livraison_echouee_en_route_se_defait(self):
        """Le moment où l'on en a le plus besoin : ce qui tourne n'est pas sûr, mais ce qui tournait avant, si."""
        self.dire()
        livrer.preparer(self.demande("pr:1"))
        with mock.patch.object(self.m, "RELANCER", ["false"]):
            self.accorder()
        with mock.patch.dict(modules._branches, donnees=[]):
            vu = self.dire_sans_projet()
            propose = retour.proposer("site", vu, self.livraisons, registre.lire(), self.prs)
        self.assertEqual((propose["vers"]["livre"], propose["remplace"]["livre"]), (self.livre, None))
        self.assertIn("la dernière livraison a échoué en route", propose["remplace"]["doute"])

    def test_une_version_effacee_de_la_machine_se_refuse_sans_rien_toucher(self):
        neuf = self.livrer("pr:1")
        shutil.rmtree(f"{self.t}/prod/versions/{self.livre}")
        code, dit = self.revenir()
        self.assertEqual((code, self.m.actuelle()), (409, neuf))
        self.assertIn("rien n'est parti : la version", dit["erreur"])
        self.assertIn("n'est plus sur cette machine", dit["erreur"])
        op = self.op()
        self.assertEqual((op["etat"], op["composants"][0]["intacte"], self.dire()["production"][0]["livre"]), ("echouee", True, neuf))

    def test_la_page_rechargee_au_milieu_retrouve_tout(self):
        neuf, partis = self.livrer("pr:1"), []
        with mock.patch.object(self.m, "lancer", lambda etape, livraison: partis.append((etape, livraison))):
            self.assertEqual(self.revenir()[0], 200)
        ((etape, livraison),) = partis
        op = self.op()  # rien n'est gardé dans la page : tout se relit du registre
        self.assertEqual((op["id"], op["etat"], op["genre"], op["vers"]["livre"], self.m.actuelle()), (livraison["id"], "en_cours", "retour", self.livre, neuf))
        self.assertEqual((livraison["composants"], livraison["remplace"]["livre"], livraison["accord"]["par"]), (["site"], neuf, "propriétaire"))
        self.assertIn("est en route", self.proposer()["refus"])
        journal.etape(op["id"], "Copie")
        lu = revenir.lire_journal(lambda cle: {"id": op["id"]}.get(cle, ""))[1]
        self.assertEqual((lu["vivante"], [x.get("etape") for x in lu["journal"]["entrees"]]), (True, ["Copie"]))
        self.reponses = [True]
        self.assertEqual(self.m.cmd_etape([etape, livraison["commit"], livraison["id"]]), 0)
        suite = revenir.lire_journal(lambda cle: {"id": op["id"], "tour": str(lu["journal"]["tour"]), "depuis": str(lu["journal"]["depuis"])}.get(cle, ""))[1]
        self.assertEqual((suite["vivante"], suite["etat"], suite["journal"]["entier"]), (False, "reussie", False))
        self.assertEqual([x.get("etape") or x.get("texte") for x in suite["journal"]["entrees"]], [f"Mise en service de {self.livre[:7]}", "La production répond."])
        self.assertEqual(self.op()["etat"], "reussie")

    def test_l_identite_de_ce_qui_tourne_est_notee_et_revient_avec_la_version(self):
        un = self.livrer("pr:1")
        empreinte = self.op()["composants"][0]["identite"]
        self.assertRegex(empreinte, r"^sha256:[0-9a-f]{64}$")
        self.livrer("pr:2")
        recus, vrai = [], self.m.revenir
        with mock.patch.object(self.m, "revenir", lambda x: recus.append(x) or vrai(x)):
            self.assertEqual(self.revenir(True)[0], 200)
        self.assertEqual((recus[0]["commit"], recus[0]["identite"], self.op()["composants"][0]["identite"]), (un, empreinte, empreinte))
        self.assertNotIn("identite", json.dumps(self.livraisons))  # les données de la page, qu'un autre compte peut lire, n'en disent rien


class Gardes(DepuisLaPage):
    def test_l_accord_ne_vaut_que_pour_ce_qui_etait_montre(self):
        neuf = self.livrer("pr:1")
        nombre = len(registre.lire())
        for faux in ({"accord": "oui"}, {"accord": None}, {"t": "1"}, {"vers": None}, {"de": 3}, {"composant": ["site"]}):
            with self.assertRaises(ValueError):
                self.revenir(**faux)
        for ecart, mots in (({"de": self.livre}, "a changé"), ({"vers": self.un}, "a changé"), ({"de": None}, "a changé"), ({"composant": "autre"}, "pas en production"), ({"t": int(time.time()) - livrer.DELAI - 5}, "quart d'heure")):
            code, dit = self.revenir(**ecart)
            self.assertEqual(code, 409, ecart)
            self.assertIn(mots, dit["erreur"])
        self.assertEqual((len(registre.lire()), self.m.actuelle()), (nombre, neuf))  # aucun refus n'a rien lancé

    def test_la_meme_confirmation_recue_deux_fois_ne_part_qu_une_fois(self):
        self.livrer("pr:1")
        vu, self.reponses = self.proposer(), [True]
        demande = {"composant": "site", "de": vu["remplace"]["livre"], "vers": vu["vers"]["livre"], "t": int(time.time()), "accord": True}
        self.assertEqual([revenir.revenir(demande)[0], revenir.revenir(demande)[0]], [200, 200])
        self.assertEqual([e for e, _ in self.etapes].count("revenir"), 1)

    def test_un_retour_ne_se_confond_pas_avec_la_livraison_du_meme_commit(self):
        """Même commit, même seconde : la page croyait avoir déjà reçu cette confirmation, et répondait oui sans rien lancer."""
        un = self.livrer("pr:1")
        vu = int(registre.lire()[-1]["id"].partition("-")[2])
        self.livrer("pr:2")
        self.assertEqual(self.revenir(True, t=vu)[0], 200)
        self.assertEqual((self.m.actuelle(), len({op["id"] for op in registre.lire()})), (un, 3))
        self.assertTrue(journal.lire(self.op()["id"])["entrees"])  # et chacun son journal

    def test_deux_bascules_ne_se_croisent_pas(self):
        self.livrer("pr:1")
        self.dire()
        livrer.preparer(self.demande("pr:2"))  # prête, elle attend l'accord
        with mock.patch.object(self.m, "lancer", lambda *_: None):
            self.assertEqual(self.revenir()[0], 200)
        op = next(x for x in self.dire()["operations"] if x["etat"] == "accord")
        code, dit = livrer.accorder({"id": op["id"], "maj": op["maj"], "t": int(time.time()), "accord": True})
        self.assertEqual((code, dit["erreur"]), (409, "un retour en arrière de site est en route : attends son résultat"))
        with mock.patch.object(registre, "SILENCE", -1):  # une bascule qui ne dit plus rien ne bloque pas pour toujours
            self.assertEqual(self.revenir(True, t=int(time.time()) - 60)[0], 200)
        self.assertEqual(sorted(x["composants"]["site"]["etat"] for x in registre.lire() if registre.est_un_retour(x)), ["echouee", "reussie"])

    def test_sans_github_un_retour_part_quand_meme(self):
        self.livrer("pr:1")
        with mock.patch.object(donnees, "build_data", lambda: {"livraisons": self.livraisons, "github": False}):
            self.git("remote", "set-url", "origin", f"{self.t}/disparu.git")
            self.assertEqual(self.revenir(True)[0], 200)
        self.assertEqual(self.m.actuelle(), self.livre)

    def test_un_module_d_avant_marche_comme_avant(self):
        self.livrer("pr:1")
        modules.livraison("module_livraison.livrer:preparer", basculer="module_livraison.livrer:basculer")
        self.assertEqual(self.dire()["suite"], {"module": True, "bascule": False, "accord": True})  # la page n'offre pas le geste
        self.assertEqual((revenir.proposer("site")[0], self.m.actuelle() == self.livre), (409, False))
        self.assertEqual(revenir.revenir({"composant": "site", "de": None, "vers": self.livre, "t": int(time.time()), "accord": True}), revenir.SANS_MODULE)

    def test_au_proprietaire_seul_depuis_sa_page(self):
        neuf = self.livrer("pr:1")
        vu, ident, verdict = self.proposer(), registre.toutes()[0]["id"], ["ok", "moi"]
        for objet, nom, valeur in ((acces, "verdict_for", lambda cookie: tuple(verdict)), (reglages, "PROPRIETAIRE", "moi"), (reglages, "rafraichir", lambda: None), (modules, "_routes", [])):
            p = mock.patch.object(objet, nom, valeur)
            p.start()
            self.addCleanup(p.stop)
        revenir.brancher()
        with mock.patch.object(shutil, "chown"):  # le groupe de nginx n'est pas à nous
            serveur = service.serveur.ServeurUnix(f"{self.t}/s.sock", service.Handler)
        threading.Thread(target=serveur.serve_forever, daemon=True).start()
        self.addCleanup(serveur.server_close)
        self.addCleanup(serveur.shutdown)

        def demander(methode, route, corps=None, origine=reglages.ORIGIN):
            c = UnixConnection(f"{self.t}/s.sock")
            c.request(methode, f"/__versions/livraison/{route}", json.dumps(corps) if corps is not None else None, {"Origin": origine})
            r = c.getresponse()
            return r.status, json.loads(r.read())

        demande = {"composant": "site", "de": neuf, "vers": vu["vers"]["livre"], "t": int(time.time()), "accord": True}
        self.assertEqual(demander("GET", "retour?composant=site")[1]["retour"]["vers"]["livre"], self.livre)
        self.assertEqual(demander("GET", f"journal?id={ident}")[1]["journal"]["entrees"][0]["etape"], "Construction")
        for faux in ("", "inconnu", "../../../etc/passwd", ident + "/..", "%00"):
            self.assertEqual(demander("GET", f"journal?id={faux}")[0], 404)
        self.assertEqual((demander("GET", "autre")[0], demander("POST", "autre", {})[0], demander("POST", "revenir", [1])[0], demander("POST", "revenir", {**demande, "accord": 1})[0]), (404, 404, 400, 400))
        self.assertEqual(demander("POST", "revenir", demande, "https://ailleurs.example")[0], 403)
        for qui, code in ((["ok", "autre"], 403), (["anonymous", None], 401)):
            verdict[:] = qui
            self.assertEqual([demander("GET", "retour?composant=site")[0], demander("GET", f"journal?id={ident}")[0], demander("POST", "revenir", demande)[0]], [code] * 3)
        self.assertEqual(self.m.actuelle(), neuf)
        verdict[:], self.reponses = ["ok", "moi"], [True]
        self.assertEqual((demander("POST", "revenir", demande)[0], self.m.actuelle()), (200, self.livre))


class Laquelle(test_livraison.Projet):
    """La version d'avant, d'après ce qui a été dit ; et quand elle ne se dit pas."""

    def proposer(self, *livraisons, ops=()):
        self.livraisons = list(livraisons)
        return retour.proposer("site", self.etat(), self.livraisons, list(ops), self.prs)

    def dit(self, livre, heure, version="", **plus):
        return {**self.livraison(livre), "version": version, "date": 1_700_000_000 + heure, "livre": livre, **plus}

    def test_celle_que_le_projet_a_dite_avant(self):
        vu = self.proposer(self.dit(self.livre, 0, "1.0"), self.dit(self.un, 10, "1.1"), self.dit(self.direct, 20, "1.2"))
        self.assertEqual((vu["vers"]["livre"], vu["vers"]["version"], [p["numero"] for p in vu["retire"]["prs"]], vu["retire"]["sans"]), (self.un, "1.1", [3, 2], ["un réglage"]))

    def test_ce_qui_se_refuse_dit_pourquoi(self):
        for livraisons, mots in (
            ([self.dit(self.un, 0, "1.1")], "aucune n'a été notée avant"),
            ([self.dit(None, 0, "1.0"), self.dit(self.un, 10, "1.1")], "1.0, n'a pas dit son commit"),  # sauter à une plus ancienne serait deviner
            ([self.dit("f" * 40, 0, "1.0"), self.dit(self.un, 10, "1.1")], r"1.0 fffffff\) n'existe plus"),
            ([self.dit(self.livre, 0, "1.0"), self.dit(None, 10, "1.1")], "on ne sait pas ce qui tourne"),
            ([self.dit(self.livre, 0), self.dit(None, 10, doute="deux dires contraires", retenue=True)], "deux dires contraires"),
        ):
            with self.subTest(mots=mots):
                vu = self.proposer(*livraisons)
                self.assertEqual(set(vu), {"composant", "refus"})
                self.assertRegex(vu["refus"], mots)

    def test_remettre_une_version_efface_celles_d_apres(self):
        vu = self.proposer(self.dit(self.livre, 0, "1.0"), self.dit(self.un, 10, "1.1"), self.dit(self.deux, 20, "1.2"), self.dit(self.un, 30, "1.1"))
        self.assertEqual(vu["vers"]["livre"], self.livre)


class AuRegistre(DuRegistre):
    """Les mêmes états qu'une livraison, et ce qui n'est permis qu'à l'une ou à l'autre."""

    def retour(self, vu=5, nom="site"):
        return registre.ouvrir_retour(nom, {"livre": self.livre, "version": "1.0.0", "date": 1, "identite": "sha256:aa"}, [{"composant": nom, "version": "1.1", "date": 2, "livre": self.un}], vu)

    def test_il_a_son_accord_et_son_resultat(self):
        op = self.retour()
        self.assertEqual((registre.etat_de(op), op["accord"]["temoin"]), ("en_cours", "page"))
        self.refuse("a déjà son accord", self.livre, "accord")
        self.refuse("se note avec", self.livre, "en-cours", identite="sha256:bb")
        registre.noter(self.livre, "reussie", ["site"], identite="sha256:bb")
        registre.noter(self.livre, "reussie", ["site"], controles=[("santé", True, "")])  # redire la réussite ne l'efface pas
        self.assertEqual([(x["livre"], x.get("retour"), x["identite"]) for x in registre.lignes(identites=True)], [(self.livre, True, "sha256:bb")])
        self.assertNotIn("identite", registre.lignes()[0])
        self.assertEqual(self.dits, ["✅ Retour en arrière réussi : site 1.0.0"])

    def test_un_echec_se_dit_sous_son_nom(self):
        self.retour()
        registre.noter(self.livre, "echouee", ["site"], message="port occupé")
        self.assertEqual(self.dits, ["⚠ Retour en arrière échoué : site, port occupé"])
        self.assertIn("retour en arrière a échoué", registre.lignes()[0]["doute"])

    def test_la_production_qui_porte_ce_commit_ne_suffit_pas_tant_que_le_module_parle(self):
        op = self.retour()
        for livre, silence, etat in ((self.un, -1, "en_cours"), (self.livre, 3600, "en_cours"), (self.livre, -1, "reussie")):  # `un` contient `livre` : ce n'est pas lui
            with mock.patch.object(registre, "SILENCE", silence):
                vus = operations.effectifs(op, {"production": [{"composant": "site", "livre": livre}]})
            self.assertEqual(vus["site"]["etat"], etat)


if __name__ == "__main__":
    unittest.main()
