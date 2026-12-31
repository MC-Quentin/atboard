"""Les sous-agents et les étapes des agents autres que Claude : ce que chaque connecteur en dit, et ce que la page en reçoit. Codex : la forme
de ses journaux est relevée (0.177.4, textes remplacés) ; Vibe et Antigravity suivent leur code et leur documentation. Ceux de Claude Code :
test_activite.py."""

import json
import os
import tempfile
import time
import unittest
from unittest import mock

from atboard.conversations import copie, etat
from atboard.moteurs import antigravity, codex, declare, ecriture, faits, vibe
from atboard.socle import comptes, modules, reglages, systeme
from tests.test_moteurs import lire

CHEMIN = reglages.WT_PREFIXES[0] + "ma-tache"
FIL, AUTRE = "019a-enfant-1", "019a-enfant-2"


def appel(outil, ident="c1", genre="item.completed", **plus):
    return {"type": genre, "item": {"id": ident, "type": "collab_tool_call", "tool": outil, "status": "completed", **plus}}


def lancer(*fils, **plus):
    return appel("spawn_agent", f"c-{fils[0]}", receiver_thread_ids=list(fils), **plus)


def enfant(racine, *entrees):
    """Le journal que Codex tient d'un sous-agent ; `entrees` : [(ordinal, type, contenu)]."""
    os.makedirs(f"{racine}/2026/12/31", exist_ok=True)
    quand = lambda n: time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(time.time() - 300 + n))  # noqa: E731
    lignes = [{"timestamp": quand(0), "type": "session_meta", "payload": {"id": FIL, "timestamp": quand(0), "agent_path": "/root/chercher_le_cap", "subagent_history_start_ordinal": 5}}]
    lignes += [{"timestamp": quand(n), "ordinal": n, "type": "event_msg", "payload": {"type": genre, **contenu}} for n, genre, contenu in entrees]
    with open(f"{racine}/2026/12/31/rollout-x-{FIL}.jsonl", "w", encoding="utf-8") as f:
        f.write("".join(json.dumps(x) + "\n" for x in lignes) + '{"timestamp": "coupée')

DIT = [(3, "item_completed", {"item": {"type": "AgentMessage", "id": "m0", "content": [{"type": "Text", "text": "Mot du parent"}]}}),
       (5, "task_started", {}), (6, "item_completed", {"item": {"type": "CommandExecution", "id": "o1", "command": ["/bin/bash", "-lc", "rg cap"], "status": "completed", "exit_code": 0}}),
       (7, "item_completed", {"item": {"type": "FileChange", "id": "o2", "changes": {"/wt/a.py": {}}, "status": "failed"}}),
       (8, "item_completed", {"item": {"type": "AgentMessage", "id": "m1", "content": [{"type": "Text", "text": "Deux endroits."}]}}),
       (9, "token_count", {"info": {"total_token_usage": {"total_tokens": 90000}, "last_token_usage": {"total_tokens": 41200}}})]  # fmt: skip
FINI = (10, "task_complete", {"last_agent_message": "Deux endroits.", "duration_ms": 125000})


