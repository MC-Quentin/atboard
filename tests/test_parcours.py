"""Le parcours d'une tâche, lu dans ce qu'elle a produit ; une question répondue qui s'archive seule, et le message qui la rouvre.

De vrais journaux et un vrai dépôt jetable (tests/test_contexte.py) ; ni agent, ni GitHub.

    python3 -m unittest tests.test_parcours
"""

import os
import time
import unittest
from unittest import mock

from atboard import conversations
from atboard.contexte import archives, fiche
from atboard.conversations import copie, etat, jointes
from atboard.pr import decider
from atboard.socle import ajustes, commun, depot, modules, reglages
from atboard.taches import depart, discussions, gardes, lancement, menage, parcours, registre, repondues, rouvrir, terminer, worktrees
from atboard.versions import contexte, lancer
from tests import test_contexte, test_discussions, test_page

JOUR = 86400


def carte(pr=None, tache=(), **plus):
    vue = {"etat": "attend", "detail": None, "dernier": 1, "extrait": "Voilà.", "question": None, "attentes": []}
    return {"nom": "tache/t", "type": "active", "avance": 0, "a_pousser": 0, "a_essayer": False, "a_decider": False, "pr": pr and {"etat": "OPEN", "brouillon": False, "ci": "ok", **pr},
            "tache": {"nom": "t", "session": True, "conversation": vue, **dict(tache)}, **plus}  # fmt: skip


def vue(**plus):
    return {"conversation": {**carte()["tache"]["conversation"], **plus}}


class Lecture(unittest.TestCase):
    """Rien ne se choisit au départ : la même tâche change de parcours avec ce qu'elle rend."""

    def dit(self, *args, **plus):
        p = parcours.de(carte(*args, **plus))
        return p["genre"], p["etape"], p["suite"], p["geste"]

    def test_au_travail_sans_rien_de_produit_son_parcours_n_est_pas_devine(self):
        self.assertEqual(self.dit(tache=vue(etat="travaille")), (None, "Travail de l'agent", "Une réponse, un commit ou une PR, selon ce qu'il rend", None))

    def test_une_reponse_s_archive_un_commit_se_pose_une_pr_s_essaie(self):
        self.assertEqual(self.dit(), ("question", "Réponse rendue", "Archivage", None))
        self.assertEqual(self.dit(avance=2), ("changement", "Changement prêt", "Poser sur main", "Pose-le sur main, ou demande une correction"))
        self.assertEqual(self.dit({"brouillon": True}, avance=2, a_essayer=True), ("developpement", "Essai", "Validation, puis CI", "Essaie cette version, puis valide-la"))
        with mock.patch.object(reglages, "TOUJOURS_PR", True):
            self.assertEqual(self.dit(avance=2)[:2], ("developpement", "PR à ouvrir"))

    def test_une_pr_validee_va_de_la_ci_a_la_fusion(self):
        self.assertEqual(self.dit({"ci": "en_cours"}), ("developpement", "CI", "Fusion", None))
        self.assertEqual(self.dit({"ci": "en_cours", "tests": {"lieu": "ici"}})[1], "Tests")
        self.assertEqual(self.dit({"ci": "echec"})[1::2], ("CI en échec", "Fais corriger l'échec"))
        self.assertEqual(self.dit({"ci": "refusee"})[1::2], ("CI pas lancée", "Relance les tests, ou choisis où ils passent"))
        self.assertEqual(self.dit({"ci": "echec"}, tache=vue(etat="travaille"))[3], None)  # il s'en occupe
        self.assertEqual(self.dit({"conflit": True})[1::2], ("Conflit avec main", "Fais corriger le conflit"))
        self.assertEqual(self.dit(a_decider=True, pr={"fusionnable": True})[1:], ("Fusion", "Livraison", "Fusionne-la, ou demande une correction"))

    def test_un_brouillon_que_l_agent_n_a_pas_fini(self):
        self.assertEqual(self.dit({"brouillon": True})[1:], ("Travail de l'agent", "Essai", "Demande-lui de finir : tout n'est pas commité, ou pas poussé"))
        self.assertIsNone(self.dit({"brouillon": True}, tache=vue(etat="travaille"))[3])
        with mock.patch.object(reglages, "VALIDATION", False):  # ce projet ne fait pas valider ses PR
            self.assertEqual(self.dit({"brouillon": True})[2:], ("CI", "Demande-lui de passer la PR prête, si elle est finie"))

    def test_une_demande_de_l_agent_passe_avant_l_etape(self):
        for detail, geste in (({"question": "Laquelle ?"}, "Réponds à sa question"), ({"attentes": [{"id": "", "genre": "autorisation", "questions": []}]}, "Donne ou refuse l'autorisation qu'il demande")):
            p = parcours.de(carte(tache=vue(**detail)), part=5)
            self.assertEqual((p["geste"], p["part"]), (geste, None))  # elle ne s'archive pas pendant qu'il attend

    def test_ce_qui_n_en_a_pas(self):
        self.assertIsNone(parcours.de(carte(tache={"livraison": {}})))  # le registre des livraisons dit le sien
        self.assertIsNone(parcours.de(carte(type="dans_main")))
        self.assertIsNone(parcours.de({**carte(avance=1), "tache": None}))  # une branche sans tâche d'ici
        self.assertEqual(parcours.de({**carte({"ci": "ok"}), "tache": None})["genre"], "developpement")
        self.assertEqual(self.dit(tache={"rejointe": 12})[1:], ("Contribue à la PR #12", "Le parcours de cette PR", None))

    def test_un_parcours_illisible_ne_prive_pas_les_autres(self):
        cartes = [carte(avance=1), carte(avance=1)]
        with mock.patch.object(parcours, "de", side_effect=[ValueError("x"), {"genre": "changement"}]), mock.patch.object(parcours.commun, "dire") as dit:
            parcours.poser(cartes)
        self.assertEqual(([c.get("parcours") for c in cartes], dit.call_count), ([None, {"genre": "changement"}], 1))


