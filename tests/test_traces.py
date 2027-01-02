"""Les profils entiers (docs/profileur.md) : la trace gardée telle quelle, à qui elle se donne, l'afficheur enfermé, et la page témoin jouée pour de vrai
sous Node. Aucun Chrome ici : ce qu'il écrit dans une vraie trace, et l'afficheur dans un vrai navigateur, ne sont pas vus.

    python3 -m unittest tests.test_traces
"""

import contextlib
import gzip
import hashlib
import io
import json
import os
import subprocess
import tempfile
import time
import unittest
import zipfile
from unittest import mock

from atboard.jumelage import registre, travaux
from atboard.lab import afficheur, commande, fiches, fonctions, lire_trace, prendre_afficheur, releves, routes_trace, temoin, traces
from atboard.navigateur import profil
from atboard.socle import commun, reglages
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

    def test_la_place_se_compte_en_octets_et_les_references_restent(self):
        poids = self.ranger(nom="jauge")["octets"]
        traces.effacer(traces.trouver("dernier")["id"])
        with mock.patch.object(traces, "PLACE", 4 * poids + poids // 2), mock.patch.object(traces, "REFERENCES", 2 * poids + poids // 2):
            for k in range(7):
                dit = self.ranger(nom=f"n{k}")
                if k in (0, 2):
                    traces.garder(dit["id"], True)
                time.sleep(0.02)  # l'horloge des fichiers avance par pas de quelques millisecondes
            self.assertEqual([x["nom"] for x in traces.liste()], ["n6", "n5", "n2", "n0"])
            self.assertEqual(len(os.listdir(traces.dossier())), 8)
            self.assertEqual(traces.trouver("reference")["nom"], "n2")
            self.assertRaisesRegex(RuntimeError, "libères-en une", traces.garder, dit["id"], True)
            traces.garder(traces.trouver("reference")["id"], False)
            self.ranger(nom="n7")
            self.assertEqual([x["nom"] for x in traces.liste()], ["n7", "n6", "n5", "n0"])
        with mock.patch.object(traces, "PLACE", 1):  # à elle seule plus grosse que la place : la dernière reste quand même
            self.ranger(nom="n8")
            self.assertEqual([x["nom"] for x in traces.liste()], ["n8", "n0"])
        self.assertEqual(traces.garder(traces.trouver("reference")["id"], False)["reference"], False)
        self.assertRaisesRegex(RuntimeError, "aucune trace n'est gardée", traces.trouver, "reference")

    def test_une_fiche_d_une_version_d_avant_se_lit_encore(self):
        for version, attendu in (("ma-tache (1a2b3c4d)", ("ma-tache", "1a2b3c4d")), ("main", ("main", None)), ("", ("", None))):
            dit = self.ranger()
            commun.ecrire_json(f"{traces.dossier()}/{dit['id']}.fiche", {k: v for k, v in dit.items() if k not in traces.CONDITIONS} | {"version": version, "carte": "M3"})
            vue = traces.trouver(dit["id"])
            self.assertEqual((vue["version"], vue["commit"], vue["carte"], vue["duree"], vue["reference"]), (*attendu, "M3", None, False))
            self.assertIn("navigateur inconnu", fiches.en_clair(vue))

    def test_un_nom_n_est_jamais_un_chemin(self):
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


class AvecArchive(AvecTraces):
    def setUp(self):
        super().setUp()
        archive = f"{self.tmp.name}/afficheur.zip"
        with zipfile.ZipFile(archive, "w") as z:
            for nom in ("index.html", "index-ABCD1234.js", "import-node.cjs"):
                z.writestr(nom, f"<{nom}>")
        self.attendre(archive)
        self.remplacer(afficheur, "ARCHIVE", archive)

    def remplacer(self, ou, nom, valeur):
        patch = mock.patch.object(ou, nom, valeur)
        patch.start()
        self.addCleanup(patch.stop)

    def attendre(self, archive):
        """L'empreinte de cette archive est celle qu'exige le code."""
        with open(archive, "rb") as f:
            self.empreinte = hashlib.sha256(f.read()).hexdigest()
        with open(f"{self.tmp.name}/afficheur.sha256", "w", encoding="ascii") as f:
            f.write(f"{self.empreinte}  afficheur.zip\n")
        self.remplacer(afficheur, "ATTENDUE", f"{self.tmp.name}/afficheur.sha256")

    def servi(self, quoi):
        faux = mock.Mock()
        afficheur.servir(faux, quoi)
        code, corps, *reste = faux.send.call_args.args
        return code, corps, *reste


class Afficheur(AvecArchive):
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

    def test_une_archive_changee_ne_se_sert_pas(self):
        with zipfile.ZipFile(afficheur.ARCHIVE, "a") as z:
            z.writestr("de-trop.js", "alert(1)")
        self.assertEqual(self.servi("")[0], 503)
        with open(afficheur.ATTENDUE, "w", encoding="ascii") as f:
            f.write("rien")
        self.assertFalse(afficheur.present())


class Prendre(AvecArchive):
    """L'archive prise à une version publiée. GitHub est joué d'ici."""

    def setUp(self):
        super().setUp()
        with open(afficheur.ARCHIVE, "rb") as f:
            self.bonne = f.read()
        self.remplacer(afficheur, "ARCHIVE", f"{self.tmp.name}/rien.zip")
        self.remplacer(reglages, "INSTALLE", True)
        self.remplacer(prendre_afficheur, "_ou", {"en_route": False, "echec": "", "quand": -prendre_afficheur.ESSAI_SUIVANT})
        self.remplacer(prendre_afficheur.nouveaute, "chez", lambda: "exemple/atboard")
        self.remplacer(prendre_afficheur.depot, "gh", lambda *a: self.demandes.append(a[1]) or self.pieces)
        self.remplacer(prendre_afficheur, "_octets", lambda ou, piece: self.prises.append(piece) or self.contenu.get(piece, b""))
        self.demandes, self.prises = [], []
        self.pieces = [{"id": 1, "digest": f"sha256:{'0' * 64}", "size": 9}, {"id": 2, "digest": f"sha256:{self.empreinte}", "size": 9}]
        self.contenu = {1: b"autre", 2: self.bonne}

    def venir(self):
        """Ce que dit le Lab une fois l'essai fini."""
        self.ici("etat")
        fin = time.monotonic() + 5
        while prendre_afficheur._ou["en_route"] and time.monotonic() < fin:
            time.sleep(0.01)
        return self.ici("etat")[1]["afficheur"]

    def test_une_installation_la_prend_seule(self):
        self.assertIn("arrive", prendre_afficheur.veiller())
        self.assertEqual((self.venir(), self.prises), ("", [2]))  # celle de cette version, pas la plus récente
        self.assertEqual(self.servi("")[:2], (200, b"<index.html>"))
        self.assertEqual(os.stat(afficheur.gardee()).st_mode & 0o777, 0o600)
        self.assertEqual(prendre_afficheur.commande(), "L'afficheur est déjà là.")

    def test_une_mauvaise_empreinte_n_est_jamais_posee(self):
        self.contenu[2] = self.bonne + b"x"
        self.assertIn("il n'est pas posé", self.venir())
        self.assertFalse(os.path.exists(os.path.dirname(afficheur.gardee())))
        self.pieces = [{"id": 1, "digest": None, "size": 9}, {"id": 2, "digest": None, "size": 9}]  # GitHub n'en dit pas l'empreinte : on la compte
        self.assertRaisesRegex(RuntimeError, "construire.sh", prendre_afficheur.commande)
        self.assertEqual(self.prises, [2, 1, 2])
        self.contenu[2] = self.bonne
        self.assertIn("est là", prendre_afficheur.commande())

    def test_hors_ligne_ou_pas_publiee_le_lab_marche_et_le_dit(self):
        for pieces, mot in ((None, "GitHub ne répond pas"), ([], "aucune version publiée"), ([{"id": 1, "digest": None, "size": 10**9}, {"id": "../x", "size": 1}], "aucune version publiée")):
            self.pieces = pieces
            prendre_afficheur._ou["quand"] = -prendre_afficheur.ESSAI_SUIVANT
            dit = self.venir()
            self.assertIn(mot, dit)
            self.assertIn("lab afficheur", dit)
        combien = len(self.demandes)
        self.ici("etat")
        self.assertEqual((len(self.demandes), self.prises), (combien, []))  # pas une demande à chaque regard
        self.assertEqual(self.importer(TRACE)[0], 200)

    def test_un_etat_qui_ne_se_lit_pas_ne_le_fait_pas_tomber(self):
        with mock.patch.object(afficheur.releves, "dossier", side_effect=PermissionError(13, "interdit")):
            self.assertFalse(afficheur.present())
            self.assertEqual(self.servi("")[0], 503)

    def test_un_clone_ne_demande_rien(self):
        with mock.patch.object(reglages, "INSTALLE", False):
            self.assertIn("ce clone ne l'a pas", prendre_afficheur.veiller())
        self.assertEqual(self.demandes, [])

    def test_celles_d_avant_s_en_vont(self):
        ici = os.path.dirname(afficheur.gardee())
        os.makedirs(ici)
        for k, nom in enumerate(("a", "b", "c"), 1):
            with open(f"{ici}/{nom}.zip", "w", encoding="ascii"):
                os.utime(f"{ici}/{nom}.zip", (k, k))
        prendre_afficheur.prendre()
        self.assertEqual(sorted(os.listdir(ici)), sorted([f"{self.empreinte}.zip", "c.zip"]))


class Archive(unittest.TestCase):
    def test_le_depot_en_porte_l_empreinte(self):
        self.assertRegex(afficheur.attendue(), r"^[0-9a-f]{64}$")

    @unittest.skipUnless(os.path.exists(afficheur.ARCHIVE), "afficheur pas construit ici (atboard/lab/firefox-profiler/construire.sh)")
    def test_elle_dit_sa_licence_sa_source_et_ce_qui_a_ete_change(self):
        archive = afficheur._ouverte()
        with open(os.path.join(os.path.dirname(afficheur.ARCHIVE), "atboard.patch"), "rb") as f:
            self.assertEqual(archive.read("atboard.patch.txt"), f.read())  # bâtie avec le correctif du dépôt, pas un autre
        self.assertIn(b"Mozilla Public License Version 2.0", archive.read("LICENCE.txt"))
        self.assertRegex(archive.read("SOURCE.txt").decode(), r"profiler\.git at commit [0-9a-f]{40}")
        self.assertIn(b"react-dom", archive.read("TIERS.txt"))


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
            return {"fichier": fichier, "perdue": True} if demande["etape"] == "finir" else {"carte": {"moteur": "Apple M3"}, "navigateur": "Chrome/150.0.1.2"}

        with mock.patch.object(travaux, "demander", machine), mock.patch.object(travaux, "lire", lambda _: {"ouverture": {"fiche": {"version": "tache", "commit": "a" * 40, "branche": "tache/x", "modifie": False}}}), \
             mock.patch.object(registre, "machines", lambda *_: {"m": {"infos": {"nom": "Portable"}}}):
            vu = profil.prendre("m", "tache", [], "", "toucher #a")
        self.assertEqual(demandes, [("tracer", "commencer", None), ("agir", None, None), ("tracer", "finir", None)])
        self.assertEqual((vu["trace"]["coupee"], vu["trace"]["carte"], len(vu["avertissements"])), (True, "Apple M3", 2))
        self.assertIn("INCOMPLÈTE", "\n".join(profil.en_clair(vu)))
        self.assertIn("version tache (aaaaaaaa) · branche tache/x · Portable · Chrome/150.0.1.2 · 0,0 s · scénario « toucher #a »", self.atboard("liste")[1])
        [dit] = json.loads(self.atboard("liste", "--json")[1])["traces"]
        self.assertEqual([dit[k] for k in ("commit", "branche", "machine", "navigateur", "duree", "scenario")], ["a" * 40, "tache/x", "Portable", "Chrome/150.0.1.2", 0.0, "toucher #a"])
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

    @unittest.skipUnless(os.path.exists(afficheur.ARCHIVE), "afficheur pas construit ici (atboard/lab/firefox-profiler/construire.sh)")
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
        # Deux fois la même trace, dans sa vue « compare », sans dire le fil : le principal des deux côtés, et une différence nulle, en ms.
        avant, apres, ecart = dit["compares"]
        self.assertEqual((avant["nom"], apres["nom"], ecart["unite"]), (principal["nom"], principal["nom"], "tracing-ms"))
        self.assertAlmostEqual(avant["total"]["racine"], principal["total"]["racine"], 3)
        self.assertAlmostEqual(ecart["total"]["racine"], 0, 3)


@unittest.skipUnless(NODE, "node absent")
class DansLaPage(unittest.TestCase):
    def voir(self, parcours):
        return node("page_trace.cjs", PAGE, parcours)

    def test_sur_un_ordinateur_sans_machine_importer(self):
        vu = self.voir("seul")
        self.assertIn("Onglet « Performances »", vu["tete"])
        self.assertIn("Aucun pour l'instant", vu["liste"])
        self.assertEqual(vu["recus"], [["joindre/~lab-trace", nom, version, '{"traceEvents":[]}'] for nom, version in (("%C3%A9.json", "main"), ("b.json.gz", "tri"))])
        self.assertEqual(vu["choix"], ["main", "tri", "inconnue"])
        self.assertIn("version main (1a2b3c4d) · machine inconnue", vu["garde"])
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
        self.assertEqual((vu["choix"], vu["envois"]), (["main", "tri"], [["ouvrir", "tri"], "commencer", "arreter"]))
        self.assertIn("tri (1a2b3c4d) se prépare", vu["prepare"])
        self.assertIn("son aperçu se construit (construction)", vu["prepare"])
        self.assertEqual(vu["paires"], ["/__versions/lab/trace-comparer/b/a", "/__versions/lab/trace-comparer/a/b"])  # la référence d'abord
        self.assertEqual(vu["gardees"], [{"trace": "a", "retirer": False}])
        self.assertIn("sa fin manque", vu["attention"])
        self.assertIn("<img src=x>", vu["garde"])

    def test_ce_qui_empeche_se_lit(self):
        self.assertIn("Portable : elle est hors ligne", self.voir("absente")["dit"])
        self.assertIn("un autre travail s'en sert", self.voir("refus")["dit"])


if __name__ == "__main__":
    unittest.main()
