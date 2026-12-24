"""Ce qui se fusionne : la CI, le risque, ce que le propriétaire atteste.

Un projet a ses réglages (`[pr]`, `[outil]`) et ce que ses modules savent faire : ceux d'un projet inventé sont posés ici
(`PROJET`, `capable`), puis retirés un à un pour voir ce que fait un projet qui n'a pas de site, pas d'aperçu, pas d'étiquette
de risque, pas de CI nommée, pas d'installation suivie. Aucun essai ne compte sur ce que règle tests/config.toml.

    python3 -m unittest discover -s tests -t .
"""

import re
import unittest
from unittest import mock

from atboard.pr import attendre, regles, rendu
from atboard.relecture import points
from atboard.socle import modules, reglages
from tests import aides
from tests.aides import TETE, check

P, T = "Contrôle requis", "Tests"  # le contrôle requis de la CI du projet, puis celui qui naît après lui
REQUIS = check(P, "SUCCESS")
# Un projet inventé : sa CI, un site sous app/ et packages/, trois dossiers que son aperçu ne lance pas, une installation de
# l'outil. Un de ses modules sait servir un commit à l'essai (`capable(essai, "apercu")`).
PROJET = {
    "CI_REQUISE": P,
    "CI_CONTROLES": (P, T),
    "SITE": re.compile(r"^(app/|packages/|package(-lock)?\.json$)"),
    "SANS_RENDU": re.compile(r"(\.md$|\.(test|spec)\.[cm]?[jt]sx?$|/__tests__/)"),
    "HORS_APERCU": {"api": "API", "admin": "administration", "mobile": "application mobile"},
    "RISQUE_ETIQUETE": True,
    "RISQUE_DEFAUT": "moyen",
    "OUTIL_INSTALLE": re.compile(r"^(outil/|infra/nginx\.conf$)(?!.*\.md$)"),
}


# Les comptes de l'installation des tests, quels que soient leurs noms : celui par défaut, et un autre (elle en a deux).
DEFAUT = reglages.COMPTE_DEFAUT
AUTRE = next(compte for compte in reglages.PROFILS if compte != DEFAUT)


def regler(essai, **valeurs):
    """Ces réglages, le temps d'un essai."""
    for nom, valeur in valeurs.items():
        patch = mock.patch.object(reglages, nom, valeur)
        patch.start()
        essai.addCleanup(patch.stop)


def capable(essai, *capacites):
    """Ce que les modules du projet déclarent savoir faire (socle/modules.py), le temps d'un essai : « apercu », ou rien."""
    patch = mock.patch.object(modules, "capacites", lambda: frozenset(capacites))
    patch.start()
    essai.addCleanup(patch.stop)


def pr(risque="faible", **changes):
    """La PR inventée des tests (tests/aides.py), verte pour la CI de CE projet."""
    return aides.pr(risque, **{"statusCheckRollup": [REQUIS, check(T, "SUCCESS")], **changes})


class Projet(unittest.TestCase):
    def setUp(self):
        regler(self, **PROJET)
        capable(self, "apercu")


class EtatDeLaCi(Projet):
    def state(self, *checks, brouillon=False):
        return regles.ci_state({"isDraft": brouillon, "statusCheckRollup": list(checks)})