class AvecReponse(test_contexte.AvecTache):
    """La tâche « t » a répondu il y a trois jours ; le délai est de deux."""

    def setUp(self):
        super().setUp()
        self.t = time.time() - 3 * JOUR
        self.parler("gem", ("Pourquoi ce tri ?", "Parce que la date manque."))
        vieux = time.time() - 3 * JOUR
        os.utime(self.chemin, (vieux, vieux))
        registre.reg_write("t", {"nom": "t", "compte": "gem", "cree": "2020-01-01T00:00:00+00:00"})
        vraie = etat.resume
        self.remplacer(etat, "resume", lambda *a, **k: (v := vraie(*a, **k)) and {**v, "dernier": self.dernier})
        self.dernier = vieux
        self.remplacer(lancement, "tmux", lambda *a, **k: "")

    def archivees(self):
        return repondues.archiver(True)


class Archivage(AvecReponse):
    def test_repondue_depuis_assez_longtemps_elle_s_archive_sans_rien_perdre(self):
        os.makedirs(f"{reglages.JOINTES}/t")
        commun.ecrire(f"{reglages.JOINTES}/t/0123456789abcdef.txt", "les notes")
        self.assertEqual(self.dire(repondues.cmd_archiver)[1].strip(), "À archiver (à blanc ; --oui pour le faire) : t")
        self.assertTrue(os.path.isdir(self.chemin))
        self.assertEqual(self.dire(repondues.cmd_archiver, "--oui")[1].strip(), "Archivée : t ; un message la rouvre.")
        self.assertFalse(os.path.exists(self.chemin))
        self.assertEqual([m["texte"] for m in copie.messages("t")], ["Pourquoi ce tri ?", "Parce que la date manque."])
        f, _, _ = conversations.ouvrir_jointe("t", "0123456789abcdef.txt")
        with f:
            self.assertEqual(f.read(), b"les notes")  # encore lisible depuis ses échanges

    def test_le_delai_se_regle_et_zero_l_eteint(self):
        self.assertEqual(int(repondues.part_le("t", self.chemin, carte()["tache"]["conversation"] | {"dernier": self.dernier}) - self.dernier), 2 * JOUR)
        for jours, parties in ((0, []), (5, []), (1, [("t", None)])):
            with mock.patch.object(ajustes, "valeur", lambda cle, n=jours: n):
                self.assertEqual(self.archivees(), parties, jours)

    def test_au_moindre_doute_elle_reste(self):
        def reste(attendu):
            self.assertEqual(self.archivees(), attendu)
            self.assertTrue(os.path.isdir(self.chemin))

        fiche.ajouter("t", "question", "Laquelle garder ?", "gem", demande=True)
        with mock.patch.object(decider, "explicite", return_value={"ident": "i", "t": time.time(), "texte": "Laquelle garder ?", "livraison": False, "reserves": []}):
            reste([])  # sa question attend une réponse
        for declare in ({"rejointe": {"numero": 4}}, {"livraison": True}):
            with mock.patch.object(registre, "reg_read", return_value={"cree": "2020-01-01T00:00:00+00:00", **declare}):
                reste([])
        with mock.patch.object(copie, "messages", return_value=[]):
            reste([("t", "ses échanges n'ont pas pu être copiés")])
        with mock.patch.object(depart, "en_route", return_value=True):
            reste([("t", "l'agent travaille")])
        commun.ecrire(f"{self.chemin}/brouillon.txt", "en cours")
        vieux = time.time() - 3 * JOUR
        os.utime(self.chemin, (vieux, vieux))
        self.assertIn("non commité", self.archivees()[0][1])
        os.unlink(f"{self.chemin}/brouillon.txt")
        self.commit("fix: le tri", {"b.txt": "b\n"}, cwd=self.chemin)
        os.utime(self.chemin, (vieux, vieux))
        reste([("t", "elle a des commits à elle")])

    def test_la_nuit_ne_retire_pas_non_plus_celle_dont_la_question_attend(self):
        with mock.patch.object(decider, "explicite", return_value={"texte": "Laquelle ?"}):
            self.assertIn("t (sa question attend une réponse)", self.dire(menage.cmd_menage, "--oui")[1])
        self.assertIn("Retiré : t", self.dire(menage.cmd_menage, "--oui")[1])

    def test_un_retour_manque_ne_fait_perdre_aucun_fichier(self):
        vif, attente = f"{reglages.JOINTES}/t", f"{self.gardes}/t/jointes"
        copie.ouvrir("t")
        for dossier, nom in ((attente, "aaaaaaaaaaaaaaaa.txt"), (vif, "bbbbbbbbbbbbbbbb.txt")):  # restés là, puis joints après la réouverture
            os.makedirs(dossier, exist_ok=True)
            commun.ecrire(f"{dossier}/{nom}", nom)
            commun.ecrire_json(f"{dossier}/{jointes.NOMS}", {nom: f"origine-{nom[0]}.txt"})
        gardes.ranger("t")
        self.assertFalse(os.path.exists(vif))
        for lettre in "ab":
            f, _, origine = conversations.ouvrir_jointe("t", lettre * 16 + ".txt")
            f.close()
            self.assertEqual(origine, f"origine-{lettre}.txt")

    def test_les_fichiers_gardes_ont_une_place_comptee(self):
        os.makedirs(f"{reglages.JOINTES}/t")
        commun.ecrire(f"{reglages.JOINTES}/t/0123456789abcdef.txt", "x" * 50)
        self.archivees()
        ici = f"{self.gardes}/t/jointes"
        gardes.menage()
        self.assertTrue(os.path.isdir(ici))
        with mock.patch.object(gardes, "PLACE", 10):
            gardes.menage()
        self.assertFalse(os.path.exists(ici))
        self.assertTrue(copie.messages("t"))


