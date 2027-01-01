"""Une session en direct : se servir de l'app pendant que le Lab enregistre. La sonde dans Node, le service, le terminal, la page.

    python3 -m unittest tests.test_sessions
"""

import contextlib
import copy
import io
import json
import os
import subprocess
import tempfile
import unittest
from unittest import mock

from atboard.lab import accord, commande, missions, recevoir_session, releves, sessions, synthese_session, visee
from tests import NODE, OUTIL
from tests.test_lab_page import APPAREIL, Service
from tests.test_page_modules import PAGE, node

PROFIL = {
    "duree": 1_000_000, "images": 50, "perdues": 0, "chevauches": 0, "muets": 0, "absents": {"piles": "navigateur", "memoire": "navigateur"},
    "noms": [["(petits postes)", "", "", 0], ["calculer", "moteur", "", 0]], "pistes": [{"id": "fil", "arbre": [0, 1, 400_000, 3]}, {"id": "gpu", "arbre": [0, 1, 200_000, 50]}],
}  # fmt: skip


def moment(debut=0, fin=1000, genre="toucher", pire=20, retard=0, **plus):
    return {"debut": debut, "fin": fin, "genre": genre, "sorte": "button", "id": "jouer", "nom": "", "dit": "", "vers": "", "page": "/partie", "lieu": "", "etape": 0, "fois": 1, "suite": False,
            "fluidite": {"nombre": 50, "duree": fin - debut, "p95": 18, "pire": pire, "longues": int(pire > 50), "retard": retard}, "causes": None, "demandees": 50, "erreurs": 0, "reponse": None, "signale": False, "bloque": None,
            "memoire": None, "memoire_app": None, "requetes": 0, "octets": 0, "ajoutees": {}, "profil": copy.deepcopy(PROFIL), **plus}  # fmt: skip


LENT = {"pire": 400, "retard": 380, "causes": {"source": "noms", "nomme": 390_000, "postes": [["calculer", "moteur", "", 390_000]]}}


class AvecSession(Service):
    def setUp(self):
        super().setUp()
        self.allumer()
        self.rang = 0
        dehors = mock.patch.object(visee, "tache_ici", lambda: None)  # hors de toute tâche
        dehors.start()
        self.addCleanup(dehors.stop)

    def morceau(self, jeton, *moments, **plus):
        self.rang += 1
        return {"jeton": jeton, "morceau": f"morceau-{self.rang}", "conditions": dict(APPAREIL), "moments": list(moments), "etapes": [], "etape": 0, "perdus": 0, "cout": 0.4, **plus}

    def envoyer(self, jeton, *moments, **plus):
        return self.app("POST", "direct", self.morceau(jeton, *moments, **plus))

    def demander_session(self, *consignes):
        return missions.demander(missions.cibles.choisir("app")[0], [{"scenario": sessions.SCENARIO, "protocole": sessions.PROTOCOLE}], consignes=list(consignes))

    def prendre(self, **entetes):
        mission = self.app("GET", "mission?suite=1&profil=1&session=1&page=/", **entetes)[1]["mission"]
        return mission, self.app("POST", "prendre", {"id": mission["id"]})[1]["jeton"]

    def commande(self, *argv):
        with contextlib.redirect_stdout(io.StringIO()) as sorti:
            code = commande.cmd_lab(list(argv))
        return code, sorti.getvalue()


