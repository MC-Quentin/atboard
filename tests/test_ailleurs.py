"""Ce que vaut, pour la fusion, un passage des tests hors de GitHub (atboard/pr/regles.py) : pour CE commit, là où le propriétaire l'a choisi, sous
son nom à lui.

    python3 -m unittest tests.test_ailleurs"""

import json
import os
import subprocess
import tempfile
import time
import unittest
from unittest import mock

from atboard.ci import lieux, passages
from atboard.contexte import constats
from atboard.pr import annoncer, controles, regles
from atboard.pr import tests as pr_tests
from atboard.relecture import points
from atboard.socle import commun, reglages, systeme
from tests import NODE, OUTIL, aides
from tests.test_pr import regler

AUTRE = "b" * 40
NOM = "Tests, cette machine"
CODE = ["src/a.py"]


class Ailleurs(unittest.TestCase):
    """Un projet dont la CI pose un contrôle requis et une étiquette de risque ; les tests de ses PR passent sur cette machine."""

    def setUp(self):
        dossier = tempfile.TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        regler(self, STATE=dossier.name, TESTS=f"{dossier.name}/tests.json", CI_REQUISE="Contrôle requis", CI_CONTROLES=("Contrôle requis",), RISQUE_ETIQUETE=False, HORS_APERCU={})
        patch = mock.patch.object(commun, "dire", lambda *_: None)
        patch.start()
        self.addCleanup(patch.stop)
        lieux.choisir(lieux.ICI)

    def pr(self, *passes, **plus):
        return aides.pr(**{"title": "t", "url": "https://example.org/pr/7", "headRefName": "tache/tri", "statusCheckRollup": list(passes), "mergeable": "MERGEABLE", **plus})

    def passe(self, etat, sha=aides.TETE, lieu=lieux.ICI, **plus):
        passages.noter(sha, etat=passages.ARRETE)  # celui d'avant, s'il tourne encore
        passages.ouvrir(sha, pr=7, lieu=lieu)
        fini = {} if etat in passages.VIVANTS else {"fin": time.time()}
        passages.noter(sha, **{"etat": etat, "pid": os.getpid(), "depart": systeme.depart(os.getpid()), "commande": "npm test", **fini, **plus})

    def refus(self, pr, accord=False, files=CODE):
        return regles.merge_refusal(pr, aides.TETE, accord, files)


class Fusion(Ailleurs):
    def test_un_passage_reussi_tient_lieu_des_controles_attendus(self):
        self.assertEqual((regles.ci_state(self.pr()), self.refus(self.pr())), ("attente", "CI pas verte"))
        self.passe(passages.REUSSI)
        self.assertEqual((regles.ci_state(self.pr()), self.refus(self.pr())), ("ok", None))
        self.assertTrue(regles.fusionnable(self.pr(), regles.risk_of(self.pr(), CODE)))

    def test_seulement_la_ou_le_proprietaire_l_a_choisi(self):
        self.passe(passages.REUSSI)
        lieux.choisir(lieux.GITHUB)
        self.assertEqual((regles.ci_state(self.pr()), regles.latest_checks(self.pr())), ("attente", []))
        lieux.choisir_pr(7, lieux.ICI)  # pour cette PR seulement
        self.assertEqual(regles.ci_state(self.pr()), "ok")
        self.assertEqual(regles.ci_state(self.pr(number=8)), "attente")

    def test_un_nouveau_commit_l_annule(self):
        self.passe(passages.REUSSI)
        self.assertEqual(regles.ci_state(self.pr(headRefOid=AUTRE)), "attente")

    def test_jamais_pour_un_fork(self):
        self.passe(passages.REUSSI)
        self.assertEqual(regles.ci_state(self.pr(isCrossRepository=True)), "attente")

    def test_chaque_issue_dans_les_mots_de_la_regle(self):
        for etat, attendu in ((passages.ATTEND, "en_cours"), (passages.EN_COURS, "en_cours"), (passages.REUSSI, "ok"), (passages.ECHOUE, "echec"), (passages.DELAI, "echec"),
                              (passages.ARRETE, "refusee"), (passages.IMPOSSIBLE, "refusee")):  # fmt: skip
            with self.subTest(etat):
                self.passe(etat, dit="une raison")
                self.assertEqual(regles.ci_state(self.pr()), attendu)
        self.assertEqual(self.refus(self.pr()), "les tests n'ont pas tourné sur cette machine : une raison")

    def test_un_vrai_echec_de_github_compte_toujours(self):
        self.passe(passages.REUSSI)
        casse = self.pr(aides.check("Construction", "FAILURE"))
        self.assertEqual((regles.ci_state(casse), [c["nom"] for c in regles.failed_checks(casse)]), ("echec", ["Construction"]))
        self.assertEqual(regles.ci_state(self.pr(aides.check("Construction", "", "IN_PROGRESS"))), "ok")  # un passage en route, lui, n'est plus attendu

    def test_une_pr_close_sans_passage_garde_ses_controles(self):
        verte = self.pr(aides.check("Contrôle requis", "SUCCESS"), state="MERGED")
        self.assertEqual([c[1] for c in regles.latest_checks(verte)], ["Contrôle requis"])


