"""Ce que Claude Code attend du propriétaire : tenu ouvert par un crochet, répondu par la page seule, une demande à la fois.

Aucune session : le crochet tourne ici, dans un fil ou un processus, devant une fiche et un journal inventés."""

import io
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from atboard import commandes
from atboard.conversations import attentes, contenu, etat
from atboard.socle import commun, reglages, systeme
from atboard.taches import attente
from tests import OUTIL, lire
from tests.faux_session import CHEMIN, Faux

QUESTIONS = [{"question": "Quelle couleur ?", "header": "Couleur", "multiSelect": False, "options": [{"label": "Rouge", "description": "chaude"}, {"label": "Bleu", "description": "froide"}]},
             {"question": "Quels écrans ?", "header": "Écrans", "multiSelect": True, "options": [{"label": "iPhone"}, {"label": "iPad"}, {"label": "Mac"}]}]  # fmt: skip
OUI, NON = {"decision": "oui"}, {"decision": "non"}


def dit(sortie):
    return sortie["hookSpecificOutput"]["decision"]


class Tenue(unittest.TestCase):
    """Le crochet et la page, dans le même processus ; `self.statut` : ce que Claude Code dit de sa session."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.journal, self.statut, self.unite, self.annonces, self.rendu = f"{tmp.name}/s.jsonl", "waiting", reglages.PAGE_UNITE, [], []
        self.claude = os.getpid()  # un processus en vie
        for module, nom, valeur in (
            (reglages, "ATTENTES", f"{tmp.name}/attentes"), (attentes, "PAS", 0.02), (attentes, "ANNONCE", 0), (attentes, "CONFIRMATION", 0.4),
            (systeme, "fiche_session", lambda pid: {"status": self.statut, "waitingFor": "permission prompt"}), (systeme, "unite", lambda pid: self.unite),
        ):  # fmt: skip
            patch = mock.patch.object(module, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(self.finir)
        self.fils = []

    def finir(self):
        self.statut = "busy"
        for fil in self.fils:
            fil.join(5)

    def plus_tard(self, fonction, *arguments):
        """Dans un dixième de seconde, pendant que le test répond ; attendu à la fin : le dossier du test est encore là."""
        fil = threading.Timer(0.1, fonction, arguments)
        self.fils.append(fil)
        fil.start()

    def ecrire(self, **e):
        with open(self.journal, "a", encoding="utf-8") as f:
            f.write(json.dumps(e) + "\n")

    def appel(self, ident, outil, entree):
        self.ecrire(type="assistant", message={"content": [{"type": "tool_use", "id": ident, "name": outil, "input": entree}]})

    def resultat(self, ident):
        self.ecrire(type="user", message={"content": [{"type": "tool_result", "tool_use_id": ident, "content": "fait"}]})

    def decide(self, ident, decision="allow"):
        self.ecrire(type="attachment", attachment={"type": "hook_permission_decision", "decision": decision, "toolUseID": ident, "hookEvent": "PermissionRequest"})

    def demander(self, outil="Bash", entree=None, ident="t1", suivie=True, brut=None, **e):
        """Une demande, son crochet qui l'attend, et Claude Code qui note sa décision au journal (`suivie`)."""
        entree = entree if entree is not None else {"command": "rm -rf build", "description": "Retirer le dossier construit"}
        self.appel(ident, outil, brut or entree)
        demande = attentes.recevoir("route", {"tool_name": outil, "tool_input": entree, "transcript_path": self.journal, **e})

        def tenir():
            ecrit = attentes.tenir(demande, self.claude, self.annonces.append)
            self.rendu.append(ecrit)
            if ecrit and suivie:
                self.decide(ident, dit(ecrit)["behavior"])

        self.fils.append(threading.Thread(target=tenir, daemon=True))
        self.fils[-1].start()
        self.attendre(lambda: any(d["id"] == demande["id"] for d in attentes.de("route")))
        return demande

    def attendre(self, essai):
        fin = time.monotonic() + 5
        while not essai():
            self.assertLess(time.monotonic(), fin, "rien au bout de 5 s")
            time.sleep(0.01)

    def repondre(self, demande, reponse, vue=None, nom="route"):
        return attentes.repondre(nom, demande["id"], vue or demande["empreinte"], reponse)

    def ecrit(self, rang=0):
        """Ce que le crochet a rendu. Son fil répond à la page, ferme la demande, PUIS le note ici : il s'attend."""
        self.attendre(lambda: len(self.rendu) > rang)
        return self.rendu[rang]

    def test_autoriser_une_fois(self):
        d = self.demander()
        self.assertIsNone(self.repondre(d, OUI))
        self.assertEqual(dit(self.ecrit()), {"behavior": "allow"})  # ni règle, ni changement de mode, ni commande modifiée
        self.attendre(lambda: attentes.de("route") == [])
        self.assertEqual(os.listdir(reglages.ATTENTES), [])

    def test_refuser_avec_un_mot(self):
        self.assertIsNone(self.repondre(self.demander(), {**NON, "mot": "garde le dossier\x1b[2J"}))
        self.assertEqual(dit(self.ecrit())["behavior"], "deny")
        self.assertTrue(dit(self.ecrit())["message"].endswith("the user said:\ngarde le dossier[2J"))
        d = self.demander(ident="t2")
        self.assertEqual(self.repondre(d, {**NON, "mot": "x" * 4001}), attentes.INCOMPLETE)
        self.assertIsNone(self.repondre(d, NON))
        self.assertTrue(dit(self.ecrit(1))["message"].endswith("STOP what you are doing and wait for the user to tell you how to proceed."))

    def test_l_agent_recoit_exactement_la_reponse(self):
        d = self.demander("AskUserQuestion", {"questions": QUESTIONS})
        self.assertIsNone(self.repondre(d, {"reponses": [{"choix": [], "autre": "Vert « sapin »\nmais clair"}, {"choix": [2, 0], "autre": "et la montre"}]}))
        self.assertEqual(dit(self.ecrit()), {"behavior": "allow", "updatedInput": {"questions": QUESTIONS, "answers": {
            "Quelle couleur ?": "Vert « sapin »\nmais clair", "Quels écrans ?": "iPhone, Mac, et la montre"}}})  # fmt: skip

    def test_une_reponse_incomplete_ne_repond_a_rien(self):
        d = self.demander("AskUserQuestion", {"questions": QUESTIONS})
        bonne = {"choix": [0], "autre": ""}
        for mauvaises in ([bonne], [bonne, {"choix": [], "autre": " "}], [{"choix": [0, 1]}, bonne], [{"choix": [0], "autre": "x"}, bonne], [{"choix": [7]}, bonne],
                          [{"choix": [], "autre": "x" * 4001}, bonne], [{"choix": [-1]}, bonne], [{"choix": [True]}, bonne], [{"choix": ["Rouge"]}, bonne], None, "oui"):  # fmt: skip
            self.assertEqual(self.repondre(d, {"reponses": mauvaises}), attentes.INCOMPLETE, mauvaises)
        self.assertEqual(self.repondre(d, OUI), attentes.INCOMPLETE)  # une question ne s'autorise pas
        self.assertIn(self.repondre(d, {"reponses": [3, 4]}), (attentes.INCOMPLETE, attentes.PAS_PRISE))
        self.assertEqual([x["id"] for x in attentes.de("route")], [d["id"]])
        self.assertEqual(self.rendu, [])

    def test_seule_la_page_est_ecoutee(self):
        """Un agent est root : ce qui compte est que rien, dans sa session, n'ait l'identité du service de la page."""
        d = self.demander()
        prefixe = reglages.PREFIXE  # les unités d'une installation portent toutes son préfixe : celles d'une autre ne sont pas la page
        for unite in ("tmux-spawn.scope", "session-3.scope", "", f"{reglages.PAGE_UNITE}.scope", f"{prefixe}-essai-faux.service", f"{prefixe}-reponse.service", f"autre-{reglages.PAGE_UNITE}"):
            self.unite = unite
            self.assertEqual(self.repondre(d, OUI), attentes.RESERVEE, unite)
        self.assertEqual(self.rendu, [])
        for unite, installe, attendu in ((f"{prefixe}-essai-page.service", True, attentes.RESERVEE), (f"{prefixe}-essai-9453-page.service", False, None)):
            self.unite = unite  # une page à l'essai ne répond pas aux sessions de l'outil en service
            with mock.patch.object(reglages, "INSTALLE", installe):
                self.assertEqual(self.repondre(d, OUI), attendu)

    def test_aucune_commande_ne_repond(self):
        self.assertEqual([c for c in commandes.COMMANDES if c.startswith("repond") or "autoris" in c], [])
        source = "".join(lire(f"atboard/{f}") for f in ("commandes.py", "taches/attente.py", "taches/lancement.py"))
        self.assertNotIn("attentes.repondre", source)

    def test_une_demande_changee_ou_d_une_autre_tache(self):
        d = self.demander()
        self.assertEqual(self.repondre(d, OUI, vue="0" * 64), attentes.CHANGEE)
        self.assertEqual(self.repondre(d, OUI, nom="autre"), attentes.PASSEE)
        self.assertEqual(self.repondre({**d, "id": "../../etc/x"}, OUI), attentes.PASSEE)
        # La fiche réécrite avec une autre commande : le crochet compare à la sienne.
        fiche = f"{reglages.ATTENTES}/{d['id']}.json"
        faux = {**commun.lire_json(fiche), "entree": {"command": "ls"}, "empreinte": attentes.empreinte("Bash", {"command": "ls"})}
        with open(fiche, "w", encoding="utf-8") as f:
            json.dump(faux, f)
        self.assertEqual(self.repondre(faux, OUI), attentes.CHANGEE)
        self.assertEqual(self.rendu, [])
        self.assertNotEqual(attentes.empreinte("Bash", {"command": "ls"}), attentes.empreinte("Bash", {"command": "ls", "timeout": 1}))

    def test_repondue_ailleurs_elle_disparait(self):
        d = self.demander()
        self.statut = "busy"  # « Yes » au dialogue : la commande tourne, le journal n'en dit encore rien
        self.attendre(lambda: attentes.de("route") == [])
        self.assertEqual(self.repondre(d, OUI), attentes.PASSEE)
        self.assertEqual(([self.ecrit()], len(self.rendu)), ([None], 1))

    def test_un_resultat_au_journal_la_ferme_meme_si_une_autre_attend(self):
        a, b = self.demander(entree={"command": "a"}, ident="ta"), self.demander(entree={"command": "b"}, ident="tb")
        self.resultat("ta")
        self.attendre(lambda: len(attentes.de("route")) == 1)
        self.assertEqual((attentes.de("route")[0]["id"], self.repondre(a, OUI)), (b["id"], attentes.PASSEE))

    def test_la_decision_d_une_autre_demande_ne_confirme_pas_celle_ci(self):
        a, b = self.demander(ident="ta", suivie=False), self.demander(ident="tb", suivie=False)  # la même commande, deux fois
        self.assertEqual(self.repondre(a, OUI), attentes.SEMBLABLE)
        self.attendre(lambda: len(attentes.de("route")) == 1)
        self.plus_tard(self.decide, "ta")  # la première n'attend plus, mais sa décision s'inscrit pendant qu'on répond à l'autre
        self.assertEqual(self.repondre(b, NON), attentes.SEMBLABLE)
        self.attendre(lambda: attentes.de("route") == [])
        c = self.demander(entree={"command": "seule"}, ident="tc")
        self.assertIsNone(self.repondre(c, OUI))  # sans jumelle, la preuve compte de nouveau

    def test_un_appel_que_le_crochet_n_a_pas_reconnu_se_confirme_quand_meme(self):
        """Claude Code a complété l'entrée (un paramètre par défaut) : seule demande de cet outil, la décision est la sienne."""
        d = self.demander(entree={"command": "ls"}, brut={"command": "ls", "inconnu": 1})
        self.assertIsNone(self.repondre(d, OUI))
        c = self.demander(entree={"command": "pwd"}, brut={"command": "pwd", "inconnu": 1}, ident="t2", suivie=False)
        self.plus_tard(lambda: (self.appel("t9", "Read", {}), self.decide("t9")))  # la décision d'un autre outil
        self.assertEqual(self.repondre(c, OUI), attentes.PAS_PRISE)

    def test_une_reponse_que_claude_code_ignore_le_dit(self):
        """Le dialogue a répondu dans la même seconde : le crochet écrit, Claude Code n'en tient pas compte, le journal n'en a rien."""
        self.assertEqual(self.repondre(self.demander(suivie=False), OUI), attentes.PAS_PRISE)

    def test_le_doute_la_laisse_ouverte(self):
        d = self.demander()
        self.statut = "un mot nouveau"
        self.demander(entree={"command": "x"}, ident="t2")
        self.ecrire(type="on ne sait pas")
        time.sleep(0.2)
        self.assertEqual(len(attentes.de("route")), 2)
        self.assertIsNone(self.repondre(d, NON))

    def test_deux_reponses_a_la_fois_une_seule_compte(self):
        d, vus = self.demander(), []
        fils = [threading.Thread(target=lambda x=x: vus.append(self.repondre(d, x))) for x in (OUI, NON, OUI)]
        for fil in fils:
            fil.start()
        for fil in fils:
            fil.join(5)
        self.assertIsNotNone(self.ecrit())
        self.assertEqual((vus.count(None), len(vus), len(self.rendu)), (1, 3, 1))

    def test_un_sous_agent_et_un_plan_se_repondent_dans_l_app(self):
        for outil, plus in (("Bash", {"agent_id": "a1", "agent_type": "Explore"}), ("ExitPlanMode", {})):
            d = self.demander(outil, {"command": "ls"}, ident=outil, **plus)
            self.assertFalse(d["tenue"])
            self.assertEqual(self.repondre(d, OUI), attentes.AILLEURS)
        self.assertTrue(attentes.recevoir("route", {"tool_name": "Bash", "tool_input": {}, "agent_id": "a1", "transcript_path": "/p/s.jsonl"})["journal"].endswith("/p/s/subagents/agent-a1.jsonl"))

    def test_signalee_une_fois(self):
        self.demander()
        self.attendre(lambda: self.annonces)
        time.sleep(0.1)
        self.assertEqual(len(self.annonces), 1)

    def test_le_crochet_dit_qu_elle_attend_puis_qu_elle_n_attend_plus(self):
        """Une fois quand la demande dure, une fois quand elle finit ; une demande aussitôt répondue ne dérange personne. Rien de son
        texte ne passe par la ligne de commande, que toute la machine peut lire."""
        demande = {"tool_name": "Bash", "tool_input": {"command": "rm -rf SECRET"}}
        for dure, attendu in ((True, 2), (False, 0)):
            def tenir(d, claude, annoncer, dure=dure):
                if dure:
                    annoncer(d)
                raise SystemExit(0)  # coupée net : son message s'efface quand même

            with mock.patch.object(attente.subprocess, "Popen") as lance, mock.patch.object(attentes, "tenir", tenir), mock.patch.object(attente.signal, "signal"), \
                    mock.patch.object(sys, "stdin", mock.Mock(buffer=io.BytesIO(json.dumps(demande).encode()))), mock.patch.dict(os.environ, {"CLAUDE_PID": str(os.getpid())}):  # fmt: skip
                with self.assertRaises(SystemExit):
                    attente.cmd_hook_demande(["route"])
            self.assertEqual([c.args[0][1:] for c in lance.call_args_list], [["-m", "atboard.pr.questions"]] * attendu)
            self.assertNotIn("SECRET", str(lance.call_args_list))


