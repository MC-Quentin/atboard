"""Les conversations des tâches : le journal de Claude Code, l'état, les messages.

    python3 -m unittest discover -s tests -t .
"""

import unittest
import json
import os
import time
from unittest import mock

from atboard.conversations import demandes, etat, passation, presentation, session, transcription
from atboard.socle import reglages, systeme
from atboard.taches import lancement
from atboard.versions import cartes
from tests.faux_session import CHEMIN, Faux, HUMAIN


class Journal(Faux):
    def test_la_conversation_la_plus_recente_des_deux_comptes(self):
        self.assertIsNone(etat.resume(CHEMIN, True))
        self.assertIsNone(etat.lire(CHEMIN, True))
        self.agent("Fait.")
        self.ecrit("principal", "vieux", age=500)
        self.ecrit("second", "neuf", age=100)
        self.assertEqual(etat.resume(CHEMIN, True)["compte"], "second")

    def test_illisible_ou_inconnu_est_passe(self):
        self.lignes += ["{coupé", "[]", "null", '{"type":"assistant"}', '{"type":"user","message":null}', '{"type":"neuf","x":1}',
                        '{"type":"assistant","message":{"content":"texte"}}', '{"type":"attachment","attachment":7}']  # fmt: skip
        self.agent("Je suis là.")
        self.lignes.append('{"type":"assistant","mess')
        self.assertEqual(self.resume()["extrait"], "Je suis là.")

    def test_lu_par_la_fin_et_garde(self):
        self.moi("le tout premier")
        self.lignes.append(json.dumps({"type": "x", "gros": "é" * 3000}))
        self.agent("La fin.")
        self.ecrit()
        with mock.patch.object(transcription, "BLOC", 400):  # blocs coupés au milieu des lignes et des caractères
            self.assertEqual(etat.resume(CHEMIN, True)["extrait"], "La fin.")
            self.assertEqual(len(etat.lire(CHEMIN, True)["messages"]), 2)
        with mock.patch.object(transcription, "remonter", side_effect=AssertionError("relu")):
            etat.resume(CHEMIN, True)
        self.agent("Encore.")
        self.ecrit()
        self.assertEqual(etat.resume(CHEMIN, True)["extrait"], "Encore.")


class Etat(Faux):
    def test_travaille_attend_arretee(self):
        self.moi("vas-y")
        self.assertEqual(self.resume()["etat"], "travaille")
        self.outil()
        self.assertEqual(self.resume()["etat"], "travaille")
        self.rendu()
        self.assertEqual(self.resume()["etat"], "travaille")
        self.agent("Fini.")
        self.assertEqual(self.resume()["etat"], "attend")
        self.assertEqual(self.resume(vivante=False)["etat"], "arretee")
        self.moi("encore")
        self.assertEqual(self.resume()["etat"], "travaille")
        self.moi("[Request interrupted by user]", origin=None)
        self.assertEqual(self.resume()["etat"], "attend")

    def test_des_sous_agents_travaillent_encore(self):
        self.agent("J'attends mes deux agents.")
        self.entree("system", subtype="turn_duration", pendingBackgroundAgentCount=2)
        self.assertEqual(self.resume()["etat"], "travaille")
        self.entree("user", message={"content": "<task-notification>x</task-notification>"}, origin={"kind": "task-notification"})
        self.agent("Fini.")
        self.entree("system", subtype="turn_duration")
        self.assertEqual(self.resume()["etat"], "attend")

    def test_une_question_a_choix_attend_le_proprietaire(self):
        self.outil("AskUserQuestion", "q1", questions=[{"question": "Quelle couleur ?"}])
        self.assertEqual((self.resume()["etat"], self.resume()["question"]), ("attend", "Quelle couleur ?"))
        self.rendu("q1")
        self.assertEqual((self.resume()["etat"], self.resume()["question"]), ("travaille", None))

    def test_question(self):
        cas = {
            "Fait.\n\nTout passe. Je **fusionne** maintenant ?": "Je fusionne maintenant ?",
            "On garde `a` ? Sinon je retire tout.": "On garde a ?",
            "Pourquoi ?\n\nParce que.": None,
            "Voir https://x.fr/?a=1 pour la suite.": None,
            "```\nls ?\n```": None,
            "Deux choix :\n- le premier\n- le second, on y va ?": "le second, on y va ?",
        }
        for texte, question in cas.items():
            self.lignes = []
            self.agent(texte)
            self.assertEqual(self.resume()["question"], question, texte)
        self.assertEqual(self.resume(vivante=False)["question"], "le second, on y va ?")  # fermée, elle l'attend peut-être encore (cartes.conversation_of)
        self.agent("mot " * 300 + "?")
        self.assertLessEqual(len(self.resume()["question"]), 400)

    def test_extrait_et_adresse(self):
        self.entree("system", subtype="bridge_status", url="https://claude.ai/code/session_A")
        self.agent("## Titre\n\n- **un** [lien](https://x) et `code`\n\n```\nrm\n```\n" + "mot " * 200)
        r = self.resume()
        self.assertTrue(r["extrait"].startswith("Titre un lien et code mot"))
        self.assertTrue(len(r["extrait"]) <= 280 and r["extrait"].endswith("…"))
        self.assertEqual(r["url"], "https://claude.ai/code/session_A")
        self.entree("bridge-session", bridgeSessionId="cse_B")
        self.assertEqual(self.resume()["url"], "https://claude.ai/code/session_B")


