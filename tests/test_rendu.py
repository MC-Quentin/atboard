"""Une PR se voit-elle ? Un vrai dépôt, des commits, des déclarations et des captures (pr/rendu.py).

Le site d'un projet inventé : `app/` et `packages/`, qu'un de ses modules sait servir à l'essai (les réglages de
tests/test_pr.py)."""

import contextlib
import io
import os
import subprocess
import tempfile
import unittest
from unittest import mock

from atboard.captures import images
from atboard.pr import attendre, github, regles, rendu
from atboard.socle import cache, commun, depot, reglages
from atboard.taches import liste, trouver
from tests.test_pr import PROJET, capable, regler

RAISON = "calcul déplacé dans un worker"


class Depot(unittest.TestCase):
    """main, et la branche d'une tâche : ce que l'agent commite, le verdict qu'en tire la page."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ici = f"{tmp.name}/depot"
        os.makedirs(self.ici)
        regler(self, **PROJET)
        capable(self, "apercu")
        for nom, valeur in (("MAIN", self.ici), ("STATE", tmp.name), ("CAPTURES", f"{tmp.name}/captures")):
            self.remplacer(reglages, nom, valeur)
        self.remplacer(rendu, "DECLARATIONS", f"{tmp.name}/rendu-declare.json")
        self.remplacer(rendu, "OUVERTS", f"{tmp.name}/apercus-ouverts.json")
        self.remplacer(cache, "cached", lambda cle, duree, calcul: calcul())
        self.remplacer(depot, "worktrees", lambda: [{"nom": "t", "branche": "tache/t", "chemin": self.ici}])
        self.git("init", "-q", "-b", "main")
        self.main = self.commit({"app/src/a.ts": "// un\nf(1);\n", "app/src/b.ts": "g();\n", "api/src/x.ts": "h();\n", "sql/x.sql": "select 1;\n"})
        self.git("update-ref", "refs/remotes/origin/main", "main")
        self.git("checkout", "-q", "-b", "tache/t")

    def remplacer(self, module, nom, valeur):
        patch = mock.patch.object(module, nom, valeur)
        patch.start()
        self.addCleanup(patch.stop)

    def git(self, *args):
        env = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", **{f"GIT_{q}_{k}": "t@t" for q in ("AUTHOR", "COMMITTER") for k in ("NAME", "EMAIL")}}
        return subprocess.run(["git", *args], cwd=self.ici, check=True, capture_output=True, text=True, env=env).stdout.strip()

    def commit(self, fichiers):
        for chemin, texte in fichiers.items():
            os.makedirs(os.path.dirname(f"{self.ici}/{chemin}"), exist_ok=True)
            with open(f"{self.ici}/{chemin}", "w") as f:
                f.write(texte)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")
        return self.git("rev-parse", "HEAD")

    def verdict(self, commit=None, **pr):
        return rendu.examiner({"number": 7, "headRefName": "tache/t", **pr}, commit or self.git("rev-parse", "HEAD"))

    def capture(self, avant, apres, cible="/vision", **plus):
        photo = lambda nom: nom and {"image": f"{nom}.webp", "mini": f"{nom}-mini.webp"}  # noqa: E731
        vue = {"nom": "Vision", "avant": photo(avant), "etats": [photo(apres)], "vue": {"cible": cible}, **plus}
        commun.ecrire_json(f"{images.dossier('t')}/index.json", {"series": 1, "vues": [vue]})


class Site(Depot):
    def test_commentaires_tests_documentation_et_le_reste_du_depot(self):
        for fichiers in ({"app/src/a.ts": "// deux\nf(1);\n"}, {"app/src/a.test.ts": "x();\n"}, {"app/README.md": "x\n"}, {"api/src/x.ts": "h(2);\n"},
                         {"sql/x.sql": "select 2;\n"}, {"page/js/a.js": "x();\n"}):  # fmt: skip
            self.commit(fichiers)
            self.assertEqual(self.verdict(), {"site": False, "invisible": None, "ecartee": None}, fichiers)
        self.commit({"app/src/b.ts": "g(2);\n"})
        self.assertTrue(self.verdict()["site"])

    def test_un_fichier_ajoute_retire_ou_aux_droits_changes_est_du_code(self):
        neuf = self.commit({"app/src/routes/(app)/[id]/+page.ts": "// rien encore\n"})
        self.assertEqual(rendu.site_change(neuf), "app/src/routes/(app)/[id]/+page.ts")
        self.git("reset", "-q", "--hard", "main")
        self.git("rm", "-q", "app/src/b.ts")
        self.git("commit", "-q", "-m", "x")
        self.assertTrue(self.verdict()["site"])
        self.git("reset", "-q", "--hard", "main")
        self.git("update-index", "--chmod=+x", "app/src/b.ts")
        self.git("commit", "-q", "-m", "x")
        self.assertTrue(self.verdict()["site"])

    def test_sans_reponse_de_git_ou_sans_tete_ca_se_voit(self):
        self.commit({"app/README.md": "x\n"})
        self.assertTrue(rendu.examiner({"headRefName": "tache/t"}, None)["site"])
        self.assertTrue(self.verdict("f" * 40)["site"])
        with mock.patch.object(depot, "essayer", return_value=None):
            self.assertTrue(self.verdict("f" * 40)["site"])


class EnMots(Depot):
    """Le bilan du jour, le point quotidien et `atboard taches --json`."""

    def test_ce_que_la_fusion_demandera(self):
        def dire(risque):
            tete = self.git("rev-parse", "HEAD")
            return rendu.a_faire({"number": 7, "headRefName": "tache/t", "headRefOid": tete, "labels": [{"name": f"risque:{risque}"}]})

        self.commit({"api/src/x.ts": "h(2);\n"})
        self.assertEqual((dire("moyen"), dire("eleve")), (["accord explicite"], ["accord explicite"]))
        rendu.declarer(self.commit({"app/src/b.ts": "g(2);\n"}), RAISON)
        self.assertEqual(dire("moyen"), ["accord explicite"])
        self.commit({"app/src/b.ts": "g(3);\n"})
        self.assertEqual(dire("moyen"), ["aperçu conseillé", "accord explicite"])
        with mock.patch.object(github, "fetch_pr_head", side_effect=subprocess.TimeoutExpired("git", 1)), mock.patch.object(commun, "dire"):
            self.assertEqual(dire("eleve"), ["aperçu conseillé", "accord explicite"])  # git muet : rien n'est dispensé
        commun.ecrire_json(rendu.OUVERTS, {self.git("rev-parse", "HEAD"): 1})
        self.assertEqual(dire("moyen"), ["accord explicite"])  # ouvert : il ne se conseille plus


class Declaration(Depot):
    def setUp(self):
        super().setUp()
        self.tete = self.commit({"app/src/a.ts": "// un\nf(2);\n"})

    def test_vaut_pour_ce_commit_et_ceux_qui_ne_changent_pas_le_site(self):
        self.assertEqual(self.verdict(), {"site": True, "invisible": None, "ecartee": None})
        rendu.declarer(self.tete, RAISON)
        self.assertEqual(self.verdict()["invisible"], RAISON)
        self.commit({"app/src/a.ts": "// trois\nf(2);\n", "api/src/x.ts": "h(3);\n", "app/README.md": "x\n"})
        self.assertEqual(self.verdict()["invisible"], RAISON)

    def test_perimee_des_que_le_site_change(self):
        rendu.declarer(self.tete, RAISON)
        for fichiers in ({"app/src/a.ts": "// un\nf(3);\n"}, {"app/src/b.ts": "g(2);\n"}, {"app/src/a.ts": "// un\nf(1);\n", "app/src/b.ts": "g(2);\n"}):
            apres = self.commit(fichiers)
            self.assertEqual(self.verdict(), {"site": True, "invisible": None, "ecartee": "le site a changé depuis"})
        rendu.declarer(apres, RAISON)  # refaite : elle vaut de nouveau
        self.assertEqual(self.verdict()["invisible"], RAISON)
        rendu.declarer(apres, "")  # reprise
        self.assertEqual(self.verdict(), {"site": True, "invisible": None, "ecartee": None})

    def test_main_fusionnee_dans_la_branche_ne_l_annule_pas_un_rebase_si(self):
        rendu.declarer(self.tete, RAISON)
        self.git("checkout", "-q", "main")
        self.commit({"app/src/b.ts": "g(9);\n"})
        self.git("update-ref", "refs/remotes/origin/main", "main")
        self.git("checkout", "-q", "tache/t")
        self.git("merge", "-q", "--no-edit", "main")
        self.assertEqual(self.verdict()["invisible"], RAISON)
        self.git("reset", "-q", "--hard", self.tete)
        self.git("rebase", "-q", "main")
        self.assertIsNone(self.verdict()["invisible"])

    def test_contredite_par_les_captures_du_site(self):
        rendu.declarer(self.tete, RAISON)
        self.capture("a", "b")
        self.assertEqual(self.verdict(), {"site": True, "invisible": None, "ecartee": "les captures montrent «\u00a0Vision\u00a0»"})
        self.capture(None, "b")  # une page neuve
        self.assertIsNone(self.verdict()["invisible"])
        self.capture("a", "b", "plan", prise="1")  # une vue que le module du projet nomme d'un mot, prise par son app
        self.assertIsNone(self.verdict()["invisible"])
        self.capture("a", "b", "/var/tmp/rendu.png")  # hors du dépôt : on ne sait pas ce que c'est
        self.assertIsNone(self.verdict()["invisible"])
        self.capture("a", "b", "app/src/routes/+page.svelte")  # un fichier du site
        self.assertIsNone(self.verdict()["invisible"])
        for muette in (("a", "a"), ("a", "b", "docs/schema.html"), ("a", "b", "outil/page/index.html")):  # identiques, ou un fichier du dépôt qui n'est pas du site
            self.capture(*muette)
            self.assertEqual(self.verdict()["invisible"], RAISON, muette)
        self.capture(None, "b", "plan", prise="1")  # une vue prise par l'app sans avant : rien à comparer
        self.assertEqual(self.verdict()["invisible"], RAISON)

    def test_des_captures_illisibles_n_absolvent_pas(self):
        rendu.declarer(self.tete, RAISON)
        commun.ecrire_json(f"{images.dossier('t')}/index.json", {"series": 1, "vues": [{"nom": "x"}]})
        with mock.patch.object(commun, "dire"):
            self.assertEqual(self.verdict()["ecartee"], "captures illisibles")

    def test_celle_d_une_autre_branche_ne_sert_pas(self):
        rendu.declarer(self.tete, RAISON)
        self.git("checkout", "-q", "-b", "tache/u", "main")
        self.commit({"app/src/a.ts": "// un\nf(4);\n"})
        self.assertIsNone(self.verdict(headRefName="tache/u")["invisible"])


class Commande(Declaration):
    """`atboard se-voit`, dans le worktree."""

    def dire(self, *argv):
        sortie, erreur = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(sortie), contextlib.redirect_stderr(erreur), \
                mock.patch.object(trouver, "task_here", lambda nom: depot.worktrees()[0]):  # fmt: skip
            try:
                code = liste.cmd_se_voit(list(argv))
            except SystemExit as exc:
                code = exc.code
        return code, sortie.getvalue() + erreur.getvalue()

    def test_non_avec_sa_raison_puis_oui(self):
        self.assertEqual(self.dire("non")[0], 2)
        self.assertEqual(self.dire("non", "rien")[0], 2)
        self.assertEqual(self.dire("non", "Calcul déplacé dans un worker.")[0], 0)
        self.assertEqual(self.verdict()["invisible"], RAISON)
        self.assertEqual(self.dire("oui")[0], 0)
        self.assertIsNone(self.verdict()["invisible"])

    def test_refusee_si_le_travail_n_est_pas_commite_ou_si_une_capture_dit_le_contraire(self):
        with open(f"{self.ici}/app/src/b.ts", "a") as f:
            f.write("k();\n")
        code, dit = self.dire("non", RAISON)
        self.assertEqual((code, "app/src/b.ts" in dit), (2, True))
        self.git("checkout", "-q", "app/src/b.ts")
        self.capture("a", "b")
        code, dit = self.dire("non", RAISON)
        self.assertEqual((code, "« Vision »" in dit), (2, True))
        self.assertIsNone(rendu.declaration(self.tete))

    def test_inutile_si_le_site_ne_change_pas(self):
        self.git("reset", "-q", "--hard", "main")
        self.commit({"api/src/x.ts": "h(2);\n"})
        self.assertIn("rien à déclarer", self.dire("non", RAISON)[1])
        self.assertEqual(commun.lire_json(rendu.DECLARATIONS), {})


class SansSite(Depot):
    """`[pr] site` vide : rien ne se regarde, quoi que la PR change, quoi que l'agent déclare ou capture."""

    def setUp(self):
        super().setUp()
        regler(self, SITE=None)

    def test_rien_a_regarder_jamais(self):
        tete = self.commit({"app/src/b.ts": "g(2);\n", "index.html": "<p>x</p>\n"})
        self.assertEqual(self.verdict(), {"site": False, "invisible": None, "ecartee": None})
        self.assertIsNone(rendu.site_change(tete))
        self.capture("a", "b")
        self.assertEqual(self.verdict(), {"site": False, "invisible": None, "ecartee": None})
        vue = {"number": 7, "headRefName": "tache/t", "headRefOid": tete, "labels": [{"name": "risque:moyen"}]}
        self.assertEqual(rendu.a_faire(vue), [])
        self.assertEqual(rendu.a_faire({**vue, "labels": [{"name": "risque:eleve"}]}), ["accord explicite"])
        self.assertIsNone(attendre.dire_rendu(vue))
        with mock.patch.object(github, "fetch_pr_head", side_effect=subprocess.TimeoutExpired("git", 1)), mock.patch.object(commun, "dire"):
            self.assertEqual(rendu.a_faire(vue), ["accord explicite"])  # git muet : on ignore ses fichiers, pas son site, il n'en a pas

    def test_ce_que_dit_pr_attendre_d_un_projet_qui_a_un_site(self):
        regler(self, SITE=PROJET["SITE"])
        tete = self.commit({"api/src/x.ts": "h(2);\n"})
        vue = {"number": 7, "headRefName": "tache/t", "headRefOid": tete}
        self.assertIn("rien du site ne change", attendre.dire_rendu(vue).lower())
        tete = self.commit({"app/src/b.ts": "g(2);\n"})
        self.assertTrue(regles.du_site("app/src/b.ts"))
        self.assertNotIn("rien du site ne change", attendre.dire_rendu({**vue, "headRefOid": tete}).lower())


