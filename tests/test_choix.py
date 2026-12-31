"""Quel compte proposer, avec quelle raison, et prévenir avant qu'un quota n'arrête une tâche (moteurs/choix.py, seuils/quota.py).

Aucun programme n'est lancé : les relevés sont écrits ici, dans un état jetable.

    python3 -m unittest tests.test_choix
"""

import time
import unittest
from types import SimpleNamespace
from unittest import mock

from atboard.contexte import archives
from atboard.discord import niveaux
from atboard.jetons import releve
from atboard.moteurs import choix, quotas
from atboard.seuils import quota, veiller
from atboard.socle import commun, depot, reglages, systeme
from atboard.versions import quotas as page
from tests.test_quotas import AvecQuotas

OPUS, SOL = "claude-opus-5-6", "gpt-6-sol"


def lu(semaine=None, fenetre=None, age=0, **modeles):
    now = int(time.time())
    return {"releve": now - age, **({"semaine": semaine, "semaine_fin": now + 5 * 86400} if semaine is not None else {}),
            **({"fenetre": fenetre, "fenetre_fin": now + 7200} if fenetre is not None else {}),
            **({"modeles": {m: {"semaine": p, "semaine_fin": now + 5 * 86400} for m, p in modeles.items()}} if modeles else {})}  # fmt: skip


def habitude(cout, combien=5):
    return {"combien": combien, "cout": cout, "traites": 2_000_000}


class Proposer(AvecQuotas):
    def test_un_compte_serre_un_autre_qui_a_de_la_place(self):
        vu = choix.proposer("principal", {"principal": lu(40, 91), "second": lu(12)}, OPUS, {"second": habitude(4.2)}, True)
        self.assertEqual(vu, {"compte": "second", "limite": "", "phrase":
                              "Principal a utilisé 91 % de ses 5 heures, Second 12 % de sa semaine ; ce genre de tâche y prend d'habitude 4,20 $ (5 tâches) ; il a aussi Opus."})  # fmt: skip

    def test_sans_raison_ou_sans_donnees_rien(self):
        for nom, releves in {"rien de relevé": {}, "aucun n'est serré": {"principal": lu(50), "second": lu(5)}, "l'autre est inconnu": {"principal": lu(95)},
                             "l'autre est serré aussi": {"principal": lu(95), "second": lu(70)}, "le relevé de l'autre est vieux": {"principal": lu(95), "second": lu(5, age=3 * 3600)},
                             "le sien est inconnu": {"second": lu(5)}}.items():  # fmt: skip
            self.assertIsNone(choix.proposer("principal", releves, OPUS), nom)
        with mock.patch.object(systeme, "pret", lambda compte: False):  # son programme n'est pas là
            self.assertIsNone(choix.proposer("principal", {"principal": lu(95), "second": lu(5)}, OPUS))

    def test_d_abord_qui_travaille_de_la_meme_facon(self):
        releves = {"principal": lu(95), "second": lu(50), "codex": lu(3)}
        self.assertEqual(choix.proposer("principal", releves, OPUS)["compte"], "second")
        vu = choix.proposer("principal", {**releves, "second": lu(85)}, OPUS)
        self.assertEqual(vu["compte"], "codex")
        self.assertIn("il travaille avec Codex, sans questions à choix dans la page", vu["phrase"])
        self.assertTrue(choix.proposer("codex", {"codex": lu(90), "second": lu(5)}, SOL)["phrase"].endswith(" ; il travaille avec Claude Code."))

    def test_la_limite_d_un_modele_dit_lequel(self):
        releves = {"principal": lu(30, Fable=96), "second": lu(10)}
        vu = choix.proposer("principal", releves, "claude-fable-5-2")
        self.assertEqual((vu["compte"], vu["limite"]), ("second", "Fable"))
        self.assertIn("96 % de sa semaine avec Fable", vu["phrase"])
        self.assertIn("il n'a pas Fable", vu["phrase"])
        self.assertIsNone(choix.proposer("principal", releves, OPUS))

    def test_nettement_moins_cher_avec_de_la_place(self):
        releves = {"principal": lu(30), "second": lu(10)}
        vu = choix.proposer("principal", releves, OPUS, {"principal": habitude(12, 9), "second": habitude(3.5)}, True)
        self.assertEqual(vu["compte"], "second")
        self.assertIn("Avec Second, ce genre de tâche prend d'habitude 3,50 $ (5 tâches), contre 12 $ avec Principal (9)", vu["phrase"])
        for habitudes in ({"principal": habitude(12), "second": habitude(9)}, {"second": habitude(3)}, {"principal": habitude(12)}, {"principal": habitude(12), "second": habitude(None)}):
            self.assertIsNone(choix.proposer("principal", releves, OPUS, habitudes, True), habitudes)
        self.assertIsNone(choix.proposer("principal", {**releves, "second": lu(75)}, OPUS, {"principal": habitude(12), "second": habitude(3)}))