class ParLeService(AvecSession):
    def test_libre_de_la_page_au_recit(self):
        code, dit = self.ici("utiliser", {"cible": "app"})
        self.assertEqual((code, dit["mission"]["session"]["consignes"]), (202, []), dit)
        self.assertNotIn("accord", json.dumps(dit))
        self.assertIsNone(self.app("GET", "mission?suite=1&profil=1&page=/")[1]["mission"])  # une sonde d'avant ne saurait pas la tenir
        _, jeton = self.prendre()
        self.assertEqual(self.envoyer(jeton, moment(), moment(1000, 2000, **LENT)), (200, {"finir": False}))
        suivi = self.ici("suivi")[1]["mission"]
        self.assertEqual((suivi["etat"], suivi["session"]["moments"], suivi["session"]["duree"]), ("en_cours", 2, 2000))
        code, dit = self.envoyer(jeton, moment(2500, 3500, "defiler"), raison="arret")
        self.assertTrue(dit["finir"] and "#lab=session-" in dit["voir"], dit)
        [vue] = self.ici("etat")[1]["sessions"]
        self.assertEqual(dit["voir"].rpartition("session-")[2], vue["id"])
        s = self.ici(f"session/{vue['id']}")[1]["session"]
        self.assertEqual((s["couteux"], s["moments"][1]["pourquoi"], s["finie"]), ([2], "calculer 390\u00a0ms", "terminée dans l'app"))
        self.assertEqual(s["pauses"], [[2000, 2500, "hors de l'écran"]])
        self.assertEqual(self.ici(f"session/{vue['id']}/2")[1]["profil"]["pistes"][0]["id"], "fil")
        self.assertEqual({self.ici(f"session/{x}")[0] for x in ("", "..%2f..%2fcle", f"{vue['id']}/9", f"{vue['id']}/-1", f"{vue['id']}/1/2")}, {404})
        self.assertEqual((releves.liste(), self.ici("etat")[1]["profils"]), ([], []))  # ni relevé, ni profil : elle ne se compare pas
        self.assertEqual(self.ici("session-effacer", {"session": vue["id"]})[0], 200)
        self.assertEqual(sorted(os.listdir(sessions.dossier())), [])

    def test_l_accord_ne_vaut_que_pour_celle_ouverte_d_ici(self):
        self.ici("utiliser", {"cible": "app"})
        d = missions.actives()[0]
        cookie = missions.consentir(d["id"])
        for morceau in ("HttpOnly", "Secure", "SameSite=Lax", "Path=/"):
            self.assertIn(morceau, cookie)
        la_sienne = cookie.partition(";")[0]
        self.assertEqual([self.prendre_vue(Cookie=c) for c in ("", "a=b", la_sienne[:-2], f"a=b; {la_sienne}")], [False, False, False, True])
        missions.arreter(d["id"])
        self.demander_session("Ouvre la carte")  # demandée par un agent : ce cookie n'y ouvre rien
        self.assertFalse(self.prendre_vue(Cookie=la_sienne))

    def prendre_vue(self, Cookie):
        siens = f"sid=proprietaire-0123456789; {Cookie}"  # celui qui le connecte vient avec
        return self.app("GET", "mission?suite=1&profil=1&session=1&page=/", Cookie=siens)[1]["mission"]["session"]["accord"]

    def test_un_appareil_pret_laisse_passer_une_session(self):
        self.demander_session("Ouvre la carte")
        with mock.patch.object(accord, "vaut", lambda cookies: 4102444800):
            self.assertIsNone(self.app("GET", "mission?suite=1&profil=1&session=1&page=/")[1]["mission"])

    def test_un_morceau_compte_une_fois_et_un_illisible_ne_perd_pas_les_autres(self):
        self.demander_session()
        _, jeton = self.prendre()
        un = self.morceau(jeton, moment())
        self.assertEqual([self.app("POST", "direct", un)[0] for _ in range(2)], [200, 200])
        for mauvais in ({"moments": "x"}, {"morceau": "../a"}, {"moments": [moment(genre="SECRET")]}, {"moments": [moment(5, 1)]}, {"moments": [moment()] * 201}):
            self.assertEqual(self.app("POST", "direct", {**self.morceau(jeton), **mauvais})[0], 400, mauvais)
        self.envoyer(jeton, moment(1000, 2000))
        self.assertEqual(len(sessions.trouver("dernier")["moments"]), 2)

    def test_arretee_d_ici_la_fin_arrive_encore(self):
        self.demander_session()
        _, jeton = self.prendre()
        self.envoyer(jeton, moment())
        self.assertEqual(self.ici("arreter", {})[0], 200)
        self.assertEqual(self.envoyer(jeton, moment(1000, 2000)), (200, {"finir": True}))
        self.assertIn("voir", self.envoyer(jeton, moment(2000, 3000), raison="page")[1])
        self.assertEqual(len(sessions.trouver("dernier")["moments"]), 3)
        self.demander_session()
        _, jeton = self.prendre()
        self.envoyer(jeton, moment(), cachee=True)
        self.ici("arreter", {})
        self.assertEqual(missions.actives(), [])  # l'app n'est pas à l'écran : personne à attendre

    def test_l_app_se_ferme_ce_qui_est_arrive_reste(self):
        self.demander_session()
        _, jeton = self.prendre()
        self.envoyer(jeton, moment())
        with mock.patch.object(missions.time, "time", lambda vrai=missions.time.time: vrai() + sessions_silence()):
            self.assertEqual(missions.actives(), [])
            self.assertEqual(self.envoyer(jeton, moment(1000, 2000))[0], 409)
        self.assertEqual(len(sessions.trouver("dernier")["moments"]), 1)

    def test_au_proprietaire_seul(self):
        self.demander_session()
        _, jeton = self.prendre()
        self.envoyer(jeton, moment(), raison="arret")
        ident = sessions.trouver("dernier")["id"]
        for token in ("", "autre-admis-0123456789", "membre-0123456789abc"):
            self.assertNotEqual(self.ici(f"session/{ident}", token=token)[0], 200)
            self.assertNotEqual(self.ici("utiliser", {"cible": "app"}, token=token)[0], 202)
            self.assertNotEqual(self.app("POST", "direct", self.morceau(jeton), token=token)[0], 200)
        self.assertEqual(self.app("POST", "direct", self.morceau(jeton), Origin="https://example.com")[0], 403)
        self.assertEqual(self.ici("utiliser", {"cible": "tri"})[0], 400)  # un programme n'a pas d'écran


