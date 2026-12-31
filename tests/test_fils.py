"""Un seul message par PR dans Discord, modifié ; un message à part quand c'est au propriétaire (discord/fils.py, pr/annoncer.py).

Aucun message réel : Discord est en mémoire (tests/faux_discord.py)."""

import unittest
from unittest import mock

from atboard.conversations import attentes
from atboard.discord import api, fils
from atboard.pr import annoncer, decider, github, rendu, suivi
from atboard.socle import commun, reglages
from tests.aides import REQUIS, TETE, check, pr
from tests.faux_discord import PAGE, AvecFaux

SUITE = "b" * 40


class Lignes(AvecFaux):
    def setUp(self):
        super().setUp()
        self.tour()  # le premier relève seulement ce qui est déjà là
        self.verbes()

    def vue(self, n=7, **plus):
        return pr(**{"number": n, "title": "feat(liste): trier la liste", "headRefName": "tache/tri", "url": f"https://example.org/pull/{n}", "mergeable": "MERGEABLE", **plus})

    def tour(self, *prs, pretes=()):
        """Un tour du suivi : ces PR, et les numéros de celles qui sont au propriétaire."""
        fiches = [{**decider.fiche(p, "tri"), "a_faire": ["aperçu conseillé"]} for p in prs if p["number"] in pretes]
        annoncer.accorder(prs, fiches, [("tri", "tache/tri", False, None)])

    def test_une_pr_de_son_ouverture_a_sa_fusion(self):
        self.tour(self.vue(isDraft=True))
        (message,) = self.faux.messages.values()
        self.assertEqual((message["content"], message["salon"], self.sonnent()), ("**#7 · Trier la liste**\nBrouillon", "1001", []))
        self.assertEqual([(b["label"], b["url"]) for b in message["components"][0]["components"]], [("La page", f"{PAGE}#ouvrir=tri"), ("La PR", "https://example.org/pull/7")])
        self.assertEqual(self.verbes(), ["POST"])
        self.tour(self.vue(isDraft=True))
        self.assertEqual(self.verbes(), [])  # rien n'a changé : rien n'est demandé
        self.tour(self.vue(statusCheckRollup=[REQUIS, check("Tests et construction", "", "IN_PROGRESS")]))
        self.assertEqual((self.verbes(), self.textes()), (["PATCH"], ["**#7 · Trier la liste**\nCI en cours"]))
        self.tour(self.vue(), pretes=[7])  # à lui : la ligne le dit, et un message à part sonne
        self.assertEqual(self.verbes(), ["PATCH", "POST"])
        self.assertEqual(self.textes()[0], "**#7 · Trier la liste**\nPrête à décider\n**À toi** : la fusionner, ou dire ce qui manque ; aperçu conseillé\nRéserves : pas relue, pas essayée")
        self.assertEqual(self.sonnent(), ["À toi : #7 « Trier la liste » est prête à décider, aperçu conseillé ; réserves : pas relue, pas essayée"])
        self.tour(self.vue(), pretes=[7])
        self.assertEqual(self.verbes(), [])
        self.tour(self.vue(state="MERGED"))  # décidée : une ligne, et plus rien qui sonne
        self.assertEqual((self.verbes(), self.textes()), (["PATCH", "DELETE"], ["✅ #7 · Trier la liste, fusionnée"]))
        self.assertEqual(list(self.faux.messages.values())[0]["components"], [])
        self.tour(self.vue(state="MERGED"))
        self.assertEqual((self.verbes(), fils.suivies()), ([], []))
        self.tour(self.vue(state="OPEN"))  # rouverte : le même message
        self.assertEqual((self.verbes(), len(self.faux.messages)), (["PATCH"], 1))

    def test_les_etapes(self):
        dit = lambda prete=None, **plus: annoncer.ligne(self.vue(**plus), "tri", prete)["texte"].split("\n")[1]  # noqa: E731
        self.assertEqual(dit(statusCheckRollup=[check(reglages.CI_REQUISE, "FAILURE")]), f"CI en échec : {reglages.CI_REQUISE}")
        self.assertEqual(dit(statusCheckRollup=[]), "CI attendue")
        self.assertEqual(dit(mergeable="CONFLICTING"), "En conflit avec main")
        self.assertEqual(dit(labels=[{"name": "relecture:bloquant"}]), "CI réussie · relecture : à corriger")
        self.assertEqual(annoncer.ligne(self.vue(state="CLOSED"), None, None)["texte"], "✖ #7 · Trier la liste, fermée sans fusion")

    def test_une_meme_version_ne_sonne_qu_une_fois(self):
        self.tour(self.vue(), pretes=[7])
        self.tour(self.vue())  # l'agent s'y remet : la sonnerie s'efface
        self.assertEqual(self.sonnent(), [])
        self.tour(self.vue(), pretes=[7])  # sans rien avoir changé
        self.assertEqual(self.sonnent(), [])
        self.tour(self.vue(headRefOid=SUITE), pretes=[7])  # une version neuve à regarder
        self.assertEqual(len(self.sonnent()), 1)
        self.tour(self.vue(headRefOid="c" * 40), pretes=[7])  # encore une : l'ancienne laisse sa place
        self.assertEqual((len(self.sonnent()), len(self.faux.messages)), (1, 2))

    def test_effacee_a_la_main_elle_ne_revient_pas(self):
        self.tour(self.vue(isDraft=True))
        self.faux.messages.clear()
        self.verbes()
        self.tour(self.vue())
        self.tour(self.vue(mergeable="CONFLICTING"))
        self.assertEqual((self.verbes(), self.textes()), (["PATCH"], []))
        self.tour(self.vue(), pretes=[7])  # ce qui l'attend sonne toujours
        self.assertEqual(len(self.sonnent()), 1)
        self.faux.messages.clear()
        self.tour(self.vue(), pretes=[7])
        self.assertEqual(self.textes(), [])
        self.tour(self.vue(state="MERGED"))
        self.assertEqual((self.textes(), fils.suivies()), ([], []))

    def test_discord_muet_se_rattrape_au_tour_suivant(self):
        self.faux.panne = "muet"
        self.tour(self.vue(), self.vue(8), pretes=[7])
        self.assertEqual((self.verbes(), self.textes()), (["POST"], []))  # le premier silence suffit : on n'insiste pas
        self.faux.panne = None
        self.tour(self.vue(), self.vue(8), pretes=[7])
        self.assertEqual((len(self.faux.messages), len(self.sonnent())), (3, 1))
        self.faux.panne = "muet"
        self.tour(self.vue(state="MERGED"), self.vue(8))
        self.faux.panne = None
        self.assertEqual(fils.suivies(), [7, 8])  # sa ligne attend toujours sa fin
        self.tour(self.vue(state="MERGED"), self.vue(8))
        self.assertEqual((len(self.faux.messages), self.sonnent()), (2, []))
        self.assertIn("✅ #7 · Trier la liste, fusionnée", self.textes())

    def test_une_reponse_perdue_ne_fait_pas_deux_messages(self):
        self.faux.panne = "reponse perdue"
        self.tour(self.vue(isDraft=True))
        self.assertEqual(len(self.faux.messages), 1)
        self.faux.panne = None
        self.tour(self.vue())  # il se retrouve, et prend le texte du moment
        self.assertEqual(self.textes(), ["**#7 · Trier la liste**\nCI réussie"])
        self.faux.panne = "reponse perdue"
        self.tour(self.vue(), pretes=[7])
        self.faux.panne = None
        self.tour(self.vue(), pretes=[7])
        self.assertEqual((len(self.faux.messages), len(self.sonnent())), (2, 1))

    def test_coupe_net_entre_l_envoi_et_la_note(self):
        """L'essai se note avant de partir : le processus tué juste après l'envoi laisse de quoi retrouver le message."""
        with mock.patch.object(api, "call", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.tour(self.vue())
        note = commun.lire_json(f"{reglages.STATE_DISCORD}/fils.json")["prs"]["7"]
        self.assertIn("essai", note)
        self.faux.POST("1001", None, api.message("**#7 · Trier la liste**\nBrouillon"), None)  # il était bien parti
        self.tour(self.vue())
        self.assertEqual(self.textes(), ["**#7 · Trier la liste**\nCI réussie"])

    def test_coupe_net_juste_apres_la_sonnerie(self):
        self.tour(self.vue(), pretes=[7])
        note = commun.lire_json(f"{reglages.STATE_DISCORD}/fils.json")
        del note["prs"]["7"]["sonnerie"]["dite"]
        commun.ecrire_json(f"{reglages.STATE_DISCORD}/fils.json", note)
        self.tour(self.vue(), pretes=[7])
        self.assertEqual(len(self.sonnent()), 1)

    def test_refusee_elle_se_retente_et_les_autres_partent(self):
        self.faux.panne = 400  # un message qu'il n'accepte pas
        self.tour(self.vue(), self.vue(8))
        self.assertEqual(self.verbes(), ["POST", "POST"])
        self.faux.panne = 403  # le bot n'est plus admis : inutile d'insister
        self.tour(self.vue(), self.vue(8))
        self.assertEqual(self.verbes(), ["POST"])
        self.faux.panne = None
        self.tour(self.vue(), self.vue(8))
        self.assertEqual(self.verbes(), ["POST", "POST"])  # refusé : rien à rechercher

    def test_sans_salon_ni_jeton_l_etat_ne_bouge_pas(self):
        self.tour(self.vue())
        avant = commun.lire_json(f"{reglages.STATE_DISCORD}/fils.json")
        self.regler_discord(salons={"alertes": "1002"})
        self.verbes()
        self.tour(self.vue(state="MERGED"))
        self.assertEqual((self.verbes(), commun.lire_json(f"{reglages.STATE_DISCORD}/fils.json"), annoncer.suivies()), ([], avant, []))

    def test_le_niveau_de_la_decision_ne_touche_pas_a_la_ligne(self):
        self.niveaux(decision="point")
        self.tour(self.vue(), pretes=[7])
        self.assertEqual((self.sonnent(), len(self.faux.messages)), ([], 1))
        self.assertIn("**À toi**", self.textes()[0])


class Tour(AvecFaux):
    """Le tour du suivi : ce qui attend le propriétaire se relève, et Discord suit."""

    def test_un_tour_releve_note_et_annonce(self):
        vue = pr(title="feat: trier", headRefName="tache/tri", url="https://example.org/pull/7", mergeable="MERGEABLE")
        commun.ecrire_json(f"{reglages.STATE_DISCORD}/fils.json", {"prs": {}})  # pas le premier tour
        commun.ecrire_json(f"{reglages.STATE_DISCORD}/questions.json", {"dites": {}})
        notes = {"7": {}}
        demande = {"id": "a" * 16, "tache": "tri", "outil": attentes.QUESTION, "entree": {"questions": [{"question": "Rouge ?", "options": [{"label": "Oui"}]}]}, "t": 500, "tenue": True}
        with mock.patch.object(decider, "taches", lambda: [("tri", "tache/tri", False, None)]), mock.patch.object(decider, "_non_pousses", lambda *_: 0), \
                mock.patch.object(github, "fetch_pr_head", lambda p: TETE), mock.patch.object(github, "pr_files", lambda _: ["a.py"]), \
                mock.patch.object(rendu, "a_faire", lambda _: ["accord explicite"]), mock.patch.object(attentes, "de", lambda nom: [demande]):  # fmt: skip
            suivi.ce_qui_attend([vue], notes)
        self.assertEqual(notes["7"]["a_faire"], ["accord explicite"])  # le point du matin le lira là
        self.assertEqual([(e["genre"], e["pr"], e["tache"]) for e in decider.lire()["elements"]], [("question", None, "tri"), ("pr", 7, "tri")])
        self.assertEqual(len(self.faux.messages), 4)  # la ligne, sa sonnerie, la question, son rappel
        self.assertEqual(len(self.sonnent()), 3)

    def test_une_panne_n_arrete_pas_le_tour(self):
        with mock.patch.object(decider, "taches", side_effect=RuntimeError("git absent")):
            self.assertIsNone(suivi.ce_qui_attend([], {}))
        self.assertIn("git absent", self.erreurs.getvalue())

    def test_une_ligne_sortie_des_quarante_plus_recentes_se_suit_encore(self):
        commun.ecrire_json(f"{reglages.STATE_DISCORD}/fils.json", {"prs": {"3": {"id": "1"}, "7": {"id": "2"}, "2": {"id": "3", "clos": True}, "1": {"sans": True}}})
        with mock.patch.object(suivi.depot, "gh_json", return_value=[{"number": 7}]), mock.patch.object(suivi.depot, "gh", side_effect=lambda *a: {"number": int(a[2])}) as gh:
            self.assertEqual([p["number"] for p in suivi.lister()], [7, 3])
        self.assertEqual(gh.call_count, 1)

    def test_une_version_neuve_en_production_se_releve_sans_la_page(self):
        with mock.patch.object(commun, "sh") as sh:
            suivi.relever_production()
            decider.retenir(production=["abc1234"])
            suivi.relever_production()
            self.assertEqual(sh.call_count, 0)  # rien n'a jamais été en service ici ; puis relevée à l'instant
            commun.ecrire_json(reglages.A_DECIDER, {**decider.lire(), "production_vue": 5})
            decider.retenir([], [])  # un tour du suivi n'en sait rien : l'heure reste
            suivi.relever_production()
        self.assertEqual(sh.call_args.args[1:], (suivi.ATBOARD, "livraison"))


class PremierTour(AvecFaux):
    def test_les_pr_deja_ouvertes_ne_font_pas_d_avalanche(self):
        vues = [pr(number=n, title="t", headRefName=f"tache/{n}", url="https://example.org/pull/1") for n in range(1, 31)]
        fiches = [{**decider.fiche(p, None), "a_faire": []} for p in vues]
        annoncer.accorder(vues, fiches, [])
        self.assertEqual(self.faux.appels, [])
        annoncer.accorder(vues, fiches, [])
        annoncer.accorder([{**vues[0], "state": "MERGED"}, *vues[1:]], fiches[1:], [])
        self.assertEqual(self.faux.appels, [])
        neuve = pr(number=31, title="t", headRefName="b", url="https://example.org/pull/31")
        annoncer.accorder([neuve, {**vues[1], "headRefOid": SUITE}], [{**fiches[1], "sha": SUITE}], [])  # une PR neuve ; une version neuve d'une ancienne
        self.assertEqual((len(self.faux.messages), self.sonnent()), (2, ["À toi : #2 « T » est prête à décider ; réserves : pas relue, pas essayée"]))
        self.assertNotEqual(SUITE, TETE)


if __name__ == "__main__":
    unittest.main()
