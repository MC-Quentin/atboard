"""Les règles réunies : la page, le terminal et Discord lisent les mêmes, là où deux copies pouvaient diverger."""

import os
import tempfile
import unittest
from unittest import mock

from atboard.apercu import etat
from atboard.discord import niveaux
from atboard.pr import bilan, regles, suivi
from atboard.socle import commun, depot, reglages, systeme
from tests import aides
from tests.test_pr import regler


def controle(nom, conclusion, etat="COMPLETED", debut="2030-01-15T10:00:00Z"):
    return {"name": nom, "conclusion": conclusion, "status": etat, "startedAt": debut}


REQUIS, TESTS = "Contrôle requis", "Tests"  # la CI d'un projet inventé : son contrôle requis, puis celui qui naît après lui


class Ci(unittest.TestCase):
    MOTS = {"aucune": "pas de CI", "attente": "CI en attente", "echec": "CI ✗", "en_cours": "CI en cours", "ok": "CI ✓"}

    def setUp(self):
        regler(self, CI_REQUISE=REQUIS, CI_CONTROLES=(REQUIS, TESTS))

    PASSAGES = ([], [controle(REQUIS, "SUCCESS")], [controle(REQUIS, "SUCCESS"), controle(TESTS, "SUCCESS")],
                [controle(REQUIS, "SUCCESS"), controle(TESTS, "", "IN_PROGRESS")], [controle(REQUIS, "SUCCESS"), controle(TESTS, "CANCELLED")],
                [controle(REQUIS, "SKIPPED"), controle(TESTS, "SKIPPED")], [controle(REQUIS, "ETAT_INCONNU")])  # fmt: skip

    def les_mots(self):
        return {regles.ci_state(pr): regles.ci_summary(pr) for brouillon in (False, True) for passages in self.PASSAGES
                for pr in [{"isDraft": brouillon, "statusCheckRollup": passages}]}  # fmt: skip

    def test_le_terminal_dit_ce_que_dit_la_page(self):
        self.assertEqual(self.les_mots(), self.MOTS)  # les cinq états, chacun avec son mot

    def test_un_projet_sans_ci_nommee_a_les_memes_mots(self):
        regler(self, CI_REQUISE="", CI_CONTROLES=())
        dits = self.les_mots()
        self.assertEqual(dits, {etat: self.MOTS[etat] for etat in dits})
        self.assertEqual(regles.ci_summary({"isDraft": False, "statusCheckRollup": []}), "CI ✓")  # rien n'est attendu : rien n'attend
        self.assertEqual(regles.ci_summary({"isDraft": True, "statusCheckRollup": []}), "pas de CI")

    PAS_NES = [controle(REQUIS, "SUCCESS")]  # les tests n'ont pas commencé
    RELANCE = [controle(REQUIS, "SUCCESS"), controle(TESTS, "CANCELLED", debut="2030-01-15T09:00:00Z"), controle(TESTS, "", "IN_PROGRESS")]
    ECHEC = [controle(REQUIS, "SUCCESS"), controle(TESTS, "FAILURE", debut="2030-01-15T09:00:00Z"), controle("Construction", "FAILURE")]
    VERTE = [controle(REQUIS, "SUCCESS"), controle(TESTS, "SUCCESS")]

    def dits(self, notes, *passages):
        """Ce que le suivi dit de la CI, tour après tour."""
        dits = []
        with mock.patch.object(niveaux, "signaler", lambda genre, texte: dits.append(texte.split("CI ")[1].split(".")[0]) if genre.startswith("ci") else None):
            for controles in passages:
                suivi.evenements([aides.pr(url="u", title="t", headRefName="tache/t", statusCheckRollup=controles)], notes)
        return dits

    def test_le_suivi_n_annonce_que_ce_que_dit_la_page(self):
        self.assertEqual(self.dits({"0": {}}, self.PAS_NES, self.RELANCE), [])  # ni réussie avant ses tests, ni en échec pour un passage relancé
        dit = self.dits({"0": {}}, self.PAS_NES, self.ECHEC, self.RELANCE, self.VERTE, self.VERTE)
        self.assertEqual(len(dit), 2)
        self.assertTrue(TESTS in dit[0] and "Construction" in dit[0] and REQUIS not in dit[0], dit)
        self.assertTrue(dit[1].startswith("réussie"), dit)

    def test_un_projet_sans_ci_n_a_rien_a_annoncer(self):
        regler(self, CI_REQUISE="", CI_CONTROLES=())
        self.assertEqual(self.dits({"0": {}}, [], []), [])
        self.assertEqual(self.dits({"0": {}}, [], self.VERTE), [])  # l'état ne change pas : verte avant, verte après

    def test_les_etats_deja_ecrits_ne_font_partir_aucune_salve(self):
        """Relevés par l'ancienne règle : la nouvelle les juge autrement, sans que rien se soit passé sur GitHub."""
        for ancienne, controles in (("echec", self.VERTE), ("ok", self.ECHEC), ("attente", self.VERTE), (None, self.ECHEC)):
            notes = {"7": {"etat": "OPEN", "brouillon": False, "sha": aides.TETE, "ci": ancienne, "vu_sha": 1}}
            self.assertEqual(self.dits(notes, controles, controles), [], ancienne)
            self.assertEqual(notes["7"]["ci"], regles.ci_state({"isDraft": False, "statusCheckRollup": controles}))
            self.assertEqual(len(self.dits(notes, self.RELANCE, self.VERTE if controles is self.ECHEC else self.ECHEC)), 1)  # la suite se dit
        notes = {"7": {"etat": "OPEN", "brouillon": False, "sha": "b" * 40, "ci": "ok", "vu_sha": 1}}
        self.assertEqual(len(self.dits(notes, self.ECHEC)), 1)  # un commit neuf : son échec est une nouvelle

    def test_le_bilan_dit_ce_que_dit_la_page(self):
        vues = [aides.pr(title="t", statusCheckRollup=c) for c in (self.PAS_NES, self.RELANCE, self.VERTE, self.ECHEC)]
        self.assertEqual(bilan._agents(vues, set()), (["#7 t — CI en échec"], ["#7 t (CI en attente)", "#7 t (CI en cours)", "#7 t (CI réussie)"]))
        regler(self, CI_REQUISE="", CI_CONTROLES=())
        self.assertEqual(bilan._agents([aides.pr(title="t", statusCheckRollup=[])], set()), ([], ["#7 t"]))  # pas de CI : rien n'a réussi