class Ci(EtatDeLaCi):
    def test_le_controle_requis_doit_avoir_reussi(self):
        self.assertEqual(self.state(REQUIS, check(T, "SKIPPED")), "ok")  # documentation seule
        self.assertEqual(self.state(check(P, "SKIPPED"), check(T, "SKIPPED")), "attente")
        self.assertEqual(self.state(check("Autre", "SUCCESS")), "attente")
        self.assertEqual(self.state(REQUIS), "attente")  # les tests ne sont pas encore nés : rien n'est vérifié
        self.assertEqual(self.state(), "attente")
        self.assertEqual(self.state(brouillon=True), "aucune")

    def test_l_avancement_controle_par_controle(self):
        steps = lambda *checks: [(x["nom"], x["etat"]) for x in regles.ci_steps({"statusCheckRollup": list(checks)})]  # noqa: E731
        self.assertEqual(steps(REQUIS), [(P, "ok"), (T, "attente")])
        self.assertEqual(steps(REQUIS, check(T, "", "IN_PROGRESS"), check("Autre", "FAILURE")), [(P, "ok"), (T, "en_cours"), ("Autre", "echec")])

    def test_echec_en_cours_et_etat_inconnu(self):
        self.assertEqual(self.state(REQUIS, check(T, "FAILURE")), "echec")
        self.assertEqual(self.state(REQUIS, check(T, "STALE")), "echec")
        self.assertEqual(self.state(REQUIS, check(T, "", "IN_PROGRESS")), "en_cours")

    def test_le_dernier_passage_de_chaque_controle(self):
        old = {**check(T, "CANCELLED"), "startedAt": "2030-01-15T10:00:00Z"}
        new = {**check(T, "SUCCESS"), "startedAt": "2030-01-15T10:05:00Z"}
        self.assertEqual(self.state(REQUIS, new, old), "ok")
        self.assertEqual(self.state(REQUIS, {**new, "startedAt": "2030-01-15T09:00:00Z"}, old), "echec")
        for started in (None, "", "0001-01-01T00:00:00Z"):  # relancé, encore en file
            self.assertEqual(self.state(REQUIS, {**check(T, "", "QUEUED"), "startedAt": started}, new), "en_cours")

    def test_deux_passages_du_meme_commit_ne_se_melangent_pas(self):
        """`gh pr ready` juste après la poussée : le passage du brouillon, sauté en entier, porte une seconde de plus que le vrai."""
        c = lambda nom, etat, passage, heure=0: {**check(nom, etat, "COMPLETED" if etat else "IN_PROGRESS"), "workflowName": "CI", "startedAt": f"2030-01-15T08:00:{heure:02}Z",  # noqa: E731
                                                 "detailsUrl": f"https://github.com/x/y/actions/runs/{passage}/job/{heure}"}  # fmt: skip
        brouillon = [c(P, "SKIPPED", 100, 30), c(T, "SKIPPED", 100, 21)]
        self.assertEqual(self.state(*brouillon), "attente")  # rien n'a tourné
        self.assertEqual(self.state(*brouillon, c(P, "", 101, 29)), "en_cours")
        self.assertEqual(self.state(*brouillon, c(P, "SUCCESS", 101, 29)), "attente")  # les tests du VRAI passage ne sont pas nés
        self.assertEqual(self.state(*brouillon, c(P, "SUCCESS", 101, 29), c(T, "", 101, 45)), "en_cours")
        self.assertEqual(self.state(*brouillon, c(P, "SUCCESS", 101, 29), c(T, "SKIPPED", 101, 45)), "ok")  # rien à tester, dit par lui
        self.assertEqual(self.state(*brouillon, c(P, "SUCCESS", 101, 29), c(T, "FAILURE", 101, 45)), "echec")
        self.assertEqual(self.state(c(P, "SUCCESS", 101), c(T, "SUCCESS", 101), c(P, "SUCCESS", 102)), "attente")  # relancée : la nouvelle seule


