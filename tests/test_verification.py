"""Ne faire vérifier que les corrections : ce qu'on demande au relecteur, ce qu'on garde de sa réponse, ce que la liste de contrôles en dit ;
et à qui confier une relecture (relecture/verification.py, relecture/conseil.py). Aucun relecteur n'est lancé.

    python3 -m unittest tests.test_verification
"""

import contextlib
import io
import time
import unittest
from unittest import mock

from atboard.contexte import constats
from atboard.discord import niveaux
from atboard.pr import controles, regles
from atboard.relecture import commandes, conseil, demandes, passe, points, relecteurs, verification
from atboard.socle import commun, reglages, systeme
from tests import aides
from tests.test_choix import lu
from tests.test_pr import AUTRE, DEFAUT, regler
from tests.test_relecture import Projet

NOTE, APRES = "2026-01-05T08:00:00+00:00", "2026-01-05T09:00:00Z"


def remarque(ref, gravite="important", statut="nouveau", texte="Le défaut"):
    return {"id": ref, "titre": f"Titre {ref}", "gravite": gravite, "ou": "a.py:1", "texte": texte, "statut": statut}


class AvecRelecture(Projet):
    def setUp(self):
        super().setUp()
        self.base = self.commit({"a.py": "x = 1\n"})
        self.relu = self.commit({"a.py": "x = 2\n"})
        self.tete = self.commit({"a.py": "x = 3\n"})
        self.pr = aides.pr(headRefOid=self.tete, title="Une route", url="https://github.com/exemple/projet/pull/7", body="")
        self.prompts, self.dits, self.commentaires, self.reponse, self.pendant = [], [], [], [], lambda: None
        for module, nom, valeur in ((relecteurs, "lancer", self.lancer), (niveaux, "signaler", lambda genre, texte: self.dits.append((genre, texte))),
                                    (passe, "poser_commentaire", lambda n, corps: self.commentaires.append(corps)), (commun, "sh", self.sh), (commun, "run", mock.Mock(return_value=mock.Mock(returncode=0)))):  # fmt: skip
            self.remplacer(module, nom, valeur)
        self.garder(remarque("R1", "bloquant"), remarque("R2"), remarque("R3", statut="résolu"), remarque("R4"), corriges=("R1", "R2"))

    def sh(self, *args, **_):
        return self.base if args[:2] == ("git", "merge-base") else ""

    def lancer(self, compte, dossier, prompt, depuis):
        self.prompts.append((compte, prompt, depuis))
        self.pendant()
        return {"resume": "r", "remarques": self.reponse}, [{"input_tokens": 1}]

    def garder(self, *remarques, corriges=()):
        commun.ecrire_json(f"{reglages.RELECTURE}/7.json", {"sha": self.relu, "date": NOTE, "relecteur": DEFAUT, "tours": 2, "resume": "Ajoute une route.", "remarques": [*remarques], "historique": []})
        commun.ecrire_json(f"{reglages.RELECTURE}/7.corriges.json", {ref: {"date": APRES} for ref in corriges})
        commun.ecrire_json(f"{reglages.RELECTURE}/7.en_cours.json", {ref: {"date": APRES} for ref in corriges})

    def lire(self, quoi=""):
        return commun.lire_json(f"{reglages.RELECTURE}/7{quoi}.json")

    def etats(self, demande=None):
        return {c["cle"]: c["etat"] for c in controles._relecture(self.pr, points.review_of(self.pr), demande)}


