"""Où part le temps d'une trace, au terminal (lab/lire_trace.py, lab/fonctions.py) : des piles faites à la main, dont chaque réponse se calcule de tête.

    python3 -m unittest tests.test_fonctions
"""

import contextlib
import gzip
import io
import json
import tempfile
import unittest
from unittest import mock

from atboard.lab import commande, fonctions, lire_trace, traces
from tests.test_pr import regler

T = 7_000_000  # l'heure de Chrome au début, en µs


def noeud(ident, nom, parent=None, fichier="app.js", ligne=1):
    cadre = {"functionName": nom, "url": f"https://app.example.org/{fichier}" if fichier else "", "lineNumber": ligne - 1, "columnNumber": 0, "scriptId": "1"}
    return {"id": ident, "callFrame": cadre, **({"parent": parent} if parent else {})}


def fil(tid, nom, noeuds, lots, fin):
    """Un fil : ses nœuds, et ses échantillons en lots de (nœud, µs depuis le précédent)."""
    e = {"pid": 1, "tid": tid, "id": f"0x{tid}", "cat": "disabled-by-default-v8.cpu_profiler", "ph": "P"}
    morceaux = [{**e, "tid": 99, "name": "ProfileChunk", "ts": T + 1, "args": {"data": {"cpuProfile": {**({"nodes": noeuds} if k == 0 else {}), "samples": [x for x, _ in lot]}, "timeDeltas": [d for _, d in lot]}}} for k, lot in enumerate(lots)]
    morceaux[-1]["args"]["data"]["endTime"] = T + fin
    return [{"ph": "M", "pid": 1, "tid": tid, "ts": 0, "name": "thread_name", "args": {"name": nom}}, {**e, "name": "Profile", "ts": T, "args": {"data": {"startTime": T}}}, *morceaux]


def nomme(nom, debut, fin, tid=1):
    e = {"pid": 1, "tid": tid, "cat": "blink.user_timing", "name": nom, "id2": {"local": nom}, "args": {}}
    return [{**e, "ph": "b", "ts": T + debut}, {**e, "ph": "e", "ts": T + fin}]


# Le fil principal, 10 ms : image → physique → contacts → physique (récursion), image → dessin, puis au repos. Le worker : trier, 6 ms.
PRINCIPAL = [noeud(1, "(root)", fichier=""), noeud(2, "image", 1), noeud(3, "physique", 2, ligne=10), noeud(4, "contacts", 3, ligne=20), noeud(5, "physique", 4, ligne=10), noeud(6, "dessin", 2, "rendu.js"), noeud(7, "(idle)", 1, ""), noeud(8, "dessin", 1, "carte.js")]
EVENEMENTS = [*fil(1, "CrRendererMain", PRINCIPAL, [[(2, 0), (3, 1000), (4, 1000)], [(5, 2000), (6, 1000), (7, 2000), (8, 2000)]], 10_000),
              *fil(2, "DedicatedWorker thread", [noeud(1, "(root)", fichier=""), noeud(2, "trier", 1, "calcul.js")], [[(1, 0), (2, 2000)]], 8000),
              *nomme("Écran : Partie", 0, 7000), *nomme("tri", 2000, 8000, 2), {"ph": "b", "pid": 1, "tid": 1, "cat": "blink.user_timing", "name": "jamais finie", "id": "9", "ts": T + 5}]  # fmt: skip
PHYSIQUE = "physique app.js:10"