class Statut(Faux):
    """L'état que Claude Code tient lui-même pour sa session l'emporte sur ce qu'on déduit du journal."""

    def test_ce_que_claude_code_ecrit(self):
        """Relevé sur une vraie session (2.1.353) : autorisation demandée, question à choix, commande en arrière-plan."""
        for fiche, attendu in (({"status": "busy"}, "travaille"), ({"status": "waiting", "waitingFor": "permission prompt"}, "autorisation"),
                               ({"status": "waiting", "waitingFor": "input needed"}, "question"), ({"status": "shell"}, "arriere_plan"), ({"status": "idle"}, "repos"), ({"status": "neuf"}, None), ({}, None)):  # fmt: skip
            self.assertEqual(systeme.statut(fiche), attendu)

    def test_la_fiche_du_processus_encore_en_vie(self):
        os.makedirs(f"{self.tmp}/second/sessions")
        for pid, cwd, depart, quand, status in ((3, CHEMIN + "/app", "30", 5, "shell"), (4, CHEMIN, "40", 1, "busy"), (5, CHEMIN, "999", 9, "idle"), (6, CHEMIN + "-2", "60", 9, "idle")):
            with open(f"{self.tmp}/second/sessions/{pid}.json", "w") as f:
                json.dump({"pid": pid, "cwd": cwd, "procStart": depart, "statusUpdatedAt": quand, "status": status}, f)
        with mock.patch.object(systeme, "depart", lambda pid: str(pid * 10)):  # 5 : un ancien processus de même numéro ; 6 : un autre worktree
            self.assertEqual(systeme.statut_session(CHEMIN), "arriere_plan")
        self.assertIsNone(systeme.statut_session(reglages.WT_PREFIXES[0] + "autre"))
        self.assertTrue(systeme.depart(os.getpid()).isdigit())
        self.assertIsNone(systeme.depart(0))

    def test_il_l_emporte_sur_le_journal(self):
        self.outil()  # le journal seul : au travail
        self.assertEqual((self.resume()["etat"], self.resume()["detail"]), ("travaille", None))
        for statut, attendu in (("autorisation", ("attend", "autorisation")), ("question", ("attend", "question")), ("arriere_plan", ("attend", "arriere_plan")), ("repos", ("attend", None)), ("travaille", ("travaille", None))):
            with mock.patch.object(systeme, "statut_session", return_value=statut):
                dit = self.resume()
                self.assertEqual((dit["etat"], dit["detail"]), attendu)
                self.assertEqual(etat.lire(CHEMIN, True)["detail"], attendu[1])  # la fiche ouverte dit la même chose que la carte
                self.assertEqual((self.resume(vivante=False)["etat"], self.resume(vivante=False)["detail"]), ("arretee", None))


