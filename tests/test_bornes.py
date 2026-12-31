"""Ce qu'un agent peut demander d'aperçus (atboard/apercu/bornes.py) : un délai, un nombre par jour, jamais deux fois une version qui a échoué ; un
refus ne coûte sa place à personne. Et ce qu'un module du projet sait de la demande.

    python3 -m unittest tests.test_bornes
"""

import os
import subprocess
import sys
import time
import unittest
from unittest import mock

from atboard.apercu import bornes, commande, etat, ouverts
from atboard.socle import commun, modules, reglages
from atboard.taches import apercus_seuls
from tests import OUTIL, test_apercus
from tests.test_apercus import A, B, C, D

RECUES = []


def curieuse(sha, adresse, demande=None):
    RECUES.append(demande)
    if demande["origine"] in REFUSES:
        raise ouverts.Refus("le quota de constructions est atteint", quand=time.time() + 3600, en_attendant="lance les tests ciblés")
    test_apercus.preparer(sha, adresse)


def curieuse_a_un_commit(argv, demande=None):
    RECUES.append((argv, demande))


REFUSES = set()


class Agent(test_apercus.Machine):
    MAX = 2

    def setUp(self):
        super().setUp()
        RECUES.clear()
        REFUSES.clear()
        self.poser(reglages, "AJUSTES", f"{self.tmp}/ajustes.json")

    def agent(self, sha, tache="tri", **options):
        return ouverts.demander(sha, origine=bornes.AGENT, tache=tache, **options)

    def passe(self, minutes):
        """Ses demandes ont ce temps de plus."""
        bornes._changer(lambda vu: [d.update(t=d["t"] - 60 * minutes) for d in vu["demandes"]])


class Delai(Agent):
    def test_deux_neufs_trop_proches_et_la_place_de_personne_n_est_prise(self):
        self.ouvrir(A)
        self.ouvrir(B)
        self.agent(C)
        self.peupler(self.servir(C))
        ouverts.noter(C, etat="pret")
        avant = self.servis()
        with self.assertRaises(bornes.Refus) as refus:
            self.agent(D)
        dit = refus.exception
        self.assertEqual((self.servis(), self.x(D), [s for s, _ in self.prepares if s == D]), (avant, None, []))
        self.assertIn("« tri » a demandé un aperçu neuf il y a 1 min, et il en faut 10 entre deux ; redemande ", str(dit))
        self.assertIn(f"ta version {C[:8]} répond toujours à http://127.{self.x(C)['adresse']}:", dit.en_attendant)
        self.assertAlmostEqual(dit.quand, time.time() + 600, delta=5)
        self.assertEqual(self.agent(C)["etat"], "pret")  # déjà prêt : il ne compte pas
        self.assertEqual(self.agent(D, tache="autre")["etat"], "preparation")  # une autre tâche a son délai à elle
        ouverts.fermer(D)
        self.passe(10)
        self.assertEqual(self.agent(D)["etat"], "preparation")

    def test_tant_par_jour(self):
        commun.ecrire_json(reglages.AJUSTES, {"apercu.agent_delai": 0, "apercu.agent_par_jour": 2})
        for sha in (A, B):
            self.agent(sha)
            ouverts.fermer(sha)
        self.passe(60)
        with self.assertRaisesRegex(bornes.Refus, "déjà demandé 2 aperçus neufs en 24 h, pour 2 permis") as refus:
            self.agent(C)
        self.assertAlmostEqual(refus.exception.quand, time.time() + 23 * 3600, delta=5)
        self.passe(23 * 60 + 1)
        self.agent(C)
        commun.ecrire_json(reglages.AJUSTES, {"apercu.agent_delai": 0, "apercu.agent_par_jour": 0})
        ouverts.fermer(C)
        self.agent(D)  # tout éteint : aucune borne

    def test_jamais_une_personne_ni_main_ni_l_outil_ni_ce_qui_est_deja_construit(self):
        self.agent(A)
        self.poser(ouverts, "tetes_de_main", lambda: {B})
        self.assertEqual(self.agent(B)["etat"], "preparation")
        ouverts.fermer(A)
        ouverts.demander(C, personne=True)
        ouverts.fermer(C)
        ouverts.demander(C, seul=True)
        ouverts.fermer(C)
        ouverts.construits([D])
        self.assertEqual(self.agent(D)["etat"], "preparation")
        self.assertEqual([d["sha"] for d in bornes._lire()["demandes"]], [A, B])

    def test_un_etat_qui_ne_s_ecrit_pas_n_empeche_rien(self):
        with open(f"{self.tmp}/fichier", "w", encoding="utf-8"):
            self.poser(reglages, "STATE", f"{self.tmp}/fichier")
        with mock.patch.object(commun, "dire"):
            self.assertEqual(self.agent(A)["etat"], "preparation")

    def test_l_heure_se_lit(self):
        minuit = time.mktime(time.strptime("2026-03-10 00:00", "%Y-%m-%d %H:%M"))
        with mock.patch.object(bornes.time, "time", lambda: minuit + 22 * 3600):
            self.assertEqual([bornes.heure(minuit + h * 3600) for h in (23, 30, 80)], ["à 23:00", "demain à 06:00", "le 13/03 à 08:00"])


