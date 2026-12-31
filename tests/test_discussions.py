"""Une discussion : une conversation sans branche ni worktree, dont l'agent ne peut rien écrire.

Un vrai dépôt jetable et de vrais journaux (tests/test_contexte.py) ; ni agent, ni tmux, ni GitHub. Ce que chaque programme fait vraiment de ces
options a été essayé à la main, et se dit dans atboard/moteurs/lecture.py.

    python3 -m unittest tests.test_discussions
"""

import json
import os
import re
import subprocess
import time
import unittest
from unittest import mock

from atboard import conversations
from atboard.contexte import archives, fiche
from atboard.conversations import copie, transcription
from atboard.moteurs import antigravity, codex, declare, lecture, tour, vibe
from atboard.socle import connecteurs, depot, modules, reglages
from atboard.taches import depart, discussions, lancement, menage, registre, terminer, worktrees
from atboard.versions import chantiers as routes
from atboard.versions import contexte, echanges
from tests import test_contexte, test_page, test_taches


def demande(**autre):
    return tour.Demande(**{"dossier": "/projet/d", "texte": "- pourquoi ?", "autonomie": lecture.SEULE, **autre})


class Lecture(unittest.TestCase):
    """Les options qui empêchent chaque programme d'écrire ; aucune de celles qui l'y autorisent."""

    def test_codex_dans_son_bac_a_sable_reprise_comprise(self):
        cmd = codex.commande("codex", demande(fil="fil-1"))
        self.assertEqual(cmd[:5], ["codex", "exec", "--json", "--sandbox", "read-only"])
        self.assertIn("mcp_servers={}", cmd)  # ses connecteurs tournent hors du bac à sable
        self.assertLess(cmd.index("read-only"), cmd.index("resume"))
        self.assertFalse({"--approve-for-me", "--dangerously-bypass-approvals-and-sandbox"} & set(cmd))

    def test_vibe_n_a_que_ses_outils_de_lecture(self):
        cmd = vibe.commande("vibe", demande(sortie="/tmp/x"))
        self.assertEqual([cmd[k + 1] for k, x in enumerate(cmd) if x == "--enabled-tools"], ["read_file", "grep"])
        self.assertNotIn("--approval-policy", cmd)

    def test_antigravity_n_a_le_droit_que_de_lire(self):
        cmd = antigravity.commande("agy", demande())
        permis = json.loads(cmd[cmd.index("--settings") + 1])["permissions"]
        self.assertEqual(permis, {"allow": ["read_file(*)"], "deny": ["write_file(*)", "command(*)", "mcp(*)", "execute_url(*)"]})
        self.assertFalse({"--mode", "--dangerously-skip-permissions"} & set(cmd))

    def test_claude_n_a_aucun_outil_qui_ecrit_et_la_consigne_n_est_pas_prise_pour_un_outil(self):
        options = lecture.claude()
        self.assertEqual(options[options.index("--tools") + 1], "Read,Grep,Glob,AskUserQuestion")
        self.assertEqual((options[options.index("--disallowedTools") + 1], options[-1]), ("mcp__*", "--strict-mcp-config"))

    def test_chaque_fournisseur_dit_ce_que_cela_vaut(self):
        with mock.patch.object(lecture.comptes, "connecteur", lambda compte: compte):
            self.assertEqual({c: lecture.de(c)["tenue"] for c in ("claude", "chatgpt", "mistral", "gemini")},
                             {"claude": "essayee", "chatgpt": "essayee", "mistral": "annoncee", "gemini": "annoncee"})  # fmt: skip
            with mock.patch.dict(connecteurs.CONNECTEURS, {"mien": connecteurs.CONNECTEURS["claude"]}):
                self.assertIn("ne sait pas tenir", lecture.refus("mien"))
            self.assertEqual(lecture.refus("claude"), "")