class Verifier(AvecRelecture):
    def test_de_declare_a_verifie(self):
        commun.ecrire_json(f"{reglages.RELECTURE}/7.classes.json", {"R4": {"date": APRES}})
        self.assertEqual(self.etats(), {"relecture": "a_refaire", "corrections": "declare", "verification": "non_fait"})
        self.assertEqual(self.etats({"etat": "demandee", "corriges": True}), {"relecture": "a_refaire", "corrections": "declare", "verification": "en_cours"})
        self.reponse = [remarque("R1", statut="résolu"), remarque("R2", statut="résolu"), remarque("R3", statut="résolu"), remarque("R9", "bloquant")]
        verification.verifier(self.pr, AUTRE)
        self.assertEqual(self.etats(), {"relecture": "a_refaire", "corrections": "reussi", "verification": "reussi"})
        ((compte, prompt, depuis),) = self.prompts
        self.assertEqual((compte, depuis), (AUTRE, self.relu))  # seulement ce qui a changé depuis la relecture
        dites, vues = prompt.split("Remarques déjà vérifiées")
        self.assertTrue("- R1 « Titre R1 » [bloquant] a.py:1 — Le défaut" in dites and "- R2 " in dites and "- R3 " in vues and "- R4 " not in prompt, prompt)
        self.assertIn("Ne relis PAS la PR", prompt)
        garde = self.lire()
        self.assertEqual((garde["sha"], garde["date"], garde["relecteur"], garde["tours"]), (self.relu, NOTE, DEFAUT, 2))  # la relecture reste celle qu'elle était
        self.assertEqual([r["id"] for r in garde["remarques"]], ["R1", "R2", "R3", "R4"])  # il n'en relève pas de nouvelle
        self.assertEqual([(v["relecteur"], v["sha"], v["points"]) for v in garde["verifications"]], [(AUTRE, self.tete, ["R1", "R2", "R3"])])
        self.assertEqual((self.lire(".corriges"), self.lire(".en_cours")), ({}, {}))
        qui, autre = reglages.RELECTEURS[DEFAUT], reglages.RELECTEURS[AUTRE]
        self.assertIn(f"## Relecture {qui} — `{self.relu[:8]}`", self.commentaires[0])
        self.assertIn(f"_Corrections vérifiées par {autre} au commit `{self.tete[:8]}` : 3 bien corrigées. Le reste de la PR n'a pas été relu._", self.commentaires[0])
        self.assertEqual(self.dits, [("relecture", f"🔎 PR #7 « Une route » — corrections vérifiées ({autre}) : 3 bien corrigées. {self.pr['url']}")])
        self.assertIn("ses corrections ont été vérifiées sur celle-ci", constats.de(self.pr)[-1]["dit"])
        self.pr["headRefOid"] = self.commit({"a.py": "x = 4\n"})  # le code change encore
        self.assertEqual(self.etats(), {"relecture": "a_refaire", "corrections": "reussi", "verification": "a_refaire"})

    def test_une_correction_qui_n_en_est_pas_une_se_rouvre(self):
        self.reponse = [remarque("R1", "mineur", "toujours ouvert", "Le cas vide casse encore"), remarque("R2", statut="résolu"), remarque("R3", statut="résolu")]
        verification.verifier(self.pr, AUTRE)
        vue = points.review_of(self.pr)
        r1 = next(r for r in vue["remarques"] if r["id"] == "R1")
        self.assertEqual((r1["gravite"], r1["texte"], r1["corrige"], r1["en_cours"]), ("bloquant", "Le cas vide casse encore", False, None))  # sa gravité ne se négocie pas
        self.assertEqual((vue["a_jour"], vue["bloquantes_ici"]), (False, 1))
        self.assertEqual(self.etats()["verification"], "echoue")
        self.assertIn("2 bien corrigées, 1 encore ouverte (R1)", self.dits[0][1])
        with mock.patch.object(regles, "ci_state", lambda pr: "ok"):  # vue sur CETTE version, elle se confirme avant de fusionner
            self.assertIn("points bloquants", regles.merge_refusal(self.pr, self.tete, True, ["a.py"]))

    def test_sans_reponse_une_correction_reste_declaree(self):
        self.reponse = [remarque("R1", statut="résolu")]
        verification.verifier(self.pr, AUTRE)
        self.assertEqual([*self.lire(".corriges")], ["R2"])
        self.assertIsNone(points.review_of(self.pr)["verifiee"])  # R3 n'a pas été redite : on ne dit pas « tout est vérifié »
        self.reponse = [remarque("R9")]
        with self.assertRaisesRegex(RuntimeError, "sur aucune des corrections"):
            verification.verifier(self.pr, AUTRE)
        self.assertEqual(len(self.lire()["verifications"]), 1)

    def test_redite_corrigee_pendant_la_verification_elle_le_reste(self):
        neuve = {"R1": {"date": "2026-01-05T10:00:00Z"}, "R2": {"date": APRES}}
        self.pendant = lambda: commun.ecrire_json(f"{reglages.RELECTURE}/7.corriges.json", neuve)
        self.reponse = [remarque("R1", statut="toujours ouvert"), remarque("R2", statut="résolu")]
        verification.verifier(self.pr, AUTRE)
        self.assertEqual(self.lire(".corriges"), {"R1": neuve["R1"]})

    def test_rien_a_verifier(self):
        self.garder(remarque("R1"))
        with self.assertRaisesRegex(RuntimeError, "aucune correction à vérifier"):
            verification.verifier(self.pr, AUTRE)
        self.assertEqual(self.prompts, [])


