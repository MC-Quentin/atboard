"""Une installation n'a que l'agent qu'elle veut : Claude, ChatGPT, Mistral, Gemini, ou un autre que ses réglages déclarent.

Pour chacun, un vrai fichier de réglages, un vrai dépôt et un faux programme qui parle comme le sien. Un processus neuf, celui que serait
l'outil sur cette machine, y fait ce que l'outil demande à un agent : deux messages d'une même tâche, une relecture, le point quotidien."""

import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest import mock

from atboard.machine import processus
from atboard.moteurs import declare, faits
from atboard.outil import projets
from atboard.socle import connecteurs, reglages
from atboard.taches import lancement
from tests import OUTIL
from tests.faux_machine import proc, table

RELECTURE = {"resume": "Rien de grave.", "remarques": [{"id": "R1", "titre": "Cas vide", "gravite": "mineur", "ou": "a.py:1", "texte": "t", "statut": "nouveau"}]}

# Un programme par nom. Il redit le message, et la conversation qu'il reprend : c'est ainsi qu'on voit si elle a suivi.
FAUX = """#!{python}
import json, os, sys
nom, args = os.path.basename(sys.argv[0]), sys.argv[1:]
apres = lambda option: args[args.index(option) + 1] if option in args else ""
dire = lambda **x: print(json.dumps(x), flush=True)
message = sys.stdin.read() if nom == "claude" else apres("-p") or args[-1]
dit = json.dumps({relecture}) if "Relis." in message else "%s, %s" % (message[-7:], apres("--resume") or apres("--conversation") or apres("--session") or apres("resume") or "neuf")
if nom == "claude":
    dire(result=dit, structured_output=json.loads(dit) if "Relis." in message else None, usage={{}})
elif nom == "codex":
    if "-o" in args:
        open(apres("-o"), "w").write(dit)
    dire(type="thread.started", thread_id="fil-1")
    dire(type="item.completed", item=dict(id="m", type="agent_message", text=dit))
    dire(type="turn.completed", usage=dict(input_tokens=5, output_tokens=2))
elif nom == "vibe":
    dire(session_id="fil-1", role="assistant", content=dit)
elif nom == "agy" and apres("--output-format") == "json":
    dire(response=dit, structured_output=json.loads(dit) if "Relis." in message else None)
elif nom == "agy":
    dire(event="init", conversation_id="fil-1", init={{}})
    dire(event="result", result=dict(status="SUCCESS", response=dit))
else:
    print("\\x1b[1m" + dit + "\\x1b[0m")
    print("session: fil-1", file=sys.stderr)
"""

PILOTE = """
import json, os, sys
from atboard import conversations
from atboard.discord import brief
from atboard.moteurs import tour
from atboard.relecture import relecteurs
from atboard.socle import comptes, declaration, reglages
from installation import crochets, machine, prerequis, rendre
base, tache = sys.argv[1:]
m, compte, page = machine.Machine(), reglages.COMPTE_DEFAUT, declaration.pour_la_page()
vu = dict(comptes={c: comptes.connecteur(c) for c in comptes.tous()}, defaut=compte, claude=[reglages.COMPTE_CLAUDE, reglages.PROFILS], refuses=reglages.CONNECTEURS_REFUSES,
          constats=list(prerequis._agents(m)), poses=[os.path.relpath(f[0], reglages.MAIN) for f in crochets.prevoir(m)[0]], chemin=rendre.chemin_des_unites().split(":"),
          page=[page["compte_defaut"], page["relecteurs"], {c: x["pret"] for c, x in page["comptes"].items()}])
if base:
    vu["relecture"] = [relecteurs.defaut(), relecteurs.lancer(compte, reglages.MAIN, "Relis.", base)[0]]
    vu["brief"] = brief.rediger({"jour": 1})
    if not comptes.est_claude(compte):
        for texte in ("premier", "suivant"):
            s = tour.Session("essai", compte, tache)
            s.tour({"texte": texte})
            s.conversation.fermer()
        vu["dits"] = [[x["qui"], x["texte"]] for x in conversations.lire(tache, True)["messages"]]
print(json.dumps(vu))
"""

