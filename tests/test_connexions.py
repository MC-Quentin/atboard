"""Connecter ses comptes depuis la page : de vrais processus, qui parlent comme les programmes officiels (relevé le 21/12 sur
Claude Code 2.1.354, Codex 0.177.4 et gh 2.108.0), et aucun vrai compte.

    python3 -m unittest discover -s tests -t .
"""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from atboard.socle import reglages, systeme
from atboard.versions import connexions, quotas
from tests import NODE, OUTIL, test_page

# Un programme qui se connecte « pour de faux » : il note qu'il l'est dans son dossier, comme le vrai range son identifiant.
FAUX = r'''#!{python}
import json, os, sys, time
args, d = sys.argv[1:], "{tmp}"
qui = os.path.basename(sys.argv[0]) + ("-" + os.path.basename(os.environ["CLAUDE_CONFIG_DIR"]) if os.environ.get("CLAUDE_CONFIG_DIR") else "")
marque = f"{{d}}/{{qui}}.connecte"
ici = os.path.exists(marque)
open(f"{{d}}/appels", "a").write(json.dumps([qui, args]) + "\n")
def dit(t): sys.stdout.write(t); sys.stdout.flush()
def attendre(nom):
    while not os.path.exists(f"{{d}}/{{nom}}"): time.sleep(.01)
if qui.startswith("claude"):
    if args[1] == "status":
        print(json.dumps({{"loggedIn": ici, "email": "moi@example.org" if ici else None, "subscriptionType": "max" if ici else None, "loginExpiresAt": "2030-01-15T09:00:00.000Z" if ici else None}}))
        sys.exit(0 if ici else 1)
    dit("Opening browser to sign in…\nIf the browser didn't open, visit:\nhttps://claude.ai/oauth/auth")
    time.sleep(.05)  # un lien coupé en deux
    dit("orize?code=true&state=abc\nPaste code here if prompted > ")
    code = sys.stdin.readline().strip()
    if code != "bon-code#abc":
        dit(f"Couldn't log in: {{code}} wasn't accepted.\n"); sys.exit(1)
    open(marque, "w"); dit("Login successful.\n")
elif qui == "codex":
    if args[1:] == ["status"]:
        sys.stderr.write("Logged in using ChatGPT\n" if ici else "Not logged in\n"); sys.exit(0 if ici else 1)
    dit("Welcome to Codex [v\x1b[90m0.177.4\x1b[0m]\n1. Open this link\n   \x1b[94mhttps://auth.openai.com/codex/device\x1b[0m\n\n2. Enter this one-time code\n   \x1b[94mF3K9-GQPDO\x1b[0m\n\n")
    attendre("accord"); open(marque, "w")
else:
    if args[1] == "status":
        if "--json" in args and os.path.exists(f"{{d}}/gh-ancien"): sys.stderr.write("unknown flag: --json\n"); sys.exit(1)
        if "--json" in args: print(json.dumps({{"hosts": {{"github.com": [{{"state": "success", "active": True, "login": "moi"}}]}} if ici else {{}}}}))
        sys.exit(0 if ici else 1)
    dit("! First copy your one-time code: AB12-CD34\nOpen this URL to continue in your web browser: https://github.com/login/device\n")
    attendre("accord"); open(marque, "w")
'''


