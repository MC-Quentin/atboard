"""Le registre des livraisons : ce qui s'y note, ce qui s'y refuse, qui croire quand le projet dit autre chose, et la mise en production sans agent.

    python3 -m unittest tests.test_livraisons_notees
"""

import contextlib
import importlib
import io
import json
import os
import sys
import time
import unittest
from unittest import mock

from atboard.discord import niveaux
from atboard.livraison import croiser, registre
from atboard.pr import decider, questions
from atboard.socle import commun, modules, reglages
from atboard.versions import donnees, livrer
from tests import OUTIL, test_livraison

REUSSIE, EN_COURS, ECHOUEE, RETOUR, ACCORD = registre.REUSSIE, registre.EN_COURS, registre.ECHOUEE, registre.RETOUR, registre.ACCORD


class DuRegistre(test_livraison.Projet):
    """Deux composants, « api » et « site », à la même version ; une mise à jour préparée pour les deux."""

    def setUp(self):
        super().setUp()
        self.dits = []
        for objet, nom, valeur in ((commun, "dire", self.dits.append), (niveaux, "signaler", lambda *a, **k: self.dits.append(a[1]))):
            p = mock.patch.object(objet, nom, valeur)
            p.start()
            self.addCleanup(p.stop)
        self.livraisons = [self.livraison(composant=c) for c in ("api", "site")]

    def ouvrir(self, commit=None, vu=1, **plus):
        production = [{"composant": c, "version": "1.0.0", "date": 1_700_000_000, "livre": self.livre} for c in ("api", "site")]
        return registre.ouvrir({"commit": commit or self.direct, "vu": vu, "tout": True, "main": self.direct, "marque": "m", "part": [{"numero": 1, "titre": "Titre"}], "production": production, **plus})

    def etats(self, op=None):
        op = op or registre.toutes()[0]
        return registre.etat_de(op), {nom: c["etat"] for nom, c in op["composants"].items()}

    def dernieres(self):
        return {x["composant"]: (x["livre"], x["version"], bool(x.get("doute"))) for x in registre.lignes()}

    def refuse(self, mots, *args, **kw):
        avant = commun.lire_json(reglages.LIVRAISONS)
        with self.assertRaisesRegex(ValueError, mots):
            registre.noter(*args, **kw)
        self.assertEqual(commun.lire_json(reglages.LIVRAISONS), avant)  # rien n'est écrit à moitié


