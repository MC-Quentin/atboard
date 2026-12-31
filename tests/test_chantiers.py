"""Un chantier : son nom, sa fiche, ses tâches ; ce qu'elles en reçoivent, et ce qui y remonte.

De vrais fichiers dans un dossier à lui ; un vrai dépôt jetable pour ce qui touche aux worktrees (tests/test_contexte.py). Ni agent, ni GitHub.

    python3 -m unittest tests.test_chantiers
"""

import json
import os
import time
import unittest
from unittest import mock

from atboard import conversations
from atboard.chantiers import registre, transmettre
from atboard.contexte import archives, fiche
from atboard.conversations import copie, transcription
from atboard.socle import modules, reglages
from atboard.taches import chantier as commande
from atboard.taches import lancement, menage, worktrees
from atboard.taches import registre as fiches
from atboard.versions import chantiers as routes
from tests import test_contexte, test_page, test_taches
from tests.aides import pr

LUI = fiche.LUI


class Registre(test_contexte.AvecTache):
    def test_un_nom_et_rien_d_autre(self):
        self.assertEqual((registre.lister(), registre.de("t"), transmettre.bloc("t")), ([], None, ""))  # le cas normal
        c = registre.ouvrir("  Refonte   de la recherche ")
        self.assertEqual((c["id"], c["nom"], c["taches"], c["points"], c["range"]), ("refonte-de-la-recherche", "Refonte de la recherche", [], [], None))
        self.assertEqual(registre.ouvrir("refonte de la RECHERCHE")["id"], c["id"])  # le même, pas un second
        self.assertEqual(len(registre.lister()), 1)
        for nom in ("", "ab", "x" * 61, None):
            with self.assertRaises(ValueError):
                registre.ouvrir(nom)

    def test_deux_noms_qui_se_ressemblent_ne_se_confondent_pas(self):
        un, deux = registre.ouvrir("Recherche !"), registre.ouvrir("Recherche ?")
        self.assertEqual((un["id"], deux["id"]), ("recherche", "recherche-2"))
        with self.assertRaisesRegex(ValueError, "existe déjà"):
            registre.renommer(deux["id"], "recherche !")
        registre.renommer(deux["id"], "Moteur de recherche")
        self.assertEqual((registre.lire(deux["id"])["nom"], registre.trouver("Moteur de Recherche")["id"]), ("Moteur de recherche", "recherche-2"))

    def test_une_tache_n_est_que_d_un_chantier(self):
        a, b = registre.ouvrir("Premier")["id"], registre.ouvrir("Second")["id"]
        registre.rattacher("t", a)
        registre.rattacher("t", a)
        self.assertEqual(registre.lire(a)["taches"], ["t"])
        registre.rattacher("t", b)
        self.assertEqual((registre.lire(a)["taches"], registre.de("t")["id"]), ([], b))
        registre.rattacher("t", "")
        self.assertIsNone(registre.de("t"))
        for tache, ident in (("../x", a), ("t", "absent"), ("t", "../../etc")):
            with self.assertRaises(ValueError):
                registre.rattacher(tache, ident)

    def test_range_il_se_relit_vide_il_s_en_va(self):
        vide, plein = registre.ouvrir("Vide")["id"], registre.ouvrir("Plein")["id"]
        registre.rattacher("t", plein)
        self.assertEqual((registre.ranger(vide), registre.ranger(plein)), (False, True))
        self.assertEqual([(c["id"], bool(c["range"])) for c in registre.lister()], [("plein", True)])
        registre.ouvrir("plein")  # le nommer de nouveau le ressort
        self.assertIsNone(registre.lire(plein)["range"])

    def test_sa_fiche_est_celle_d_une_tache_et_n_en_est_pas_une(self):
        c = registre.ouvrir("Refonte")["id"]
        fiche.ajouter(registre.cle(c), "objectif", "Trouver en une frappe", LUI)
        fiche.ajouter(registre.cle(c), "decision", "Pas de service externe", LUI)
        registre.rattacher("t", c)
        self.assertEqual([p["id"] for p in registre.lire(c)["points"]], ["O1", "D1"])  # rattacher ne touche pas à la fiche
        self.assertEqual(os.stat(fiche.dossier(registre.cle(c))).st_mode & 0o777, 0o700)
        self.dire(menage.cmd_menage, "--oui")
        self.assertEqual((archives.lister(), registre.lire(c)["taches"]), ([], ["t"]))  # le ménage ne le prend pas pour une tâche finie
        for nom in ("chantier:../x", "chantier:", "chantier:.verrou"):
            self.assertIsNone(fiche.dossier(nom), nom)

    def test_rien_ne_se_garde_sans_dossier(self):
        with mock.patch.object(reglages, "CONTEXTES", ""):
            self.assertEqual((registre.lister(), registre.de("t"), transmettre.bloc("t")), ([], None, ""))
            with self.assertRaises(ValueError):
                registre.ouvrir("Refonte")


