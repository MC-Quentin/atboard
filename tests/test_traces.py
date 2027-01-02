"""Les profils entiers (docs/profileur.md) : la trace gardée telle quelle, à qui elle se donne, l'afficheur enfermé, et la page témoin jouée pour de vrai
sous Node. Aucun Chrome ici : ce qu'il écrit dans une vraie trace, et l'afficheur dans un vrai navigateur, ne sont pas vus.

    python3 -m unittest tests.test_traces
"""

import contextlib
import gzip
import io
import json
import os
import subprocess
import tempfile
import time
import unittest
import zipfile
from unittest import mock

from atboard.jumelage import travaux
from atboard.lab import afficheur, commande, fonctions, lire_trace, releves, routes_trace, temoin, traces
from atboard.navigateur import profil
from atboard.socle import reglages
from atboard.versions import service
from tests import NODE, OUTIL
from tests.test_lab_page import Service
from tests.test_page import UnixConnection
from tests.test_page_modules import PAGE, node

TRACE = b'{"traceEvents": [{"ph": "X", "name": "tache", "ts": 1, "dur": 2, "pid": 1, "tid": 1}]}'
MOI, AUTRE = "proprietaire-0123456789", "autre-admis-0123456789"


class AvecTraces(Service):
    def setUp(self):
        super().setUp()
        self.allumer()

    def ranger(self, octets=TRACE, nom="essai", **plus):
        ici = traces.neuf()
        with open(ici, "wb") as f:
            f.write(octets)
        try:
            return traces.ranger(ici, nom, "import", **plus)
        finally:
            traces.jeter(ici)

    def lire(self, quoi, token=MOI, adresse="/__versions/lab/", **entetes):
        """(code, octets) : ni une trace ni une page ne sont du JSON."""
        conn = UnixConnection(self.path)
        conn.request("GET", adresse + quoi, headers={"Cookie": f"{reglages.TEMOIN_VUE}=main; sid={token}", **entetes})
        res = conn.getresponse()
        corps = res.read()
        res.close()
        conn.close()
        return res.status, corps

    def dans_l_app(self, quoi, token=MOI):
        return self.lire(quoi, token, "/__vue/lab/", **{service.VUE: "main", "Origin": reglages.APP_SERVIE})

    def importer(self, corps, token=MOI, **entetes):
        return self.demander("POST", routes_trace.ENVOI, token, corps, **{"Origin": reglages.ORIGIN, "X-atboard-Nom": "ma%20trace.json", **entetes})


class Rangees(AvecTraces):
    def test_telle_quelle_compressee_ou_non(self):
        for octets in (TRACE, gzip.compress(TRACE), b"[" + TRACE + b"]\n", b"\xef\xbb\xbf" + TRACE):
            dit = self.ranger(octets)
            with gzip.open(traces.chemin(dit["id"])) as f:
                self.assertEqual(f.read(), gzip.decompress(octets) if octets[:2] == b"\x1f\x8b" else octets)
            self.assertEqual(os.stat(traces.chemin(dit["id"])).st_mode & 0o777, 0o600)

    def test_abimee_coupee_ou_trop_grosse_elle_est_refusee_et_ne_laisse_rien(self):
        for octets in (gzip.compress(TRACE)[:-12], TRACE[:-3], b"bonjour", b"", b"\x1f\x8bnon"):
            self.assertRaises(traces.Illisible, self.ranger, octets)
        for borne in ("OCTETS", "DEPLIEE"):
            with mock.patch.object(traces, borne, 20):
                self.assertRaises(traces.Illisible, self.ranger)
        self.assertEqual(os.listdir(traces.dossier()), [])

    def test_ce_qu_un_arret_a_laisse_en_route_s_en_va_seul(self):
        en_route, vieille = traces.neuf(), traces.neuf()
        for ici in (en_route, vieille):
            with open(ici, "wb") as f:
                f.write(b"x" * 10)
        os.utime(vieille, (1, 1))
        garde = self.ranger()
        os.utime(traces.chemin(garde["id"]), (1, 1))  # un profil gardé, si vieux soit-il
        traces.neuf()
        self.assertEqual((os.path.exists(en_route), os.path.exists(vieille), len(traces.liste())), (True, False, 1))
        self.assertEqual(releves.place()["traces"][0], 3)

    def test_les_cinq_dernieres(self):
        vues = []
        for k in range(traces.GARDEES + 2):
            vues.append(self.ranger(nom=f"n{k}")["nom"])
            time.sleep(0.02)  # l'horloge des fichiers avance par pas de quelques millisecondes
        self.assertEqual(sorted(x["nom"] for x in traces.liste()), sorted(vues[2:]))
        self.assertEqual(len(os.listdir(traces.dossier())), 2 * traces.GARDEES)
        for mauvais in ("../reglages", "", "x/y", "recue-1"):
            self.assertRaises(RuntimeError, traces.chemin, mauvais)