class Registre(DuRegistre):
    def test_composant_par_composant_une_moitie_n_est_pas_le_tout(self):
        self.ouvrir()
        self.refuse("aucun accord", self.direct, EN_COURS)
        registre.noter(self.direct, "en-cours", accord="propriétaire", controles=[("tests", True, "")])
        self.refuse("dis lesquels", self.direct, REUSSIE)
        registre.noter(self.direct[:10], REUSSIE, ["site"], version="1.1.0")
        self.assertEqual(self.etats(), (EN_COURS, {"api": EN_COURS, "site": REUSSIE}))
        op = registre.noter(self.direct, ECHOUEE, message="port occupé", controles=[("santé", False, "502")])  # sans nom : ce qui était en route
        self.assertEqual(self.etats(), ("partielle", {"api": ECHOUEE, "site": REUSSIE}))
        self.assertEqual((op["accord"]["par"], op["accord"]["temoin"], [(c["nom"], c["ok"]) for c in op["controles"]]), ("propriétaire", "declare", [("tests", True), ("santé", False)]))
        self.assertEqual(self.dernieres(), {"site": (self.direct, "1.1.0", False), "api": (None, "", True)})  # échouée en route : ce qui tourne n'est pas sûr
        self.assertEqual(self.dits, ["✅ Livraison réussie : site 1.1.0 (#1) ; réserves : pas relue, pas essayée, production seulement déclarée", "⚠ Livraison échouée : api, port occupé"])
        self.refuse("aucun accord", self.direct, EN_COURS, ["api"])  # un nouvel essai demande un nouvel accord
        registre.noter(self.direct, EN_COURS, ["api"], accord="propriétaire")
        registre.noter(self.direct, REUSSIE, ["api"], version="1.1.0", livre=self.trois)
        self.assertEqual((self.etats()[0], self.dernieres()["api"][0]), (REUSSIE, self.trois))
        registre.noter(self.direct, EN_COURS, ["site"], accord="propriétaire")
        registre.noter(self.direct, ECHOUEE, ["site"], intacte=True)
        self.assertEqual(self.dernieres()["site"], (self.direct, "1.1.0", False))  # livrée une première fois, elle tourne encore

    def test_un_retour_en_arriere_dit_ce_qui_tourne_de_nouveau(self):
        self.ouvrir()
        registre.noter(self.direct, EN_COURS, accord="propriétaire")
        registre.noter(self.direct, REUSSIE, ["api", "site"], version="1.1.0", quand=time.time() - 60)
        registre.noter(self.direct, RETOUR, ["site"])
        self.assertEqual(self.dernieres(), {"api": (self.direct, "1.1.0", False), "site": (self.livre, "1.0.0", False)})
        registre.noter(self.direct, RETOUR, ["api"], vers=self.un)
        self.assertEqual(self.dernieres()["api"], (self.un, "", False))  # une autre version : la page ne l'invente pas

    def test_un_echec_avant_la_bascule_laisse_la_production_sure(self):
        self.ouvrir()
        op = registre.noter(self.direct, ECHOUEE, message="la construction échoue")
        self.assertEqual((self.etats()[0], [c["intacte"] for c in op["composants"].values()], registre.lignes()), (ECHOUEE, [True, True], []))

    def test_ce_qui_n_est_pas_sur_se_refuse(self):
        self.refuse("ni ici, ni sur GitHub", "f" * 40, REUSSIE, ["site"])
        self.refuse("n'est pas un commit", "--all", REUSSIE, ["site"])
        self.refuse("état inconnu", self.direct, "finie", ["site"])
        self.refuse("ne vient pas de la page", self.direct, REUSSIE)
        self.refuse("pas encore passée", self.direct, REUSSIE, ["site"], quand=time.time() + 3600)
        registre.noter(self.un, REUSSIE, ["site"], version="1.1.0")  # faite sans passer par la page : elle se note, son accord manque et se dit
        self.assertEqual((registre.toutes()[0]["accord"], registre.toutes()[0]["hors_page"]), (None, True))
        self.refuse("composant inconnu : sit ", self.deux, REUSSIE, ["sit"])
        registre.noter(self.deux, REUSSIE, ["travaux"], nouveau=True)
        self.assertEqual(set(self.dernieres()), {"site", "travaux"})

    def test_une_preparation_remplace_celle_qui_n_etait_pas_partie(self):
        self.ouvrir(self.un, 1)
        self.ouvrir(self.deux, 2)
        self.assertEqual([self.etats(op)[0] for op in registre.lire()], ["abandonnee", "preparation"])
        self.refuse("a été remplacée", self.un, EN_COURS, accord="propriétaire")
        registre.noter(self.deux, EN_COURS, accord="propriétaire")
        self.ouvrir(self.trois, 3)
        self.assertEqual([self.etats(op)[0] for op in registre.lire()], ["abandonnee", EN_COURS, "preparation"])  # partie, elle ne s'abandonne pas

    def test_un_registre_illisible_ne_s_ecrase_pas(self):
        self.ouvrir()
        for casse in ("{", "[]", '{"livraisons": [{}]}', '{"livraisons": 3}'):
            commun.ecrire(reglages.LIVRAISONS, casse)
            self.assertEqual((registre.toutes(), decider.accords()), ([], []))
            with self.assertRaisesRegex(RuntimeError, "ne se lit pas"):
                registre.noter(self.direct, ECHOUEE)
            self.assertEqual(commun.lire(reglages.LIVRAISONS, 1000), casse)

    def test_les_plus_anciennes_passent_dans_un_second_fichier(self):
        with mock.patch.object(registre, "GARDEES", 2):
            for i in range(4):
                self.ouvrir(self.un, i)
        with open(reglages.LIVRAISONS.replace(".json", "-anciennes.jsonl"), encoding="utf-8") as f:
            anciennes = [json.loads(x)["id"] for x in f]
        self.assertEqual((anciennes, [op["id"] for op in registre.lire()]), ([registre.ident(self.un, i) for i in (0, 1)], [registre.ident(self.un, i) for i in (2, 3)]))

    def test_la_mise_a_jour_preparee_par_une_version_d_avant_s_y_retrouve(self):
        fiche = {"commit": self.direct, "branche": None, "tout": True, "main": self.direct, "marque": "m", "part": [], "reste": [], "correctifs": [], "vu": 7, "t": 1_700_000_500, "suite": {"tache": "maj"},
                 "production": [{"composant": "site", "version": "1.0.0", "date": 1_700_000_000, "livre": self.livre}]}  # fmt: skip
        commun.ecrire_json(livrer.FICHE, fiche)
        self.assertEqual((self.etats(), registre.tache_de(registre.toutes()[0])), (("preparation", {"site": "preparation"}), "maj"))
        registre.constater([self.livraison(self.livre)])
        self.assertEqual(self.etats()[0], "preparation")  # la production n'a pas bougé
        registre.constater([self.livraison(self.direct, version="1.1.0")])  # le projet la dit livrée : elle l'est, notée ou non
        self.assertEqual((self.etats()[0], self.dernieres()["site"]), (REUSSIE, (self.direct, "1.1.0", False)))
        self.assertEqual(registre.lire()[0]["faits"][-1]["temoin"], registre.PRODUCTION)

    def test_la_commande_d_un_agent_ou_d_un_script(self):
        self.ouvrir()
        sortie = io.StringIO()
        with contextlib.redirect_stdout(sortie), contextlib.redirect_stderr(sortie):
            livrer.cmd_livraison(["noter", self.direct, "en-cours", "--accord", "propriétaire", "--controle", "tests=ok", "--controle", "taille=echec: +12 %"])
            livrer.cmd_livraison(["noter", self.direct, "reussie", "--composant", "api", "--composant", "site", "--version", "1.1.0"])
            livrer.cmd_livraison(["liste"])
            livrer.cmd_livraison(["liste", "--json"])
            for faux in (["noter", self.direct, "reussie"], ["noter", self.direct, "partie"], ["noter", self.direct, "reussie", "--controle", "tests"], ["raconter"]):
                with self.assertRaises(SystemExit):
                    livrer.cmd_livraison(faux)
        self.assertIn("api réussie 1.1.0 ; site réussie 1.1.0 (accord : propriétaire)", sortie.getvalue())
        self.assertEqual([(c["nom"], c["ok"], c["detail"]) for c in registre.toutes()[0]["controles"]], [("tests", True, ""), ("taille", False, "+12 %")])


