"""Qui ouvre la page : le mot de passe de l'installation et les sessions qu'il ouvre (accès « proprietaire »), la session
du projet que vérifie son serveur (accès « delegue »), et la porte du service (/__vue/connexion, /__vue/deconnexion).

    python3 -m unittest discover -s tests -t .
"""

import base64
import contextlib
import getpass
import hashlib
import http.client
import io
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import types
import unittest
import urllib.parse
from unittest import mock

from atboard.socle import commun, reglages
from atboard.versions import acces, donnees, echanges, mot_de_passe, service
from tests.aides import UnixConnection

MOT, AUTRE = "un mot de passe assez long", "un autre, tout aussi long"
COUT_REEL = dict(mot_de_passe.COUT)  # celui d'une installation ; les tests en prennent un léger, sauf celui qui le mesure
JETON = re.compile(r"^[A-Za-z0-9_-]{43}$")


class Coffre(unittest.TestCase):
    """Une installation en accès « proprietaire », ses deux fichiers dans un dossier à elle, et une horloge qu'on avance."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fichier, self.sessions = f"{self.tmp.name}/atboard.acces", f"{self.tmp.name}/etat/sessions.json"
        self.dits, self.avance = [], 0.0  # l'heure avance, celle des essais ne bouge que de cela : aucune attente ne dépend de la machine
        horloge = types.SimpleNamespace(time=lambda: time.time() + self.avance, monotonic=lambda: 10_000.0 + self.avance)
        for cible, nom, valeur in (
            (reglages, "ACCES_MODE", "proprietaire"), (reglages, "PROPRIETAIRE", "proprietaire"), (reglages, "ACCES_FICHIER", self.fichier),
            (reglages, "ACCES_SESSIONS", self.sessions), (mot_de_passe, "COUT", {"n": 1 << 10, "r": 8, "p": 1}), (mot_de_passe, "time", horloge),
            (commun, "dire", self.dits.append),
        ):  # fmt: skip
            patch = mock.patch.object(cible, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)
        for patch in (mock.patch.dict(mot_de_passe._frein, echecs=0, dernier=0.0, jusqu_a=0.0), mock.patch.dict(mot_de_passe._lus, {}, clear=True)):
            patch.start()
            self.addCleanup(patch.stop)

    def ecrit(self, chemin=None):
        with open(chemin or self.fichier, encoding="utf-8") as f:
            return json.load(f)

    def poser(self, contenu, chemin=None):
        """Écrit un de ces fichiers à la place de l'outil. Deux écritures dans le même instant auraient la même date : relu à coup sûr."""
        with open(chemin or self.fichier, "w", encoding="utf-8") as f:
            f.write(contenu if isinstance(contenu, str) else json.dumps(contenu))
        mot_de_passe._lus.clear()

    def droits(self, chemin):
        return os.stat(chemin).st_mode & 0o777