class Risque(unittest.TestCase):
    pr = staticmethod(lambda *niveaux: {"labels": [{"name": f"risque:{n}"} for n in niveaux] + [{"name": "relecture:ok"}]})

    def test_une_etiquette_et_une_seule(self):
        regler(self, RISQUE_ETIQUETE=True)
        self.assertEqual([regles.risk_of(self.pr(n)) for n in reglages.RISQUES], [*reglages.RISQUES])
        for douteux in (self.pr(), self.pr("faible", "eleve"), self.pr("énorme")):
            self.assertIsNone(regles.risk_of(douteux))
        self.assertEqual(regles.risk_of(self.pr("faible"), [".github/workflows/ci.yml"]), "eleve")

    def test_sans_etiquette_le_niveau_des_reglages(self):
        for defaut in reglages.RISQUES:
            regler(self, RISQUE_ETIQUETE=False, RISQUE_DEFAUT=defaut)
            for vue in (self.pr(), self.pr("faible"), self.pr("faible", "eleve"), {}):
                self.assertEqual((regles.risk_of(vue), regles.risk_of(vue, None), regles.risk_of(vue, [".github/x"])), (defaut,) * 3)


class SessionVivante(unittest.TestCase):
    def test_dans_le_worktree_ou_dessous_jamais_a_cote(self):
        procs = [("/w/route/app", "principal", ["claude"])]
        self.assertTrue(systeme.session_alive("/w/route", procs))
        self.assertFalse(systeme.session_alive("/w/rou", procs))
        self.assertFalse(systeme.session_alive("/w/route", []))
        with mock.patch.object(systeme, "processes", return_value=(procs, False)):
            self.assertTrue(systeme.session_alive("/w/route"))


class Apercu(unittest.TestCase):
    def constater(self, ecrit, *vivantes):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(reglages, "APERCU_STATE", f"{tmp}/a.json"), \
                mock.patch.object(systeme, "peuple", lambda unite: unite in vivantes):  # fmt: skip
            if ecrit is not None:
                commun.ecrire_json(reglages.APERCU_STATE, ecrit)
            return etat.constater(), etat.apercu_target()

    def test_l_etat_ecrit_confronte_a_ce_qui_tourne(self):
        pret = {"etat": "pret", "sha": "a" * 40}
        prep = f"{reglages.APERCU_PREP}.service"
        self.assertEqual(self.constater(None), ({"etat": "aucun"}, None))
        self.assertEqual(self.constater(pret, reglages.APERCU_UNIT)[1], "a" * 40)
        vu, sert = self.constater(pret)
        self.assertEqual((vu["etat"], sert), ("arrete", None))
        self.assertEqual(self.constater({"etat": "preparation"}, prep)[0]["etat"], "preparation")
        vu, _ = self.constater({"etat": "preparation"})
        self.assertEqual((vu["etat"], vu["message"]), ("echec", "préparation interrompue"))


class Etats(unittest.TestCase):
    """Un état se lit et s'écrit d'une seule façon (socle/commun.py)."""

    def test_illisible_vaut_vide_et_l_ecriture_est_entiere(self):
        with tempfile.TemporaryDirectory() as tmp:
            chemin = f"{tmp}/neuf/x.json"
            self.assertEqual(commun.lire_json(chemin), {})
            commun.ecrire_json(chemin, {"é": 1})
            self.assertEqual((commun.lire_json(chemin), os.stat(chemin).st_mode & 0o777), ({"é": 1}, 0o644))
            for casse in ("", "{", "[1]", "null"):
                with open(chemin, "w") as f:
                    f.write(casse)
                self.assertEqual(commun.lire_json(chemin), {}, casse)
            with self.assertRaises(TypeError):
                commun.ecrire_json(chemin, {"x": object()})
            self.assertEqual(os.listdir(f"{tmp}/neuf"), ["x.json"])  # aucun brouillon laissé

    def test_une_erreur_ne_cite_jamais_le_corps_d_une_commande(self):
        with self.assertRaises(RuntimeError) as vu:
            commun.run(["false", "a", "b", "c", "un message entier"], cwd="/")
        self.assertNotIn("message", str(vu.exception))

    def test_les_worktrees_des_taches(self):
        sortie = "\n\n".join([f"worktree {reglages.MAIN}\nbranch refs/heads/main", f"worktree {reglages.WT_ROOT}/route\nbranch refs/heads/tache/route",
                              f"worktree {reglages.WT_ROOT}/_apercu\ndetached", f"worktree {reglages.WT_FALLBACK}/x\ndetached", f"worktree {reglages.RELECTURE_TMP}/relecture-7-a\ndetached"])  # fmt: skip
        with mock.patch.object(commun, "run", return_value=sortie):
            self.assertEqual([(w["nom"], w["branche"]) for w in depot.worktrees()], [("route", "tache/route"), ("x", None)])


if __name__ == "__main__":
    unittest.main()