class ParLeService(AvecTraces):
    def test_importer_ouvrir_effacer(self):
        code, dit = self.importer(TRACE)
        self.assertEqual(code, 200, dit)
        ident = dit["trace"]["id"]
        self.assertEqual((dit["trace"]["nom"], dit["trace"]["coupee"]), ("ma trace.json", False))
        self.assertEqual([x["id"] for x in self.ici("etat")[1]["traces"]], [ident])
        self.assertIn(f"from-url/https%3A%2F%2Fdev.example.org%2F__versions%2Flab%2Ftrace%2F{ident}.json.gz/", dit["trace"]["ouvrir"])
        code, corps = self.lire(f"trace/{ident}.json.gz")
        self.assertEqual((code, gzip.decompress(corps)), (200, TRACE))
        self.assertEqual(self.ici("trace-effacer", {"trace": ident})[0], 200)
        self.assertEqual(self.lire(f"trace/{ident}.json.gz")[0], 404)
        self.assertEqual(os.listdir(traces.dossier()), [])

    def test_au_proprietaire_seul(self):
        ident = self.ranger()["id"]
        for token in ("", AUTRE):
            for quoi in (f"trace/{ident}.json.gz", "afficheur/", "temoin/"):
                self.assertNotEqual(self.lire(quoi, token)[0], 200, quoi)
            self.assertNotEqual(self.importer(TRACE, token)[0], 200)
            self.assertNotIn("<h1>", self.dans_l_app("temoin/", token)[1].decode())
        self.assertNotEqual(self.importer(TRACE, Origin="https://example.com")[0], 200)
        self.assertEqual(len(traces.liste()), 1)

    def test_ce_qui_n_en_est_pas_une_est_refuse(self):
        self.assertEqual(self.importer(b"<script>alert(1)</script>")[0], 400)
        with mock.patch.object(traces, "OCTETS", 10):
            self.assertEqual(self.importer(TRACE)[0], 413)
        self.assertEqual(os.listdir(traces.dossier()), [])

    def test_la_page_temoin_aux_deux_adresses(self):
        for lire in (self.lire, self.dans_l_app):
            self.assertEqual([lire(f"temoin/{nom}")[0] for nom in ("", "temoin.js", "ouvrier.js", "attente?0.5", "../sonde.js", "ailleurs")], [200, 200, 200, 200, 404, 404])


class Afficheur(AvecTraces):
    def setUp(self):
        super().setUp()
        archive = f"{self.tmp.name}/afficheur.zip"
        with zipfile.ZipFile(archive, "w") as z:
            for nom in ("index.html", "index-ABCD1234.js", "import-node.cjs"):
                z.writestr(nom, f"<{nom}>")
        patch = mock.patch.object(afficheur, "ARCHIVE", archive)
        patch.start()
        self.addCleanup(patch.stop)

    def servi(self, quoi):
        faux = mock.Mock()
        afficheur.servir(faux, quoi)
        code, corps, *reste = faux.send.call_args.args
        return code, corps, *reste

    def test_ses_fichiers_et_sa_page_a_toute_autre_adresse(self):
        for quoi in ("", "from-url/https%3A%2F%2Fx/calltree/", "compare/", "import-node.cjs", "../../etc/passwd"):
            self.assertEqual(self.servi(quoi)[:2], (200, b"<index.html>"), quoi)
        code, corps, genre, entetes = self.servi("index-ABCD1234.js")
        self.assertEqual((code, corps, genre.partition(";")[0], "immutable" in entetes["Cache-Control"]), (200, b"<index-ABCD1234.js>", "text/javascript", True))
        self.assertEqual(self.servi("index-ZZZZ9999.js")[0], 404)  # d'une version d'avant

    def test_il_ne_joint_que_lui_meme_et_les_traces(self):
        regles = dict(x.strip().partition(" ")[::2] for x in self.servi("")[3]["Content-Security-Policy"].split(";"))
        self.assertEqual(regles["connect-src"], "https://dev.example.org/__versions/lab/trace/ https://dev.example.org/__versions/lab/afficheur/ data:")
        self.assertEqual((regles["default-src"], regles["script-src"], regles["form-action"], regles["frame-ancestors"]), ("'none'", "'self' 'wasm-unsafe-eval'", "'none'", "'none'"))

    def test_absent_il_le_dit(self):
        with mock.patch.object(afficheur, "ARCHIVE", f"{self.tmp.name}/rien.zip"):
            self.assertEqual(self.servi("")[0], 503)
            self.assertIn("construire.sh", self.ici("etat")[1]["afficheur"])
        self.assertEqual(self.ici("etat")[1]["afficheur"], "")


