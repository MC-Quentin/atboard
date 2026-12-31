"""Une tâche dont tout le travail est dans la branche principale quitte « En cours » et s'en va seule (atboard/taches/finies.py, atboard/pr/acquis.py) ;
au moindre doute elle reste, et la page dit pourquoi. De vrais dépôts git, inventés le temps de l'essai.

    python3 -m unittest tests.test_finies
"""

import os
import time
import unittest
from unittest import mock

from atboard import conversations
from atboard.livraison import ranger, registre as livraisons
from atboard.pr import acquis, github, suivi
from atboard.socle import commun, depot, modules, reglages
from atboard.taches import finies, liste, menage, registre, rejoindre, repondues, terminer
from atboard.versions import cartes, donnees, publication, quotas
from tests import test_livraison_tache, test_sans_pr
from tests.aides import pr

REPOS = {"etat": "attend", "detail": None, "question": None, "dernier": 1, "attentes": []}


class Projet(test_sans_pr.SansPR):
    def setUp(self):
        super().setUp()
        self.vues, self.parole, self.demandes = {}, 0, []
        for objet, nom, valeur in ((reglages, "STATE", f"{self.tmp}/etat"), (reglages, "SUIVI", f"{self.tmp}/etat/suivi.json"), (reglages, "A_DECIDER", f"{self.tmp}/etat/a_decider.json"), (modules, "_charges", True),
                                   (conversations, "situation", lambda path, vif, veille=None: self.vues.get(os.path.basename(path), REPOS)), (conversations, "derniere_parole", lambda path: self.parole),
                                   (conversations, "joignable", lambda nom: True), (conversations, "libre", lambda nom: True),
                                   (github, "prs", lambda: self.demandes.append(1) or {x["headRefName"]: x for x in self.prs})):  # fmt: skip
            self.remplacer(objet, nom, valeur)

    def ecraser(self, path, numero=7, branche=None, etat="MERGED", il_y_a=3600, **plus):
        """Sa PR est fusionnée sur GitHub, écrasée en un commit ; le suivi l'a vu au tour d'après."""
        tete = self.git("rev-parse", "HEAD", cwd=path)
        if etat == "MERGED" and plus.get("baseRefName", "main") == "main":
            self.fondre(path, f"feat: la suite (#{numero})")
        fusion = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - il_y_a)) if etat == "MERGED" else None
        self.prs.append(pr(number=numero, headRefName=branche or self.git("rev-parse", "--abbrev-ref", "HEAD", cwd=path), headRefOid=tete, state=etat, title="La suite", url="u", mergedAt=fusion, **plus))
        self.tour()
        return tete

    def fondre(self, path, message):
        """Tout ce que porte ce worktree arrive sur main, en un commit qui n'est pas le sien."""
        base = self.git("merge-base", "origin/main", "HEAD", cwd=path)
        for nom in self.git("diff", "--name-only", base, "HEAD", cwd=path).splitlines():
            with open(f"{path}/{nom}", encoding="utf-8") as f, open(f"{self.main}/{nom}", "w", encoding="utf-8") as g:
                g.write(f.read())
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        self.git("push", "-q", "origin", "main")

    def tour(self):
        vu = commun.lire_json(reglages.SUIVI)
        with mock.patch.object(suivi.niveaux, "signaler"):
            suivi.evenements([{"isCrossRepository": False, **x} for x in self.prs], vu)
        commun.ecrire_json(reglages.SUIVI, vu)

    def ranger(self):
        self.demandes.clear()
        return self.dire(repondues.cmd_archiver, "--oui")[1]

    def restent(self):
        return [w["nom"] for w in depot.worktrees()]

    def cartes(self):
        info = {b: {**t, "conversation": self.vues.get(t["nom"], REPOS)} for b, t in cartes.worktree_info([]).items()}
        with mock.patch.multiple(donnees.nouveaute, constater=lambda: {"etat": "a_jour"}), mock.patch.object(publication, "constater", lambda: None), mock.patch.object(quotas, "refresh_quotas", lambda: None), \
                mock.patch.object(donnees.github, "refresh_remote", lambda: None), mock.patch.object(cartes, "worktree_info", lambda procs: info), \
                mock.patch.object(cartes, "agents_info", lambda procs, codex: {}), mock.patch.object(donnees.releve, "lire", lambda: {}):  # fmt: skip
            return {b["nom"]: b for b in donnees.build_data()["branches"]}


