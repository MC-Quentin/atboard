"""La tâche d'une livraison : toujours visible, même sur un commit détaché, puis rangée seule quand elle a réussi, sans rien perdre.

    python3 -m unittest tests.test_livraison_tache
"""

import time
import unittest
from unittest import mock

from atboard.contexte import archives, fiche
from atboard.conversations import copie
from atboard.livraison import ranger, registre
from atboard.machine import rattachement
from atboard.moteurs import ecriture, faits
from atboard.pr import decider
from atboard.socle import depot, modules, reglages
from atboard.taches import registre as fiches
from atboard.taches import lancement, trouver, worktrees
from atboard.versions import cartes, contexte, donnees, echanges, poser, publication, quotas
from tests import test_sans_pr
from tests.aides import pr


class Tache(test_sans_pr.SansPR):
    """« maj » livre un commit choisi, poussé sur `release/x` ; elle est posée dessus, HEAD détaché."""

    def setUp(self):
        super().setUp()
        self.vues = {}
        for objet, nom, valeur in ((reglages, "STATE", f"{self.tmp}/etat"), (reglages, "LIVRAISONS", f"{self.tmp}/etat/atboard-etat/livraisons.json"), (reglages, "A_DECIDER", f"{self.tmp}/etat/a_decider.json"), (modules, "_charges", True),
                                   (decider, "taches", lambda: [(w["nom"], w["branche"], False, self.vues.get(w["nom"])) for w in depot.worktrees()])):  # fmt: skip
            self.remplacer(objet, nom, valeur)
        self.avant = self.git("rev-parse", "HEAD")
        self.git("checkout", "-q", "--detach")
        self.release = self.commit("le choix", {"r.txt": "r\n"})
        self.git("push", "-q", "origin", "HEAD:refs/heads/release/x")
        self.git("checkout", "-q", "main")
        self.git("fetch", "-q", "origin")
        self.path = self.tache("maj", "Préparer la mise à jour en production")
        fiches.reg_write("maj", {"livraison": True})
        self.git("checkout", "-q", "--detach", self.release, cwd=self.path)
        self.dernier = time.time() - 3600

    def livrer(self, etat=registre.REUSSIE, il_y_a=3600):
        fiche = {"commit": self.release, "vu": 1, "tout": False, "main": self.avant, "marque": "m", "part": [], "production": [{"composant": "site", "version": "1", "date": 1, "livre": self.avant}]}
        op = registre.ouvrir(fiche)
        registre.confier(op["id"], {"tache": "maj"})
        registre.noter(self.release, registre.EN_COURS, accord="propriétaire")
        registre.noter(self.release, etat)
        self.vieillir(il_y_a)

    def vieillir(self, il_y_a=3600):
        with registre._changer() as ops:
            for op in ops:
                op["maj"] = int(time.time()) - il_y_a

    def reste(self):
        dit = ranger.ranger(True)
        return dit, registre.toutes()[0].get("reste")