class MotDePasse(Coffre):
    def test_seule_son_empreinte_est_gardee(self):
        mot_de_passe.enregistrer(MOT)
        with open(self.fichier, encoding="utf-8") as f:
            texte = f.read()
        ecrit = json.loads(texte)
        self.assertEqual(sorted(ecrit), ["algo", "cree", "empreinte", "marque", "n", "p", "r", "sel"])
        self.assertEqual((ecrit["algo"], ecrit["n"], ecrit["r"], ecrit["p"], len(ecrit["sel"]), len(ecrit["empreinte"])), ("scrypt", 1024, 8, 1, 32, 64))
        self.assertEqual(ecrit["empreinte"], hashlib.scrypt(MOT.encode(), salt=bytes.fromhex(ecrit["sel"]), n=1024, r=8, p=1, dklen=32).hex())
        self.assertNotIn(MOT, texte)
        self.assertEqual((self.droits(self.fichier), self.droits(self.sessions)), (0o600, 0o600))
        self.assertEqual((sorted(os.listdir(self.tmp.name)), os.listdir(f"{self.tmp.name}/etat")), (["atboard.acces", "etat"], ["sessions.json"]))  # rien d'à moitié écrit
        garde = mot_de_passe.lire()
        self.assertTrue(mot_de_passe.choisi() and mot_de_passe.juste(MOT, garde))
        for faux in (MOT + " ", MOT[:-1], MOT.upper(), "", None, MOT.encode(), MOT * 400):
            self.assertFalse(mot_de_passe.juste(faux, garde))
        mot_de_passe.enregistrer(MOT)  # le même, choisi de nouveau : un autre sel, une autre empreinte, une autre marque
        autre = self.ecrit()
        for cle in ("sel", "empreinte", "marque"):
            self.assertNotEqual(ecrit[cle], autre[cle])

    def test_le_cout_d_une_empreinte_tient_dans_la_memoire_qu_on_lui_laisse(self):
        self.assertEqual(COUT_REEL, {"n": 1 << 15, "r": 8, "p": 3})
        self.assertEqual(len(mot_de_passe.empreinte(MOT, b"s" * 16, **COUT_REEL)), 32)  # sans `maxmem`, OpenSSL la refuse
        self.assertLessEqual(128 * COUT_REEL["r"] * COUT_REEL["n"], mot_de_passe.MEMOIRE_MAX)

    def test_douze_caracteres_au_moins_et_rien_qui_ne_se_saisisse_pas(self):
        for refuse in ("", "onze signes", "x" * 1025, "avec\tune tabulation", "sur deux\nlignes, hélas", "nul\0au milieu du mot"):
            with self.assertRaises(mot_de_passe.Refus):
                mot_de_passe.enregistrer(refuse)
        self.assertFalse(os.path.exists(self.fichier))
        for accepte in ("douze signes", "é" * 12, "x" * 1024, "  des espaces, gardés  "):
            mot_de_passe.enregistrer(accepte)
            self.assertTrue(mot_de_passe.juste(accepte, mot_de_passe.lire()))
        self.assertFalse(mot_de_passe.juste("des espaces, gardés", mot_de_passe.lire()))

    def test_le_meme_mot_saisi_sur_un_autre_clavier(self):
        mot_de_passe.enregistrer("un café très serré")  # « é » en un seul signe
        self.assertTrue(mot_de_passe.juste("un cafe\u0301 tre\u0300s serre\u0301", mot_de_passe.lire()))  # la lettre, puis son accent

    def test_un_fichier_abime_ou_venu_d_ailleurs_ne_laisse_entrer_personne(self):
        self.assertEqual((mot_de_passe.lire(), mot_de_passe.connecter(MOT)), (None, (None, "absent")))  # pas encore choisi
        mot_de_passe.enregistrer(MOT)
        bon = self.ecrit()
        for change in ({"algo": "sha256"}, {"n": 1000}, {"n": 1 << 21}, {"n": True}, {"n": "1024"}, {"r": 0}, {"r": 64}, {"p": 0}, {"p": 99}, {"n": 1 << 20, "r": 32},
                       {"sel": "zz"}, {"sel": "00"}, {"sel": None}, {"empreinte": "00"}, {"marque": ""}, {"marque": 7}):  # fmt: skip
            self.poser({**bon, **change})
            self.assertEqual((mot_de_passe.lire(), mot_de_passe.choisi(), mot_de_passe.connecter(MOT)), (None, False, (None, "absent")), change)
        for texte in ("", "[]", "{", '"x"', json.dumps({k: v for k, v in bon.items() if k != "sel"})):
            self.poser(texte)
            self.assertIsNone(mot_de_passe.lire(), texte)
        self.poser(bon)
        self.assertTrue(mot_de_passe.connecter(MOT)[0])
        os.remove(self.fichier)
        self.assertEqual(mot_de_passe.connecter(MOT), (None, "absent"))


class Sessions(Coffre):
    def setUp(self):
        super().setUp()
        mot_de_passe.enregistrer(MOT)

    def test_un_jeton_que_seul_le_navigateur_garde(self):
        jeton, raison = mot_de_passe.connecter(MOT)
        self.assertRegex(jeton, JETON)
        self.assertIsNone(raison)
        with open(self.sessions, encoding="utf-8") as f:
            texte = f.read()
        ecrit, sha = json.loads(texte), hashlib.sha256(jeton.encode()).hexdigest()
        self.assertNotIn(jeton, texte)
        self.assertEqual((ecrit["marque"], list(ecrit["sessions"])), (self.ecrit()["marque"], [sha]))
        self.assertAlmostEqual(ecrit["sessions"][sha], time.time() + 30 * 86400, delta=5)
        self.assertEqual(self.droits(self.sessions), 0o600)
        self.assertTrue(mot_de_passe.session_valide(jeton))
        # ni un jeton voisin, ni l'empreinte qu'on lirait dans le fichier
        for faux in (jeton[:-1] + ("A" if jeton[-1] != "A" else "B"), jeton + "x", jeton[:42], "x" * 43, sha, "", None, 7):
            self.assertFalse(mot_de_passe.session_valide(faux), faux)
        self.assertNotEqual(mot_de_passe.connecter(MOT)[0], jeton)  # chaque connexion a le sien

    def test_trente_jours_puis_elle_finit_et_les_finies_sont_retirees(self):
        ancien = mot_de_passe.connecter(MOT)[0]
        self.avance = 30 * 86400 - 60
        self.assertTrue(mot_de_passe.session_valide(ancien))
        self.avance = 30 * 86400 + 60
        self.assertFalse(mot_de_passe.session_valide(ancien))
        neuf = mot_de_passe.connecter(MOT)[0]
        self.assertEqual(list(self.ecrit(self.sessions)["sessions"]), [hashlib.sha256(neuf.encode()).hexdigest()])
        self.assertTrue(mot_de_passe.session_valide(neuf))

    def test_se_deconnecter_ferme_cette_session_et_elle_seule(self):
        ici, ailleurs = mot_de_passe.connecter(MOT)[0], mot_de_passe.connecter(MOT)[0]
        mot_de_passe.fermer_session(ici)
        self.assertEqual((mot_de_passe.session_valide(ici), mot_de_passe.session_valide(ailleurs)), (False, True))
        for rien in ("x" * 43, "", None, ici):  # déjà fermée, ou jamais ouverte : rien ne casse, rien ne change
            mot_de_passe.fermer_session(rien)
        self.assertTrue(mot_de_passe.session_valide(ailleurs))

    def test_les_dernieres_ouvertes_seulement(self):
        with mock.patch.object(mot_de_passe, "SESSIONS_MAX", 3):
            jetons = []
            for _ in range(5):
                jetons.append(mot_de_passe.connecter(MOT)[0])
                self.avance += 1
        self.assertEqual([mot_de_passe.session_valide(j) for j in jetons], [False, False, True, True, True])

    def test_changer_de_mot_de_passe_ferme_toutes_les_sessions(self):
        jeton = mot_de_passe.connecter(MOT)[0]
        with open(self.sessions, encoding="utf-8") as f:
            avant = f.read()
        mot_de_passe.enregistrer(AUTRE)
        self.assertFalse(mot_de_passe.session_valide(jeton))
        self.assertEqual(self.ecrit(self.sessions), {"marque": self.ecrit()["marque"], "sessions": {}})
        self.assertEqual(mot_de_passe.connecter(MOT), (None, "faux"))
        # Même si leur fichier revenait (une écriture croisée, une sauvegarde remise) : elles portent la marque de l'ancien.
        self.poser(avant, self.sessions)
        self.assertFalse(mot_de_passe.session_valide(jeton))
        neuf = mot_de_passe.connecter(AUTRE)[0]
        self.assertEqual((mot_de_passe.session_valide(neuf), mot_de_passe.session_valide(jeton)), (True, False))
        self.assertEqual(len(self.ecrit(self.sessions)["sessions"]), 1)

    def test_le_mot_de_passe_change_pendant_qu_on_se_connecte(self):
        marque = mot_de_passe.lire()["marque"]
        mot_de_passe.enregistrer(AUTRE)
        self.assertIsNone(mot_de_passe.ouvrir_session(marque))  # vérifié contre l'ancien : aucune session n'en sort
        self.assertEqual(self.ecrit(self.sessions)["sessions"], {})

    def test_le_cookie_ne_vaut_que_pour_cet_hote_en_https_et_hors_des_scripts(self):
        self.assertEqual(reglages.TEMOIN_SESSION, "__Host-atboard_session")
        self.assertEqual(mot_de_passe.temoin("j" * 43), "__Host-atboard_session=" + "j" * 43 + "; Path=/; Max-Age=2592000; Secure; HttpOnly; SameSite=Lax")
        self.assertEqual(mot_de_passe.temoin_efface(), "__Host-atboard_session=; Path=/; Max-Age=0; Secure; HttpOnly; SameSite=Lax")
        self.assertNotIn("domain", mot_de_passe.temoin("j" * 43).lower())


