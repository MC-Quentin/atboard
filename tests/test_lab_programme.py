"""Le Lab mesure un programme : un cgroup écrit pour l'essai, de vrais processus lancés ici, de vraies commandes.

    python3 -m unittest tests.test_lab_programme
"""

import contextlib
import io
import os
import subprocess
import sys
import threading
import time
from unittest import mock

from atboard.lab import cibles, programme, releves, sources
from atboard.socle import commun, modules
from tests.test_lab import AvecLab

CALME = {"etat": "calme", "cause": "memoire", "charge": 0.1, "coeurs": 4, "memoire_mo": 7939}
COURT = {"chauffe": 0, "duree": 0.3, "passages": 2}


def ecrire(dossier, **fichiers):
    os.makedirs(dossier, exist_ok=True)
    for nom, texte in fichiers.items():
        with open(f"{dossier}/{nom.replace('__', '.')}", "w", encoding="utf-8") as f:
            f.write(texte)


class Mesurer(AvecLab):
    def setUp(self):
        super().setUp()
        self.regler(MAIN=self.etat)
        self.machine = dict(CALME)
        for cible, remplacant in ((programme.mesure, {"machine": lambda: self.machine}), (sources.Carte, {"source": "", "lire": lambda _: None})):
            change = mock.patch.multiple(cible, **remplacant)
            change.start()
            self.addCleanup(change.stop)

    def mesurer(self, nom, protocole=COURT, scenario="", **autres):
        with contextlib.redirect_stderr(io.StringIO()):
            return programme.mesurer(*cibles.choisir(nom, scenario), dict(protocole), **autres)

    def commande(self, *argv):
        self.regler(LAB_CIBLES={"tri": {"genre": "commande", "commande": list(argv)}})


class Service(Mesurer):
    def setUp(self):
        super().setUp()
        self.cgroup = f"{self.etat}/cgroup/system.slice/mon-api.service"
        self.regler(CGROUPS=f"{self.etat}/cgroup", DOCKER=f"{self.etat}/docker")
        ecrire(self.cgroup, cpu__stat="usage_usec 1000000\nuser_usec 1\n", memory__current=str(300 << 20), memory__stat=f"anon 1\ninactive_file {100 << 20}\n",
               io__stat="8:0 rbytes=1000 wbytes=2000 rios=1 wios=1\n8:16 rbytes=500 wbytes=0\n", cgroup__procs="")  # fmt: skip

    def test_les_compteurs_d_un_cgroup(self):
        source = sources.ouvrir(cibles.toutes()["api"])
        self.assertEqual(source.compteurs(), {"processeur": 1.0, "lectures": 1500, "ecritures": 2000})
        self.assertEqual(source.jauges(), {"processus": 0, "memoire": 200 * (1 << 20) / sources.MO})

    def test_une_mesure_absente_dit_pourquoi_et_ne_vaut_pas_zero(self):
        os.unlink(f"{self.cgroup}/io.stat")
        r = self.mesurer("api")
        self.assertEqual(r["mesures"]["processeur"]["valeur"], 0)  # mesuré : il n'a rien fait
        self.assertNotIn("lectures", r["mesures"])
        self.assertIn("io.stat", r["absents"]["lectures"])
        self.assertIn("IPAccounting", r["absents"]["reseau_recu"])
        self.assertIn("ne donne pas", r["absents"]["carte_graphique"])
        self.assertEqual(r["version"]["commit"], None)  # la version d'un service qui tourne n'est pas connue : elle ne s'invente pas
        self.assertEqual(r["protocole"], COURT)

    def test_un_service_arrete_ou_inconnu(self):
        self.regler(LAB_CIBLES={"api": {"genre": "service", "unite": "absente.service"}, "base": {"genre": "conteneur", "nom": "base"}})
        for nom, dit in (("api", "absente.service ne tourne pas"), ("base", "aucun conteneur")):
            with self.assertRaisesRegex(RuntimeError, dit):
                self.mesurer(nom)
            self.assertEqual(programme.constater()["etat"], "echec")

    def test_un_compteur_qui_repart_de_zero_ne_donne_pas_de_chiffre(self):
        vus = iter([{"processeur": 5.0}, {"processeur": 0.1}, {"processeur": 0.1}, {"processeur": 0.2}, {"processeur": 0.2}, {"processeur": 0.3}])
        with mock.patch.object(sources.Cgroup, "compteurs", lambda _: next(vus)):
            r = self.mesurer("api")
        self.assertIn("redémarré", r["avertissements"][0])
        self.assertEqual(len(r["mesures"]["processeur"]["passages"]), 2)
        toujours = iter([5.0, 0.1] * 9)
        with mock.patch.object(sources.Cgroup, "compteurs", lambda _: {"processeur": next(toujours)}), self.assertRaisesRegex(RuntimeError, "redémarre"):
            self.mesurer("api")

    def test_un_conteneur_se_trouve_par_son_nom(self):
        ici = "/".join(["", "docker", "abc"])
        ecrire(f"{self.etat}/cgroup{ici}", cpu__stat="usage_usec 1\n", memory__current="0", memory__stat="", io__stat="", cgroup__procs="")
        os.makedirs(f"{self.etat}/docker/abc")
        commun.ecrire_json(f"{self.etat}/docker/abc/config.v2.json", {"Name": "/base", "State": {"Pid": os.getpid()}})
        vrai = commun.lire
        with mock.patch.object(commun, "lire", lambda chemin, *a: f"0::{ici}\n" if chemin == f"/proc/{os.getpid()}/cgroup" else vrai(chemin, *a)):
            self.assertEqual(sources.cgroup_du_conteneur("base"), (f"{self.etat}/cgroup{ici}", os.getpid()))
        commun.ecrire_json(f"{self.etat}/docker/abc/config.v2.json", {"Name": "/base", "State": {"Pid": 0}})
        with self.assertRaisesRegex(RuntimeError, "arrêté"):
            sources.cgroup_du_conteneur("base")


