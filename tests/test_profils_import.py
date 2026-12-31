"""Un profil enregistré ailleurs, et ceux que donnent les outils de la machine : des fichiers fabriqués ici, un faux `perf`, un vrai Node s'il y en a un.

    python3 -m unittest tests.test_profils_import
"""

import gzip
import json
import os
import stat
import unittest
from unittest import mock

from atboard.lab import classer, importer, profiler, profils, programme
from atboard.lab.noms import NON_ATTRIBUE, REPOS
from atboard.socle import commun, reglages
from tests import NODE
from tests.test_lab import AvecLab


def cadre(nom, url="", ligne=0):
    return {"functionName": nom, "url": url, "lineNumber": ligne, "columnNumber": 0, "scriptId": "1"}


NOEUDS = [{"id": 1, "callFrame": cadre("(root)"), "children": [2, 5, 6, 7]}, {"id": 2, "callFrame": cadre("image", "https://example.org/a.js?jeton=SECRET", 9), "children": [3, 4]},
          {"id": 3, "callFrame": cadre("physique", "https://example.org/b.js", 0)}, {"id": 4, "callFrame": cadre("", "https://example.org/a.js", 40)}, {"id": 5, "callFrame": cadre("(idle)")},
          {"id": 6, "callFrame": cadre("(program)")}, {"id": 7, "callFrame": cadre("(garbage collector)")}]  # fmt: skip
CPU = {"nodes": NOEUDS, "startTime": 1000, "endTime": 11000, "samples": [3, 3, 4, 5, 2, 7], "timeDeltas": [1000, 1000, 2000, 1000, 3000, 1000]}
CPU_VOULU = {"physique": 3000, "(anonyme, ligne 41)": 1000, "image": 1000, "(ramasse-miettes)": 1000, REPOS: 3000, NON_ATTRIBUE: 1000}


def firefox(nouveau):
    """Le même enregistrement dans l'ancien format (tables par fil) et dans le nouveau (tables communes, drapeaux) : image > physique, et de l'attente."""
    mots = ["image", "physique", "poll", "https://example.org/a.js?jeton=SECRET", "libc.so.6", "GeckoMain"]
    meta = {"interval": 1, "preprocessedProfileVersion": 79 if nouveau else 40, "categories": [{"name": "JavaScript"}, {"name": "Idle"}]}
    fil = {"name": "GeckoMain", "isMainThread": True, "samples": {"length": 4, "stack": [1, 1, 2, None], "weight": None, "weightType": "samples"}}
    ressources = {"length": 1, "name": [4], "type": [1]}
    if nouveau:
        fil["samples"]["timeDeltas"] = [100, 1, 1, 2]
        tables = {"stackTable": {"length": 3, "frame": [0, 1, 2], "prefixOffset": [0, 1, 0]}, "frameTable": {"flags": [4, 0, 4], "func": [0, 1, 2], "category": [0, 0, 1]}, "resourceTable": ressources,
                  "funcTable": {"flags": [1 | 8 | 16, 1 | 8, 4], "name": [0, 1, 2], "source": [0, 0, 0], "resource": [0, 0, 0], "lineNumber": [10, 0, 0]}, "sources": {"filename": [3]}, "stringArray": mots}  # fmt: skip
        return {"meta": meta, "shared": tables, "threads": [fil]}
    fil["samples"]["time"] = [100, 101, 102, 104]
    fil.update(stackTable={"length": 3, "frame": [0, 1, 2], "prefix": [None, 0, None]}, frameTable={"func": [0, 1, 2], "category": [0, None, 1]}, resourceTable=ressources, stringArray=mots,
               funcTable={"name": [0, 1, 2], "fileName": [3, 3, None], "resource": [-1, -1, 0], "lineNumber": [10, None, None], "isJS": [True, True, False]})  # fmt: skip
    return {"meta": meta, "threads": [fil]}