class CiSansReglage(EtatDeLaCi):
    """`[pr] ci_requise` et `ci_controles` peuvent être vides : la CI est verte dès que tous ses contrôles le sont."""

    def test_aucun_controle_attendu(self):
        regler(self, CI_REQUISE="", CI_CONTROLES=())
        self.assertEqual(regles.attendus(), [])
        self.assertEqual(self.state(), "ok")  # un projet sans CI : rien n'attend, la PR prête se fusionne
        self.assertEqual(self.state(brouillon=True), "aucune")
        self.assertEqual(self.state(check("Tests", "SUCCESS")), "ok")
        self.assertEqual(self.state(check("Tests", "SUCCESS"), check("Lint", "SKIPPED"), check("Doc", "NEUTRAL")), "ok")
        self.assertEqual(self.state(check("Tests", "SUCCESS"), check("Lint", "", "IN_PROGRESS")), "en_cours")
        self.assertEqual(self.state(check("Tests", "SUCCESS"), check("Lint", "FAILURE")), "echec")
        self.assertEqual(self.state(check("Tests", "ETAT_INCONNU")), "echec")
        self.assertEqual(self.state(check("Tests", "SKIPPED"), check("Lint", "SKIPPED")), "attente")  # sautés en entier : rien n'est vérifié
        self.assertEqual([(x["nom"], x["etat"]) for x in regles.ci_steps({"statusCheckRollup": [check("Tests", "SUCCESS")]})], [("Tests", "ok")])
        self.assertEqual(regles.ci_steps({"statusCheckRollup": []}), [])

    def test_des_controles_attendus_sans_controle_requis(self):
        regler(self, CI_REQUISE="", CI_CONTROLES=("Tests", "Lint"))
        self.assertEqual(regles.attendus(), ["Tests", "Lint"])
        self.assertEqual(self.state(), "attente")  # ils ne sont pas nés
        self.assertEqual(self.state(check("Tests", "SUCCESS")), "attente")
        self.assertEqual(self.state(check("Tests", "SUCCESS"), check("Lint", "SUCCESS")), "ok")
        self.assertEqual(self.state(check("Tests", "SUCCESS"), check("Lint", "SKIPPED")), "ok")
        self.assertEqual(self.state(check("Tests", "SKIPPED"), check("Lint", "SKIPPED")), "attente")

    def test_un_controle_requis_sans_autre_controle_attendu(self):
        regler(self, CI_REQUISE="Tests", CI_CONTROLES=())
        self.assertEqual(regles.attendus(), ["Tests"])
        self.assertEqual(self.state(), "attente")
        self.assertEqual(self.state(check("Tests", "SUCCESS")), "ok")
        self.assertEqual(self.state(check("Autre", "SUCCESS")), "attente")
        self.assertEqual(self.state(check("Tests", "SKIPPED")), "attente")

    def test_la_fusion_d_un_projet_sans_ci(self):
        regler(self, CI_REQUISE="", CI_CONTROLES=())
        with mock.patch.object(points, "review_of", return_value=None):
            self.assertIsNone(regles.merge_refusal(pr(statusCheckRollup=[]), TETE, False, False, set(), ["docs/a.md"]))
            self.assertIn("CI", regles.merge_refusal(pr(statusCheckRollup=[check("Tests", "FAILURE")]), TETE, False, False, set(), ["docs/a.md"]))
            self.assertIsNotNone(regles.merge_refusal(pr(statusCheckRollup=[], isDraft=True), TETE, False, False, set(), ["docs/a.md"]))


# Ce que dit pr/rendu.py d'une PR (tests/test_rendu.py).
VISIBLE = {"site": True, "invisible": None, "ecartee": None}
INCHANGE = {**VISIBLE, "site": False}
DECLARE = {**VISIBLE, "invisible": "calcul déplacé dans un worker"}


class Refus(Projet):
    """Ce que la fusion répond à une PR : pourquoi elle ne se fait pas, ou None."""

    def refus(self, pr_, tete=TETE, regarde=False, accord=False, opened=(), relecture=None, files=("app/src/x.ts",), vu=None):
        review = {"a_jour": True, "bloquantes": 0} if relecture is None else relecture
        vu = vu or {**VISIBLE, "site": files is None or any(map(regles.du_site, files))}
        with mock.patch.object(points, "review_of", return_value=review):
            return regles.merge_refusal(pr_, tete, regarde, accord, set(opened), None if files is None else list(files), vu)


