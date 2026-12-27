"""Une version que le propriétaire n'a pas vue ne reste pas validée : GitHub muet au mauvais moment, pas de crochet, une poussée ailleurs
(versions/valider.py, pr/pousser.py, installation/crochets.py). Et la validation, allumée d'elle-même, ne bloque aucun projet.

    python3 -m unittest tests.test_validation_gardee
"""

import contextlib
import io
import os
import subprocess
import tempfile
import time
import unittest
from unittest import mock

from atboard.discord import annonces
from atboard.pr import decider, pousser, regles, suivi, validation
from atboard.socle import commun, depot, reglages
from atboard.versions import donnees, valider
from installation import crochets, machine
from tests import test_installation, test_validation
from tests.aides import TETE, check, pr
from tests.test_pr import regler
from tests.test_validation import BROUILLON, GITHUB, SUITE, dit


class Geste(test_validation.Fini):
    """« Valider » quand GitHub se tait, ou refuse (relecture, R1)."""

    def setUp(self):
        super().setUp()
        self.pr, self.gestes = pr(**{**BROUILLON, "headRefName": "tache/tri"}), []
        self.muet, self.refuse, self.arrive = 0, "", None  # lectures sans réponse après le geste ; geste refusé ; tête arrivée entre-temps
        for objet, nom, valeur in ((valider.subprocess, "run", self.gh), (valider.apercus, "previews_opened", dict), (valider.gardees, "expire_payload", lambda: None),
                                   (valider.cache, "oublier", lambda _: None), (time, "sleep", lambda _: None)):  # fmt: skip
            patch = mock.patch.object(objet, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)

    def gh(self, cmd, **_):
        quoi = "undo" if "--undo" in cmd else cmd[2]
        if quoi == "view":
            if self.gestes and self.muet:
                self.muet -= 1
                raise subprocess.TimeoutExpired(cmd, 20)
            return subprocess.CompletedProcess(cmd, 0, valider.json.dumps(self.pr), "")
        self.gestes.append(quoi)
        if quoi == self.refuse:
            return subprocess.CompletedProcess(cmd, 1, "", "HTTP 502")
        self.pr["isDraft"] = quoi == "undo"
        self.pr["headRefOid"] = self.arrive or self.pr["headRefOid"]
        return subprocess.CompletedProcess(cmd, 0, "", "")

    def test_rien_ne_dit_que_c_est_cette_version_elle_n_est_pas_dite_validee(self):
        self.muet, self.arrive = 99, SUITE
        self.assertIsNotNone(valider.valider(7, TETE))
        self.assertEqual(validation.de(7)["sha"], TETE)  # notée quand même : le suivi verra que la PR prête n'est pas celle-là

    def test_un_silence_passager_se_relit(self):
        self.muet = 1
        self.assertIsNone(valider.valider(7, TETE))
        self.assertEqual((self.gestes, validation.de(7)["sha"]), (["ready"], TETE))

    def test_l_autre_version_reste_prete_si_github_refuse_de_la_defaire(self):
        self.arrive, self.refuse = SUITE, "undo"
        refus = valider.valider(7, TETE)
        self.assertEqual((self.gestes, validation.de(7).get("sha")), (["ready", "undo"], TETE))  # notée : le suivi recommence
        self.assertEqual(refus, valider.RESTEE)

    def test_un_geste_refuse_ne_laisse_rien(self):
        self.refuse = "ready"
        self.assertIn("GitHub a refusé : HTTP 502", valider.valider(7, TETE))
        self.assertEqual(validation.de(7), {})