def sessions_silence():
    return missions.SILENCE + 1


class Refaire(unittest.TestCase):
    def refaire(self, **plus):
        return recevoir_session.refaire({"morceau": "morceau-1", "conditions": dict(APPAREIL), "moments": [moment(**plus)]}, 3)["moments"][0]

    def test_rien_de_ce_qui_designe_quelqu_un_n_est_garde(self):
        m, arbre = self.refaire(id="touche-S", sorte="SECRET", nom="jean.SECRET@example.org", vers="/clients/SECRET42424242?q=SECRET", texte="SECRET", page="/clients/1234567")
        self.assertNotIn("SECRET", json.dumps([m, str(arbre)]))
        self.assertEqual((m["id"], m["sorte"]), ("", ""))  # la touche d'un clavier dessiné : elle dirait ce qui se tape
        self.assertEqual([self.refaire(id=x)[0]["id"] for x in ("jouer", "zoom-avant", "client-42", "a", "x y", None, 3)], ["jouer", "zoom-avant", "", "", "", "", ""])

    def test_ce_qui_manque_est_absent_jamais_zero(self):
        m, _ = self.refaire(memoire="12", reponse=-1, bloque=None, octets=True, fluidite={"nombre": 0}, etape=9)
        self.assertEqual([m[k] for k in ("memoire", "reponse", "bloque", "octets", "fluidite", "etape")], [None] * 6)
        m, arbre = self.refaire(profil=None, causes={"source": "devine", "postes": []})
        self.assertEqual((m["causes"], arbre), (None, None))  # un arbre perdu en route : les chiffres du moment restent


class Ranger(AvecSession):
    def faire(self, *moments, consignes=(), **plus):
        self.demander_session(*consignes)
        _, jeton = self.prendre()
        self.envoyer(jeton, *moments, raison="arret", **plus)
        return sessions.trouver("dernier")

    def test_toute_la_session_additionne_le_temps_pas_la_memoire(self):
        memoire = lambda n: {**copy.deepcopy(PROFIL), "pistes": [*copy.deepcopy(PROFIL["pistes"]), {"id": "memoire-app", "arbre": [0, 1, n, 0]}]}  # noqa: E731
        s = self.faire(moment(profil=memoire(5_000_000)), moment(1000, 2000, profil=memoire(8_000_000)), moment(2000, 4000, profil=None))
        pistes = {p["id"]: p for p in sessions.arbre(s)["pistes"]}
        self.assertEqual((sum(pistes["fil"]["propre"][0]), pistes["fil"]["propre"][0][1], pistes["gpu"]["propre"][0][1]), (4_000_000, 800_000, 400_000))
        self.assertEqual(sum(pistes["memoire-app"]["propre"][0]), 8_000_000)
        with self.assertRaises(RuntimeError):
            sessions.arbre(s, 3)

    def test_au_terminal_court_et_exact(self):
        s = self.faire(moment(genre="debut", sorte="", id=""), moment(1000, 2000, **LENT, vers="/fin", reponse=416, signale=True, erreurs=2), moment(2000, 9000, "calme", sorte="", id="", etape=1), consignes=("Joue", "Attends"), etapes=[[0, "faite", 2000], [1, "passee", 9000]])
        code, dit = self.commande("session", "voir")
        self.assertEqual(code, 0)
        for attendu in ("1. Joue : faite, en 0:02", "2. Attends : passée", "#2           Toucher button #jouer → /fin", "1. Un à-coup de 400\u00a0ms : 380\u00a0ms d'attente", "Cause : calculer (moteur), 97\u00a0% de ce temps", "à cause de calculer", "Mémoire de JavaScript", "Erreurs de l'app : 2, aux moments #2", "iPhone", s["id"]):
            self.assertIn(attendu, dit)
        self.assertNotIn("Sans geste", dit)
        self.assertLess(len(dit), 3000, dit)
        self.assertIn("Sans geste", self.commande("session", "voir", "--tout")[1])
        code, dit = self.commande("session", "voir", s["id"], "--moment", "2")
        self.assertEqual((code, "calculer" in dit and "Moment #2 à 0:01" in dit and "Réponse au geste : 416\u00a0ms" in dit), (0, True), dit)
        self.assertEqual(json.loads(self.commande("session", "voir", "--json")[1])["session"]["couteux"], [2])
        self.assertIn(s["id"], self.commande("session", "liste")[1])
        self.assertEqual(self.commande("session", "effacer", s["id"])[0], 0)
        self.assertEqual(sessions.liste(), [])

    def test_un_agent_demande_et_attend_le_proprietaire(self):
        code, dit = self.commande("session", "--etape", "Ouvre la carte", "--etape", "Zoome")
        self.assertEqual(code, 3)
        self.assertIn("L'app affiche 2 étapes, une à la fois", dit)
        mission, jeton = self.prendre()
        self.assertEqual(mission["session"]["consignes"], ["Ouvre la carte", "Zoome"])
        self.envoyer(jeton, etapes=[[0, "faite", 900]], etape=1)
        self.assertIn("étape 2 sur 2 : Zoome", self.commande("session", "--etape", "Ouvre la carte", "--etape", "Zoome")[1])
        for mauvaises in (["x" * 141], ["a"] * 13, [" "]):
            self.assertNotEqual(self.commande("session", *(x for e in mauvaises for x in ("--etape", e)))[0], 0)

    def test_les_plus_vieilles_s_en_vont_et_une_trop_longue_s_arrete(self):
        with mock.patch.object(sessions, "GARDEES", 2), mock.patch.object(sessions, "MOMENTS_MAX", 2):
            for k in range(3):
                with mock.patch.object(missions.time, "time", lambda vrai=missions.time.time, k=k: vrai() + 10 * k):
                    s = self.faire(*(moment(1000 * n, 1000 * n + 900) for n in range(3)))
        self.assertEqual((len(s["moments"]), s["pleine"], len(sessions.liste()), len(os.listdir(sessions.dossier()))), (2, True, 2, 6))