class TroisCas(Projet):
    """Ceux qui laissaient une carte dans « En cours » jusqu'au ménage de la nuit, ou des jours."""

    def test_sa_pr_est_fusionnee_hors_de_la_page(self):
        path = self.tache("t")
        self.commit("le tri", {"b.txt": "b\n"}, cwd=path)
        self.pousser(path)
        self.ecraser(path)
        b = self.cartes()["tache/t"]
        self.assertEqual((b["type"], b["tache"]["finie"]), ("fusionnee", {"par": "PR #7 fusionnée", "numero": 7, "pourquoi": None, "quoi": None, "geste": "terminer"}))
        self.assertEqual((self.ranger(), self.restent()), ("Rangée : t (PR #7 fusionnée)\n", []))
        self.assertEqual(self.git("branch", "--list", "tache/t"), "")

    def test_la_pr_qu_elle_a_rejointe_est_fusionnee(self):
        porteuse = self.tache("liste")
        tete = self.commit("la liste", {"b.txt": "b\n"}, cwd=porteuse)
        self.pousser(porteuse)
        self.pousser(porteuse, "HEAD:refs/pull/7/head")
        self.prs = [pr(number=7, headRefName="tache/liste", headRefOid=tete, title="La liste")]
        path = self.tache("filtres")
        self.dire(rejoindre.cmd_rejoindre, "7", cwd=path)
        self.commit("les filtres", {"c.txt": "c\n"}, cwd=path)
        self.git("push", "-q", "origin", "HEAD:tache/liste", cwd=path)
        self.git("reset", "-q", "--hard", "origin/tache/liste", cwd=porteuse)
        self.prs = []
        self.ecraser(porteuse)
        self.assertEqual({n: (b["type"], b["avance"], b["a_pousser"]) for n, b in self.cartes().items() if n == "tache/filtres"}, {"tache/filtres": ("fusionnee", 0, 0)})
        self.assertEqual((self.ranger().count("Rangée"), self.restent()), (2, []))

    def aider(self):
        """L'agent de « t » finit la PR de « u » sur une branche à lui ; sa propre branche n'a jamais rien porté."""
        autre, path = self.tache("u"), self.tache("t")
        self.commit("un", {"b.txt": "b\n"}, cwd=autre)
        self.git("checkout", "-q", "-b", "aide-u", "tache/u", cwd=path)
        for n in range(2, 7):
            self.commit(f"suite {n}", {"b.txt": f"b{n}\n"}, cwd=path)
        return path

    def test_l_agent_a_change_de_branche_et_la_pr_d_une_autre_est_fusionnee(self):
        path = self.aider()
        self.assertEqual((self.cartes()["aide-u"]["type"], self.cartes()["aide-u"]["avance"]), ("active", 6))
        self.ecraser(path, branche="tache/u")  # GitHub a supprimé la branche, et ce dépôt n'a jamais reçu sa tête
        b = self.cartes()["aide-u"]
        self.assertEqual((b["type"], b["avance"], b["a_pousser"], b["tache"]["finie"]["par"]), ("fusionnee", 0, 0, "PR #7 fusionnée"))
        self.assertIn("• t — session arrêtée · PR #7 fusionnée\n", self.dire(liste.cmd_taches)[1])
        self.assertIn("Rangée : t (PR #7 fusionnée)", self.ranger())
        self.assertEqual((self.git("branch", "--list", "tache/t"), self.git("branch", "--list", "aide-u")), ("", "aide-u"))  # la sienne, vide, s'en va ; celle d'un autre nom reste
        self.assertEqual(self.cartes()["aide-u"]["type"], "fusionnee")  # et ne revient pas dans « Autres branches »

    def test_son_contenu_est_deja_dans_main_sans_pr_connue(self):
        path = self.aider()
        self.fondre(path, "tout, en un commit")
        self.commit("main avance", {"z.txt": "z\n"})
        self.git("push", "-q", "origin", "main")
        b = self.cartes()["aide-u"]
        self.assertEqual((b["type"], b["avance"], b["tache"]["finie"]["par"]), ("dans_main", 0, "tout est déjà sur main"))
        self.assertIsNone(terminer.retirer(next(w for w in depot.worktrees() if w["nom"] == "t")))  # « commits non poussés », disait-il

    def test_une_partie_de_la_pr_fusionnee(self):
        """Une autre a continué après lui : ses commits sont sous la tête de la PR, sans en être une."""
        path = self.aider()
        ici = self.git("rev-parse", "HEAD~2", cwd=path)
        self.ecraser(path, branche="tache/u")
        self.git("reset", "-q", "--hard", ici, cwd=path)
        self.assertEqual(self.cartes()["aide-u"]["tache"]["finie"]["par"], "tout est déjà sur main")

    def test_le_menage_de_la_nuit_reste_derriere(self):
        path = self.aider()
        self.ecraser(path, branche="tache/u")
        os.unlink(reglages.SUIVI)  # un projet sans suivi
        self.assertIn("Retiré : t — PR #7 fusionnée", self.dire(menage.cmd_menage, "--oui")[1])