class AvecTrace(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ici = f"{tmp.name}/trace.json.gz"
        regler(self, STATE=tmp.name, LAB=True)

    def ecrire(self, dit):
        with gzip.open(self.ici, "wb") as f:
            f.write(dit if isinstance(dit, bytes) else json.dumps(dit).encode())
        return self.ici


class Lire(AvecTrace):
    def test_sous_toutes_ses_formes_et_par_petits_morceaux(self):
        formes = (EVENEMENTS, {"traceEvents": EVENEMENTS}, {"metadata": {"traceEvents": [1, {"a": "]"}]}, "x": 12, "traceEvents": EVENEMENTS, "après": {}})
        for forme in formes:
            self.ecrire(forme)
            for morceau in (1, 7, 1 << 20):
                with mock.patch.object(lire_trace, "MORCEAU", morceau):
                    lu = lire_trace.lire(self.ici)
                self.assertEqual([(f.titre, len(f.vus), f.heures[-1] - T) for f in lu["fils"]], [("Fil principal", 7, 9000), ("Worker", 2, 2000)])
                self.assertEqual((lu["debut"], lu["fin"], [x[0] for x in lu["nommes"]]), (T, T + 10_000, ["Écran : Partie", "tri"]))

    def test_abimee_elle_le_dit(self):
        entier = json.dumps({"traceEvents": EVENEMENTS}).encode()
        for n, dit in enumerate((b"", b"[", b"null", b"<html>", b'{"a": 1}', entier[:-1000], b'{"traceEvents": ' + b"[" * 100_000, b'{"traceEvents": [1, "x", null, {}]}', json.dumps([EVENEMENTS[1], {**EVENEMENTS[2], "args": 3}, *EVENEMENTS]).encode(),
                    json.dumps([EVENEMENTS[1], {**EVENEMENTS[2], "args": {"data": {"cpuProfile": {"nodes": [{"id": []}]}}}}]).encode())):  # fmt: skip
            with self.subTest(n):
                self.assertRaises(lire_trace.Illisible, lire_trace.lire, self.ecrire(dit))
        with open(self.ici, "wb") as f:
            f.write(gzip.compress(entier)[:-20])
        self.assertRaises(lire_trace.Illisible, lire_trace.lire, self.ici)
        self.ecrire(EVENEMENTS)
        with mock.patch.object(traces, "DEPLIEE", 500), mock.patch.object(lire_trace, "MORCEAU", 100):
            self.assertRaisesRegex(lire_trace.Illisible, "trop longue", lire_trace.lire, self.ici)


class Compter(AvecTrace):
    def setUp(self):
        super().setUp()
        self.lu = lire_trace.lire(self.ecrire(EVENEMENTS))

    def test_temps_propre_et_total_sans_compter_deux_fois_une_recursion(self):
        principal, worker = fonctions.vues(self.lu)
        self.assertEqual(principal.entete(), {"fil": "Fil principal", "duree": 10.0, "occupe": 8.0, "pas": 1.0})
        self.assertEqual({x["fonction"]: (x["propre"], x["total"]) for x in fonctions.lourdes(principal)},
                         {"image app.js:1": (1.0, 7.0), PHYSIQUE: (2.0, 4.0), "contacts app.js:20": (2.0, 3.0), "dessin rendu.js:1": (2.0, 2.0), "dessin carte.js:1": (1.0, 1.0)})
        self.assertEqual([x["fonction"] for x in fonctions.lourdes(principal, "total", 2)], ["image app.js:1", PHYSIQUE])
        self.assertEqual([x["fonction"] for x in fonctions.lourdes(principal, cherche="RENDU")], ["dessin rendu.js:1"])
        self.assertEqual(fonctions.lourdes(worker), [{"fonction": "trier calcul.js:1", "propre": 6.0, "total": 6.0, "part": 0.75, "part_total": 0.75}])

    def test_un_intervalle_coupe_les_echantillons_a_ses_bords(self):
        [vue] = fonctions.vues(self.lu, "principal", 0.0015, 0.0045)  # 0,5 ms de physique, 2 de contacts, 0,5 de physique dans contacts
        self.assertEqual({x["fonction"]: (x["propre"], x["total"]) for x in fonctions.lourdes(vue)}, {"image app.js:1": (0, 3.0), PHYSIQUE: (1.0, 3.0), "contacts app.js:20": (2.0, 2.5)})
        for de, a in ((1, 2), (0.005, 0.005), (0.006, 0.001)):
            self.assertRaisesRegex(RuntimeError, "intervalle est vide", fonctions.vues, self.lu, "", de, a)
        self.assertRaisesRegex(RuntimeError, "Fil principal, Worker", fonctions.vues, self.lu, "carte")

    def test_appelants_et_appeles_se_partagent_le_total(self):
        vues = fonctions.vues(self.lu)
        dit = fonctions.autour(vues[0], fonctions.trouver(vues, "physique"))
        temps = lambda lot: {x["fonction"]: x["temps"] for x in lot}  # noqa: E731
        self.assertEqual((dit["propre"], dit["total"]), (2.0, 4.0))
        self.assertEqual((temps(dit["appelants"]), temps(dit["appeles"])), ({"image app.js:1": 4.0}, {"contacts app.js:20": 2.0, fonctions.ELLE_MEME: 2.0}))
        self.assertEqual(temps(fonctions.autour(vues[0], "image app.js:1")["appelants"]), {fonctions.PERSONNE: 7.0})
        self.assertIsNone(fonctions.autour(vues[1], PHYSIQUE))

    def test_un_nom_a_moitie_dit_ou_qui_en_designe_deux(self):
        vues = fonctions.vues(self.lu)
        self.assertEqual([fonctions.trouver(vues, x) for x in (PHYSIQUE, "trier", "CONTA")], [PHYSIQUE, "trier calcul.js:1", "contacts app.js:20"])
        with self.assertRaisesRegex(RuntimeError, "2 fonctions répondent") as vu:
            fonctions.trouver(vues, "dessin")
        self.assertIn("dessin rendu.js:1", str(vu.exception))
        self.assertRaisesRegex(RuntimeError, "aucune fonction", fonctions.trouver, vues, "rien")

    def test_ce_que_l_app_a_nomme_donne_un_intervalle(self):
        self.assertEqual(fonctions.nommes(self.lu, cherche="TRI"), [{"nom": "tri", "de": 0.002, "a": 0.008, "duree": 6.0, "fil": "Worker"}])
        self.assertEqual([x["nom"] for x in fonctions.nommes(self.lu, de=0.0075)], ["tri"])
        self.assertEqual([x["nom"] for x in fonctions.nommes(self.lu, combien=1)], ["Écran : Partie"])


class Commande(AvecTrace):
    def setUp(self):
        super().setUp()
        brut = traces.neuf()
        with open(brut, "w", encoding="utf-8") as f:
            json.dump(EVENEMENTS, f)
        self.ident = traces.ranger(brut, "essai", "import")["id"]

    def atboard(self, *argv):
        sortie = io.StringIO()
        with contextlib.redirect_stdout(sortie), contextlib.redirect_stderr(sortie):
            code = commande.cmd_lab(["trace", *argv])
        return code, sortie.getvalue()

    def test_les_trois_questions_d_un_agent(self):
        code, dit = self.atboard("fonctions", "--tri", "total", "--nombre", "2", "--json")
        vu = json.loads(dit)
        self.assertEqual((code, vu["trace"], [f["fil"] for f in vu["fils"]], len(vu["fils"][0]["fonctions"])), (0, self.ident, ["Fil principal", "Worker"], 2))
        code, dit = self.atboard("fonctions", "--fil", "worker", "--de", "0.002", "--a", "0.004")
        self.assertEqual((code, "trier calcul.js:1" in dit, "physique" in dit, "de 0.002 à 0.004 s" in dit), (0, True, False, True), dit)
        code, dit = self.atboard("appels", "physique", self.ident, "--json")
        self.assertEqual((code, json.loads(dit)["fonction"], json.loads(dit)["fils"][0]["appelants"][0]["fonction"]), (0, PHYSIQUE, "image app.js:1"))
        self.assertIn("Appelée par :", self.atboard("appels", "physique")[1])
        self.assertEqual([x["nom"] for x in json.loads(self.atboard("nommes", "--json")[1])["nommes"]], ["Écran : Partie", "tri"])

    def test_un_refus_se_lit(self):
        for argv, mot in ((("appels", "dessin"), "2 fonctions répondent"), (("fonctions", "20200101-000000-aaaa"), "aucune trace"), (("fonctions", "--de", "9"), "intervalle est vide")):
            code, dit = self.atboard(*argv)
            self.assertEqual((code != 0, mot in dit), (True, True), dit)

    def test_rien_de_la_trace_ne_sort_de_sa_ligne(self):
        piege = [noeud(1, "(root)", fichier=""), noeud(2, "a\nb\x1b[31m", 1)]
        with gzip.open(traces.chemin(self.ident), "wb") as f:
            f.write(json.dumps([*fil(1, "CrRendererMain", piege, [[(2, 0)]], 1000), *nomme("x\ny\x1b", 0, 500)]).encode())
        for argv in (("fonctions",), ("nommes",)):
            dit = self.atboard(*argv)[1]
            self.assertNotIn("\x1b", dit)
            self.assertNotIn("\nb", dit)
            self.assertNotIn("\ny", dit)


if __name__ == "__main__":
    unittest.main()