class AvecDiscussion(test_contexte.AvecTache):
    """À côté d'une tâche, une discussion ouverte dans le dépôt principal."""

    def setUp(self):
        super().setUp()
        self.discussions = f"{self.main}/.claude/discussions"
        self.remplacer(reglages, "DISCUSSIONS", self.discussions)
        self.remplacer(reglages, "WT_RACINES", (f"{self.tmp}/wt", self.discussions))
        self.remplacer(reglages, "WT_PREFIXES", (f"{self.tmp}/wt/", self.discussions + "/"))
        self.d = discussions.ouvrir("d")
        registre.reg_write("d", {"nom": "d", "titre": "Le bon index", "discussion": True, "compte": "gem", "chemin": self.d})

    def dite(self, *paroles):
        self.chemin, ici = self.d, self.chemin
        self.parler("gem", *paroles)
        self.chemin = ici


class Dossier(AvecDiscussion):
    def test_elle_n_est_ni_un_worktree_ni_une_branche(self):
        self.assertEqual([w["nom"] for w in depot.worktrees()], ["t"])
        self.assertEqual([(d["nom"], d["branche"]) for d in depot.discussions()], [("d", None)])
        self.assertEqual(depot.dossiers(), {"t": self.chemin, "d": self.d})
        self.assertEqual((self.git("status", "--porcelain"), self.git("branch", "--list", "*d*")), ("", ""))
        self.assertEqual((echanges.task_path("d"), depot.place("d"), depot.place("neuve")), (self.d, self.d, f"{self.tmp}/wt/neuve"))
        self.assertEqual((depot.en_lecture(self.d), depot.en_lecture(self.chemin)), (True, False))
        self.assertEqual(worktrees.unique_name("d"), "d-2")  # une tâche ne prend pas son nom : elle écrirait dans son histoire

    def test_chaque_tour_y_est_en_lecture_quoi_que_le_compte_ait_le_droit_de_faire(self):
        lances = []
        self.remplacer(tour.systeme, "programme", lambda connecteur: f"/x/{connecteur}")
        self.remplacer(tour.systeme, "env_agent", lambda compte: {})
        self.remplacer(tour.subprocess, "Popen", lambda cmd, **k: lances.append((cmd, k["cwd"])))
        compte = mock.Mock(autonomie=connecteurs.TOTALE)
        self.remplacer(reglages, "COMPTES", {"gem": compte, "gpt": compte, "mien": compte})
        for nom, traducteur, chemin in (("gpt", codex, self.d), ("gem", antigravity, self.d), ("gpt", codex, self.chemin)):
            s = mock.Mock(compte=nom, traducteur=traducteur)
            s.conversation.chemin, s.conversation.suite = chemin, {"modele": "", "effort": "", "fil": "fil-1"}
            with mock.patch.object(tour.comptes, "connecteur", lambda compte: {"gpt": "chatgpt", "gem": "gemini"}[compte]):
                tour.Session.lancer(s, "écris a.txt", "/tmp/x", subprocess.DEVNULL)
        self.assertIn("read-only", lances[0][0])
        self.assertEqual([cwd for _, cwd in lances], [self.d, self.main, self.chemin])
        self.assertNotIn("--dangerously-skip-permissions", lances[1][0])
        self.assertIn("--dangerously-bypass-approvals-and-sandbox", lances[2][0])  # la tâche, elle, garde l'autonomie de son compte
        s = mock.Mock(compte="mien", traducteur=mock.Mock(spec=declare.Traducteur))
        s.conversation.chemin, s.conversation.suite = self.d, {"modele": "", "effort": "", "fil": None}
        with mock.patch.object(tour.lecture, "refus", lambda compte: "ne sait pas tenir"), self.assertRaisesRegex(OSError, "ne sait pas tenir"):
            tour.Session.lancer(s, "écris a.txt", "/tmp/x", subprocess.DEVNULL)
        self.assertEqual(len(lances), 3)

    def test_reprise_par_un_autre_compte_elle_reste_en_lecture(self):
        self.dite(("Pourquoi cet index ?", "Parce que."))
        dit = lancement.passer({"chemin": self.d, "nom": "d", "branche": None})
        self.assertTrue(dit.startswith("Tu reprends la discussion « d », nommée « Le bon index ». Tu es en lecture seule"))
        self.assertIn(self.main, dit)
        self.assertNotIn("<git>", dit)
        self.assertIn("Pourquoi cet index ?", dit)
        self.assertEqual(transcription.ATBOARD_AVANT.sub("", f"{dit}\n\nEt en mémoire ?"), "Et en mémoire ?")

    def test_reprise_par_claude_elle_garde_ses_options(self):
        parties = []
        for module, nom, valeur in ((lancement, "launch_hidden", lambda *a: parties.append(a)), (lancement, "tmux", mock.Mock()), (lancement.place, "faire", lambda nom: None), (lancement, "exiger_programme", lambda compte: None),
                                    (lancement.systeme, "exiger_compte", lambda compte: None), (lancement.comptes, "est_claude", lambda compte: True), (lancement, "avec_defaut", lambda *a: ("", "")),
                                    (lancement.niveaux, "signaler", mock.Mock()), (conversations, "journal", lambda chemin: ("principal", "x.jsonl", time.time_ns())),
                                    (lecture, "refus", lambda compte: ""), (reglages, "PROFILS", {"principal": f"{self.tmp}/principal"}), (reglages, "NOMS_COMPTES", {"principal": "Principal"})):  # fmt: skip
            self.remplacer(module, nom, valeur)
        rangee = f"{self.tmp}/principal/projects/{re.sub('[^A-Za-z0-9]', '-', self.d)}"
        os.makedirs(rangee)
        open(f"{rangee}/x.jsonl", "w", encoding="utf-8").close()
        self.dire(lancement.cmd_reprendre, "d", "--compte", "principal", "--consigne", "Et en mémoire ?")
        self.dire(lancement.cmd_reprendre, "t", "--compte", "principal", "--consigne", "Continue")
        (_, ou, cmd, _), (_, _, autre, _) = parties
        self.assertEqual((ou, cmd[1], cmd[2 : 2 + len(lecture.claude())], cmd[-1]), (self.d, "--continue", lecture.claude(), "Et en mémoire ?"))
        self.assertFalse(set(lecture.claude()[2:]) & set(autre))

    def test_archivee_elle_se_relit_et_son_dossier_s_en_va(self):
        self.dite(("Pourquoi cet index ?", "Parce que."))
        fiche.ajouter("d", "decision", "Un index par commit", fiche.LUI)
        code, dit = self.dire(terminer.cmd_terminer, "d")
        self.assertEqual((code, os.path.exists(self.d), registre.reg_read("d")), (0, False, {}))
        self.assertIn("archivée", dit)
        (finie,) = archives.lister()
        self.assertEqual({k: finie[k] for k in ("nom", "titre", "discussion", "pr")}, {"nom": "d", "titre": "Le bon index", "discussion": True, "pr": None})
        self.assertEqual([m["texte"] for m in copie.messages("d")], ["Pourquoi cet index ?", "Parce que."])
        self.assertTrue(os.path.isdir(self.chemin))

    def test_elle_reste_si_quelque_chose_s_y_perdrait(self):
        with open(f"{self.d}/note.md", "w", encoding="utf-8") as f:
            f.write("à moi")
        self.assertIn("devrait être vide", self.dire(terminer.cmd_terminer, "d")[1])
        os.unlink(f"{self.d}/note.md")
        with mock.patch.object(conversations, "fermer", lambda nom, attente=0: "occupee"):
            self.assertIn("travaille encore", self.dire(terminer.cmd_terminer, "d")[1])
        self.vivantes.add("d")
        self.assertIn("ferme-la d'abord", self.dire(terminer.cmd_terminer, "d")[1])
        self.assertTrue(os.path.isdir(self.d) and registre.reg_read("d"))

    def test_le_menage_archive_celles_qui_se_taisent(self):
        self.assertIn("d (discussion)", self.dire(menage.cmd_menage, "--oui")[1])
        self.dernier = time.time() - discussions.MUETTE - 60
        with mock.patch.object(reglages, "MENAGE_JOURS", 0):
            self.dire(menage.cmd_menage, "--oui")
        self.assertTrue(os.path.isdir(self.d))
        self.assertIn("d — discussion muette", self.dire(menage.cmd_menage)[1])
        self.assertTrue(os.path.isdir(self.d))  # à blanc
        self.dire(menage.cmd_menage, "--oui")
        self.assertEqual((os.path.isdir(self.d), [x["nom"] for x in archives.lister() if x["discussion"]]), (False, ["d"]))


