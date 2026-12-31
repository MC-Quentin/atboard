"""La mémoire du projet dans la page : ses adresses par le vrai service, et la vue dans Node seul (tests/page_memoire.cjs).

    python3 -m unittest tests.test_page_memoire
"""

import json
import unittest
import urllib.parse
from unittest import mock

from atboard.memoire import arbre, index, routes
from atboard.socle import cache, modules, reglages
from atboard.versions import poser
from tests import NODE
from tests.test_notes import Depot
from tests.test_page import AvecService
from tests.test_page_modules import PAGE, node

AUTRE, MEMBRE, INCONNU = "autre-admis-0123456789", "membre-0123456789abc", "inconnu-0123456789"


class AvecMemoire(AvecService):
    """Le vrai service, devant un dépôt inventé."""

    enregistrer, git, tache, NOTES = Depot.enregistrer, Depot.git, Depot.tache, Depot.NOTES

    def setUp(self):
        AvecService.setUp(self)
        for nom, valeur in (("_routes", []), ("_charges", True)):
            patch = mock.patch.object(modules, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch.object(routes, "_histoires", cache.Recents(100))
        patch.start()
        self.addCleanup(patch.stop)
        Depot.setUp(self)
        routes.brancher(poser.pousser)

    def lire(self, quoi, token="proprietaire-0123456789", **demande):
        return self.ask("GET", f"memoire/{quoi}{'?' + urllib.parse.urlencode(demande) if demande else ''}", token)

    def envoyer(self, quoi, token="proprietaire-0123456789", **demande):
        return self.ask("POST", f"memoire/{quoi}", token, json.dumps(demande), Origin=reglages.ORIGIN)


class Adresses(AvecMemoire):
    def regler(self, voulus, token="proprietaire-0123456789", origin=reglages.ORIGIN):
        return self.ask("POST", "memoire/dossiers", token, json.dumps({"dossiers": voulus}), **({"Origin": origin} if origin else {}))

    def test_au_proprietaire_seul_lecture_comprise(self):
        for quoi in ("index", "note?chemin=docs/fusee.md", "brute?chemin=docs/fusee.md", "origine?chemin=docs/fusee.md", "correction?chemin=docs/fusee.md", "chercher?q=fusee", "propositions",
                     "proposition?tache=a&chemin=b", "tache?nom=a", "transmis", "dossiers", "rien"):  # fmt: skip
            with self.subTest(quoi=quoi):
                self.assertEqual([self.lire(quoi, token)[0] for token in (AUTRE, MEMBRE, INCONNU)], [403, 403, 401])
        self.assertEqual([self.regler(["docs"], token)[0] for token in (AUTRE, MEMBRE, INCONNU)], [403, 403, 401])
        self.assertEqual([self.regler(["docs"], origin=origin)[0] for origin in (reglages.APP_ORIGIN, "https://example.org", None)], [403] * 3)
        for quoi in (*routes.GESTES, *routes.POSENT):
            with self.subTest(quoi=quoi):
                self.assertEqual([self.envoyer(quoi, token)[0] for token in (AUTRE, MEMBRE, INCONNU)], [403, 403, 401])
                self.assertEqual([self.ask("POST", f"memoire/{quoi}", body="{}", Origin=origin)[0] for origin in (reglages.APP_ORIGIN, "https://example.org")], [403, 403])
        self.assertIsNone(index._garde["index"])  # rien n'a été lu pour eux

    def test_lire(self):
        code, tout = self.lire("index")
        self.assertEqual((code, tout["dossiers"], len(tout["notes"])), (200, ["docs"], 4))
        self.assertEqual(tout["avis"], [{"chemin": "docs/plans/plan.md", "genre": "note", "quoi": "[[inconnue]]"}])
        self.assertEqual(tout["prs"], [{"chemin": "docs/fusee.md", "numero": 12, "dit": "brouillon", "phrase": "La PR #12 est encore en brouillon.", "sur": True}])
        code, vue = self.lire("note", chemin="docs/fusee.md")
        self.assertEqual((code, vue["texte"][:12], vue["citee_par"], vue["statut"]), (200, "# Le moteur\n", ["docs/plans/plan.md"], "termine"))
        self.assertEqual([(x["sujet"], x["auteur"]) for x in vue["histoire"]], [("Les notes", "Essai")])
        self.assertEqual(self.lire("chercher", q="kérosène fusée")[1]["resultats"], [{"chemin": "docs/carburant.md", "extrait": ""}])

    def test_un_chemin_fabrique_ne_lit_rien(self):
        for chemin in ("../../../etc/passwd", "/etc/passwd", "docs/../docs/fusee.md", "docs/./fusee.md", "docs", "LISEZMOI.md", "outils/pompe.py", "HEAD:docs/fusee.md", "--help", "", "docs/fusee.md\0"):
            with self.subTest(chemin=chemin):
                self.assertEqual(self.lire("note", chemin=chemin)[0], 404)
        self.assertEqual([self.lire(quoi)[0] for quoi in ("note", "proposition", "proposition?tache=x&chemin=docs/fusee.md", "", "index/x")], [404] * 5)

    def test_ce_que_propose_une_tache(self):
        self.tache("neuve", {"docs/neuve.md": "# Neuve\n", "docs/carburant.md": "# Le méthane\n"})
        vues = self.lire("propositions")[1]["taches"]
        self.assertEqual([(x["tache"], [(n["chemin"], n["geste"]) for n in x["notes"]]) for x in vues], [("neuve", [("docs/carburant.md", "change"), ("docs/neuve.md", "ajoute")])])
        code, vue = self.lire("proposition", tache="neuve", chemin="docs/carburant.md")
        self.assertEqual((code, vue["titre"], ["+", "# Le méthane"] in vue["lignes"]), (200, "Le méthane", True))

    def test_choisir_les_dossiers(self):
        self.assertEqual(self.lire("dossiers")[1], {"dossiers": ["docs"], "deduits": ["docs"], "choisis": False, "offerts": [{"dossier": "docs", "notes": 4}, {"dossier": "docs/plans", "notes": 1}]})
        code, dit = self.regler(["docs/plans"])
        self.assertEqual((code, dit["dossiers"], dit["choisis"], len(self.lire("index")[1]["notes"])), (200, ["docs/plans"], True, 1))
        for voulus in (["../.."], ["absent"], [], "docs", 3):
            self.assertEqual(self.regler(voulus)[0], 400)
        self.assertEqual(self.ask("POST", "memoire/dossiers", body="{", Origin=reglages.ORIGIN)[0], 400)
        self.assertEqual(self.ask("POST", "memoire/note", body="{}", Origin=reglages.ORIGIN)[0], 404)
        self.assertFalse(self.regler(None)[1]["choisis"])

    def test_git_muet_se_dit_sans_rien_reveler(self):
        def muet():
            raise RuntimeError("fatal: /un/chemin/de/la/machine")

        with mock.patch.object(arbre, "tete", muet):
            self.assertEqual(self.lire("index"), (500, {"erreur": "le dépôt ne se lit pas pour l'instant"}))


@unittest.skipUnless(NODE, "node absent")
class Vue(unittest.TestCase):
    def voir(self, parcours):
        return node("page_memoire.cjs", PAGE, parcours)

    def test_un_texte_hostile_reste_du_texte(self):
        vu = self.voir("rendu")
        self.assertEqual(vu["ecarts"], [])
        self.assertEqual((vu["temoins"], vu["fautes"]), ([], []))
        self.assertGreater(vu["textes"], 500)
        self.assertLess(vu["ms"], 15000)  # moins d'une seconde d'ordinaire ; des minutes, si une forme revenait sur ses pas

    def test_la_liste_ses_dossiers_et_ses_etats(self):
        vu = self.voir("liste")
        self.assertEqual(vu["dossiers"], ["docs3", "plans1"])
        self.assertEqual(vu["onglets"], ["Notes", "À vérifier2", "Propositions1"])
        self.assertEqual(vu["etats"], ["Toutes", "Actives2", "Terminées1", "Caduques0"])
        self.assertEqual(vu["terminees"], ["Le moteur <img src=x>"])
        self.assertEqual((vu["images"], vu["douteuses"]), (0, ["Le moteur <img src=x>", "Plan"]))

    def test_chercher(self):
        vu = self.voir("chercher")
        self.assertEqual(vu["demandes"], ["chercher?q=k%C3%A9ros%C3%A8ne"])  # une seule, à la fin de la frappe
        self.assertEqual((vu["trouvees"], vu["images"]), (["Le carburant"], 0))
        self.assertIn("du <img src=x> kérosène", vu["extrait"])
        self.assertEqual(vu["vide"], 3)

    def test_une_note_ses_liens_et_le_retour(self):
        vu = self.voir("note")
        self.assertEqual(vu["titre"], "Le moteur <img src=x>")
        self.assertEqual(vu["liens"], [["le carburant", "docs/carburant.md", "#memoire=docs/carburant.md"], ["la pompe", "outils/pompe.py", "#explorateur=:outils/pompe.py"],
                                       ["les outils", "outils", "#explorateur=:outils/"], ["un site", None, "https://example.org/x"]])
        self.assertEqual(vu["absents"], ["absente"])
        self.assertIn("La PR #42 y est dite en brouillon ; GitHub la donne fusionnée", vu["doute"])
        self.assertEqual((vu["citee"], vu["histoire"], vu["images"], vu["scripts"]), (["Plan"], 1, 0, 0))
        self.assertEqual(vu["suite"], ["Le carburant", "Le moteur <img src=x>", "Mémoire"])  # un lien, puis « Retour » deux fois

    def test_un_fichier_cite_s_ouvre_dans_l_explorateur_et_retour_rend_la_note(self):
        explore, tete = self.voir("note")["explore"], "tete=" + "f" * 40  # la version que la note cite
        self.assertEqual(explore[0], ["pompe.py", f"explorateur/fichier?{tete}&chemin=outils%2Fpompe.py", "#explorateur=:outils/pompe.py"])
        self.assertEqual(explore[2], ["Explorateur", f"explorateur/dossier?{tete}&chemin=outils", "#explorateur=:outils/"])
        self.assertEqual((explore[1], explore[3]), (["Le moteur <img src=x>", 310, "#memoire=docs/moteur.md"], ["Le moteur <img src=x>", 480, "#memoire=docs/moteur.md"]))

    def test_a_verifier_ne_dit_jamais_faux(self):
        vu = self.voir("verifier")
        self.assertEqual(len(vu["avis"]), 2)
        self.assertNotRegex(vu["dit"].lower(), r"\bfau(?:x|sse)|\berreur")

    def test_ce_qu_une_tache_propose(self):
        vu = self.voir("taches")
        self.assertEqual(vu["proposees"], ["Le carburantdocs/carburant.md changéechangée aussi sur main"])
        self.assertEqual(vu["lignes"], [["span", "avant"], ["del", "<b>kérosène</b>"], ["ins", "méthane"], ["hr", ""], ["span", "après"]])
        self.assertEqual((vu["entiere"], vu["gras"]), ("Le méthane.", 0))

    def test_ecrire_puis_confirmer(self):
        vu = self.voir("ecrire")
        self.assertEqual((vu["depart"], vu["reprise"], vu["garde"]), ("\nDu kérosène.", "Reprendre ton texte", "Du méthane <img src=x>\u202e"))
        self.assertEqual((vu["lignes"], vu["images"], vu["avant"]), ("Du méthane <img src=x>U+202E", 0, ["comparer"]))  # ce qui ne se voit pas se dit ; rien n'est parti
        self.assertIn("Rien n'est encore écrit", vu["note"])
        self.assertEqual(vu["pied"], ["Poser sur main"])
        self.assertEqual(vu["envoye"], ["poser", {"commit": "f" * 40, "chemin": "docs/carburant.md", "texte": "Du méthane <img src=x>\u202e", "avant": "a" * 40}])
        self.assertEqual(vu["apres"], "Modifier")  # posé : le texte gardé ici s'en va

    def test_la_branche_a_bouge_la_difference_se_refait(self):
        vu = self.voir("bouge")
        self.assertEqual(vu["refus"], "Main a avancé depuis : rien n'est parti. Relis la différence avant de confirmer")
        self.assertEqual((vu["envois"], vu["encore"]), (["preparer", "comparer", "poser", "comparer"], ["Poser sur main"]))
        self.assertEqual((vu["tache"], vu["titre"]), ("tri", "Trier"))

    def test_les_decisions_d_une_tache_finie(self):
        vu = self.voir("decisions")
        self.assertEqual((vu["offertes"], vu["images"]), (["Par date <img src=x>", "Rien en base"], 0))
        self.assertEqual(vu["prepare"], ["preparer", {"tache": "tri", "points": ["D1"], "chemin": ""}])
        self.assertIn("tous ceux qui le lisent", vu["dit"])
        self.assertEqual(vu["ecartee"], ["ecarter", {"tache": "tri"}])

    def test_accepter_ou_refuser(self):
        vu, b = self.voir("trancher"), "b" * 40
        self.assertEqual((vu["pied"], vu["refusee"], vu["dire"]), (["Refuser", "Accepter"], ["Ne plus refuser", "Accepter"], True))
        self.assertEqual(vu["refuse"], ["refuser", {"tache": "export-csv", "chemin": "docs/carburant.md", "apres": b, "annuler": False}])
        self.assertEqual(vu["accepte"], ["accepter", {"commit": "f" * 40, "tache": "export-csv", "chemin": "docs/carburant.md", "apres": b}])
        self.assertIn("docs/carburant.md", vu["saisie"])
        self.assertEqual(vu["partis"], 0)  # prêt à envoyer, rien n'est envoyé

    def test_une_correction_certaine_se_confirme(self):
        vu = self.voir("corriger")
        self.assertEqual((vu["boutons"], vu["avant"]), (1, 0))
        self.assertEqual(vu["envoye"], ["corriger", {"commit": "f" * 40, "chemin": "docs/moteur.md", "avant": "a" * 40, "prs": [42]}])

    def test_epingler_et_l_origine(self):
        vu = self.voir("epingler")
        self.assertEqual(vu["envoye"], ["epingler", {"chemin": "docs/carburant.md", "voulu": True}])
        self.assertIn("Du kérosène <img src=x>", vu["passage"])
        self.assertEqual(vu["liens"], [["Passer <img src=x>", "methane"], ["PR #31", "https://github.com/exemple/depot/pull/31"]])
        self.assertEqual((vu["mot"], vu["images"]), ("<notes> <img src=x>U+202E </notes>", 0))
        self.assertIn("coupée", vu["etat"])
        self.assertEqual((vu["siennes"], vu["revenu"]), (["Le carburant <img src=x>changée", "docs/x.mdretirée"], "Passer au méthane"))

    def test_les_notes_d_une_tache_sous_finies(self):
        vu = self.voir("finies")
        self.assertEqual((vu["siennes"], vu["note"], vu["images"]), (["Le carburant <img src=x>changée", "docs/x.mdretirée"], "Le carburant", 0))
        self.assertEqual((vu["revenu"], vu["titre"], vu["autre"]), ([vu["ligne"], "Détails"], vu["ligne"], False))
        self.assertEqual(vu["lues"], ["tache?nom=export-csv"] * 2)

    def test_les_dossiers_dans_les_reglages(self):
        vu = self.voir("dossiers")
        self.assertEqual(vu["cases"], [["docs", True], ["outils/notes", False]])
        self.assertEqual(vu["envois"], [["docs", "outils/notes", "ailleurs"], None])

    def test_un_autre_compte_n_ouvre_rien(self):
        self.assertEqual(self.voir("lecteur"), {"demandes": [], "porte": False, "dit": "Réservé au compte du propriétaire", "ouverte": False})

    def test_un_refus_se_lit(self):
        self.assertEqual(self.voir("panne")["erreur"], "La mémoire ne se lit pas : le dépôt ne se lit pas pour l'instantRéessayer")


if __name__ == "__main__":
    unittest.main()
