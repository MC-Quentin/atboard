"""GitHub refuse de lancer un travail (plus de minutes, paiement refusé) : ce n'est pas un échec du code, et personne ne le fait corriger."""

import contextlib
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from atboard.discord import annonces, niveaux
from atboard.pr import annoncer, attendre, bilan, controles, decider, refus, regles, suivi, validation
from atboard.socle import commun, depot, reglages
from atboard.versions import cartes
from tests import aides
from tests.test_pr import regler

PAIEMENT = "The job was not started because recent account payments have failed or your spending limit needs to be increased. Please check the 'Billing & plans' section in your settings"
BUDGET = "The job was not started because an Actions budget is preventing further use."
BLOQUE = "The job was not started because your account is locked due to a billing issue."


def rate(nom, travail):
    return {**aides.check(nom, "FAILURE"), "detailsUrl": f"https://github.com/exemple/projet/actions/runs/1/job/{travail}"}


class AvecGithub(unittest.TestCase):
    def setUp(self):
        dossier = tempfile.TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        regler(self, STATE=dossier.name, SUIVI=f"{dossier.name}/suivi.json")
        refus._sus.clear(), refus._muets.clear()
        self.travaux, self.demandes = {}, []  # n° du travail → (ses étapes, ses annotations)
        patch = mock.patch.object(depot, "gh", self.gh)
        patch.start()
        self.addCleanup(patch.stop)

    def gh(self, _api, route, **_):
        self.demandes.append(route)
        vu = self.travaux.get(route.split("/")[4 if "check-runs" in route else 5])
        if vu is None:
            return None  # GitHub muet
        return [{"path": ".github", "annotation_level": "failure", "message": m} for m in vu[1]] if "annotations" in route else {"steps": vu[0]}

    def pr(self, *controles, **plus):
        return aides.pr(title="t", url="https://example.org/pr/7", headRefName="tache/tri", statusCheckRollup=[*controles], **plus)


class Regle(AvecGithub):
    def test_un_travail_jamais_lance_n_est_pas_un_echec(self):
        for n, (annonce, mot) in enumerate(((PAIEMENT, "paiement refusé"), (BUDGET, "budget"), (BLOQUE, "compte bloqué"), ("The job was not started because of moonlight", "moonlight"))):
            self.travaux[f"4{n}"] = ([], [annonce])
            vue = self.pr(rate(reglages.CI_REQUISE, f"4{n}"))
            self.assertEqual((regles.ci_state(vue), regles.failed_checks(vue), regles.ci_summary(vue)), ("refusee", [], "CI pas lancée"))
            self.assertIn(mot, regles.dire_refus(vue))
            self.assertEqual(regles.echecs_notes(vue, None), [])  # rien à dire « corrigé » plus tard
            self.assertIn("GitHub n'a pas lancé les tests", regles.merge_refusal(vue, aides.TETE, True, []))  # et pas fusionnable pour autant
            self.assertFalse(regles.fusionnable(vue, "faible"))

    def test_un_vrai_echec_le_reste(self):
        self.travaux.update({"1": ([{"name": "tests"}], [PAIEMENT]), "2": ([], ["Process completed with exit code 1."]), "4": ([], [PAIEMENT])})
        self.assertEqual(regles.ci_state(self.pr(rate("Tests", "1"))), "echec")  # une étape a tourné : la phrase est celle d'un test
        self.assertEqual(regles.ci_state(self.pr(rate("Tests", "2"))), "echec")
        self.assertEqual(regles.ci_state(self.pr(rate("Tests", "3"))), "echec")  # GitHub muet : on ne devine pas
        deux = self.pr(rate("Tests", "2"), rate("Construction", "4"))
        self.assertEqual((regles.ci_state(deux), [c["nom"] for c in regles.failed_checks(deux)]), ("echec", ["Tests"]))
        ailleurs = {**aides.check("Tests", "FAILURE"), "detailsUrl": "https://ci.example.org/job/4"}
        self.assertEqual(regles.ci_state(self.pr(ailleurs)), "echec")

    def test_github_n_est_demande_qu_une_fois(self):
        self.travaux["4"] = ([], [PAIEMENT])
        vue = self.pr(rate("Tests", "4"), rate("Muet", "5"))
        for _ in range(3):
            regles.ci_state(vue)
        self.assertEqual(len(self.demandes), 3)  # le travail, son annotation, et un seul essai auprès d'un GitHub muet
        refus._sus.clear()  # un autre programme : la réponse est sur le disque
        self.assertEqual(refus.raison(rate("Tests", "4")), regles.refus_de_github(vue)["raison"])
        self.assertEqual(len(self.demandes), 3)
        self.assertEqual(regles.ci_state(self.pr(aides.check("Tests", "SUCCESS"), aides.REQUIS)), "attente")
        self.assertEqual(len(self.demandes), 3)  # rien n'a échoué : rien à demander

    def test_une_page_a_l_essai_n_ecrit_rien(self):
        self.travaux["4"] = ([], [PAIEMENT])
        regler(self, ESSAI=True)
        self.assertTrue(refus.raison(rate("Tests", "4")))
        self.assertEqual(os.listdir(reglages.STATE), [])


class Dites(AvecGithub):
    """Partout où l'état de la CI se dit."""

    def setUp(self):
        super().setUp()
        self.travaux["4"] = ([], [PAIEMENT])
        self.vue = self.pr(aides.REQUIS, rate("Tests et construction", "4"))

    def test_l_agent_n_est_pas_averti(self):
        validation.noter(7, "tache/tri", aides.TETE, True)
        with mock.patch.object(commun, "sh") as lance, mock.patch.object(annonces, "ESSAI", False), mock.patch.object(decider, "taches", lambda: [("tri", "tache/tri", False, None)]):
            suivi.avertir_des_echecs([self.vue])
        lance.assert_not_called()

    def test_les_controles_le_disent(self):
        ci = controles.de(self.vue)[0]
        self.assertEqual((ci["etat"], ci["reserve"]), ("non_fait", "tests pas lancés par GitHub"))
        self.assertIn("Le code n'y est pour rien", ci["dit"])
        carte = cartes.pr_summary(self.vue)
        self.assertEqual((carte["ci"], carte["echecs"], carte["refus"]["url"]), ("refusee", [], self.vue["statusCheckRollup"][1]["detailsUrl"]))

    def test_discord_et_le_bilan(self):
        dits, notes = [], {"0": {}}
        with mock.patch.object(niveaux, "signaler", lambda genre, texte: dits.append((genre, texte))):
            suivi.evenements([self.pr(aides.REQUIS)], notes)
            for _ in range(2):
                suivi.evenements([self.vue], notes)
        self.assertEqual([genre for genre, _ in dits], ["pr", "ci"])  # une fois
        self.assertIn("GitHub n'a pas lancé les tests", dits[-1][1])
        self.assertNotIn("echecs", notes["7"])
        self.assertIn("GitHub n'a pas lancé les tests", annoncer._etape(self.vue, None))
        self.assertEqual(bilan._agents([self.vue], set()), ([], ["#7 t (tests pas lancés par GitHub)"]))

    def test_l_agent_qui_attend_sa_ci_s_arrete(self):
        sortie = io.StringIO()
        with mock.patch.object(commun, "run", return_value=json.dumps(self.vue)), contextlib.redirect_stdout(sortie):
            self.assertEqual(attendre.cmd_pr_attendre(["7"]), 3)
        self.assertIn("n'y change rien", sortie.getvalue())


if __name__ == "__main__":
    unittest.main()