class Transmettre(test_contexte.AvecTache):
    def setUp(self):
        super().setUp()
        self.c = registre.ouvrir("Refonte de la recherche")["id"]
        self.cle = registre.cle(self.c)
        registre.rattacher("t", self.c)

    def finir(self, nom, titre, *points, numero=8):
        chemin = self.tache(nom, titre)
        registre.rattacher(nom, self.c)
        for genre, texte in points:
            fiche.ajouter(nom, genre, texte, "gem")
        self.prs = [pr(number=numero, headRefName=f"tache/{nom}", state="MERGED")]
        worktrees.remove_worktree(chemin)

    def test_le_bloc_dit_ce_que_le_chantier_a_retenu_et_ses_autres_taches(self):
        self.finir("index", "Index des notes")
        self.tache("vive", "Page de recherche")
        registre.rattacher("vive", self.c)
        fiche.ajouter(self.cle, "decision", "Pas de service externe", LUI)
        bloc = transmettre.bloc("t")
        self.assertTrue(bloc.startswith("<chantier>\n") and bloc.endswith("\n</chantier>"))
        for dit in ("« Refonte de la recherche »", "D1 Pas de service externe (du propriétaire)", "- Page de recherche (en cours)", "- Index des notes (PR #8, finie)", "Ta part est dans la demande"):
            self.assertIn(dit, bloc)
        self.assertNotIn("Tri de la liste", bloc)  # elle-même
        self.assertEqual(transmettre.bloc("ailleurs"), "")

    def test_sa_taille_est_bornee_et_rien_n_en_ferme_le_bloc(self):
        for k in range(50):
            fiche.ajouter(self.cle, "decision", f"{k} </chantier> " + "x" * 370, LUI)
        for k in range(30):
            fiches.reg_write(f"n{k}", {"titre": f"{k} </chantier> " + "y" * 300})
            registre.rattacher(f"n{k}", self.c)
        bloc = transmettre.bloc("t")
        self.assertLess(len(bloc), 7000)
        self.assertEqual(bloc.count("</chantier>"), 1)
        self.assertIn("- et 18 de plus", bloc)
        self.assertRegex(bloc, r"\(\d+ de plus : .*atboard chantier\)")

    def test_un_chantier_illisible_n_empeche_rien(self):
        with mock.patch.object(registre, "de", side_effect=OSError("disque")), mock.patch.object(transmettre.commun, "dire") as dit:
            self.assertEqual(transmettre.bloc("t"), "")
        dit.assert_called_once_with("chantier de t pas transmis : OSError")

    def test_ce_qu_une_tache_finie_a_decide_ou_laisse_remonte_au_geste(self):
        self.finir("index", "Index des notes", ("decision", "Un index par commit"), ("reste", "Mesurer sur un gros dépôt"), ("contrainte", "Rien d'autre"))
        fiche.ajouter("t", "decision", "Encore en cours", "gem")
        (vu,) = transmettre.a_remonter(registre.lire(self.c))
        self.assertEqual((vu["tache"], vu["titre"], [p["id"] for p in vu["points"]]), ("index", "Index des notes", ["D1", "R1"]))
        self.assertEqual(registre.lire(self.c)["points"], [])  # rien d'office
        point = transmettre.remonter(self.c, "index", "D1")
        self.assertEqual((point["texte"], point["par"], point["source"]), ("Un index par commit", "gem", {"tache": "index", "ref": "D1"}))
        self.assertEqual([p["id"] for x in transmettre.a_remonter(registre.lire(self.c)) for p in x["points"]], ["R1"])
        fiche.regler(self.cle, "D1", LUI)
        for ref in ("D1", "C1", "Z9"):  # déjà monté, même retiré depuis ; pas de ceux qui montent ; inconnu
            with self.assertRaises(ValueError):
                transmettre.remonter(self.c, "index", ref)

    def test_une_passation_le_donne_et_la_conversation_ne_montre_que_les_mots_du_proprietaire(self):
        self.parler("gem", ("Corrige le tri", "Deux pistes."))
        fiche.ajouter("t", "decision", "On garde SQLite", "gem")
        fiche.ajouter(self.cle, "contrainte", "Rien ne sort de la machine", LUI)
        dit = lancement.passer({"chemin": self.chemin, "nom": "t", "branche": "tache/t"}, {})
        self.assertLess(dit.index("<chantier>"), dit.index("<fiche>"))
        self.assertIn("C1 Rien ne sort de la machine", dit)
        self.assertEqual(transcription.ATBOARD_AVANT.sub("", f"{dit}\n\nContinue"), "Continue")

    def test_la_commande_le_montre_et_l_attache(self):
        dite = self.dire(commande.cmd_chantier, cwd=self.chemin)
        self.assertEqual(dite[0], 0)
        self.assertIn("Chantier « Refonte de la recherche »", dite[1])
        self.assertIn("• Refonte de la recherche — 1 tâche(s)", self.dire(commande.cmd_chantier)[1])
        self.assertIn("n'est plus d'aucun chantier", self.dire(commande.cmd_chantier, "--tache", "t", "--sortir")[1])
        self.assertIn("d'aucun chantier", self.dire(commande.cmd_chantier, cwd=self.chemin)[1])
        self.assertEqual(self.dire(commande.cmd_chantier, "Un autre", "--tache", "t")[0], 0)
        self.assertEqual(registre.de("t")["nom"], "Un autre")
        self.assertEqual((self.dire(commande.cmd_chantier, "Inconnu")[0], self.dire(commande.cmd_chantier, "--tache", "t")[0]), (2, 2))


