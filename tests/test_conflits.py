"""Un conflit avec main se voit dès que main bouge, avec ses fichiers, et se dit en français (atboard/pr/conflits.py, versions/fusion.py).

    python3 -m unittest tests.test_conflits
"""

import json
import os
import subprocess
import tempfile
import time
import unittest
from unittest import mock

from atboard.pr import conflits, github, regles, rendu
from atboard.socle import cache, reglages
from atboard.versions import donnees, echanges, fusion, gardees, publication, quotas
from tests.aides import pr

ENV = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1", **{f"GIT_{qui}_{quoi}": x for qui in ("AUTHOR", "COMMITTER") for quoi, x in (("NAME", "Ada"), ("EMAIL", "ada@example.org"))}}


class Depot(unittest.TestCase):
    """Un dépôt et son GitHub : `tri` et `filtre` partent du même main ; `tri` y est entrée, et `filtre` a changé la même ligne."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.loin, self.ici = f"{tmp.name}/loin.git", f"{tmp.name}/ici"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", self.loin], env=ENV, check=True)
        subprocess.run(["git", "clone", "-q", self.loin, self.ici], env=ENV, check=True, capture_output=True)
        self.commit("main", {"liste.txt": "a\n", "vue é.txt": "a\n", "aide.txt": "a\n"})
        self.tri, self.filtre = self.commit("tri", {"liste.txt": "tri\n", "vue é.txt": "tri\n"}), self.commit("filtre", {"liste.txt": "filtre\n", "vue é.txt": "filtre\n"})
        self.aide = self.commit("aide", {"aide.txt": "b\n"})
        self.avant = self.git("rev-parse", "origin/main")
        for objet, nom, valeur in ((reglages, "MAIN", self.ici), (cache, "_cache", {}), (github, "_incertaines", {}), (conflits, "_VUS", cache.Recents(9))):
            patch = mock.patch.object(objet, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.ici, env=ENV, check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, branche, fichiers):
        self.git("checkout", "-q", *(["-B", "main"] if branche == "main" else ["-b", branche, "main"]))
        for nom, texte in fichiers.items():
            with open(f"{self.ici}/{nom}", "w", encoding="utf-8") as f:
                f.write(texte)
        self.git("add", ".")
        self.git("commit", "-qm", branche)
        self.git("push", "-q", "origin", branche)
        return self.git("rev-parse", "HEAD")

    def fusionner_ailleurs(self):
        """`tri` entre dans main sur GitHub ; ce dépôt ne le sait pas encore."""
        subprocess.run(["git", "update-ref", "refs/heads/main", self.tri], cwd=self.loin, env=ENV, check=True)


class Fichiers(Depot):
    def test_les_fichiers_en_cause(self):
        self.assertEqual(conflits.fichiers(self.tri, self.filtre), ["liste.txt", "vue é.txt"])
        self.assertEqual((conflits.fichiers(self.tri, self.aide), conflits.fichiers(self.avant, self.filtre)), ([], []))
        self.assertIsNone(conflits.fichiers(self.tri, "f" * 40))  # git ne connaît pas ce commit : on ne dit rien
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_avec_le_main_de_l_instant(self):
        self.assertEqual(conflits.avec_main(self.filtre), [])
        self.fusionner_ailleurs()
        self.assertEqual(conflits.avec_main(self.filtre), ["liste.txt", "vue é.txt"])

    def test_nommer(self):
        self.assertEqual([conflits.nommer(list("abcdef")[:n]) for n in (1, 4, 5, 6)], ["a", "a, b, c, d", "a, b, c, d et 1 autre", "a, b, c, d et 2 autres"])


class Fusionner(Depot):
    def fusion(self, tete, sortie="", code=0):
        vue, vrai = {**pr(), "number": 7, "headRefOid": tete, "headRefName": "filtre", "isCrossRepository": False}, subprocess.run
        lancer, self.essais = subprocess.Popen, []

        def run(cmd, **kw):
            if cmd[0] != "gh":
                return vrai(cmd, **kw)
            if cmd[2] == "merge":
                self.essais.append(cmd)
                return subprocess.CompletedProcess(cmd, code, "", sortie)
            return subprocess.CompletedProcess(cmd, 0, json.dumps(vue), "")

        with mock.patch.object(subprocess, "run", run), mock.patch.object(subprocess, "Popen", lambda cmd, **kw: lancer(cmd, **kw) if cmd[0] == "git" else mock.Mock()), mock.patch.object(regles, "merge_refusal", return_value=None), mock.patch.object(rendu, "examiner", return_value=None), \
                mock.patch.object(echanges, "close_conversation", return_value=None), mock.patch.object(regles, "installe", return_value=False), mock.patch.object(publication, "oublier"):  # fmt: skip
            return fusion.merge_pr(7, tete, True, True)

    def test_un_conflit_se_dit_avant_d_essayer(self):
        self.fusionner_ailleurs()
        cache.cached("prs", 45, lambda: ["ancien"])
        self.assertEqual(self.fusion(self.filtre), ({"conflit": ["liste.txt", "vue é.txt"]}, "elle est en conflit avec main (liste.txt, vue é.txt)"))
        self.assertEqual((self.essais, "prs" in cache._cache), ([], False))  # rien n'est parti chez GitHub, et la carte se relit

    def test_apres_une_fusion_l_etat_des_autres_se_redemande(self):
        for cle in ("prs", "remote", "autre"):
            cache.cached(cle, 45, lambda: 1)
        self.assertEqual(self.fusion(self.filtre), ({"conversation": None, "installation": None}, None))
        self.assertEqual((len(self.essais), {"prs", "remote"} & set(cache._cache)), (1, set()))
        self.assertIn("autre", cache._cache)

    def test_ce_que_github_refuse_se_dit_en_francais(self):
        for anglais, clair in (("X Pull request #7 is not mergeable: the base branch policy prohibits the merge.", "les règles de la branche main"),
                               ("GraphQL: Head branch was modified. Review and try the merge again.", "la PR a changé depuis"), ("error connecting: could not resolve host", "GitHub ne répond pas"),
                               ("un refus inconnu", "GitHub refuse : un refus inconnu"), ("", "GitHub refuse, sans dire pourquoi")):  # fmt: skip
            suite, erreur = self.fusion(self.filtre, anglais, 1)
            self.assertIsNone(suite)
            self.assertIn(clair, erreur)
        dit = "X Pull request #7 is not mergeable: the merge commit cannot be cleanly created."
        self.assertEqual(self.fusion(self.filtre, dit, 1), ({"conflit": []}, "elle est en conflit avec main"))  # git, ici, n'a pas su dire où


class Relire(Depot):
    def liste(self, mergeable, tete=None):
        return [{**pr(), "number": 7, "title": "feat: filtrer", "url": "https://example.org/pull/7", "headRefName": "filtre", "headRefOid": tete or self.filtre, "mergeable": mergeable}]

    def donnees(self, prs):
        with mock.patch.object(quotas, "refresh_quotas"), mock.patch.object(github, "refresh_remote", return_value=None), mock.patch.object(github, "github_prs", return_value=prs), \
                mock.patch.object(donnees, "noter_ce_qui_attend"), mock.patch.object(donnees.publication, "constater", return_value=None):  # fmt: skip
            lu = donnees.build_data()
        return lu["a_relire"], next(b["pr"] for b in lu["branches"] if b["pr"])

    def test_la_carte_le_dit_avant_github(self):
        relire, vue = self.donnees(self.liste("UNKNOWN"))
        self.assertEqual((relire, vue["conflit"], vue.get("conflits"), vue["fusionnable"]), (True, False, None, True))
        self.fusionner_ailleurs()
        self.git("fetch", "-q", "origin")
        prs = self.liste("UNKNOWN")
        relire, vue = self.donnees(prs)
        self.assertEqual((relire, vue["conflit"], vue["conflits"], vue["fusionnable"]), (True, True, ["liste.txt", "vue é.txt"], False))
        self.assertEqual(prs[0]["mergeable"], "UNKNOWN")  # ce que GitHub a dit reste ce qu'il a dit
        self.assertFalse(self.donnees(self.liste("CONFLICTING"))[0])

    def test_relue_jusqu_a_ce_que_github_le_sache_mais_pas_sans_fin(self):
        now = time.monotonic()
        with mock.patch.object(time, "monotonic", lambda: now):
            self.assertEqual([github.a_relire(self.liste(x)) for x in ("MERGEABLE", "UNKNOWN")] + [github.a_relire(None)], [False, True, False])
            github.a_relire(self.liste("UNKNOWN"))
            now += github.CALCUL + 1
            self.assertFalse(github.a_relire(self.liste("UNKNOWN")))
            self.assertTrue(github.a_relire(self.liste("UNKNOWN", self.tri)))  # une version poussée depuis : il recommence

    def test_les_pr_et_les_donnees_se_gardent_alors_moins_longtemps(self):
        for etat, duree in (("UNKNOWN", 5), ("MERGEABLE", 45)):
            cache.vider()
            with mock.patch.object(github, "gh_prs", lambda *a, etat=etat: self.liste(etat)):
                github.github_prs()
            self.assertAlmostEqual(cache._cache["prs"][1] - time.monotonic(), duree, delta=2)
        for vite, refait in ((True, 1), (False, 0)):
            faits = []
            with mock.patch.dict(gardees._payload, body=b"{}", at=time.monotonic() - 10, busy=False, vite=vite), mock.patch.object(donnees.threading, "Thread", lambda **kw: mock.Mock(start=lambda: faits.append(1))):
                donnees.data_payload()
            self.assertEqual(len(faits), refait)

    def test_un_calcul_parti_avant_un_geste_ne_passe_pas_pour_neuf(self):
        for geste, neuf in ((gardees.expire_payload, False), (lambda: None, True)):
            with mock.patch.dict(gardees._payload), mock.patch.object(donnees, "build_data", lambda geste=geste: geste() or {}):
                donnees._recompute()
                self.assertEqual(gardees._payload["at"] > 0, neuf)


if __name__ == "__main__":
    unittest.main()