PERF = """\
# captured on: hier
atelier fil 1/11  100.000000:   10101010 cpu-clock:pppH:
\t    55d0c0de cogner+0x12 (/home/SECRET/projet/atelier)
\t    55d0c0df image (/home/SECRET/projet/atelier)

atelier fil 1/11  100.500000:   10101010 cpu-clock:pppH:
\t    55d0c0df image (/home/SECRET/projet/atelier)

atelier fil 1/12  101.000000:   10101010 cpu-clock:pppH:
\tffffffff81 schedule ([kernel.kallsyms])
\t    7f00aa11 [unknown] (/usr/lib/x86_64-linux-gnu/libc.so.6)

"""


class Fichier(AvecLab):
    def ecrire(self, contenu, nom="profil", serre=False):
        octets = contenu if isinstance(contenu, bytes) else (contenu if isinstance(contenu, str) else json.dumps(contenu)).encode()
        with open(f"{self.etat}/{nom}", "wb") as f:
            f.write(gzip.compress(octets) if serre else octets)
        return f.name

    def lire(self, contenu, **k):
        return importer.lire(self.ecrire(contenu, **k))

    def vu(self, piste):
        """{nom: propre} d'une piste lue, « non attribué » compris."""
        [(a, _, _)] = piste.passages
        dits = {NON_ATTRIBUE: a.propre[0]} if a.propre[0] else {}
        for n, v in zip(a.noms[1:], a.propre[1:], strict=True):
            if v:
                dits[n.nom] = dits.get(n.nom, 0) + v
        return dits


class Formats(Fichier):
    def test_cpuprofile(self):
        for serre in (False, True):
            lu = self.lire(CPU, serre=serre)
            [p] = lu.pistes
            self.assertEqual((lu.origine, self.vu(p), p.passages[0][1]), ("chrome", CPU_VOULU, 10_000))
        self.assertIn(("image", "", "a.js", 10, ""), p.passages[0][0].noms)
        comptes = {**CPU, "samples": None, "timeDeltas": None, "nodes": [{**n, "hitCount": h} for n, h in zip(NOEUDS, (0, 1, 3, 1, 4, 0, 1), strict=True)]}
        self.assertEqual(self.vu(self.lire(comptes).pistes[0]), {"image": 1000, "physique": 3000, "(anonyme, ligne 41)": 1000, REPOS: 4000, "(ramasse-miettes)": 1000})

    def test_trace_de_chrome(self):
        """Les morceaux d'un même fil se rassemblent ; un nœud y dit son parent."""
        parents = {2: 1, 3: 2, 4: 2, 5: 1, 6: 1, 7: 1}
        noeuds = [{"id": n["id"], "callFrame": n["callFrame"], **({"parent": parents[n["id"]]} if n["id"] in parents else {})} for n in NOEUDS]
        morceau = lambda a, b, noeuds, **plus: {"ph": "P", "name": "ProfileChunk", "pid": 1, "tid": 9, "id": "0x1", "ts": 5, "args": {"data": {"cpuProfile": {"nodes": noeuds, "samples": CPU["samples"][a:b]}, "timeDeltas": CPU["timeDeltas"][a:b], **plus}}}  # noqa: E731
        evenements = [{"ph": "M", "name": "thread_name", "pid": 1, "tid": 2, "args": {"name": "CrRendererMain"}},
                      {"ph": "P", "name": "Profile", "pid": 1, "tid": 2, "id": "0x1", "ts": 1000, "args": {"data": {"startTime": 1000}}}, morceau(0, 3, noeuds[:4]), morceau(3, 6, noeuds[4:], endTime=11000)]  # fmt: skip
        for contenu in (evenements, {"traceEvents": evenements, "metadata": {}}):
            [p] = self.lire(contenu).pistes
            self.assertEqual((p.id, p.titre, self.vu(p)), ("fil", "Fil principal", CPU_VOULU))

    def test_trace_sans_javascript(self):
        x = lambda nom, ts, dur, tid=1: {"ph": "X", "name": nom, "cat": "moteur,autre", "pid": 1, "tid": tid, "ts": ts, "dur": dur}  # noqa: E731
        lu = self.lire([x("image", 100, 100), x("physique", 110, 40), {"ph": "B", "name": "son", "pid": 1, "tid": 2, "ts": 120}, {"ph": "E", "pid": 1, "tid": 2, "ts": 150}, {"ph": "i", "name": "z", "ts": 1, "pid": 1, "tid": 1}])
        self.assertEqual([(self.vu(p), p.passages[0][1]) for p in lu.pistes], [({"image": 60, "physique": 40}, 100), ({"son": 30, NON_ATTRIBUE: 70}, 100)])  # deux fils : chacun son temps écoulé

    def test_firefox_ancien_et_nouveau(self):
        for nouveau in (False, True):
            lu = self.lire(firefox(nouveau), serre=nouveau)
            [p] = lu.pistes
            self.assertEqual((lu.origine, p.titre, self.vu(p)), ("firefox", "Fil principal", {"physique": 2000, REPOS: 2000, NON_ATTRIBUE: 1000}), nouveau)
            self.assertIn(("image", "", "a.js", 10, ""), p.passages[0][0].noms)
        with self.assertRaisesRegex(importer.Illisible, "profiler.firefox.com"):
            self.lire({"meta": {"version": 30}, "threads": []})

    def test_piles_repliees(self):
        [p] = (lu := self.lire("main;image;physique 30\nmain;image 10\n\nmain (a.py:3);trier (/home/SECRET/b.py:12) 60\n")).pistes
        self.assertEqual((lu.origine, p.unite, self.vu(p)), ("piles", profils.ECHANTILLONS, {"physique": 30, "image": 10, "trier": 60}))
        self.assertIn(("trier", "", "b.py", 12, ""), p.passages[0][0].noms)

    def test_perf(self):
        lu = self.lire(PERF)
        self.assertEqual([(p.titre, self.vu(p), p.passages[0][1]) for p in lu.pistes],
                         [("atelier fil", {"cogner": 10101, "image": 10101, REPOS: 979798}, 1_000_000), ("atelier fil 2", {"schedule": 10101, REPOS: 989899}, 1_000_000)])  # fmt: skip
        self.assertEqual({n.bibliotheque for p in lu.pistes for n in p.passages[0][0].noms[1:]}, {"", "noyau", "libc"})
        compte = self.lire(PERF.replace("cpu-clock:pppH", "cycles"))  # des cycles ne sont pas du temps : des échantillons, comptés
        self.assertEqual((compte.pistes[0].unite, self.vu(compte.pistes[0])), (profils.ECHANTILLONS, {"cogner": 1, "image": 1}))

    def test_rien_de_ce_qui_designe_quelqu_un_n_est_garde(self):
        for contenu in (CPU, firefox(True), firefox(False), PERF, "a (/home/SECRET/x.py:1);b 5"):
            p = importer.importer(self.ecrire(contenu), note="/home/SECRET/trace.json")
            self.assertNotIn("SECRET", json.dumps(p))
            for piste in p["pistes"]:
                self.assertAlmostEqual(sum(x["part"] for x in [*classer.reste(p, piste), *classer.postes(p, piste)]), 1)