class Frein(Coffre):
    """Les essais : rien aux premières fautes, puis une attente qui double ; pendant l'attente, rien n'est comparé."""

    def setUp(self):
        super().setUp()
        mot_de_passe.enregistrer(MOT)
        self.calculs, vraie = [], mot_de_passe.empreinte
        patch = mock.patch.object(mot_de_passe, "empreinte", lambda *a: self.calculs.append(1) or vraie(*a))
        patch.start()
        self.addCleanup(patch.stop)

    def rate(self):
        return mot_de_passe.connecter("pas le bon mot de passe")

    def attente(self):
        return round(mot_de_passe.attente(), 3)

    def test_l_attente_double_et_rien_n_est_compare_avant_sa_fin(self):
        self.assertEqual([self.rate(), self.rate(), self.attente()], [(None, "faux"), (None, "faux"), 0])  # deux fautes de frappe ne coûtent rien
        self.assertEqual((self.rate(), self.attente()), ((None, "faux"), 2))
        faits = len(self.calculs)
        self.assertEqual(mot_de_passe.connecter(MOT), (None, "attente"))  # même le bon : il n'est pas comparé
        self.assertEqual((self.rate(), len(self.calculs), self.attente()), ((None, "attente"), faits, 2))  # et insister n'allonge rien
        for attendue in (4, 8, 16, 32):
            self.avance += mot_de_passe.attente() + 0.01
            self.assertEqual((self.rate(), self.attente()), ((None, "faux"), attendue))
        for _ in range(12):
            self.avance += mot_de_passe.attente() + 0.01
            self.rate()
        self.assertEqual(self.attente(), mot_de_passe.ATTENTE_MAX)  # un quart d'heure au plus
        self.avance += mot_de_passe.ATTENTE_MAX + 0.01
        self.assertRegex(mot_de_passe.connecter(MOT)[0], JETON)
        self.assertEqual([self.rate(), self.rate(), self.attente()], [(None, "faux"), (None, "faux"), 0])  # réussi : le compte est reparti de zéro

    def test_des_echecs_vieux_d_une_heure_sont_oublies(self):
        self.rate(), self.rate()
        self.avance += mot_de_passe.OUBLI + 1
        self.assertEqual([self.rate(), self.rate(), self.attente()], [(None, "faux"), (None, "faux"), 0])
        self.assertEqual((self.rate(), self.attente()), ((None, "faux"), 2))


