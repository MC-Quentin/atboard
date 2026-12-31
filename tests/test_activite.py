"""Ce que fait l'agent : ses actions, ses sous-agents, ses commandes d'arrière-plan, et l'arrêter. Aucune session n'est ouverte."""

import json
import os
import shutil
import subprocess
import tempfile
import time
from unittest import mock

from atboard.conversations import arret, attentes, contenu, copie, etat, session, sous_agents
from atboard.socle import reglages, systeme
from tests.faux_session import AUTORISATION, CHEMIN, Faux, Ouvert, ecran


class Session(Faux):
    def lire(self, statut="travaille", depuis=1000, vivante=True):
        """La conversation, telle que la page la reçoit ; sa session a démarré il y a `depuis` secondes."""
        fiche = {"startedAt": (time.time() - depuis) * 1000}
        self.ecrit(age=0)
        with mock.patch.object(systeme, "statut_session", return_value=statut), mock.patch.object(systeme, "session_ouverte", return_value=fiche):
            return etat.lire(CHEMIN, vivante)

    def actions(self, uid, **k):
        self.ecrit(age=0)
        with mock.patch.object(systeme, "session_ouverte", return_value={"startedAt": 0}):
            return etat.actions(CHEMIN, uid, True, **k)

    def sous(self, ident, il_y_a=60, age=0, **fiche):
        """Un sous-agent, lancé il y a `il_y_a` secondes, dont le journal a bougé il y a `age` secondes."""
        gardees, self.lignes = self.lignes, []
        self.entree("attachment", 5000, isSidechain=True, attachment={"type": "queued_command", "prompt": "Mot du propriétaire", "origin": {"kind": "human"}})
        self.entree("user", il_y_a, isSidechain=True, message={"content": "Cherche le cap"})
        self.entree("user", il_y_a, isSidechain=True, isMeta=True, message={"content": "<system-reminder>caché</system-reminder>"})
        self.agent({"type": "tool_use", "id": f"o{ident}", "name": "Grep", "input": {"pattern": "cap"}}, il_y_a=il_y_a - 1, fin="tool_use", isSidechain=True)
        if fiche.get("finished"):
            self.agent({"type": "tool_use", "id": "r", "name": "SubagentHandback", "input": {"message": "Deux endroits."}}, il_y_a=il_y_a - 2, fin="tool_use", isSidechain=True)
        dossier = f"{self.ecrit()[:-6]}/subagents"
        os.makedirs(dossier, exist_ok=True)
        with open(f"{dossier}/agent-{ident}.jsonl", "w", encoding="utf-8") as f:
            f.write("\n".join(self.lignes) + "\n")
        os.utime(f.name, (time.time() - age,) * 2)
        with open(f"{dossier}/agent-{ident}.meta.json", "w", encoding="utf-8") as f:
            json.dump({"agentType": "Explore", "description": f"Tâche {ident}", **fiche}, f)
        self.lignes = gardees


