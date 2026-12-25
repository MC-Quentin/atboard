"""Lancer une tâche, écrire à l'agent, lire sa conversation, la fermer.

    python3 -m unittest discover -s tests -t .
"""

import json
import os
import subprocess
import tempfile
import time
import unittest
from unittest import mock

from atboard.conversations import etat
from atboard.pr import github, regles, rendu
from atboard.socle import commun, reglages, systeme
from atboard.taches import depart, lancement, nommer, registre
from atboard.versions import cartes, echanges, fusion, lancer
from tests.aides import TETE, pr


class Commandes(unittest.TestCase):
    def test_une_attente_trop_longue_le_dit(self):
        with mock.patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired("x", 90)):
            self.assertIn("toujours en cours", lancer.in_unit("u", "reprendre", "x", wait=True))

    def test_la_consigne_arrive_entiere(self):
        done = mock.Mock(returncode=0, stderr="")
        consigne = "- corrige `${layer.id}` et $HOME\n" + "é" * 11900
        with mock.patch.object(subprocess, "run", return_value=done) as run:
            self.assertIsNone(lancer.in_unit("u", "tache", "--", consigne))
        self.assertEqual(run.call_args[0][0][-2:], ["--", consigne.replace("$", "$$")])

    def test_la_commande_part_avec_ce_que_disent_les_reglages(self):
        """La tranche des agents, le dossier personnel, la commande : ceux de l'installation, rien d'écrit ici."""
        done = mock.Mock(returncode=0, stderr="", stdout="")
        with mock.patch.object(subprocess, "run", return_value=done) as run, mock.patch.object(reglages, "DOMICILE", "/home/outil"):
            self.assertIsNone(lancer.in_unit("u", "clore", "x"))
            cmd = run.call_args[0][0]
            self.assertEqual(cmd[:2] + cmd[cmd.index(reglages.ATBOARD):], ["systemd-run", "--unit=u", reglages.ATBOARD, "clore", "x"])
            self.assertTrue({f"--slice={reglages.SLICE}", "--setenv=HOME=/home/outil"} <= set(cmd))
            self.assertEqual(lancer.run_atboard("relire", "7")[0], 0)
            self.assertEqual((run.call_args[0][0], run.call_args[1]["env"]["HOME"], run.call_args[1]["cwd"]), ([reglages.ATBOARD, "relire", "7"], "/home/outil", reglages.MAIN))


