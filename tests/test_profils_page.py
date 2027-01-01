"""Un profil par le service de la page : qui a le droit, ce que devient ce qu'envoie l'app, l'import. Et la sonde qui profile, dans Node.

    python3 -m unittest tests.test_profils_page
"""

import copy
import gzip
import json
import os
import subprocess
import unittest
from unittest import mock

from atboard.lab import classer, profils, recevoir_profil, releves, routes, routes_profil
from atboard.lab.noms import Nom
from atboard.socle import reglages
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
        code, dit = self.ici("profiler", {"cible": "app", "scenario": "usage"})
        self.assertEqual((code, dit["mission"]["profil"]), (202, True), dit)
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
        self.assertEqual([p["id"] for p in self.ici("etat")[1]["profils"]], [dit["releve"]])
        self.assertEqual(releves.liste(), [])  # un profil n'est pas une mesure de vitesse
        code, vu = self.ici(f"profil/{dit['releve']}")
        self.assertEqual((code, vu["autres"], vu["profil"]["cible"], vu["profil"]["cout"]["valeur"]), (200, [], "app", 0.2))
        self.assertEqual(classer.postes(vu["profil"], vu["profil"]["pistes"][0])[0]["nom"], "physique")
        autre = self.rendre(self.demander_un_profil())[1]["releve"]
        premier, second = sorted((dit["releve"], autre))
        code, vu = self.ici(f"profil-comparer/{premier}/{second}?par=famille")
        self.assertEqual((code, vu["comparaison"]["comparable"], len(vu["comparaison"]["pistes"][0]["noeuds"])), (200, True, 3))
        self.assertEqual({self.ici(x)[0] for x in (f"profil-comparer/{premier}/{second}?par=couleur", "profil/..%2f..%2fcle", "profil/", "profil/a/b", "profil-comparer/a")}, {404})
        self.assertEqual(self.ici("profil-effacer", {"profil": premier})[0], 200)
        self.assertEqual([p["id"] for p in self.ici("etat")[1]["profils"]], [second])

    def test_un_programme_se_profile_dans_son_unite(self):
        lances = []
        with mock.patch.object(routes, "_lancer", lambda *a: lances.append(a)):
            self.assertEqual(self.ici("profiler", {"cible": "tri"})[0], 202)
        self.assertEqual(lances, [("atboard-lab", "lab", "profil", "faire", "tri", "--scenario", "execution")])  # « faire » : une cible peut s'appeler « voir »
        self.assertEqual((self.ici("suivi")[1]["machine"]["profil"], self.ici("suivi")[1]["machine"]["etat"]), (True, "lancee"))

    def test_un_profil_et_un_releve_ne_se_prennent_pas_l_un_pour_l_autre(self):
        jeton = self.app("POST", "prendre", {"id": self.demander_un_profil()["id"]})[1]["jeton"]
        self.assertEqual(self.app("POST", "releve", self.envoi(jeton))[0], 409)
        self.assertEqual(self.app("POST", "profil", {"jeton": jeton, "conditions": {}, "passages": "x"})[0], 409)
        self.assertEqual(profils.liste(), [])

    def test_au_proprietaire_seul(self):
        un = self.rendre(self.demander_un_profil())[1]["releve"]
        for token in ("", "autre-0123456789"):
            self.assertNotEqual(self.ici(f"profil/{un}", token=token)[0], 200)
            self.assertNotEqual(self.importer(b"a;b 1", token=token)[0], 200)
            for quoi in ("profileur.js", "ouvrier.js"):
                self.assertNotIn("atboardLab", str(self.app("GET", quoi, token=token)[1]))
        self.assertNotEqual(self.importer(b"a;b 1", Origin="https://example.com")[0], 200)
        self.assertEqual(len(profils.liste()), 1)

    def importer(self, corps, nom="essai.txt", token="proprietaire-0123456789", **entetes):
        return self.demander("POST", routes_profil.ENVOI, token, corps, **{"Origin": reglages.ORIGIN, "X-atboard-Nom": nom, **entetes})

    def test_importer_depuis_la_page(self):
        # Le programme qui lit le fichier a l'état de cet essai, jamais celui de la machine.
        vrai, etat = subprocess.run, self.tmp.name

        def lancer(argv, **k):
            code = f"import tests; from atboard.socle import reglages; reglages.STATE={etat!r}; reglages.LAB=True; import sys; from atboard.lab import commande; sys.exit(commande.cmd_lab(sys.argv[1:]))"
            return vrai([argv[0], "-c", code, *argv[3:]], cwd=OUTIL, **k)

        with mock.patch.object(routes_profil.subprocess, "run", lancer):
            code, dit = self.importer(gzip.compress(b"a;b 30\na;c 10\n"), nom="mes%20piles.gz")
            self.assertEqual(code, 200, dit)
            p = profils.lire(dit["profil"])
            self.assertEqual((p["origine"], p["etiquette"], classer.postes(p, p["pistes"][0])[0]["part"]), ("piles", "mes piles.gz", 0.75))
            code, dit = self.importer(b"<script>alert(1)</script>")
            self.assertEqual(code, 400)
            self.assertNotIn("script", dit["erreur"])
        self.assertEqual([x for x in os.listdir(profils.dossier()) if x.startswith("recu")], [])
        with mock.patch.object(routes_profil.importer, "OCTETS_ENVOI", 10):
            self.assertEqual(self.importer(b"a;b 30\na;c 10\n")[0], 413)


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
        self.assertEqual([x["nom"] for x in classer.reste(rangee, fil)], ["(occupé, sans nom)", "(au repos)", "(non attribué)"])
        self.assertIn(list(Nom("contacts", "moteur")), rangee["noms"])


if __name__ == "__main__":
    unittest.main()