class QuiCroire(test_livraison.Projet):
    """La règle de croiser.py : le projet dit une chose, le registre une autre."""

    H = 1_700_000_000

    def dit(self, livre, heure=0, version="1.0.0", **plus):
        return {"composant": "site", "version": version, "date": self.H + heure, "sha": (livre or self.livre)[:12], "livre": livre, **plus}

    def verdict(self, projet, registre_):
        croisees = croiser.croiser(projet if isinstance(projet, list) else [projet], registre_ if isinstance(registre_, list) else [registre_])
        (vu,) = croiser.contenu.etat(croisees, self.prs, self.direct)["production"]
        return vu["livre"], vu["version"], vu.get("doute")

    def test_un_seul_en_parle_ou_les_deux_disent_pareil(self):
        self.assertEqual(self.verdict([], self.dit(self.un, version="1.1.0")), (self.un, "1.1.0", None))
        self.assertEqual(self.verdict(self.dit(self.un), self.dit(self.un, 500)), (self.un, "1.0.0", None))
        self.assertEqual(croiser.croiser(None, []), None)
        self.assertEqual(croiser.croiser("n'importe quoi", []), "n'importe quoi")

    def test_le_registre_complete_une_version_sans_commit(self):
        self.assertEqual(self.verdict(self.dit(None, version="1.1.0"), self.dit(self.un, 60, "1.1.0")), (self.un, "1.1.0", None))

    def test_une_note_restee_en_arriere_ne_cache_pas_la_livraison(self):
        """Le cas de départ : le projet n'a pas encore, sur sa branche principale, la note de sa dernière livraison."""
        self.assertEqual(self.verdict(self.dit(self.livre), self.dit(self.un, 600, "1.1.0")), (self.un, "1.1.0", None))
        self.assertEqual(self.verdict(self.dit(self.deux, 600, "1.2.0"), self.dit(self.un, 0, "1.1.0")), (self.deux, "1.2.0", None))

    def test_un_retour_en_arriere_note_est_cru(self):
        self.assertEqual(self.verdict(self.dit(self.deux, 0, "1.2.0"), self.dit(self.un, 600, "1.1.0", retour=True)), (self.un, "1.1.0", None))

    def test_dans_le_doute_rien_n_est_affirme(self):
        for projet, note in ((self.dit(self.un, 0, "1.1.0"), self.dit(self.deux, 600, "1.1.0")),  # une version, deux commits
                             (self.dit(self.deux, 0, "1.2.0"), self.dit(self.un, 600, "1.1.0")),  # en arrière, sans retour noté
                             (self.dit(None, 600, "1.2.0"), self.dit(self.un, 0, "1.1.0")),  # le plus récent ne dit pas son commit
                             (self.dit(self.un, 0, "1.1.0"), {**self.dit(None, 600, ""), "doute": "échouée en route"})):  # fmt: skip
            livre, _, doute = self.verdict(projet, note)
            self.assertIsNone(livre)
            self.assertTrue(doute)
        vu = croiser.contenu.etat(croiser.croiser([projet], [note]), self.prs, self.direct)
        self.assertEqual((vu["connu"], vu["elements"]), (False, []))

    def test_la_production_interrogee_apres_coup_tranche(self):
        self.assertEqual(self.verdict(self.dit(self.deux, 0, "1.2.0", vu=self.H + 900), self.dit(self.un, 600, "1.1.0")), (self.deux, "1.2.0", None))
        self.assertEqual(self.verdict(self.dit(self.un, 0, "1.1.0", vu=self.H + 900), {**self.dit(None, 600, ""), "doute": "échouée en route"}), (self.un, "1.1.0", None))

    def test_une_version_refaite_sans_changer_de_numero_se_voit_en_production(self):
        self.assertEqual(self.verdict(self.dit(self.deux, 0, "1.1.0", vu=self.H + 900), self.dit(self.un, 600, "1.1.0")), (self.deux, "1.1.0", None))

    def test_un_jour_d_ecart_suffit(self):
        self.assertEqual(self.verdict(self.dit(self.deux, 0, "1.2.0"), self.dit(self.un, croiser.JOUR, "1.1.0")), (self.un, "1.1.0", None))

    def test_l_historique_garde_tout_sans_rien_redire(self):
        projet = [self.dit(self.livre), self.dit(self.un, 100, "1.1.0")]
        notes = [self.dit(self.un, 130, "1.1.0", registre=True), self.dit(self.deux, 600, "1.2.0", registre=True)]
        croisees = croiser.croiser(projet, notes)
        self.assertEqual(sorted((x["version"], bool(x.get("retenue"))) for x in croisees), [("1.0.0", False), ("1.1.0", False), ("1.2.0", True)])