class Risque(Ailleurs):
    def setUp(self):
        super().setUp()
        regler(self, RISQUE_ETIQUETE=True, RISQUES=("faible", "moyen", "eleve"))

    def risque(self, files=CODE, **plus):
        self.passe(passages.REUSSI, **plus)
        return regles.risk_of(self.pr(risque="faible"), files)

    def test_celui_que_rend_le_passage_jamais_l_etiquette_d_avant(self):
        self.assertEqual(self.risque(risque="moyen"), "moyen")
        self.assertIsNone(self.risque(risque=None))
        self.passe(passages.ECHOUE, risque="faible")
        self.assertIsNone(regles.risk_of(self.pr(), CODE))

    def test_une_pr_ne_juge_pas_ce_qui_la_juge(self):
        self.assertEqual(self.risque(["scripts/verifier.sh"], risque="faible", commande="sh ./scripts/verifier.sh"), "eleve")
        self.assertEqual(self.risque([".github/workflows/ci.yml"], risque="faible"), "eleve")
        self.assertEqual(self.risque(None, risque="faible"), "eleve")  # git muet : on ne sait pas ce qu'elle change
        self.assertEqual(self.risque(["verifier.sh"], risque="faible", commande="sh verifier.sh", risque_par="module"), "faible")

    def test_inconnu_il_revient_au_proprietaire(self):
        self.passe(passages.REUSSI)
        pr = self.pr()
        self.assertTrue(regles.fusionnable(pr, None))
        self.assertIn("ses tests n'ont pas dit le niveau de risque", self.refus(pr))
        self.assertIsNone(self.refus(pr, accord=True))
        self.assertTrue(regles.merge_requirements(None, CODE, a_juger=True)["accord"])
        self.assertFalse(regles.merge_requirements(None, CODE)["accord"])  # chez GitHub, son étiquette arrive

    def test_chez_github_un_risque_inconnu_refuse_toujours(self):
        lieux.choisir(lieux.GITHUB)
        verte = self.pr(aides.check("Contrôle requis", "SUCCESS"), risque=None)
        self.assertEqual(self.refus(verte, accord=True), "niveau de risque inconnu")


class Dire(Ailleurs):
    """Nulle part ce passage ne se fait passer pour un contrôle de GitHub."""

    def controle(self, pr):
        return next(c for c in controles.de(pr) if c["cle"] == controles.CI)

    def test_ou_quand_et_avec_quelle_commande(self):
        self.passe(passages.REUSSI)
        vu = self.controle(self.pr())
        self.assertEqual((vu["nom"], vu["etat"]), (NOM, controles.REUSSI))
        self.assertRegex(vu["dit"], r"ont réussi sur cette machine, le \d\d/\d\d à \d\d:\d\d ; commande : npm test ; GitHub ne les a pas vérifiés")

    def test_en_echec_l_agent_sait_ou_lire(self):
        self.passe(passages.ECHOUE, dit="code 3")
        casse = regles.failed_checks(self.pr())[0]
        self.assertEqual((casse["nom"], casse["url"]), (NOM, None))
        self.assertIn("tests 7 --journal", casse["dit"])
        self.assertEqual(self.controle(self.pr())["etat"], controles.ECHOUE)

    def test_les_deux_echecs_se_disent(self):
        self.passe(passages.ECHOUE, dit="code 3")
        vu = self.controle(self.pr(aides.check("Construction", "FAILURE")))
        self.assertIn("chez GitHub, en échec sur cette version : Construction", vu["dit"])
        self.assertIn("code 3", vu["dit"])

    def test_pas_encore_passes(self):
        self.assertEqual(self.controle(self.pr())["etat"], controles.NON_FAIT)
        self.passe(passages.EN_COURS)
        self.assertEqual(self.controle(self.pr())["etat"], controles.EN_COURS)

    def test_le_terminal_discord_et_la_fiche(self):
        mots = []
        for etat in (passages.EN_COURS, passages.REUSSI, passages.ECHOUE, passages.IMPOSSIBLE):
            self.passe(etat, dit="une raison")
            mots.append((regles.ci_summary(self.pr()), annoncer._etape(self.pr(), False)))
        self.assertEqual(mots, [("tests en cours", "Tests en cours"), ("tests ✓", "Tests réussis"), ("tests ✗", f"Tests en échec : {NOM}"),
                                ("tests pas passés", "Les tests n'ont pas tourné sur cette machine : une raison")])  # fmt: skip
        self.passe(passages.REUSSI)
        self.assertIn("tests de la PR #7 réussis hors de GitHub", constats.de(self.pr())[0]["dit"])