class AuMoindreDoute(Projet):
    def setUp(self):
        super().setUp()
        self.path = self.tache("t")
        self.commit("le tri", {"b.txt": "b\n"}, cwd=self.path)

    def tenue(self, dit):
        """Rien ne part, et la carte dit la même chose que le tour."""
        vu = self.cartes()["tache/t"]["tache"]["finie"]
        self.assertEqual(vu["pourquoi"], dit)
        self.assertTrue(vu["quoi"])
        self.assertEqual((self.ranger(), self.restent()), (f"Gardée : t (PR #7 fusionnée ; {dit})\n", ["t"]))
        return vu["geste"]

    def test_ce_qui_la_retient_se_dit_avec_son_geste(self):
        self.ecraser(self.path)
        with open(f"{self.path}/reste.txt", "w", encoding="utf-8") as f:
            f.write("r")
        self.assertEqual(self.tenue("1 fichier modifié, pas commité"), "voir")
        self.commit("oublié", {}, cwd=self.path)
        self.assertEqual(self.tenue("1 commit pas sur main"), "voir")
        self.git("reset", "-q", "--hard", "HEAD~1", cwd=self.path)
        self.vues["t"] = {**REPOS, "question": "Je continue ?"}
        self.assertEqual(self.tenue("l'agent attend ta réponse"), "terminer")
        self.vues["t"], self.vivantes = {**REPOS, "etat": "travaille"}, {"t"}
        self.assertEqual(self.tenue("l'agent travaille encore"), "voir")
        self.vues["t"] = REPOS
        with mock.patch.object(conversations, "libre", lambda nom: False):
            self.assertEqual(self.tenue("un message commencé attend dans sa saisie"), "voir")
        with mock.patch.object(conversations, "joignable", lambda nom: False):
            self.assertEqual(self.tenue(f"une session est ouverte hors de {reglages.NOM}"), "voir")
        self.parole = time.time()  # le propriétaire l'a rouverte exprès
        self.assertEqual(self.tenue("tu lui as écrit depuis la fusion"), "terminer")
        self.assertEqual(self.demandes, [])  # tant que rien ne part, GitHub n'est pas interrogé
        self.parole, self.vivantes = 0, set()
        self.assertIn("Rangée : t", self.ranger())

    def test_elle_se_tait_d_abord_quelques_minutes(self):
        self.ecraser(self.path, il_y_a=60)
        self.assertEqual((self.ranger(), self.restent(), self.demandes), ("", ["t"], []))
        self.assertIsNone(self.cartes()["tache/t"]["tache"]["finie"]["pourquoi"])

    def test_ce_qui_ne_prouve_rien(self):
        def rien(dit):
            with self.subTest(dit):
                self.assertNotIn("finie", self.cartes()["tache/t"]["tache"])
                self.assertEqual((self.ranger(), self.restent()), ("", ["t"]))

        rien("un commit que personne d'autre n'a")
        self.ecraser(self.path, branche="autre", baseRefName="chantier")
        rien("une PR fusionnée ailleurs que dans la branche principale")
        self.prs = []
        self.ecraser(self.path, numero=8, branche="tache/t", etat="OPEN")
        rien("sa PR est encore ouverte")
        self.prs = []
        commun.ecrire_json(reglages.SUIVI, {"7": {"etat": "MERGED", "sha": self.git("rev-parse", "HEAD", cwd=self.path)}})
        rien("une note du suivi d'avant, qui ne dit pas où elle est entrée")
        self.commit("retiré", {"b.txt": ""}, cwd=self.path)
        self.git("rm", "-q", "b.txt", cwd=self.path)
        self.git("commit", "-q", "-m", "retiré", cwd=self.path)
        rien("un essai puis son retrait : main n'a jamais eu ce qu'ils portaient")

    def test_sans_un_commit_c_est_une_question_pas_une_tache_finie(self):
        self.git("reset", "-q", "--hard", "origin/main", cwd=self.path)
        self.assertNotIn("finie", self.cartes()["tache/t"]["tache"])
        self.assertEqual(self.ranger(), "")

    def test_la_branche_d_un_fork_n_est_pas_la_sienne(self):
        self.prs = [pr(number=9, headRefName="tache/t", headRefOid="f" * 40, state="MERGED", title="x", url="u", isCrossRepository=True)]
        self.tour()
        self.assertEqual((acquis.connues(), acquis.connues(self.prs)), ([], []))


class Livree(test_livraison_tache.Tache):
    def test_la_livraison_est_faite_et_ses_notes_ne_sont_pas_sur_main(self):
        """Ce que la page lit pour « Livrée, notes à poser » : le registre dit déjà ce qui la retient, et le geste."""
        self.git("checkout", "-q", "tache/maj", cwd=self.path)
        self.commit("notes de la livraison", {"notes.txt": "1\n"}, cwd=self.path)
        self.pousser(self.path)
        self.livrer()
        self.assertEqual(ranger.ranger(True), ["Gardée : maj (1 commit pas sur main)"])
        b = test_livraison_tache.HeadDetache.carte(self)[1]["tache/maj"]
        self.assertEqual((b["type"], b["avance"], b["pr"], b["tache"]["livraison"]["etat"], b["tache"]["livraison"]["reste"]), ("active", 1, None, livraisons.REUSSIE, {"pourquoi": "1 commit pas sur main", "geste": "poser"}))
        self.assertNotIn("finie", b["tache"])
        self.assertEqual((finies.ranger(True), [w["nom"] for w in depot.worktrees()], self.git("rev-parse", "origin/main")), ([], ["maj"], self.avant))  # rien ne va sur main sans lui


if __name__ == "__main__":
    unittest.main()
