"""Ce que l'historique raconte des PR closes, les têtes demandées à GitHub, et les données que la page en reçoit.

    python3 -m unittest discover -s tests -t .
"""

import json
import subprocess
import tempfile
import unittest
from unittest import mock

from atboard.pr import decider, github, regles
from atboard.relecture import points
from atboard.socle import commun, modules, reglages, systeme
from atboard.versions import apercus, cartes, donnees, gardees, historique, quotas
from tests.aides import REQUIS, TETE, check, pr


class PrCloses(unittest.TestCase):
    """Une PR close n'attend plus rien, et sa branche garde sa place dans l'historique."""

    def resume(self, **changes):
        with mock.patch.object(points, "review_of", return_value=None), mock.patch.object(apercus, "previews_opened", return_value={}):
            return cartes.pr_summary(pr(title="t", url="u", headRefName="b", **changes))

    def test_close_elle_n_attend_aucun_controle(self):
        for state in ("MERGED", "CLOSED"):
            got = self.resume(state=state, statusCheckRollup=None, mergeable="CONFLICTING")
            self.assertEqual((got["ci"], got["echecs"], got["conflit"]), ("aucune", [], False))

    def test_echecs_et_conflit_d_une_pr_ouverte(self):
        bad = {**check("Tests et construction", "FAILURE"), "detailsUrl": "https://github.com/x/1"}
        got = self.resume(statusCheckRollup=[REQUIS, bad, {"context": "autre", "state": "ERROR", "targetUrl": "javascript:x"}],
                          mergeable="CONFLICTING")  # fmt: skip
        self.assertEqual(got["ci"], "echec")
        self.assertEqual({e["nom"]: e["url"] for e in got["echecs"]}, {"Tests et construction": "https://github.com/x/1", "autre": None})
        self.assertTrue(got["conflit"])
        self.assertFalse(self.resume(mergeable="UNKNOWN")["conflit"])

    def test_les_controles_de_cette_tete_et_d_elle_seule(self):
        light = {"number": 7, "state": "OPEN", "headRefOid": TETE, "isDraft": False}
        checks = {"number": 7, "statusCheckRollup": [REQUIS, check("Tests et construction", "SUCCESS")], "mergeable": "MERGEABLE"}
        self.assertEqual(regles.ci_state(github.with_checks([light], [{**checks, "headRefOid": TETE}])[0]), "ok")
        self.assertEqual(regles.ci_state(github.with_checks([light], [{**checks, "headRefOid": "b" * 40}])[0]), "attente")  # poussée entre-temps
        merged = {**light, "state": "MERGED"}
        self.assertNotIn("statusCheckRollup", github.with_checks([merged], [{**checks, "headRefOid": TETE}])[0])
        self.assertIsNone(github.with_checks([light], None))
        self.assertIsNone(github.with_checks(None, []))

    def test_un_commit_amende_reste_a_pousser(self):
        with tempfile.TemporaryDirectory() as depot_, mock.patch.object(reglages, "MAIN", depot_):
            git = lambda *a: subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@x", *a], cwd=depot_, capture_output=True, text=True, check=True).stdout.strip()  # noqa: E731
            git("init", "-q")
            commit = lambda *a: (git("commit", "-q", "--allow-empty", *a), git("rev-parse", "HEAD"))[1]  # noqa: E731
            main, pousse = commit("-m", "main"), commit("-m", "la version sur GitHub")
            amende = commit("--amend", "-m", "la version corrigée")
            ouverte, close = {"etat": "OPEN"}, {"etat": "MERGED"}
            self.assertEqual(donnees.reste_a_pousser(amende, pousse, main, ouverte), 1)  # divergée, pas en avance
            self.assertEqual(donnees.reste_a_pousser(commit("-m", "un de plus"), pousse, main, ouverte), 2)
            self.assertEqual(donnees.reste_a_pousser(main, pousse, main, ouverte), 0)  # GitHub en a plus que nous
            self.assertEqual(donnees.reste_a_pousser(amende, None, main, None), 1)  # jamais poussée
            for local, pr in ((pousse, ouverte), (amende, close), (None, ouverte)):
                self.assertEqual(donnees.reste_a_pousser(local, pousse, main, pr), 0)

    @staticmethod
    def sha(c):
        return c * 12

    def past(self, commits, main, **changes):
        """`commits` : {lettre: parents} ; la PR 7 a pour tête « x » et pour commit de fusion « m », sauf `changes`."""
        rows = [{"s": self.sha(s), "p": [self.sha(p) for p in parents]} for s, parents in commits.items()]
        done = {"number": 7, "title": "t", "headRefName": "tache/x", "state": "MERGED", "headRefOid": "x" * 40, "url": "u", "baseRefName": "main",
                "mergeCommit": {"oid": "m" * 40}, "mergedAt": "2026-12-19T17:00:00Z", "closedAt": "2026-12-19T17:00:00Z", **changes}  # fmt: skip
        got = historique.past_prs([done], rows, historique.reach(self.sha(main), {r["s"]: r["p"] for r in rows}), {})
        return got, {r["s"][0]: r["f"][0] for r in rows if "f" in r}

    def test_le_squash_recoit_la_tete_de_sa_branche(self):
        got, f = self.past({"n": "m", "m": "a", "x": "y", "y": "a", "a": ""}, "n")
        self.assertEqual(f, {"m": "x"})
        self.assertEqual((got[0]["commits"], got[0]["fusion"], got[0]["tete"], got[0]["date"]), (2, self.sha("m"), self.sha("x"), 1797699600))

    def test_une_branche_remise_a_jour_ne_compte_que_les_siens(self):
        got, f = self.past({"m": "b", "x": "yb", "y": "a", "b": "a", "a": ""}, "m")  # main fusionné dans la branche
        self.assertEqual((got[0]["commits"], f), (2, {"m": "x"}))

    def test_une_vraie_fusion_a_deja_son_parent(self):
        got, f = self.past({"m": "ax", "x": "y", "y": "a", "a": ""}, "m")
        self.assertEqual((got[0]["commits"], f), (2, {}))

    def test_fermee_ou_vers_une_autre_branche(self):
        graph = {"m": "a", "x": "a", "a": ""}
        got, f = self.past(graph, "m", state="CLOSED", mergeCommit=None, mergedAt=None)
        self.assertEqual((got[0]["etat"], got[0]["fusion"], got[0]["commits"], f), ("CLOSED", None, 1, {}))
        self.assertEqual(self.past(graph, "m", baseRefName="release/x")[1], {})

    def test_tete_absente(self):
        self.assertEqual(self.past({"m": "a", "a": ""}, "m"), ([], {}))