class Echec(Agent):
    def rater(self, sha, **plus):
        self.agent(sha)
        ouverts.noter(sha, etat="echec", message="npm : 1", **plus)
        self.peupler(ouverts.unites(sha)[0])

    def test_la_meme_version_ne_repart_pas_la_suivante_si(self):
        self.rater(A, journal="\x1b[31mavant\x1b[0m\n\n" + "\n".join(f"ligne {n}" for n in range(60)) + "\nerreur : tri.ts:4\n")
        for refaire in (False, True):
            x = self.agent(A, refaire=refaire)
            self.assertEqual((x["etat"], x["message"], len(self.prepares)), ("echec", "npm : 1", 1))
            self.assertIn("ne repart pas pour un agent", x["refus"]["pourquoi"])
        journal = x["journal"].split("\n")
        self.assertEqual((len(journal), journal[-1], "\x1b" in x["journal"]), (bornes.LIGNES, "erreur : tri.ts:4", False))
        self.assertNotIn("journal", ouverts.constater()["apercus"][0])  # une session qui n'est pas la sienne lit la page aussi
        self.assertEqual(self.agent(B)["etat"], "preparation")  # sans attendre le délai
        ouverts.fermer(A)  # l'échec fermé, puis oublié de la liste : l'agent ne le relance pas pour autant
        x = self.agent(A, refaire=True)
        self.assertEqual((x["etat"], x["message"], x["journal"].split("\n")[-1], self.x(A)), ("echec", "npm : 1", "erreur : tri.ts:4", None))

    def test_une_personne_la_retente_et_l_agent_la_retrouve(self):
        self.rater(A)
        self.assertEqual(ouverts.demander(A, refaire=True)["etat"], "preparation")
        self.peupler(self.servir(A))
        ouverts.noter(A, etat="pret")
        ouverts.fermer(A)
        self.passe(10)
        self.assertEqual(self.agent(A)["etat"], "preparation")


class DeQui(Agent):
    def setUp(self):
        super().setUp()
        self.poser(modules, "plusieurs_apercus", lambda: ("tests.test_bornes:curieuse", "tests.test_apercus:ranger"))

    def test_le_module_sait_de_qui_vient_la_demande(self):
        self.agent(A, branche="tache/tri", pr=7)
        ouverts.demander(B)
        ouverts.fermer(B)
        ouverts.demander(B, seul=True)
        self.assertEqual([(d["origine"], d["tache"]) for d in RECUES], [("agent", "tri"), ("personne", ""), ("outil", "")])
        self.assertEqual(RECUES[0], {"origine": "agent", "tache": "tri", "libelle": A[:7], "branche": "tache/tri", "pr": 7, "refaire": False})

    def test_son_refus_ne_change_rien(self):
        self.ouvrir(A)
        self.ouvrir(B)
        REFUSES.add("agent")
        with self.assertRaisesRegex(ouverts.Refus, "le quota de constructions est atteint ; redemande .* En attendant : lance les tests ciblés"):
            self.agent(C)
        self.assertEqual((self.servis(), self.arrets, self.x(C)), ({A, B}, [], None))
        self.assertEqual(bornes._lire(), {"demandes": [], "echecs": {}})  # ni une demande de plus, ni un échec de cette version
        ouverts.demander(C)  # une personne, elle, l'ouvre : c'est là qu'un autre cède
        self.assertEqual(len(self.servis()), 1)

    def test_un_echec_reste_montre_quand_le_module_refuse_de_le_retenter(self):
        REFUSES.add("personne")
        with ouverts._changer() as state:
            state["apercus"][A] = {"sha": A, "etat": "echec", "message": "npm : 1", "adresse": "1.2.3", "maj": commun.now_iso()}
        with self.assertRaises(ouverts.Refus):
            ouverts.demander(A, refaire=True)
        self.assertEqual((self.x(A)["etat"], self.x(A)["message"]), ("echec", "npm : 1"))

    def test_un_module_qui_casse_ne_coute_sa_place_a_personne(self):
        self.ouvrir(A)
        self.ouvrir(B)
        self.poser(modules, "plusieurs_apercus", lambda: ("tests.test_bornes:absente", ""))
        self.assertEqual((ouverts.demander(C)["etat"], self.servis()), ("echec", {A, B}))

    def test_celui_qui_doit_ceder_ne_s_eteint_pas(self):
        self.ouvrir(A)
        self.ouvrir(B)
        self.poser(commun, "run", lambda cmd, **_: self.arreter(cmd[2]) if A[:12] not in cmd[2] else None)
        with self.assertRaisesRegex(RuntimeError, "ne s'éteint pas"):
            ouverts.demander(C)
        self.assertIsNone(self.x(C))  # pas un de plus que permis


