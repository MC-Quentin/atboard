"""Les agents autres que Claude : la ligne de commande de chaque programme, ce qu'on tire de ce qu'il écrit, et leur session, de sa
boîte à son journal, avec de faux programmes. Codex a été essayé pour de vrai ; Vibe et Antigravity suivent leur documentation."""

import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from atboard import conversations
from atboard.jetons import journaux
from atboard.moteurs import antigravity, boite, codex, ecriture, faits, tour, vibe
from atboard.relecture import consignes, relecteurs
from atboard.socle import comptes, connecteurs, reglages, systeme
from tests import OUTIL

# Relevé sur Codex 0.177.4 (textes remplacés).
CODEX = [
    {"type": "thread.started", "thread_id": "fil-1"},
    {"type": "item.completed", "item": {"id": "item_0", "type": "error", "message": "`[features].x` is deprecated."}},
    {"type": "turn.started"},
    {"type": "item.completed", "item": {"id": "item_1", "type": "agent_message", "text": "Je regarde.", "phase": "commentary"}},
    {"type": "item.started", "item": {"id": "item_2", "type": "command_execution", "command": "/bin/bash -lc 'git status'", "aggregated_output": "", "exit_code": None, "status": "in_progress"}},
    {"type": "item.completed", "item": {"id": "item_2", "type": "command_execution", "command": "/bin/bash -lc 'git status'", "aggregated_output": "propre", "exit_code": 0, "status": "completed"}},
    {"type": "item.completed", "item": {"id": "item_3", "type": "agent_message", "text": "Rien à faire.", "phase": "final_answer"}},
    {"type": "turn.completed", "usage": {"input_tokens": 39960, "cached_input_tokens": 30000, "output_tokens": 200}},
]
# D'après antigravity.google/docs/cli/headless.
AGY = [
    {"event": "init", "conversation_id": "fil-2", "init": {"cwd": "/x", "model": "gemini-pro", "permission_mode": "auto"}},
    {"event": "step_update", "step_update": {"step_index": 0, "step_type": "user_input", "state": "DONE"}},
    {"event": "step_update", "step_update": {"step_index": 1, "step_type": "tool", "state": "ACTIVE", "tool_name": "run_command", "tool_info": {"parameters": {"CommandLine": "ls"}}}},
    {"event": "step_update", "step_update": {"step_index": 1, "step_type": "tool", "state": "DONE", "tool_name": "run_command", "tool_info": {"parameters": {"CommandLine": "ls"}, "error": "refusé"}}},
    {"event": "step_update", "step_update": {"step_index": 2, "step_type": "agent_response", "state": "ACTIVE", "text_delta": "Deux "}},
    {"event": "step_update", "step_update": {"step_index": 2, "step_type": "agent_response", "state": "DONE", "text_delta": "morceaux."}},
    {"event": "result", "result": {"conversation_id": "fil-2", "status": "SUCCESS", "response": "Deux morceaux.", "usage": {"input_tokens": 100, "cache_read_tokens": 60, "output_tokens": 5, "thinking_tokens": 7}}},
]
VIBE = [
    {"role": "user", "content": "fais"},
    {"role": "assistant", "content": "Je lis.", "tool_calls": [{"id": "a1", "function": {"name": "bash", "arguments": "{\"command\": \"ls\"}"}}]},
    {"role": "tool", "tool_call_id": "a1", "name": "bash", "content": "fichier"},
    {"role": "assistant", "content": [{"type": "text", "text": "Fait."}]},
]


def lire(lecture, lignes, code=0, plainte=""):
    return [f for x in lignes for f in lecture.lire(json.dumps(x).encode())] + list(lecture.finir(code, plainte))


def demande(**autre):
    return tour.Demande(**{"dossier": "/wt/t", "texte": "- fais", **autre})


