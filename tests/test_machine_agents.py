"""Les agents vus de la machine : leur session, leurs jetons, leur mémoire.

    python3 -m unittest discover -s tests -t .
"""

import json
import os
import tempfile
import time
import unittest
from unittest import mock

from atboard.machine import agents, autres, rattachement, releve_github
from atboard.socle import commun, reglages
from tests.faux_machine import NODE, WT, proc, table


class Agents(unittest.TestCase):
    ID = "0a1b2c3d-0000-4000-8000-00000000abcd"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        profils = {c: f"{self.tmp.name}/{c}" for c in reglages.PROFILS}  # ceux des réglages des tests : principal, second
        for patch in (mock.patch.object(reglages, "PROFILS", profils),
                      mock.patch.object(rattachement, "appartenance", lambda path=None, branche=None: {"tache": os.path.basename(path or ""), "branche": f"tache/{os.path.basename(path or '')}", "titre": "T", "pr": 9}),
                      mock.patch.object(commun, "dire", lambda *_: None)):  # fmt: skip
            patch.start()
            self.addCleanup(patch.stop)

    def ecrire(self, path, text, mode="w"):
        os.makedirs(os.path.dirname(f"{self.tmp.name}/{path}"), exist_ok=True)
        with open(f"{self.tmp.name}/{path}", mode, encoding="utf-8") as f:
            f.write(text)
        return f"{self.tmp.name}/{path}"

    def test_une_session_et_sa_fiche(self):
        self.ecrire("second/sessions/3.json", json.dumps({"sessionId": self.ID, "cwd": WT + "route", "procStart": "30", "status": "idle"}))
        self.ecrire("principal/sessions/4.json", json.dumps({"sessionId": self.ID, "cwd": WT + "route", "procStart": "999"}))  # un ancien processus 4
        procs, fils = table(proc(3, 1, reglages.CLAUDE, "-w", "route"), proc(4, 1, "claude", "--remote-control", "Veille", "-x"),
                            proc(5, 1, "claude", "remote-control", "--spawn", "worktree"), proc(6, 3, "node"))  # fmt: skip
        une, nommee = agents.sessions(procs, fils, {4: reglages.MAIN}.get)
        self.assertEqual((une["tache"], une["compte"], une["conversation"], une["etat"], sorted(une["pids"])), ("route", "second", self.ID, "attend", [3, 6]))
        self.assertEqual((nommee["titre"], nommee["compte"], nommee["conversation"], nommee["etat"]), ("Veille", None, None, "travaille"))
        for ailleurs in ("/run", None):  # hors du dépôt : ni tâche, ni ligne sans nom
            self.assertEqual([x["titre"] for x in agents.sessions(*table(proc(7, 1, "claude", "-p")), {7: ailleurs}.get)], ["Session Claude"])

    def test_ses_jetons_sans_leur_cout(self):
        """Cette réponse se lit sans session : le coût en $ passe par la page, pas par elle."""
        bilan = {"traites": 9, "cache": 9, "nouveaux": 0, "ecrits": 0, "part_cout": None, "cout": 3.2, "sans_prix": []}
        resume = {"taches": {"route": [{"debut": 1, "fin": 2, "comptes": {"principal": {"claude-opus-5-5": [1, 0, 1, 150, 15]}}}]}, "conversations": {self.ID: bilan}}
        route = agents.jetons(resume, "route", None)
        self.assertEqual((route["traites"], route["cache"], route["nouveaux"], route["ecrits"]), (167, 150, 2, 15))
        self.assertEqual({*route, *agents.jetons(resume, None, self.ID)}, {"traites", "cache", "nouveaux", "ecrits", "part_cout"})
        self.assertEqual((agents.jetons(resume, "autre", None), agents.jetons({}, "route", self.ID)), (None, None))

    def test_une_relecture_compte_dans_la_tache_de_sa_pr(self):
        procs, fils = table(proc(1, 0, "suivi_pr.py"), proc(2, 1, NODE, "/n/node_modules/@openai/codex/bin/codex.js", "exec", mo=60), proc(3, 2, "codex", mo=200),
                            proc(4, 1, "claude", "-p", mo=300), proc(9, 0, "claude", mo=100))  # fmt: skip
        tmp = reglages.RELECTURE_TMP  # là où relecture/passe.py pose le worktree d'une relecture, nommé par sa PR
        lu = {2: f"{tmp}/{reglages.PREFIXE}-relecture-9-ab12", 3: f"{tmp}/{reglages.PREFIXE}-relecture-9-ab12", 4: f"{tmp}/{reglages.PREFIXE}-relecture-12-cd34", 9: WT + "route"}.get
        par_pr = autres.relecteurs(procs, fils, lu)
        self.assertEqual(par_pr, {9: {2, 3}, 12: {4}})
        self.ecrire("9.etat.json", json.dumps({"etat": "en_cours", "relecteur": "codex", "quand": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}))
        prs = {"tache/route": {"numero": 9, "titre": "x"}}
        with mock.patch.object(reglages, "RELECTURE", self.tmp.name), mock.patch.dict(releve_github._github, {"prs": prs}), mock.patch.object(
            rattachement, "appartenance", lambda path=None, branche=None: {"tache": "route", "branche": "tache/route", "titre": "T", "pr": 9}):  # fmt: skip
            codex, claude = autres.relectures(procs, par_pr)
            ouvertes = agents.sessions(procs, fils, lu, ailleurs={2, 3, 4})  # celle de Claude n'est pas une session sans nom
            taches = {g["groupe"]: g["mo"] for g in agents.par_tache(ouvertes, [codex, claude], procs, {})}
        self.assertEqual((codex["nom"], codex["mo"], codex["pr"]), ("Relecture · ChatGPT", 260, 9))
        self.assertEqual((claude["nom"], claude["mo"], claude["titre"], claude["pr"]), ("Relecture", 300, "PR #12", 12))
        self.assertEqual((len(ouvertes), taches), (1, {"route": 360, "Relecture": 300}))

    def test_une_relecture_dit_le_compte_qui_relit(self):
        """Le nom qui s'affiche est celui des réglages : aucun compte n'est su d'avance."""
        maintenant = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        for numero, relecteur in enumerate(("codex", *reglages.PROFILS, None), 1):
            self.ecrire(f"{numero}.etat.json", json.dumps({"etat": "en_cours", "quand": maintenant, **({"relecteur": relecteur} if relecteur else {})}))
        self.ecrire("9.etat.json", json.dumps({"etat": "fini", "relecteur": "codex", "quand": maintenant}))
        with mock.patch.object(reglages, "RELECTURE", self.tmp.name), mock.patch.dict(releve_github._github, {"prs": {}}):
            noms = {x["pr"]: x["nom"] for x in autres.relectures({}, {})}
        self.assertEqual(noms, {1: "Relecture · ChatGPT", **{n: f"Relecture · {reglages.NOMS_COMPTES[c]}" for n, c in enumerate(reglages.PROFILS, 2)}, 2 + len(reglages.PROFILS): "Relecture · ChatGPT"})

    def test_la_memoire_d_une_tache_chaque_processus_une_fois(self):
        procs, _ = table(proc(1, 0, "claude", mo=100), proc(2, 1, "vite", mo=900), proc(3, 0, "svelte-check", mo=500), proc(9, 0, "claude", mo=70))
        a = lambda nom: {"tache": nom, "branche": f"tache/{nom}", "titre": nom, "pr": None}  # noqa: E731
        ouvertes = [{**a("route"), "compte": "principal", "conversation": self.ID, "etat": "travaille", "depuis": 500, "pids": [1, 2]},
                    {"tache": None, "branche": None, "titre": "Veille", "pr": None, "compte": "principal", "conversation": None, "etat": "attend", "depuis": 5, "pids": [9]}]  # fmt: skip
        lignes = [rattachement.ligne("build", "Build", 600, pids=[2], mo=900, **a("autre")),  # lancé par la session de route : à elle
                  rattachement.ligne("types", "Types", 700, pids=[3], mo=500, **a("route")), rattachement.ligne("apercu", "Aperçu", 400, etat="ouvert", mo=800, **a("route")),
                  rattachement.ligne("ci", "CI", 300, ou="github", **a("vue"))]  # fmt: skip
        resume = {"taches": {"route": [{"debut": 1, "fin": 2, "comptes": {"principal": {"m": [1, 0, 0, 3, 1]}}}]}}
        route, nommee, vue = agents.par_tache(ouvertes, lignes, procs, resume)
        self.assertEqual((route["groupe"], route["mo"], route["depuis"], route["jetons"]["traites"]), ("route", 100 + 900 + 500 + 800, 500, 5))
        self.assertEqual((nommee["groupe"], nommee["mo"], nommee["agent"]), ("Veille", 70, "attend"))
        self.assertEqual((vue["groupe"], vue["mo"], vue["agent"], vue["depuis"]), ("vue", None, None, 300))
        self.assertEqual([x["groupe"] for x in lignes], ["route", "route", "route", "vue"])


if __name__ == "__main__":
    unittest.main()
