"""Ce que fait l'agent : ses actions, ses sous-agents, ses commandes d'arrière-plan, et l'arrêter. Aucune session n'est ouverte."""

import json
import os
import subprocess
import time
from unittest import mock

from atboard.conversations import arret, attentes, contenu, etat, session, sous_agents
from atboard.socle import systeme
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
        self.assertEqual([(s["id"], s["etat"]) for s in vu["sous_agents"][:2]], [("a2", "travaille"), ("a1", "travaille")])
        self.assertEqual({s["id"]: s["etat"] for s in vu["sous_agents"][2:]}, {"a3": "fini", "a4": "arrete", "a5": "arrete"})
        self.assertEqual((vu["nb_sous_agents"], vu["sous_agents"][1]["action"], vu["sous_agents"][1]["nom"]), (2, "Chercher · cap", "Tâche a1"))
        self.assertAlmostEqual(vu["sous_agents"][1]["t"], time.time() - 60, delta=3)  # sa consigne, pas les mots recopiés d'avant
        vu = self.lire(vivante=False)
        self.assertEqual((vu["nb_sous_agents"], [s for s in vu["sous_agents"] if s["etat"] == "travaille"]), (0, []))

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