class Reouverture(AvecReponse):
    def setUp(self):
        super().setUp()
        self.reprises = []
        self.remplacer(lancement, "cmd_reprendre", lambda argv: self.reprises.append(argv) or 0)
        self.remplacer(worktrees, "preparer", lambda path: None)

    def test_un_message_la_rouvre_avec_tout_ce_qu_elle_avait(self):
        fiche.ajouter("t", "decision", "On trie par date", "gem")
        os.makedirs(f"{reglages.JOINTES}/t")
        commun.ecrire(f"{reglages.JOINTES}/t/0123456789abcdef.txt", "les notes")
        self.archivees()
        self.assertEqual(self.dire(rouvrir.cmd_rouvrir, "t", "--consigne=Et par nom ?")[0], 0)
        self.assertEqual(self.reprises, [["t", "--consigne=Et par nom ?"]])
        declare = registre.reg_read("t")
        self.assertEqual((os.path.isdir(self.chemin), declare["titre"], declare["compte"], declare["branche"]), (True, "Tri de la liste", "gem", "tache/t"))
        self.assertEqual((archives.lister(), [p["texte"] for p in fiche.lire("t")["points"]]), ([], ["On trie par date"]))
        self.assertTrue(os.path.isfile(f"{reglages.JOINTES}/t/0123456789abcdef.txt"))
        self.assertIsNone(conversations.journal(self.chemin) and depart.constater("t"))  # la reprise n'attend pas derrière son propre départ
        self.assertEqual(self.archivees(), [])  # son dossier est neuf : elle ne repart pas aussitôt

    def test_sa_branche_deja_prise_en_recoit_une_autre(self):
        self.archivees()
        self.git("branch", "tache/t", "origin/main")
        self.dire(rouvrir.cmd_rouvrir, "t", "--consigne=Et par nom ?")
        self.assertEqual(self.git("rev-parse", "--abbrev-ref", "HEAD", cwd=self.chemin), "tache/t-2")

    def test_pas_revenue_elle_reste_archivee(self):
        self.archivees()
        with mock.patch.object(worktrees, "create_worktree", side_effect=RuntimeError("disque plein")):
            self.assertIn("disque plein", self.dire(rouvrir.cmd_rouvrir, "t", "--consigne=Et par nom ?")[1])
        self.assertEqual(([x["nom"] for x in archives.lister()], registre.reg_read("t"), depart.constater("t")["etat"]), (["t"], {}, "echec"))
        self.assertIsNone(rouvrir.refus("t"))

    def test_rouverte_sans_que_son_agent_reparte_le_message_n_est_pas_perdu(self):
        self.archivees()
        self.remplacer(lancement, "cmd_reprendre", lambda argv: commun.die("toutes les places sont prises", 1))
        self.dire(rouvrir.cmd_rouvrir, "t", "--consigne=Et par nom ?")
        self.assertEqual({k: depart.constater("t")[k] for k in ("etat", "erreur", "worktree")}, {"etat": "echec", "erreur": "toutes les places sont prises", "worktree": True})

    def test_ce_qui_ne_se_rouvre_pas(self):
        self.assertIn("déjà ouverte", rouvrir.refus("t"))
        self.assertIn("aucune tâche archivée", rouvrir.refus("../t"))
        copie.ouvrir("finie")
        fiche.changer("finie", lambda f: f.update(fin={"t": 1, "titre": "x", "pr": 7}))
        self.assertIn("sa suite est une tâche neuve", rouvrir.refus("finie"))
        self.archivees()
        self.assertIn("rouvrir t --consigne", self.dire(terminer.cmd_terminer, "t")[1])  # l'écrire au terminal dit comment