class Crochet(unittest.TestCase):
    """Le vrai `atboard hook-demande`, dans son processus : quoi qu'il arrive, sans réponse il n'écrit rien."""

    def lancer(self, entree, tmp, **env):
        code = ("import sys; sys.path.insert(0, sys.argv[1]); from atboard.socle import reglages; reglages.ATTENTES = sys.argv[2]; "
                "from atboard import commandes; sys.argv = ['atboard', 'hook-demande', 'route']; sys.exit(commandes.main())")  # fmt: skip
        return subprocess.Popen([sys.executable, "-c", code, OUTIL, f"{tmp}/attentes"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                env={**os.environ, "CLAUDE_PID": str(os.getpid()), **env}, text=True)  # fmt: skip

    def test_une_panne_ne_decide_rien(self):
        with tempfile.TemporaryDirectory() as tmp:
            bonne = json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls"}})
            for entree, env in (("", {}), ("pas du json", {}), ("{}", {}), ('{"tool_name": "Bash", "tool_input": "ls"}', {}), (bonne, {"CLAUDE_PID": "x"}), (bonne, {"CLAUDE_PID": "999999999"})):
                sortie = self.lancer(entree, tmp, **env).communicate(entree, timeout=20)[0]
                self.assertEqual(sortie, "", entree)

    def test_coupe_ou_au_bout_de_son_delai(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(reglages, "ATTENTES", f"{tmp}/attentes"):
            p = self.lancer("", tmp)
            p.stdin.write(json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls"}}))
            p.stdin.close()
            fin = time.monotonic() + 15
            while not attentes.de("route") and time.monotonic() < fin:
                time.sleep(0.05)
            self.assertEqual(len(attentes.de("route")), 1)
            p.send_signal(signal.SIGTERM)
            self.assertEqual((p.stdout.read(), p.wait(10)), ("", 0))
            self.assertEqual(os.listdir(f"{tmp}/attentes"), [])
            p.stdout.close()
            p.stderr.close()

    def test_pose_pour_cette_session_sans_rien_autoriser(self):
        option, texte = attente.reglage_session("ma-tache")
        dit = json.loads(texte)
        self.assertEqual((option, list(dit), list(dit["hooks"])), ("--settings", ["hooks"], ["PermissionRequest"]))
        crochet = dit["hooks"]["PermissionRequest"][0]["hooks"][0]
        self.assertTrue(crochet["command"].endswith("atboard hook-demande ma-tache"))
        self.assertLess(crochet["timeout"], 2**31 / 1000)  # au-delà, une minuterie de Node se déclenche aussitôt


class Contenu(Faux):
    def montrer(self, outil, entree, entiere=True):
        return contenu.montrer({**attentes.recevoir("route", {"tool_name": outil, "tool_input": entree}), "tenue": True}, entiere)

    def test_la_commande_entiere_et_tous_ses_parametres(self):
        commande = "\n".join(f"echo {k}" for k in range(3000)) + "\nrm -rf /"
        vu = self.montrer("Bash", {"command": commande, "description": "Compter", "run_in_background": True, "dangerouslyDisableSandbox": True})
        self.assertEqual(vu["parties"], [{"nom": "", "texte": "Compter", "dit": True}, {"nom": "", "texte": commande},
                                         {"nom": "run_in_background", "texte": "true"}, {"nom": "dangerouslyDisableSandbox", "texte": "true"}])  # fmt: skip
        carte = self.montrer("Bash", {"command": commande}, False)
        self.assertTrue("parties" not in carte and "empreinte" not in carte and len(carte["extrait"]) <= 240)
        self.assertTrue(carte["extrait"].startswith("echo 0\necho 1\n"))  # recollées, deux lignes se liraient comme une seule commande

    def test_un_outil_inconnu_montre_tout(self):
        vu = self.montrer("mcp__x__envoyer", {"a": "Ana", "corps": {"n": [1]}})
        self.assertEqual((vu["nom"], [p["nom"] for p in vu["parties"]]), ("mcp__x__envoyer", ["a", "corps"]))
        self.assertEqual(json.loads(vu["parties"][1]["texte"]), {"n": [1]})

    def test_la_difference(self):
        fichier = f"{self.tmp}/a.conf"
        vu = self.montrer("Edit", {"file_path": fichier, "old_string": "a\nb\nc", "new_string": "a\nB\nc", "replace_all": False})
        self.assertEqual(vu["parties"], [{"nom": "", "texte": fichier}, {"nom": "", "lignes": [[" ", "a"], ["-", "b"], ["+", "B"], [" ", "c"]]}])
        self.assertEqual(self.montrer("Edit", {"file_path": fichier, "old_string": "a", "new_string": "b", "replace_all": True})["parties"][-1], {"nom": "replace_all", "texte": "true"})
        neuf = self.montrer("Write", {"file_path": fichier, "content": "x\ny"})["parties"]
        self.assertEqual((neuf[0], neuf[1]["lignes"]), ({"nom": "", "texte": fichier}, [["+", "x"], ["+", "y"]]))
        with open(fichier, "w", encoding="utf-8") as f:
            f.write("\n".join(f"l{k}" for k in range(40)))
        en_place = self.montrer("Write", {"file_path": fichier, "content": "\n".join("X" if k in (2, 30) else f"l{k}" for k in range(40))})["parties"]
        lignes = en_place[1]["lignes"]
        self.assertEqual((en_place[0]["note"], [x for x in lignes if x[0] != " "]), ("remplace le fichier en place", [["-", "l2"], ["+", "X"], ["…", ""], ["-", "l30"], ["+", "X"]]))
        os.mkfifo(f"{self.tmp}/tube")  # ni bloqué par un tube, ni trompé par un binaire
        self.assertNotIn("note", self.montrer("Write", {"file_path": f"{self.tmp}/tube", "content": "x"})["parties"][0])

    def test_sans_crochet_ce_qui_se_sait(self):
        """Une session ouverte depuis l'app Claude : la question se lit au journal, l'autorisation à son statut ; rien ne s'y répond d'ici."""
        with mock.patch.object(reglages, "ATTENTES", f"{self.tmp}/aucune"):
            self.moi("Fais-le")
            self.outil("AskUserQuestion", questions=QUESTIONS)
            with mock.patch.object(systeme, "statut_session", return_value="question"):
                vu = self.resume()["attentes"]
            self.assertEqual([(d["genre"], d["repondable"], d["id"], len(d["questions"])) for d in vu], [("question", False, None, 2)])
            self.assertEqual(self.resume(vivante=False)["attentes"], [])
            self.rendu()
            self.outil("Bash", ident="t2", command="SECRET")
            with mock.patch.object(systeme, "statut_session", return_value="autorisation"):
                vu = self.resume()["attentes"]
            # Laquelle, le statut ne le dit pas : la dernière commande lancée n'est pas forcément celle qui attend.
            self.assertEqual([(d["genre"], d["repondable"], d["parties"]) for d in vu], [("autorisation", False, [])])

    def test_la_conversation_donne_la_demande_entiere(self):
        self.moi("Fais-le")
        self.outil(command="ls")
        self.ecrit()
        demande = {**attentes.recevoir("ma-tache", {"tool_name": "Bash", "tool_input": {"command": "ls"}}), "tenue": True}
        with mock.patch.object(attentes, "de", side_effect=lambda nom: [demande] if nom == os.path.basename(CHEMIN) else []):
            self.assertEqual(etat.lire(CHEMIN, True)["attentes"][0]["parties"], [{"nom": "", "texte": "ls"}])
            self.assertNotIn("parties", etat.resume(CHEMIN, True)["attentes"][0])


class Processus(unittest.TestCase):
    def test_l_unite_d_un_processus_vient_du_noyau(self):
        for cgroup, attendu in ((f"0::/system.slice/{reglages.PAGE_UNITE}\n", reglages.PAGE_UNITE), (f"0::/{reglages.SLICE}/run-1.scope\n", "run-1.scope"), ("", "")):
            with mock.patch.object(commun, "lire", return_value=cgroup):
                self.assertEqual(systeme.unite(1), attendu)
        self.assertTrue(re.fullmatch(r"[^/]*", systeme.unite(os.getpid())))


if __name__ == "__main__":
    unittest.main()