class TetesDesPr(unittest.TestCase):
    """GitHub garde refs/pull/N/head : la tête d'une PR dont la branche est supprimée se relit, une fois."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.origin, self.local = f"{tmp.name}/origin", f"{tmp.name}/local"
        self.git(tmp.name, "init", "-q", "-b", "main", self.origin)
        self.commit("main")
        self.git(tmp.name, "clone", "-q", self.origin, self.local)
        self.heads = {}
        for n in (1, 2):
            self.git(self.origin, "checkout", "-q", "-b", "x", "main")
            self.heads[n] = self.commit(f"pr {n}")
            self.git(self.origin, "update-ref", f"refs/pull/{n}/head", "HEAD")
            self.git(self.origin, "checkout", "-q", "main")
            self.git(self.origin, "branch", "-q", "-D", "x")
        for module, name, value in ((reglages, "MAIN", self.local), (github, "_demandees", {}), (commun, "dire", lambda *_: None)):
            patch = mock.patch.object(module, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def git(self, cwd, *args):
        ident = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
        return subprocess.run(["git", *ident, *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, message):
        self.git(self.origin, "commit", "-q", "--allow-empty", "-m", message)
        return self.git(self.origin, "rev-parse", "HEAD")

    def test_une_seule_demande_et_une_tete_perdue_ne_bloque_pas_les_autres(self):
        prs = [{"number": n, "state": "MERGED", "headRefOid": oid} for n, oid in {**self.heads, 3: "c" * 40}.items()]
        prs.append({"number": 4, "state": "OPEN", "headRefOid": "d" * 40})
        self.assertEqual([p["number"] for p in github.closed_prs(prs)], [1, 2])
        with mock.patch.object(github, "fetch_pull_refs") as fetch:
            self.assertEqual([p["number"] for p in github.closed_prs(prs)], [1, 2])
        fetch.assert_not_called()

    def test_sans_github(self):
        self.assertEqual(github.closed_prs(None), [])

    def test_seuls_les_commits_que_github_n_a_pas_sont_a_pousser(self):
        self.git(self.origin, "checkout", "-q", "-b", "tache/x", "main")
        for n in range(5):
            pushed = self.commit(f"poussé {n}")
        self.git(self.origin, "checkout", "-q", "main")
        main = self.commit("main avance")
        self.git(self.local, "fetch", "-q", "origin")
        self.git(self.local, "checkout", "-q", "-b", "tache/x", "origin/tache/x")
        count = lambda *known: decider.compter_non_pousses("tache/x", *known)  # noqa: E731
        self.assertEqual(count(main, pushed), 0)
        self.git(self.local, "commit", "-q", "--allow-empty", "-m", "local")
        self.assertEqual(count(main, pushed), 1)  # pas 6, ni 5
        self.git(self.local, "merge", "-q", "--no-edit", "origin/main")
        self.assertEqual(count(main, pushed), 2)  # la fusion de main, sans les commits de main
        self.assertEqual(count(main, None), 7)  # jamais poussée : tout, depuis main


class Donnees(unittest.TestCase):
    """Ce que le noyau met dans les données de la page, et ce qu'un module du projet y ajoute (socle/modules.py)."""

    NOYAU = {"genere", "github", "depot", "main", "branches", "passees", "commits", "fusions", "agents", "nouveaute", "publication", "points", "a_relire"}

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        origin, self.local = f"{tmp.name}/origin", f"{tmp.name}/local"
        git = lambda cwd, *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", *a],
                                             cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()  # noqa: E731  # fmt: skip
        git(tmp.name, "init", "-q", "-b", "main", origin)
        git(origin, "commit", "-q", "--allow-empty", "-m", "main")
        git(origin, "checkout", "-q", "-b", "tache/x")
        git(origin, "commit", "-q", "--allow-empty", "-m", "le travail de la tâche")
        git(origin, "checkout", "-q", "main")
        git(tmp.name, "clone", "-q", origin, self.local)
        self.logs = []
        self.tache = {"nom": "x", "compte": "second", "conversation": None}
        for module, name, value in (
            (donnees.nouveaute, "constater", lambda: {"etat": "a_jour"}), (donnees.publication, "constater", lambda: None),  # sans demander à GitHub
            (reglages, "MAIN", self.local), (quotas, "refresh_quotas", lambda: None), (github, "refresh_remote", lambda: None), (github, "github_prs", lambda: []),
            (systeme, "processes", lambda: ([], False)), (cartes, "worktree_info", lambda procs: {"tache/x": self.tache}),
            (cartes, "agents_info", lambda procs, codex: {"comptes": {}, "quotas": {}}), (donnees.releve, "lire", lambda: {}), (commun, "dire", self.logs.append),
            (modules, "_charges", True), (reglages, "A_DECIDER", f"{tmp.name}/etat/a_decider.json"),
        ):  # fmt: skip
            patch = mock.patch.object(module, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def test_le_noyau_ne_dit_rien_de_ce_qu_un_projet_a_en_propre(self):
        vu = donnees.build_data()
        self.assertEqual(set(vu), self.NOYAU)  # ni livraisons, ni jalons, ni production : la page tient une clé absente pour vide
        self.assertEqual(vu["depot"], "https://github.com/exemple/projet")
        self.assertEqual([(b["nom"], b["type"], b["avance"], b["compte"], b["tache"]) for b in vu["branches"]], [("tache/x", "active", 1, "second", self.tache)])
        self.assertEqual([c["m"] for c in vu["commits"]], ["le travail de la tâche", "main"])
        self.assertEqual(self.logs, [])

    def test_un_module_du_projet_complete_les_donnees_et_la_carte_de_chaque_branche(self):
        vues = []

        def complete(recu):
            recu["livraisons"] = [{"composant": "site", "version": "1.2.0"}]

        def badge(carte, branche, tache):
            vues.append((carte["nom"], branche, tache))
            carte["badge"] = "à livrer"

        def casse(*_):
            raise RuntimeError("un module en panne")

        def illisible(recu):
            recu["objets"] = {1, 2}  # ne s'écrit pas en JSON

        with mock.patch.dict(modules._branches, {"donnees": [casse, complete], "carte": [casse, badge]}):
            vu = donnees.build_data()
            self.assertEqual(set(vu), self.NOYAU - {"publication"} | {"livraisons"})  # comparé à sa production, pas à sa dernière version
            self.assertEqual(vu["livraisons"], [{"composant": "site", "version": "1.2.0"}])
            self.assertEqual((vues, vu["branches"][0]["badge"]), ([("tache/x", "tache/x", self.tache)], "à livrer"))
            self.assertEqual(len(self.logs), 2)  # l'échec d'un module se dit, et n'arrête ni les autres ni la page
            with mock.patch.dict(gardees._payload, body=None, at=0.0, busy=False):
                self.assertEqual(json.loads(donnees.data_payload())["livraisons"], vu["livraisons"])  # ce que le service envoie
        self.logs.clear()
        with mock.patch.dict(modules._branches, {"donnees": [illisible, complete]}):
            vu = donnees.build_data()
        self.assertEqual(set(vu), self.NOYAU - {"publication"} | {"livraisons"})  # comparé à sa production, pas à sa dernière version  # écartée seule : la page garde tout le reste
        self.assertEqual(self.logs, ["module (donnees) : « objets » écartée : TypeError"])

    def test_une_branche_de_livraison_n_est_jamais_une_tache_sans_pr(self):
        """Même ouverte dans un worktree, où un agent la prépare."""
        donnees.depot.brut("branch", "--no-track", "release/1.2", "origin/tache/x")
        with mock.patch.object(cartes, "worktree_info", lambda procs: {"tache/x": self.tache, "release/1.2": self.tache}):
            vus = {b["nom"]: b for b in donnees.build_data()["branches"]}
        self.assertEqual((vus["release/1.2"]["type"], vus["tache/x"]["type"], vus["release/1.2"]["livraison"]["etat"]), ("livraison", "active", None))

    def test_l_adresse_du_depot_vient_des_reglages_sinon_d_origin(self):
        self.assertEqual(donnees.adresse_du_depot(), "https://github.com/exemple/projet")
        with mock.patch.object(reglages, "DEPOT_GITHUB", ""):
            self.assertIsNone(donnees.adresse_du_depot())  # `origin` est ici un dossier : ce n'est pas GitHub
            for adresse, nom in (("git@github.com:exemple/autre.git\n", "autre"), ("https://github.com/exemple/autre\n", "autre"), ("https://github.com/exemple/mon.site.git\n", "mon.site")):
                with mock.patch.object(donnees.depot, "brut", return_value=adresse):
                    self.assertEqual(donnees.adresse_du_depot(), f"https://github.com/exemple/{nom}")  # un nom peut porter un point


if __name__ == "__main__":
    unittest.main()