class SansApercu(Depot):
    """Un site, mais aucun module du projet ne sait en servir un commit à l'essai : ce qui se voit se dit encore, et rien n'en
    est demandé au propriétaire."""

    def setUp(self):
        super().setUp()
        capable(self)

    def vue(self, tete, risque="moyen"):
        return {"number": 7, "headRefName": "tache/t", "headRefOid": tete, "labels": [{"name": f"risque:{risque}"}]}

    def test_ce_qui_se_voit_reste_dit_rien_n_est_demande(self):
        tete = self.commit({"app/src/b.ts": "g(2);\n"})
        self.assertEqual(self.verdict(), {"site": True, "invisible": None, "ecartee": None})
        self.assertEqual((rendu.a_faire(self.vue(tete)), rendu.a_faire(self.vue(tete, "eleve"))), ([], ["accord explicite"]))
        self.assertIsNone(attendre.dire_rendu(self.vue(tete)))  # `atboard pr-attendre` n'annonce aucun aperçu
        rendu.declarer(tete, RAISON)
        self.assertEqual(self.verdict()["invisible"], RAISON)  # ce que l'agent déclare se lit toujours
        tete = self.commit({"api/src/x.ts": "h(2);\n", "app/src/b.ts": "g(3);\n"})
        self.assertEqual(rendu.a_faire(self.vue(tete)), ["accord explicite"])  # ce que règle `hors_apercu` demande toujours l'accord
        with mock.patch.object(github, "fetch_pr_head", side_effect=subprocess.TimeoutExpired("git", 1)), mock.patch.object(commun, "dire"):
            self.assertEqual(rendu.a_faire(self.vue(tete)), ["accord explicite"])  # git muet : l'accord, pas un aperçu que personne n'ouvrirait

    def test_le_jour_ou_un_module_sait_servir_un_commit(self):
        tete = self.commit({"app/src/b.ts": "g(2);\n"})
        capable(self, "apercu")
        self.assertEqual(rendu.a_faire(self.vue(tete)), ["aperçu conseillé"])
        self.assertIn("conseillé au propriétaire", attendre.dire_rendu(self.vue(tete)))


if __name__ == "__main__":
    unittest.main()
