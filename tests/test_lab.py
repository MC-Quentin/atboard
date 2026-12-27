"""Le Lab : ce qui se déclare, ce qui se range, ce qui se compare et ce qui se juge. Aucune mesure ici (tests/test_lab_programme.py).

    python3 -m unittest tests.test_lab
"""

import contextlib
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from atboard.lab import cibles, commande, comparer, metriques, releves, visee
from atboard.socle import modules, reglages

CIBLES = {
    "api": {"genre": "service", "unite": "mon-api.service"},
    "tri": {"genre": "commande", "commande": ["python3", "tri.py"]},
    "recherche": {"genre": "page", "chemin": "/recherche"},
}


class AvecLab(unittest.TestCase):
    """Un Lab allumé, dans un état vide, sans rien des modules."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.etat = tmp.name
        self.regler(STATE=tmp.name, LAB=True, LAB_CIBLES=dict(CIBLES), LAB_BUDGETS={}, LAB_GARDER=200)
        cibles._dits.clear()
        for ou, nom, valeur in ((modules, "_lab", []), (visee, "tache_ici", lambda: None)):  # hors de toute tâche
            change = mock.patch.object(ou, nom, valeur)
            change.start()
            self.addCleanup(change.stop)

    def regler(self, **valeurs):
        change = mock.patch.multiple(reglages, **valeurs)
        change.start()
        self.addCleanup(change.stop)

    def releve(self, mesures, cible="tri", quand=1_767_603_600, **change):
        """Un relevé rangé : `mesures` est {nom: [un chiffre par passage]}."""
        c, s = cibles.choisir(cible)
        conditions = {"appareil": "machine", "nom": "Machine", "coeurs": 4, "memoire_mo": 7939}
        faites = {nom: metriques.resumer(metriques.de(nom), vus, "essai") for nom, vus in mesures.items()}
        dit = releves.construire(c, s, cibles.protocole(s), conditions=conditions, mesures=faites, absents={}, quand=quand)
        return releves.ranger({**dit, **change})

    def lancer(self, *argv):
        """(code, sortie, erreurs) de `atboard lab …`."""
        sortie, erreurs = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(sortie), contextlib.redirect_stderr(erreurs):
            code = commande.cmd_lab(list(argv))
        return code, sortie.getvalue(), erreurs.getvalue()


class Declarer(AvecLab):
    def test_ce_qui_ne_se_lit_pas_est_dit_et_le_reste_marche(self):
        mauvaises = {"Majuscule": {"genre": "service", "unite": "a.service"}, "rien": {}, "sans-unite": {"genre": "service"}, "texte": "un mot",
                     "de-trop": {"genre": "service", "unite": "a.service", "shell": True}, "dehors": {"genre": "commande", "commande": ["ls"], "dossier": "../ailleurs"},
                     "ligne": {"genre": "commande", "commande": "rm -rf"}, "motif": {"genre": "processus", "motif": "("}, "url": {"genre": "page", "chemin": "/a?b=c"}}  # fmt: skip
        self.regler(LAB_CIBLES={**mauvaises, **CIBLES})
        with contextlib.redirect_stderr(io.StringIO()) as dit:
            self.assertEqual(set(cibles.toutes()), {"app", *CIBLES})
            cibles.toutes()
        for nom in mauvaises:
            self.assertEqual(dit.getvalue().count(f"« {nom} »"), 1)  # une fois, pas à chaque lecture

    def test_la_page_du_projet_est_une_cible_si_atboard_la_sert(self):
        self.assertEqual(cibles.toutes()["app"].genre, "page")
        self.regler(APP_MAIN="")
        self.assertEqual(set(cibles.toutes()), {"api", "tri"})

    def test_au_moins_deux_scenarios_pour_une_page_et_pour_un_programme(self):
        for genre in ("page", "service", "conteneur", "processus"):
            self.assertLessEqual({"repos", "usage"}, set(cibles.scenarios(genre)), genre)
        self.assertEqual(list(cibles.scenarios("commande")), ["execution"])

    def test_choisir_dit_ce_qui_existe(self):
        with self.assertRaisesRegex(RuntimeError, "app, api, tri, recherche"):
            cibles.choisir("inconnue")
        with self.assertRaisesRegex(RuntimeError, "Ceux qui valent : execution"):
            cibles.choisir("tri", "repos")

    def test_une_mesure_reste_courte_quoi_qu_on_demande(self):
        s = cibles.scenarios()["usage"]
        self.assertEqual(cibles.protocole(s, 100_000, 100_000), {"chauffe": 5, "duree": 60, "passages": 9})
        self.assertEqual(cibles.protocole(s, 1, -3), {"chauffe": 5, "duree": 10, "passages": 1})
        self.assertEqual(cibles.protocole(s), {"chauffe": 5, "duree": 15, "passages": 3})

    def test_un_module_ajoute_une_cible_un_scenario_un_budget_une_mesure(self):
        modules.lab("cible", "atelier", genre="processus", motif="atelier")
        modules.lab("cible", "api", genre="service", unite="autre.service")
        modules.lab("cible", "base", genre="conteneur", nom="mon-projet-base")
        modules.lab("scenario", "rafale", titre="Une rafale", genres=("service",), agir="mon_module:rafale", duree=20)
        modules.lab("scenario", "repos", genres=("page",))  # ne remplace pas celui de l'outil
        modules.lab("budget", "api.memoire", 300)
        modules.lab("mesure", "file_attente", titre="File d'attente", sens="moins", lire="mon_module:file")
        self.assertEqual(cibles.toutes()["atelier"].motif, "atelier")
        self.assertEqual(cibles.toutes()["base"].conteneur, "mon-projet-base")
        self.assertEqual(cibles.toutes()["api"].unite, "mon-api.service")  # les réglages l'emportent
        self.assertEqual(cibles.scenarios("service")["rafale"].duree, 20)
        self.assertIn("service", cibles.scenarios()["repos"].genres)
        self.assertEqual(cibles.budget("api", "repos", "memoire"), 300)
        self.assertEqual([(m.nom, m.titre) for m, _, _ in cibles.mesures_du_projet("service")], [("app_file_attente", "File d'attente")])
        self.assertEqual(cibles.mesures_du_projet("commande"), [])
        with self.assertRaises(ValueError):
            modules.lab("note", "globale", 10)

    def test_le_budget_le_plus_precis_gagne(self):
        self.regler(LAB_BUDGETS={"memoire": 500, "api.memoire": 300, "api.repos.memoire": 100, "duree": "vite"})
        self.assertEqual([cibles.budget(c, s, "memoire") for c, s in (("tri", "execution"), ("api", "usage"), ("api", "repos"))], [500, 300, 100])
        self.assertIsNone(cibles.budget("tri", "execution", "duree"))


class Ranger(AvecLab):
    def test_un_releve_se_retrouve_par_son_debut_ou_par_un_mot(self):
        a, b = self.releve({"duree": [100, 101, 102]}), self.releve({"duree": [100, 101, 102]}, quand=1_767_603_700)
        self.assertEqual(releves.trouver(a["id"]), a)
        self.assertEqual(releves.trouver(b["id"][:15]), b)
        self.assertEqual(releves.trouver("dernier"), b)
        self.assertEqual(releves.trouver("reference", contre=b), a)  # sans référence choisie : celui d'avant
        for mauvais in ("", "2026", "../../secret", "20260105-0", "reference"):
            with self.assertRaises(RuntimeError, msg=mauvais):
                releves.trouver(mauvais)

    def test_les_anciens_partent_la_reference_reste(self):
        self.regler(LAB_GARDER=2)
        premier = self.releve({"duree": [1, 1]})
        releves.poser_reference(premier)
        suite = [self.releve({"duree": [1, 1]}, quand=1_767_603_600 + 60 * k) for k in range(1, 5)]
        self.assertEqual([r["id"] for r in releves.liste()], [suite[3]["id"], suite[2]["id"], premier["id"]])
        self.assertEqual(releves.reference_de(suite[3])["id"], premier["id"])
        releves.poser_reference(premier, retirer=True)
        self.assertEqual(releves.reference_de(suite[3])["id"], suite[2]["id"])

    def test_un_format_inconnu_ne_se_devine_pas(self):
        r = self.releve({"duree": [1, 1]}, v=99)
        self.assertIsNone(releves.lire(r["id"]))
        self.assertEqual(releves.liste(), [])

    def test_l_etiquette_tient_sur_une_ligne(self):
        self.assertEqual(releves.etiquette("  avant\nle \x1b[31mcache " + "x" * 200)[:18], "avant le [31mcache")
        self.assertLessEqual(len(releves.etiquette("x" * 200)), 60)


class Comparer(AvecLab):
    def verdict(self, avant, apres, nom="duree"):
        return comparer.comparer(self.releve({nom: avant}), self.releve({nom: apres}))["lignes"][0]["verdict"]

    def test_un_ecart_compte_s_il_depasse_le_bruit_et_le_plancher(self):
        self.assertEqual(self.verdict([1000, 1010, 1020], [700, 710, 720]), "mieux")
        self.assertEqual(self.verdict([700, 710, 720], [1000, 1010, 1020]), "moins_bien")
        self.assertEqual(self.verdict([700, 710, 1100], [1000, 1010, 1020]), "pas_net")  # dans le bruit
        self.assertEqual(self.verdict([1000, 1000, 1000], [1040, 1040, 1040]), "pas_net")  # sous le plancher de 5 %
        self.assertEqual(self.verdict([10, 10, 10], [25, 25, 25]), "pas_net")  # sous le plancher de 20 ms
        self.assertEqual(self.verdict([1000], [100]), "sans_avis")  # un passage : bruit inconnu

    def test_ce_qui_est_mieux_quand_c_est_haut(self):
        self.assertEqual(self.verdict([60, 60, 60], [30, 31, 30], "cadence"), "moins_bien")

    def test_deux_conditions_differentes_ne_se_comparent_pas(self):
        a = self.releve({"duree": [1, 1]})
        autres = {"cible": "api", "scenario": "repos", "empreinte": "autre", "protocole": {**a["protocole"], "duree": 60}}
        autres |= {"conditions": {**a["conditions"], "appareil": "0" * 16}}
        for cle, valeur in autres.items():
            dit = comparer.comparer(a, {**a, cle: valeur})
            self.assertFalse(dit["comparable"], cle)
            self.assertTrue(dit["obstacles"], cle)
            self.assertEqual(dit["lignes"], [], cle)
        self.assertTrue(comparer.comparer(a, {**a, "conditions": {**a["conditions"], "memoire_mo": 7941}})["comparable"])  # à un noyau près

    def test_une_autre_source_ou_une_mesure_absente_n_a_pas_de_verdict(self):
        a, b = self.releve({"duree": [1000, 1000], "lu": [1, 1]}), self.releve({"duree": [10, 10]})
        b["mesures"]["duree"]["source"] = "ailleurs"
        dit = comparer.comparer(a, b)
        self.assertEqual(dit["lignes"][0]["verdict"], "sans_avis")
        self.assertEqual(dit["absents"], [{"mesure": "lu", "titre": "Lu sur le disque", "manque": "apres"}])


class Juger(AvecLab):
    def test_un_repere_un_budget_ou_rien(self):
        self.regler(LAB_BUDGETS={"tri.duree": 500, "tri.cadence": 55})
        r = self.releve({"duree": [900, 900], "lcp": [2000, 2100], "inp": [300, 300], "cls": [0.3, 0.3], "memoire_pic": [80, 80], "cadence": [60, 60]})
        dit = comparer.synthese(r)
        self.assertEqual([(x["mesure"], x["etat"]) for x in dit["surveiller"]], [("duree", "mauvais"), ("cls", "mauvais"), ("inp", "a_surveiller")])
        self.assertEqual([x["mesure"] for x in dit["va"]], ["lcp", "cadence"])
        self.assertIn("budget du projet : 55/s au moins", dit["va"][1]["texte"])
        self.assertEqual(dit["sans_avis"], ["memoire_pic"])  # son chiffre se montre, sans avis
        self.assertEqual(dit["juges"]["lcp"]["source"], "https://web.dev/articles/lcp")

    def test_les_reperes_sont_ceux_des_web_vitals(self):
        reperes = {m.nom: (m.repere.bon, m.repere.mauvais) for m in metriques.CATALOGUE.values() if m.repere}
        self.assertEqual(reperes, {"lcp": (2500, 4000), "inp": (200, 500), "cls": (0.1, 0.25), "ttfb": (800, 1800), "fcp": (1800, 3000)})

    def test_ce_qui_pese_le_plus_est_un_fait(self):
        r = self.releve({"octets": [1000, 1000], "octets_image": [750, 750], "octets_script": [250, 250]}, poids=[{"de": "memoire", "nom": "node", "valeur": 182.4, "unite": "Mo", "part": 91}])
        self.assertEqual(comparer.synthese(r)["pese"], ["Le plus lourd à recevoir : images, 750\u00a0Ko, soit 75 % du total.",
                                                       "Le plus gourmand en mémoire : node, 182,4\u00a0Mo, soit 91 % de la cible."])  # fmt: skip


class Dire(unittest.TestCase):
    def test_un_nombre_se_lit(self):
        cas = {(0, "%", 1): "0\u00a0%", (0.02, "%", 1): "< 0,1\u00a0%", (12.0, "%", 1): "12\u00a0%", (1234, "", 0): "1\u202f234", (2500, "Ko", 0): "2,5\u00a0Mo", (12_345, "ms", 0): "12,3\u00a0s",
               (59.94, "/s", 1): "59,9/s", (0.0831, "", 3): "0,083", (100, "Mo", 0): "100\u00a0Mo"}  # fmt: skip
        for entree, voulu in cas.items():
            self.assertEqual(metriques.dire(*entree), voulu, entree)

    def test_un_nombre_incroyable_est_refuse(self):
        for x in (True, "3", None, float("nan"), float("inf"), -1, 10**400, 101):
            self.assertIsNone(metriques.nombre(x, 100), x)
        self.assertEqual(metriques.nombre(0), 0.0)


class Commande(AvecLab):
    def test_eteint_il_le_dit(self):
        self.regler(LAB=False)
        for argv in (["cibles"], ["mesurer", "tri"], ["liste", "--json"]):
            code, sortie, erreurs = self.lancer(*argv)
            self.assertEqual(code, 1)
            self.assertIn("[lab] actif = true", sortie + erreurs)
        self.assertEqual(os.listdir(self.etat), [])  # et rien ne s'écrit

    def test_cibles_liste_voir_comparer(self):
        self.releve({"duree": [1000, 1010, 1020]})
        lent = self.releve({"duree": [1500, 1510, 1520]}, quand=1_767_603_700, avertissements=["machine chargée au départ (processeur)"])
        self.assertIn("tri", self.lancer("cibles")[1])
        self.assertEqual([r["id"] for r in json.loads(self.lancer("liste", "--json")[1])["releves"]][0], lent["id"])
        self.assertIn("Attention : machine chargée au départ (processeur).", self.lancer("voir", "dernier")[1])
        code, sortie, _ = self.lancer("comparer", "reference", "dernier")
        self.assertEqual(code, 5)
        self.assertIn("moins bien (+50 %)", sortie)
        self.assertIn("machine chargée", sortie)
        self.assertEqual(self.lancer("comparer", "dernier", "reference")[0], 0)  # l'autre sens
        ailleurs = self.releve({"processeur": [1, 1]}, cible="api", quand=1_767_603_800)
        code, sortie, _ = self.lancer("comparer", lent["id"], ailleurs["id"])
        self.assertEqual(code, 6)
        self.assertIn("deux cibles différentes", sortie)

    def test_la_reference_se_choisit_et_se_retire(self):
        premier = self.releve({"duree": [1, 1]})
        self.releve({"duree": [1, 1]}, quand=1_767_603_700)
        self.lancer("reference", premier["id"])
        self.assertIn("(référence)", self.lancer("liste")[1].splitlines()[-1])
        self.assertIsNone(json.loads(self.lancer("reference", premier["id"], "--retirer", "--json")[1])["reference"])
        self.assertEqual(releves.references(), {})

    def test_une_page_demande_le_proprietaire(self):
        code, sortie, _ = self.lancer("mesurer", "recherche", "--scenario", "usage")
        self.assertEqual(code, 3)
        self.assertIn(f"Ouvre {reglages.APP_SERVIE}/recherche", sortie)
        self.assertEqual(self.lancer("mesurer", "recherche", "--scenario", "usage", "--json")[0], 3)  # la même : elle attend toujours
        code, sortie, _ = self.lancer("mesurer", "app")  # une autre : à la suite
        self.assertEqual(code, 3)
        self.assertIn("rang 2 sur 2", sortie)
        self.assertEqual([self.lancer("arreter")[1].strip() for _ in range(3)], ["Mesure arrêtée.", "Mesure arrêtée.", "Aucune mesure en cours."])


if __name__ == "__main__":
    unittest.main()
