"""Ce qui se croise : une discussion et ses sous-agents, le compte qu'on lui propose, ce qu'un agent a reçu d'un chantier et des notes épinglées,
et la longueur de ce que l'outil ajoute à une consigne.

    python3 -m unittest tests.test_ensemble
"""

import json
import re
import time
from types import SimpleNamespace

from atboard.chantiers import registre as chantiers
from atboard.chantiers import transmettre
from atboard.contexte import fiche, passation
from atboard.conversations import etat
from atboard.moteurs import antigravity, choix, codex, ecriture, faits, lecture, vibe
from atboard.moteurs import quotas as moteur
from atboard.seuils import quota
from atboard.socle import depot, modules, reglages, systeme
from atboard.taches import discussions, lancement, registre
from atboard.versions import contexte, quotas
from tests import test_discussions, test_page
from tests.test_choix import OPUS, lu
from tests.test_discussions import demande

NOTES = "<notes>\nNotes du projet que le propriétaire a épinglées.\nLe code se lit en français.\n</notes>"


class SousAgents(test_discussions.AvecDiscussion):
    def test_aucun_programme_ne_leur_donne_plus_qu_a_leur_agent(self):
        """Claude et Vibe n'ont plus de quoi en lancer ; ceux de Codex et d'Antigravity gardent les limites de la conversation (moteurs/lecture.py)."""
        self.assertFalse({"Agent", "Task", "Skill", "Bash", "Write", "Edit"} & set(lecture.OUTILS_CLAUDE))
        cmd = vibe.commande("vibe", demande())
        self.assertEqual([cmd[k + 1] for k, x in enumerate(cmd) if x == "--enabled-tools"], ["read_file", "grep"])
        cmd = codex.commande("codex", demande())
        self.assertFalse([x for x in cmd if "agent" in x or "danger" in x])  # rien ne desserre ce dont ils héritent
        cmd = antigravity.commande("agy", demande())
        droits = json.loads(cmd[cmd.index("--settings") + 1])["permissions"]
        self.assertEqual(droits["allow"], ["read_file(*)"])
        self.assertLessEqual({"write_file(*)", "command(*)", "mcp(*)", "execute_url(*)"}, set(droits["deny"]))

    def test_leurs_lignes_se_lisent_comme_dans_une_tache(self):
        self.remplacer(etat, "_RESUMES", {})
        self.remplacer(systeme, "statut_session", lambda *a, **k: "travaille")
        self.remplacer(systeme, "session_ouverte", lambda *a, **k: {"startedAt": (time.time() - 60) * 1000})
        vus = []
        for chemin in (self.d, self.chemin):
            c = ecriture.Conversation("mis", chemin)
            c.demande("Vas-y")
            un = faits.SousAgent("a1", "Cherche le cap", "explore", "travaille")
            for fait in (faits.Texte("Je le lance."), un, un._replace(etat="fini", resultat="Deux endroits.", duree=65)):
                c.ranger(fait)
            vue = etat.lire(chemin, True)
            vus.append(([(s["nom"], s["etat"], s["resultat"], s["duree"]) for s in vue["lot"]], [m["texte"] for m in etat.lire_sous_agent(chemin, "a1", True)["messages"]]))
        self.assertEqual(vus[0], ([("Cherche le cap", "fini", "Deux endroits.", 65)], ["Cherche le cap", "Deux endroits."]))
        self.assertEqual(vus[0], vus[1])


class PasserLaMain(test_discussions.AvecDiscussion):
    """« Passer la main à… » : à une discussion, jamais un compte qu'on ne sait pas tenir en lecture seule."""

    def setUp(self):
        super().setUp()
        self.lus = {"gem": lu(95), "mien": lu(2), "mis": lu(20)}
        for module, nom, valeur in ((choix.comptes, "tous", lambda: ["gem", "mien", "mis"]), (choix.comptes, "connecteur", lambda c: {"gem": "gemini", "mis": "mistral"}.get(c, "claude")),
                                    (choix.comptes, "defaut", lambda c: {"modele": ""}), (choix.comptes, "modeles", lambda c: []), (choix.comptes, "nom", str.capitalize),
                                    (choix.systeme, "pret", lambda c: True), (lecture, "refus", lambda c: "ne sait pas tenir" if c == "mien" else "")):  # fmt: skip
            self.remplacer(module, nom, valeur)

    def test_la_page_propose_celui_qui_la_garantit(self):
        self.assertEqual(choix.proposer("gem", self.lus)["compte"], "mien")
        self.assertEqual(choix.proposer("gem", self.lus, lecture=True)["compte"], "mis")
        vues = quotas.propositions(self.lus, {})
        self.assertEqual({g: x["gem"]["compte"] for g, x in vues.items()}, {"": "mien", "reponse": "mien", "commit": "mien", "pr": "mien", "discussion": "mis"})
        self.assertEqual([quotas.d_une_tache(self.lus, None, "gem", depot.en_lecture(c))["autre"] for c in (self.d, self.chemin)], ["mis", "mien"])
        self.assertIsNone(choix.proposer("gem", {**self.lus, "mis": lu(90)}, lecture=True))  # personne : rien ne se propose

    def test_le_message_du_telephone_aussi(self):
        dits, vue = [], {"compte": "gem", "modele": OPUS, "etat": "travaille", "detail": None}
        for module, nom, valeur in ((systeme, "processes", lambda: ([], False)), (systeme, "session_alive", lambda chemin, procs=None: chemin == self.d), (quota, "conversations", SimpleNamespace(resume=lambda chemin, vivante: vue)),
                                    (reglages, "QUOTAS", f"{self.tmp}/quotas.json"), (moteur, "claude_quota", lambda compte: None), (moteur, "relever", lambda *a, **k: None), (moteur, "quotas", lambda: self.lus),
                                    (quota.niveaux, "signaler", lambda genre, texte: dits.append(texte))):  # fmt: skip
            self.remplacer(module, nom, valeur)
        self.assertEqual(quota.au_travail(), {"gem": [("d", OPUS)]})
        quota.verifier()
        (dit,) = dits
        self.assertIn("[Le bon index]", dit)
        self.assertTrue("Mis " in dit and "Mien" not in dit, dit)