@unittest.skipUnless(NODE, "node absent")
class Ensemble(Ailleurs):
    """Ce que le service dit d'une PR, montré par la page : le lieu des tests, ce que la PR touche et ses relectures, l'un à côté de l'autre."""

    def setUp(self):
        super().setUp()
        regler(self, RELECTURE=f"{reglages.STATE}/relectures")
        os.mkdir(reglages.RELECTURE)

    def relue(self, statut):
        """Relue sur une version d'avant ; depuis, ses seules corrections l'ont été sur celle-ci."""
        remarque = {"id": "R1", "titre": "Cas vide", "gravite": "bloquant", "ou": "a.py:1", "texte": "t", "statut": statut}
        commun.ecrire_json(f"{reglages.RELECTURE}/7.json", {"sha": AUTRE, "date": "2026-01-05T08:00:00Z", "relecteur": "codex", "remarques": [remarque],
                                                             "verifications": [{"sha": aides.TETE, "points": ["R1"], "relecteur": "codex", "date": "2026-01-05T09:00:00Z"}]})  # fmt: skip

    def jouer(self, pr):
        dit = {"verifications": controles.de(pr), "relecture": points.review_of(pr), "tests": pr_tests.montrer(pr)}
        fait = subprocess.run([NODE, "--no-warnings", f"{OUTIL}/tests/page_lieux.cjs", f"{OUTIL}/page", "ensemble", json.dumps(dit)], capture_output=True, text=True, timeout=60)
        self.assertEqual(fait.returncode, 0, fait.stderr[-1500:])
        return json.loads(fait.stdout)

    def test_le_lieu_ce_qu_elle_touche_et_ses_relectures(self):
        self.passe(passages.REUSSI)
        self.relue("résolu")
        vu = self.jouer(self.pr())
        for ou in (vu["details"], vu["fusion"]):
            lignes = ou["controles"]
            self.assertRegex(lignes[0], rf"^{NOM}ont réussi sur cette machine, le .* ; commande : npm test ; GitHub ne les a pas vérifiésRéussi$")
            self.assertEqual([x for x in lignes if x.startswith("CI")], [])
            self.assertTrue(any("seules ses corrections ont été relues" in x and x.endswith("À refaire") for x in lignes), lignes)
            self.assertTrue(any("le relecteur les a vérifiées sur cette version" in x and x.endswith("Réussi") for x in lignes), lignes)
        self.assertRegex(vu["fusion"]["touche"], r"^Touche 4 composants")  # sous la liste, comme sur la carte
        self.assertRegex(vu["carte"], r"^Touche 4 composants")
        self.assertEqual(vu["details"]["lieu"][1], "[Cette machine]")
        self.assertEqual((vu["fusion"]["titre"], vu["fusion"]["geste"]), ("Fusionner #43 dans main", "Fusionner"))

    def test_une_correction_refusee_se_confirme_encore(self):
        self.passe(passages.REUSSI)
        self.relue("toujours ouvert")
        self.assertIn("points bloquants", self.refus(self.pr()))
        self.assertIsNone(regles.merge_refusal(self.pr(), aides.TETE, False, CODE, malgre=True))
        vu = self.jouer(self.pr())["fusion"]
        self.assertTrue(vu["controles"][0].startswith(NOM))
        self.assertEqual(vu["geste"], "Fusionner malgré 1 point bloquant")


if __name__ == "__main__":
    unittest.main()