class Habitudes(AvecQuotas):
    def resume(self, **taches):
        """{tâche: ((compte, modèle, jetons écrits)…)}"""
        return {"v": releve.VERSION, "releve": 1, "taches": {nom: [{"debut": 1, "fin": 2, "comptes": {c: {m: [0, 0, 0, 0, n]}}} for c, m, n in x] for nom, x in taches.items()}}

    def test_la_mediane_par_genre_et_par_compte(self):
        un = {f"p{k}": [("principal", OPUS, 50_000 * k)] for k in (1, 2, 3, 40)}  # 1, 2, 3 et 40 $
        peu = {f"s{k}": [("second", OPUS, 50_000)] for k in range(3)}
        codex = {f"c{k}": [("codex", SOL, 1000)] for k in range(4)}
        resume = self.resume(**un, **peu, **codex, passee=[("principal", OPUS, 10**7), ("second", OPUS, 10**7)])
        vues = releve.habitudes(resume, {**dict.fromkeys(un, "pr"), **dict.fromkeys(peu, "pr"), **dict.fromkeys(codex, "reponse"), "passee": "pr", "inconnue": "pr"})
        self.assertEqual(vues["pr"], {"principal": {"combien": 4, "cout": 2.5, "traites": 125_000}})  # trois tâches ne font pas une habitude, une tâche partagée non plus
        self.assertEqual(vues["reponse"], {"codex": {"combien": 4, "cout": None, "traites": 1000}})  # un prix inconnu n'est pas nul
        self.assertEqual(set(vues[""]), {"principal", "codex"})
        self.assertEqual(releve.habitudes({}, {"a": "pr"}), {})

    def test_ce_que_la_page_en_recoit(self):
        taches = {f"t{k}": [("second", OPUS, 50_000)] for k in range(4)}
        finies = [{"nom": nom, "pr": None, "commit": "abc" if k else None} for k, nom in enumerate(taches)] + [{"nom": "x", "pr": 7, "commit": None}]
        with mock.patch.object(archives, "lister", lambda: finies):
            vues = page.propositions({"principal": lu(95), "second": lu(5)}, self.resume(**taches))
        self.assertEqual({g: list(x) for g, x in vues.items()}, dict.fromkeys(("", "reponse", "commit", "pr", "discussion"), ["principal"]))
        self.assertIn("une tâche y prend d'habitude 1,00 $ (4 tâches)", vues[""]["principal"]["phrase"])
        self.assertNotIn("d'habitude", vues["commit"]["principal"]["phrase"])  # trois seulement
        self.assertEqual(page._genre({"pr": 7, "commit": "abc"}), "pr")
        self.assertEqual(page._genre({"pr": None, "commit": None, "discussion": True}), "discussion")

    def test_ce_qu_une_tache_en_risque(self):
        lus = {"principal": lu(40, 92), "second": lu(5)}
        vu = page.d_une_tache(lus, {"compte": "principal", "modele": OPUS}, "second")
        self.assertEqual((vu["compte"], vu["part"], vu["dite"], vu["autre"]), ("principal", 92, "de ses 5 heures", "second"))
        self.assertNotIn("autre", page.d_une_tache({"principal": lu(92)}, None, "principal"))
        self.assertIsNone(page.d_une_tache(lus, None, "second"))