class Demander(AvecRelecture):
    def relire(self, *argv):
        dit = io.StringIO()
        with contextlib.redirect_stdout(dit), contextlib.redirect_stderr(dit):
            try:
                code = commandes.cmd_relire(list(argv))
            except SystemExit as exc:
                code = exc.code
        return code, dit.getvalue()

    def test_la_demande_le_retient_jusqu_a_sa_fin(self):
        code, dit = self.relire("7", "--avec", AUTRE, "--corriges")
        self.assertEqual((code, commun.lire_json(f"{reglages.DEMANDES}/7.json")["corriges"]), (0, True))
        self.assertIn("Vérification des corrections de la PR #7", dit)
        self.reponse = [remarque("R1", statut="résolu"), remarque("R2", statut="résolu")]
        with mock.patch.object(demandes, "demande_traitee", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            demandes.relectures([self.pr])  # coupée juste après
        self.assertEqual(len(self.prompts), 1)
        demandes.relectures([self.pr])
        self.assertEqual((len(self.prompts), commun.lire_json(f"{reglages.DEMANDES}/7.json")), (1, {}))  # elle ne se rejoue pas
        self.assertEqual(self.relire("7", "--corriges")[0], 1)  # plus rien n'est à vérifier
        self.relire("7", "--avec", AUTRE)
        self.assertNotIn("corriges", commun.lire_json(f"{reglages.DEMANDES}/7.json"))

    def test_sans_choix_c_est_celui_que_la_page_conseille(self):
        """Le même calcul des deux côtés (relecture/conseil.py) : ceux qui ont travaillé à la PR, d'après sa tâche, puis les quotas."""
        self.remplacer(systeme, "pret", lambda compte: True)
        lus = {"codex": lu(12), DEFAUT: lu(5)}
        self.remplacer(conseil.quotas, "quotas", lambda: lus)
        self.remplacer(conseil.depot, "gh", lambda *a, **_: {"headRefName": "tache/route", "author": {"login": "quelqu-un"}})
        self.remplacer(conseil.depot, "worktrees", lambda: [{"nom": "route", "branche": "tache/route"}])
        self.remplacer(conseil.releve, "lire", dict)
        self.remplacer(reglages, "REGISTRE", f"{reglages.RELECTURE}/taches")
        commun.ecrire_json(f"{reglages.REGISTRE}/route.json", {"compte": DEFAUT})
        code, dit = self.relire("7")
        self.assertEqual((code, commun.lire_json(f"{reglages.DEMANDES}/7.json")["relecteur"]), (0, "codex"))
        self.assertIn("Relecteur conseillé : Claude a écrit ce code ; Codex a utilisé 12 % de sa semaine. Un autre : --avec.", dit)
        self.assertEqual(conseil.de_la_pr("tache/route", None, {"compte": DEFAUT, "jetons": None}), conseil.de_ce_numero(7))
        with mock.patch.object(conseil.depot, "gh", lambda *a, **_: None):  # GitHub muet : le premier qui peut relire, comme avant
            self.assertNotIn("conseillé", self.relire("7")[1])
        self.assertEqual(commun.lire_json(f"{reglages.DEMANDES}/7.json")["relecteur"], relecteurs.defaut())

    def test_un_quota_epuise_garde_ce_qui_etait_demande(self):
        demandes.demander(7, AUTRE, True)
        with mock.patch.object(verification, "verifier", side_effect=relecteurs.QuotaEpuise(time.time() + 99, "quota")), mock.patch.object(demandes.annonces, "dire"):
            demandes.relectures([self.pr])
        self.assertTrue(commun.lire_json(f"{reglages.DEMANDES}/7.json")["corriges"])
        with mock.patch.object(reglages, "DEMANDES", f"{reglages.RELECTURE}/demandes"):
            self.assertEqual({k: v for k, v in points.review_request(7).items() if k in ("etat", "corriges")}, {"etat": "attente", "corriges": True})


class Conseiller(Projet):
    def setUp(self):
        super().setUp()
        self.remplacer(systeme, "pret", lambda compte: True)

    def test_un_autre_fournisseur_qui_a_du_quota(self):
        releves = {"principal": lu(5), "second": lu(5), "codex": lu(12)}
        vu = conseil.conseiller(["principal", "second", None], releves)
        self.assertEqual(vu, {"relecteur": "codex", "raison": "Claude a écrit ce code ; Codex a utilisé 12 % de sa semaine"})
        self.assertEqual(conseil.conseiller(["codex"], releves)["relecteur"], DEFAUT)
        self.assertIsNone(conseil.conseiller([None], releves))  # on ne sait pas qui a écrit
        self.assertIsNone(conseil.conseiller(["principal", "codex"], releves))  # tous y ont écrit

    def test_aucun_conseil_sans_quota_connu(self):
        for releves in ({}, {"codex": lu(95)}, {"codex": lu(5, age=3 * 3600)}):
            self.assertIsNone(conseil.conseiller(["principal"], releves), releves)
        commun.ecrire_json(reglages.PAUSES, {"codex": time.time() + 99})  # son dernier refus dit qu'il est épuisé
        self.assertIsNone(conseil.conseiller(["principal"], {"codex": lu(5)}))

    def test_l_ordre_des_reglages(self):
        regler(self, RELECTEURS={AUTRE: "Claude (Second)", DEFAUT: "Claude (Principal)"})
        self.assertEqual(conseil.conseiller(["codex"], {DEFAUT: lu(1), AUTRE: lu(50)})["relecteur"], AUTRE)


if __name__ == "__main__":
    unittest.main()