class Commande(AvecTraces):
    def atboard(self, *argv):
        sortie = io.StringIO()
        with contextlib.redirect_stdout(sortie), contextlib.redirect_stderr(sortie):
            code = commande.cmd_lab(["trace", *argv])
        return code, sortie.getvalue()

    def test_importer_lister_effacer(self):
        ici = f"{self.tmp.name}/trace.json"
        with open(ici, "wb") as f:
            f.write(TRACE)
        code, dit = self.atboard("importer", ici)
        self.assertEqual((code, "/__versions/lab/afficheur/from-url/" in dit), (0, True), dit)
        self.assertTrue(os.path.exists(ici))  # le sien reste où il est
        self.assertIn("trace.json", self.atboard("liste")[1])
        self.assertIn("le témoin n'est pas dans cette trace", self.atboard("temoin", "--json")[1])
        self.assertEqual(self.atboard("effacer")[0], 0)
        self.assertIn("Aucune trace", self.atboard("liste")[1])
        self.assertNotEqual(self.atboard("importer", f"{self.tmp.name}/absent.json")[0], 0)

    def test_prise_par_le_navigateur_et_coupee_elle_le_dit(self):
        fichier, demandes = f"{self.tmp.name}/rendue.json.gz", []
        with gzip.open(fichier, "wb") as f:
            f.write(TRACE)

        def machine(_ident, _tache, geste, demande):
            demandes.append((geste, demande.get("etape"), demande.get("complet")))
            if geste == "agir":
                raise travaux.Echec("geste", "rien à toucher")
            return {"fichier": fichier, "perdue": True} if demande["etape"] == "finir" else {"carte": {"moteur": "Apple M3"}}

        with mock.patch.object(travaux, "demander", machine), mock.patch.object(travaux, "lire", lambda _: {"ouverture": {"version": "abc"}}):
            vu = profil.prendre("m", "tache", [], "")
        self.assertEqual(demandes, [("tracer", "commencer", None), ("agir", None, None), ("tracer", "finir", None)])
        self.assertEqual((vu["trace"]["coupee"], vu["trace"]["carte"], len(vu["avertissements"])), (True, "Apple M3", 2))
        self.assertIn("INCOMPLÈTE", "\n".join(profil.en_clair(vu)))
        self.assertTrue(os.path.exists(fichier))
        with mock.patch.object(reglages, "LAB", False):
            self.assertRaises(travaux.Echec, profil.prendre, "m", "tache", [])