class Fil(Session):
    def test_une_action_se_dit_en_une_ligne(self):
        for outil, entree, dit in (
            ("Bash", {"command": "npm test", "description": "Lancer  les\nessais"}, "Lancer les essais"), ("Bash", {"command": "\ngit status\nls"}, "Commande · git status"),
            ("Edit", {"file_path": "/a/b/etat.py"}, "Modifier un fichier · etat.py"), ("Agent", {"description": "Chercher", "prompt": "SECRET"}, "Sous-agent : Chercher"),
            ("mcp__discord__reply", {"text": "SECRET"}, "discord · reply"), ("Read", {}, "Lire un fichier"), ("Inconnu", {"command": 3}, "Inconnu"), ("Bash", {"command": None}, "Commande"),
        ):  # fmt: skip
            self.assertEqual(contenu.libelle(outil, entree), dit)
        self.assertLessEqual(len(contenu.libelle("Bash", {"command": "x " * 500})), 140)

    def test_celles_d_avant_un_message_et_celles_d_en_ce_moment(self):
        self.moi("Corrige", 100)
        self.outil(ident="a", il_y_a=90, description="Lire le code")
        self.rendu("a", 89)
        self.outil(ident="b", il_y_a=88, description="Lancer les essais")
        self.rendu("b", 87, rate=True)
        self.agent("Trouvé.", il_y_a=80, fin="tool_use")
        self.outil("Agent", "c", 70, description="Chercher ailleurs", prompt="SECRET")
        self.rendu("c", 69, toolUseResult={"isAsync": True, "agentId": "a1f"})
        self.outil(ident="d", il_y_a=60, description="Corriger")
        vu = self.lire()
        self.assertEqual([(m["qui"], m["actions"]) for m in vu["messages"]], [("moi", 0), ("agent", 2)])
        self.assertEqual((vu["actions_en_cours"], vu["action"]["texte"]), (2, "Corriger"))
        avant = self.actions(vu["messages"][1]["id"])
        self.assertEqual([(a["texte"], a["etat"], a["sous_agent"]) for a in avant], [("Lire le code", "", None), ("Lancer les essais", "rate", None)])
        self.assertEqual([(a["texte"], a["etat"], a["sous_agent"]) for a in self.actions("fin")], [("Sous-agent : Chercher ailleurs", "", "a1f"), ("Corriger", "cours", None)])
        self.assertIsNone(self.actions("inconnu"))
        self.assertNotIn("SECRET", json.dumps([vu, avant]))
        self.moi("[Request interrupted by user for tool use]", 50, origin=None)
        self.assertEqual((self.lire("repos")["action"], self.lire("repos")["messages"][-1]["texte"]), (None, "Interrompu"))

    def test_celles_d_avant_un_message_en_attente(self):
        self.moi("Vas-y", 100)
        self.outil(ident="a", il_y_a=90, description="Lire")
        self.entree("queue-operation", 80, operation="enqueue", content="et la nuit ?")
        self.outil(ident="b", il_y_a=70, description="Corriger")
        vu = self.lire()
        self.assertEqual([(m["texte"], m["actions"]) for m in vu["messages"]], [("Vas-y", 0), ("et la nuit ?", 1)])
        self.assertEqual([a["texte"] for a in self.actions(vu["messages"][1]["id"])], ["Lire"])
        self.assertEqual(([a["texte"] for a in self.actions("fin")], vu["actions_en_cours"]), (["Corriger"], 1))

    def test_une_commande_que_l_agent_n_a_pas_pu_arreter_reste_montree(self):
        self.outil(ident="a", il_y_a=90, description="Servir la page")
        self.rendu("a", 89, toolUseResult={"backgroundTaskId": "b88"})
        self.outil("TaskStop", "d", 50, task_id="b88")
        self.assertEqual(len(self.lire()["fonds"]), 1)  # pas encore arrêtée
        self.rendu("d", 49, rate=True)
        self.assertEqual(len(self.lire()["fonds"]), 1)
        self.outil("TaskStop", "e", 40, task_id="b88")
        self.rendu("e", 39)
        self.assertEqual(self.lire()["fonds"], [])

    def test_une_reponse_reste_dans_le_fil(self):
        self.moi("Vas-y", 100)
        self.outil("AskUserQuestion", "q", 90, questions=[{"question": "Où ?"}])
        self.rendu("q", 80, contenu="The user answered…", toolUseResult={"questions": [], "answers": {"Où ?": "En haut", "Quand ?": "Demain"}})
        self.outil(ident="b", il_y_a=70, command="rm")
        self.rendu("b", 65, contenu=attentes.REFUS + attentes.SUITE[True] + "garde-le\n\nNote: The user's next message may contain…", rate=True)
        self.outil(ident="c", il_y_a=60, command="rm")
        self.rendu("c", 55, contenu=attentes.REFUS + attentes.SUITE[False], rate=True)
        self.outil(ident="d", il_y_a=50, command="rm")
        self.rendu("d", 45, contenu=attentes.REFUS + attentes.SUITE[False] + " Correction to the text above: this call was stopped", rate=True)  # Échap, pas un refus
        vus = self.lire()["messages"]
        self.assertEqual([(m["qui"], m.get("reponses")) for m in vus], [("moi", None), ("reponse", [["Où ?", "En haut"], ["Quand ?", "Demain"]]),
                                                                       ("reponse", [["Refusé", "garde-le"]]), ("reponse", [["Refusé", ""]])])  # fmt: skip

    def test_une_commande_d_arriere_plan_jusqu_a_sa_fin(self):
        self.outil(ident="a", il_y_a=90, description="Attendre la CI")
        self.rendu("a", 89, toolUseResult={"backgroundTaskId": "b77"})
        self.outil(ident="b", il_y_a=80, description="Servir la page")
        self.rendu("b", 79, toolUseResult={"backgroundTaskId": "b88"})
        self.outil(ident="c", il_y_a=2000, description="D'avant cette session")
        self.rendu("c", 1999, toolUseResult={"backgroundTaskId": "b99"})
        self.agent("J'attends.", il_y_a=70)
        self.assertEqual([x["nom"] for x in self.lire("arriere_plan")["fonds"]], ["Attendre la CI", "Servir la page"])
        self.entree("queue-operation", 60, operation="enqueue", content="<task-notification>\n<task-id>b77</task-id>\n<status>completed</status>\n</task-notification>")
        self.outil("TaskStop", "d", 50, task_id="b88")
        self.rendu("d", 49)
        self.assertEqual(self.lire("travaille")["fonds"], [])
        self.assertEqual(self.lire("repos")["fonds"], [])