class CeQueSaitUnAgent(test_discussions.AvecDiscussion, test_page.AvecService):
    """« Ce que cet agent sait » : le chantier et les notes épinglées y sont, dans ce qu'il a reçu comme dans ce que recevrait un autre."""

    def setUp(self):
        test_discussions.AvecDiscussion.setUp(self)
        gardes = self.tmp  # l'autre `setUp` prend ce nom pour le sien
        test_page.AvecService.setUp(self)
        self.tmp = gardes
        self.addCleanup(modules.oublier_routes, contexte.ICI)
        self.addCleanup(modules._branches["donnees"].clear)
        contexte.brancher()
        self.remplacer(lancement.epingles, "texte", lambda: NOTES)
        c = chantiers.ouvrir("Refonte de la recherche")
        fiche.ajouter(chantiers.cle(c["id"]), "objectif", "Trouver en une frappe", fiche.LUI)
        for nom in ("t", "d"):
            chantiers.rattacher(nom, c["id"])

    def test_dans_une_tache_et_dans_une_discussion(self):
        with open(f"{self.main}/CLAUDE.md", "w", encoding="utf-8") as f:
            f.write("Parle français.\n")
        self.git("add", "CLAUDE.md")
        self.git("commit", "-qm", "Les règles")
        self.remplacer(reglages, "REGLES", ["CLAUDE.md"])
        for nom, chemin, accueil in (("t", self.chemin, lancement.accueil("t", "gem")), ("d", self.d, discussions.accueil("d", "gem"))):
            recu = "\n".join((f"Pourquoi ce tri ?\n\n{accueil}", NOTES, transmettre.bloc(nom)))
            ici, self.chemin = self.chemin, chemin
            self.parler("gem", (recu, "Parce que."))
            self.chemin = ici
            code, vu = self.ask("GET", f"contexte/transmis/{nom}/mis")
            self.assertEqual(code, 200)
            self.assertEqual(vu["recu"]["texte"], recu)
            for texte in (vu["texte"], vu["recu"]["texte"]):
                for bloc in ("Tu travailles pour le chantier « Refonte de la recherche »", "Trouver en une frappe", "Le code se lit en français."):
                    self.assertEqual(texte.count(bloc), 1, (nom, bloc))
            self.assertIn("Lis d'abord CLAUDE.md", vu["texte"])  # Mistral ne lit pas ces règles de lui-même
        self.assertEqual([x["texte"] for x in vu["regles"]], ["Parle français."])  # une discussion : celles de la branche principale


class Depart(test_discussions.AvecDiscussion):
    """Ce que l'outil ajoute à une consigne se paie à chaque tâche : court, et chaque règle une seule fois."""

    def textes(self):
        c = chantiers.ouvrir("Refonte de la recherche")
        chantiers.rattacher("t", c["id"])
        fiche.ajouter(chantiers.cle(c["id"]), "objectif", "Trouver en une frappe", fiche.LUI)
        fiche.ajouter("t", "decision", "Un index par commit", fiche.LUI)
        self.remplacer(lancement.epingles, "texte", lambda: NOTES)
        self.remplacer(lancement, "commande", lambda: "atboard")
        ajoute = (NOTES, transmettre.bloc("t"), passation.au_depart("t"))
        return {"tâche": "\n".join((lancement.accueil("t", "gem", "Le tri"), *ajoute)), "discussion": "\n".join((discussions.accueil("t", "gem"), *ajoute))}

    def test_court_et_sans_redite(self):
        registre.reg_write("t", {"nom": "t", "titre": "Le tri"})
        textes = self.textes()
        self.assertLess(len(textes["tâche"]), 3000)
        self.assertLess(len(textes["discussion"]), 1900)
        for quoi, texte in textes.items():
            phrases = [p.strip() for p in re.split(r"(?<=[.!?])\s+|\n", texte) if len(p.strip()) > 20]
            self.assertEqual(len(phrases), len(set(phrases)), quoi)
        for regle in ("jamais sur ", "Une PR en brouillon le reste", "remets-la en brouillon", "noter <genre>", "fusionne, jamais toi", "la suite entière", "Lis d'abord", "passent avant celles-ci", "ta part"):
            self.assertEqual(textes["tâche"].count(regle), 1, regle)
        for regle in ("lecture seule", "Lis d'abord", "passent avant celles-ci", "ta part"):
            self.assertEqual(textes["discussion"].count(regle), 1, regle)