@unittest.skipUnless(NODE, "node absent")
class Temoin(unittest.TestCase):
    """De vrais échantillons de V8, sur deux vrais fils. Les bornes sont larges : la machine des essais est partagée ; les écarts mesurés sont dans la doc."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.brut = f"{cls.tmp.name}/temoin.json"
        with open(cls.brut, "wb") as f:
            subprocess.run([NODE, f"{OUTIL}/tests/temoin_node.cjs"], stdout=f, check=True, timeout=60)
        with open(cls.brut, "rb") as f, gzip.open(f"{cls.brut}.gz", "wb") as vers:
            vers.write(f.read())

    def proche(self, vu, voulu, quoi):
        self.assertIsNotNone(vu, quoi)
        self.assertLess(abs(vu - voulu) / voulu, 0.25, f"{quoi} : {vu} pour {voulu}")

    def test_ce_que_le_profil_en_dit(self):
        dit = temoin.comparer(f"{self.brut}.gz")
        for x in dit["lignes"]:
            if x["demande"] and x["sorte"] == "estimé":
                self.proche(x["profil"], x["demande"], x["quoi"])
        reseau = dit["lignes"][-1]
        self.assertGreaterEqual(reseau["profil"], 299)
        self.assertIn("absent de cette trace", dit["constats"][1])  # Node n'a pas de carte graphique : rien n'est inventé
        self.assertIn("écart", "\n".join(temoin.en_clair(dit)))

    def test_le_terminal_dit_la_meme_chose(self):
        lu = lire_trace.lire(f"{self.brut}.gz")
        [principal], [autre] = fonctions.vues(lu, "principal"), fonctions.vues(lu, "worker")
        for vue, nom, voulu in ((principal, "racine", 450), (principal, "milieu", 400), (principal, "feuille", 400), (autre, "tache_du_worker", 500), (autre, "calcul_du_worker", 400)):
            self.proche(fonctions.autour(vue, fonctions.trouver([vue], nom))["total"], voulu, nom)
        [x] = [x for x in fonctions.nommes(lu) if x["nom"] == "temoin:voisine"]
        [vue] = fonctions.vues(lu, "principal", x["de"], x["a"])  # cet intervalle-là : elle seule y travaille
        self.proche(fonctions.autour(vue, fonctions.trouver([vue], "voisine"))["total"], 100, "voisine")
        self.assertRaises(RuntimeError, fonctions.trouver, [vue], "racine")

    @unittest.skipUnless(afficheur.present(), "afficheur pas construit ici (atboard/lab/firefox-profiler/construire.sh)")
    def test_l_afficheur_lit_la_meme_chose(self):
        importeur = f"{self.tmp.name}/import-node.cjs"
        with zipfile.ZipFile(afficheur.ARCHIVE) as z, open(importeur, "wb") as f:
            f.write(z.read("import-node.cjs"))
        fait = subprocess.run([NODE, f"{OUTIL}/tests/afficheur_node.cjs", importeur, self.brut], capture_output=True, text=True, timeout=60)
        self.assertEqual(fait.returncode, 0, fait.stderr)
        dit = json.loads(fait.stdout)
        principal, autre = dit["fils"]
        self.assertLess(dit["pas"], 0.5)  # le pas de la trace, pas celui que l'import d'origine imposait
        self.assertTrue(all(x["croissant"] and x["unite"] == "tracing-ms" for x in dit["fils"]))
        # Chaque fil a ses propres fonctions : l'import d'origine donnait au premier les noms du second.
        self.assertEqual(("racine" in principal["total"], "tache_du_worker" in principal["total"], "tache_du_worker" in autre["total"], "racine" in autre["total"]), (True, False, True, False))
        for fil, nom, voulu in ((principal, "racine", 450), (principal, "milieu", 400), (principal, "feuille", 400), (autre, "tache_du_worker", 500), (autre, "calcul_du_worker", 400)):
            self.proche(fil["total"][nom], voulu, nom)
        self.assertIn("tourner", principal["total"])  # le WebAssembly, par son nom
        self.assertEqual([x[0] for x in principal["reseau"]], ["STATUS_START", "STATUS_STOP"])
        self.assertTrue(all("attente" in x[1] for x in principal["reseau"]))
        self.assertIn("temoin:racine", [x[0] for x in principal["temoins"]])


@unittest.skipUnless(NODE, "node absent")
class DansLaPage(unittest.TestCase):
    def voir(self, parcours):
        return node("page_trace.cjs", PAGE, parcours)

    def test_sur_un_ordinateur_sans_machine_importer(self):
        vu = self.voir("seul")
        self.assertIn("Onglet « Performances »", vu["tete"])
        self.assertIn("Aucun pour l'instant", vu["liste"])
        self.assertEqual(vu["recus"], [["joindre/~lab-trace", nom, '{"traceEvents":[]}'] for nom in ("%C3%A9.json", "b.json.gz")])
        self.assertEqual((vu["lien"], vu["images"]), ("/__versions/lab/afficheur/from-url/x/", 0))  # un nom reste du texte
        self.assertIn("incomplet : sa fin manque", vu["garde"])
        self.assertEqual(vu["demande"], "Effacer pour de bon")
        self.assertFalse(vu["rapide"][0])  # repliée : ce n'est plus l'action principale
        self.assertIn("2 sessions et 1 profil d'avant restent gardés", vu["rapide"][1])

    def test_un_iphone_dit_qu_il_ne_peut_pas_et_ce_qui_marche(self):
        vu = self.voir("iphone")
        self.assertIn("Un iPhone ne peut pas en enregistrer", vu["tete"])
        self.assertTrue(vu["ouverte"])

    def test_sur_une_machine_jumelee_enregistrer(self):
        vu = self.voir("jumelee")
        self.assertIn("L'app s'ouvre dans Chrome sur Portable", vu["tete"])
        self.assertIn("touche « Commencer »", vu["etapes"][0])
        self.assertRegex(vu["etapes"][1], r"^Enregistre : \d s sur 60")
        self.assertEqual(vu["envois"], ["ouvrir", "commencer", "arreter"])
        self.assertIn("sa fin manque", vu["attention"])
        self.assertIn("<img src=x>", vu["garde"])

    def test_ce_qui_empeche_se_lit(self):
        self.assertIn("Portable : elle est hors ligne", self.voir("absente")["dit"])
        self.assertIn("un autre travail s'en sert", self.voir("refus")["dit"])


if __name__ == "__main__":
    unittest.main()
