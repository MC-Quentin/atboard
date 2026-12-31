"""Trois niveaux de message (discord/niveaux.py), et la tête du point du matin et du bilan du soir (discord/point.py).

Aucun message réel : Discord est en mémoire (tests/faux_discord.py)."""

import contextlib
import json
import sys
import threading
import time
import unittest
from unittest import mock

from atboard.discord import annonces, api, brief, niveaux, point, publier
from atboard.pr import bilan, decider
from atboard.socle import modules, reglages
from tests.faux_discord import PROPRIETAIRE, AvecFaux

RIEN = {"questions": [], "prs": []}


class Niveaux(AvecFaux):
    def file(self):
        with contextlib.suppress(FileNotFoundError), open(f"{reglages.STATE_DISCORD}/{point.FILE}", encoding="utf-8") as f:
            return [json.loads(ligne) for ligne in f]
        return []

    def test_les_defauts_de_toutes_les_installations(self):
        self.assertEqual(reglages.DISCORD["niveaux"], {"decision": "maintenant", "question": "maintenant", "fusion": "point", "relecture": "point", "livraison": "point",
                                                      "echec": "maintenant", "tache": "jamais", "pr": "jamais", "ci": "jamais"})  # fmt: skip

    def test_maintenant_sonne_point_attend_jamais_se_tait(self):
        self.niveaux(ci="maintenant")
        for genre in ("ci", "fusion", "tache"):
            niveaux.signaler(genre, f"un message de {genre}")
        self.assertEqual((self.sonnent(), len(self.faux.messages)), (["un message de ci"], 1))
        self.assertEqual([(x["genre"], x["texte"]) for x in self.file()], [("fusion", "un message de fusion")])

    def test_a_l_essai_il_s_affiche(self):
        with mock.patch.object(annonces, "ESSAI", True):
            niveaux.signaler("fusion", "un message")
        self.assertEqual((self.sortie.getvalue(), self.file(), self.faux.appels), ("[point] un message\n", [], []))

    def test_depuis_une_commande_un_autre_processus_publie(self):
        self.niveaux(tache="maintenant")
        with mock.patch.object(annonces.subprocess, "run") as lance:
            niveaux.signaler("tache", "lancée", detache=True)
        self.assertEqual(lance.call_args.args[0][1:], ["-m", "atboard.discord.publier", "--sonne", "taches", "lancée"])
        publier.main(["--sonne", "taches", "lancée"])
        self.assertEqual(self.sonnent(), ["lancée"])

    def test_un_message_long_ne_sonne_qu_une_fois(self):
        api.publier("taches", "\n".join("x" * 90 for _ in range(50)), sonne=True)
        self.assertEqual([bool(m["allowed_mentions"].get("users")) for m in self.faux.messages.values()], [True, False, False])
        self.assertEqual(sum(PROPRIETAIRE in texte for texte in self.textes()), 1)

    def test_un_bouton_n_est_qu_une_adresse_du_web(self):
        corps = api.message("m", boutons=[("ici", "https://localhost/x"), ("faux", "javascript:alert(1)"), ("rien", None), ("long", "https://example.org/" + "x" * 600), ("bon", "https://example.org/")])
        self.assertEqual([b["label"] for b in corps["components"][0]["components"]], ["bon"])

    def test_sans_salon_rien_ne_s_accumule(self):
        self.regler_discord(salons={"alertes": "1002"})
        niveaux.signaler("fusion", "un message")
        self.assertEqual(self.file(), [])

    def test_la_file_ne_grandit_pas_sans_fin(self):
        with mock.patch.object(point, "OCTETS", 2000):
            for i in range(500):
                point.ajouter("fusion", f"PR {i} fusionnée")
        self.assertEqual((len(self.file()) <= 202, self.file()[-1]["texte"]), (True, "PR 499 fusionnée"))