class SousAgents(Session):
    def test_lesquels_travaillent(self):
        self.moi("Vas-y", 300)
        self.sous("a1", 60)
        self.sous("a2", 90)
        self.sous("a3", finished=True)
        self.sous("a4", stoppedByUser=True)
        self.sous("a5", 3000, age=2500)  # sa session s'est fermée avant qu'il finisse : rien ne le note
        vu = self.lire()
        self.assertEqual([(s["id"], s["etat"]) for s in vu["sous_agents"]], [("a2", "travaille"), ("a1", "travaille")])  # les autres sont dans leur lot
        self.assertEqual((vu["nb_sous_agents"], vu["sous_agents"][1]["actions"], vu["sous_agents"][1]["nom"]), (2, ["Chercher · cap"], "Tâche a1"))
        self.assertAlmostEqual(vu["sous_agents"][1]["t"], time.time() - 60, delta=3)  # sa consigne, pas les mots recopiés d'avant
        vu = self.lire(vivante=False)
        self.assertEqual((vu["nb_sous_agents"], vu["sous_agents"]), (0, []))

    def test_un_lot_la_ou_l_agent_l_a_lance(self):
        self.moi("Vas-y", 300)
        for ident, il_y_a in (("a3", 200), ("a4", 199), ("a5", 3000)):
            self.outil("Agent", f"t-{ident}", 200, description=f"Tâche {ident}", subagent_type="Explore", prompt="SECRET")
            self.sous(ident, il_y_a, age=2500 if ident == "a5" else 0, toolUseId=f"t-{ident}", **{"a3": {"finished": True}, "a4": {"stoppedByUser": True}}.get(ident, {}))
        self.outil("Agent", "t-refus", 198, description="Pas parti")
        self.rendu("t-refus", 197, rate=True)
        self.agent("Je les ai lancés.", il_y_a=190)
        self.outil("Agent", "t-b1", 100, description="Encore une")
        self.sous("b1", 90, toolUseId="t-b1")
        vu = self.lire()
        self.assertEqual([("lot" in m) for m in vu["messages"]], [False, True])
        lot = vu["messages"][1]["lot"]
        self.assertEqual([(s["id"], s["etat"]) for s in lot], [("a3", "fini"), ("a4", "arrete"), ("a5", "arrete"), ("t-refus", "rate")])
        self.assertEqual((lot[0]["nom"], lot[0]["type"], lot[0]["resultat"], lot[0]["ouvre"]), ("Tâche a3", "Explore", "Deux endroits.", True))
        self.assertNotIn("ouvre", lot[3])
        self.assertEqual(([s["id"] for s in vu["lot"]], [s["id"] for s in vu["sous_agents"]]), (["b1"], ["b1"]))
        self.assertNotIn("SECRET", json.dumps(vu))

    def test_ses_fichiers_effaces_l_annonce_de_sa_fin_reste(self):
        self.moi("Vas-y", 300)
        for ident in "abc":
            self.outil("Agent", f"t-{ident}", 200, description=f"Tâche {ident}")
            self.rendu(f"t-{ident}", 199, toolUseResult={"agentId": ident, "status": "async_launched"})
        annonce = lambda ident, fin, bilan="": f"<task-notification>\n<task-id>{ident}</task-id>\n<tool-use-id>t-{ident}</tool-use-id>\n<status>{fin}</status>\n<summary>Agent \"x\" {fin}</summary>\n{bilan}</task-notification>"  # noqa: E731
        for operation in ("enqueue", "remove"):
            self.entree("queue-operation", 60, operation=operation, content=annonce("a", "completed", "<usage><subagent_tokens>41200</subagent_tokens><duration_ms>125000</duration_ms></usage>"))
        self.entree("queue-operation", 50, operation="enqueue", content=annonce("b", "failed"))
        self.outil("Agent", "t-d", 40, description="Tâche d")
        self.rendu("t-d", 30, toolUseResult={"agentId": "d", "status": "completed", "content": [{"type": "text", "text": "Rien trouvé."}], "totalDurationMs": 9000, "totalTokens": 700})
        lot = self.lire()["lot"]
        self.assertEqual([(s["nom"], s["etat"], s.get("duree"), s.get("jetons"), s.get("resultat")) for s in lot],
                         [("Tâche a", "fini", 125, 41200, None), ("Tâche b", "rate", None, None, None), ("Tâche c", "", None, None, None), ("Tâche d", "fini", 9, 700, "Rien trouvé.")])  # fmt: skip

    def test_sa_conclusion_entre_dans_la_copie_de_la_tache_pas_son_fil(self):
        self.moi("Vas-y", 300)
        self.outil("Agent", "t-a3", 200, description="Tâche a3", subagent_type="Explore")
        self.rendu("t-a3", 199, toolUseResult={"agentId": "a3", "status": "async_launched"})
        self.sous("a3", 200, finished=True, toolUseId="t-a3")
        self.agent("C'est fait.", il_y_a=100)
        self.ecrit()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(reglages, "CONTEXTES", tmp):
            nom = os.path.basename(CHEMIN)
            for _ in range(2):  # la nuit d'après n'ajoute rien
                copie.garder(CHEMIN)
                self.entree("system", subtype="turn_duration")
                self.ecrit()
            with open(f"{tmp}/{nom}/echanges.jsonl", encoding="utf-8") as f:
                garde = f.read()
            self.assertEqual((garde.count("Deux endroits."), garde.count("Cherche le cap"), garde.count("Chercher · cap")), (1, 0, 0))
            lot = copie.messages(nom)[-1]["lot"]
            self.assertEqual([(s["nom"], s["etat"], s["resultat"]) for s in lot], [("Tâche a3", "fini", "Deux endroits.")])
            shutil.rmtree(f"{self.ecrit(age=0).removesuffix('.jsonl')}/subagents")  # Claude Code efface ses fichiers bien avant la conversation
            relu = self.lire()["messages"][-1]["lot"][0]
            self.assertEqual((relu["resultat"], relu.get("ouvre")), ("Deux endroits.", None))

    def test_l_agent_qui_les_attend_le_dit(self):
        self.agent("J'attends.")
        self.entree("system", subtype="turn_duration", pendingBackgroundAgentCount=1)
        self.assertEqual((self.lire()["etat"], self.lire()["detail"]), ("travaille", "sous_agents"))
        self.outil(ident="z", command="ls")
        self.rendu("z")
        self.assertIsNone(self.lire()["detail"])
        self.sous("a1")
        self.assertIsNone(self.lire()["detail"])  # les deux travaillent
        self.moi("[Request interrupted by user]", 50, origin=None)
        self.assertEqual(self.lire()["detail"], "sous_agents")  # lui arrêté, son sous-agent continue

    def test_sa_conversation_se_lit(self):
        self.moi("Vas-y", 300)
        self.sous("a3", finished=True)
        self.ecrit()
        with mock.patch.object(systeme, "session_ouverte", return_value={"startedAt": 0}):
            vu = etat.lire_sous_agent(CHEMIN, "a3", True)
            self.assertEqual([(m["qui"], m["texte"], m["actions"]) for m in vu["messages"]], [("consigne", "Cherche le cap", 0), ("agent", "Deux endroits.", 1)])
            self.assertEqual((vu["nom"], vu["type"], vu["etat"], "journal" in vu), ("Tâche a3", "Explore", "fini", False))
            self.assertEqual([a["texte"] for a in etat.actions(CHEMIN, vu["messages"][1]["id"], True, "a3")], ["Chercher · cap"])
            for ailleurs in ("a9", "../../x", "", "a3/../a3", None):
                self.assertIsNone(etat.lire_sous_agent(CHEMIN, ailleurs, True))