class Fusion(Refus):
    def test_risque_faible(self):
        self.assertIsNone(self.refus(pr()))

    def test_la_tete_confirmee_et_elle_seule(self):
        self.assertIn("changé", self.refus(pr(), tete="b" * 40))
        self.assertIn("changé", self.refus(pr(), tete=None))
        self.assertIn("changé", self.refus(pr(), tete=TETE[:12]))

    def test_vers_main_seulement(self):
        self.assertIn("main", self.refus(pr(baseRefName="release/x")))

    def test_risque_moyen_exige_l_apercu_de_cette_tete_et_le_rendu_verifie(self):
        self.assertIn("ouvre", self.refus(pr("moyen"), regarde=True))
        self.assertIn("ouvre", self.refus(pr("moyen"), regarde=True, accord=True, opened=["b" * 40]))
        self.assertIn("rendu", self.refus(pr("moyen"), opened=[TETE]))  # ouvrir n'est pas avoir vu
        self.assertIn("rendu", self.refus(pr("moyen"), regarde="oui", opened=[TETE]))
        self.assertIsNone(self.refus(pr("moyen"), regarde=True, opened=[TETE]))

    def test_risque_eleve_exige_l_accord(self):
        infra = ["infra/nginx/x.conf"]
        self.assertIn("accord", self.refus(pr("eleve"), regarde=True, opened=[TETE], files=infra))
        self.assertIn("accord", self.refus(pr("eleve"), accord="oui", files=infra))
        self.assertIsNone(self.refus(pr("eleve"), accord=True, files=infra))

    def test_risque_eleve_ne_dispense_pas_de_regarder_le_site(self):
        files = ["app/src/lib/Page.svelte", "sql/migrations/x.sql"]
        self.assertIn("aperçu", self.refus(pr("eleve"), accord=True, files=files))
        self.assertIn("rendu", self.refus(pr("eleve"), accord=True, opened=[TETE], files=files))
        self.assertIsNone(self.refus(pr("eleve"), accord=True, regarde=True, opened=[TETE], files=files))
        self.assertTrue(regles.du_site("package-lock.json"))  # les dépendances du site
        sans_rendu = ("app/CLAUDE.md", "app/src/lib/x.test.ts", "packages/commun/src/__tests__/x.ts")
        for path in (*sans_rendu, "page/js/main.js", "api/src/x.ts", "outil/app/x.ts"):  # le chemin se lit depuis son début
            self.assertFalse(regles.du_site(path))
        regler(self, SANS_RENDU=re.compile(""))  # réglé vide : rien n'est écarté, et le reste du dépôt n'en devient pas du site
        self.assertEqual([regles.du_site(path) for path in (*sans_rendu, "api/src/x.ts")], [True, True, True, False])

    def test_rien_du_site_ne_change_aucun_apercu_quel_que_soit_le_risque(self):
        self.assertIsNone(self.refus(pr("moyen"), files=["app/src/x.ts"], vu=INCHANGE))  # des commentaires seulement
        self.assertIsNone(self.refus(pr("moyen"), files=["scripts/x.py"], vu=INCHANGE))
        self.assertIn("accord", self.refus(pr("eleve"), files=["x.py", "app/src/x.ts"], vu=INCHANGE))  # lui ne change pas
        self.assertIsNone(self.refus(pr("eleve"), accord=True, files=["x.py", "app/src/x.ts"], vu=INCHANGE))

    def test_declare_invisible_l_apercu_n_est_plus_exige_le_reste_si(self):
        self.assertIsNone(self.refus(pr("moyen"), vu=DECLARE))
        self.assertIn("accord", self.refus(pr("eleve"), vu=DECLARE))
        self.assertIsNone(self.refus(pr("eleve"), accord=True, vu=DECLARE))
        self.assertIn("CI", self.refus(pr("moyen", statusCheckRollup=[REQUIS]), vu=DECLARE))
        self.assertIn("bloquants", self.refus(pr("moyen"), vu=DECLARE, relecture={"a_jour": True, "bloquantes": 1}))

    def test_non_declare_ou_declaration_ecartee_l_apercu_reste_exige(self):
        for vu in (VISIBLE, {**VISIBLE, "ecartee": "le site a changé depuis"}):
            self.assertIn("aperçu", self.refus(pr("moyen"), vu=vu))
            self.assertIsNone(self.refus(pr("moyen"), vu=vu, regarde=True, opened=[TETE]))
        need = regles.merge_requirements("moyen", ["app/src/x.ts"])  # personne n'a regardé ce que la PR change : on suppose que ça se voit
        self.assertTrue(need["rendu"])

    def test_une_pr_ne_baisse_pas_son_propre_risque(self):
        for files in ([".github/scripts/verifier.py"], None):
            self.assertEqual(regles.risk_of(pr("faible"), files), "eleve")
            self.assertIsNotNone(self.refus(pr("faible"), files=files))
        self.assertEqual(regles.risk_of(pr("faible"), ["docs/a.md"]), "faible")
        self.assertIsNone(regles.risk_of(pr(None), [".github/x"]))

    def test_risque_absent_inconnu_ou_double(self):
        self.assertIn("risque", self.refus(pr(None)))
        self.assertIn("risque", self.refus(pr("<img>")))
        self.assertIn("risque", self.refus(pr(labels=[{"name": "risque:faible"}, {"name": "risque:eleve"}])))

    def test_brouillon_ci_et_relecture(self):
        self.assertIsNotNone(self.refus(pr(isDraft=True)))
        self.assertIsNotNone(self.refus(pr(state="MERGED")))
        self.assertIsNotNone(self.refus(pr(statusCheckRollup=[])))

    def test_relecture_a_la_demande(self):
        """Facultative : seule une relecture de CETTE version, avec un point bloquant, demande que le propriétaire confirme."""
        bloque = {"a_jour": True, "bloquantes": 1}
        self.assertIn("bloquants", self.refus(pr(), relecture=bloque))
        with mock.patch.object(points, "review_of", return_value=bloque):
            dire = lambda malgre, **x: regles.merge_refusal(pr(**x), TETE, False, False, set(), ["docs/a.md"], INCHANGE, malgre=malgre)  # noqa: E731
            self.assertEqual((dire(True), dire("oui") is None), (None, False))
            self.assertIn("CI", dire(True, statusCheckRollup=[check("Tests et construction", "FAILURE")]))  # il ne confirme que cela
        for relecture in ({}, {"a_jour": False, "bloquantes": 3}, {"a_jour": True, "bloquantes": 0}):
            self.assertIsNone(self.refus(pr(), relecture=relecture))


