"""Le Lab pour les agents : la version visée, la file, la suite, avant / après, l'appareil prêt. Aucun navigateur : la sonde est jouée d'ici.

    python3 -m unittest tests.test_lab_file
"""

import copy
import json
import os
import subprocess
import tempfile
import time
import unittest
from unittest import mock

from atboard.apercu import commande as voir
from atboard.conversations import transcription
from atboard.lab import accord, cibles, commande, demande, missions, recevoir, releves, routes, suite, visee
from atboard.socle import depot, modules, reglages, systeme
from atboard.taches import lancement
from atboard.versions import apercus, service
from tests.test_lab import AvecLab
from tests.test_lab_page import APPAREIL, PASSAGE, Service

AUTRE_APPAREIL = "fedcba9876543210"


def git(dossier, *args):
    return subprocess.run(["git", "-c", "user.name=Essai", "-c", "user.email=essai@example.org", *args], cwd=dossier, check=True, capture_output=True, text=True).stdout.strip()


class Depot:
    """Un vrai dépôt, son origine, et des worktrees de tâche. Les aperçus, eux, sont une liste : aucun serveur ne démarre."""

    def planter(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        racine = os.path.realpath(tmp.name)
        self.depot, self.racine, self.apercus, self.prepares, self.vivantes = f"{racine}/depot", f"{racine}/taches", [], [], set()
        os.makedirs(self.racine)
        git(racine, "init", "-q", "--bare", "origine.git")
        git(racine, "init", "-q", "-b", "main", self.depot)
        self.commiter(self.depot, "départ")
        git(self.depot, "remote", "add", "origin", f"{racine}/origine.git")
        git(self.depot, "push", "-q", "origin", "main")
        for ou, nom, valeur in ((reglages, "MAIN", self.depot), (reglages, "WT_PREFIXES", (f"{self.racine}/",)), (modules, "capacites", lambda: frozenset({"apercu"})),
                                (modules, "plusieurs_apercus", lambda: ("m:f", "")), (visee, "_servis", lambda: self.apercus), (voir, "ouvrir", self.ouvrir_apercu),
                                (systeme, "session_alive", lambda chemin, procs=None: chemin in self.vivantes), (visee, "FRAIS", 0), (visee, "tache_ici", self.tache_ici)):  # fmt: skip
            self.poser(ou, nom, valeur)
        self.dans = self.depot

    def poser(self, ou, nom, valeur):
        change = mock.patch.object(ou, nom, valeur)
        change.start()
        self.addCleanup(change.stop)

    def tache_ici(self):
        return next((wt for wt in depot.worktrees() if wt["chemin"] == self.dans), None)

    def commiter(self, ou, texte):
        with open(f"{ou}/page.html", "a", encoding="utf-8") as f:
            f.write(texte + "\n")
        git(ou, "add", "-A")
        git(ou, "commit", "-q", "-m", texte)
        return git(ou, "rev-parse", "HEAD")

    def tache(self, nom, pousser=True):
        """Une tâche en cours, avec un commit à elle : l'appel suivant part de son dossier."""
        self.dans = f"{self.racine}/{nom}"
        git(self.depot, "worktree", "add", "-q", "-b", f"tache/{nom}", self.dans)
        sha = self.commiter(self.dans, nom)
        if pousser:
            git(self.dans, "push", "-q", "-u", "origin", "HEAD")
        self.vivantes.add(self.dans)
        return sha

    def ouvrir_apercu(self, sha, seul=None, **_):
        self.prepares.append(sha)
        return self.servir(sha, "preparation")

    def servir(self, sha, etat="pret", **de_plus):
        """L'aperçu de ce commit ; rend ce que nginx dit d'un navigateur qui le regarde."""
        x = next((x for x in self.apercus if x["sha"] == sha), None)
        if not x:
            x = {"sha": sha, "adresse": f"1.2.{len(self.apercus) + 1}"}
            self.apercus.append(x)
        x.update(etat=etat, servi=etat == "pret", maj=de_plus.pop("maj", None), **de_plus)
        return x


class Agent(Depot, AvecLab):
    """Des agents qui lancent `atboard lab`, et un appareil joué d'ici."""

    def setUp(self):
        super().setUp()
        self.planter()
        self.regler(LAB_PASSAGES=3, LAB_SUITE=[])
        self.poser(visee, "tache_ici", self.tache_ici)

    def dire(self, *argv):
        code, sortie, erreurs = self.lancer(*argv, "--json")
        return code, json.loads(sortie or erreurs)

    def mesurer(self, vue, appareil=APPAREIL["appareil"], images=60, manque=()):
        """Joue la demande proposée à ce navigateur, étape par étape. Rend ce qu'elle était."""
        mission = missions.proposer("/", vue, neuve=True)
        self.assertIsNotNone(mission, f"rien pour {vue}")
        jeton = missions.prendre(mission["id"], vue)
        for etape in mission["etapes"]:
            if etape["scenario"] in manque:
                jeton = missions.renoncer(vue, "sans_joueur", jeton=jeton)
                continue
            passages = [copy.deepcopy(PASSAGE) for _ in range(etape["protocole"]["passages"])]
            for p in passages:
                p["mesures"]["images_app"] = images
            _, jeton = missions.rendre(jeton, vue, {"conditions": {**APPAREIL, "appareil": appareil}, "passages": passages, "ajoutees": {}, "refaits": 0, "cout": 0.1})
        self.assertIsNone(jeton)
        return mission


class SaVersion(Agent):
    def test_la_tache_vise_son_commit_et_l_apercu_se_prepare(self):
        sha = self.tache("tri")
        code, dit = self.dire("mesurer", "app", "--scenario", "repos")
        self.assertEqual((code, dit["mission"]["vise"]), (3, {"vue": "apercu", "commit": sha, "taches": ["tri"]}))
        self.assertEqual(self.prepares, [sha])
        self.assertIn(f"tri ({sha[:8]})", dit["message"])
        self.assertEqual(dit["ouvrir"], f"{reglages.ORIGIN}/#lab")

    def test_seul_le_navigateur_qui_regarde_cette_version_se_la_voit_proposer(self):
        sha = self.tache("tri")
        self.dire("mesurer", "app", "--scenario", "repos")
        autre = self.servir("b" * 40)
        self.servir(sha)
        for vue in ("main", f"apercu.{autre['adresse']}", "apercu.9.9.9"):
            self.assertIsNone(missions.proposer("/", vue, neuve=True), vue)
            with self.assertRaises(missions.Refus):  # même en le demandant quand même
                missions.prendre(missions.actives()[0]["id"], vue)
        vue = f"apercu.{next(x for x in self.apercus if x['sha'] == sha)['adresse']}"
        self.assertIsNone(missions.proposer("/", vue))  # une sonde d'avant ne sait pas partir d'un chargement neuf
        self.mesurer(vue)
        code, dit = self.dire("mesurer", "app", "--scenario", "repos")
        self.assertEqual(code, 3)  # `mesurer` mesure à chaque fois ; c'est la suite qui reprend
        self.assertEqual(releves.liste()[0]["version"], {"commit": sha, "modifie": False, "vue": "apercu"})

    def test_main_ou_hors_d_une_tache(self):
        self.tache("tri")
        self.assertEqual(self.dire("mesurer", "app", "--main")[1]["mission"]["vise"]["vue"], "main")
        self.dans = self.depot
        self.assertIsNone(self.dire("mesurer", "app")[1]["mission"]["vise"])  # comme avant : la version que regarde l'appareil
        self.assertEqual(self.dire("suite")[1]["mission"]["vise"]["vue"], "main")
        self.assertEqual(self.prepares, [])
        self.assertEqual(self.dire("mesurer", "tri", "--main")[0], 1)

    def test_pas_commite_ou_pas_pousse_est_refuse_avec_quoi_faire(self):
        self.regler(WT_LIENS=[".env"])
        self.tache("tri", pousser=False)
        code, dit = self.dire("suite")
        self.assertEqual(code, 1)
        self.assertRegex(dit["message"], r"n'est pas poussé : git push -u origin HEAD, puis relance")
        git(self.dans, "push", "-q", "-u", "origin", "HEAD")
        for nom in (".env", "neuf.js"):
            with open(f"{self.dans}/{nom}", "w", encoding="utf-8") as f:
                f.write("x")
        code, dit = self.dire("suite")
        self.assertRegex(dit["message"], r"pas commités \(neuf\.js\).*Commite-les, pousse")  # le lien vers le dépôt principal n'en est pas un
        self.assertEqual((code, missions.toutes(), self.prepares), (1, [], []))

    def test_sans_apercu_seule_main_se_mesure(self):
        self.tache("tri")
        self.poser(modules, "capacites", frozenset)
        self.assertIn("--main", self.dire("suite")[1]["message"])
        self.assertEqual(self.dire("suite", "--main")[0], 3)

    def test_une_tache_sans_commit_a_elle_est_main(self):
        self.tache("tri")
        git(self.depot, "merge", "-q", "--ff-only", "tache/tri")
        self.assertEqual(self.dire("suite")[1]["mission"]["vise"]["vue"], "main")
        self.assertIn("rien à comparer", self.dire("suite", "--comparer")[1]["message"])

    def test_main_qui_avance_pendant_la_mesure_ne_compte_pas(self):
        self.dire("suite")
        jeton = missions.prendre(missions.actives()[0]["id"], "main")
        self.commiter(self.depot, "autre chose")
        envoi = {"conditions": APPAREIL, "passages": [copy.deepcopy(PASSAGE) for _ in range(3)], "ajoutees": {}, "refaits": 0, "cout": 0}
        releve, suivant = missions.rendre(jeton, "main", envoi)
        self.assertIsNone(releve)
        self.assertTrue(suivant)
        self.assertEqual(missions.actives()[0]["manques"], [{"scenario": "chargement", "raison": "la version servie a changé pendant la mesure"}])

    def test_un_apercu_qui_ne_se_prepare_pas_le_dit(self):
        sha = self.tache("tri")
        self.dire("suite")
        self.servir(sha, "echec", message="construction ratée", maj="2100-01-01T00:00:00+00:00")
        [d] = missions.toutes()
        self.assertEqual((d["etat"], d["erreur"]), ("echec", "son aperçu n'a pas pu se préparer : construction ratée"))
        self.poser(voir, "ouvrir", mock.Mock(side_effect=RuntimeError("3 aperçus déjà ouverts")))
        self.apercus.clear()
        self.assertEqual(self.dire("suite")[0], 3)  # la demande attend quand même : il se préparera quand le propriétaire l'ouvrira


class LaFile(Agent):
    def test_plusieurs_agents_font_la_queue_et_connaissent_leur_rang(self):
        shas = [self.tache(nom) for nom in ("un", "deux", "trois", "quatre")]
        rangs = []
        for nom in ("un", "deux", "trois", "quatre"):
            self.dans = f"{self.racine}/{nom}"
            rangs.append(self.dire("suite")[1]["rang"])
        self.assertEqual(rangs, [1, 2, 3, 4])
        self.assertEqual(self.prepares, shas[:2])  # les suivants prendraient la place d'un aperçu dont le tour vient avant
        self.dans = f"{self.racine}/deux"
        self.assertEqual(self.dire("suite")[1]["rang"], 2)  # relancée, elle garde sa place
        self.assertEqual(len(missions.toutes()), 4)

    def test_une_mesure_a_la_fois(self):
        un, deux = (f"apercu.{self.servir(self.tache(nom))['adresse']}" for nom in ("un", "deux"))
        for nom in ("un", "deux"):
            self.dans = f"{self.racine}/{nom}"
            self.dire("suite")
        attend = missions.proposer("/", deux, neuve=True)
        missions.prendre(missions.proposer("/", un, neuve=True)["id"], un)
        self.assertIsNone(missions.proposer("/", deux, neuve=True))
        with self.assertRaisesRegex(missions.Refus, "une autre mesure est en cours"):
            missions.prendre(attend["id"], deux)

    def test_une_tache_arretee_ou_un_commit_remplace_sort_de_la_file(self):
        self.tache("arretee")
        self.dire("suite")
        self.vivantes.clear()
        self.tache("avance")
        self.dire("suite")
        neuf = self.commiter(self.dans, "encore")
        self.tache("retiree")
        self.dire("suite")
        git(self.depot, "worktree", "remove", "--force", self.dans)
        self.assertEqual([(d["etat"], d["erreur"]) for d in missions.toutes()],
                         [("arretee", "sa tâche est arrêtée"), ("arretee", f"la tâche a un commit plus récent ({neuf[:8]})"), ("arretee", "sa tâche est arrêtée")])  # fmt: skip
        self.assertEqual(missions.actives(), [])

    def test_un_agent_n_arrete_que_les_siennes(self):
        self.tache("un")
        self.dire("suite", "--comparer")
        self.tache("deux")
        self.dire("suite", "--comparer")
        self.assertEqual(len(missions.actives()), 3)  # main n'attend qu'une fois, pour les deux
        self.dire("arreter")
        self.assertEqual([d["vise"]["taches"][0]["nom"] for d in missions.actives()], ["un", "un"])
        self.assertFalse(self.dire("arreter")[1]["arretee"])

    def test_la_garde_n_ecrit_ni_jeton_ni_dossier_la_ou_ils_se_lisent(self):
        self.tache("tri")
        self.dire("suite", "--main")
        jeton = missions.prendre(missions.actives()[0]["id"], "main")
        with open(f"{self.etat}/lab/demandes.json", encoding="utf-8") as f:
            self.assertNotIn(jeton, f.read())
        montree = json.dumps(missions.publique(missions.courante()))
        self.assertNotIn(self.racine, montree)
        self.assertNotIn("jeton", montree)


class LaSuite(Agent):
    def composer(self):
        etapes, laisses = suite.composer(cibles.toutes()["app"])
        return [e["scenario"] for e in etapes], etapes, laisses

    def test_celle_de_l_outil_puis_ce_que_declarent_les_modules(self):
        self.assertEqual(self.composer()[0], ["chargement", "repos"])
        self.poser(modules, "_lab", [("scenario", "defilement", {"titre": "Défiler", "genres": ("page",), "duree": 10, "suite": True}), ("scenario", "a-part", {"titre": "À part", "genres": ("page",)})])
        self.assertEqual(self.composer()[0], ["chargement", "repos", "defilement"])
        self.regler(LAB_SUITE=["repos", "a-part", "execution", "repos"])  # le projet choisit
        noms, _, laisses = self.composer()
        self.assertEqual((noms, laisses), (["repos", "a-part"], [("execution", "scénario inconnu pour une page")]))
        self.regler(LAB_SUITE=["execution"])
        self.assertEqual(self.dire("suite")[0], 1)
        self.assertEqual(self.dire("suite", "tri")[0], 1)  # un programme n'a pas de suite

    def test_elle_tient_en_trois_minutes(self):
        self.regler(LAB_PASSAGES=10, LAB_DUREE=60)
        longs = [("scenario", f"long-{k}", {"titre": f"Long {k}", "genres": ("page",), "suite": True}) for k in range(4)]
        for declares in ([], longs[:1], longs):
            with mock.patch.object(modules, "_lab", declares):
                noms, etapes, laisses = self.composer()
                duree = sum(cibles.secondes(cibles.choisir("app", e["scenario"])[1], e["protocole"]) for e in etapes)
                self.assertLessEqual(duree, suite.SECONDES)
                self.assertTrue(all(e["protocole"]["passages"] == 3 for e in etapes))  # en dessous, le bruit ne se connaît pas
                self.assertEqual(len(noms) + len(laisses), 2 + len(declares))

    def test_un_seul_accord_plusieurs_releves_un_bilan(self):
        sha = self.tache("tri")
        vue = f"apercu.{self.servir(sha)['adresse']}"
        self.dire("suite")
        self.mesurer(vue)
        code, dit = self.dire("suite")
        self.assertEqual((code, dit["etat"], [x["scenario"] for x in dit["scenarios"]]), (0, "finie", ["chargement", "repos"]))
        self.assertEqual(dit["version"], {"commit": sha, "vue": "apercu", "modifie": False})
        self.assertIn(f"Suite sur la tâche {sha[:8]}, iPhone · Safari 26", self.lancer("suite")[1])
        self.assertEqual(missions.actives(), [])  # déjà faite : rien ne se redemande
        self.assertEqual(self.dire("suite", "--refaire")[0], 3)

    def test_une_etape_qui_manque_n_arrete_pas_les_autres_et_se_dit(self):
        self.poser(modules, "_lab", [("scenario", "defilement", {"titre": "Défiler", "genres": ("page",), "duree": 10, "suite": True})])
        self.dire("suite")
        self.mesurer("main", manque=("defilement",))
        code, dit = self.dire("suite")
        self.assertEqual((code, [x["scenario"] for x in dit["scenarios"]]), (0, ["chargement", "repos"]))
        self.assertIn("Pas mesuré : Défiler (cette version de l'app ne joue pas ce scénario).", self.lancer("suite")[1])

    def test_attendre_rend_la_main_des_que_c_est_mesure(self):
        self.poser(demande, "PAS", 0.05)
        vrai = missions.rang

        def rang(ident):  # dès que la commande regarde la file, l'appareil mesure
            self.poser(missions, "rang", vrai)
            self.mesurer("main")
            return vrai(ident)

        self.poser(missions, "rang", rang)
        debut = time.monotonic()
        self.assertEqual(self.dire("suite", "--attendre", "30")[0], 0)
        self.assertLess(time.monotonic() - debut, 10)

    def test_en_attendant_elle_dit_tout_de_suite_quoi_demander(self):
        self.poser(demande, "PAS", 0.01)
        _, sortie, erreurs = self.lancer("suite", "--attendre", "1")
        self.assertEqual(erreurs.count("Dis au propriétaire"), 1)  # une fois, puis à chaque changement de rang
        self.assertIn("Dis au propriétaire", sortie)

    def test_refusee_sur_l_appareil_la_commande_le_dit(self):
        self.poser(demande, "PAS", 0.05)
        vrai = missions.rang

        def rang(ident):
            self.poser(missions, "rang", vrai)
            missions.renoncer("main", "refus", ident)
            return 1

        self.poser(missions, "rang", rang)
        code, dit = self.dire("suite", "--attendre", "30")
        self.assertEqual((code, dit["message"]), (1, "pas de relevé : refusée sur l'appareil"))


class AvantApres(Agent):
    def setUp(self):
        super().setUp()
        self.sha = self.tache("tri")
        self.vue = f"apercu.{self.servir(self.sha)['adresse']}"

    def test_les_deux_versions_puis_le_verdict_de_comparer(self):
        code, dit = self.dire("suite", "--comparer")
        self.assertEqual((code, [d["vise"]["vue"] for d in dit["demandes"]]), (3, ["main", "apercu"]))
        self.mesurer("main")
        code, dit = self.dire("suite", "--comparer")
        self.assertEqual((code, [d["vise"]["vue"] for d in dit["demandes"]], dit["mission"]["avec"]), (3, ["apercu"], "iPhone · Safari 26"))
        self.mesurer(self.vue, images=20)
        code, dit = self.dire("suite", "--comparer")
        self.assertEqual((code, dit["verdict"]), (5, "moins_bien") if self.moins_bien(dit) else (0, "rien_de_moins_bien"))
        self.assertEqual(dit["apres"]["commit"], self.sha)
        self.assertIn("serveur de développement", dit["reserves"][0])  # les deux ne sortent pas du même serveur
        for x in dit["scenarios"]:  # le verdict est celui de `lab comparer`, tel quel
            avant, apres = releves.trouver(x["avant"]), releves.trouver(x["apres"])
            self.assertEqual(x["comparaison"], json.loads(json.dumps(commande.comparer.comparer(avant, apres))))

    def moins_bien(self, dit):
        return any(x["verdict"] == "moins_bien" for s in dit["scenarios"] for x in s["comparaison"]["lignes"])

    def test_moins_bien_rend_le_code_5(self):
        self.dire("suite", "--comparer")
        for vue, octets in (("main", 100), (self.vue, 5000)):
            with mock.patch.dict(PASSAGE["mesures"], octets=octets, octets_script=octets):
                self.mesurer(vue)
        code, sortie, _ = self.lancer("suite", "--comparer")
        self.assertEqual(code, 5)
        self.assertIn("Verdict : au moins une mesure est moins bien que sur main.", sortie)

    def test_deux_appareils_ne_se_melangent_pas(self):
        self.dire("suite", "--comparer")
        self.mesurer("main")
        self.mesurer(self.vue, appareil=AUTRE_APPAREIL)
        code, dit = self.dire("suite", "--comparer")
        self.assertEqual((code, [d["vise"]["vue"] for d in dit["demandes"]]), (3, ["main"]))  # le dernier appareil décide : main s'y refait
        self.mesurer("main", appareil=AUTRE_APPAREIL)
        self.assertEqual(self.dire("suite", "--comparer")[0], 0)

    def test_main_deja_mesuree_se_reprend_si_c_est_le_meme_commit_et_recent(self):
        self.dire("suite", "--main")
        self.mesurer("main")
        self.assertEqual([d["vise"]["vue"] for d in self.dire("suite", "--comparer")[1]["demandes"]], ["apercu"])
        self.dire("arreter")
        with mock.patch.object(suite.time, "time", lambda vrai=time.time: vrai() + suite.RECENT + 1):
            self.assertEqual(suite.faites(cibles.toutes()["app"], suite.composer(cibles.toutes()["app"])[0], visee.de_main()), [])
        self.commiter(self.depot, "main avance")
        self.assertEqual([d["vise"]["vue"] for d in self.dire("suite", "--comparer")[1]["demandes"]], ["main", "apercu"])
        self.mesurer("main")
        self.mesurer(self.vue)
        self.assertIn("main a avancé", self.lancer("suite", "--comparer")[1])

    def test_refusee_l_autre_moitie_sort_de_la_file(self):
        self.poser(demande, "PAS", 0.05)
        vrai = missions.rang

        def rang(ident):
            self.poser(missions, "rang", vrai)
            missions.renoncer("main", "refus", ident)
            return 1

        self.poser(missions, "rang", rang)
        self.assertEqual(self.dire("suite", "--comparer", "--attendre", "20")[0], 1)
        self.assertEqual(missions.actives(), [])


class ParLaPage(Depot, Service):
    """Le geste du propriétaire, par la socket du service."""

    def setUp(self):
        super().setUp()
        self.planter()
        self.poser(reglages, "LAB_SUITE", [])
        self.lances = []
        self.poser(apercus, "disponible", lambda: True)
        self.poser(apercus, "plusieurs", lambda: True)
        self.poser(apercus, "start_preview", lambda sha, personne=True: (self.lances.append((sha, personne)), self.servir(sha, "preparation"), (sha, None))[2])
        self.poser(apercus, "choose_preview", lambda sha, proprietaire, personne=True: (f"{reglages.TEMOIN_VUE}=apercu.{next(x['adresse'] for x in self.apercus if x['sha'] == sha)}", None))
        self.allumer()

    def demander_la_suite(self, vise):
        cible = cibles.toutes()["app"]
        return missions.demander(cible, suite.composer(cible)[0], vise=vise, suite=True)["id"]

    def entetes(self, route, data, cookie=""):
        """(code, réponse, Set-Cookie) : `ici` ne rend pas les en-têtes."""
        from tests.test_page import UnixConnection

        conn = UnixConnection(self.path)
        conn.request("POST", route, body=json.dumps(data), headers={"Cookie": f"sid=proprietaire-0123456789; {cookie}", "Origin": reglages.ORIGIN})
        res = conn.getresponse()
        dit, pose = json.loads(res.read()), res.headers.get("Set-Cookie") or ""
        res.close()
        conn.close()
        return res.status, dit, pose

    def test_ouvrir_mene_a_la_bonne_version(self):
        sha = self.tache("tri")
        ident = self.demander_la_suite(visee.de_la_tache(self.tache_ici()))
        [d] = self.ici("demandes")[1]["demandes"]
        self.assertEqual((d["id"], d["rang"], d["vise"]["taches"], d["apercu"], d["suite"]), (ident, 1, ["tri"], "absent", True))
        self.assertGreater(d["secondes"], 60)
        self.assertEqual(self.ici("ouvrir", {"id": ident})[0], 202)
        self.assertEqual(self.ici("ouvrir", {"id": ident})[0], 202)
        self.assertEqual(self.lances, [(sha, False)])  # une seule préparation, et ce n'est pas quelqu'un qui vient voir
        adresse = self.servir(sha)["adresse"]
        code, dit, pose = self.entetes("/__versions/lab/ouvrir", {"id": ident})
        self.assertEqual((code, dit["ouvrir"], pose), (200, f"{reglages.APP_SERVIE}/", f"{reglages.TEMOIN_VUE}=apercu.{adresse}"))
        self.assertEqual(self.app("GET", "mission?suite=1&page=/", vue="main")[1]["mission"], None)
        mission = self.app("GET", "mission?suite=1&page=/", vue=f"apercu.{adresse}")[1]["mission"]
        self.assertEqual((mission["id"], mission["pour"], [e["scenario"] for e in mission["etapes"]]), (ident, f"tri ({sha[:8]})", ["chargement", "repos"]))

    def test_rien_d_autre_qu_une_demande_ne_s_ouvre(self):
        self.assertEqual(self.ici("ouvrir", {})[0], 409)
        self.demander_la_suite(visee.de_main())
        self.assertEqual(self.ici("ouvrir", {"id": "a" * 40})[0], 409)
        self.assertEqual(self.ici("ouvrir", {})[1]["ouvrir"], f"{reglages.APP_SERVIE}/__vue/main")
        self.assertEqual(self.ask("POST", "lab/ouvrir", body="{}", Origin=reglages.APP_SERVIE)[0], 403)  # le code d'un aperçu ne change pas de version

    def test_un_appareil_pret_le_devient_depuis_la_page_seulement(self):
        self.assertEqual(self.ask("POST", "lab/pret", body="{}", Origin=reglages.APP_SERVIE)[0], 403)
        self.assertEqual(self.app("POST", "pret", {})[0], 404)
        self.assertIsNone(accord.constater())
        code, dit, pose = self.entetes("/__versions/lab/pret", {})
        self.assertEqual(code, 200)
        self.assertAlmostEqual(dit["pret"], time.time() + 3600, delta=5)
        self.assertRegex(pose, rf"^{accord.TEMOIN}=[\w-]{{32}}; Path=/; Max-Age=3600; Secure; HttpOnly; SameSite=Lax$")
        cookie = pose.split(";")[0]
        with open(f"{self.tmp.name}/lab/accord.json", encoding="utf-8") as f:
            self.assertNotIn(cookie.split("=", 1)[1], f.read())
        siens = {"Cookie": f"sid=proprietaire-0123456789; {cookie}"}
        self.assertTrue(self.app("GET", "mission?suite=1&page=/", **siens)[1]["pret"])
        self.assertIsNone(self.app("GET", "mission?suite=1&page=/")[1]["pret"])  # un autre appareil
        self.assertTrue(self.ici("demandes")[1]["autre"])
        self.assertEqual(self.app("POST", "fini", {})[0], 200)  # un autre appareil n'arrête pas celui-ci
        self.assertTrue(accord.constater())
        self.app("POST", "fini", {}, **siens)
        self.assertIsNone(accord.constater())

    def test_un_appareil_pret_apprend_qu_une_autre_version_attend(self):
        self.tache("tri")
        self.demander_la_suite(visee.de_la_tache(self.tache_ici()))
        dit = self.app("GET", "mission?suite=1&page=/", vue="main")[1]
        self.assertEqual(dit, {"mission": None, "pret": None, "ailleurs": f"{reglages.ORIGIN}/#lab=suite"})
        self.assertEqual(self.app("GET", "mission?page=/", vue="main")[1], {"mission": None})  # la réponse d'avant, pour une sonde d'avant

    def test_refuser_ou_arreter_reprend_l_accord(self):
        for raison, tient in (("refus", False), ("arret", False), ("geste", True)):
            cookie = self.entetes("/__versions/lab/pret", {})[2].split(";")[0]
            siens = {"Cookie": f"sid=proprietaire-0123456789; {cookie}"}
            ident = self.demander_la_suite(visee.de_main())
            corps = {"id": ident} if raison == "refus" else {"jeton": self.app("POST", "prendre", {"id": ident}, **siens)[1]["jeton"]}
            self.assertEqual(self.app("POST", "renoncer", {**corps, "raison": raison}, **siens)[0], 200)
            self.assertEqual(bool(accord.constater()), tient, raison)
            self.ici("arreter", {})

    def test_l_accord_finit_seul_et_ses_bornes_tiennent(self):
        for voulu, minutes in ((60, 60), (1, 5), (100_000, 480)):
            self.poser(reglages, "LAB_ACCORD", voulu)
            accord.donner()
            self.assertAlmostEqual(accord.constater()["jusqu"], time.time() + 60 * minutes, delta=5)
        self.poser(accord.time, "time", lambda vrai=time.time: vrai() + 30_000)
        self.assertIsNone(accord.constater())

    def test_un_jeton_par_etape(self):
        ident = self.demander_la_suite(visee.de_main())
        premier = self.app("POST", "prendre", {"id": ident})[1]["jeton"]
        envoi = {"conditions": APPAREIL, "passages": [copy.deepcopy(PASSAGE) for _ in range(2)], "ajoutees": {}, "refaits": 0, "cout": 0.1}
        code, dit = self.app("POST", "releve", {"jeton": premier, **envoi})
        self.assertEqual(code, 200, dit)
        self.assertNotEqual(dit["suivant"], premier)
        self.assertEqual(self.app("POST", "releve", {"jeton": premier, **envoi})[0], 409)
        self.assertIsNone(self.app("POST", "releve", {"jeton": dit["suivant"], **envoi})[1]["suivant"])
        self.assertEqual(len(releves.liste()), 2)


class LaConsigne(unittest.TestCase):
    """Ce qu'une tâche en apprend au départ (taches/lancement.py)."""

    poser = Depot.poser

    def test_le_lab_ne_se_dit_qu_allume(self):
        self.poser(reglages, "INSTALLE", True)
        textes = lambda: (lancement.accueil("t"), lancement.contexte("t", "tache/t", {"number": 7}, "/w/t"))  # noqa: E731
        for texte in textes():
            self.assertNotIn(" lab ", texte)
        with mock.patch.object(reglages, "LAB", True):
            for capacites, dit in (({"apercu"}, "atboard lab suite --comparer --attendre 1800 en tâche de fond"), (set(), "atboard lab mesurer <cible>")):
                with mock.patch.object(modules, "capacites", lambda c=frozenset(capacites): c):
                    neuve, reprise = textes()
                for texte in (neuve, reprise):
                    self.assertIn(dit, texte)
                    self.assertIn("une fois le travail fini, jamais après chaque retouche", texte)
                    self.assertNotIn("\n", texte)
                self.assertEqual(transcription.ATBOARD_APRES.sub("", "ma consigne\n\n" + neuve), "ma consigne")

    def test_la_branche_principale_a_le_nom_des_reglages(self):
        """« main » est la vue de nginx, pas le nom de la branche."""
        self.poser(reglages, "BRANCHE", "trunk")
        self.assertEqual((visee.de_main()["vue"], visee.en_clair(visee.de_main())), ("main", "trunk"))
        with mock.patch.object(reglages, "LAB", True), mock.patch.object(modules, "capacites", lambda: frozenset({"apercu"})):
            self.assertIn("entre trunk et ta version", lancement.accueil("t"))


if __name__ == "__main__":
    unittest.main()