class Refus(Fichier):
    def test_un_fichier_abime_ou_hostile_se_refuse_en_clair(self):
        rond = {**CPU, "nodes": [{"id": 1, "callFrame": cadre("a"), "children": [2]}, {"id": 2, "callFrame": cadre("b"), "children": [1]}], "samples": [2], "timeDeltas": [5]}
        self.assertEqual(sum(self.vu(self.lire(rond).pistes[0]).values()), 10_000)  # des nœuds en rond : lus, sans tourner sans fin
        for contenu in ("", "bonjour", "{", "[]", "{}", "[1, 2]", "[" * 200_000, b"\x1f\x8bxx", b"\x00" * 50, {"nodes": 3, "startTime": 1}, {"nodes": [], "startTime": 0, "endTime": 5}, {**CPU, "timeDeltas": ["x"] * 6}, {**CPU, "timeDeltas": [1e300] * 6},
                        {**CPU, "endTime": 1e40}, {**CPU, "nodes": [{"id": 1}]}, {"traceEvents": [{"ph": "X", "ts": 1, "dur": -5, "name": "a", "pid": 1, "tid": 1}]}, {"meta": {"preprocessedProfileVersion": 1}, "threads": [{"samples": {"stack": [0]}}]}, "a;b 1e400", "a;b -5"):  # fmt: skip
            with self.assertRaises(importer.Illisible, msg=str(contenu)[:60]):
                self.lire(contenu)

    def test_les_bornes(self):
        with mock.patch.object(importer, "OCTETS_LUS", 1000), self.assertRaisesRegex(importer.Illisible, "Mo une fois décompressé"):
            self.lire(b"a;b 1\n" * 100_000, serre=True)  # une archive qui gonfle
        with self.assertRaisesRegex(importer.Illisible, "ne se lit pas"):
            importer.lire(f"{self.etat}/absent")
        [p] = self.lire("\n".join(f"f{k};g{k % 7};{'h;' * (0 if k % 100 else 300)}i{k};j{k};k{k} 3" for k in range(9000))).pistes
        rangee = profils.construire("x", "x", {}, pistes=[p], absents=[], conditions={}, quand=1)
        [q] = rangee["pistes"]
        self.assertLessEqual((len(rangee["noms"]), len(q["parents"])), (profils.NOMS + 1, 2 * profils.NOEUDS + 2))
        self.assertEqual(sum(q["propre"][0]), 27_000)

    def test_beaucoup_de_fils(self):
        x = [{"ph": "X", "name": "f", "pid": 1, "tid": k, "ts": 0, "dur": 100 + k} for k in range(40)]
        pistes = self.lire(x).pistes
        self.assertEqual((len(pistes), pistes[-1].cumule, pistes[-1].titre), (profils.FILS, True, "Les 29 autres fils, réunis"))
        self.assertEqual(sum(p.passages[0][0].somme() - p.passages[0][0].propre[0] for p in pistes), sum(100 + k for k in range(40)))