class SansEtiquetteDeRisque(Refus):
    """La CI du projet ne pose pas d'étiquette « risque:<niveau> » : toute PR vaut le niveau des réglages, et rien n'en attend une."""

    def test_toute_pr_vaut_le_niveau_par_defaut(self):
        regler(self, RISQUE_ETIQUETE=False)
        for files in (["docs/a.md"], [".github/workflows/ci.yml"], None, ()):
            for vue in (pr(None), pr("faible"), pr("<img>"), pr(labels=[{"name": "risque:faible"}, {"name": "risque:eleve"}])):
                self.assertEqual(regles.risk_of(vue, files), "moyen")
        self.assertIsNone(self.refus(pr(None), files=["docs/a.md"]))  # ni « risque inconnu », ni accord : rien du site ne change
        self.assertIn("aperçu", self.refus(pr(None)))  # le site change : niveau moyen, l'aperçu se regarde
        self.assertIsNone(self.refus(pr(None), regarde=True, opened=[TETE]))
        self.assertIn("accord", self.refus(pr(None), files=["api/src/a.ts"]))

    def test_le_niveau_par_defaut_se_regle(self):
        regler(self, RISQUE_ETIQUETE=False, RISQUE_DEFAUT="eleve")
        self.assertIn("accord", self.refus(pr(None), files=["docs/a.md"]))
        self.assertIsNone(self.refus(pr(None), accord=True, files=["docs/a.md"]))
        regler(self, RISQUE_DEFAUT="faible")
        self.assertIsNone(self.refus(pr("eleve")))  # l'étiquette, s'il y en a une, ne se lit pas