class PointsConfies(Faux):
    """« En correction » : jusqu'à ce que le propriétaire demande autre chose."""

    def autre(self):
        self.ecrit()
        dit = demandes.autre_demande(CHEMIN)
        return dit and round(time.time() - dit)

    def test_seul_un_message_qui_ouvre_un_autre_tour_compte(self):
        self.agent("Prêt.", il_y_a=1000)
        self.assertEqual(self.autre(), 0)
        self.moi("Fais le bouton.", il_y_a=900, origin=HUMAIN)
        self.assertEqual(self.autre(), 900)
        self.moi("Corrige ce point de la PR #7, UNE fois :\n\n- Le bouton saute (important) [réf. R1]", il_y_a=600, origin=HUMAIN)
        self.agent("Je m'y mets.", il_y_a=500)
        self.entree("attachment", il_y_a=400, attachment={"type": "queued_command", "origin": HUMAIN, "prompt": "Et pense au README."})  # pendant le tour
        self.assertEqual(self.autre(), 900)
        self.assertEqual(round(time.time() - demandes.derniere_parole(CHEMIN)), 400)  # mais il a parlé, lui
        self.moi("Autre chose : change la couleur.", il_y_a=60, origin=HUMAIN)
        self.assertEqual(self.autre(), 60)

    def test_un_point_laisse_de_cote_ne_redevient_pas_en_correction(self):
        confie = lambda quand: {"relecture": {"remarques": [{"id": "R1", "en_cours": quand}, {"id": "R2", "en_cours": None}]}}  # noqa: E731
        with mock.patch.object(cartes, "task_worktrees", return_value=[("ma-tache", CHEMIN, "tache/ma-tache")]), mock.patch.object(cartes.conversations, "autre_demande", return_value=500):
            for quand, attendu in ((600, True), (400, False)):
                pr = confie(quand)
                cartes.tenir_corrections(pr, {"nom": "ma-tache"})
                self.assertEqual([r["en_cours"] for r in pr["relecture"]["remarques"]], [attendu, False])
            pr = confie(600)
            cartes.tenir_corrections(pr, None)  # plus de worktree : personne ne corrige
            self.assertFalse(pr["relecture"]["remarques"][0]["en_cours"])
            cartes.tenir_corrections({"relecture": None}, {"nom": "ma-tache"})


class Debut(Faux):
    def test_la_premiere_entree_datee(self):
        self.lignes.append('{"type":"custom-title"}')
        self.moi("Bonjour", il_y_a=7200)
        self.agent("Bonjour", il_y_a=60)
        with mock.patch.dict(transcription._DEBUTS, clear=True):
            self.assertAlmostEqual(self.resume()["debut"], time.time() - 7200, delta=5)
            self.assertAlmostEqual(etat.lire(CHEMIN, True)["debut"], time.time() - 7200, delta=5)


class Cache(Faux):
    def chaud(self):
        fin = self.resume()["chaud_jusqua"]
        return fin and round((fin - time.time()) / 60)

    def test_une_heure_ou_cinq_minutes(self):
        self.agent("a", il_y_a=600)
        self.assertEqual(self.chaud(), 50)
        self.agent("b", il_y_a=120, h1=0)  # lecture seule : la durée du dernier appel qui a écrit
        self.assertEqual(self.chaud(), 58)
        self.agent("c", il_y_a=120, h1=0, m5=10)
        self.assertEqual(self.chaud(), 3)
        self.agent("d", il_y_a=10, isSidechain=True)
        self.assertEqual(self.chaud(), 3)

    def test_froid(self):
        self.agent("a", il_y_a=3700)
        self.assertIsNone(self.chaud())
        self.agent("b", il_y_a=60, h1=0, lu=0)  # rien mis en cache
        self.assertIsNone(self.chaud())

    def test_l_appel_date_du_premier_bloc(self):
        self.agent("a", il_y_a=1200, mid="m")
        self.agent("b", il_y_a=60, mid="m")
        self.assertEqual(self.chaud(), 40)

    def test_apres_une_compaction(self):
        self.agent("a")
        self.entree("system", subtype="compact_boundary")
        self.assertIsNone(self.chaud())
        self.agent("b")
        self.assertEqual(self.chaud(), 59)