class DesProcessus(Mesurer):
    def setUp(self):
        super().setUp()
        self.marque = f"lab-essai-{os.getpid()}"
        code = "import time\nb = bytearray(30_000_000)\nfor i in range(0, len(b), 4096): b[i] = 1\nprint('pret', flush=True)\nwhile True: sum(range(20000)); time.sleep(0.001)"
        self.fils = subprocess.Popen([sys.executable, "-c", code, self.marque], stdout=subprocess.PIPE)
        self.addCleanup(self.fils.stdout.close)
        self.addCleanup(self.fils.wait)
        self.addCleanup(self.fils.kill)
        self.fils.stdout.readline()
        self.regler(LAB_CIBLES={"atelier": {"genre": "processus", "motif": self.marque}})

    def test_un_vrai_processus(self):
        r = self.mesurer("atelier", scenario="usage")
        self.assertGreater(r["mesures"]["processeur"]["valeur"], 0)
        self.assertGreater(r["mesures"]["memoire"]["valeur"], 25)
        self.assertEqual(r["mesures"]["processus"]["valeur"], 1)
        self.assertIn("par processus", r["absents"]["reseau_recu"])
        self.assertEqual(r["poids"][0]["part"], 100)
        self.assertNotIn(self.marque, str(r["poids"]))  # le nom du programme, jamais ses arguments
        self.assertIsNotNone(r["cout"]["valeur"])
        self.assertEqual(releves.lire(r["id"]), r)

    def test_le_lab_ne_se_mesure_pas_lui_meme(self):
        vus = sources.du_motif(".")()  # toute la machine
        self.assertNotIn(os.getpid(), vus)
        self.assertNotIn(os.getppid(), vus)

    def test_une_seule_mesure_a_la_fois_et_un_arret_a_tout_moment(self):
        finie = []

        def longue():
            try:
                self.mesurer("atelier", {"chauffe": 0, "duree": 30, "passages": 3})
            except programme.Arretee as exc:
                finie.append(exc)

        fil, debut = threading.Thread(target=longue), time.monotonic()
        fil.start()
        while programme.constater().get("etape") != "passage" and time.monotonic() - debut < 10:
            time.sleep(0.02)
        with self.assertRaises(programme.Occupee):
            self.mesurer("atelier")
        self.assertEqual(self.lancer("mesurer", "atelier")[0], 4)
        self.assertTrue(programme.arreter())
        fil.join(10)
        self.assertEqual(len(finie), 1)
        self.assertLess(time.monotonic() - debut, 15)
        self.assertEqual(programme.constater()["etat"], "arretee")
        self.assertEqual(releves.liste(), [])  # une mesure coupée ne laisse pas de relevé
        self.assertFalse(programme.arreter())

    def test_une_machine_chargee_est_dite(self):
        self.machine.update(etat="chargee", cause="processeur")
        self.assertEqual(self.mesurer("atelier")["avertissements"], ["machine chargée au départ (processeur)"])
        self.machine.update(etat="calme", charge=4.0)
        self.assertIn("déjà occupée", self.mesurer("atelier")["avertissements"][0])

    def test_ce_qu_un_module_ajoute(self):
        faits, compte = [], iter(range(0, 1000, 5))
        ici = {"agir": lambda cible, secondes, arret: faits.append((cible, arret.wait(secondes))), "file": lambda cible: 7, "traites": lambda cible: next(compte), "casse": lambda cible: 1 / 0,
               "rate": lambda *a: 1 / 0}  # fmt: skip
        modules.lab("scenario", "rafale", genres=("processus",), agir="ici:agir")
        modules.lab("scenario", "casse", genres=("processus",), agir="ici:rate")
        modules.lab("mesure", "file", lire="ici:file", sens="moins")
        modules.lab("mesure", "traites", lire="ici:traites", cumul=True, sens="plus")
        modules.lab("mesure", "casse", lire="ici:casse")
        with mock.patch.object(programme, "_fonction", lambda chemin: ici[chemin.partition(":")[2]]):
            r = self.mesurer("atelier", scenario="rafale")
            with self.assertRaisesRegex(RuntimeError, "« casse » a échoué"):
                self.mesurer("atelier", scenario="casse")
        self.assertEqual([cible for cible, _ in faits], ["atelier"] * 2)
        self.assertEqual(r["mesures"]["app_file"]["valeur"], 7)
        self.assertEqual(r["mesures"]["app_traites"]["passages"], [5, 5])
        self.assertIn("module", r["absents"]["app_casse"])