class SansSite(Refus):
    """`[pr] site` vide : le projet n'a rien qui se regarde dans un aperçu, et rien ne l'exige jamais."""

    def setUp(self):
        super().setUp()
        regler(self, SITE=None)

    def test_rien_n_est_du_site(self):
        self.assertFalse(regles.a_un_site())
        for chemin in ("app/src/x.ts", "package.json", "index.html", "x"):
            self.assertFalse(regles.du_site(chemin))

    def test_l_apercu_n_est_jamais_exige(self):
        for risque in reglages.RISQUES:
            for fichiers in (["app/src/x.ts"], None):
                need = regles.merge_requirements(risque, fichiers)
                self.assertEqual((need["rendu"], need["site"]), (False, False), (risque, fichiers))
        with mock.patch.object(points, "review_of", return_value=None):
            self.assertIsNone(regles.merge_refusal(pr("moyen"), TETE, False, False, set(), ["app/src/x.ts"]))
            self.assertIn("accord", regles.merge_refusal(pr("eleve"), TETE, False, False, set(), ["app/src/x.ts"]))
            self.assertIn("accord", regles.merge_refusal(pr("moyen"), TETE, False, False, set(), None))  # fichiers inconnus : l'accord, pas l'aperçu

    def test_sans_demander_quoi_que_ce_soit_a_git(self):
        with mock.patch.object(rendu.depot, "essayer", side_effect=AssertionError), mock.patch.object(rendu.depot, "has_commit", side_effect=AssertionError):
            self.assertEqual(rendu.examiner({"number": 7, "headRefName": "tache/t"}, TETE), INCHANGE)
            self.assertEqual(rendu.examiner({"number": 7}, None), INCHANGE)
            self.assertIsNone(rendu.site_change(TETE))
            self.assertIsNone(attendre.dire_rendu(pr()))  # `atboard pr-attendre` n'en dit rien


class SansApercu(Refus):
    """Un site, mais aucun module du projet ne sait en servir un commit à l'essai : ce qui se voit reste dit, rien n'en est
    exigé. Personne ne pourrait ouvrir l'aperçu qu'on attendrait."""

    def setUp(self):
        super().setUp()
        capable(self)

    def test_ce_qui_se_voit_reste_dit_sans_etre_exige(self):
        self.assertEqual((regles.a_un_site(), regles.a_un_apercu()), (True, False))
        for risque in reglages.RISQUES:
            for vu in (None, VISIBLE, {**VISIBLE, "ecartee": "le site a changé depuis"}, DECLARE):
                need = regles.merge_requirements(risque, ["app/src/x.ts"], vu)
                self.assertIs(need["rendu"], False, (risque, vu))
                self.assertEqual({k: need[k] for k in VISIBLE}, vu or VISIBLE)  # {site, invisible, ecartee} : tels qu'ils ont été vus
        self.assertEqual(regles.merge_requirements("moyen", None), {"rendu": False, "accord": True, "hors": [], "installe": False, **VISIBLE})

    def test_la_fusion_n_attend_aucun_apercu(self):
        self.assertIsNone(self.refus(pr("moyen")))  # ni « ouvre d'abord l'aperçu », ni rendu à confirmer
        self.assertIsNone(self.refus(pr("moyen"), vu={**VISIBLE, "ecartee": "le site a changé depuis"}))
        self.assertIsNone(self.refus(pr("moyen"), regarde=True, opened=[TETE]))  # une page qui l'attesterait quand même ne gêne pas
        self.assertIn("accord", self.refus(pr("eleve")))  # le reste tient : l'accord du risque élevé,
        self.assertIsNone(self.refus(pr("eleve"), accord=True))
        self.assertIn("accord", self.refus(pr("moyen"), files=["app/src/x.ts", "api/src/a.ts"]))  # celui des dossiers `hors_apercu`,
        self.assertIn("CI", self.refus(pr("moyen", statusCheckRollup=[REQUIS])))  # la CI,
        self.assertIn("bloquants", self.refus(pr("moyen"), relecture={"a_jour": True, "bloquantes": 1}))  # la relecture

    def test_des_que_le_projet_sait_en_servir_un_il_est_exige(self):
        capable(self, "captures")  # des images avant/après ne sont pas un aperçu
        self.assertEqual((regles.a_un_apercu(), self.refus(pr("moyen"))), (False, None))
        capable(self, "captures", "apercu")
        self.assertTrue(regles.a_un_apercu())
        self.assertIs(regles.merge_requirements("moyen", ["app/src/x.ts"])["rendu"], True)
        self.assertIn("ouvre", self.refus(pr("moyen")))
        self.assertIn("rendu", self.refus(pr("moyen"), opened=[TETE]))
        self.assertIsNone(self.refus(pr("moyen"), regarde=True, opened=[TETE]))

    def test_pr_attendre_n_en_dit_rien(self):
        with mock.patch.object(rendu, "examiner", side_effect=AssertionError("rien à examiner")), mock.patch.object(rendu.depot, "has_commit", side_effect=AssertionError):
            self.assertIsNone(attendre.dire_rendu(pr("moyen")))