class Commande(Coffre):
    """`atboard acces` : le mot de passe se saisit, deux fois sur un terminal, ou arrive par l'entrée standard."""

    def lancer(self, argv=(), entree=None, saisies=()):
        """(code, ce qui s'affiche, ce qui est dit) : `entree`, l'entrée standard ; sinon un terminal et ces `saisies`."""
        sortie = io.StringIO()
        terminal = types.SimpleNamespace(isatty=lambda: True, readline=lambda: self.fail("un terminal ne se lit pas ainsi"))
        saisir = mock.Mock(side_effect=list(saisies))
        with mock.patch.object(sys, "stdin", terminal if entree is None else io.StringIO(entree)), mock.patch.object(getpass, "getpass", saisir), \
                contextlib.redirect_stdout(sortie):  # fmt: skip
            try:
                code = mot_de_passe.cmd_acces(list(argv))
            except SystemExit as fin:
                code = fin.code
        return code, sortie.getvalue(), self.dits

    def test_par_l_entree_standard_une_ligne(self):
        for entree in (MOT + "\n", MOT + "\r\n", MOT):
            code, affiche, dits = self.lancer(entree=entree)
            self.assertEqual((code, dits), (0, []))
            self.assertTrue(mot_de_passe.juste(MOT, mot_de_passe.lire()))
            self.assertNotIn(MOT, affiche)
            self.assertIn(self.fichier, affiche)
            self.assertIn("https://dev.example.org/__vue/connexion", affiche)

    def test_sur_un_terminal_deux_saisies_qui_ne_s_affichent_pas(self):
        self.assertEqual(self.lancer(saisies=[MOT, MOT])[0], 0)
        self.assertTrue(mot_de_passe.juste(MOT, mot_de_passe.lire()))
        code, affiche, dits = self.lancer(saisies=[AUTRE, AUTRE + "!"])
        self.assertEqual((code, affiche), (1, ""))
        self.assertIn("diffèrent", dits[-1])
        for interruption in (EOFError(), KeyboardInterrupt()):
            self.assertEqual(self.lancer(saisies=[interruption])[0], 1)
            self.assertIn("interrompue", self.dits[-1])
        self.assertTrue(mot_de_passe.juste(MOT, mot_de_passe.lire()))  # rien n'a changé

    def test_refuse_il_ne_change_rien_et_ne_repete_pas_ce_qu_on_lui_a_donne(self):
        for entree in ("trop court\n", "\n", ""):
            code, affiche, dits = self.lancer(entree=entree)
            self.assertEqual((code, affiche), (1, ""))
            self.assertIn("12 caractères au moins", dits[-1])
        code, affiche, dits = self.lancer(argv=["mot-de-passe-en-clair"])  # la ligne de commande se lit dans la liste des processus
        self.assertEqual((code, affiche), (2, ""))
        self.assertNotIn("mot-de-passe-en-clair", "".join(dits))
        self.assertFalse(os.path.exists(self.fichier))
        with mock.patch.object(reglages, "ACCES_MODE", "delegue"):
            self.assertEqual(self.lancer(entree=MOT)[0], 1)
            self.assertIn("délégué", self.dits[-1])
        with mock.patch.object(reglages, "ACCES_FICHIER", f"{self.sessions}/dessous/atboard.acces"):  # un fichier là où il faudrait un dossier
            os.makedirs(os.path.dirname(self.sessions))
            self.poser("{}", self.sessions)
            code, _, dits = self.lancer(entree=MOT)
            self.assertEqual(code, 1)
            self.assertIn("Rien n'a changé", dits[-1])
            self.assertNotIn(MOT, dits[-1])
        self.assertFalse(os.path.exists(self.fichier))

    def test_en_choisir_un_autre_ferme_les_sessions_ouvertes(self):
        self.lancer(entree=MOT)
        jeton = mot_de_passe.connecter(MOT)[0]
        self.assertTrue(mot_de_passe.session_valide(jeton))
        code, affiche, _ = self.lancer(entree=AUTRE)
        self.assertEqual(code, 0)
        self.assertIn("sessions ouvertes sont fermées", affiche)
        self.assertFalse(mot_de_passe.session_valide(jeton))


class Verdicts(Coffre):
    """Accès « proprietaire » : la session est celle qu'a ouverte le mot de passe, et le serveur du projet n'a rien à en dire."""

    def test_la_session_du_mot_de_passe_et_elle_seule(self):
        mot_de_passe.enregistrer(MOT)
        jeton, temoin = mot_de_passe.connecter(MOT)[0], reglages.TEMOIN_SESSION
        with mock.patch.object(acces, "ask_project", side_effect=AssertionError("rien n'est demandé au projet")):
            self.assertEqual(acces.verdict_for(f"{temoin}={jeton}"), ("ok", "proprietaire"))
            self.assertEqual(acces.verdict_for(f"autre=1; {temoin}={'x' * 43}; {temoin}={jeton}; vue=main"), ("ok", "proprietaire"))  # un faux posé à côté ne bloque pas
            for cookie in ("", None, f"{temoin}=", f"{temoin}={'x' * 43}", f"{reglages.ACCES_TEMOIN}={jeton}", f"{temoin}x={jeton}", f"x{temoin}={jeton}"):
                self.assertEqual(acces.verdict_for(cookie), ("anonymous", None), cookie)
            self.assertEqual(acces.verdict_etat(f"{temoin}={jeton}"), "ok")
            mot_de_passe.fermer_session(jeton)  # fermée : plus rien ne s'ouvre, tout de suite, même pour l'état de l'aperçu
            self.assertEqual((acces.verdict_etat(f"{temoin}={jeton}"), acces.verdict_for(f"{temoin}={jeton}")), ("anonymous", ("anonymous", None)))

    def test_ce_qui_manque_se_dit_au_demarrage(self):
        self.assertIn("atboard acces", acces.avertissements()[0])
        mot_de_passe.enregistrer(MOT)
        self.assertEqual(acces.avertissements(), [])
        with mock.patch.object(reglages, "ACCES_MODE", "delegue"), mock.patch.object(reglages, "PROPRIETAIRE", ""), mock.patch.object(reglages, "ACCES_ROUTES", ()):
            self.assertEqual(len(acces.avertissements()), 2)
            with mock.patch.object(reglages, "PROPRIETAIRE", "u-1"), mock.patch.object(reglages, "ACCES_ROUTES", (("::1", 3000, "/moi"),)):
                self.assertEqual(acces.avertissements(), [])