class Lecture(Faux):
    def test_seulement_les_mots(self):
        self.moi("Corrige.", 100)
        self.moi("<system-reminder>caché</system-reminder>", 99, origin=None, isMeta=True)
        self.agent({"type": "thinking", "thinking": "caché"}, il_y_a=98, mid="m", fin="tool_use")
        self.agent("Je regarde.", il_y_a=97, mid="m", fin="tool_use")
        self.agent("En détail.", il_y_a=96, mid="m", fin="tool_use")
        self.outil(il_y_a=95)
        self.rendu(il_y_a=94)
        self.outil(ident="t2", il_y_a=93)
        self.agent("Fait.", il_y_a=90)
        self.entree("user", 80, message={"content": "<task-notification>x</task-notification>"}, origin={"kind": "task-notification"})
        self.moi("rapport d'un autre agent", 79, origin={"kind": "peer"}, isMeta=True)
        self.entree("system", 70, subtype="compact_boundary")
        self.moi("Résumé caché", 69, origin=None, isCompactSummary=True)
        self.moi("<command-name>/compact</command-name>", 68, origin=None)
        self.agent("caché", il_y_a=60, isSidechain=True)
        self.assertEqual(self.textes(), [("moi", "Corrige.", 0), ("agent", "Je regarde.\n\nEn détail.", 0), ("agent", "Fait.", 2),
                                         ("note", "Conversation résumée", 0), ("moi", "/compact", 0)])  # fmt: skip

    def test_les_mots_de_l_humain_seuls(self):
        cas = {
            '<artifact-view-context artifact="1">\n{"a":1}</artifact-view-context>\n\nplus grand': "plus grand",
            "<ide_opened_file>x</ide_opened_file>\nregarde": "regarde",
            'voici :\n\n<pasted_content id="3d">\nun <div>\n</pasted_content id="3d">\n\nmerci': "voici :\n\nun <div>\n\nmerci",
            "<system-reminder>\nThe user sent a new message while you were working:\nstop\n\nThis is how Claude Code…\n</system-reminder>":
                "stop",
            "<command-message>revue</command-message>\n<command-name>/revue</command-name>\n<command-args>5</command-args>": "/revue 5",
            "Tu reprends la tâche « t » (branche b), dans son worktree w. Quelle qu'en soit la suite.\n\ncorrige": "corrige",
            "Tu reprends la tâche « t » demain ?\nOu plus tard.": "Tu reprends la tâche « t » demain ?\nOu plus tard.",  # ses mots à lui
            "- un\n- deux\n\n(Tâche « t », lancée par `atboard tache`. Tu travailles dans ton worktree…)": "- un\n- deux",
            # Ce que l'outil écrit vraiment autour d'une consigne (taches/lancement.py) : changé là-bas, il resterait à l'écran.
            f"{lancement.contexte('t', 'tache/t', None, CHEMIN)}\n\ncorrige": "corrige",
            f"{lancement.contexte('t', 'tache/t', {'number': 7}, CHEMIN)}\n\n- un\n- deux": "- un\n- deux",
            f"{lancement.contexte('t', 'tache/t', None, CHEMIN)}\n{passation.OUVRE}\nDerniers échanges :\n\n— L'agent :\nDeux pistes.\n{passation.FERME}\n\n- la deuxième\n\nvite": "- la deuxième\n\nvite",
            f"{lancement.as_prompt('- un')}\n\n{lancement.accueil('t')}": "- un",
            session.en_message("/aide"): "/aide",
            "<command-name>/compact</command-name>\n<command-message>compact</command-message>\n<command-args>garde le plan</command-args>": "/compact garde le plan",
            "<command-name>/model</command-name>\n<command-message>model</command-message>\n<command-args></command-args>": "",  # un réglage, pas un message
            "<command-name>/effort</command-name>\n<command-args>max</command-args>": "",
        }  # fmt: skip
        for brut, mots in cas.items():
            self.assertEqual(transcription.humain(brut), mots)
        self.moi([{"type": "text", "text": "vois"}, {"type": "image"}])
        self.moi([{"type": "image"}])
        self.assertEqual([t for _, t, _ in self.textes()], ["vois", "(image)"])

    def test_un_message_pendant_le_travail_compte_une_fois(self):
        self.moi("vas-y", 100)
        self.agent("Je travaille.", il_y_a=80, fin="tool_use")
        file = {"content": "et la CI aussi"}
        self.entree("queue-operation", 70, operation="enqueue", content="<task-notification>x</task-notification>")
        self.entree("queue-operation", 70, operation="enqueue", **file)
        self.assertEqual(self.textes()[-1], ("moi", "et la CI aussi", 0))  # pas encore lu par l'agent
        self.agent("Suite.", il_y_a=60, fin="tool_use")
        self.entree("queue-operation", 50, operation="remove", **file)
        quand = json.loads(self.lignes[-3])["timestamp"]
        self.entree("attachment", 50, attachment={"type": "queued_command", "prompt": file["content"], "origin": HUMAIN,
                                                  "timestamp": quand})  # fmt: skip
        self.entree("attachment", 50, attachment={"type": "queued_command", "prompt": "d'un agent", "origin": {"kind": "peer"}})
        self.assertEqual([t for _, t, _ in self.textes()], ["vas-y", "Je travaille.", "et la CI aussi", "Suite."])

    def test_limite(self):
        for i in range(10):
            self.agent(f"message {i}", il_y_a=100 - i)
        self.ecrit()
        r = etat.lire(CHEMIN, True, limite=4)
        self.assertEqual([m["texte"][-1] for m in r["messages"]], list("6789"))
        self.assertTrue(r["tronque"])
        self.assertFalse(etat.lire(CHEMIN, True)["tronque"])
        self.assertEqual(len({m["id"] for m in r["messages"]}), 4)