class HeadDetache(Tache):
    def test_elle_garde_son_nom_et_sa_branche(self):
        (wt,) = depot.worktrees()
        self.assertEqual((wt["nom"], wt["branche"], wt["detachee"]), ("maj", "tache/maj", self.release))
        self.assertEqual(cartes.task_worktrees(), [("maj", self.path, "tache/maj")])
        self.assertEqual(trouver.find_task("tache/maj")["nom"], "maj")
        self.assertEqual(rattachement.appartenance(self.path)["branche"], "tache/maj")

    def test_sur_la_branche_de_livraison_elle_reste_elle_meme(self):
        self.git("checkout", "-q", "-b", "release/x", cwd=self.path)
        (wt,) = depot.worktrees()
        self.assertEqual((wt["branche"], wt["detachee"]), ("tache/maj", self.release))
        fiches.reg_effacer("maj")  # une autre tâche peut ouvrir sa PR depuis une telle branche : c'est alors la sienne
        self.assertEqual([(w["branche"], w["detachee"]) for w in depot.worktrees()], [("release/x", None)])

    def test_une_branche_prise_par_un_autre_worktree_ne_se_partage_pas(self):
        self.git("worktree", "add", "-q", f"{self.tmp}/wt/autre", "tache/maj")
        self.assertEqual({w["nom"]: w["branche"] for w in depot.worktrees()}, {"maj": None, "autre": "tache/maj"})

    def test_sans_sa_branche_elle_est_encore_la_un_essai_a_la_main_non(self):
        self.git("branch", "-D", "tache/maj")
        self.git("worktree", "add", "-q", "--detach", f"{self.tmp}/wt/essai")
        self.assertEqual(cartes.task_worktrees(), [("maj", self.path, "tache/maj")])

    def carte(self):
        info = {b: {**t, "conversation": {"etat": "attend", "detail": None, "question": "Je bascule ?", "dernier": 1, "attentes": []}} for b, t in cartes.worktree_info([]).items()}
        with mock.patch.multiple(donnees.nouveaute, constater=lambda: {"etat": "a_jour"}), mock.patch.object(publication, "constater", lambda: None), mock.patch.object(quotas, "refresh_quotas", lambda: None), \
                mock.patch.object(donnees.github, "refresh_remote", lambda: None), mock.patch.object(cartes, "worktree_info", lambda procs: info), \
                mock.patch.object(cartes, "agents_info", lambda procs, codex: {}), mock.patch.object(donnees.releve, "lire", lambda: {}):  # fmt: skip
            vu = donnees.build_data()
        return vu, {b["nom"]: b for b in vu["branches"]}

    def test_la_page_montre_sa_carte_et_sa_question(self):
        vu, cartes_ = self.carte()
        b = cartes_["tache/maj"]
        self.assertEqual((b["type"], b["tache"]["nom"], b["a_pousser"], b["tache"]["conversation"]["question"]), ("active", "maj", 0, "Je bascule ?"))
        self.assertEqual([(e["genre"], e["tache"]) for e in decider.lire()["elements"]], [("livraison", "maj")])
        self.commit("à moi, sur rien", {"z.txt": "z\n"}, cwd=self.path)  # hors de toute branche : la page le compte, et ne propose pas de le poser
        self.assertEqual((self.carte()[1]["tache/maj"]["a_pousser"], cartes.worktree_info([])["tache/maj"]["seuls"]), (1, 1))
        self.assertIn("HEAD détaché", poser.poser("maj", self.avant)[1])
        self.git("branch", "-D", "tache/maj")
        b = self.carte()[1]["tache/maj"]
        self.assertEqual((b["type"], b["avance"], b["a_pousser"]), ("active", 1, 1))

    def test_rien_de_ses_deux_cotes_ne_se_perd(self):
        self.assertEqual(worktrees.commits_only_here(self.path), 0)  # GitHub a ce commit sous `release/x`
        self.git("checkout", "-q", "tache/maj", cwd=self.path)
        self.commit("des notes", {"notes.txt": "n\n"}, cwd=self.path)
        self.git("checkout", "-q", "--detach", self.release, cwd=self.path)
        self.assertEqual((worktrees.commits_only_here(self.path), worktrees.rien_a_elle("maj", self.path)), (1, False))  # sur sa branche, que HEAD ne montre pas
        self.commit("un essai", {"z.txt": "z\n"}, cwd=self.path)
        self.assertEqual(worktrees.commits_only_here(self.path), 2)