class Delegue(unittest.TestCase):
    """Accès « delegue » : la session est celle du projet, demandée à SON serveur à chaque fois. Il est joué ici par `serveurs`."""

    ROUTES = (("10.0.0.1", 8080, "/api/moi"), ("::1", 3000, "/moi"))
    COMPTE = (200, json.dumps({"user": {"userId": "u-1", "role": "membre"}}).encode())

    def setUp(self):
        self.demandes, self.fermees, self.serveurs = [], [], {}
        test = self

        class Connexion:
            def __init__(self, hote, port, timeout=None):
                self.ou = (hote, port)

            def request(self, methode, chemin, headers):
                test.demandes.append((self.ou, methode, chemin, headers))
                self.rendu = test.serveurs.get(self.ou, OSError("personne à cette adresse"))
                if isinstance(self.rendu, Exception):
                    raise self.rendu

            def getresponse(self):
                rendu = self.rendu(test.demandes[-1][3]["Cookie"]) if callable(self.rendu) else self.rendu
                return types.SimpleNamespace(status=rendu[0], read=lambda n: rendu[1][:n])

            def close(self):
                test.fermees.append(self.ou)

        for cible, nom, valeur in ((reglages, "ACCES_MODE", "delegue"), (reglages, "ACCES_ROUTES", self.ROUTES), (reglages, "ACCES_HOTE", "app.example.org"),
                                   (reglages, "ACCES_TEMOIN", "sid"), (reglages, "ACCES_ROLE", ""), (reglages, "PROPRIETAIRE", "u-1"),
                                   (http.client, "HTTPConnection", Connexion), (acces, "_verdicts", {})):  # fmt: skip
            patch = mock.patch.object(cible, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)

    def test_ce_qui_est_demande_au_serveur_du_projet(self):
        self.serveurs[self.ROUTES[0][:2]] = self.COMPTE
        self.assertEqual(acces.ask_project("jeton-0123456789abc"), ("ok", "u-1"))
        self.assertEqual(self.demandes, [(("10.0.0.1", 8080), "GET", "/api/moi", {"Host": "app.example.org", "Cookie": "sid=jeton-0123456789abc", "Accept": "application/json"})])
        self.assertEqual(self.fermees, [("10.0.0.1", 8080)])

    def test_ce_qu_il_repond(self):
        ici = self.ROUTES[0][:2]
        dit = lambda **user: (200, json.dumps({"user": user}).encode())  # noqa: E731
        for rendu, attendu in (
            (self.COMPTE, ("ok", "u-1")), (dit(userId=42, role="x"), ("ok", "42")), (dit(role="x"), ("ok", None)), (dit(userId=True), ("ok", None)), (dit(userId=""), ("ok", None)),
            ((401, b""), ("anonymous", None)), ((403, b"{}"), ("forbidden", None)), ((200, b'{"user": null}'), ("anonymous", None)), ((200, b"{}"), ("anonymous", None)),
            ((200, b"[]"), ("anonymous", None)), ((200, b'{"user": "u-1"}'), ("anonymous", None)),
            ((200, b"<html>"), ("unavailable", None)), ((500, b""), ("unavailable", None)), ((302, b""), ("unavailable", None)),
            (OSError("refusée"), ("unavailable", None)), (http.client.BadStatusLine("x"), ("unavailable", None)),
        ):  # fmt: skip
            self.serveurs[ici] = rendu
            self.assertEqual(acces.ask_project("jeton-0123456789abc"), attendu, rendu)
        self.assertEqual(len(self.fermees), len(self.demandes))  # aucune connexion laissée ouverte

    def test_le_role_exige_et_le_proprietaire(self):
        self.serveurs[self.ROUTES[0][:2]] = self.COMPTE
        with mock.patch.object(reglages, "ACCES_ROLE", "admin"):  # un autre rôle : une session, mais pas pour la page
            self.assertEqual(acces.verdict_for("sid=jeton-0123456789abc"), ("forbidden", None))
        with mock.patch.object(reglages, "ACCES_ROLE", "membre"):
            self.assertEqual(acces.verdict_for("sid=jeton-0123456789abc"), ("ok", "u-1"))
        self.assertEqual(acces.verdict_for("sid=jeton-0123456789abc"), ("ok", "u-1"))  # sans rôle exigé : tout compte connecté
        self.assertTrue(service.est_proprietaire("u-1"))
        with mock.patch.object(reglages, "PROPRIETAIRE", ""):  # pas déclaré : personne ne l'est, pas même un compte sans identifiant
            self.assertFalse(service.est_proprietaire("u-1") or service.est_proprietaire("") or service.est_proprietaire(None))

    def test_la_route_suivante_si_l_une_ne_repond_pas(self):
        self.serveurs[self.ROUTES[1][:2]] = self.COMPTE
        self.assertEqual(acces.ask_project("jeton-0123456789abc"), ("ok", "u-1"))
        self.assertEqual([d[0] + (d[2],) for d in self.demandes], [("10.0.0.1", 8080, "/api/moi"), ("::1", 3000, "/moi")])
        self.serveurs.clear()
        self.assertEqual(acces.ask_project("jeton-0123456789abc"), ("unavailable", None))
        with mock.patch.object(reglages, "ACCES_ROUTES", ()):
            self.assertEqual(acces.verdict_for("sid=jeton-0123456789abc"), ("unavailable", None))

    def test_le_cookie_du_projet_et_lui_seul(self):
        self.serveurs[self.ROUTES[0][:2]] = lambda cookie: self.COMPTE if cookie == "sid=le-bon-0123456789abc" else (401, b"")
        self.assertEqual(acces.verdict_for("sid=un-faux-0123456789ab; sid=le-bon-0123456789abc; autre=x"), ("ok", "u-1"))
        self.assertEqual(acces.verdict_for("sid=un-faux-0123456789ab"), ("anonymous", None))
        avant = len(self.demandes)
        for cookie in ("", None, "sid=court", f"{reglages.TEMOIN_SESSION}=le-bon-0123456789abc", "autre_session=le-bon-0123456789abc", 'sid="le-bon-0123456789abc"'):
            self.assertEqual(acces.verdict_for(cookie), ("anonymous", None), cookie)
        self.assertEqual(len(self.demandes), avant)  # rien qui ressemble à sa session : rien n'est demandé

    def test_la_porte_est_celle_du_projet(self):
        """Pas de mot de passe ici : la porte renvoie à l'adresse des réglages, si elle en est une, et ne reçoit rien."""
        porte = lambda: (lambda code, corps, *reste: (code, (reste[1] if len(reste) > 1 else {}).get("Location")))(*acces.page_connexion("sid=jeton-0123456789abc"))  # noqa: E731
        self.assertEqual(porte(), (404, None))  # `[acces] connexion` n'est pas réglé
        for adresse in ("https://example.org/connexion?retour=dev", "/connexion"):
            with mock.patch.object(reglages, "ACCES_CONNEXION", adresse):
                self.assertEqual(porte(), (302, adresse))
        for adresse in ("javascript:alert(1)", "https://example.org/a b", "https://example.org/\r\nSet-Cookie: x=y", "exemple", "//example.org", "/\\example.org", "https://", ""):
            with mock.patch.object(reglages, "ACCES_CONNEXION", adresse):
                self.assertEqual(porte(), (404, None), adresse)
        self.assertEqual((acces.connecter(b"mot_de_passe=x"), acces.deconnecter("sid=jeton-0123456789abc")), (acces.INCONNU, acces.INCONNU))
        self.assertEqual(self.demandes, [])  # et rien n'est demandé au projet pour cela

    def test_l_etat_de_l_apercu_garde_son_verdict_dix_secondes(self):
        self.serveurs[self.ROUTES[0][:2]] = self.COMPTE
        self.assertEqual([acces.verdict_etat("sid=jeton-0123456789abc") for _ in range(3)], ["ok"] * 3)
        self.assertEqual(len(self.demandes), 1)
        self.assertEqual(acces.verdict_for("sid=jeton-0123456789abc")[0], "ok")  # une lecture ou une action redemande toujours
        self.assertEqual(len(self.demandes), 2)
        self.serveurs.clear()  # le serveur du projet ne répond plus : cela ne se garde pas
        self.assertEqual([acces.verdict_etat("sid=autre-0123456789abcd") for _ in range(2)], ["unavailable"] * 2)
        self.assertEqual(len(self.demandes), 6)