class Ouvrir(test_taches.Dossiers):
    """`atboard discuter` : ni tmux, ni Claude, ni dépôt."""

    def setUp(self):
        super().setUp()
        self.d = f"{self.tmp}/discussions"
        for nom, valeur in (("CONTEXTES", f"{self.tmp}/contextes"), ("DISCUSSIONS", self.d), ("WT_RACINES", (f"{self.tmp}/wt", self.d)), ("WT_PREFIXES", (f"{self.tmp}/wt/", f"{self.d}/"))):
            self.remplacer(reglages, nom, valeur)
        self.nait = False  # aucun worktree

    def discuter(self, *argv):
        return self.tache("--discussion", *argv)

    def test_ni_worktree_ni_branche_et_des_outils_de_lecture(self):
        self.discuter("--titre", "Le bon index", "--nom", "index", "- Pourquoi cet index ?")
        nom, cmd, compte = self.lancees[0]
        self.assertEqual((nom, compte, os.listdir(f"{self.tmp}/wt"), os.listdir(self.d)), ("index", "principal", [], ["index"]))
        self.assertEqual(cmd[1 : 1 + len(lecture.claude())], lecture.claude())
        self.assertEqual(transcription.ATBOARD_AVANT.sub("", transcription.ATBOARD_APRES.sub("", cmd[-1])), "- Pourquoi cet index ?")
        self.assertIn("(Discussion « index », ouverte par", cmd[-1])
        self.assertIn(reglages.MAIN, cmd[-1])
        self.assertEqual({k: registre.reg_read("index").get(k) for k in ("titre", "discussion", "compte")}, {"titre": "Le bon index", "discussion": True, "compte": "principal"})
        self.assertEqual((self.annonces, depart.pris()), ([], set()))  # elle ne livrera rien : Discord n'en dit rien

    def test_un_compte_qu_on_ne_sait_pas_tenir_n_en_ouvre_pas(self):
        with mock.patch.object(lecture, "refus", lambda compte: "Atboard ne sait pas tenir cet agent en lecture seule"), self.assertRaises(SystemExit):
            self.discuter("--nom", "index", "Pourquoi cet index ?")
        self.assertEqual((self.lancees, os.path.exists(self.d), registre.reg_read("index")), ([], False, {}))
        self.assertIn("✗ Discussion « index » non lancée", self.annonces[0])
        self.assertIn("ne sait pas tenir", depart.constater("index")["erreur"])

    def test_un_depart_manque_ne_laisse_pas_de_dossier(self):
        self.morte, self.ecran = "1", "Invalid API key · Please run /login\n"
        with self.assertRaises(SystemExit):
            self.discuter("--nom", "index", "Pourquoi cet index ?")
        self.assertEqual(depart.constater("index")["erreur"], "la session s'est arrêtée (Invalid API key · Please run /login)")
        self.assertEqual((os.listdir(self.d), registre.reg_read("index")), ([], {}))