class Fenetre(Faux):
    """La taille où la conversation se résume d'elle-même : le réglage du compte, sinon celle de Claude Code."""

    def regle(self, compte, **dits):
        os.makedirs(reglages.PROFILS[compte], exist_ok=True)
        with open(f"{reglages.PROFILS[compte]}/settings.json", "w", encoding="utf-8") as f:
            json.dump(dits, f)
        etat._REGLAGES.clear()

    def test_celle_du_modele_puis_celle_du_compte(self):
        self.assertEqual(etat.fenetre("principal", "claude-opus-5-5"), etat.FENETRE_AUTO)  # aucun réglage
        self.regle("principal", modelSettings={"claude-opus-5-5": {"autoCompactWindow": 1_000_000}, "claude-fable-5-2": {"autoCompactWindow": "auto"}}, autoCompactWindow=600_000)
        self.assertEqual(etat.fenetre("principal", "claude-opus-5-5"), 1_000_000)
        self.assertEqual(etat.fenetre("principal", "claude-sonnet-5-5"), 600_000)
        self.assertEqual(etat.fenetre("principal", "claude-fable-5-2"), etat.FENETRE_AUTO)
        self.assertEqual(etat.fenetre("second", "claude-opus-5-5"), etat.FENETRE_AUTO)
        for faux in ({"modelSettings": []}, {"autoCompactWindow": True}, {"autoCompactWindow": 12}, {"modelSettings": {"claude-opus-5-5": 3}}):
            self.regle("principal", **faux)
            self.assertEqual(etat.fenetre("principal", "claude-opus-5-5"), etat.FENETRE_AUTO)
        with open(f"{reglages.PROFILS['principal']}/settings.json", "w", encoding="utf-8") as f:
            f.write("{pas du json")
        etat._REGLAGES.clear()
        self.assertEqual(etat.fenetre("principal", "claude-opus-5-5"), etat.FENETRE_AUTO)

    def test_rien_d_autre_n_est_garde_des_reglages_du_compte(self):
        """Ce fichier peut porter un bloc `env` : la fenêtre se lit, le reste ne reste pas en mémoire."""
        self.regle("principal", env={"UNE_CLE": "à ne jamais retenir"}, apiKeyHelper="/x/cle.sh", autoCompactWindow=600_000)
        self.assertEqual(etat.fenetre("principal", "claude-opus-5-5"), 600_000)
        self.assertEqual(etat._REGLAGES["principal"][1], {"autoCompactWindow": 600_000})

    def test_un_compte_inconnu_prend_celle_du_compte_par_defaut(self):
        """Le premier des réglages, quel que soit son nom : une conversation d'un compte retiré se lit encore."""
        trois = {c: f"{self.tmp}/{c}" for c in ("alpha", "beta", "gamma")}
        with mock.patch.object(reglages, "PROFILS", trois), mock.patch.object(reglages, "COMPTE_CLAUDE", "alpha"):
            self.regle("alpha", autoCompactWindow=600_000)
            self.regle("gamma", autoCompactWindow=800_000)
            self.assertEqual([etat.fenetre(c, "claude-opus-5-5") for c in ("alpha", "beta", "gamma", "retire", None)],
                             [600_000, etat.FENETRE_AUTO, 800_000, 600_000, 600_000])  # fmt: skip
        etat._REGLAGES.clear()

    def test_le_resume_la_donne_avec_le_contexte(self):
        self.regle("principal", modelSettings={"claude-opus-5-5": {"autoCompactWindow": 1_000_000}})
        self.moi("Corrige.")
        self.agent("Fait.", lu=250_000, h1=1000)
        self.lignes[-1] = json.dumps({**json.loads(self.lignes[-1]), "message": {**json.loads(self.lignes[-1])["message"], "model": "claude-opus-5-5"}})
        dit = self.resume()
        self.assertEqual((dit["modele"], dit["fenetre"]), ("claude-opus-5-5", 1_000_000))
        self.assertGreaterEqual(dit["contexte"], 250_000)


