"""Une relecture demandée tourne dans son unité : une à la fois, sans qu'une demande se perde ni se joue deux fois (relecture/demandes.py).

    python3 -m unittest tests.test_relectures_demandees
"""

import contextlib
import fcntl
import io
import os
import time
from unittest import mock

from atboard.discord import annonces
from atboard.pr import suivi
from atboard.relecture import demandes, passe, relecteurs
from atboard.socle import commun, depot, reglages
from tests import aides
from tests.test_pr import AUTRE, DEFAUT
from tests.test_relecture import Projet

VUE = {**aides.pr(), "title": "Un titre", "body": "", "url": "u", "headRefName": "tache/t", "labels": []}


class Coupee(BaseException):
    """La machine redémarre, ou l'unité est tuée : rien de ce qui suit ne s'exécute."""


class Demandees(Projet):
    def setUp(self):
        super().setUp()
        self.vue, self.retirees, self.relues = dict(VUE), [], []
        self.remplacer(depot, "gh", lambda *a, **_: self.vue)
        self.remplacer(commun, "sh", self.sh)
        self.remplacer(passe, "relire", self.relire)
        self.dites = mock.Mock()
        self.remplacer(annonces, "dire", self.dites)
        self.pendant = self.au_retrait = lambda: None
        self.refuse = False  # GitHub ne retire pas l'étiquette

    def sh(self, *args, check=True, **_):
        self.assertEqual(args[:3], ("gh", "pr", "edit"))
        self.au_retrait()
        if self.refuse:
            if check:
                raise RuntimeError("HTTP 502")
            return
        self.vue = {**self.vue, "labels": [l for l in self.vue["labels"] if l["name"] != args[-1]]}

    def relire(self, pr, relecteur):
        self.relues.append((pr["number"], relecteur))
        self.pendant()
        commun.ecrire_json(f"{reglages.RELECTURE}/{pr['number']}.json", {"date": demandes.dt.datetime.now(demandes.dt.timezone.utc).isoformat(timespec="seconds")})

    def unite(self, n="7"):
        with contextlib.redirect_stderr(io.StringIO()):
            try:
                return demandes.cmd_relecture_demandee([n])
            except SystemExit as exc:
                return exc.code

    def etat(self):
        return commun.lire_json(f"{reglages.RELECTURE}/7.etat.json").get("etat")

    def attend(self):
        return demandes.suivante([self.vue])

    def coupe(self):
        raise Coupee

    def test_le_tour_la_fait_partir_dans_son_unite_une_a_la_fois(self):
        demandes.demander(7, AUTRE)
        with mock.patch.object(suivi, "en_unite") as part, mock.patch.object(suivi, "en_marche", side_effect=[False, True]):
            suivi.faire_relire([self.vue])
            suivi.faire_relire([self.vue])  # elle tourne encore
            self.assertEqual(part.call_args_list, [mock.call(f"{reglages.PREFIXE}-relecture-pr", "relecture-demandee", "7", memoire="2G", plus=mock.ANY)])
            suivi.faire_relire([VUE | {"number": 8}])  # rien n'est demandé : rien ne part
            part.assert_called_once()
        with mock.patch.object(suivi, "en_unite", side_effect=RuntimeError("systemd")), mock.patch.object(suivi, "en_marche", return_value=False), contextlib.redirect_stderr(io.StringIO()) as dit:
            suivi.faire_relire([self.vue])  # le tour continue, la demande attend le suivant
        self.assertIn("relecture demandée : RuntimeError", dit.getvalue())
        self.assertEqual((self.relues, self.attend()), ([], 7))

    def test_a_l_essai_elle_se_montre_sans_rien_retirer(self):
        demandes.demander(7, AUTRE)
        with mock.patch.object(annonces, "ESSAI", True), mock.patch.object(suivi, "en_unite", side_effect=AssertionError):
            suivi.faire_relire([self.vue])
        self.assertEqual((self.relues, self.attend(), "debuts" in commun.lire_json(f"{reglages.DEMANDES}/7.json")), ([(7, AUTRE)], 7, False))

    def test_faite_sa_demande_part(self):
        demandes.demander(7, AUTRE)
        self.assertEqual((self.unite(), self.relues, self.attend(), self.etat()), (0, [(7, AUTRE)], None, None))

    def test_une_etiquette_se_fait_une_fois(self):
        self.vue["labels"] = [{"name": f"relire:{DEFAUT}"}]
        lue_avant = dict(self.vue)
        self.assertEqual((self.unite(), self.relues, self.attend()), (0, [(7, DEFAUT)], None))
        self.assertEqual(demandes.suivante([lue_avant]), 7)  # le tour avait lu l'étiquette juste avant qu'elle parte…
        self.assertEqual((self.unite(), len(self.relues)), (0, 1))  # … l'unité, elle, relit GitHub

    def test_deux_relectures_ne_se_croisent_jamais(self):
        demandes.demander(7, AUTRE)
        os.makedirs(reglages.RELECTURE, exist_ok=True)
        with open(f"{reglages.RELECTURE}/.en_cours", "w", encoding="utf-8") as seule:
            fcntl.flock(seule, fcntl.LOCK_EX)
            self.assertEqual((self.unite(), self.relues, self.attend()), (1, [], 7))
        self.assertEqual((self.unite(), len(self.relues)), (0, 1))

    def test_github_muet_la_demande_attend(self):
        demandes.demander(7, AUTRE)
        with mock.patch.object(depot, "gh", return_value=None):
            self.assertEqual((self.unite(), self.relues), (1, []))
        self.assertEqual(self.attend(), 7)

    def test_coupee_en_route_elle_reprend(self):
        demandes.demander(7, AUTRE)
        self.pendant = self.coupe
        with self.assertRaises(Coupee):
            self.unite()
        self.assertEqual(self.attend(), 7)
        self.pendant = lambda: None
        self.assertEqual((self.unite(), len(self.relues), self.attend(), self.etat()), (0, 2, None, None))

    def test_coupee_juste_apres_elle_ne_se_rejoue_pas(self):
        self.vue["labels"] = [{"name": f"relire:{AUTRE}"}]
        with mock.patch.object(demandes, "demande_traitee", side_effect=Coupee), self.assertRaises(Coupee):
            self.unite()
        self.assertEqual((self.attend(), self.etat()), (7, "en_cours"))
        self.assertEqual((self.unite(), len(self.relues), self.attend(), self.etat()), (0, 1, None, None))

    def test_toujours_coupee_elle_echoue_en_le_disant(self):
        demandes.demander(7, AUTRE)
        self.pendant = self.coupe
        for _ in range(demandes.DEPARTS):
            with self.assertRaises(Coupee):
                self.unite()
        self.assertEqual((self.unite(), len(self.relues), self.attend(), self.etat()), (0, demandes.DEPARTS, None, "echec"))
        self.assertIn("interrompue 2 fois", self.dites.call_args.args[1])

    def test_redemandee_pendant_qu_elle_tourne_elle_repart(self):
        commun.ecrire_json(f"{reglages.DEMANDES}/7.json", {"relecteur": AUTRE, "quand": "2030-01-15T10:00:00+00:00"})
        self.pendant = lambda: demandes.demander(7, DEFAUT)
        self.unite()
        self.pendant = lambda: None
        self.assertEqual((self.attend(), self.unite(), self.relues, self.attend()), (7, 0, [(7, AUTRE), (7, DEFAUT)], None))

    def tour(self):
        """Un tour du suivi, puis l'unité s'il en a lancé une."""
        with mock.patch.object(suivi, "en_unite") as part, mock.patch.object(suivi, "en_marche", return_value=False), contextlib.redirect_stderr(io.StringIO()):
            suivi.faire_relire([self.vue])
        return self.unite() if part.called else None

    def test_une_etiquette_que_github_garde_ne_la_refait_pas_a_chaque_tour(self):
        """Relecture, R2 : le fichier partait, l'étiquette restait, et le tour suivant y lisait une demande neuve, sans fin."""
        self.vue["labels"], self.refuse = [{"name": f"relire:{AUTRE}"}], True
        for _ in range(3):
            self.tour()
        self.assertEqual((self.relues, self.attend()), ([(7, AUTRE)], None))
        demandes.demander(7, AUTRE)  # le propriétaire la redemande, lui, quand il veut
        self.tour()
        self.assertEqual((len(self.relues), self.attend()), (2, None))
        self.vue["labels"].append({"name": f"relire:{DEFAUT}"})  # l'étiquette d'un autre relecteur reste une demande
        self.tour()
        self.assertEqual(self.relues[2:], [(7, DEFAUT)])
        self.refuse = False
        self.tour()
        self.assertEqual((self.vue["labels"], len(self.relues), commun.lire_json(demandes._faites(7))), ([], 3, {}))  # elles finissent par partir

    def test_une_demande_neuve_arrivee_pendant_le_menage_reste(self):
        """Relecture, R3 : coupée juste après sa relecture, ou de trop, elle se retire ; pas celle que le propriétaire fait à cet instant."""
        def faite():
            commun.ecrire_json(f"{reglages.RELECTURE}/7.json", {"date": "2030-01-15T10:00:00+00:00"})

        for avant in (faite, lambda: None):
            with self.subTest(avant):
                self.relues.clear()
                self.vue["labels"] = [{"name": f"relire:{AUTRE}"}]
                commun.ecrire_json(f"{reglages.DEMANDES}/7.json", {"relecteur": AUTRE, "quand": "2026-01-15T10:00:00+00:00", "debuts": [1_768_471_200] * demandes.DEPARTS})
                avant()
                self.au_retrait = lambda: demandes.demander(7, DEFAUT)
                self.unite()
                self.au_retrait = lambda: None
                self.assertEqual((self.relues, commun.lire_json(f"{reglages.DEMANDES}/7.json").get("relecteur")), ([], DEFAUT))
                with contextlib.suppress(OSError):
                    os.unlink(f"{reglages.RELECTURE}/7.json")
                self.assertEqual((self.unite(), self.relues, self.attend()), (0, [(7, DEFAUT)], None))

    def test_un_essai_ne_double_pas_la_relecture_en_cours(self):
        """Relecture, R8 : `python -m atboard.pr.suivi --essai` relit pour de vrai ; il attend son tour, comme l'unité."""
        demandes.demander(7, AUTRE)
        os.makedirs(reglages.RELECTURE, exist_ok=True)
        with open(f"{reglages.RELECTURE}/.en_cours", "w", encoding="utf-8") as seule, mock.patch.object(annonces, "ESSAI", True):
            fcntl.flock(seule, fcntl.LOCK_EX)
            with contextlib.redirect_stdout(io.StringIO()) as dit:
                suivi.faire_relire([self.vue])
        self.assertEqual((self.relues, self.attend()), ([], 7))
        self.assertIn("déjà en cours", dit.getvalue())

    def test_un_quota_epuise_n_est_pas_une_interruption(self):
        demandes.demander(7, AUTRE)
        self.pendant = mock.Mock(side_effect=relecteurs.QuotaEpuise(time.time() + 900, "quota"))
        self.unite()
        self.assertEqual((self.etat(), self.attend(), "debuts" in commun.lire_json(f"{reglages.DEMANDES}/7.json")), ("attente", None, False))
        commun.ecrire_json(reglages.PAUSES, {})
        self.assertEqual(self.attend(), 7)