class Tete(AvecFaux):
    """Ce qui s'écrit en tête du brief et du bilan, sans passer par un modèle."""

    def brancher(self, *fonctions):
        for nom, valeur in (("_branches", {p: [] for p in modules.POINTS}), ("charger", lambda: None)):
            patch = mock.patch.object(modules, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)
        for fonction in fonctions:
            modules._branches["brief"].append(fonction)

    def setUp(self):
        super().setUp()
        self.brancher()

    def test_ce_qui_l_attend_d_abord_et_depuis_quand(self):
        t = time.time()
        attend = {"questions": [{"tache": "tri", "titre": "Trier la liste", "genre": "question", "depuis": t - 3 * 86400, "lien": "https://example.org/#ouvrir=tri", "texte": "Quelle\ncouleur ?"},
                                {"tache": "x", "titre": "Exporter", "genre": "autorisation", "depuis": t - 1500, "lien": "https://example.org/#ouvrir=x", "texte": "Lancer une commande"}],
                  "prs": [{"numero": 7, "titre": "Chercher", "depuis": t - 7300, "lien": "https://example.org/pull/7", "a_faire": ["aperçu conseillé"]}]}  # fmt: skip
        self.brancher(lambda moment, depuis: [{"texte": "- **Stock** à relire", "attend": True, "lien": "https://example.org/stock"}, {"texte": "12 visites hier"}])
        niveaux.signaler("fusion", "✅ PR #5 fusionnée")
        niveaux.signaler("relecture", "🔎 PR #7 : rien à signaler")
        niveaux.signaler("fusion", "✅ PR #6 fusionnée")
        texte, _ = point.tete("matin", attend)
        self.assertEqual(texte.split("\n"), [
            "**Ce qui t'attend**",
            "- **Trier la liste** demande, depuis 3 jours : Quelle couleur ? ([ouvrir](<https://example.org/#ouvrir=tri>))",
            "- **Exporter** attend ton autorisation, depuis 25 min : Lancer une commande ([ouvrir](<https://example.org/#ouvrir=x>))",
            "- #7 **Chercher** prête à décider, depuis 2 h, aperçu conseillé ([ouvrir](<https://example.org/pull/7>))",
            "- **Stock** à relire ([ouvrir](<https://example.org/stock>))",
            "**À savoir**", "- 12 visites hier",
            "**Depuis le dernier point**", "PR fusionnées ou fermées :", "- ✅ PR #5 fusionnée", "- ✅ PR #6 fusionnée", "Relectures rendues :", "- 🔎 PR #7 : rien à signaler",
        ])  # fmt: skip
        self.niveaux(question="jamais", decision="jamais")
        self.assertEqual(point.ce_qui_attend(attend, t), [])

    def test_un_module_qui_echoue_traine_ou_rend_n_importe_quoi(self):
        lent, fin = threading.Event(), {"texte": "la bonne ligne", "attend": True}
        self.addCleanup(lent.set)
        rassembler = modules.rassembler
        self.brancher(lambda *_: 1 / 0, lambda *_: lent.wait(30), lambda *_: None, lambda *_: "du texte", lambda *_: [None, {"texte": 3}, {"texte": "  "}, {"lien": "x"}],
                      lambda *_: [{"texte": "a\n# b " + "x " * 500, "lien": "javascript:alert(1)"}], lambda *_: [{"texte": f"ligne {i}"} for i in range(500)], lambda *_: [fin])
        with mock.patch.object(modules, "rassembler", lambda *a: rassembler(*a, delai=0.1)):
            texte, _ = point.tete("soir", RIEN)
        lignes = texte.split("\n")
        self.assertEqual(lignes[:4], ["**Ce qui t'attend**", "- la bonne ligne", "**À savoir**", lignes[3]])
        self.assertTrue(lignes[3].startswith("- a # b x x") and len(lignes[3]) <= point.MOTS + 2, lignes[3])
        self.assertEqual(lignes[4:], [f"- ligne {i}" for i in range(point.PAR_MODULE)])
        self.assertIn("ZeroDivisionError", self.erreurs.getvalue())
        self.assertIn("laissée(s) de côté", self.erreurs.getvalue())

    def test_le_moment_et_l_heure_du_point_precedent(self):
        vus = []
        self.brancher(lambda moment, depuis: vus.append((moment, round(time.time() - depuis))))
        _, compte_rendu = point.tete("matin", RIEN)
        point.tete("matin", RIEN)  # il n'est pas parti : rien n'a bougé
        compte_rendu()
        point.tete("soir", RIEN)
        self.assertEqual([m for m, _ in vus], ["matin", "matin", "soir"])
        self.assertEqual([abs(age - attendu) <= 2 for (_, age), attendu in zip(vus, (86400, 86400, 0))], [True] * 3)

    def test_une_ligne_ne_part_de_la_file_que_publiee(self):
        niveaux.signaler("fusion", "✅ PR #5 fusionnée")
        with open(f"{reglages.STATE_DISCORD}/{point.FILE}", "a", encoding="utf-8") as f:
            f.write("une ligne coupée net\n[1]\n")
        _, compte_rendu = point.tete("matin", RIEN)
        niveaux.signaler("fusion", "✅ PR #6 fusionnée")  # pendant qu'il se rédige
        self.assertIn("PR #5", point.tete("matin", RIEN)[0])
        compte_rendu()
        self.assertEqual(point.tete("soir", RIEN)[0], "**Depuis le dernier point**\nPR fusionnées ou fermées :\n- ✅ PR #6 fusionnée")

    def test_trop_d_evenements_se_comptent(self):
        for i in range(point.PAR_SORTE + 3):
            niveaux.signaler("fusion", f"PR {i} fusionnée")
        self.assertTrue(point.tete("soir", RIEN)[0].endswith("- et 3 de plus"))

    def test_rien_a_dire_ou_releve_impossible(self):
        self.assertEqual(point.tete("matin", RIEN)[0], "")
        self.assertIn("n'a pas pu être relevé", point.tete("matin", None)[0])

    def matin(self, attend, taches=()):
        faits = []
        with mock.patch.object(brief, "rediger", lambda f: faits.append(f) or "Le reste."), mock.patch.object(brief, "attend", lambda: attend), mock.patch.object(brief, "taches", lambda: list(taches)), \
                mock.patch.multiple(brief, git=dict, idees=list, relecture=lambda: None, machine=dict, quotas=dict, consommation=lambda: None), mock.patch.object(sys, "argv", ["brief"]):  # fmt: skip
            brief.main()
        return faits[0]

    def test_le_brief_l_ecrit_tel_quel_et_le_modele_ne_le_lit_pas(self):
        self.brancher(lambda *_: [{"texte": "LIGNE DU MODULE"}])
        attend = {**RIEN, "prs": [{"numero": 7, "titre": "Chercher", "depuis": time.time(), "lien": "https://example.org/", "a_faire": []}]}
        niveaux.signaler("fusion", "✅ PR #5 fusionnée")
        faits = self.matin(attend, [{"nom": "a", "pr": 7}, {"nom": "b", "pr": 8}, {"nom": "c"}])
        self.assertEqual([t["nom"] for t in faits["taches_des_agents"]], ["b", "c"])  # la 7 est déjà en tête
        self.assertNotIn("LIGNE DU MODULE", json.dumps(faits, ensure_ascii=False))
        (texte,) = self.textes()
        self.assertRegex(texte, r"(?s)^## Brief du [^\n]+\n\*\*Ce qui t'attend\*\*\n- #7 .*\n- LIGNE DU MODULE\n.*PR #5 fusionnée\nLe reste\.$")
        self.assertEqual(point.tete("soir", RIEN)[0].count("PR #5"), 0)

    def test_discord_muet_le_point_suivant_dit_tout(self):
        niveaux.signaler("fusion", "✅ PR #5 fusionnée")
        self.faux.panne = "muet"
        with self.assertRaises(SystemExit):
            self.matin(RIEN)
        with mock.patch.object(bilan, "composer", lambda prs: point.tete("soir", RIEN)):
            bilan.publier([])
        self.assertIn("Discord (bilan)", self.erreurs.getvalue())
        self.faux.panne = None
        self.matin(RIEN)
        self.assertIn("PR #5", self.textes()[0])

    def test_le_releve_du_matin_vient_d_un_autre_processus(self):
        rendu = mock.Mock(stdout=json.dumps(RIEN))
        with mock.patch.object(brief.subprocess, "run", return_value=rendu) as lance:
            self.assertEqual(brief.attend(), RIEN)
        self.assertEqual(lance.call_args.args[0][1:], ["-m", "atboard.pr.decider"])
        for panne in ({"side_effect": OSError("absent")}, {"return_value": mock.Mock(stdout="")}):
            with mock.patch.object(brief.subprocess, "run", **panne):
                self.assertIsNone(brief.attend())

    def test_une_livraison_se_dit_au_prochain_point(self):
        for versions in ((), ["abc1234"], ["abc1234"], [], ["def5678"]):  # inconnue, la première vue, la même, inconnue, une neuve
            decider.retenir(production=versions)
        self.assertEqual(point.tete("soir", RIEN)[0], "**Depuis le dernier point**\nLivraisons :\n- 🚀 En production : def5678")


class Erreurs(unittest.TestCase):
    def test_un_refus_n_est_pas_un_silence(self):
        self.assertEqual([(api.Erreur("x", h).refusee, api.Erreur("x", h).bouche) for h in (None, 500, 400, 404, 403, 429)],
                         [(False, True), (False, True), (True, False), (True, False), (True, True), (True, True)])  # fmt: skip


if __name__ == "__main__":
    unittest.main()
