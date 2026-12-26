"""Ce que prend d'habitude un aperçu, mesuré sur les précédents, et jamais confondu : construire, ou rallumer (atboard/apercu/durees.py) ;
et « Voir » touché deux fois ne le reprend pas du début.

    python3 -m unittest tests.test_durees
"""

import time
import unittest
from unittest import mock

from atboard.apercu import durees, etat, ouverts
from atboard.socle import commun, reglages
from atboard.versions import apercus, lancer
from tests.test_apercus import A, B, C, D, Machine


class Habitude(Machine):
    def il_y_a(self, secondes):
        return mock.patch.object(commun, "now_iso", lambda: time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(time.time() - secondes)))

    def passer(self, sha, mis, construit=True):
        """Un aperçu qui a mis ce temps à être prêt, puis se ferme."""
        with self.il_y_a(mis):
            ouverts.demander(sha)
        if construit:
            ouverts.noter(sha, etape="construction")
        ouverts.noter(sha, etape="demarrage")
        self.peupler(self.servir(sha))
        self.assertTrue(ouverts.noter(sha, etat="pret"))
        ouverts.fermer(sha)

    def habituel(self, sha, **note):
        if note:
            ouverts.noter(sha, **note)
        return next(x["habituel"] for x in ouverts.constater()["apercus"] if x["sha"] == sha)

    def test_construire_et_rallumer_se_comptent_a_part(self):
        ouverts.construits([C, D])
        self.passer(A, 100)
        ouverts.demander(B)
        self.assertIsNone(self.habituel(B))  # une seule fois n'est pas une habitude
        ouverts.fermer(B)
        for sha, mis in ((B, 140), (A, 900)):  # une fois bloquée ne change pas ce qui est habituel
            self.passer(sha, mis)
        ouverts.demander(B)
        self.assertAlmostEqual(self.habituel(B), 140, delta=2)
        self.assertIsNone(self.habituel(B, etape="demarrage"))  # déjà construite, finalement : cette durée-là n'a jamais été mesurée
        ouverts.fermer(B)
        for mis in (4, 6):
            self.passer(C, mis)  # construite d'avance : l'étape « construction » de son module n'y change rien
        ouverts.demander(D)
        self.assertAlmostEqual(self.habituel(D), 5, delta=2)
        self.peupler(self.servir(D))
        ouverts.noter(D, etat="pret")
        self.assertIsNone(self.habituel(D))

    def test_les_dernieres_seulement_et_rien_d_absurde(self):
        for mis in range(100, 100 + 10 * (durees.GARDEES + 3), 10):
            durees.retenir({"debut": self.iso(mis), "a_construit": True})
        self.assertEqual(len(commun.lire_json(reglages.APERCU_DUREES)["construite"]), durees.GARDEES)
        self.assertAlmostEqual(durees.habituel({"a_construit": True}), 170, delta=2)
        for debut in (None, "hier", self.iso(-60), self.iso(3 * durees.FOLLE)):
            durees.retenir({"debut": debut, "etape": "demarrage"})
        self.assertNotIn("rallumee", commun.lire_json(reglages.APERCU_DUREES))
        commun.ecrire_json(reglages.APERCU_DUREES, {"construite": "abîmé"})
        self.assertIsNone(durees.habituel({"a_construit": True}))

    def iso(self, il_y_a):
        with self.il_y_a(il_y_a):
            return commun.now_iso()

    def test_le_module_qui_n_en_sert_qu_un(self):
        """Son protocole ne dit pas ce qui est construit d'avance : on l'apprend en le voyant faire."""
        self.peupler(f"{reglages.APERCU_PREP}.service", 1)
        self.peupler(reglages.APERCU_UNIT, 1)
        for mis in (60, 80):
            etat.ecrire(_garder=False, etat="preparation", etape="version", sha=A, debut=self.iso(mis))
            self.assertIsNone(etat.constater()["habituel"])
            etat.ecrire(etape="construction")
            etat.ecrire(etape="demarrage")
            etat.ecrire(etat="pret", servi=True)
        self.assertNotIn("habituel", etat.constater())
        etat.ecrire(_garder=False, etat="preparation", etape="construction", sha=B, debut=self.iso(5))
        self.assertAlmostEqual(etat.constater()["habituel"], 70, delta=2)

    def test_voir_deux_fois_ne_reprend_rien(self):
        lances = []
        self.poser(apercus, "plusieurs", lambda: False)
        self.poser(apercus, "disponible", lambda: True)
        self.poser(apercus.depot, "has_commit", lambda sha: True)
        self.poser(apercus.depot, "git", lambda *a, **_: a[1])
        self.poser(lancer, "run_atboard", lambda *a, **_: (lances.append(a[1]), (0, "", ""))[1])
        self.assertEqual((apercus.start_preview(A), lances), ((A, None), [A]))
        self.peupler(f"{reglages.APERCU_PREP}.service", 1)
        etat.ecrire(_garder=False, etat="preparation", etape="version", sha=A, debut=commun.now_iso())
        self.assertEqual((apercus.start_preview(A), lances), ((A, None), [A]))
        self.assertEqual((apercus.start_preview(B), lances), ((B, None), [A, B]))
        self.peupler(f"{reglages.APERCU_PREP}.service")  # morte en route : elle se reprend
        self.assertEqual((apercus.start_preview(A), lances), ((A, None), [A, B, A]))


if __name__ == "__main__":
    unittest.main()