class Avancement(Session):
    """Où en est l'agent, en une phrase : son étape s'il les tient, sinon ce qu'il fait et ce qu'il en a dit."""

    def poser(self, ident, il_y_a, sujet, **plus):
        self.outil("TaskCreate", f"c{ident}", il_y_a, subject=sujet, description="long", **plus)
        self.rendu(f"c{ident}", il_y_a - 1, toolUseResult={"task": {"id": str(ident), "subject": sujet}})

    def test_ses_etapes_une_a_une(self):
        self.moi("Vas-y", 300)
        self.poser(1, 290, "Lire le code")
        self.poser(2, 280, "Corriger le tri", activeForm="Correction du tri")
        self.poser(3, 270, "Relire")
        self.assertIsNone(self.lire()["avancee"])  # posées, aucune commencée
        self.outil("TaskUpdate", "u1", 260, taskId="1", status="completed")
        self.outil("TaskUpdate", "u2", 250, taskId="2", status="in_progress")
        self.outil("TaskUpdate", "u3", 245, taskId="3", status="deleted")
        self.assertEqual(self.lire()["avancee"], {"texte": "Correction du tri", "rang": 2, "total": 2})
        self.assertEqual(self.lire()["action"]["texte"], "Mettre à jour ses étapes")
        self.agent("Fini.", il_y_a=200)
        self.entree("system", 199, subtype="turn_duration")
        self.moi("Autre chose ?", 100)
        self.assertIsNone(self.lire()["avancee"])  # la liste d'avant n'est pas celle de cette demande

    def test_une_liste_dont_le_debut_est_trop_loin_ne_dit_pas_son_total(self):
        self.moi("Vas-y", 300)
        self.outil("TaskUpdate", "u", 250, taskId="7", subject="Relire", status="in_progress")
        self.assertEqual(self.lire()["avancee"], {"texte": "Relire"})

    def test_ses_etapes_en_une_liste(self):
        self.moi("Vas-y", 300)
        self.outil("TodoWrite", "a", 290, todos=[{"content": "Lire", "status": "completed"}, {"content": "Corriger", "status": "in_progress", "activeForm": "Correction"}, {"content": "Relire", "status": "pending"}])
        self.assertEqual(self.lire()["avancee"], {"texte": "Correction", "rang": 2, "total": 3})
        self.assertIsNone(self.lire(vivante=False)["avancee"])

    def test_pourquoi_quand_il_l_a_ecrit(self):
        self.moi("Vas-y", 300)
        self.outil(ident="a", il_y_a=290, description="Lire")
        self.assertIsNone(self.lire()["pourquoi"])
        for texte, attendu in (("Trouvé. Je corrige le tri d'**abord** :", "Je corrige le tri d'abord"), ("Deux pistes :\n- la clé\n- l'export", None), ("Voilà :\n```\nls\n```", "Voilà")):
            self.agent(texte, il_y_a=200, fin="tool_use")
            self.assertIsNone(self.lire()["pourquoi"])  # il vient de le dire, et n'a rien fait depuis
            self.outil(ident=texte, il_y_a=190, description="Corriger")
            self.assertEqual(self.lire()["pourquoi"], attendu, texte)
        self.moi("Attends", 100)
        self.assertIsNone(self.lire()["pourquoi"])