@unittest.skipUnless(NODE, "node absent")
class DeBoutEnBout(AvecSession):
    """L'exemple du dépôt dans un navigateur de papier, ce qu'il envoie au service, et ce que la page en montre."""

    def test_secouer_les_billes(self):
        r = subprocess.run([NODE, "--experimental-vm-modules", "--no-warnings", "tests/lab_direct.cjs"], cwd=OUTIL, capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.demander_session("Secoue les billes", "Regarde-les retomber")
        _, jeton = self.prendre()
        for corps in json.loads(r.stdout):
            code, dit = self.app("POST", "direct", {**corps, "jeton": jeton})
            self.assertEqual(code, 200, dit)
        s = sessions.trouver("dernier")
        dit = self.commande("session", "voir")[1]
        self.assertRegex(dit, r"Toucher button #secouer : secouer")
        self.assertIn("« les billes »", dit)
        self.assertRegex(dit, "Un à-coup de .*\n     Cause : tout secouer")
        self.assertRegex(dit, "Le fil principal : occupé .*, libre, estimé .* ; expliqué : ")
        with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8") as f:
            json.dump({"session": synthese_session.montree(s), "resume": sessions.resume(s), "arbre": sessions.arbre(s, sessions.couteux(s)[0]["n"])}, f)
            f.flush()
            libre, adresse, demandee = (node("page_session.cjs", PAGE, parcours, f.name) for parcours in ("libre", "adresse", "demandee"))
        self.assertEqual(libre["ouverte"], [None, "https://dev.example.org:8443/"])
        self.assertEqual(libre["envois"][:2], [["fenêtre", ""], ["lab/utiliser", {"cible": "app"}]])  # la fenêtre pendant le toucher, l'adresse ensuite
        self.assertIn("1:01 enregistrées, 4 moments", libre["encours"])
        self.assertEqual(adresse["titre"], "Étapes demandées")
        for vu in (libre, adresse):
            self.assertRegex(vu["verdict"], r"^Fluide .* à cause de tout secouer")
            self.assertRegex(vu["problemes"][0], r"^Un à-coup de .*Cause : tout secouer")
            self.assertEqual([x.split(" ")[0] for x in vu["parts"]], ["Occupé", "Libre,", "Inconnu"])
            self.assertTrue(any("secouer" in x for x in vu["depenses"]), vu["depenses"])
            self.assertIn("tout secouer", vu["moment"])
            self.assertEqual((vu["images"], vu["hauteurs"], vu["sans_effacer"], vu["demande"]), (0, True, True, "Effacer pour de bon"))
            self.assertEqual((len(vu["liste"]), vu["premier"]), (len(s["moments"]), "Début"))
            self.assertIn("tout secouer", vu["arbre"])
            self.assertEqual(vu["envois"][-1], ["lab/session-effacer", {"session": s["id"]}])
        self.assertEqual(demandee["avis"], "Session demandée : ma-tachemain · 2 étapes à suivre dans l'app Ouvrir")
        self.assertIn("Étape 2 sur 2 : Zoome", demandee["demande"])


if __name__ == "__main__":
    unittest.main()