class Porte(Coffre):
    """Les routes du service, par sa socket : le formulaire, la connexion, la déconnexion. Accès « proprietaire »."""

    FORMULAIRE = {"Content-Type": "application/x-www-form-urlencoded"}

    def setUp(self):
        super().setUp()
        self.lancees = []
        for cible, nom, valeur in (
            (donnees, "data_payload", lambda: b'{"branches": []}'), (service.version, "constater", lambda: {"etat": "inconnu"}),
            (echanges, "launch_task", lambda *a, **k: (self.lancees.append(a), ({"tache": "x", "titre": "X"}, None))[1]),
        ):  # fmt: skip
            patch = mock.patch.object(cible, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)
        self.path = f"{self.tmp.name}/page.sock"
        with mock.patch.object(shutil, "chown"):
            self.server = service.serveur.ServeurUnix(self.path, service.Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def demander(self, method, chemin, corps=None, cookie=None, **headers):
        conn = UnixConnection(self.path)
        conn.request(method, chemin, body=corps, headers={**({"Cookie": cookie} if cookie else {}), **headers})
        res = conn.getresponse()
        texte = res.read().decode()
        res.close()
        conn.close()
        return res, texte

    def poster(self, mot, origin=reglages.ORIGIN, chemin=acces.CONNEXION, **plus):
        corps = urllib.parse.urlencode({"compte": "proprietaire", "mot_de_passe": mot})
        return self.demander("POST", chemin, corps, **self.FORMULAIRE, **({"Origin": origin} if origin else {}), **plus)

    def entrer(self):
        """Le cookie d'une session ouverte par le mot de passe : « nom=jeton »."""
        mot_de_passe.enregistrer(MOT)
        res, _ = self.poster(MOT)
        self.assertEqual(res.status, 303)
        return res.getheader("Set-Cookie").split(";", 1)[0]

    def test_sans_mot_de_passe_la_porte_dit_quoi_faire_et_rien_ne_s_ouvre(self):
        res, texte = self.demander("GET", acces.CONNEXION)
        self.assertEqual((res.status, "atboard acces" in texte, "<form" in texte), (200, True, False))
        res, texte = self.poster(MOT)
        self.assertEqual((res.status, res.getheader("Set-Cookie"), "atboard acces" in texte), (403, None, True))
        self.assertEqual(self.demander("GET", "/__versions/donnees")[0].status, 401)
        self.assertEqual(self.demander("POST", "/__versions/tache", '{"consigne": "corrige la page"}', Origin=reglages.ORIGIN)[0].status, 401)
        self.assertEqual((self.lancees, os.path.exists(self.sessions)), ([], False))

    def test_le_formulaire_se_suffit(self):
        mot_de_passe.enregistrer(MOT)
        with mock.patch.object(reglages, "PROJET", 'Un <b>projet</b> & "co"'):
            res, texte = self.demander("GET", acces.CONNEXION)
        self.assertEqual((res.status, res.getheader("Content-Type"), res.getheader("Cache-Control")), (200, "text/html; charset=utf-8", "no-store"))
        self.assertEqual((res.getheader("X-Frame-Options"), res.getheader("Referrer-Policy"), res.getheader("X-Content-Type-Options")), ("DENY", "same-origin", "nosniff"))
        # Le navigateur n'applique que le style de la page (son empreinte), n'envoie le formulaire qu'ici, et ne charge rien d'autre.
        style = re.search(r"<style>(.*?)</style>", texte, re.S)[1]
        politique = res.getheader("Content-Security-Policy")
        self.assertIn("style-src 'sha256-" + base64.b64encode(hashlib.sha256(style.encode()).digest()).decode() + "'", politique)
        for regle in ("default-src 'none'", "form-action 'self'", "frame-ancestors 'none'", "base-uri 'none'"):
            self.assertIn(regle, politique)
        self.assertEqual(re.findall(r'\b(?:href|src|action)="([^"]*)"', texte), ["data:,", "/__vue/connexion"])
        for absent in ("<script", "<img", "http://", "https://", "url(", "@import", "<link rel=\"stylesheet\""):
            self.assertNotIn(absent, texte)
        self.assertIn('<html lang="fr">', texte)
        self.assertIn("prefers-color-scheme:dark", style)  # clair et sombre, selon l'appareil
        self.assertRegex(texte, r'<input id="mot" name="mot_de_passe" type="password" autocomplete="current-password"[^>]* required')
        self.assertIn('<form method="post" action="/__vue/connexion">', texte)
        self.assertIn("Un &lt;b&gt;projet&lt;/b&gt; &amp; &quot;co&quot;", texte)  # le nom du projet, jamais interprété
        self.assertNotIn("<b>", texte)

    def test_le_mot_de_passe_ouvre_la_session_du_proprietaire(self):
        mot_de_passe.enregistrer(MOT)
        res, texte = self.poster("pas le bon mot de passe")
        self.assertEqual((res.status, res.getheader("Set-Cookie"), "Mot de passe incorrect." in texte, "<form" in texte), (401, None, True, True))
        res, texte = self.poster(MOT)
        self.assertEqual((res.status, res.getheader("Location"), texte), (303, "/", ""))
        cookie = res.getheader("Set-Cookie")
        self.assertRegex(cookie, r"^__Host-atboard_session=[A-Za-z0-9_-]{43}; Path=/; Max-Age=2592000; Secure; HttpOnly; SameSite=Lax$")
        nom_jeton = cookie.split(";", 1)[0]
        res, texte = self.demander("GET", "/__versions/donnees", cookie=nom_jeton)
        self.assertEqual((res.status, json.loads(texte)["moi"]["proprietaire"]), (200, True))
        # Les trois gardes d'une écriture tiennent toujours : l'origine de la page, la session, le propriétaire.
        tache = lambda **k: self.demander("POST", "/__versions/tache", '{"consigne": "corrige la page"}', **k)[0].status  # noqa: E731
        self.assertEqual([tache(cookie=nom_jeton), tache(cookie=nom_jeton, Origin=reglages.APP_SERVIE), tache(Origin=reglages.ORIGIN)], [403, 403, 401])
        self.assertEqual(tache(cookie=nom_jeton[:-1] + ("A" if nom_jeton[-1] != "A" else "B"), Origin=reglages.ORIGIN), 401)
        self.assertEqual(self.lancees, [])
        self.assertEqual(tache(cookie=nom_jeton, Origin=reglages.ORIGIN), 202)
        self.assertEqual(self.lancees, [("corrige la page", reglages.COMPTE_DEFAUT, "", "", "")])
        res, _ = self.demander("GET", acces.CONNEXION, cookie=nom_jeton)  # déjà entré : rien à saisir
        self.assertEqual((res.status, res.getheader("Location")), (303, "/"))
        # Ni le mot de passe ni le jeton ne vont au journal.
        self.assertEqual(self.dits, ["connexion : mot de passe refusé", "connexion : session ouverte"])

    def test_la_porte_exige_l_origine_de_la_page(self):
        mot_de_passe.enregistrer(MOT)
        with mock.patch.object(mot_de_passe, "connecter", side_effect=AssertionError("rien n'est comparé")):
            for origine in (None, reglages.APP_SERVIE, "https://example.org", "null", reglages.ORIGIN + "/"):
                res, texte = self.poster(MOT, origin=origine)
                self.assertEqual((res.status, res.getheader("Set-Cookie"), "ne vient pas de cette page" in texte), (403, None, True), origine)
        self.assertEqual((mot_de_passe.attente(), self.dits, self.ecrit(self.sessions)["sessions"]), (0, [], {}))

    def test_trop_d_essais_la_porte_fait_attendre(self):
        mot_de_passe.enregistrer(MOT)
        self.assertEqual([self.poster("pas le bon, non")[0].status for _ in range(2)], [401, 401])
        res, texte = self.poster("toujours pas le bon")
        self.assertEqual((res.status, "Prochain essai dans 2 s." in texte), (401, True))
        res, texte = self.poster(MOT)  # le bon, mais trop tôt : il n'est pas comparé
        self.assertEqual((res.status, res.getheader("Retry-After"), res.getheader("Set-Cookie"), "Réessaie dans 2 s." in texte), (429, "2", None, True))
        self.avance += 2.5
        self.assertEqual(self.poster(MOT)[0].status, 303)

    def test_se_deconnecter_ferme_la_session_ici_et_efface_son_cookie(self):
        cookie = self.entrer()
        for origine in (None, reglages.APP_SERVIE, "null"):  # un autre site ne déconnecte personne
            self.assertEqual(self.poster("", origin=origine, chemin=acces.DECONNEXION, cookie=cookie)[0].status, 403)
        self.assertEqual(self.demander("GET", "/__versions/donnees", cookie=cookie)[0].status, 200)
        res, texte = self.demander("POST", acces.DECONNEXION, cookie=cookie, Origin=reglages.ORIGIN)
        self.assertEqual((res.status, res.getheader("Location"), texte), (303, "/__vue/connexion", ""))
        self.assertEqual(res.getheader("Set-Cookie"), "__Host-atboard_session=; Path=/; Max-Age=0; Secure; HttpOnly; SameSite=Lax")
        self.assertEqual(self.demander("GET", "/__versions/donnees", cookie=cookie)[0].status, 401)  # le jeton ne vaut plus rien, où qu'il soit resté
        self.assertEqual(self.demander("POST", acces.DECONNEXION, cookie=cookie, Origin=reglages.ORIGIN)[0].status, 303)  # déjà sorti : pareil
        self.assertEqual(self.demander("GET", acces.CONNEXION, cookie=cookie)[0].status, 200)

    def test_un_formulaire_vide_ou_trop_long(self):
        mot_de_passe.enregistrer(MOT)
        for corps in ("", "mot_de_passe=", "autre=champ", "mot_de_passe"):
            res, texte = self.demander("POST", acces.CONNEXION, corps, Origin=reglages.ORIGIN, **self.FORMULAIRE)
            self.assertEqual((res.status, "Saisis le mot de passe." in texte), (400, True), corps)
        self.assertEqual((mot_de_passe._frein["echecs"], self.dits), (0, []))  # rien de saisi n'est pas un essai
        res, texte = self.poster("x" * (acces.OCTETS_FORMULAIRE + 1))
        self.assertEqual((res.status, json.loads(texte)), (413, {"erreur": "message trop long"}))
        self.assertEqual(self.demander("POST", acces.CONNEXION, Origin=reglages.ORIGIN, **{"Content-Length": "beaucoup"})[0].status, 400)

    def test_un_mot_de_passe_garde_ses_signes_dans_le_formulaire(self):
        signes = "  1 + 1 = 2 & 50 % « d'été » 🔑  "
        mot_de_passe.enregistrer(signes)
        self.assertEqual(self.poster(signes)[0].status, 303)
        self.assertEqual(self.poster(signes.strip())[0].status, 401)

    def test_les_sessions_qui_ne_s_ecrivent_pas_n_ouvrent_rien(self):
        mot_de_passe.enregistrer(MOT)
        with mock.patch.object(mot_de_passe, "_ecrire", side_effect=PermissionError(13, "refusé", self.sessions)):
            res, texte = self.poster(MOT)
        self.assertEqual((res.status, res.getheader("Set-Cookie"), "Connexion impossible" in texte), (500, None, True))
        self.assertEqual(self.dits, ["connexion impossible : PermissionError"])  # ni chemin, ni mot de passe
        self.assertEqual(self.poster(MOT)[0].status, 303)  # et ce n'était pas un essai manqué


if __name__ == "__main__":
    unittest.main()