class Presentation(Faux):
    """Le titre et la description d'une tâche, avant sa PR."""

    def test_ce_qui_est_declare_l_emporte(self):
        registre = {"titre": "Onglet retenu", "description": "La page rouvre l'onglet quitté.", "consigne": "Autre chose. Encore."}
        self.assertEqual(presentation.presenter(registre), ("Onglet retenu", "La page rouvre l'onglet quitté."))
        self.assertEqual(presentation.presenter({**registre, "description": None}), ("Onglet retenu", None))  # rien d'un autre texte

    def test_sinon_la_premiere_phrase_de_la_consigne(self):
        consigne = "Rouvrir la page sur l'onglet quitté, au lieu de l'accueil.\n\nDemande du propriétaire (hier), mot pour mot : « je veux mon onglet »."
        self.assertEqual(presentation.presenter({"consigne": consigne}), ("Rouvrir la page sur l'onglet quitté, au lieu de l'accueil", "« je veux mon onglet »."))

    def test_une_phrase_longue_se_coupe_a_une_articulation(self):
        titre, suite = presentation.titrer("Améliorer la page d'accueil de dev.example.org (la page des versions) : adresse native, dates collantes, terminal d'agents.")
        self.assertEqual(titre, "Améliorer la page d'accueil de dev.example.org (la page des versions)")
        self.assertTrue(suite.startswith("adresse native, dates"))
        self.assertLessEqual(len(presentation.titrer("mot " * 80)[0]), presentation.TITRE)
        self.assertEqual(presentation.titrer(None), (None, ""))
        # Une première ligne sans point : le paragraphe suivant (un départ rapide) n'est pas dans le titre.
        self.assertEqual(presentation.titrer("Corrige le bouton\n\nAvant d'écrire du code, propose-moi un plan."), ("Corrige le bouton", "Avant d'écrire du code, propose-moi un plan."))

    def test_sinon_le_premier_message_de_la_conversation(self):
        self.moi("Raccorde les fiches sous la recherche. Elles flottent.")
        self.ecrit()
        self.assertEqual(presentation.presenter({}, CHEMIN), ("Raccorde les fiches sous la recherche", "Elles flottent."))
        self.assertEqual(presentation.presenter({}, reglages.WT_PREFIXES[0] + "sans-journal"), (None, None))

    def test_la_partie_quoi_d_une_pr(self):
        corps = "## Quoi\r\n\r\n<!-- modèle -->La **fiche** s'accroche sous [la recherche](https://x).\r\n\r\n## Pourquoi\r\n\r\nElle flottait."
        self.assertEqual(presentation.extrait_pr(corps), "La fiche s'accroche sous la recherche.")
        self.assertEqual(presentation.extrait_pr("Une PR sans modèle."), "Une PR sans modèle.")
        self.assertIsNone(presentation.extrait_pr("## Quoi\n\n<!-- vide -->\n\n## Pourquoi\n\nx"))
        self.assertIsNone(presentation.extrait_pr(None))


class Reglage(Faux):
    """Le modèle et la réflexion : ce que dit la dernière réponse du journal."""

    def dit(self, vivante=True):
        vu = self.resume(vivante)
        return vu["modele"], vu["effort"], vu["contexte"]

    def reponse(self, modele, effort=None, **kw):
        self.agent("Fait.", **({"effort": effort} if effort else {}), **kw)
        entree = json.loads(self.lignes[-1])
        entree["message"]["model"] = modele
        self.lignes[-1] = json.dumps(entree)

    def test_ceux_de_la_derniere_reponse(self):
        self.reponse("claude-opus-5-5", "xhigh", lu=5000, h1=200)
        self.assertEqual(self.dit(), ("claude-opus-5-5", "xhigh", 5200))
        self.reponse("claude-fable-5-2", "max", lu=0, h1=6000)
        self.assertEqual(self.dit(vivante=False), ("claude-fable-5-2", "max", 6000))

    def test_un_sous_agent_ou_un_message_de_l_outil_n_en_disent_rien(self):
        self.reponse("claude-opus-5-5", "xhigh")
        self.reponse("claude-haiku-5-5", "low", isSidechain=True)
        self.reponse("<synthetic>", isApiErrorMessage=True)
        self.assertEqual(self.dit()[:2], ("claude-opus-5-5", "xhigh"))

    def test_inconnu_ou_absent(self):
        self.reponse("claude-opus-5-5", "enorme")
        self.assertEqual(self.dit()[1], None)
        self.entree("system", subtype="compact_boundary")
        self.assertEqual(self.dit()[2], None)  # résumée : plus rien de l'ancien contexte à relire


if __name__ == "__main__":
    unittest.main()