class ChezCodex(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enfant = lambda *entrees: enfant(tmp.name, *entrees)
        for module, nom, valeur in ((comptes, "sessions_codex", lambda c: tmp.name), (codex, "_CHEMINS", {}), (codex, "_LUS", {})):
            p = mock.patch.object(module, nom, valeur)
            p.start()
            self.addCleanup(p.stop)

    def test_son_journal_dit_ou_il_en_est(self):
        self.assertIsNone(codex.sous_agent("gpt", FIL))
        self.enfant(*DIT)
        self.assertEqual(codex.sous_agent("gpt", FIL), faits.SousAgent(FIL, "Chercher le cap", etat="travaille", jetons=41200))
        self.enfant(*DIT, FINI)
        self.assertEqual(codex.sous_agent("gpt", FIL), faits.SousAgent(FIL, "Chercher le cap", etat="fini", resultat="Deux endroits.", duree=125, jetons=41200))
        self.assertEqual([f for _, f in codex.echanges("gpt", FIL)], [faits.Outil("o1", "Bash", {"command": "rg cap"}), faits.Rendu("o1", "", False), faits.Outil("o2", "Edit", {"file_path": "/wt/a.py"}),
                                                                      faits.Rendu("o2", "", True), faits.Texte("Deux endroits.")])  # fmt: skip
        for fin, attendu in ((("turn_aborted", {}), "arrete"), (("task_complete", {"error": {"message": "x"}}), "rate")):
            self.enfant(*DIT, (10, *fin))
            self.assertEqual(codex.sous_agent("gpt", FIL).etat, attendu)

    def test_du_lancement_a_la_fin(self):
        self.enfant(*DIT)
        lecture = codex.Lecture("gpt")
        dire = lambda x: list(lecture.lire(json.dumps(x).encode()))  # noqa: E731
        self.assertEqual(dire(lancer(FIL, "pas un identifiant")), [faits.SousAgent(FIL, "Chercher le cap", etat="travaille", jetons=41200), faits.Rendu(FIL, "", False)])
        self.assertEqual(dire(appel("wait", "w", "item.started")), [faits.Outil("w", "Wait", {})])
        self.enfant(*DIT, FINI)
        finie = dire(appel("wait", "w"))
        self.assertEqual([type(f).__name__ for f in finie], ["SousAgent", "Rendu"])
        self.assertEqual((finie[0].etat, finie[0].resultat), ("fini", "Deux endroits."))
        self.assertEqual((dire(appel("wait", "w")), lecture.finir(0, "")), ([faits.Rendu("w", "", False)], []))  # rien de neuf : rien de redit

    def test_sans_son_journal_ce_que_codex_en_dit(self):
        lecture = codex.Lecture("gpt")
        etats = {FIL: {"status": "completed", "message": "Rien trouvé."}, AUTRE: {"status": "running"}}
        dits = lire(lecture, [lancer(FIL, AUTRE, prompt="Cherche le cap"), appel("wait", "w", agents_states=etats)])
        self.assertEqual([(f.ident, f.mission, f.etat, f.resultat) for f in dits if isinstance(f, faits.SousAgent)],
                         [(FIL, "Cherche le cap", "travaille", ""), (AUTRE, "Cherche le cap", "travaille", ""), (FIL, "Cherche le cap", "fini", "Rien trouvé.")])  # fmt: skip

    def test_ses_etapes(self):
        liste = lambda *x: {"type": "item.updated", "item": {"id": "t", "type": "todo_list", "items": [{"text": t, "completed": fait} for t, fait in x]}}  # noqa: E731
        self.assertEqual(lire(codex.Lecture(), [liste(("Lire", True), ("Corriger", False), ("Relire", False))]), [faits.Etapes((("Lire", "faite"), ("Corriger", "en_cours"), ("Relire", "a_faire")))])
        self.assertEqual(lire(codex.Lecture(), [liste()]), [])


class ChezLesAutres(unittest.TestCase):
    def test_vibe(self):
        appelle = lambda ident, nom, **a: {"role": "assistant", "content": "", "tool_calls": [{"id": ident, "function": {"name": nom, "arguments": json.dumps(a)}}]}  # noqa: E731
        rend = lambda ident, texte: {"role": "tool", "tool_call_id": ident, "content": texte}  # noqa: E731
        lance = faits.SousAgent("a1", "Cherche le cap", "explore", "travaille")
        for texte, fin, conclusion in ((json.dumps({"response": "Ici.", "turns_used": 3, "completed": True}), "fini", "Ici."), ("response: Ici.\nEt là.\nturns_used: 3\ncompleted: False", "arrete", "Ici.\nEt là."), ("Ici", "fini", "Ici")):
            dits = lire(vibe.Lecture("/nulle/part"), [appelle("a1", "task", task="Cherche le cap", agent="explore"), rend("a1", texte)])
            self.assertEqual(dits[:2], [lance, lance._replace(etat=fin, resultat=conclusion)], texte)
            self.assertIsInstance(dits[2], faits.Rendu)
        todos = [{"id": "1", "content": "Lire", "status": "completed"}, {"id": "2", "content": "Corriger", "status": "in_progress"}, {"id": "3", "content": "Plus tard", "status": "cancelled"}]
        self.assertEqual(lire(vibe.Lecture("/nulle/part"), [appelle("b", "todo", action="write", todos=todos), appelle("c", "todo", action="read")]), [faits.Etapes((("Lire", "faite"), ("Corriger", "en_cours")))])

    def test_antigravity_ne_dit_que_leur_lancement(self):
        etape = lambda etat: {"event": "step_update", "step_update": {"step_index": 4, "step_type": "tool", "state": etat, "subagent_info": {"subagents": [{"type_name": "research", "role": "Chercher le cap", "conversation_id": "ab-1"}, "?"]}}}  # noqa: E731
        self.assertEqual(lire(antigravity.Lecture(), [etape("ACTIVE"), etape("DONE")]), [faits.SousAgent("ab-1", "Chercher le cap", "research"), faits.Rendu("ab-1", "", False)])

    def test_un_agent_declare_se_fait_lire_par_un_module(self):
        def lecteur(ligne):
            if ligne.startswith("casse"):
                raise ValueError("x")
            return json.loads(ligne) if ligne.startswith("[") else None

        confie = {"ident": "s1", "mission": "Chercher", "etat": "travaille", "duree": "longtemps", "jetons": -3}
        lignes = [[{"sous_agent": confie}], [{"action": "Lire a.py"}, {"etapes": [["Lire", "en_cours"], ["Relire", "?"], 3]}], [], [{"action": ""}], [{"sous_agent": {"ident": "../x"}}, "?"], [{"sous_agent": {"ident": "s1", "etat": "fini", "resultat": "Ici."}}, {"texte": "Fait."}]]
        lecture = declare.Lecture(None, lecteur)
        dits = [f for x in lignes for f in lecture.lire(json.dumps(x).encode())]
        self.assertEqual([type(f).__name__ for f in dits], ["SousAgent", "Outil", "Etapes", "Rendu", "SousAgent", "Rendu", "Texte"])
        self.assertEqual((dits[0], dits[2]), (faits.SousAgent("s1", "Chercher", etat="travaille"), faits.Etapes((("Lire", "en_cours"),))))
        with mock.patch.object(declare.commun, "dire") as dire:
            self.assertEqual([f for x in (b"Bonjour", b"casse") for f in lecture.lire(x)] + lecture.finir(0, ""), [faits.Texte("Bonjour\ncasse"), faits.Fil(declare.SUITE)])  # sans avis du module, c'est du texte
        dire.assert_called_once()

    def test_le_module_se_branche_par_son_nom(self):
        with mock.patch.object(modules, "_charges", True), mock.patch.dict(modules._lectures, clear=True), mock.patch.object(modules.commun, "dire") as dire:
            modules.lecture("interne", "json:loads"), modules.lecture("casse", "json:absente")
            self.assertEqual([modules.lecteur(x) for x in ("interne", "autre", "casse")], [json.loads, None, None])
        dire.assert_called_once()


class DansLaPage(unittest.TestCase):
    """Un journal écrit par l'outil pour un autre programme, relu comme le demande la page."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.codex = f"{tmp.name}/codex"
        for module, nom, valeur in ((reglages, "AGENTS", f"{tmp.name}/agents"), (reglages, "PROFILS", {}), (reglages, "AUTRES", {"mis": "mistral", "gpt": "chatgpt"}), (reglages, "CONTEXTES", f"{tmp.name}/copies"), (etat, "_RESUMES", {}),
                                    (comptes, "sessions_codex", lambda c: self.codex), (codex, "_CHEMINS", {}), (codex, "_LUS", {})):  # fmt: skip
            p = mock.patch.object(module, nom, valeur)
            p.start()
            self.addCleanup(p.stop)

    def conversation(self, *dits, compte="mis"):
        c = ecriture.Conversation(compte, CHEMIN)
        c.demande("Vas-y")
        for fait in dits:
            c.ranger(fait)
        return c

    def lire(self, vivante=True):
        with mock.patch.object(systeme, "statut_session", return_value="travaille"), mock.patch.object(systeme, "session_ouverte", return_value={"startedAt": (time.time() - 60) * 1000}):
            return etat.lire(CHEMIN, vivante)

    def ouvrir(self, ident):
        with mock.patch.object(systeme, "session_ouverte", return_value={"startedAt": (time.time() - 60) * 1000}):
            return etat.lire_sous_agent(CHEMIN, ident, True)

    def test_ses_sous_agents_du_lancement_a_la_copie(self):
        un, deux = faits.SousAgent("a1", "Cherche le cap", "explore", "travaille"), faits.SousAgent("a2", "Relis", etat="travaille")
        c = self.conversation(faits.Texte("Je les lance."), un, deux, un._replace(etat="fini", resultat="Deux endroits.", duree=65), faits.Etapes((("Lire", "faite"), ("Corriger", "en_cours"))))
        vu = self.lire()
        self.assertEqual([(s["id"], s["nom"], s["type"], s["etat"], s.get("resultat")) for s in vu["lot"]], [("a1", "Cherche le cap", "explore", "fini", "Deux endroits."), ("a2", "Relis", "", "travaille", None)])
        self.assertEqual(([s["id"] for s in vu["sous_agents"]], vu["nb_sous_agents"], vu["avancee"]), (["a2"], 1, {"texte": "Corriger", "rang": 2, "total": 2}))
        self.assertEqual([m["texte"] for m in self.ouvrir("a1")["messages"]], ["Cherche le cap", "Deux endroits."])  # Vibe ne garde pas leur fil : ce qu'on en sait
        self.assertEqual([a["sous_agent"] for a in etat.actions(CHEMIN, "fin", True)], ["a1", "a2"])
        self.assertIsNone(self.ouvrir("a9"))
        c.fin(1)  # le programme s'est arrêté : le second ne travaille plus
        c.ranger(faits.Texte("Fini."))
        vu = self.lire()
        self.assertEqual(([s["etat"] for s in vu["messages"][-1]["lot"]], vu["sous_agents"], vu["avancee"]), (["fini", "arrete"], [], None))
        copie.garder(CHEMIN)
        lot = copie.messages(os.path.basename(CHEMIN))[-1]["lot"]
        self.assertEqual([(s["nom"], s["etat"], s.get("resultat")) for s in lot], [("Cherche le cap", "fini", "Deux endroits."), ("Relis", "arrete", None)])

    def test_une_session_coupee_n_en_laisse_pas_au_travail(self):
        self.conversation(faits.SousAgent("a1", "Cherche", etat="travaille"))
        vu = self.lire(vivante=False)
        self.assertEqual((vu["lot"][0]["etat"], vu["sous_agents"], vu["nb_sous_agents"]), ("arrete", [], 0))

    def test_un_programme_qui_ne_dit_rien_de_leur_suite(self):
        self.conversation(faits.SousAgent("a1", "Cherche", "research"), faits.Rendu("a1", "", False))
        vu = self.lire()
        self.assertEqual((vu["lot"][0]["etat"], vu["lot"][0].get("resultat"), vu["sous_agents"], vu["avancee"]), ("", None, [], None))

    def test_celui_de_codex_se_suit_dans_son_journal(self):
        self.conversation(faits.SousAgent(FIL, "Chercher le cap", etat="travaille"), faits.Rendu(FIL, "", False), compte="gpt")
        enfant(self.codex, *DIT)
        vu = self.lire()
        self.assertEqual((vu["lot"][0]["etat"], vu["lot"][0]["actions"], vu["lot"][0]["jetons"]), ("travaille", ["Commande · rg cap", "Modifier un fichier · a.py"], 41200))
        self.assertEqual([(m["qui"], m["texte"], m["actions"]) for m in self.ouvrir(FIL)["messages"]], [("consigne", "Chercher le cap", 0), ("agent", "Deux endroits.", 2)])
        enfant(self.codex, *DIT, FINI)  # Codex ne l'a pas encore redit à l'agent : la page le voit déjà
        vu = self.lire()
        self.assertEqual((vu["lot"][0]["etat"], vu["lot"][0]["resultat"], vu["sous_agents"]), ("fini", "Deux endroits.", []))


if __name__ == "__main__":
    unittest.main()
