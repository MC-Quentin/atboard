"""Les sessions qu'une version d'avant a enregistrées : plus rien n'en écrit, et elles se relisent toujours.

    python3 -m unittest tests.test_sessions
"""

import contextlib
import io
import json
import os
import time

from atboard.lab import commande, missions, releves, sessions
from tests import OUTIL
from tests.test_lab_page import Service


class Relire(Service):
    def setUp(self):
        super().setUp()
        self.allumer()
        with open(f"{OUTIL}/tests/session.json", encoding="utf-8") as f:
            dit = json.load(f)
        self.ident, ici = dit["session"]["id"], sessions.dossier()
        with open(f"{ici}/{self.ident}.json", "w", encoding="utf-8") as f:
            json.dump(dit["session"], f)
        with open(f"{ici}/{self.ident}.arbres.jsonl", "w", encoding="utf-8") as f:
            f.writelines(json.dumps(x) + "\n" for x in dit["arbres"])

    def commande(self, *argv):
        with contextlib.redirect_stdout(io.StringIO()) as sorti:
            code = commande.cmd_lab(["session", *argv])
        return code, sorti.getvalue()

    def test_au_terminal_court_et_exact(self):
        code, dit = self.commande("voir")
        self.assertEqual(code, 0)
        for attendu in ("1. Joue : faite, en 0:02", "2. Attends : passée", "#2    Toucher button #jouer → /fin", "réponse au geste 416\u00a0ms", "l'image la plus longue : calculer 390\u00a0ms", "Mémoire de JavaScript", "Erreurs de l'app : 2, aux moments #2", "iPhone", self.ident):
            self.assertIn(attendu, dit)
        self.assertNotIn("Sans geste", dit)
        self.assertIn("Sans geste", self.commande("voir", "--tout")[1])
        code, dit = self.commande("voir", self.ident, "--moment", "2")
        self.assertEqual((code, "calculer" in dit and "Moment #2 à 0:01" in dit), (0, True), dit)
        self.assertEqual(json.loads(self.commande("voir", "--json")[1])["session"]["couteux"], [2])
        self.assertEqual(json.loads(self.commande("liste", "--json")[1])["sessions"][0]["id"], self.ident)

    def test_toute_la_session_additionne_le_temps(self):
        s = sessions.trouver(self.ident)
        pistes = {p["id"]: p for p in sessions.arbre(s)["pistes"]}
        self.assertEqual((pistes["fil"]["propre"][0][1], pistes["gpu"]["propre"][0][1]), (800_000, 400_000))
        self.assertRaises(RuntimeError, sessions.arbre, s, 3)

    def test_gardee_tant_qu_on_ne_l_efface_pas(self):
        self.assertEqual(self.ici("etat")[1]["anciens"], {"sessions": 1, "profils": 0})
        self.ici("mesurer", {"cible": "app", "scenario": "repos"})
        self.assertEqual(len(os.listdir(sessions.dossier())), 2)
        self.assertEqual(self.commande("effacer", self.ident)[0], 0)
        self.assertEqual(os.listdir(sessions.dossier()), [])

    def test_une_session_demandee_avant_la_mise_a_jour_ne_bloque_pas_la_file(self):
        vieille = {"id": "a" * 16, "cible": "app", "etapes": [{"scenario": "session", "protocole": {"chauffe": 0, "duree": 0, "passages": 1}}], "suite": False, "note": "", "vise": None, "avec": "", "etat": "en_cours", "etape": 0, "passage": 0,
                   "demande": time.time(), "expire": time.time() + 900, "jeton": "x", "vue": "main", "version": None, "releves": [], "manques": [], "erreur": None, "profils": [], "maj": time.time(), "secondes": 300,
                   "session": {"consignes": [], "accord": None, "etape": 0, "moments": 3, "duree": 9, "cachee": False, "finir": False}, "sessions": []}  # fmt: skip
        with open(f"{releves.dossier()}/demandes.json", "w", encoding="utf-8") as f:
            json.dump({"demandes": [vieille]}, f)
        self.assertEqual(missions.actives(), [])
        self.assertEqual(self.ici("etat")[1]["mission"]["erreur"], "le Lab n'enregistre plus de session")
        self.assertIsNotNone(self.demande())


del Service  # ses tests sont les siens