class Prevenir(AvecQuotas):
    def setUp(self):
        super().setUp()
        self.dits, self.demandes, self.vues = [], [], {"trier": self.vue()}
        for objet, nom, valeur in ((depot, "worktrees", lambda: [{"nom": n, "chemin": f"/w/{n}"} for n in self.vues]), (systeme, "processes", lambda: ([(f"/w/{n}", "principal", []) for n in self.vues], False)),
                                   (quota, "conversations", SimpleNamespace(resume=lambda chemin, vivante: self.vues[chemin[3:]])), (reglages, "REGISTRE", "/nulle/part"),
                                   (quotas, "relever", lambda voulus=None, presse=False: self.demandes.append((voulus and [*voulus], presse))),
                                   (niveaux, "signaler", lambda genre, texte: self.dits.append((genre, texte)))):  # fmt: skip
            self.poser(objet, nom, valeur)

    def vue(self, compte="principal", modele=OPUS, etat="travaille", detail=None):
        return {"compte": compte, "modele": modele, "etat": etat, "detail": detail}

    def test_avant_l_arret_une_fois_par_limite(self):
        self.garder(principal=lu(40, 85), second=lu(12))
        quota.verifier()
        self.assertEqual((self.dits, self.demandes), ([], [(["principal"], True)]))  # rien d'approchant : les autres comptes ne sont pas demandés
        self.garder(principal=lu(40, 92), second=lu(12))
        quota.verifier()
        quota.verifier()
        ((genre, texte),) = self.dits
        self.assertEqual(genre, "question")
        for mot in ("**Principal** arrive au bout de son quota : 92 % de ses 5 heures, remise à zéro à ", "[trier](<", "#ouvrir=trier>)", "Second 12 % de sa semaine", "la passation est prête, rien ne change sans toi"):
            self.assertIn(mot, texte)
        neuve = lu(40, 92)
        neuve["fenetre_fin"] += 5 * 3600  # la fenêtre suivante
        self.garder(principal=neuve)
        quota.verifier()
        self.assertEqual(len(self.dits), 2)
        self.assertIn("Aucun autre compte n'a de place connue.", self.dits[1][1])

    def test_un_seul_message_pour_toutes_ses_taches(self):
        self.vues.update(ranger=self.vue(etat="attend", detail="sous_agents"), dort=self.vue(etat="attend"), ailleurs=self.vue("second"))
        self.garder(principal=lu(95), second=lu(12))
        quota.verifier()
        (texte,) = [t for _, t in self.dits]
        self.assertTrue("[trier]" in texte and "[ranger]" in texte and "[dort]" not in texte and "[ailleurs]" not in texte, texte)

    def test_la_limite_d_un_modele_ne_derange_que_qui_l_emploie(self):
        self.garder(principal=lu(40, Fable=95), second=lu(12))
        quota.verifier()
        self.assertEqual(self.dits, [])
        self.vues["fable"] = self.vue(modele="claude-fable-5-2")
        quota.verifier()
        self.assertIn("95 % de sa semaine avec Fable", self.dits[0][1])
        self.assertNotIn("[trier]", self.dits[0][1])

    def test_rien_quand_personne_ne_travaille_ni_juste_avant_la_remise_a_zero(self):
        self.vues["trier"] = self.vue(etat="attend")
        self.garder(principal=lu(99))
        quota.verifier()
        self.assertEqual((self.dits, self.demandes), ([], []))
        self.vues["trier"] = self.vue()
        self.garder(principal={**lu(fenetre=97), "fenetre_fin": time.time() + 120})
        quota.verifier()
        self.assertEqual(self.dits, [])

    def test_un_quota_illisible_n_empeche_ni_le_releve_ni_les_seuils(self):
        dits = []
        with mock.patch.object(veiller.releve, "cmd_jetons", return_value=0), mock.patch.object(veiller, "verifier") as seuils, mock.patch.object(veiller.releve, "lire", dict), \
                mock.patch.object(quota, "verifier", side_effect=OSError("disque")), mock.patch.object(commun, "dire", dits.append):  # fmt: skip
            self.assertEqual(veiller.cmd_jetons([]), 0)
        self.assertTrue(seuils.called)
        self.assertEqual(dits, ["quotas : OSError : disque"])


if __name__ == "__main__":
    unittest.main()