class SansCrochet(test_validation.Branche):
    """Le suivi des PR refait après coup ce que le crochet n'a pas pu faire."""

    def setUp(self):
        super().setUp()
        self.remplacer(pousser.github, "fetch_pr_head", lambda vue: vue["headRefOid"])
        self.avant = {"7": {"sha": self.validee, "ci": "ok"}}

    def tour(self, **plus):
        """Ce que le tour en a fait : la PR est-elle encore prête ?"""
        self.gestes.clear()
        self.github["headRefOid"] = self.git("rev-parse", "HEAD")
        vue = pr(**{**self.github, "headRefName": "tache/t", **plus})
        with contextlib.redirect_stderr(io.StringIO()) as self.dite:
            pousser.rattraper([vue], self.avant)
        self.assertEqual(self.gestes, ["gh pr ready 7 --undo"] if vue["isDraft"] and not plus.get("isDraft") else [])
        return not vue["isDraft"]

    def test_un_changement_revient_a_l_essai(self):
        self.assertTrue(self.tour())  # la version validée elle-même
        self.travail("deux", {"api/src/x.ts": "h(2);\n"})
        with mock.patch.object(commun, "sh", side_effect=RuntimeError("HTTP 502")):
            self.assertTrue(self.tour())  # GitHub refuse : la note reste, le tour suivant recommence
        self.assertIn("validée à une autre version", self.dite.getvalue())
        self.assertFalse(self.tour())
        self.assertEqual(validation.de(7), {})

    def test_main_reprise_et_une_ci_corrigee_non(self):
        self.main_avance({"app/src/b.ts": "g(9);\n"})
        self.git("merge", "-q", "--no-edit", "origin/main")
        self.assertTrue(self.tour())
        reprise = self.git("rev-parse", "HEAD")
        self.assertEqual(validation.couvertes(validation.de(7)), [self.validee, reprise])
        self.avant = {"7": {"sha": reprise, "ci": "echec"}}  # la CI de la tête d'avant, notée par le tour précédent
        self.travail("les tests", {"app/src/a.test.ts": "x();\n"})
        self.assertTrue(self.tour())
        with mock.patch.object(depot, "gh", side_effect=AssertionError):  # couverte : plus rien à demander
            self.assertTrue(self.tour())

    def test_il_vient_de_valider_celle_ci(self):
        self.travail("deux", {"api/src/x.ts": "h(2);\n"})
        tete = self.git("rev-parse", "HEAD")

        def entre_temps(*_):
            validation.noter(7, "tache/t", tete, True)
            return dict(self.github)

        with mock.patch.object(depot, "gh", entre_temps):
            self.assertTrue(self.tour())
        self.assertEqual(validation.de(7)["sha"], tete)

    def test_rien_pour_les_autres(self):
        self.travail("deux", {"api/src/x.ts": "h(2);\n"})
        with mock.patch.object(depot, "gh", side_effect=AssertionError):
            self.tour(isDraft=True)
            self.assertTrue(self.tour(state="MERGED"))
            validation.oublier(7)
            self.assertTrue(self.tour())  # passée en prête à la main : comme avant
            regler(self, VALIDATION=False)
            validation.noter(7, "tache/t", self.validee, True)
            self.assertTrue(self.tour())

    def test_une_correction_glissee_dans_une_fusion_est_un_changement(self):
        """Relecture, R6 : la fusion de main, propre, amendée d'un changement."""
        self.main_avance({"app/src/b.ts": "g(9);\n"})
        self.git("merge", "-q", "--no-edit", "origin/main")
        self.travail("ignoré", {"api/src/x.ts": "h(2);\n"}, "--amend")
        self.assertTrue(self.poussee())

    def test_la_meme_branche_poussee_ailleurs_ne_touche_pas_la_pr(self):
        """Relecture, R7 : une sauvegarde, un fork."""
        self.travail("deux", {"api/src/x.ts": "h(2);\n"})
        tete = self.git("rev-parse", "HEAD")
        for adresse, touchee in (("https://github.com/quelquun/projet.git", False), ("/srv/sauvegarde.git", False), (f"git@github.com:{reglages.DEPOT_GITHUB}.git", True)):
            code, _ = dit(pousser.cmd_hook_pousser, [adresse, "refs/heads/tache/t", self.validee, tete])
            self.assertEqual((code, bool(self.gestes)), (0, touchee), adresse)
        self.assertEqual(GITHUB.count(reglages.DEPOT_GITHUB), 1)


