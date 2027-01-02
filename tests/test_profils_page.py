"""Un profil demandé au terminal : qui a le droit, ce que devient ce qu'envoie l'app. Et la sonde qui profile, dans Node.

    python3 -m unittest tests.test_profils_page
"""

import copy
import json
import os
import subprocess
import unittest

from atboard.lab import cibles, classer, missions, profils, recevoir_profil, releves
from atboard.lab.noms import Nom
from tests import NODE, OUTIL
from tests.test_lab_page import APPAREIL, Service

PASSAGE = {
    "duree": 10_000_000, "images": 600, "cout": 0.2, "perdues": 0, "chevauches": 0, "muets": 0, "absents": {"piles": "en_tete", "memoire": "navigateur"},
    "noms": [["(petits postes)", "", "", 0], ["image", "boucle", "", 0], ["physique", "moteur", "https://dev.example.org:8443/src/moteur.js?jeton=SECRET", 12]],
    "pistes": [{"id": "fil", "arbre": [0, 1, 2_000_000, 600, 1, 2, 5_000_000, 600]}, {"id": "gpu", "arbre": [0, 1, 1_000_000, 600]}, {"id": "memoire-app", "arbre": [0, 2, 4_000_000, 0]}],
}  # fmt: skip


def refaire(*passages, **change):
    return recevoir_profil.refaire({"conditions": dict(APPAREIL), "passages": list(passages) or [copy.deepcopy(PASSAGE)], **change}, {"chauffe": 0, "duree": 10, "passages": len(passages) or 1})


class Refaire(unittest.TestCase):
    """Un profil qui arrive d'une page dont on ne sait rien."""

    def test_ce_qui_manque_a_sa_raison_jamais_un_zero(self):
        dit = refaire()
        self.assertEqual([(p.id, p.declare) for p in dit["pistes"]], [("fil", False), ("gpu", True), ("memoire-app", True)])
        raisons = {titre: raison for _, titre, raison in dit["absents"]}
        self.assertEqual(set(raisons), {"Fil principal, fonction par fonction", "Workers", "Mémoire, vue du navigateur", "Ce que le projet déclare"})
        self.assertIn("Document-Policy", raisons["Fil principal, fonction par fonction"])
        [(a, duree, images)] = dit["pistes"][0].passages
        self.assertEqual((a.propre, a.somme(), duree, images), ([3_000_000, 2_000_000, 5_000_000], duree, 10_000_000, 600))  # le reste est « non attribué »

    def test_rien_de_ce_qui_designe_quelqu_un_n_est_garde(self):
        p = copy.deepcopy(PASSAGE)
        p["noms"] += [["https://example.org/a?cle=SECRET", "jean.SECRET@example.org", "/home/SECRET/a.js", 1], ["x" * 9000, None, 7, "SECRET"], "SECRET", {"SECRET": 1}]
        p["pistes"][0]["arbre"] += [x for k in range(3, 7) for x in (0, k, 1, 1)]
        p.update(texte="SECRET", absents={"piles": "SECRET", "SECRET": "SECRET"})
        dit = refaire(p, cookie="SECRET")
        rangee = profils.construire("app", "usage", {}, quand=1, **dit)
        self.assertNotIn("SECRET", json.dumps(rangee))
        self.assertIn(["physique", "moteur", "src/moteur.js", 12, ""], rangee["noms"])

    def test_ce_qui_n_est_pas_un_profil_est_refuse(self):
        arbre = lambda *l: {"pistes": [{"id": "fil", "arbre": list(l)}]}  # noqa: E731
        for change in ({"duree": 0}, {"duree": -1}, {"duree": "10"}, {"duree": 1e9}, {"duree": True}, {"noms": "a"}, {"noms": [["a", "", "", 0]] * 3000}, {"pistes": []}, {"pistes": None}, {"pistes": [{"id": "Un nom !", "arbre": [0, 1, 5, 1]}]},
                       arbre(0, 1, 5), arbre(1, 1, 5, 1), arbre(-1, 1, 5, 1), arbre(0, 99, 5, 1), arbre(0, -1, 5, 1), arbre("0", 1, 5, 1), arbre(*[0, 1, 5, 1] * 6000), {"pistes": [{"id": "fil", "arbre": {"0": 1}}]}):  # fmt: skip
            with self.assertRaises(ValueError, msg=str(change)[:80]):
                refaire({**copy.deepcopy(PASSAGE), **change})
        for envoi in (None, [], {}, {"passages": [PASSAGE] * 2}, {"passages": [3]}):
            with self.assertRaises(ValueError):
                recevoir_profil.refaire(envoi, {"passages": 1})
        dit = refaire({**copy.deepcopy(PASSAGE), **arbre(0, 1, -5, 1, 0, 1, 1e400, 1, 0, 1, 7, "x")})
        self.assertEqual(dit["pistes"][0].passages[0][0].propre, [9_999_993, 7])  # un nombre incroyable vaut zéro, le reste tient

    def test_des_durees_qui_debordent_se_disent(self):
        p = copy.deepcopy(PASSAGE)
        p["pistes"][1]["arbre"] = [0, 1, 15_000_000, 600]
        dit = refaire(p)
        self.assertIn("Carte graphique : les durées reçues dépassent", " ".join(dit["avertissements"]))
        rangee = profils.construire("app", "usage", {}, quand=1, **dit)
        gpu = next(x for x in rangee["pistes"] if x["id"] == "gpu")
        self.assertEqual(classer.postes(rangee, gpu)[0]["part"], 1)  # jamais plus de cent pour cent