class AvecDesProgrammes(unittest.TestCase):
    """Les programmes faux, à la place des vrais ; `systemd-run` ôté : le reste de la commande tourne tel quel."""

    def poser(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        for nom in ("claude", "codex", "gh"):
            with open(f"{self.tmp}/{nom}", "w", encoding="utf-8") as f:
                f.write(FAUX.format(python=sys.executable, tmp=self.tmp))
            os.chmod(f"{self.tmp}/{nom}", 0o755)
        self.unites, self.arretees, self.redemande = [], [], mock.Mock()

        def sans_systemd(unite, compte, env, commande, duree):
            self.unites.append((unite, compte, duree))
            return ["env", "-i", *(f"{k}={v}" for k, v in env.items()), *commande]

        def arreter(unite):
            self.arretees.append(unite)
            connexion = next((c for c in connexions._en_cours.values() if c.unite == unite), None)
            if connexion:
                connexion.proc.kill()

        for patch in (mock.patch.object(connexions, "dans_son_unite", sans_systemd), mock.patch.object(connexions, "arreter_unite", arreter),
                      mock.patch.object(reglages, "CLAUDE", f"{self.tmp}/claude"), mock.patch.object(systeme, "codex", lambda: f"{self.tmp}/codex"),
                      mock.patch.dict(os.environ, {"PATH": f"{self.tmp}:{os.environ['PATH']}"}), mock.patch.dict(connexions._etats, clear=True),
                      mock.patch.dict(connexions._en_cours, clear=True), mock.patch.object(quotas, "redemander", self.redemande), mock.patch.object(connexions.depot, "essayer", lambda *_, **__: "git@github.com:moi/projet.git")):  # fmt: skip
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(self.finir)

    def finir(self):
        for connexion in list(connexions._en_cours.values()):
            if connexion.proc.poll() is None:
                connexion.proc.kill()
            connexion.fil.join(10)

    def marquer(self, nom):
        with open(f"{self.tmp}/{nom}", "w"):
            pass

    def appels(self):
        with open(f"{self.tmp}/appels", encoding="utf-8") as f:
            return [json.loads(x) for x in f]

    def jusqu_a(self, compte, *etats):
        fin = time.monotonic() + 15
        while time.monotonic() < fin:
            vue = connexions._en_cours[compte].dite()
            if vue["etat"] in etats:
                return vue
            time.sleep(0.01)
        self.fail(f"{compte} : {vue}")


class Connecter(AvecDesProgrammes):
    def setUp(self):
        self.poser()

    def test_chaque_compte_dit_s_il_est_connecte(self):
        for nom in ("claude.connecte", "gh.connecte"):
            self.marquer(nom)
        lus = {x["id"]: x for x in connexions.tous()}
        self.assertEqual([*lus], [*reglages.PROFILS, "codex", "github"])
        self.assertEqual({k: v for k, v in lus["principal"].items() if k in ("genre", "nom", "connecte", "qui", "offre", "en_cours")},
                         {"genre": "claude", "nom": "Principal", "connecte": True, "qui": "moi@example.org", "offre": "max", "en_cours": None})  # fmt: skip
        self.assertEqual((lus["second"]["connecte"], lus["codex"]["connecte"], lus["codex"]["coupe"]), (False, False, True))  # chacun son dossier
        self.assertEqual((lus["github"]["connecte"], lus["github"]["qui"], lus["github"]["nom"]), (True, "moi", "GitHub"))
        avant = len(self.appels())
        connexions.tous()
        self.assertEqual(len(self.appels()), avant)  # relus il y a moins d'une minute : rien n'est relancé

    def test_un_gh_d_avant_json_et_un_programme_absent(self):
        self.marquer("gh.connecte")
        self.marquer("gh-ancien")
        self.assertEqual(connexions.etat("github"), {"connecte": True})
        with mock.patch.object(systeme, "codex", lambda: None):
            self.assertEqual(connexions.etat("codex"), {"absent": True})
            with self.assertRaises(RuntimeError):
                connexions.demander("codex")

    def test_une_cle_ne_se_montre_pas(self):
        self.assertEqual(connexions.lire_etat("codex", 0, "Logged in using an API key - sk-proj-***ABCDE"), {"connecte": True, "offre": "clé d'API"})

    def test_claude_donne_un_lien_et_attend_son_code(self):
        self.assertFalse(connexions.etat("second")["connecte"])
        connexions.demander("second")
        vue = self.jusqu_a("second", "attente")
        self.assertEqual((vue["lien"], vue["code"], vue["a_recoller"]), ("https://claude.ai/oauth/authorize?code=true&state=abc", None, True))  # entier
        self.assertIsNotNone(connexions.demander("second"))  # redemandée : la même
        self.assertEqual(len([x for x in self.appels() if "login" in x[1]]), 1)
        connexions.demander("second", code=" bon-code#abc\n")
        self.jusqu_a("second", "faite")
        self.assertTrue(connexions.etat("second")["connecte"])  # relu, sans attendre une minute
        self.assertFalse(connexions.etat("principal")["connecte"])
        self.redemande.assert_called_once_with()  # ses limites se redemandent
        self.assertIn((f"{reglages.PREFIXE}-connexion-second", "second", connexions.DUREE), self.unites)
        self.assertEqual(connexions.suivre("second")["etat"], "faite")
        self.assertIsNone(connexions.suivre("second"))  # dite une fois

    def test_un_code_refuse_se_dit_sans_etre_repete(self):
        connexions.demander("principal")
        self.jusqu_a("principal", "attente")
        for faux in ("", "court", "deux mots-de-trop", "a\nb-12345678", "é" * 20):
            with self.assertRaises(ValueError):
                connexions.demander("principal", code=faux)
        journal = io.StringIO()
        with contextlib.redirect_stderr(journal):
            connexions.demander("principal", code="mauvais-code#xyz")
            vue = self.jusqu_a("principal", "ratee")
        self.assertIn("Couldn't log in", vue["erreur"])
        self.assertNotIn("mauvais-code", json.dumps(vue) + journal.getvalue())
        with self.assertRaises(ValueError):  # finie : le code suivant irait dans le vide
            connexions.demander("principal", code="bon-code#abc")

    def test_chatgpt_et_github_donnent_un_code_a_taper(self):
        for compte, lien, code in (("codex", "https://auth.openai.com/codex/device", "F3K9-GQPDO"), ("github", "https://github.com/login/device", "AB12-CD34")):
            connexions.demander(compte)
            vue = self.jusqu_a(compte, "attente")
            self.assertEqual((vue["lien"], vue["code"], vue["a_recoller"]), (lien, code, False))
            with self.assertRaises(ValueError):
                connexions.demander(compte, code="bon-code#abc")
        self.marquer("accord")
        for compte in ("codex", "github"):
            self.jusqu_a(compte, "faite")
            self.assertTrue(connexions.etat(compte)["connecte"])

    def test_github_garde_le_protocole_du_depot(self):
        for adresse, attendu in (("git@github.com:moi/projet.git", "ssh"), ("https://github.com/moi/projet.git", "https"), (None, "ssh")):
            with mock.patch.object(connexions.depot, "essayer", lambda *_, adresse=adresse, **__: adresse):
                demande = connexions.arguments("github")
            self.assertEqual(demande[demande.index("--git-protocol") + 1], attendu)

    def test_abandonner_arrete_le_programme(self):
        connexions.demander("codex")
        self.jusqu_a("codex", "attente")
        connexion = connexions._en_cours["codex"]
        self.assertIsNone(connexions.demander("codex", annuler=True))
        connexion.fil.join(10)
        self.assertIsNotNone(connexion.proc.poll())
        self.assertEqual((connexion.etat, connexions.suivre("codex")), ("annulee", None))
        self.assertIn(f"{reglages.PREFIXE}-connexion-codex", self.arretees)

    def test_un_lien_ailleurs_ne_se_montre_pas(self):
        connexion = object.__new__(connexions.Connexion)
        for texte in ("https://claude.ai.example.org/oauth?x=1 \n", "http://claude.ai/oauth \n", "https://example.org/claude.ai \n", "https://claude.ai/oauth?coup"):
            connexion.compte, connexion.etat, connexion.lien, connexion.texte = "principal", "depart", None, texte
            connexion.lire()
            self.assertEqual((connexion.etat, connexion.lien), ("depart", None), texte)

    def test_un_compte_inconnu(self):
        with self.assertRaises(ValueError):
            connexions.demander("personne")

    def test_dans_sa_propre_unite(self):
        mock.patch.stopall()
        commande = connexions.dans_son_unite("x-connexion-github", "github", {"HOME": "/root"}, ["gh", "auth"], 9)
        self.assertEqual((commande[0], commande[-3:]), ("systemd-run", ["--setenv=HOME=/root", "gh", "auth"]))
        for voulu in ("--unit=x-connexion-github", "--pipe", "--wait", f"--slice={reglages.SLICE}", "RuntimeMaxSec=9", "MemoryMax=200M"):
            self.assertIn(voulu, commande)


class ParLaPage(test_page.AvecService, AvecDesProgrammes):
    def setUp(self):
        super().setUp()
        self.poser()

    def poster(self, corps, **qui):
        return self.ask("POST", "connecter", body=json.dumps(corps), Origin=reglages.ORIGIN, **qui)

    def test_au_proprietaire_seul(self):
        for jeton, attendu in (("autre-admis-0123456789", 403), ("inconnu-0123456789", 401)):
            self.assertEqual([self.ask("GET", route, token=jeton)[0] for route in ("connexions", "connexions/codex")], [attendu] * 2)
            self.assertEqual(self.poster({"compte": "codex"}, token=jeton)[0], attendu)
        self.assertEqual(self.ask("POST", "connecter", body='{"compte": "codex"}', Origin="https://example.org")[0], 403)
        self.assertFalse(os.path.exists(f"{self.tmp}/appels"))  # rien n'a été lancé

    def test_du_lien_au_compte_connecte(self):
        self.assertEqual(self.poster({"compte": "principal"})[0], 202)
        self.jusqu_a("principal", "attente")
        self.assertEqual(self.ask("GET", "connexions/principal")[1]["connexion"]["etat"], "attente")
        self.assertEqual(self.poster({"compte": "principal", "code": "non"})[0], 400)
        self.assertEqual(self.poster({"compte": "principal", "code": "bon-code#abc"})[0], 202)
        self.jusqu_a("principal", "faite")
        lus = self.ask("GET", "connexions")[1]["comptes"]
        self.assertEqual((lus[0]["id"], lus[0]["connecte"], lus[0]["en_cours"]["etat"]), ("principal", True, "faite"))


@unittest.skipUnless(NODE, "node absent")
class DansLaPage(unittest.TestCase):
    def voir(self, parcours):
        fait = subprocess.run([NODE, os.path.join(os.path.dirname(__file__), "page_connexions.cjs"), f"{OUTIL}/page", parcours], capture_output=True, text=True, timeout=60)
        self.assertEqual(fait.returncode, 0, fait.stderr[-2000:])
        return json.loads(fait.stdout)

    def test_les_comptes_et_leur_bouton(self):
        vu = self.voir("liste")
        self.assertEqual(vu["rangs"], [["Principal", "Claude Max · moi@example.org", "Reconnecter"], ["Second", "Pas connecté", "Connecter"], ["ChatGPT", "Connecté", "Reconnecter"], ["GitHub", "moi", "Reconnecter"]])
        self.assertFalse(self.voir("autre")["bouton"])  # les réglages ne sont qu'au propriétaire

    def test_claude_le_lien_puis_le_code(self):
        vu = self.voir("claude")
        self.assertEqual(vu["lien"], ["https://claude.ai/oauth/authorize?a=1&b=2", "_blank", "noopener noreferrer"])
        self.assertEqual(vu["garde"], "bon-code")  # un regard sur la connexion n'efface pas ce qu'on colle
        self.assertEqual(vu["envois"], [{"compte": "second"}, {"compte": "second", "code": "bon-code"}])
        self.assertEqual((vu["toast"], vu["rang"]), ("Second : connecté", ["Second", "Claude Pro · deux@example.org", "Reconnecter"]))

    def test_chatgpt_previent_avant_de_couper(self):
        vu = self.voir("codex")
        self.assertIn("s'efface dès le départ", vu["avant"])
        self.assertEqual(vu["rien"], 0)
        self.assertEqual((vu["code"], vu["envois"]), ("F3K9-GQPDO", [{"compte": "codex"}, {"compte": "codex", "annuler": True}]))
        self.assertEqual(vu["apres"], 0)