class Suivre(test_livraison.Preparation):
    """De la préparation à la mise en production, avec deux composants."""

    def setUp(self):
        super().setUp()
        self.livraisons = [self.livraison(composant=c) for c in ("api", "site")]

    def op(self):
        return livrer.constater()["operations"][0]

    def test_livree_sur_un_composant_elle_n_est_pas_livree(self):
        _, fiche = livrer.preparer(self.demande("pr:1"))
        self.assertEqual(fiche["composants"], ["api", "site"])
        self.livraisons[1] = self.livraison(fiche["commit"], version="1.1.0")
        op = self.op()
        self.assertEqual((op["etat"], [(c["nom"], c["etat"]) for c in op["composants"]], op["depassee"]), ("partielle", [("api", "preparation"), ("site", "reussie")], None))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(livrer.cmd_livraison(["verifier", fiche["commit"]]), 0)  # la première moitié n'interdit pas la seconde
        self.livraisons[0] = self.livraison(self.un, "api")
        with self.assertRaisesRegex(RuntimeError, "api a changé en production"):
            livrer.cmd_livraison(["verifier", fiche["commit"]])
        self.livraisons[0] = self.livraison(fiche["commit"], "api")
        self.assertEqual(self.op()["etat"], "reussie")

    def test_les_composants_se_choisissent_et_les_autres_ne_comptent_pas(self):
        demande = self.demande("pr:1")
        for faux in ([], ["ailleurs"], "site", [1]):
            with self.assertRaises(ValueError):
                livrer.preparer({**demande, "composants": faux})
        self.assertEqual(self.lancees, [])
        _, fiche = livrer.preparer({**demande, "composants": ["site"]})
        self.assertIn("LES COMPOSANTS À METTRE À JOUR : site\n", self.lancees[0][0])
        self.assertIn("hors de cette mise à jour", self.lancees[0][0])
        self.livraisons[1] = self.livraison(fiche["commit"])
        self.assertEqual(self.op()["etat"], "reussie")

    def test_un_registre_illisible_arrete_avant_que_rien_ne_parte(self):
        demande = self.demande("pr:1")
        commun.ecrire(reglages.LIVRAISONS, "{")
        with self.assertRaisesRegex(RuntimeError, "ne se lit pas"):
            livrer.preparer(demande)
        self.assertEqual((self.lancees, len(self.branches())), ([], 1))
        self.assertIn("ne se lit pas", livrer.constater()["illisible"])

    def test_un_fichier_du_projet_qui_s_appelle_livraisons_json_ne_compte_pas(self):
        """Un module du projet écrit dans le même dossier d'état : son fichier n'est ni lu, ni changé, ni signalé."""
        dits, siens = [], {f"{reglages.STATE}/livraisons.json": '[{"version": "1.0"}]', f"{reglages.STATE}/livraisons-anciennes.jsonl": "du projet\n"}
        for chemin, texte in siens.items():
            commun.ecrire(chemin, texte)
        self.assertEqual((registre.toutes(), livrer.constater()["illisible"]), ([], None))
        with mock.patch.object(registre, "GARDEES", 1), mock.patch.object(commun, "dire", dits.append):
            registre.ouvrir({"commit": self.un, "vu": 1, "tout": True, "main": self.direct, "marque": "m", "part": [], "production": [{"composant": "site", "version": "1.0.0", "date": 1, "livre": self.livre}]})
            livrer.preparer(self.demande("pr:1"))
        self.assertEqual((len(registre.toutes()), livrer.constater()["illisible"], {c: commun.lire(c) for c in siens}), (1, None, siens))
        self.assertEqual(sorted(os.listdir(os.path.dirname(reglages.LIVRAISONS))), [".livraisons", "livraisons-anciennes.jsonl", "livraisons.json"])
        self.assertFalse([dit for dit in dits if "ne se lit pas" in dit])

    def test_sans_agent_le_module_prepare_la_page_accorde_le_module_bascule(self):
        recus, module = [], mock.Mock()
        module.preparer = lambda x: recus.append(x) or "Construction lancée"
        module.basculer = lambda x: recus.append(x)
        with mock.patch.dict("sys.modules", {"module_a_lui": module}):
            modules.livraison("module_a_lui:preparer", basculer="module_a_lui:basculer")
            _, fiche = livrer.preparer(self.demande("pr:1"))
            self.assertEqual((recus[0]["composants"], recus[0]["id"], livrer.constater()["suite"]), (["api", "site"], fiche["id"], {"module": True, "bascule": False, "accord": True}))
            self.assertFalse(self.op()["a_basculer"])
            self.assertEqual(decider.accords(), [])
            registre.noter(fiche["commit"], ACCORD, controles=[("tests", True, "")])
            op, t = self.op(), int(time.time())
            self.assertEqual((op["etat"], op["a_basculer"], op["prets"]), ("accord", True, ["api", "site"]))
            demande = {"id": op["id"], "maj": op["maj"], "t": t, "accord": True}
            # Ce qu'il attend se dit comme une question : au relevé, et sur Discord.
            (attente,) = decider.accords()
            self.assertEqual((attente["quoi"], questions._accord(attente)["marque"]), ("api, site", "**Livraison : api, site** attend ton accord"))
            self.assertEqual([(e["genre"], e["tache"], e["titre"]) for e in decider.retenir(questions=[])], [("livraison", None, "Livraison : api, site")])
            for faux in ({"accord": "oui"}, {"accord": None}, {"t": "1"}, {"maj": None}, {"id": 3}):
                with self.assertRaises(ValueError):
                    livrer.accorder({**demande, **faux})
            for ecart in ({"id": "autre"}, {"maj": op["maj"] - 1}, {"t": t - livrer.DELAI - 5}):
                self.assertEqual(livrer.accorder({**demande, **ecart})[0], 409, ecart)
            self.livraisons[0] = self.livraison(self.un, "api")
            self.assertIn("api a changé", livrer.accorder(demande)[1]["erreur"])
            self.livraisons[0] = self.livraison(composant="api")
            self.assertEqual(len(recus), 1)  # aucun refus n'a rien lancé
            module.basculer, bascule = mock.Mock(side_effect=RuntimeError("disque plein")), module.basculer
            code, dit = livrer.accorder(demande)
            self.assertEqual((code, dit["erreur"], self.op()["etat"], self.op()["accord"]), (409, "rien n'est parti : disque plein", "accord", None))
            module.basculer = bascule
            self.assertEqual(livrer.accorder({**demande, "maj": self.op()["maj"]})[0], 200)
            self.assertEqual((recus[1]["commit"], recus[1]["composants"], recus[1]["accord"]["temoin"], self.op()["etat"]), (fiche["commit"], ["api", "site"], "page", "en_cours"))
            self.assertEqual(livrer.accorder({**demande, "maj": self.op()["maj"]})[0], 409)  # un second toucher ne bascule pas deux fois
            registre.noter(fiche["commit"], REUSSIE, ["api", "site"], version="1.1.0")
        self.assertEqual((self.lancees, decider.accords(), self.op()["etat"]), ([], [], "reussie"))

    def test_un_module_qui_bascule_a_la_preparation_a_deja_l_accord(self):
        with mock.patch.dict("sys.modules", {"module_a_lui": mock.Mock(preparer=lambda x: None)}):
            modules.livraison("module_a_lui:preparer", bascule=True, basculer="module_a_lui:basculer")
            livrer.preparer(self.demande("pr:1"))
        self.assertEqual((self.op()["etat"], self.op()["accord"]["temoin"], self.op()["a_basculer"]), ("en_cours", "page", False))

    def test_le_registre_seul_suffit_a_la_page_et_une_contradiction_ne_compte_rien(self):
        registre.noter(self.un, REUSSIE, ["site"], version="1.1.0")
        vu = {"branches": []}
        donnees.dire_livraison(vu, self.prs, self.direct)
        self.assertEqual((vu["livraison"]["attente"], vu["livraison"]["production"], vu["livraisons"][0]["sha"]), (3, ["site 1.1.0"], self.un[:12]))
        vu = {"branches": [], "livraisons": [self.livraison(self.deux, version="1.1.0", date=time.time() - 60)]}
        donnees.dire_livraison(vu, self.prs, self.direct)
        self.assertIsNone(vu["livraison"]["attente"])
        self.assertEqual(donnees.en_service(vu), [])  # rien d'affirmé : aucune « nouvelle version » annoncée

    def test_l_operation_en_route_est_dite_en_tete_et_sur_sa_tache(self):
        livrer.preparer(self.demande("pr:1"))
        tache = {"nom": "maj", "conversation": None, "livraison": {}}
        for demandes, etat in (([], "preparation"), ([{"livraison": True}], "accord")):
            vu = {"branches": [{"type": "active", "tache": tache}], "livraisons": self.livraisons}
            with mock.patch.object(decider, "questions_de", lambda nom, vue, demandes=demandes: demandes):
                donnees.dire_livraison(vu, self.prs, self.direct)
            self.assertEqual((vu["livraison"]["operation"]["etat"], tache["livraison"]["etat"]), (etat, etat))


