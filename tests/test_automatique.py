"""La mise à jour sans personne (`[outil] automatique`) : ce qui part, une seule fois, et tout ce qui la retient. GitHub est faux, et
l'unité qui installerait n'est que notée."""

import re
import time
from unittest import mock

from atboard.outil import miseajour, nouveaute, projets, version
from atboard.socle import commun, reglages
from atboard.versions import automatique, lancer, maj_par_pr
from tests import test_nouveaute
from tests.test_nouveaute import A, B, C


class Seule(test_nouveaute.Avec):
    def setUp(self):
        super().setUp()
        self.parties = []
        self.remplacer(reglages, OUTIL_AUTOMATIQUE=True, INSTALLE=True, ESSAI=False)
        self.remplacer(lancer, in_unit=lambda *a, **k: self.parties.append(a[1:]))
        self.publier({"v0.1.0": A, "v0.2.0": B})

    def publier(self, etiquettes):
        self.github(etiquettes, ["Neuf (#2)"])
        nouveaute.oublier()

    def test_une_version_publiee_part_une_fois(self):
        self.assertEqual((automatique.tour(), self.parties), ("0.2.0", [("mettre-a-jour", "0.2.0")]))
        self.assertIsNone(automatique.tour())  # en route
        miseajour.GESTE.noter("ok", "0.2.0")
        self.assertIsNone(automatique.tour())  # posée, puis quittée à la main : elle ne revient pas
        self.publier({"v0.1.0": A, "v0.2.0": B, "v0.3.0": C})
        self.assertEqual((automatique.tour(), len(self.parties)), ("0.3.0", 2))

    def test_ratee_elle_attend_un_jour_et_la_suivante_n_attend_pas(self):
        miseajour.GESTE.noter("echec", "0.2.0", "nginx refuse")
        self.assertIsNone(automatique.tour())
        with mock.patch.object(automatique.time, "time", lambda t=time.time(): t + automatique.APRES_ECHEC + 1):
            self.assertEqual(automatique.tour(), "0.2.0")
        miseajour.GESTE.noter("echec", "0.2.0", "nginx refuse")
        self.publier({"v0.1.0": A, "v0.2.0": B, "v0.3.0": C})
        self.assertEqual(automatique.tour(), "0.3.0")

    def test_ce_qui_la_retient(self):
        self.publier({"v0.1.0": A})  # à jour
        self.assertIsNone(automatique.tour())
        self.github(None)  # GitHub muet
        nouveaute.oublier()
        self.assertIsNone(automatique.tour())
        self.publier({"v0.1.0": A, "v0.2.0": B})
        with mock.patch.object(projets.GESTE, "en_cours", lambda: True):
            self.assertIsNone(automatique.tour())
        self.remplacer(reglages, OUTIL_INSTALLE=re.compile("outil/"))
        for etat in ("attente", "en_cours", "echec", "inconnu"):  # l'installateur du projet poserait aussi ce que main a changé
            with mock.patch.object(version, "constater", lambda etat=etat: {"etat": etat}):
                self.assertIsNone(automatique.tour(), etat)
        self.assertEqual(self.parties, [])
        with mock.patch.object(version, "constater", lambda: {"etat": "a_jour"}):
            self.assertEqual(automatique.tour(), "0.2.0")

    def test_fixee_par_le_projet_sa_pr_se_prepare_et_rien_ne_s_installe(self):
        pr = {"version": "0.1.5", "notre": True}
        preparees, vu = [], {"etat": "possible", "version": "0.2.0", "commit": B, "pr": None, "tache": None}
        self.remplacer(reglages, OUTIL_INSTALLE=re.compile("outil/"), OUTIL_FICHIER_VERSION="outil/version")
        self.remplacer(maj_par_pr, constater=lambda _: vu, preparer=preparees.append)
        cas = (({}, True), ({"etat": "prete", "pr": {**pr, "version": "0.2.0"}}, False), ({"etat": "prete", "pr": pr}, True), ({"etat": "prete", "pr": {**pr, "notre": False}}, False),
               ({"etat": "echec", "pr": pr, "tache": {"nom": "x"}}, False), ({"etat": "a_jour"}, False), ({"etat": "refus"}, False), ({"etat": "preparation", "version": "0.2.0"}, False))  # fmt: skip
        for change, attendu in cas:
            preparees.clear()
            with mock.patch.dict(vu, change):
                automatique.tour()
            self.assertEqual(preparees, [{"version": "0.2.0", "commit": B}] if attendu else [], change)
        maj_par_pr.GESTE.noter("ok", "0.2.0")  # ouverte, puis fermée par le propriétaire
        self.assertIsNone(automatique.tour())
        self.assertEqual(self.parties, [])

    def test_eteinte_ou_a_l_essai_rien_ne_tourne(self):
        with mock.patch.object(automatique.threading, "Thread") as fil:
            for change in ({"OUTIL_AUTOMATIQUE": False}, {"ESSAI": True}, {"INSTALLE": False}):
                with mock.patch.multiple(reglages, **change):
                    automatique.demarrer()
            fil.assert_not_called()
            automatique.demarrer()
            fil.assert_called_once_with(target=automatique._veiller, daemon=True)

    def veiller(self, *minutes):
        """Ce que fait la veille à chaque minute : (l'étiquette a changé, ce que rend le tour). Rend les minutes où elle a vraiment regardé."""
        class Assez(BaseException):
            pass

        heure, regards = [0], []
        reveil = mock.Mock(wraps=automatique._reveil)

        def attendre(delai):
            self.assertEqual(delai, automatique.VEILLE)
            heure[0] += 1
            if heure[0] == len(minutes):
                raise Assez

        def tour():
            regards.append(heure[0])
            if isinstance(minutes[heure[0]][1], Exception):
                raise minutes[heure[0]][1]

        reveil.wait = attendre
        self.addCleanup(automatique._reveil.clear)
        self.remplacer(automatique, _reveil=reveil, tour=tour)
        self.remplacer(nouveaute, a_change=lambda: minutes[heure[0]][0])
        with mock.patch.object(automatique.time, "sleep") as depart, mock.patch.object(automatique.time, "monotonic", lambda: 5000 + heure[0] * automatique.VEILLE):
            self.assertRaises(Assez, automatique._veiller)
        depart.assert_called_once_with(automatique.DEPART)  # rien avant que la page soit debout
        return regards

    def test_elle_ne_regarde_vraiment_que_si_quelque_chose_a_change_ou_au_quart_d_heure(self):
        rien = (False, None)
        self.assertEqual(self.veiller(rien, rien, (True, None), *[rien] * 16), [0, 2, 17])

    def test_un_regard_qui_rate_n_arrete_pas_les_suivants(self):
        dits = []
        self.remplacer(commun, dire=dits.append)
        self.assertEqual((self.veiller((True, RuntimeError("x")), (True, None)), dits), ([0, 1], ["mise à jour automatique : RuntimeError"]))

    def test_publiee_d_ici_son_tour_vient_tout_de_suite_et_une_fois(self):
        self.addCleanup(automatique._reveil.clear)
        automatique.reveiller()
        self.assertTrue(automatique._reveil.wait(0))  # l'attente en cours s'arrête là
        self.assertEqual(self.veiller((False, None), (False, None)), [0])
        self.assertFalse(automatique._reveil.is_set())