class Conversations(unittest.TestCase):
    """Écrire à l'agent, lire sa conversation, la fermer après la fusion. conversations/ est remplacé par un faux."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.prefix = tmp.name + "/"
        os.mkdir(self.prefix + "route")
        self.faux = mock.Mock()
        self.faux.envoyer.return_value = self.faux.regler.return_value = self.faux.commander.return_value = None
        self.faux.commande_de.return_value = None
        self.faux.journal.return_value = ("principal", "/f", 1, 1)
        self.faux.joignable.return_value = False
        self.faux.libre.return_value = True
        self.faux.propre.side_effect = str.strip
        self.faux.rapatrier.return_value = None
        self.faux.brouillons.reconnaitre.side_effect = lambda marque, texte, noms: "" if marque == "--x" else marque
        self.faux.brouillons.marque.side_effect = lambda b: f"{b['id']}:{b['version']}"
        self.faux.titrer.side_effect = lambda texte: (texte, "")
        self.faux.chemins_joints.side_effect = lambda place, noms: ([f"/b/{n}" for n in noms], None)
        self.procs, self.units, self.logs, self.effaces = [], [], [], []
        self.depart = self.deja = None
        self.nom = ""  # ce que rend le modèle qui nomme les tâches
        for module, name, value in (
            (echanges, "conversations", self.faux), (cartes, "conversations", self.faux), (reglages, "WT_PREFIXES", (self.prefix,)),
            (systeme, "processes", lambda: (self.procs, False)), (commun, "dire", self.logs.append),
            (lancer, "in_unit", lambda unit, *args, wait=False: self.units.append((unit.rsplit("-", 1)[0], *args, wait))),
            (cartes, "task_worktrees", lambda: [("route", self.prefix + "route", "tache/route")]),
            (lancement, "reserver", lambda base, cle="", brouillon="": base), (depart, "constater", lambda name: self.depart), (depart, "deja", lambda cle: self.deja),
            (depart, "effacer", lambda name: self.effaces.append(name)), (nommer, "nommer", lambda consigne, compte: self.nom),
            (nommer, "conversations", self.faux),
        ):  # fmt: skip
            patch = mock.patch.object(module, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def vivante(self):
        self.procs.append((self.prefix + "route/app", "principal", ["claude"]))

    def test_session_vivante_le_message_y_va(self):
        self.vivante()
        self.assertEqual(echanges.write_to_task("route", "  corrige R1 "), ("envoye", None))
        self.faux.envoyer.assert_called_once_with("route", "corrige R1")
        self.faux.envoyer.return_value = "l'agent attend une réponse dans l'app Claude"
        self.assertEqual(echanges.write_to_task("route", "x"), (None, "l'agent attend une réponse dans l'app Claude"))
        self.assertEqual(echanges.write_to_task("route", "")[0], None)
        self.assertEqual(self.units, [])

    def test_session_arretee_elle_se_rouvre(self):
        self.assertEqual(echanges.write_to_task("route", "corrige"), ("reprise", None))
        self.assertEqual(echanges.write_to_task("route", ""), ("reprise", None))
        self.assertEqual(self.units, [("atboard-reprise-route", "reprendre", "route", "--consigne=corrige", True),
                                      ("atboard-reprise-route", "reprendre", "route", True)])  # fmt: skip
        self.faux.envoyer.assert_not_called()

    def test_les_unites_portent_le_prefixe_de_l_installation(self):
        self.faux.joignable.return_value = True
        with mock.patch.object(reglages, "PREFIXE", "autre"), mock.patch.object(lancement, "conversations", self.faux):
            echanges.write_to_task("route", "corrige")
            echanges.launch_task("corrige la page", reglages.COMPTE_DEFAUT)
            self.procs.append((self.prefix + "route", reglages.COMPTE_DEFAUT, ["claude"]))
            echanges.close_conversation({"number": 7, "headRefName": "tache/route", "isCrossRepository": False})
        self.assertEqual([u[0] for u in self.units], ["autre-reprise-route", "autre-lance-corrige-la-page", "autre-clore-route"])

    def test_le_message_part_avec_son_modele_et_sa_reflexion(self):
        self.assertEqual(echanges.write_to_task("route", "go", "fable", "max"), ("reprise", None))
        self.assertEqual(self.units, [("atboard-reprise-route", "reprendre", "route", "--modele=fable", "--effort=max", "--consigne=go", True)])
        self.vivante()
        self.assertEqual(echanges.write_to_task("route", "go", "", "max"), ("envoye", None))
        self.faux.regler.assert_called_once_with("route", None, "max")
        self.assertEqual(echanges.write_to_task("route", "", "opus"), ("regle", None))
        self.assertEqual(self.faux.envoyer.call_count, 1)
        self.faux.regler.return_value = "pas changés"
        self.assertEqual(echanges.write_to_task("route", "go", "opus"), ("non_regle", "pas changés"))  # pas de message sous l'ancien modèle
        self.faux.libre.return_value = False  # un dialogue ouvert : le message non plus ne passerait pas
        self.assertEqual(echanges.write_to_task("route", "go", "opus"), (None, "pas changés"))
        self.assertEqual(echanges.write_to_task("route", "", "opus"), (None, "pas changés"))
        self.assertEqual(self.faux.envoyer.call_count, 1)

    def test_seulement_ce_que_le_compte_accepte(self):
        self.faux.journal.return_value = ("second", "/f", 1, 1)
        self.assertEqual(echanges.write_to_task("route", "go", "fable"), (None, "Second n'a pas ce modèle"))
        self.assertEqual(echanges.write_to_task("route", "go", "opus", "énorme"), (None, "réflexion inconnue"))
        self.assertEqual(echanges.launch_task("corrige la page", "second", "", "fable"), (None, "Second n'a pas ce modèle"))
        with mock.patch.dict(reglages.NOMS_COMPTES, {"second": "Compte B"}):  # le nom que l'installation lui donne
            self.assertEqual(echanges.launch_task("corrige la page", "second", "", "fable"), (None, "Compte B n'a pas ce modèle"))
        self.assertEqual(self.units, [])

    def test_sans_compte_connu_c_est_celui_par_defaut_de_l_installation(self):
        self.faux.journal.return_value = None  # pas encore de journal, et une fiche sans compte
        with mock.patch.object(registre, "reg_read", return_value={}):
            self.assertEqual(echanges.write_to_task("route", "go", "fable"), ("reprise", None))  # le premier compte a ce modèle
            with mock.patch.object(reglages, "COMPTE_DEFAUT", "second"):
                self.assertEqual(echanges.write_to_task("route", "go", "fable"), (None, "Second n'a pas ce modèle"))
        self.assertEqual(len(self.units), 1)

    def test_lancer_une_tache_rend_son_nom(self):
        consigne = "corrige la page"
        with mock.patch.object(lancement, "conversations", self.faux):
            self.assertEqual(echanges.launch_task(consigne, "principal", " Page \n du jour ", "fable", "max", ["a.csv"], "cle", "b1:3"), ({"tache": "page-du-jour", "titre": "Page du jour"}, None))
            self.assertEqual(echanges.launch_task(consigne, "second", brouillon="--x", livraison=True), ({"tache": "corrige-la-page", "titre": consigne}, None))
            self.assertEqual([u[1:-1] for u in self.units], [
                ("tache", "--reserve", "--nom=page-du-jour", "--compte", "principal", "--modele=fable", "--effort=max", "--titre=Page du jour", "--joindre=/b/a.csv", "--brouillon=b1:3", "--", consigne),
                ("tache", "--reserve", "--nom=corrige-la-page", "--compte", "second", "--livraison", "--", consigne)])  # fmt: skip
            self.faux.chemins_joints.assert_called_with(self.faux.BROUILLON, ())
            self.deja = "page-du-jour"  # la réponse s'était perdue : le même envoi ne lance rien de plus
            self.faux.chemins_joints.side_effect = lambda place, noms: (None, "« a.csv » n'est plus là")  # la tâche l'a déjà emporté
            self.assertEqual(echanges.launch_task(consigne, "principal", "Page du jour", fichiers=["a.csv"], cle="cle")[0]["tache"], "page-du-jour")
            self.assertEqual(len(self.units), 2)
            self.faux.brouillons.envoyes.assert_called_once_with("cle")
            with mock.patch.object(depart, "lire", lambda name: {"etat": "demarre"}):  # pas encore là : son brouillon reste, au cas où
                echanges.launch_task(consigne, "principal", cle="cle")
            self.faux.brouillons.envoyes.assert_called_once()
            self.deja = None
            self.faux.chemins_joints.side_effect = lambda place, noms: ([], None)
            with mock.patch.object(lancer, "in_unit", return_value="refusé"):
                self.assertEqual(echanges.launch_task(consigne, "principal"), (None, "refusé"))
            self.assertEqual(self.effaces, ["corrige-la-page"])  # rien n'est parti : aucun départ à suivre
            self.nom = "Tri de la liste"  # la page l'attend, et le donne à `atboard tache`, qui n'en cherche pas un autre
            self.assertEqual(echanges.launch_task(consigne, "second"), ({"tache": "tri-de-la-liste", "titre": "Tri de la liste"}, None))
            self.assertIn("--titre=Tri de la liste", self.units[-1])
            self.assertEqual(echanges.launch_task(consigne, "second", "Le mien")[0]["titre"], "Le mien")
            self.nom = ""
            self.assertIsNone(echanges.launch_task("é" * 12000, "principal")[1])
            self.assertIn("12 000", echanges.launch_task("é" * 12001, "principal")[1])
            self.assertIn("titre", echanges.launch_task(consigne, "second", "x" * 91)[1])
            self.faux.chemins_joints.side_effect = lambda place, noms: (None, "« a.csv » n'est plus là")
            self.assertEqual(echanges.launch_task(consigne, "principal", fichiers=["a.csv"]), (None, "« a.csv » n'est plus là"))

    def test_une_tache_qui_demarre(self):
        self.depart = {"etat": "demarre", "etape": "dependances", "t": int(time.time())}
        vu = echanges.read_conversation("route")
        self.assertEqual((vu["etat"], vu["etape"], vu["messages"], vu["tache"]), ("demarre", "dependances", [], "route"))
        self.faux.lire.assert_not_called()
        self.assertEqual(echanges.write_to_task("route", "vite"), (None, depart.EN_ROUTE))  # la « reprendre » la tuerait
        self.assertEqual(self.units, [])
        self.depart = {"etat": "echec", "erreur": "session fermée", "worktree": True, "t": 1}
        self.assertEqual(echanges.read_conversation("route")["erreur"], "session fermée")
        self.assertEqual(echanges.write_to_task("route", "vite"), ("reprise", None))

    def test_un_brouillon_qui_part_quitte_la_liste(self):
        a, b = {"id": "a", "version": 2}, {"id": "b", "version": 1}
        self.faux.brouillons.lister.return_value = [a, b]
        with mock.patch.object(depart, "brouillons_partis", lambda: {"a:2"}):
            self.assertEqual(echanges.drafts(), [b])
        with mock.patch.object(depart, "brouillons_partis", set), mock.patch.object(depart, "deja", lambda cle: "route" if cle == "envoi" else None):
            self.faux.brouillons.lister.return_value = [{**a, "cle": "envoi"}, b]
            self.assertEqual(echanges.drafts(), [b])  # sa tâche est partie, la réponse s'était perdue
            self.faux.brouillons.lister.return_value = [a, b]
            self.faux.brouillons.enregistrer.return_value = ({"version": 5}, None)
            self.assertEqual(echanges.save_draft({"texte": "corrige", "cle": "envoi"}), ({"partie": "route", "titre": "corrige"}, None))
            self.faux.brouillons.enregistrer.assert_not_called()  # il ne revient pas dans la liste
            self.assertEqual(echanges.save_draft({"texte": "corrige", "cle": ""}), ({"version": 5}, None))
        with mock.patch.object(depart, "brouillons_partis", lambda: {"a:1"}):  # retouché ailleurs pendant le départ : il se voit
            self.assertEqual(echanges.drafts(), [a, b])

    def test_refus(self):
        for name in ("inconnue", "../route", "", None):
            self.assertEqual(echanges.write_to_task(name, "x"), (None, "tâche inconnue"))
        self.assertIn("12 000", echanges.write_to_task("route", "x" * 12001)[1])
        self.assertEqual(echanges.write_to_task("route", "é" * 12000)[0], "reprise")

    def test_les_fichiers_joints_partent_dans_le_message(self):
        self.vivante()
        self.faux.avec_jointes.return_value = ("regarde\n\nImages jointes : /j/a.jpg", None)
        self.assertEqual(echanges.write_to_task("route", " regarde ", fichiers=["a.jpg"]), ("envoye", None))
        self.faux.avec_jointes.assert_called_once_with("route", "regarde", ["a.jpg"])
        self.faux.envoyer.assert_called_once_with("route", "regarde\n\nImages jointes : /j/a.jpg")
        self.faux.commande_de.assert_not_called()  # un message avec image n'est jamais une commande
        self.faux.rapatrier.assert_called_once_with("route", ["a.jpg"])  # préparé dans « + Tâche », il était encore en brouillon
        self.faux.avec_jointes.return_value = (None, "image absente")
        self.assertEqual(echanges.write_to_task("route", "", fichiers=["b.jpg"]), (None, "image absente"))

    def test_une_commande_connue_se_tape_dans_la_session_vivante(self):
        self.faux.commande_de.return_value = "/compact garde le plan"
        self.assertEqual(echanges.write_to_task("route", "/compact garde le plan"), ("reprise", None))  # arrêtée : rien à taper
        self.faux.commander.assert_not_called()
        self.vivante()
        self.assertEqual(echanges.write_to_task("route", "/compact garde le plan"), ("envoye", None))
        self.faux.commander.assert_called_once_with("route", "/compact garde le plan")
        self.faux.envoyer.assert_not_called()
        self.faux.commander.return_value = "pas partie"
        self.assertEqual(echanges.write_to_task("route", "/compact"), (None, "pas partie"))

    def test_les_commandes_d_une_session_vivante_et_joignable(self):
        self.faux.commandes.return_value = [{"nom": "compact", "description": "Résumer la conversation"}]
        self.assertEqual(echanges.task_commands("route"), [])  # arrêtée
        self.vivante()
        self.assertEqual(echanges.task_commands("route"), [])  # vivante, hors de portée de la page
        self.faux.joignable.return_value = True
        self.assertEqual(echanges.task_commands("route"), self.faux.commandes.return_value)
        self.faux.commandes.assert_called_once_with(self.prefix + "route")
        self.assertEqual(echanges.task_commands("inconnue"), [])

    def test_un_journal_illisible_ne_prive_que_sa_carte(self):
        self.faux.situation.side_effect = KeyError("mot du propriétaire")
        self.assertIsNone(cartes.conversation_of("route", self.prefix + "route", True))
        self.assertEqual(self.logs, ["conversation de route : KeyError"])
        self.faux.situation.side_effect = None
        self.faux.situation.return_value = {"etat": "attend"}
        self.assertEqual(cartes.conversation_of("route", "x", True), {"etat": "attend", "joignable": False})

    def test_une_session_mise_en_veille_garde_sa_question(self):
        dit = {"etat": "arretee", "dernier": 1_767_600_000, "question": "On y va ?"}  # 2026-01-05T08:00:00Z
        for veille, attendu in (("2026-01-05T20:00:00Z", (True, "On y va ?")), ("2026-01-04T20:00:00Z", (False, None)), (None, (False, None))):  # rouverte depuis, puis fermée
            with mock.patch.object(etat, "resume", lambda *_: dit):
                vu = etat.situation("x", False, veille)
            self.assertEqual((vu["veille"], vu["question"]), attendu, veille)

    def test_repondre_a_une_demande(self):
        """Un mot de refus part avec lui ; celui d'une autorisation, une fois qu'elle est prise, comme un message."""
        vues, ecrits = [], []
        with mock.patch.object(echanges, "task_path", lambda nom: "/wt/route" if nom == "route" else None), \
                mock.patch.object(echanges.conversations.attentes, "repondre", lambda *a: vues.append(a) or ("la demande a changé" if a[2] == "vieille" else None)), \
                mock.patch.object(echanges.conversations, "envoyer", lambda *a: ecrits.append(a) or "un dialogue est ouvert"):  # fmt: skip
            self.assertEqual(echanges.answer("ailleurs", "i", "e", {"decision": "oui", "mot": ""}), (None, "tâche inconnue"))
            self.assertEqual(vues, [])
            self.assertEqual(echanges.answer("route", "i", "vieille", {"decision": "oui", "mot": "vas-y"}), (None, "la demande a changé"))
            self.assertEqual(echanges.answer("route", "i", "e", {"decision": "non", "mot": "pas ça"}), ({"etat": "repondue", "mot_pas_parti": None}, None))
            self.assertEqual(echanges.answer("route", "i", "e", {"reponses": []}), ({"etat": "repondue", "mot_pas_parti": None}, None))
            self.assertEqual(ecrits, [])
            self.assertEqual(echanges.answer("route", "i", "e", {"decision": "oui", "mot": " vas-y "})[0], {"etat": "repondue", "mot_pas_parti": "un dialogue est ouvert"})
            self.assertEqual(ecrits, [("route", "vas-y")])

    def test_lire(self):
        self.vivante()
        self.faux.lire.return_value = {"etat": "attend", "messages": []}
        self.assertEqual(echanges.read_conversation("route"), {"etat": "attend", "messages": [], "tache": "route", "joignable": False})
        self.faux.lire.assert_called_once_with(self.prefix + "route", True)
        self.assertIsNotNone(echanges.read_conversation("rangee"))  # worktree retiré : le journal reste
        self.faux.lire.assert_called_with(self.prefix + "rangee", False)
        self.faux.lire.reset_mock()
        self.assertIsNone(echanges.read_conversation("../../etc"))
        self.faux.lire.assert_not_called()

    def test_la_fusion_ferme_la_conversation_de_sa_tache(self):
        mine = {"number": 7, "headRefName": "tache/route", "isCrossRepository": False}
        self.assertIsNone(echanges.close_conversation(mine))  # rien d'ouvert
        self.vivante()
        self.assertIsNone(echanges.close_conversation(mine))  # ouverte depuis l'app Claude : on ne dit pas « close »
        self.faux.joignable.return_value = True
        self.assertEqual(echanges.close_conversation(mine), "close")
        self.assertEqual(self.units, [("atboard-clore-route", "clore", "route", "--attendre", "1800", False)])
        self.assertIsNone(echanges.close_conversation({**mine, "headRefName": "tache/autre"}))
        self.assertIsNone(echanges.close_conversation({**mine, "isCrossRepository": True}))  # la branche d'un fork porte parfois ce nom
        self.assertEqual(len(self.units), 1)

    def test_une_fermeture_manquee_ne_dit_pas_la_fusion_en_echec(self):
        self.faux.joignable.return_value = True
        view = mock.Mock(returncode=0, stdout=json.dumps({**pr(), "headRefName": "tache/route", "isCrossRepository": False}), stderr="")
        with mock.patch.object(lancer, "in_unit", side_effect=OSError("x")), mock.patch.object(subprocess, "run", return_value=view), \
                mock.patch.object(subprocess, "Popen"), mock.patch.object(regles, "merge_refusal", return_value=None), \
                mock.patch.object(github, "pr_files", return_value=[]), mock.patch.object(github, "fetch_pr_head", return_value=TETE), \
                mock.patch.object(rendu, "examiner", return_value=None):  # fmt: skip
            self.assertEqual(fusion.merge_pr(7, TETE, True, True), ({"conversation": None, "installation": None}, None))
            with mock.patch.object(regles, "merge_refusal", return_value="CI pas verte"):
                self.assertEqual(fusion.merge_pr(7, TETE, True, True), (None, "CI pas verte"))
        self.assertEqual(self.logs, ["clore après la PR #7 : OSError"])


if __name__ == "__main__":
    unittest.main()