class Terminal:
    """Claude Code en plein tour, tel qu'il réagit à Échap et à Ctrl+X Ctrl+K (relevé sur la 2.1.353). `cas` : ce qu'Échap y ferait."""

    def __init__(self, cas, journal, dialogue=None, brouillon="", sourd=False):
        self.cas, self.journal, self.dialogue, self.sourd = cas, journal, dialogue, sourd
        self.zone, self.tour, self.touches, self.arreter = brouillon, cas in ("agent", "message"), [], lambda: None

    def __call__(self, *args, entree=None):
        sortie = ""
        if args[0] == "capture-pane":
            bas = "  ⏵⏵ auto mode on" + (" · esc to interrupt" if self.tour else "") + " · ← 1 agent"
            sortie = ecran(*f"❯ {self.zone}".split("\n"), dessus=self.dialogue.rendu() if self.dialogue else "", dessous=(bas,))
        elif args[0] == "send-keys":
            self.touches.append(args[-1])
            if not self.sourd:
                self.touche(args[-1])
        return subprocess.CompletedProcess(args, 0, sortie, "")

    def touche(self, nom):
        if nom == "Escape" and self.tour:
            self.tour = False
            if self.cas == "message":
                self.zone = "Écris un poème\nsur la mer"
            else:
                with open(self.journal, "a", encoding="utf-8") as f:
                    f.write('{"type":"user","message":{"content":[{"type":"text","text":"[Request interrupted by user for tool use]"}]}}\n')
        elif nom == "C-u":
            self.zone = self.zone.rpartition("\n")[0]
        elif self.touches[-4:] == ["C-x", "C-k"] * 2:
            self.arreter()