FAUX_PERF = """#!/bin/sh
sortie=""; prec=""
for x in "$@"; do [ "$prec" = "-o" ] && sortie="$x"; prec="$x"; done
case "$1" in
  record) %s : > "$sortie"; while [ "$1" != "--" ]; do shift; done; shift; exec "$@" ;;
  script) cat "%s" ;;
esac
"""


class Machine(Fichier):
    """Les programmes de la machine, avec un `perf` de papier : le vrai n'est pas partout."""

    def setUp(self):
        super().setUp()
        self.regler(LAB_CIBLES={"tri": {"genre": "commande", "commande": ["true"]}, "essai": {"genre": "processus", "motif": "x"}}, MAIN=self.etat)
        os.makedirs(f"{self.etat}/bin")

    def perf(self, refus=""):
        chemin = f"{self.etat}/bin/perf"
        commun.ecrire(chemin, FAUX_PERF % (refus, self.ecrire(PERF, "script.txt")))
        os.chmod(chemin, stat.S_IRWXU)
        return mock.patch.object(profiler, "_perf", lambda: chemin)

    def faire(self, cible, **protocole):
        cible, scenario = programme.cibles.choisir(cible)
        return programme.mesurer(cible, scenario, {"chauffe": 0, "duree": 1, "passages": 1, **protocole}, faire=profiler.faire)

    def processus(self):
        return mock.patch.object(profiler.sources, "ouvrir", lambda cible: mock.Mock(pids=lambda: [os.getpid()]))

    def test_une_commande_par_perf(self):
        with self.perf():
            p = self.faire("tri", passages=2)
        self.assertEqual([x["titre"] for x in p["pistes"]], ["atelier fil", "atelier fil 2"])
        self.assertEqual((len(p["pistes"][0]["durees"]), p["pistes"][0]["ressource"], p["cout"]["unite"]), (2, "processeur", "% de temps en plus pour la commande"))

    def test_des_processus_par_perf_et_par_le_noyau(self):
        with self.perf(), self.processus():
            p = self.faire("essai")
        self.assertEqual([x["id"] for x in p["pistes"]], ["fils:atelier fil", "fils:atelier fil 2", "programmes", "memoire"])
        self.assertEqual({x["nom"]: x["propre"] for x in classer.reste(p, p["pistes"][0])}, {REPOS: 979_798})
        self.assertEqual(programme.constater()["profil_rendu"], p["id"])

    def test_perf_absent_ou_refuse_se_dit(self):
        for perf, mot in ((mock.patch.object(profiler, "_perf", lambda: ""), "n'est pas sur cette machine"), (self.perf('echo "Access to performance monitoring is limited" >&2; exit 255;'), "is limited")):
            with perf, self.processus():
                p = self.faire("essai")
            self.assertEqual([x["id"] for x in p["pistes"]], ["programmes", "memoire"])
            self.assertIn(mot, p["absents"][0]["raison"])
        with mock.patch.object(profiler, "_perf", lambda: ""), self.assertRaisesRegex(RuntimeError, "importer"):
            self.faire("tri")

    @unittest.skipUnless(NODE, "Node absent")
    def test_une_commande_de_node(self):
        self.ecrire("function occuper(ms) { const fin = Date.now() + ms; let n = 0; while (Date.now() < fin) n += Math.sqrt(n + 1); return n; }\noccuper(150);\n", "tri.js")
        self.regler(LAB_CIBLES={"tri": {"genre": "commande", "commande": [NODE, "tri.js"]}})
        p = self.faire("tri")
        [piste] = p["pistes"]
        [premier, *_] = classer.postes(p, piste)
        self.assertEqual((piste["titre"], premier["nom"], premier["fichier"]), ("Node", "occuper", "tri.js"))
        self.assertGreater(premier["propre"], 50_000)