class DeLExemple(test_livraison.Preparation):
    """exemples/module_livraison, du choix à la production, sans agent ; seuls systemd et le réseau sont joués."""

    def setUp(self):
        super().setUp()
        for remplace in (mock.patch.object(sys, "path", [f"{OUTIL}/exemples", *sys.path]), mock.patch.dict(modules._branches, donnees=[]), mock.patch.dict(modules._commandes)):
            remplace.start()
            self.addCleanup(remplace.stop)
        module = importlib.import_module("module_livraison")
        module.brancher()
        self.m, self.reponses, self.etapes = module.livrer, [], []
        for nom, valeur in (("DOSSIER", f"{self.t}/prod"), ("CONTROLES", {"tests": ["true"]}), ("RELANCER", ["true"]), ("repond", lambda: self.reponses.pop(0)),
                            ("lancer", lambda etape, livraison: self.etapes.append((etape, self.m.cmd_etape([etape, livraison["commit"], livraison["id"]]))))):  # fmt: skip
            p = mock.patch.object(self.m, nom, valeur)
            p.start()
            self.addCleanup(p.stop)
        os.makedirs(f"{self.t}/prod/versions/{self.livre}")
        self.reponses = [True]
        self.m.servir(self.livre, "")  # aucune livraison ne la tient : rien ne va dans un journal

    def dire(self):
        recu = {"branches": []}
        modules.appeler("donnees", recu)
        donnees.dire_livraison(recu, self.prs, self.direct)
        self.livraisons = recu["livraisons"]
        return livrer.constater()

    def accorder(self):
        op, avant = self.dire()["operations"][0], self.m.actuelle()
        self.assertEqual((op["etat"], op["a_basculer"], avant), ("accord", True, self.livre))  # rien n'est parti sans l'accord
        return livrer.accorder({"id": op["id"], "maj": op["maj"], "t": int(time.time()), "accord": True})