class Tenir(test_installation.Banc):
    """La mise à jour automatique met le crochet d'accord avec sa version, sans installation relancée à la main."""

    def test_le_notre_se_complete_celui_d_un_autre_reste(self):
        ici, brut = f"{self.depot}/.git/hooks/pre-push", test_installation.lire("installation/pre-push")
        self.assertFalse(crochets.tenir(self.machine()))
        self.assertFalse(os.path.exists(ici))  # l'installation n'en a pas posé : le suivi n'en ajoute pas
        test_installation.ecrit(ici, brut, 0o755)  # tel que le copie l'installateur d'un projet
        self.assertTrue(crochets.tenir(self.machine()))
        self.assertEqual((test_installation.lire(ici), os.access(ici, os.X_OK)), (crochets._texte_pre_push(), True))
        self.assertIn("hook-pousser", test_installation.lire(ici))
        self.assertFalse(crochets.tenir(self.machine()))
        test_installation.ecrit(ici, "#!/bin/sh\n# celui du projet\n", 0o755)
        self.assertFalse(crochets.tenir(self.machine()))
        self.assertEqual(test_installation.lire(ici), "#!/bin/sh\n# celui du projet\n")

    def test_le_suivi_s_en_charge_et_ne_tombe_jamais_pour_lui(self):
        with mock.patch.object(crochets, "tenir", side_effect=[True, OSError("disque")]) as tenir, mock.patch.object(annonces, "ESSAI", False), contextlib.redirect_stderr(io.StringIO()) as dit_:
            with mock.patch.multiple(reglages, INSTALLE=False, CONFIG="/x/config.toml"):
                suivi.tenir_le_crochet()  # un outil qui n'est pas installé ne touche à aucun dépôt
            tenir.assert_not_called()
            with mock.patch.multiple(reglages, INSTALLE=True, CONFIG="/x/config.toml"):
                suivi.tenir_le_crochet()
                suivi.tenir_le_crochet()
        self.assertIsInstance(tenir.call_args.args[0], machine.Machine)
        self.assertEqual((tenir.call_count, "crochet pre-push : OSError" in dit_.getvalue()), (2, True))


class AucunProjetBloque(test_validation.Fini):
    """La validation est l'ordre ordinaire : « Valider » puis « Fusionner » restent possibles, quelle que soit la CI du projet."""

    def test_c_est_l_ordre_sans_rien_regler(self):
        with open(f"{os.path.dirname(os.path.dirname(os.path.abspath(__file__)))}/tests/config.toml", encoding="utf-8") as f:
            self.assertNotIn("validation", f.read())
        self.assertIs(self.defaut, True)

    def setUp(self):
        self.defaut = reglages.VALIDATION
        super().setUp()

    def test_sans_ci_ou_avec_une_ci_qui_tourne_sur_les_brouillons(self):
        verte = [check("Tests", "SUCCESS")]
        for nom, requise, controles in (("aucune CI", "", []), ("une CI sur les brouillons", "Tests", verte), ("la même, sans contrôle requis", "", verte)):
            with self.subTest(nom), mock.patch.multiple(reglages, CI_REQUISE=requise, CI_CONTROLES=()):
                brouillon = pr(**{**BROUILLON, "statusCheckRollup": controles})
                self.assertEqual([p.get("essai") for p in decider.pretes([brouillon], decider.taches())], [True])
                prete = {**brouillon, "isDraft": False}  # validée : aucun contrôle ne naît, et rien n'attend
                self.assertEqual((regles.ci_state(prete), regles.fusionnable(prete, reglages.RISQUE_DEFAUT)), ("ok", True))
                self.assertEqual([p.get("essai") for p in decider.pretes([prete], decider.taches())], [None])

    def test_une_seule_pr_illisible_ne_prive_pas_la_page_des_autres(self):
        """Relecture, R9 : git garde un worktree dont le dossier a disparu, et le questionner échoue."""
        with mock.patch.object(decider, "pas_a_essayer", side_effect=[NotADirectoryError("/w/tri"), subprocess.TimeoutExpired("git", 10), None]):
            self.assertEqual([donnees.a_essayer(pr(**BROUILLON), []) for _ in range(3)], [False, False, True])
        self.assertEqual(self.dit, ["PR #7 à essayer ? NotADirectoryError", "PR #7 à essayer ? TimeoutExpired"])


class DossierDisparu(test_validation.Depot):
    def test_un_vrai_worktree_dont_le_dossier_a_disparu(self):
        with tempfile.TemporaryDirectory() as racine:
            wt = f"{racine}/tri"
            self.git("worktree", "add", "-q", "-b", "tache/tri", wt)
            commun.sh("rm", "-r", wt)
            self.assertIn("tache/tri", self.git("worktree", "list"))
            vue = pr(**{**BROUILLON, "headRefName": "tache/tri", "headRefOid": self.git("rev-parse", "tache/tri")})
            regler(self, VALIDATION=True, REGISTRE=f"{racine}/registre")
            with mock.patch.object(depot, "worktrees", lambda: [{"nom": "tri", "branche": "tache/tri", "chemin": wt}]), mock.patch.object(pousser.github, "fetch_pr_head", lambda v: v["headRefOid"]), \
                    mock.patch.object(decider, "au_travail", lambda *_: False):
                self.assertTrue(donnees.a_essayer(vue, [("tri", "tache/tri", False, None)]))


if __name__ == "__main__":
    unittest.main()
