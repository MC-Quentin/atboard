"""L'aperçu d'une PR se prépare d'avance, machine calme, et cède toujours sa place (atboard/taches/apercus_seuls.py, atboard/apercu/ouverts.py).
Le dépôt est vrai, systemd est joué (tests/test_apercus.py).

    python3 -m unittest tests.test_apercus_seuls
"""

import contextlib
import io
import json
import os
import time
import unittest
from unittest import mock

from atboard.apercu import ouverts
from atboard.machine import lourdes, mesure
from atboard.pr import github, rendu
from atboard.socle import commun, depot, modules, reglages
from atboard.taches import apercus_seuls as seuls
from tests import lire, test_apercus

A, B = test_apercus.A, test_apercus.B


class Davance(test_apercus.Depot):
    """L'aperçu qui se prépare sans qu'on le demande (taches/apercus_seuls.py) : la PR #7, de la tâche « tri », que son agent a finie."""

    MAX = 2
    VRAIE = staticmethod(modules.gratuite)

    def setUp(self):
        super().setUp()
        self.machine, self.occupe, self.gratuit = "calme", False, True
        self.vu = {"site": True, "invisible": None}
        self.prs = {"tache/tri": {"number": 7, "state": "OPEN", "headRefOid": self.tri, "headRefName": "tache/tri", "isCrossRepository": False}}
        for ou, nom, valeur in ((reglages, "STATE", self.tmp), (seuls, "NOTES", f"{self.tmp}/seuls.json"), (reglages, "A_DECIDER", f"{self.tmp}/a-decider.json"), (rendu, "OUVERTS", f"{self.tmp}/ouverts.json"),
                                (reglages, "AJUSTES", f"{self.tmp}/ajustes.json"), (modules, "capacites", lambda: {"apercu"}), (modules, "gratuite", lambda capacite: self.gratuit),
                                (mesure, "machine", lambda: {"etat": self.machine}), (lourdes, "verrou_pris", lambda verrou=None: self.occupe), (rendu, "examiner", lambda pr, sha: self.vu),
                                (rendu, "site_change", lambda sha: "index.html"), (github, "fetch_pr_head", lambda pr: pr["headRefOid"]), (depot, "gh", lambda *a: self.prs["tache/tri"])):  # fmt: skip
            self.poser(ou, nom, valeur)
        self.relever()

    def relever(self, age=0, **plus):
        element = {"genre": "essai", "tache": "tri", "pr": 7, "conseil": rendu.CONSEIL, **plus}
        commun.ecrire_json(reglages.A_DECIDER, {"prs": time.time() - age, "elements": [{"genre": "question", "tache": "x", "pr": None}, element]})

    def tour(self, *argv):
        sortie = io.StringIO()
        with contextlib.redirect_stdout(sortie):
            self.assertEqual(seuls.cmd_apercu_seul(list(argv)), 0)
        return sortie.getvalue()

    def partis(self):
        return [sha for sha, _ in self.prepares if sha != "range"]

    def finir(self, sha):
        prepare = self.servir(sha)
        ouverts.noter(sha, etat="pret")
        self.peupler(prepare)

    def test_il_part_une_seule_fois_par_version(self):
        self.assertIn("à blanc", self.tour())
        self.assertEqual(self.partis(), [])
        self.assertIn("en préparation, d'avance", self.tour("--oui"))
        self.assertEqual((self.partis(), self.x(self.tri)["seul"], self.x(self.tri)["pr"]), ([self.tri], True, 7))
        self.finir(self.tri)
        self.assertTrue(ouverts.constater()["apercus"][0]["seul"])
        ouverts.fermer(self.tri)  # le propriétaire n'en veut pas : il ne revient pas
        self.assertEqual((self.tour("--oui"), self.partis()), ("", [self.tri]))

    def test_rien_ne_part_sans_que_tout_y_soit(self):
        def rien(pourquoi):
            self.tour("--oui")
            self.assertEqual((self.partis(), seuls.notes()), ([], {}), pourquoi)

        for etat_ in ("chargee", "saturee"):
            self.machine = etat_
            rien(etat_)
        self.machine, self.occupe = "calme", True
        rien("un traitement lourd")
        self.occupe, self.gratuit = False, False
        rien("le module ne déclare rien")
        self.assertIn("ne déclare pas qu'il ne passe par aucun service payant ou limité", self.tour())
        self.gratuit = True
        for change in ({"conseil": None}, {"tache": None}, {"age": seuls.RELEVE + 1}):  # rien à voir ; la PR d'un fork ; un relevé d'avant
            self.relever(**change)
            rien(change)
        self.relever()
        for vu in ({"site": False, "invisible": None}, {"site": True, "invisible": "un renommage"}):
            self.vu = vu
            rien(vu)
        self.vu = {"site": True, "invisible": None}
        with mock.patch.object(rendu, "site_change", lambda sha: rendu.INCONNU):
            rien("git muet")
        self.prs["tache/tri"]["isCrossRepository"] = True
        rien("le code d'un fork")
        self.prs["tache/tri"]["isCrossRepository"] = False
        commun.ecrire_json(reglages.AJUSTES, {"apercu.seul": False})  # réglé dans la page
        rien("éteint")
        commun.ecrire_json(reglages.AJUSTES, {})
        ouverts.demander(A)
        self.prepares.clear()
        rien("un autre se prépare")
        self.finir(A)
        self.tour("--oui")
        self.assertEqual(self.partis(), [self.tri])

    def test_il_n_eteint_personne_et_attend_une_place(self):
        self.ouvrir(A)
        self.ouvrir(B)
        self.vieillir(A, 7200)
        self.assertEqual((self.tour("--oui"), self.servis(), seuls.notes()), ("", {A, B}, {}))
        with self.assertRaises(ouverts.PasDePlace):
            ouverts.demander(self.tri, seul=True)
        ouverts.fermer(A)
        self.assertIn("en préparation", self.tour("--oui"))

    def test_sa_place_prise_a_l_instant_il_attend_le_tour_suivant(self):
        with mock.patch.object(ouverts, "demander", side_effect=ouverts.PasDePlace("2 aperçus déjà ouverts")):
            self.assertEqual((self.tour("--oui"), seuls.notes()), ("", {}))
        self.assertIn("en préparation", self.tour("--oui"))

    def test_il_cede_toujours_a_celui_qu_on_demande(self):
        self.ouvrir(A, personne=True)
        self.tour("--oui")  # encore en préparation
        ouverts.demander(B, personne=True)
        self.assertEqual((self.x(self.tri), set(json.loads(test_apercus.lire_(reglages.APERCU_STATE))["apercus"])), (None, {A, B}))
        self.assertIn(ouverts.unites(self.tri)[0], self.arrets)

    def test_le_plus_ancien_regarde_reste_si_un_autre_n_a_servi_a_personne(self):
        self.ouvrir(A)
        self.tour("--oui")
        self.finir(self.tri)
        self.vieillir(A, 7200)
        ouverts.demander(B)
        self.assertEqual((self.x(self.tri), bool(self.x(A))), (None, True))

    def test_demande_ou_ouvert_il_compte_comme_les_autres(self):
        for geste in (lambda: ouverts.demander(self.tri, personne=True), lambda: ouverts.regarder(self.tri, personne=True)):
            commun.ecrire_json(seuls.NOTES, {})
            self.tour("--oui")
            geste()
            self.assertNotIn("seul", self.x(self.tri))
            self.assertFalse(ouverts.fermer(self.tri, seul=True))
            ouverts.fermer(self.tri)
        ouverts.demander(self.tri, personne=True)
        ouverts.demander(self.tri, seul=True)  # le suivi arrive après lui : rien ne change
        self.assertNotIn("seul", self.x(self.tri))

    def test_celui_d_une_version_depassee_ou_d_une_pr_finie_s_eteint(self):
        self.tour("--oui")
        self.finir(self.tri)
        self.relever(conseil=None)
        self.assertEqual((self.tour("--oui"), self.servis()), ("", {self.tri}))
        self.prs["tache/tri"]["headRefOid"] = B
        self.assertIn("n'est plus à essayer", self.tour("--oui"))
        self.assertEqual(self.servis(), set())
        self.prs["tache/tri"]["headRefOid"] = self.tri
        self.ouvrir(self.tri, pr=7)  # demandé, lui
        self.prs["tache/tri"]["state"] = "MERGED"
        self.assertEqual((self.tour("--oui"), self.servis()), ("", {self.tri}))

    def test_un_module_qui_n_en_sert_qu_un(self):
        test_apercus.RECUS.clear()
        self.poser(modules, "plusieurs_apercus", lambda: None)
        self.poser(modules, "commandes", lambda: {"apercu": ("tests.test_apercus:ancienne", "")})
        self.tour("--oui")
        self.assertEqual(test_apercus.RECUS, [[self.tri, "--detache"]])
        commun.ecrire_json(reglages.APERCU_STATE, {"etat": "pret", "sha": self.tri, "adresse": "1.2.3", "servi": True})
        self.peupler(reglages.APERCU_UNIT, os.getpid())
        self.prs["tache/tri"]["headRefOid"] = B
        self.tour("--oui")
        self.assertEqual(test_apercus.RECUS[1], ["stop"])  # personne ne l'avait ouvert
        commun.ecrire_json(rendu.OUVERTS, {self.tri: 1})
        self.tour("--oui")
        self.assertEqual(len([x for x in test_apercus.RECUS if x == ["stop"]]), 1)  # ouvert : il reste, et rien ne le remplace

    def test_ce_que_le_module_declare(self):
        """Un module qui ne dit rien, ou autre chose que oui, ne laisse rien partir seul."""
        for dit, gratuit in (({}, False), ({"gratuit": "non"}, False), ({"gratuit": False}, False), ({"gratuit": True}, True)):
            with self.subTest(dit), mock.patch.object(modules, "_gratuites", set()), mock.patch.object(modules, "_apercus", []), mock.patch.object(modules, "_capacites", set()), \
                    mock.patch.object(modules, "charger", lambda: None):  # fmt: skip
                modules.apercus("m:preparer", "", **dit)
                modules.declarer("apercu")  # redit sans rien : la première tient
                self.assertEqual((self.VRAIE("apercu"), modules._apercus), (gratuit, [("m:preparer", "")]))
                modules.apercus("autre:preparer")  # une autre façon de préparer, qui ne dit rien
                self.assertFalse(self.VRAIE("apercu"))

    def test_l_exemple_le_declare_et_un_seul_apercu_aussi(self):
        with mock.patch.object(modules, "_gratuites", set()), mock.patch.object(modules, "_capacites", set()), mock.patch.object(modules, "charger", lambda: None):
            modules.declarer("apercu", gratuit=True)
            self.assertTrue(self.VRAIE("apercu"))
        self.assertIn("gratuit=True)", lire("exemples/module_apercu/__init__.py"))


if __name__ == "__main__":
    unittest.main()