class Exemple(DeLExemple):
    def test_une_livraison_ordinaire_ne_lance_aucun_agent(self):
        self.assertEqual(self.dire()["production"][0]["livre"], self.livre)
        _, fiche = livrer.preparer(self.demande("pr:1"))
        self.assertEqual(fiche["suite"], {"module": True, "dit": "Construction lancée."})
        self.reponses = [True]
        self.assertEqual(self.accorder()[0], 200)
        vu = self.dire()
        self.assertEqual((vu["operations"][0]["etat"], vu["production"][0]["livre"], [e["cle"] for e in vu["elements"]]), ("reussie", fiche["commit"], ["pr:2", "pr:3", "sans"]))
        self.assertEqual((self.lancees, self.etapes), ([], [("construire", 0), ("basculer", 0)]))

    def test_une_production_muette_ramene_la_version_d_avant(self):
        self.dire()
        livrer.preparer(self.demande("pr:1"))
        self.reponses = [False, True]
        self.accorder()
        vu = self.dire()
        self.assertEqual((vu["operations"][0]["etat"], vu["operations"][0]["composants"][0]["retour"]["vers"], vu["production"][0]["livre"], self.m.actuelle()), ("retour", self.livre, self.livre, self.livre))
        self.assertIn("celle qui tournait est revenue", vu["operations"][0]["composants"][0]["message"])

    def test_une_relance_refusee_ramene_aussi_la_version_d_avant(self):
        self.dire()
        livrer.preparer(self.demande("pr:1"))
        self.reponses = [True]  # la version neuve ne démarre pas : seule celle d'avant est interrogée
        with mock.patch.object(self.m, "RELANCER", ["sh", "-c", f"test -e {self.t}/deja || {{ touch {self.t}/deja; exit 1; }}"]):
            self.accorder()
        vu = self.dire()
        self.assertEqual((vu["operations"][0]["etat"], vu["production"][0]["livre"], self.m.actuelle(), self.reponses), ("retour", self.livre, self.livre, []))

    def test_un_controle_qui_echoue_n_attend_aucun_accord(self):
        self.dire()
        with mock.patch.object(self.m, "CONTROLES", {"tests": ["false"]}):
            livrer.preparer(self.demande("pr:1"))
        op = self.dire()["operations"][0]
        self.assertEqual((op["etat"], op["a_basculer"], op["composants"][0]["intacte"], op["controles"][0]["detail"]), ("echouee", False, True, "code 1"))
        livrer.preparer(self.demande("pr:2", "pr:1"))
        with mock.patch.object(self.m, "RELANCER", ["false"]):  # ni la neuve ni celle d'avant ne repart : l'état est dit, pas deviné
            self.accorder()
        op = livrer.constater()["operations"][0]
        self.assertEqual((op["etat"], op["composants"][0]["intacte"], self.m.actuelle()), ("echouee", False, self.livre))
        self.assertIn("et celle qui tournait non plus", op["composants"][0]["message"])


if __name__ == "__main__":
    unittest.main()