class UneCommande(Mesurer):
    def test_elle_se_relance_pendant_tout_le_passage(self):
        self.commande(sys.executable, "-c", "b = bytearray(20_000_000)\nfor i in range(0, len(b), 4096): b[i] = 1")
        r = self.mesurer("tri", {"chauffe": 0, "duree": 1, "passages": 2})
        self.assertGreaterEqual(r["protocole"]["executions"], 2)
        self.assertGreater(r["mesures"]["duree"]["valeur"], 5)
        self.assertGreater(r["mesures"]["memoire_pic"]["valeur"], 20)
        self.assertEqual(set(r["mesures"]), {"duree", "temps_processeur", "memoire_pic", "processus", "lu", "ecrit"})

    def test_celle_qui_echoue_ne_donne_pas_de_chiffre(self):
        self.commande(sys.executable, "-c", "import sys; sys.exit('la base est absente')")
        with self.assertRaisesRegex(RuntimeError, "a rendu 1 : la base est absente"):
            self.mesurer("tri")
        self.commande("programme-qui-n-existe-pas")
        with self.assertRaisesRegex(RuntimeError, "ne se lance pas"):
            self.mesurer("tri")
        self.assertEqual(releves.liste(), [])

    def test_celle_qui_dure_trop_est_tuee_avec_ce_qu_elle_a_lance(self):
        temoin = f"{self.etat}/enfant"
        self.commande("sh", "-c", f"sleep 60 & echo $! > {temoin}; wait")
        with mock.patch.object(cibles, "DUREE_MAX", 0.5), self.assertRaisesRegex(RuntimeError, "dure plus de"):
            self.mesurer("tri")
        enfant = commun.lire(temoin).strip()
        fin = time.monotonic() + 5
        while (sources.champs(enfant) or ["Z"])[0] != "Z" and time.monotonic() < fin:
            time.sleep(0.05)
        self.assertEqual((sources.champs(enfant) or ["Z"])[0], "Z")

    def test_elle_se_lance_dans_le_worktree_de_l_agent(self):
        tache = f"{self.etat}/taches/essai"
        os.makedirs(tache + "/profond")
        self.regler(WT_PREFIXES=[f"{self.etat}/taches/"])
        with mock.patch.object(os, "getcwd", lambda: tache + "/profond"):
            self.assertEqual(programme._arbre(), tache)
        with mock.patch.object(os, "getcwd", lambda: "/"):
            self.assertEqual(programme._arbre(), self.etat)


class Suivre(AvecLab):
    def test_une_mesure_dont_le_programme_est_mort_a_echoue(self):
        releves.dossier()
        commun.ecrire_json(f"{self.etat}/lab/machine.json", {"etat": "en_cours", "cible": "api", "pid": 2**22 + 1, "depart": "1", "debut": time.time()})
        self.assertEqual(programme.constater()["etat"], "echec")

    def test_une_mesure_demandee_par_la_page_qui_ne_demarre_pas(self):
        c, s = cibles.choisir("api")
        programme.annoncer(c, s, cibles.protocole(s))
        with self.assertRaises(programme.Occupee):
            programme.annoncer(c, s, cibles.protocole(s))
        with mock.patch.object(programme, "DEMARRE", -1):
            self.assertIn("démarré", programme.constater()["erreur"])

    def test_un_arret_demande_pendant_qu_elle_demarre_vaut_pour_elle_seule(self):
        c, s = cibles.choisir("tri")
        programme.annoncer(c, s, cibles.protocole(s))
        self.assertTrue(programme.arreter())
        with self.assertRaises(programme.Arretee), programme._seule():
            programme._tenir(0)
        programme.rater("arrêtée")
        with programme._seule():
            programme._tenir(0)  # la suivante n'en sait rien