class Installe(Projet):
    def test_ce_que_decrit_l_installation_et_rien_d_autre(self):
        for chemin in ("outil/install.sh", "outil/reglages.toml", "outil/module/__init__.py", "infra/nginx.conf"):
            self.assertTrue(regles.merge_requirements("eleve", ["app/src/x.ts", chemin])["installe"], chemin)
        for chemin in ("tests/test_pr.py", "README.md", "outil/README.md", "autre/outil/install.sh", "infra/nginx.conf.md", "infra/autre.conf", "app/src/x.ts"):
            self.assertFalse(regles.installe([chemin]), chemin)
        self.assertFalse(regles.installe(None))
        self.assertFalse(regles.installe([]))

    def test_sans_installation_suivie_jamais(self):
        regler(self, OUTIL_INSTALLE=None)
        for fichiers in (["outil/install.sh"], ["infra/nginx.conf"], None, []):
            self.assertFalse(regles.installe(fichiers))
        self.assertFalse(regles.merge_requirements("eleve", ["outil/install.sh"])["installe"])


class HorsApercu(Refus):
    """Ce que l'aperçu ne montre pas demande l'accord : seul si le site ne change pas, en plus de l'aperçu sinon."""

    def test_les_dossiers_que_l_apercu_ne_lance_pas(self):
        for dossier, nom in reglages.HORS_APERCU.items():
            path = f"{dossier}/src/a.ts"
            self.assertEqual(regles.merge_requirements("moyen", [path], INCHANGE), {"rendu": False, "accord": True, "hors": [nom], "installe": False, **INCHANGE})
            self.assertIn("accord", self.refus(pr("moyen"), files=[path]))
            self.assertIsNone(self.refus(pr("moyen"), accord=True, files=[path]))
            files = ["app/src/x.ts", path]
            self.assertIn("aperçu", self.refus(pr("moyen"), accord=True, files=files))
            self.assertIn("rendu", self.refus(pr("moyen"), accord=True, opened=[TETE], files=files))
            self.assertIn("accord", self.refus(pr("moyen"), regarde=True, opened=[TETE], files=files))
            self.assertIsNone(self.refus(pr("moyen"), regarde=True, accord=True, opened=[TETE], files=files))
        self.assertEqual(regles.merge_requirements("moyen", ["mobile/a.ts", "api/b.ts", "api/c.ts"], INCHANGE)["hors"], ["API", "application mobile"])

    def test_fichiers_inconnus_exigent_tout(self):
        self.assertEqual(regles.merge_requirements("moyen", None), {"rendu": True, "accord": True, "hors": [], "installe": False, **VISIBLE})

    def test_sans_dossier_hors_apercu_l_accord_ne_vient_que_du_risque(self):
        regler(self, HORS_APERCU={})
        self.assertEqual(regles.merge_requirements("moyen", ["api/src/a.ts"], INCHANGE), {"rendu": False, "accord": False, "hors": [], "installe": False, **INCHANGE})
        self.assertIsNone(self.refus(pr("moyen"), files=["api/src/a.ts"]))
        self.assertIn("accord", self.refus(pr("eleve"), files=["api/src/a.ts"]))


if __name__ == "__main__":
    unittest.main()