class Commande(test_apercus.Depot):
    def setUp(self):
        super().setUp()
        self.poser(bornes, "qui", lambda: (bornes.AGENT, "tri"))

    def test_un_agent_lit_le_refus_et_la_fin_du_journal(self):
        self.json("tri")
        ouverts.noter(self.tri, etat="echec", message="npm : 1", journal="tri.ts:4 : erreur")
        code, dit = self.json("tri", "--refaire")
        self.assertEqual((code, dit["etat"], dit["message"], dit["journal"], dit["refus"]["quand"]), (1, "echec", "npm : 1", "tri.ts:4 : erreur", None))
        dit = self.dire("tri")[1]
        self.assertIn("La fin de son journal :\n  tri.ts:4 : erreur\nCette version a déjà échoué : elle ne repart pas pour un agent : corrige, commite", dit)
        self.assertNotIn("--refaire", dit)
        self.assertEqual(self.json("tri", "--refaire", "--personne")[1]["etat"], "preparation")  # la page
        ouverts.fermer(self.tri)
        bornes._changer(lambda vu: vu.update(echecs={}))
        code, dit = self.json("tri")
        self.assertEqual((code, dit["etat"], dit["sha"]), (1, "echec", None))
        self.assertRegex(dit["refus"]["quand"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertIn("redemande ", dit["message"])

    def test_devant_un_module_qui_ne_sert_qu_un_commit(self):
        self.poser(modules, "plusieurs_apercus", lambda: None)
        self.poser(modules, "commandes", lambda: {"apercu": ("tests.test_bornes:curieuse_a_un_commit", "")})
        self.poser(ouverts, "tetes_de_main", lambda: {self.main})
        RECUES.clear()
        self.json("tri")
        self.assertEqual((RECUES[0][0], RECUES[0][1]["origine"], RECUES[0][1]["tache"]), ([self.tri, "--detache"], "agent", "tri"))
        self.assertIn("il en faut 10 entre deux", self.json("tri")[1]["message"])
        with self.assertRaises(bornes.Refus):
            self.dire("tri", "--detache")  # sans --json aussi
        self.dire("--a-lui")
        etat.ecrire(etat="echec", sha=self.tri, message="npm : 1", journal="fin")
        code, dit = self.dire("tri")
        self.assertEqual((code, "npm : 1" in dit, "  fin\n" in dit, len(RECUES)), (1, True, True, 2))
        etat.ecrire(etat="pret", sha=self.tri)
        self.assertIsNone(bornes.echec_de(self.tri))

    def test_l_apercu_prepare_d_avance_se_passe_de_l_accord_du_module(self):
        self.poser(apercus_seuls, "NOTES", f"{self.tmp}/seuls.json")
        voulu = {"sha": self.tri, "pr": 7, "branche": "tache/tri", "libelle": "#7"}
        for nom, valeur in (("ouverts_ici", lambda: []), ("jamais", lambda: None), ("attendues", lambda: [7]), ("pas_maintenant", lambda vus: None), ("_choisir", lambda prs: voulu)):
            self.poser(apercus_seuls, nom, valeur)
        self.poser(modules, "capacites", lambda: {"apercu"})
        self.poser(modules, "plusieurs_apercus", lambda: ("tests.test_bornes:curieuse", ""))
        REFUSES.add("outil")
        self.addCleanup(REFUSES.clear)
        os.makedirs(reglages.STATE, exist_ok=True)
        self.assertIn(f"Aperçu de la PR #7 ({self.tri[:8]}) : le quota de constructions est atteint", apercus_seuls.tour(True)[0])
        self.assertIn(self.tri, apercus_seuls.notes())  # il ne redemande pas à chaque tour


class Qui(unittest.TestCase):
    def test_une_session_d_agent_se_reconnait_ou_qu_il_se_soit_mis(self):
        dit = f"import sys; sys.path.insert(0, {OUTIL!r}); import tests; from atboard.apercu import bornes; from atboard.socle import reglages; reglages.WT_PREFIXES = (sys.argv[1] + '/wt/',); print(*bornes.qui())"
        with test_apercus.tempfile.TemporaryDirectory() as tmp:
            os.makedirs(f"{tmp}/wt/tri/src")
            env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}

            def lancer(ou, **plus):
                return subprocess.run([sys.executable, "-c", dit, tmp], cwd=ou, env={**env, **plus}, capture_output=True, text=True, check=True).stdout.split()

            self.assertEqual(lancer(f"{tmp}/wt/tri/src"), ["agent", "tri"])
            self.assertEqual((lancer(tmp), lancer(tmp, CLAUDECODE="1")), (["personne"], ["agent"]))
            ailleurs = subprocess.run(["sh", "-c", f"(cd {tmp}; {sys.executable} -c \"$0\" {tmp}; true); true", dit], cwd=f"{tmp}/wt/tri", env=env, capture_output=True, text=True, check=True)
            self.assertEqual(ailleurs.stdout.split(), ["agent", "tri"])  # sa session, elle, est restée dans son worktree


if __name__ == "__main__":
    unittest.main()