class Arret(Session):
    def arreter(self, cas, **k):
        self.moi("Vas-y", 100)
        journal = self.ecrit(age=0)
        self.terminal = Terminal(cas, journal, **k)
        self.terminal.arreter = lambda: self.sous("a1", stoppedByUser=True)
        with mock.patch.object(session, "tmux", self.terminal), mock.patch.object(session, "attendre", lambda essai, delai, pas=0.1: next((x for _ in range(3) if (x := essai())), None)), \
                mock.patch.object(systeme, "session_ouverte", return_value={"startedAt": 0}), mock.patch.object(time, "sleep"):  # fmt: skip
            return arret.interrompre("ma-tache", CHEMIN)

    def test_en_plein_tour_une_seule_touche(self):
        self.assertEqual(self.arreter("agent"), ("agent", None))
        self.assertEqual(self.terminal.touches, ["Escape"])
        self.assertEqual(self.arreter("agent", brouillon="un texte à lui"), ("agent", None))
        self.assertEqual(self.terminal.zone, "un texte à lui")

    def test_pas_encore_commence_le_message_quitte_sa_saisie(self):
        self.assertEqual(self.arreter("message"), ("message", None))
        self.assertEqual((self.terminal.zone, self.terminal.touches), ("", ["Escape", "C-u", "C-u"]))

    def test_seuls_les_sous_agents_travaillent(self):
        self.sous("a1")
        self.assertEqual(self.arreter("sous_agents"), ("sous_agents", None))
        self.assertEqual(self.terminal.touches, ["C-x", "C-k"] * 2)
        self.sous("a1")
        self.assertEqual(self.arreter("sous_agents", brouillon="un texte")[1], session.BROUILLON)
        self.assertEqual(self.terminal.touches, [])

    def test_rien_n_est_touche_quand_il_ne_travaille_plus(self):
        self.assertEqual(self.arreter("repos"), (None, arret.RIEN))
        self.assertEqual(self.terminal.touches, [])

    def test_une_demande_ouverte_n_est_pas_refusee_par_echap(self):
        fait, erreur = self.arreter("agent", dialogue=Ouvert(AUTORISATION))
        self.assertIsNone(fait)
        self.assertIn("Do you want to proceed?", erreur)
        self.assertEqual(self.terminal.touches, [])

    def test_sans_preuve_il_ne_se_dit_pas_arrete(self):
        self.assertEqual(self.arreter("agent", sourd=True), (None, arret.PAS_CONFIRME))
        self.assertEqual(self.terminal.touches, ["Escape"])  # jamais deux : la seconde ouvrirait le retour en arrière

    def test_hors_du_terminal_cache(self):
        with mock.patch.object(session, "joignable", return_value=False):
            self.assertEqual(arret.interrompre("ma-tache", CHEMIN), (None, session.HORS_TMUX))