class Commandes(unittest.TestCase):
    def test_codex(self):
        self.assertEqual(codex.commande("/x/codex", demande()), ["/x/codex", "exec", "--json", "--approve-for-me", "-C", "/wt/t", "--", "- fais"])
        self.assertEqual(codex.commande("codex", demande(modele="gpt-6-sol", effort="low", fil="fil-1", autonomie="totale")),
                         ["codex", "exec", "--json", "--dangerously-bypass-approvals-and-sandbox", "-C", "/wt/t", "-m", "gpt-6-sol", "-c", "model_reasoning_effort=low", "resume", "fil-1", "--", "- fais"])  # fmt: skip

    def test_antigravity_a_d_avance_ce_qu_une_tache_fait_toujours(self):
        cmd = antigravity.commande("agy", demande(modele="gemini-pro", effort="high", fil="fil-2"))
        self.assertEqual(cmd[:6], ["agy", "-p", "- fais", "--output-format", "stream-json", "--mode"])
        permis = json.loads(cmd[cmd.index("--settings") + 1])["permissions"]
        self.assertEqual((permis["allow"][:3], [*permis]), (["command(git)", "command(gh)", "command(atboard)"], ["allow"]))
        self.assertEqual(cmd[-6:], ["--model", "gemini-pro", "--effort", "high", "--conversation", "fil-2"])
        libre = antigravity.commande("agy", demande(autonomie="totale"))
        self.assertIn("--dangerously-skip-permissions", libre)
        self.assertNotIn("--mode", libre)

    def test_vibe(self):
        cmd = vibe.commande("vibe", demande(sortie="/tmp/x", effort="max", fil="fil-3"))
        self.assertEqual(cmd, ["vibe", "-p", "- fais", "--output", "streaming", "--output-dir", "/tmp/x", "--trust", "--workdir", "/wt/t", "--approval-policy", "smart-approve", "--thinking", "max", "--resume", "fil-3"])


class Traductions(unittest.TestCase):
    def test_codex(self):
        self.assertEqual(lire(codex.Lecture(), CODEX), [faits.Fil("fil-1"), faits.Texte("Je regarde."), faits.Outil("item_2", "Bash", {"command": "git status"}),
                                                       faits.Rendu("item_2", "propre", False), faits.Texte("Rien à faire.")])  # fmt: skip
        rate = [{"type": "error", "message": "Reconnecting… 1/5"}, {"type": "turn.failed", "error": {"message": "You've hit your usage limit."}}]
        self.assertEqual(lire(codex.Lecture(), rate, 1), [faits.Erreur("You've hit your usage limit.")])
        self.assertEqual(lire(codex.Lecture(), rate[:1], 1), [faits.Erreur("Reconnecting… 1/5")])  # mort sans le dire autrement
        self.assertEqual(lire(codex.Lecture(), [{"type": "item.completed", "item": {"id": "i", "type": "file_change", "changes": [{"path": "/wt/t/a.py", "kind": "update"}], "status": "completed"}}]),
                         [faits.Outil("i", "Edit", {"file_path": "/wt/t/a.py"}), faits.Rendu("i", "", False)])  # fmt: skip

    def test_antigravity(self):
        self.assertEqual(lire(antigravity.Lecture(), AGY), [faits.Fil("fil-2"), faits.Modele("gemini-pro"), faits.Outil("etape-1", "Bash", {"command": "ls"}), faits.Rendu("etape-1", "refusé", True),
                                                           faits.Texte("Deux morceaux."), faits.Usage(40, 60, 12)])  # fmt: skip
        self.assertEqual(lire(antigravity.Lecture(), [{"event": "result", "result": {"status": "ERROR", "error": "quota"}}]), [faits.Erreur("quota")])
        self.assertEqual(lire(antigravity.Lecture(), AGY[4:5], 1, "x\ntool run_command was denied: rm"), [faits.Texte("Deux "), faits.Erreur("Refusé, faute d'autorisation : tool run_command was denied: rm")])

    def test_vibe_et_son_bilan(self):
        with tempfile.TemporaryDirectory() as t:
            with open(f"{t}/export.json", "w", encoding="utf-8") as f:
                json.dump({"session_id": "fil-3", "usage": {"prompt_tokens": 50, "completion_tokens": 4}, "cost_usd": 0.1}, f)
            self.assertEqual(lire(vibe.Lecture(t), VIBE), [faits.Texte("Je lis."), faits.Outil("a1", "Bash", {"command": "ls"}), faits.Rendu("a1", "fichier", False), faits.Texte("Fait."),
                                                          faits.Fil("fil-3"), faits.Usage(50, 0, 4)])  # fmt: skip
            self.assertEqual(lire(vibe.Lecture("/nulle/part"), [], 3), [faits.Erreur("Vibe s'est arrêté avant d'avoir fini")])

    def test_une_ligne_inattendue_se_passe(self):
        for lecture in (codex.Lecture(), antigravity.Lecture(), vibe.Lecture()):
            for ligne in (b"", b"pas du json", b"[1]", b"null", b'{"type":7,"event":[],"role":null}', b'{"type":"item.completed","item":"x"}', b'{"event":"result","result":3}'):
                self.assertEqual(list(lecture.lire(ligne)), [], ligne)