class Ranger(Tache):
    def test_reussie_et_notee_elle_s_en_va_la_livraison_reste(self):
        self.livrer()
        self.assertIn("À ranger", ranger.ranger(False)[0])
        self.assertEqual(len(depot.worktrees()), 1)
        self.assertEqual(self.reste(), (["Rangée : maj"], None))
        self.assertEqual((depot.worktrees(), self.git("branch", "--list", "tache/maj"), fiches.reg_read("maj")), ([], "", {}))
        (op,) = registre.toutes()
        self.assertEqual((registre.etat_de(op), bool(op["rangee"]), ranger.ranger(True)), ("reussie", True, []))

    def test_pas_reussie_ou_pas_finie_elle_reste_sans_un_mot(self):
        self.livrer(registre.ECHOUEE)
        self.assertEqual(self.reste(), ([], None))
        self.livrer(il_y_a=30)  # le propriétaire lit encore la réponse
        self.assertEqual(self.reste(), ([], None))
        self.vieillir()
        self.vues["maj"] = {"etat": "attend", "detail": None, "question": None, "dernier": time.time() - 30, "attentes": []}
        self.assertEqual(self.reste(), ([], None))

    def test_preparee_puis_remplacee_elle_s_en_va_aussi(self):
        """L'accord qu'elle demandait n'a plus rien à mettre en production ; une autre demande, elle, la retient."""
        prod = [{"composant": nom, "version": "1", "date": 1, "livre": self.avant} for nom in ("site", "api")]
        fiche = {"commit": self.release, "vu": 1, "tout": False, "main": self.avant, "marque": "m", "part": [], "production": prod}
        registre.confier(registre.ouvrir(fiche)["id"], {"tache": "maj"})
        self.vues["maj"] = {"etat": "attend", "detail": None, "question": "Je bascule ?", "dernier": 1, "attentes": []}
        self.vieillir()
        self.assertEqual((self.reste(), len(depot.worktrees())), (([], None), 1))  # elle attend l'accord
        registre.noter(self.release, registre.REUSSIE, ["site"])
        registre.ouvrir({**fiche, "vu": 2, "composants": ["api"]})
        self.vieillir()
        self.assertEqual([registre.etat_de(op) for op in registre.toutes()], ["preparation", "reussie"])  # ce qu'elle a livré l'est ; le reste est à l'autre
        self.assertEqual(ranger.ranger(True), ["Gardée : maj (l'agent attend une réponse)"])  # livrée en partie, sa question peut être une vraie
        with registre._changer() as ops:
            next(op for op in ops if op.get("suite"))["composants"]["site"]["etat"] = registre.ABANDONNEE
        self.vues["maj"]["attentes"] = [{"id": "", "genre": "autorisation", "questions": []}]
        self.assertIn("Gardée", ranger.ranger(True)[0])
        self.vues["maj"]["attentes"] = []
        self.assertEqual(ranger.ranger(True), ["Rangée : maj"])
        self.assertEqual(depot.worktrees(), [])

    def test_ce_qui_la_retient_se_dit_avec_le_geste(self):
        self.livrer()
        self.vues["maj"] = {"etat": "attend", "detail": None, "question": "Je supprime l'ancienne version ?", "dernier": 1, "attentes": []}
        self.assertEqual(self.reste(), (["Gardée : maj (l'agent attend une réponse)"], {"pourquoi": "l'agent attend une réponse", "geste": "voir"}))
        self.vues.clear()
        with open(f"{self.path}/notes.txt", "w", encoding="utf-8") as f:
            f.write("n")
        self.assertEqual(self.reste()[1], {"pourquoi": "1 fichier modifié, pas commité", "geste": "voir"})
        self.git("checkout", "-q", "tache/maj", cwd=self.path)
        tete = self.commit("la livraison notée", {}, cwd=self.path)
        self.assertEqual(self.reste()[1], {"pourquoi": "1 commit jamais poussé", "geste": "poser"})
        self.pousser(self.path)
        self.git("fetch", "-q", "origin")
        self.assertEqual(self.reste()[1], {"pourquoi": "1 commit pas sur main", "geste": "poser"})  # poussé n'est pas posé
        with mock.patch.object(reglages, "TOUJOURS_PR", True):
            self.assertEqual(self.reste()[1]["geste"], "voir")
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=self.path), tete)
        self.assertIsNone(poser.poser("maj", tete)[1])
        self.assertEqual(self.reste(), (["Rangée : maj"], None))

    def test_sa_fiche_et_ses_echanges_lui_survivent(self):
        """Rangée seule, sur un commit détaché, elle passe par la copie durable comme les autres (contexte/archives.py)."""
        for nom, valeur in (("CONTEXTES", f"{self.tmp}/etat/contextes"), ("AGENTS", f"{self.tmp}/agents"), ("AUTRES", {"gem": "gemini"}), ("PROFILS", {}), ("NOMS_COMPTES", {"gem": "Gemini"})):
            self.remplacer(reglages, nom, valeur)
        c = ecriture.Conversation("gem", self.path)
        c.demande("Prépare la mise à jour")
        c.ranger(faits.Texte("Livrée."))
        c.fin(1)
        fiche.ajouter("maj", "decision", "On livre sans la migration", "gem")
        # Ni « HEAD » ni la branche livrée ne sont la sienne : une PR qui porte ce nom est à quelqu'un d'autre.
        self.prs = [pr(number=98, headRefName="HEAD"), pr(number=99, headRefName="release/x")]
        self.remplacer(echanges, "task_path", lambda nom: self.path if nom == "maj" else None)
        self.assertEqual(contexte._tache("maj")["branche"], "tache/maj")
        self.assertIn(f"<git>\nHEAD au commit {self.release[:9]}, pas sur sa branche tache/maj : 1 commit(s) de plus que main, dont 0 pas encore poussé(s)\n", lancement.passer(depot.worktrees()[0]))
        self.livrer()
        self.assertEqual(self.reste(), (["Rangée : maj"], None))
        (finie,) = archives.lister()
        self.assertEqual({k: finie[k] for k in ("nom", "titre", "compte", "pr")}, {"nom": "maj", "titre": "Préparer la mise à jour en production", "compte": "gem", "pr": None})
        fin = fiche.lire("maj")
        self.assertEqual((fin["fin"]["branche"], fin["fin"]["constats"], [p["texte"] for p in fin["points"]]), ("tache/maj", [], ["On livre sans la migration"]))
        self.assertEqual([m["texte"] for m in copie.messages("maj")], ["Prépare la mise à jour", "Livrée."])
        self.assertEqual(worktrees.unique_name("maj"), "maj-2")  # la livraison suivante n'écrit pas dans son histoire

    def test_la_pr_de_sa_branche_se_retrouve_head_detache_ou_non(self):
        self.remplacer(reglages, "CONTEXTES", f"{self.tmp}/etat/contextes")
        self.prs = [pr(number=98, headRefName="HEAD"), pr(number=7, headRefName="tache/maj", state="MERGED")]
        worktrees.remove_worktree(self.path)
        self.assertEqual([x["pr"] for x in archives.lister()], [7])

    def test_une_autre_tache_du_meme_nom_n_est_pas_touchee(self):
        self.livrer()
        fiches.reg_effacer("maj")
        fiches.reg_write("maj", {"nom": "maj", "titre": "Autre chose"})
        self.assertEqual((ranger.ranger(True), len(depot.worktrees())), ([], 1))

    def test_partie_a_la_main_elle_n_est_plus_a_ranger(self):
        self.livrer()
        worktrees.remove_worktree(self.path, force_branch=True)
        ranger.ranger(True)
        self.assertTrue(registre.toutes()[0]["rangee"])


if __name__ == "__main__":
    unittest.main()