class ReouvertureDiscussion(test_discussions.AvecDiscussion):
    def test_une_discussion_archivee_se_rouvre_en_lecture_seule(self):
        self.dite(("Pourquoi ?", "Parce que."))
        self.assertIsNone(discussions.archiver({"nom": "d", "chemin": self.d}))
        reprises = []
        with mock.patch.object(lancement, "cmd_reprendre", lambda argv: reprises.append(argv) or 0):
            self.dire(rouvrir.cmd_rouvrir, "d", "--consigne=Et après ?")
        self.assertEqual((reprises, os.path.isdir(self.d), depot.en_lecture(depot.place("d"))), ([["d", "--consigne=Et après ?"]], True, True))
        self.assertTrue(registre.reg_read("d")["discussion"])


class Route(AvecReponse, test_page.AvecService):
    def setUp(self):
        AvecReponse.setUp(self)
        dossier = self.tmp
        test_page.AvecService.setUp(self)
        self.tmp = dossier
        self.addCleanup(modules.oublier_routes, contexte.ICI)
        self.addCleanup(modules._branches["donnees"].clear)
        contexte.brancher()

    def test_depuis_la_page_au_proprietaire_seul(self):
        self.archivees()
        self.assertTrue(self.ask("GET", "contexte/fiche/t", "proprietaire-0123456789")[1]["fin"]["rouvrable"])
        with mock.patch.object(lancer, "in_unit", return_value=None) as lance:
            demande = {"tache": "t", "message": "Et ?"}
            self.assertEqual(self.post("contexte/rouvrir", demande, "autre-admis-0123456789"), 403)
            self.assertEqual([self.post("contexte/rouvrir", x) for x in ({**demande, "message": " "}, demande, demande)], [400, 200, 400])  # vide ; partie ; touchée deux fois
        self.assertEqual([x.args[1:] for x in lance.call_args_list], [("rouvrir", "t", "--consigne=Et ?")])


if __name__ == "__main__":
    unittest.main()