# Un faux Codex : il dit ce qu'on lui a demandé, et « attends » le fait durer jusqu'à ce qu'on l'arrête.
FAUX = """#!{python}
import json, os, signal, subprocess, sys, time
dire = lambda **x: print(json.dumps(x), flush=True)
texte = sys.argv[-1]
fil = sys.argv[sys.argv.index("resume") + 1] if "resume" in sys.argv else "fil-neuf"
dire(type="thread.started", thread_id=fil)
if "panne" in texte:
    print("ERROR plus de jus", file=sys.stderr); sys.exit(7)
if "attends" in texte:
    signal.signal(signal.SIGINT, lambda *_: sys.exit(130))
    subprocess.Popen(["sleep", "61.5"], start_new_session=True)  # comme Codex : chaque commande a son groupe
    dire(type="item.started", item=dict(id="i", type="command_execution", command="sleep 60"))
    time.sleep(60)
dire(type="item.completed", item=dict(id="m", type="agent_message", text="%s|%s|%s" % (fil, os.environ.get("CODEX_HOME"), texte)))
"""


class LaSession(unittest.TestCase):
    """La vraie commande `session-agent`, dans un processus à elle ; seul le programme de l'agent est faux."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        t = self.tmp.name
        self.chemin = f"{t}/projet-worktrees/essai"
        for d in (self.chemin, f"{t}/run", f"{t}/etat"):
            os.makedirs(d)
        with open(f"{t}/codex", "w", encoding="utf-8") as f:
            f.write(FAUX.replace("{python}", sys.executable))
        os.chmod(f"{t}/codex", 0o755)
        self.config = f"{t}/r.toml"
        with open(self.config, "w", encoding="utf-8") as f:
            f.write(f'[projet]\ndepot = "{t}/projet"\n[machine]\ndomicile = "{t}"\n[outils]\ncodex = "{t}/codex"\n[codex]\nactif = false\n[chemins]\netat = "{t}/etat"\nsessions = "{t}/run"\n'
                    f'[comptes.principal]\n[comptes.gpt]\nconnecteur = "chatgpt"\ndossier = "{t}/codex-gpt"\nsigle = "G1"\n')  # fmt: skip
        c = connecteurs.lire({"principal": {}, "gpt": {"connecteur": "chatgpt", "dossier": f"{t}/codex-gpt"}}, None, {}, t)
        for nom, valeur in (("SOCK", f"{t}/run/tmux.sock"), ("AGENTS", f"{t}/etat/agents"), ("PROFILS", {"principal": f"{t}/.claude"}), ("AUTRES", {"gpt": "chatgpt"}), ("COMPTES", c), ("MODELES", {"principal": ("opus",), "gpt": ()})):
            p = mock.patch.object(reglages, nom, valeur)
            p.start()
            self.addCleanup(p.stop)

    def ouvrir(self, *options, message=""):
        tour.preparer("essai", message)
        env = {**os.environ, "ATBOARD_CONFIG": self.config, "ATBOARD_COMPTES": "", "OPENAI_API_KEY": "pas-la-sienne"}
        p = subprocess.Popen([sys.executable, f"{OUTIL}/bin/atboard", "session-agent", "essai", "gpt", *options], cwd=self.chemin, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        self.addCleanup(p.stderr.close)
        self.addCleanup(lambda: (p.poll() is None and p.kill(), p.wait()))
        self.jusqu_a(lambda: boite.tenue("essai") == "gpt")
        return p

    def jusqu_a(self, vrai, delai=15):
        fin = time.monotonic() + delai
        while not vrai():
            self.assertLess(time.monotonic(), fin, "toujours pas")
            time.sleep(0.05)

    def dits(self):
        vu = conversations.lire(self.chemin, True) or {"messages": []}
        return [(m["qui"], m["texte"]) for m in vu["messages"]]

    def test_un_message_une_reponse_puis_la_suite_de_la_meme_conversation(self):
        p = self.ouvrir(message="bonjour")
        self.jusqu_a(lambda: len(self.dits()) == 2 and systeme.statut_session(self.chemin) == "repos")
        self.assertEqual(self.dits(), [("moi", "bonjour"), ("agent", f"fil-neuf|{self.tmp.name}/codex-gpt|bonjour")])
        self.assertIsNone(boite.ecrire("essai", "et encore"))
        self.jusqu_a(lambda: len(self.dits()) == 4 and systeme.statut_session(self.chemin) == "repos")
        vu = conversations.resume(self.chemin, True)
        self.assertEqual((vu["compte"], vu["etat"], vu["chaud_jusqua"], vu["fenetre"], vu["contexte"]), ("gpt", "attend", None, None, None))
        self.assertEqual([x for x in systeme.processes()[0] if x[0] == self.chemin], [(self.chemin, "gpt", mock.ANY)])  # la page la voit vivre
        p.send_signal(signal.SIGHUP)  # ce que fait tmux en fermant la session
        self.assertEqual(p.wait(10), 128 + signal.SIGHUP)
        self.assertEqual((boite.tenue("essai"), systeme.session_ouverte(self.chemin)), (None, {}))
        self.assertEqual(ecriture.derniere("gpt", self.chemin)[1]["fil"], "fil-neuf")
        self.ouvrir(message="reprise")  # rouverte : le même journal
        self.jusqu_a(lambda: len(self.dits()) == 6)
        self.assertEqual(len([f for f in os.listdir(ecriture.dossier("gpt", self.chemin)) if f.endswith(".jsonl")]), 1)

    def test_un_message_envoye_pendant_un_tour_attend_et_l_arret_le_fait_partir(self):
        self.ouvrir(message="attends")
        self.jusqu_a(lambda: systeme.statut_session(self.chemin) == "travaille" and (conversations.lire(self.chemin, True) or {}).get("actions_en_cours"))
        self.assertIsNone(boite.ecrire("essai", "le suivant"))
        self.jusqu_a(lambda: ("moi", "le suivant") in self.dits())  # en file : la page le montre déjà
        with mock.patch.object(conversations.session, "joignable", lambda nom: True):
            fait = conversations.interrompre("essai", self.chemin)
        self.jusqu_a(lambda: self.dits()[-1][0] == "agent")
        self.assertEqual(self.dits(), [("moi", "attends"), ("note", "Interrompu"), ("moi", "le suivant"), ("agent", f"fil-neuf|{self.tmp.name}/codex-gpt|le suivant")])
        self.assertEqual(fait, ("agent", None))
        self.jusqu_a(lambda: subprocess.run(["pgrep", "-fx", "sleep 61.5"], capture_output=True).returncode == 1)  # rien ne lui survit

    def test_une_panne_se_dit_dans_la_conversation(self):
        self.ouvrir(message="panne")
        self.jusqu_a(lambda: len(self.dits()) == 2)
        self.assertEqual(self.dits()[1], ("note", "Codex s'est arrêté (code 7) : ERROR plus de jus"))
        self.jusqu_a(lambda: systeme.statut_session(self.chemin) == "repos")

    def test_fermee_en_plein_travail_rien_ne_reste_derriere(self):
        p = self.ouvrir(message="attends")
        self.jusqu_a(lambda: (conversations.lire(self.chemin, True) or {}).get("actions_en_cours"))
        enfants = subprocess.run(["pgrep", "-P", str(p.pid)], capture_output=True, text=True).stdout.split()
        self.assertEqual(len(enfants), 1)
        p.terminate()
        p.wait(10)
        self.jusqu_a(lambda: not os.path.exists(f"/proc/{enfants[0]}") and subprocess.run(["pgrep", "-fx", "sleep 61.5"], capture_output=True).returncode == 1)


class Boite(unittest.TestCase):
    def test_un_mot_que_personne_ne_prend_n_attend_pas_pour_plus_tard(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(reglages, "SOCK", f"{t}/s"), mock.patch.object(boite, "PRISE", 0.1):
            self.assertEqual(boite.ecrire("x", "perdu"), boite.PERDUE)
            self.assertEqual(boite.relever("x"), [])
            fil = threading.Thread(target=lambda: (time.sleep(0.03), pris.extend(boite.relever("x"))))
            pris = []
            fil.start()
            with mock.patch.object(boite, "PRISE", 5):
                self.assertIsNone(boite.regler("x", "gpt-6-sol"))
            fil.join()
            self.assertEqual(pris, [{"genre": "reglage", "modele": "gpt-6-sol", "effort": ""}])


class Jetons(unittest.TestCase):
    def test_l_usage_d_un_tour_se_compte_comme_un_appel(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(reglages, "AGENTS", t), mock.patch.object(reglages, "AUTRES", {"gem": "gemini"}):
            c = ecriture.Conversation("gem", "/wt/t")
            for f in (faits.Modele("gemini-pro"), faits.Texte("ok"), faits.Usage(40, 60, 12)):
                c.ranger(f)
            with open(f"{ecriture.dossier('gem', '/wt/t')}/{c.session}.jsonl", "rb") as f:
                appels = [a for ligne in f if (a := journaux.appel_claude(ligne))]
            self.assertEqual([(a.tarif, a.nombres) for a in appels], [("gemini-pro", [40, 0, 0, 60, 12])])
            self.assertEqual(comptes.journaux()["gem"], f"{t}/gem")


# Un faux relecteur : il note comment on l'a lancé, puis rend ce que le test a préparé.
FAUX_RELECTEUR = """#!{python}
import json, os, sys
ici = os.path.dirname(os.path.abspath(__file__))
diff = "atboard-relecture.diff"
json.dump(dict(args=sys.argv[1:], cwd=os.getcwd(), home=os.environ.get("HOME"), vibe=os.environ.get("VIBE_HOME"), cle=os.environ.get("MISTRAL_API_KEY"),
               diff=open(diff).read() if os.path.exists(diff) else None), open(ici + "/vu.json", "w"))