class Terminal(Fichier):
    def test_importer_lire_comparer(self):
        code, sortie, _ = self.lancer("profil", "importer", self.ecrire("a;b 30\na;c 10\n"), "--etiquette", "avant")
        self.assertEqual(code, 0)
        self.assertLess(sortie.index("75\u00a0%"), sortie.index("25\u00a0%"))
        dit = json.loads(self.lancer("profil", "voir", "--json", "--tri", "total", "--nombre", "1")[1])
        self.assertEqual(next(iter(dit)), "classement")  # le classement en tête
        self.assertEqual(([x["nom"] for x in dit["classement"][0]["postes"]], dit["classement"][0]["autres"]), (["a"], 2))
        self.lancer("profil", "importer", self.ecrire("a;b 10\na;c 30\n"))
        code, sortie, _ = self.lancer("profil", "comparer")
        self.assertEqual((code, "sans avis" in sortie), (0, True))  # un seul passage chacun : l'écart, pas de verdict
        code, sortie, _ = self.lancer("profil", "comparer", "--json")
        self.assertEqual({x["nom"]: round(x["ecart"], 2) for x in json.loads(sortie)["pistes"][0]["lignes"]}, {"a": 0, "b": -0.5, "c": 0.5})
        self.assertEqual(self.lancer("profil", "liste")[1].count("\n"), 2)
        self.assertRegex(self.lancer("profil", "voir", "--arbre")[1], r"%  a\n.*%    c\n.*%    b\n")
        self.assertEqual(self.lancer("profil", "effacer", "dernier")[0], 0)
        self.assertEqual(self.lancer("profil", "comparer")[0], 1)

    def test_ce_qui_ne_va_pas_se_dit(self):
        self.lancer("profil", "importer", self.ecrire("a;b 1\n"))
        for argv, code in ((("profil", "inconnue"), 1), (("profil", "voir", "--piste", "gpu"), 1), (("profil", "voir", "2099"), 1), (("profil", "importer", self.ecrire("rien", "x")), 1), (("profil", "app", "--json"), 3)):
            vu, sortie, erreurs = self.lancer(*argv)
            self.assertEqual((vu, bool(sortie or erreurs)), (code, True), argv)
        with self.assertRaises(SystemExit) as sorti:
            self.lancer("profil", "voir", "--par", "couleur")
        self.assertEqual(sorti.exception.code, 2)

    def test_deux_profils_qui_ne_se_comparent_pas(self):
        self.lancer("profil", "importer", self.ecrire("a;b 1\n"))
        self.lancer("profil", "importer", self.ecrire(CPU))
        un, deux = [p["id"] for p in profils.liste()]
        code, sortie, _ = self.lancer("profil", "comparer", deux, un)
        self.assertEqual((code, "ne se comparent pas" in sortie), (6, True))

    def test_les_reglages_ne_changent_pas(self):
        self.assertFalse(any("profil" in x.lower() for x in dir(reglages) if x.startswith("LAB")))


if __name__ == "__main__":
    unittest.main()