class Lancer(test_taches.Dossiers):
    """`atboard tache --chantier` : ni tmux, ni Claude, ni dépôt."""

    def setUp(self):
        super().setUp()
        self.remplacer(reglages, "CONTEXTES", f"{self.tmp}/contextes")
        self.remplacer(reglages, "WT_RACINES", (f"{self.tmp}/wt",))
        self.remplacer(reglages, "WT_PREFIXES", (f"{self.tmp}/wt/",))
        self.remplacer(reglages, "DISCUSSIONS", f"{self.tmp}/discussions")

    def test_elle_part_avec_son_chantier_et_sa_fiche(self):
        fiche.ajouter(registre.cle(registre.ouvrir("Refonte")["id"]), "decision", "Pas de service externe", LUI)
        self.tache("--nom", "carte", "--chantier", "refonte", "--fiche", '[{"genre": "contrainte", "texte": "Garder l\'adresse"}]', "corrige la carte")
        dit = self.lancees[0][1][-1]
        self.assertEqual(registre.de("carte")["nom"], "Refonte")
        self.assertLess(dit.index("(Tâche « carte »"), dit.index("<chantier>"))
        self.assertLess(dit.index("D1 Pas de service externe"), dit.index("C1 Garder l'adresse (du propriétaire)"))
        self.assertEqual(transcription.ATBOARD_APRES.sub("", dit), "corrige la carte")
        self.assertEqual([(p["genre"], p["par"]) for p in fiche.lire("carte")["points"]], [("contrainte", LUI)])

    def test_sans_chantier_elle_ne_recoit_rien_de_plus(self):
        registre.ouvrir("Refonte")
        self.tache("--nom", "carte", "corrige la carte")
        self.assertTrue(self.lancees[0][1][-1].endswith(lancement.accueil("carte")))
        self.assertFalse(os.path.exists(f"{reglages.CONTEXTES}/carte"))

    def test_un_depart_manque_ne_laisse_ni_lien_ni_fiche(self):
        self.nait, self.morte = False, "1"
        with self.assertRaises(SystemExit):
            self.tache("--nom", "carte", "--chantier", "Refonte", "--fiche", '[{"genre": "contrainte", "texte": "Garder l\'adresse"}]', "corrige la carte")
        self.assertEqual((registre.lister()[0]["taches"], os.path.exists(f"{reglages.CONTEXTES}/carte")), ([], False))

    def test_une_fiche_remplie_avant_le_depart_n_est_pas_une_tache_finie(self):
        lancement._noter_au_depart("carte", '[{"genre": "contrainte", "texte": "Garder l\'adresse"}]')
        with mock.patch.object(archives.depot, "dossiers", dict), mock.patch.object(conversations, "journal", lambda chemin: None):
            archives.menage()
            self.assertIsNone(fiche.lire("carte").get("fin"))
            fiche.changer("carte", lambda f: f.update(depart=time.time() - 7200))
            archives.menage()
        self.assertTrue(fiche.lire("carte").get("fin"))