class Routes(AvecDiscussion, test_page.AvecService):
    def setUp(self):
        AvecDiscussion.setUp(self)
        gardes, lancer = self.tmp, echanges.launch_task  # l'autre `setUp` prend ces noms pour les siens
        test_page.AvecService.setUp(self)
        self.tmp, self.lancer_tache = gardes, lancer
        self.addCleanup(modules._branches["donnees"].clear)
        for module in (routes, contexte):
            self.addCleanup(modules.oublier_routes, module.ICI)
            module.brancher()

    def test_la_page_la_recoit_comme_une_branche_qui_n_aurait_que_sa_tache(self):
        self.dite(("Pourquoi cet index ?", "Parce que."))
        donnees = {}
        modules.appeler("donnees", donnees)
        (d,) = donnees["discussions"]["ouvertes"]
        self.assertEqual((d["nom"], d["discussion"], d["tache"]["nom"], d["tache"]["titre"], d["tache"]["session"]), ("discussion/d", True, "d", "Le bon index", False))
        self.assertTrue(d["compte"] and d["compte"] == d["tache"]["compte"])  # la marque de l'agent, sur sa fiche
        self.assertEqual(set(donnees["discussions"]["lecture"]["gem"]), {"tenue", "dit"})
        self.assertEqual(self.ask("GET", "contexte/fiche/d")[1]["constats"], [])

    def test_ce_que_la_saisie_ajoute_a_une_tache(self):
        self.assertEqual(self.post("tache", {"consigne": "Pourquoi cet index ?", "compte": "gem"}), 202)
        self.assertEqual(echanges.en_plus({"discuter": "oui", "points": "x", "chantier": None}), {})
        plein = {"discuter": True, "chantier": "Refonte", "points": [{"genre": "decision", "texte": "Un index par commit"}]}
        self.assertEqual(echanges.en_plus(plein), {"discussion": True, "chantier": "Refonte", "points": plein["points"]})

    def test_ce_qui_ne_peut_pas_partir_se_dit_avant(self):
        partis = []
        self.remplacer(echanges.lancer, "in_unit", lambda *a, **k: partis.append(a))
        self.remplacer(echanges.systeme, "pret", lambda compte: True)
        self.remplacer(echanges.nommer, "nommer", lambda *a: "Le tri")
        for plus, dit in (({"chantier": "x"}, "nom de chantier"), ({"points": [{"genre": "autre", "texte": "Un point"}]}, "illisible"), ({"points": [{"genre": "decision", "texte": ""}]}, "phrase"), ({"points": ["x"]}, "illisible")):
            self.assertIn(dit, self.lancer_tache("Corrige le tri de la liste", "gem", **plus)[1])
        with mock.patch.object(discussions, "refus", lambda compte: "ne sait pas tenir"):
            self.assertEqual(self.lancer_tache("Pourquoi ce tri ?", "gem", discussion=True), (None, "ne sait pas tenir"))
            self.assertEqual(echanges.passer_la_main("d", self.d, "gem"), "ne sait pas tenir")
            self.assertIsNone(echanges.passer_la_main("t", self.chemin, "gem"))
        self.assertEqual((partis, depart.pris()), ([], set()))
        self.assertIsNone(self.lancer_tache("Pourquoi ce tri ?", "gem", discussion=True, chantier="Refonte", points=[{"genre": "decision", "texte": " Un  index "}])[1])
        self.assertEqual(partis[0][-5:], ("--discussion", "--chantier=Refonte", '--fiche=[{"genre": "decision", "texte": "Un index"}]', "--", "Pourquoi ce tri ?"))


class Brouillons(test_taches.Dossiers):
    def test_un_brouillon_garde_son_chantier_et_ceux_d_avant_ne_bougent_pas(self):
        ident, garder = "a" * 16, conversations.brouillons.enregistrer
        fiche_ = {"id": ident, "version": 0, "texte": "Corrige le tri", "compte": "principal"}
        version = garder(fiche_)[0]["version"]
        self.assertFalse({"chantier", "discuter", "points"} & set(conversations.brouillons.lister()[0]))
        self.assertEqual(garder({**fiche_, "version": version - 1, "chantier": "", "points": []})[1], None)  # le même texte, d'une version perdue
        plus = {"chantier": "Refonte", "discuter": True, "points": [{"genre": "decision", "texte": "Un index", "autre": 1}, "x"]}
        version = garder({**fiche_, "version": version, **plus})[0]["version"]
        lu = conversations.brouillons.lister()[0]
        self.assertEqual((lu["chantier"], lu["discuter"], lu["points"]), ("Refonte", True, [{"genre": "decision", "texte": "Un index"}]))
        self.assertEqual(garder({**fiche_, "version": 1})[1], "modifié ailleurs")


if __name__ == "__main__":
    unittest.main()