if "--output-dir" in sys.argv:
    json.dump(dict(usage=dict(prompt_tokens=90, cached_tokens=30, completion_tokens=8)), open(sys.argv[sys.argv.index("--output-dir") + 1] + "/export.json", "w"))
rendu = json.load(open(ici + "/rendu.json"))
print(rendu["sortie"])
print(rendu["erreur"], file=sys.stderr)
sys.exit(rendu["code"])
"""
RELECTURE = {"resume": "Rien de grave.", "remarques": [{"id": "R1", "titre": "Cas vide", "gravite": "mineur", "ou": "a.py:3", "texte": "t", "statut": "nouveau"}]}


class Relire(unittest.TestCase):
    """Une relecture par Gemini ou Mistral, par `relecteurs.lancer` : de faux programmes, un vrai dépôt git."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t = t = os.path.realpath(tmp.name)
        self.depot = f"{t}/depot"
        self.git("init", "-q", "-b", "main", self.depot, cwd=t)
        self.git("commit", "-q", "--allow-empty", "-m", "base")
        self.base = self.git("rev-parse", "HEAD")
        with open(f"{self.depot}/a.py", "w", encoding="utf-8") as f:
            f.write("la ligne ajoutée\n")
        self.git("add", "a.py")
        self.git("commit", "-q", "-m", "la PR")
        for nom in ("agy", "vibe"):
            with open(f"{t}/{nom}", "w", encoding="utf-8") as f:
                f.write(FAUX_RELECTEUR.replace("{python}", sys.executable))
            os.chmod(f"{t}/{nom}", 0o755)
        dits = {"principal": {}, "gem": {"connecteur": "gemini", "dossier": f"{t}/chez-gem"}, "mis": {"connecteur": "mistral", "dossier": f"{t}/chez-mis"}}
        for nom, valeur in (("COMPTES", connecteurs.lire(dits, None, {}, t)), ("AUTRES", {"gem": "gemini", "mis": "mistral"}), ("DOMICILE", t),
                            ("PROGRAMMES", {"gemini": f"{t}/agy", "mistral": f"{t}/vibe", "chatgpt": ""}), ("RELECTEURS", {"gem": "Gemini (Gem)", "mis": "Mistral (Mis)"})):  # fmt: skip
            p = mock.patch.object(reglages, nom, valeur)
            p.start()
            self.addCleanup(p.stop)

    def git(self, *args, cwd=None):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", *args],
                              cwd=cwd or self.depot, check=True, capture_output=True, text=True).stdout.strip()  # fmt: skip

    def relire(self, compte, sortie, erreur="", code=0):
        with open(f"{self.t}/rendu.json", "w", encoding="utf-8") as f:
            json.dump({"sortie": sortie, "erreur": erreur, "code": code}, f)
        with mock.patch.dict(os.environ, MISTRAL_API_KEY="une-cle"):
            rendu = relecteurs.lancer(compte, self.depot, "Relis.", self.base)
        with open(f"{self.t}/vu.json", encoding="utf-8") as f:
            return rendu, json.load(f)

    def test_gemini(self):
        dit = {"structured_output": RELECTURE, "usage": {"input_tokens": 100, "cache_read_tokens": 60, "output_tokens": 5, "thinking_tokens": 2}}
        (rel, jetons), vu = self.relire("gem", json.dumps(dit))
        self.assertEqual((rel, jetons), (RELECTURE, [{"input_tokens": 40, "cached_input_tokens": 60, "output_tokens": 7}]))
        self.assertEqual((vu["cwd"], vu["home"], vu["cle"]), (self.depot, f"{self.t}/chez-gem", None))  # son compte, et aucune clé de l'environnement
        permis = json.loads(vu["args"][vu["args"].index("--settings") + 1])["permissions"]
        self.assertEqual((permis["deny"], [p for p in permis["allow"] if "write" in p or "push" in p]), (["write_file(*)"], []))
        self.assertEqual(json.loads(vu["args"][vu["args"].index("--json-schema") + 1]), consignes.SCHEMA)
        self.assertFalse({"--dangerously-skip-permissions", "--mode"} & set(vu["args"]))

    def test_mistral_lit_le_diff_dans_un_fichier(self):
        dit = {"role": "assistant", "content": f"Voici :\n```json\n{json.dumps(RELECTURE)}\n```"}
        (rel, jetons), vu = self.relire("mis", json.dumps(dit))
        self.assertEqual((rel, jetons), (RELECTURE, [{"input_tokens": 60, "cached_input_tokens": 30, "output_tokens": 8}]))
        self.assertIn("+la ligne ajoutée", vu["diff"])
        self.assertEqual((vu["vibe"], vu["home"], vu["cle"]), (f"{self.t}/chez-mis", self.t, None))
        self.assertEqual([b for a, b in zip(vu["args"], vu["args"][1:]) if a == "--enabled-tools"], ["read_file", "grep"])  # ni terminal, ni écriture
        self.assertNotIn("auto-approve", vu["args"])

    def test_une_reponse_qui_n_a_pas_la_forme_ne_passe_pas_pour_une_relecture(self):
        with self.assertRaisesRegex(RuntimeError, r"Gemini \(Gem\) : sa réponse n'a pas la forme"):
            self.relire("gem", json.dumps({"response": "Tout va bien."}))
        faux = {"resume": "r", "remarques": [{**RELECTURE["remarques"][0], "gravite": "énorme"}]}
        with self.assertRaisesRegex(RuntimeError, r"Mistral \(Mis\) : "):
            self.relire("mis", json.dumps({"role": "assistant", "content": json.dumps(faux)}))

    def test_un_quota_epuise_et_un_programme_absent(self):
        for compte in ("gem", "mis"):
            with self.assertRaises(relecteurs.QuotaEpuise):
                self.relire(compte, "", "Error: rate limit exceeded", 1)
        with mock.patch.object(reglages, "PROGRAMMES", {"gemini": "/nulle/part", "mistral": "", "chatgpt": ""}):
            self.assertNotIn("gem", relecteurs.disponibles())
            with self.assertRaisesRegex(RuntimeError, "Antigravity n'est pas installé"):
                relecteurs.lancer("gem", self.depot, "Relis.", self.base)


if __name__ == "__main__":
    unittest.main()