DECLARE = """[connecteurs.interne]
nom = "Interne"
agent = "Mon agent"
programme = "{t}/bin/mon-agent"
commencer = ["run", "--model", "{modele}", "{message}"]
reprendre = ["run", "--session", "{fil}", "{message}"]
relire = ["run", "--read-only", "{message}"]
fil = 'session: (\\S+)'
"""


class SeulAgent(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t = t = os.path.realpath(tmp.name)
        for nom in ("claude", "codex", "vibe", "agy", "mon-agent"):
            os.makedirs(f"{t}/bin", exist_ok=True)
            with open(f"{t}/bin/{nom}", "w", encoding="utf-8") as f:
                f.write(FAUX.format(python=sys.executable, relecture=repr(RELECTURE)))
            os.chmod(f"{t}/bin/{nom}", 0o755)
        self.git("init", "-q", "-b", "main", f"{t}/depot", cwd=t)
        self.git("commit", "-q", "--allow-empty", "-m", "base")
        self.base = self.git("rev-parse", "HEAD")
        self.git("commit", "-q", "--allow-empty", "-m", "la suite")
        self.tache = f"{t}/depot-worktrees/essai"
        os.makedirs(self.tache)

    def git(self, *args, cwd=None):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", *args], cwd=cwd or f"{self.t}/depot", check=True, capture_output=True, text=True).stdout.strip()

    def installation(self, reglages, *la, base=None):
        """Ce que voit et fait l'outil sur une machine qui n'a que les programmes `la`, avec ces réglages."""
        t, outils = self.t, "".join(f'{nom} = "{self.t}/bin/{nom}"\n' if nom in la else f'{nom} = "/nulle/part/{nom}"\n' for nom in ("claude", "codex", "vibe", "agy"))
        with open(f"{t}/projet.toml", "w", encoding="utf-8") as f:
            f.write(f'[projet]\ndepot = "{t}/depot"\n[machine]\ndomicile = "{t}"\n[outils]\n{outils}[chemins]\n' + "".join(f'{nom} = "{t}/{nom}"\n' for nom in ("etat", "etat_discord", "sessions")) + reglages)
        env = {**os.environ, "ATBOARD_CONFIG": f"{t}/projet.toml", "ATBOARD_COMPTES": "", "HOME": t}
        fait = subprocess.run([sys.executable, "-B", "-c", PILOTE, self.base if base is None else base, self.tache], cwd=OUTIL, env=env, capture_output=True, text=True, timeout=120)
        self.assertEqual(fait.returncode, 0, fait.stderr)
        return json.loads(fait.stdout)

    def verifier(self, connecteur, programme, reglages="", relecteurs=1):
        """Une installation qui n'a que ce connecteur : tout y marche, et rien n'y vient d'un autre."""
        vu = self.installation(f'{reglages}[comptes.principal]\nconnecteur = "{connecteur}"\n', programme)
        self.assertEqual((vu["comptes"], vu["defaut"], vu["page"], vu["refuses"]), ({"principal": connecteur}, "principal", ["principal", ["principal"], {"principal": True}], {}))
        self.assertEqual([niveau for niveau, _ in vu["constats"] if niveau == "✗"], [])
        self.assertEqual((len(vu["constats"]), f"{self.t}/bin" in vu["chemin"]), (1, True))  # un seul programme demandé, et les services savent où il est
        self.assertEqual((vu["relecture"], vu["brief"].endswith(", neuf")), (["principal", RELECTURE], True))
        claude = connecteur == "claude"
        self.assertEqual(vu["claude"], ["principal", {"principal": f"{self.t}/.claude"}] if claude else ["", {}])
        self.assertEqual(vu["poses"], [*([".claude/settings.json"] if claude else []), ".git/hooks/pre-push"])  # rien de Claude Code là où il ne sert pas
        if not claude:  # la conversation de Claude est la sienne, dans tmux ; les autres, l'outil les tient tour par tour
            self.assertEqual(vu["dits"], [["moi", "premier"], ["agent", "premier, neuf"], ["moi", "suivant"], ["agent", "suivant, fil-1"]])

    def test_claude_seul(self):
        self.verifier("claude", "claude")

    def test_chatgpt_seul(self):
        self.verifier("chatgpt", "codex")

    def test_mistral_seul(self):
        self.verifier("mistral", "vibe")

    def test_gemini_seul(self):
        self.verifier("gemini", "agy")

    def test_un_agent_que_l_outil_ne_connait_pas(self):
        self.verifier("interne", "mon-agent", DECLARE.replace("{t}", self.t))

    def test_aucune_table_le_compte_va_au_programme_qui_est_la(self):
        for programme, connecteur in (("vibe", "mistral"), ("agy", "gemini"), ("codex", "chatgpt"), ("claude", "claude")):
            vu = self.installation("[codex]\nactif = false\n", programme, base="")
            self.assertEqual((vu["comptes"], [niveau for niveau, _ in vu["constats"]].count("✗")), ({"principal": connecteur}, 0), programme)

    def test_aucun_programme_arrete_l_installation_et_dit_lesquels(self):
        vu = self.installation('[comptes.principal]\nconnecteur = "gemini"\n', base="")
        self.assertEqual([niveau for niveau, _ in vu["constats"]], ["⚠", "✗"])
        for agent in ("Claude Code", "Codex", "Vibe", "Antigravity", "[connecteurs.<nom>]"):
            self.assertIn(agent, vu["constats"][1][1])

    def test_un_programme_absent_n_arrete_pas_les_autres(self):
        vu = self.installation('[comptes.un]\nconnecteur = "gemini"\n[comptes.deux]\nconnecteur = "mistral"\n', "vibe", base="")
        self.assertEqual(([niveau for niveau, _ in vu["constats"]], vu["page"]), (["⚠", "✓"], ["un", ["deux"], {"un": False, "deux": True}]))


class CompteClaudeVenuApres(unittest.TestCase):
    """L'installation ne pose le crochet de Claude Code que si un compte Claude peut servir : un compte ajouté depuis ne l'a pas."""

    def test_sa_tache_ne_part_pas_sans_le_crochet(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(reglages, "MAIN", tmp), mock.patch.object(reglages, "INSTALLE", True), mock.patch.object(lancement, "exiger_programme"), \
                mock.patch.object(lancement, "launch_hidden") as lance:  # fmt: skip
            with self.assertRaisesRegex(lancement.Echec, "relance l'installation"):
                lancement.lancer_tache("essai", "principal", "Bonjour", None, None)
            lance.assert_not_called()
            os.makedirs(f"{tmp}/.claude")
            for fichier in ("settings.json", "settings.local.json"):  # le second, quand le projet versionne le premier
                with open(f"{tmp}/.claude/{fichier}", "w", encoding="utf-8") as f:
                    f.write('{"hooks": {"WorktreeCreate": [{"hooks": [{"command": "/usr/local/bin/atboard hook-create"}]}]}}')
                lancement.exiger_crochet()
                os.unlink(f"{tmp}/.claude/{fichier}")
            with self.assertRaises(lancement.Echec):
                lancement.exiger_crochet()
            with mock.patch.object(reglages, "INSTALLE", False):  # un clone d'essai : rien n'y a été posé, et rien ne s'y suit
                lancement.exiger_crochet()


class VuDeLaMachine(unittest.TestCase):
    def test_le_programme_que_cache_un_script_est_celui_d_un_agent(self):
        """Un connecteur déclaré peut nommer un script, qui lance le vrai programme sous un autre nom."""
        procs, _ = table(proc(1, 0, "bash"), proc(2, 1, "python3", "/usr/local/bin/atboard", "session-agent", "essai", "maison"), proc(3, 2, "un-programme"), proc(4, 1, "un-programme"), proc(5, 1, "agy"))
        self.assertEqual([processus.est_agent(procs[pid], nom, procs) for pid, nom in ((3, "un-programme"), (4, "un-programme"), (5, "agy"), (5, "codex-linux-x64"), (5, None))], [True, False, True, True, False])


class Declare(unittest.TestCase):
    """`[connecteurs.<nom>]` : ce qui s'y écrit, et ce que l'outil en fait."""

    def test_un_projet_de_plus_l_a_aussi(self):
        """Sans la table, les comptes qui le prennent n'existeraient pas là-bas."""
        ici = {"connecteurs": {"interne": {"programme": "mon-agent", "commencer": ["run", "{message}"], "fil": r"session: (\S+)"}, "Pas-Un-Nom": {"programme": "x"}}, "comptes": {"maison": {"connecteur": "interne"}}}
        with mock.patch.object(projets, "_tous", lambda: [(os.path.realpath(reglages.CONFIG), ici)]):
            ecrit = tomllib.loads(projets.reglages_de("jeu", "Jeu", "/srv/jeu", "exemple/jeu"))
        self.assertEqual((ecrit["connecteurs"], ecrit["comptes"]["maison"]), ({"interne": ici["connecteurs"]["interne"]}, {"connecteur": "interne", "capacite": 0}))

    COMMENCER = {"programme": "x", "commencer": ["{message}"]}

    def test_un_argument_sans_valeur_s_en_va_avec_l_option_qui_l_annonce(self):
        ligne = ("run", "--model", "{modele}", "-v", "--effort={effort}", "--dir", "{dossier}", "{message}")
        self.assertEqual(connecteurs.arguments(ligne, message="- fais", dossier="/wt"), ["run", "-v", "--dir", "/wt", "- fais"])
        self.assertEqual(connecteurs.arguments(ligne, message="{modele}", modele="m", effort="low"), ["run", "--model", "m", "-v", "--effort=low", "{modele}"])  # un message n'est jamais rempli à son tour

    def test_ce_qui_ne_peut_pas_servir_est_refuse_et_dit(self):
        for nom, table, dit in (("claude", self.COMMENCER, "ce nom est pris"), ("Mon-agent", self.COMMENCER, "ce nom est pris"), ("a", {}, "`programme`"), ("a", "x", "`programme`"), ("a", {"programme": "x"}, "`commencer`"),
                                ("a", {**self.COMMENCER, "commencer": ["run"]}, "{message}"), ("a", {**self.COMMENCER, "relire": ["lire"]}, "`relire`"),
                                ("a", {**self.COMMENCER, "fil": "("}, "expression régulière"), ("a", {**self.COMMENCER, "fil": "session"}, "un groupe"),
                                ("a", {**self.COMMENCER, "reprendre": ["{fil}", "{message}"]}, "{fil}")):  # fmt: skip
            with self.subTest(nom=nom, table=table), mock.patch.dict(connecteurs.CONNECTEURS):
                refus = connecteurs.declarer({nom: table})
                self.assertIn(dit, refus.get(nom, ""))
                self.assertEqual("a" in connecteurs.CONNECTEURS, False)

    def test_sa_reponse_est_ce_qu_il_ecrit(self):
        lecture = declare.Lecture(re.compile(r"session: (\S+)"))
        lignes = [b"\x1b[32mBonjour\x1b[0m", b"", "déjà 10 %\rfini".encode(), b"session: abc"]
        self.assertEqual([f for x in lignes for f in lecture.lire(x)], [faits.Fil("abc")])
        self.assertEqual(lecture.finir(0, ""), [faits.Texte("Bonjour\n\nfini\nsession: abc")])
        self.assertEqual(declare.Lecture(re.compile("s=(.)")).finir(0, "s=7"), [faits.Fil("7")])  # dit sur sa sortie d'erreur
        self.assertEqual((declare.Lecture().finir(0, ""), declare.Lecture().finir(1, "")), ([faits.Fil(declare.SUITE)], []))  # sans identifiant : la dernière de son dossier, si elle a eu lieu

    def test_une_longue_reponse_se_montre_par_paragraphes_jamais_au_milieu_d_un_bloc_de_code(self):
        lecture = declare.Lecture()
        lecture.depuis -= declare.ATTENTE + 1
        self.assertEqual([f for x in (b"un", b"", b"deux") for f in lecture.lire(x)], [faits.Texte("un")])
        lecture.depuis -= declare.ATTENTE + 1
        self.assertEqual([f for x in (b"```", b"a", b"", b"b", b"```", b"") for f in lecture.lire(x)], [faits.Texte("deux\n```\na\n\nb\n```")])


if __name__ == "__main__":
    unittest.main()