class ParLeService(Service):
    def setUp(self):
        super().setUp()
        self.allumer()

    def demander_un_profil(self):
        cible, scenario = cibles.choisir("app", "usage")
        self.assertTrue(missions.publique(missions.demander(cible, [{"scenario": scenario.nom, "protocole": cibles.protocole(scenario)}], profil=True))["profil"])
        return self.app("GET", "mission?suite=1&profil=1&page=/")[1]["mission"]

    def rendre(self, mission, **change):
        jeton = self.app("POST", "prendre", {"id": mission["id"]})[1]["jeton"]
        return self.app("POST", "profil", {"jeton": jeton, "conditions": dict(APPAREIL), "passages": [copy.deepcopy(PASSAGE) for _ in range(2)], **change})

    def test_de_la_demande_au_classement(self):
        mission = self.demander_un_profil()
        self.assertIsNone(self.app("GET", "mission?suite=1&page=/")[1]["mission"])  # une sonde d'avant ne saurait pas la jouer
        code, dit = self.rendre(mission)
        self.assertEqual(code, 200, dit)
        self.assertEqual(self.ici("suivi")[1]["mission"]["profil_rendu"], dit["releve"])
        self.assertEqual(self.ici("etat")[1]["anciens"]["profils"], 1)  # la page dit qu'il existe, et se lit au terminal
        self.assertEqual(releves.liste(), [])  # un profil n'est pas une mesure de vitesse
        p = profils.trouver(dit["releve"])
        self.assertEqual((p["cible"], p["cout"]["valeur"], classer.postes(p, p["pistes"][0])[0]["nom"]), ("app", 0.2, "physique"))
        autre = profils.trouver(self.rendre(self.demander_un_profil())[1]["releve"])
        comparaison = classer.comparaison(p, autre, "famille")
        self.assertEqual((comparaison["comparable"], len(comparaison["pistes"][0]["lignes"]) > 0), (True, True))

    def test_un_profil_et_un_releve_ne_se_prennent_pas_l_un_pour_l_autre(self):
        jeton = self.app("POST", "prendre", {"id": self.demander_un_profil()["id"]})[1]["jeton"]
        self.assertEqual(self.app("POST", "releve", self.envoi(jeton))[0], 409)
        self.assertEqual(self.app("POST", "profil", {"jeton": jeton, "conditions": {}, "passages": "x"})[0], 409)
        self.assertEqual(profils.liste(), [])

    def test_au_proprietaire_seul(self):
        for token in ("", "autre-0123456789"):
            self.assertNotEqual(self.app("POST", "profil", {"jeton": "x"}, token=token)[0], 200)
            for quoi in ("profileur.js", "ouvrier.js"):
                self.assertNotIn("atboardLab", str(self.app("GET", quoi, token=token)[1]))


@unittest.skipUnless(NODE, "Node absent")
class Sonde(unittest.TestCase):
    def test_la_sonde_profile_et_le_service_lit_ce_qu_elle_rend(self):
        fait = subprocess.run([NODE, "--experimental-vm-modules", "--no-warnings", os.path.join(OUTIL, "tests", "lab_profileur.cjs")], capture_output=True, text=True, timeout=60)
        self.assertEqual(fait.returncode, 0, fait.stderr or fait.stdout)
        dit = recevoir_profil.refaire(json.loads(fait.stdout), {"passages": 2})
        self.assertEqual({p.id for p in dit["pistes"]}, {"fil", "worker:calcul", "gpu", "projet:attente", "memoire-app"})
        rangee = profils.construire("app", "usage", {}, quand=1, **dit)
        for piste in rangee["pistes"]:
            for duree, propre in zip(piste["durees"], piste["propre"], strict=True):
                self.assertTrue(piste["unite"] == profils.OCTETS or sum(propre) >= duree, piste["id"])
        fil = rangee["pistes"][0]
        self.assertEqual({x["nom"] for x in classer.postes(rangee, fil)}, {"image", "physique", "contacts", "dessin", "trier en wasm"})
        self.assertEqual([x["nom"] for x in classer.reste(rangee, fil)], ["(non attribué)"])
        self.assertIn(list(Nom("contacts", "moteur")), rangee["noms"])


if __name__ == "__main__":
    unittest.main()