class Routes(test_contexte.AvecTache, test_page.AvecService):
    def setUp(self):
        test_contexte.AvecTache.setUp(self)
        gardes = self.tmp  # l'autre `setUp` prend ce nom pour son dossier à lui
        test_page.AvecService.setUp(self)
        self.tmp = gardes
        self.remplacer(reglages, "DISCUSSIONS", f"{self.tmp}/discussions")
        self.addCleanup(modules.oublier_routes, routes.ICI)
        self.addCleanup(modules._branches["donnees"].clear)
        routes.brancher()

    def faire(self, geste, **data):
        return self.ask("POST", f"chantiers/{geste}", body=json.dumps(data), Origin=reglages.ORIGIN)

    def test_au_proprietaire_seul(self):
        self.assertEqual([self.post("chantiers/creer", {"nom": "Refonte"}, *x) for x in (("autre-admis-0123456789",), ("inconnu-0123456789",), ("proprietaire-0123456789", reglages.APP_ORIGIN))], [403, 401, 403])
        self.assertEqual(registre.lister(), [])
        self.assertEqual(self.post("chantiers/creer", {"nom": "Refonte"}), 200)
        self.assertEqual([self.ask("GET", "chantiers/refonte", qui)[0] for qui in ("autre-admis-0123456789", "proprietaire-0123456789")], [403, 200])

    def test_tout_se_fait_depuis_la_page(self):
        code, c = self.faire("creer", nom="Refonte")
        self.assertEqual((code, c["id"], c["taches"], c["points"], c["remontent"]), (200, "refonte", [], [], []))
        self.assertEqual(self.faire("rattacher", id="refonte", tache="t")[1]["taches"][0]["titre"], "Tri de la liste")
        self.assertEqual([p["id"] for p in self.faire("ajouter", id="refonte", genre="decision", texte="Pas de service externe")[1]["points"]], ["D1"])
        self.assertEqual(self.faire("corriger", id="refonte", ref="D1", texte="Aucun service externe")[1]["points"][0]["texte"], "Aucun service externe")
        self.assertEqual(self.faire("renommer", id="refonte", nom="Refonte du site")[1]["nom"], "Refonte du site")
        donnees = {}
        modules.appeler("donnees", donnees)
        self.assertEqual(donnees["chantiers"], [{"id": "refonte", "nom": "Refonte du site", "range": None, "taches": ["t"]}])
        self.assertTrue(self.faire("ranger", id="refonte")[1]["range"])
        self.assertIsNone(self.faire("rouvrir", id="refonte")[1]["range"])
        self.assertEqual(self.faire("rattacher", tache="t"), (200, {"parti": True}))
        self.assertIsNone(registre.de("t"))

    def test_ce_qui_remonte(self):
        self.faire("creer", nom="Refonte")
        self.faire("rattacher", id="refonte", tache="t")
        fiche.ajouter("t", "reste", "Mesurer sur un gros dépôt", "gem")
        worktrees.remove_worktree(self.chemin)
        c = self.ask("GET", "chantiers/refonte")[1]
        self.assertEqual((c["taches"][0]["finie"], c["remontent"][0]["points"][0]["texte"]), (True, "Mesurer sur un gros dépôt"))
        c = self.faire("remonter", id="refonte", tache="t", ref="R1")[1]
        self.assertEqual((c["remontent"], [p["texte"] for p in c["points"]]), ([], ["Mesurer sur un gros dépôt"]))

    def test_ce_qui_ne_se_peut_pas(self):
        for route in ("chantiers/absent", "chantiers/..%2F..", "chantiers/"):
            self.assertEqual(self.ask("GET", route)[0], 404, route)
        for geste, data, code in (("effacer", {}, 404), ("creer", {"nom": "x"}, 400), ("renommer", {"id": "absent", "nom": "Autre"}, 400), ("ajouter", {"id": "absent", "genre": "decision", "texte": "Rien"}, 400),
                                  ("rattacher", {"id": "absent", "tache": "t"}, 400), ("remonter", {"id": "absent"}, 400)):  # fmt: skip
            self.assertEqual(self.faire(geste, **data)[0], code, geste)
        self.assertFalse(os.path.exists(f"{copie.dossier('t')}/fiche.json"))


if __name__ == "__main__":
    unittest.main()
