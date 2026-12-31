"""Ce que touche une PR (atboard/impact/) : les imports lus, où ils mènent, l'index d'un commit, la portée d'un changement, le calcul à côté.

    python3 -m unittest tests.test_impact
"""

import hashlib
import json
import random
import re
import time
import unittest
from unittest import mock

from atboard.impact import calcul, graphe, imports, lieux, paquets, portee, resoudre
from atboard.memoire import arbre
from atboard.socle import cache, commun, modules
from tests import lire
from tests.test_notes import Depot

IMPORT, PROJET, ENTREE, PAQUET, NOM, MANIFESTE = lieux.IMPORT, lieux.PROJET, lieux.ENTREE, lieux.PAQUET, lieux.NOM, lieux.MANIFESTE


def cites(chemin, texte):
    return imports.lire(chemin, texte.encode()).cites


class Imports(unittest.TestCase):
    def test_python(self):
        texte = '''import os, a.b as c
from .voisin import (un, deux as d,  # une remarque
    trois)
from .. import haut
from a import *
"""
import dans_un_texte
"""
x = "import dans_une_chaine"
# import en_remarque
if x:
    import plus_loin; from b.c import e
'''
        vus = dict(cites("a.py", texte))
        self.assertEqual(vus, {"os": (), "a.b": (), ".voisin": ("un", "deux", "trois"), "..": ("haut",), "a": ("*",), "plus_loin": (), "b.c": ("e",)})

    def test_javascript(self):
        texte = """import a, { b } from './a';
import './effet.css';
import type { T } from "../types";
export * from './tout';
export { x } from './x';
const c = require('./c'), d = () => import('./d');
// import x from './remarque';
/* import x from './bloc'; */
const s = "import x from './chaine'", g = `import x from './gabarit' ${s}`;
"""
        self.assertEqual(set(cites("a.ts", texte)), {"./a", "./effet.css", "../types", "./tout", "./x", "./c", "./d"})
        self.assertEqual(set(cites("a.vue", "<template><p>import x from './non'</p></template>\n<script setup>\nimport y from './oui'\n</script>")), {"./oui"})

    def test_un_langage_non_lu_se_dit(self):
        for chemin, langue in (("a.go", "Go"), ("a.php", "PHP")):
            self.assertEqual(imports.langue(chemin), (langue, False))
        self.assertEqual(imports.langue("LISEZMOI.md")[0], "")
        self.assertTrue(imports.lire("a.py", b"import importlib\nimportlib.import_module(nom)\n").calcule)
        self.assertEqual(imports.lire("outil", b"#!/usr/bin/env python3\nimport a\n").cites, (("a", ()),))

    def test_un_texte_fait_pour_couter_cher_se_lit_d_un_trait(self):
        longs = ["import " * 40000, "from " * 50000, "'" * 250000, "`${" * 80000, "/*" * 120000, "import{" * 35000, "import a," * 28000, "(" * 250000, "\\" * 250000, "from a import (" * 17000, '"""' * 80000]
        debut = time.process_time()
        for texte in longs:
            for chemin in ("a.py", "a.ts", "a.vue"):
                imports.lire(chemin, texte.encode())
        self.assertLess(time.process_time() - debut, 15)  # deux secondes d'ordinaire ; des minutes, si une forme revenait sur ses pas
        for octets in (b"\xff\xfe\x00import a", b"", b"\0" * 1000):
            imports.lire("a.py", octets)


def carte(chemins, tsconfigs=None, **manifestes):
    """Une carte de ces chemins ; `manifestes` : {dossier (« __ » pour « / »): (genre, nom, entrees)}."""
    siens = [paquets.Paquet(d.replace("__", "/"), genre, nom, f"{d}/m", frozenset(), entrees) for d, (genre, nom, entrees) in manifestes.items()]
    c = resoudre.Carte(dict.fromkeys(chemins.split(), ""), siens, {})
    c.tsconfigs = resoudre.raccourcis(tsconfigs or {}, c.nommes)
    return c


class Resolution(unittest.TestCase):
    def python(self, c, de, module, *noms):
        return list(c.liens(de, imports.Lu("Python", True, ((module, noms),))))

    def js(self, c, de, cite):
        return list(c.liens(de, imports.Lu("TypeScript", True, (cite,))))

    def test_python(self):
        c = carte("app/__init__.py app/a.py app/b.py app/sous/__init__.py app/sous/c.py src/lib/__init__.py src/lib/d.py scripts/un.py scripts/deux.py services/api/pyproject.toml services/api/coeur/__init__.py services/api/coeur/e.py services/api/tests/test_e.py ailleurs/loin/seul/__init__.py json.py", services__api=(paquets.PIP, "api", {}))
        for de, module, noms, attendu in (
            ("app/a.py", ".", ("b",), [(IMPORT, "app/b.py")]), ("app/a.py", ".b", ("x",), [(IMPORT, "app/b.py")]), ("app/a.py", "app.sous.c", (), [(IMPORT, "app/sous/c.py")]),
            ("app/a.py", "app.sous", ("c", "autre"), [(IMPORT, "app/sous/c.py"), (IMPORT, "app/sous/__init__.py")]), ("app/sous/c.py", "..", ("a",), [(IMPORT, "app/a.py")]),
            ("app/a.py", "lib", ("d",), [(IMPORT, "src/lib/d.py")]), ("scripts/un.py", "deux", (), [(IMPORT, "scripts/deux.py")]),
            ("services/api/tests/test_e.py", "coeur.e", ("x",), [(IMPORT, "services/api/coeur/e.py")]), ("app/a.py", "seul", (), [(NOM, "ailleurs/loin/seul/__init__.py")]),
            ("services/api/tests/test_e.py", "json", (), []), ("app/a.py", "requests", ("get",), []), ("app/a.py", "....", ("etc",), []), ("app/a.py", "app.a", (), []),
        ):  # fmt: skip
            with self.subTest(de=de, module=module):
                self.assertEqual(self.python(c, de, module, *noms), attendu)

    def test_javascript(self):
        c = carte("web/src/a.ts web/src/b.tsx web/src/ui/index.ts web/src/logo.svg web/src/c.js",)
        for cite, attendu in (("./b", "web/src/b.tsx"), ("./b.js", "web/src/b.tsx"), ("./ui", "web/src/ui/index.ts"), ("./logo.svg?raw", "web/src/logo.svg"), ("../src/c", "web/src/c.js"), ("./absent", None),
                              ("../../../etc/passwd", None), ("react", None), ("", None), (".", None), ("//x", None), ("./\0", None)):  # fmt: skip
            with self.subTest(cite=cite):
                self.assertEqual(self.js(c, "web/src/a.ts", cite), [(IMPORT, attendu)] if attendu else [])

    def test_un_paquet_du_depot(self):
        c = carte("p/ui/package.json p/ui/src/index.ts p/ui/src/bouton.ts p/outils/index.js p/outils/date.js p/vide/lib.go p/clos/package.json p/clos/src/x.ts app/a.ts",
                  p__ui=(paquets.NPM, "@x/ui", {"main": "dist/index.js", "exports": {".": "./dist/index.js", "./*": "./dist/*.js"}}), p__outils=(paquets.NPM, "outils", {"main": "index.js"}),
                  p__vide=(paquets.NPM, "vide", {}), p__clos=(paquets.NPM, "clos", {"imports": {"#x": "./src/x.ts"}}))  # fmt: skip
        for cite, attendu in (("@x/ui", (ENTREE, "p/ui/src/index.ts")), ("@x/ui/bouton", (ENTREE, "p/ui/src/bouton.ts")), ("outils", (IMPORT, "p/outils/index.js")), ("outils/date", (IMPORT, "p/outils/date.js")), ("vide", (PAQUET, "p/vide/"))):
            with self.subTest(cite=cite):
                self.assertEqual(self.js(c, "app/a.ts", cite), [attendu])
        self.assertEqual(self.js(c, "p/clos/src/y.ts", "#x"), [(IMPORT, "p/clos/src/x.ts")])

    def test_les_raccourcis_d_un_tsconfig(self):
        c = carte("web/src/lib/a.ts web/src/x.ts autre/src/lib/b.ts autre/package.json", {"base.json": ((), ".", {"@lib/*": ["web/src/lib/*"]}), "web/tsconfig.json": (("../base.json",), None, {})}, autre=(paquets.NPM, "autre", {}))
        self.assertEqual(self.js(c, "web/src/x.ts", "@lib/a"), [(IMPORT, "web/src/lib/a.ts")])
        self.assertEqual(self.js(c, "autre/src/y.ts", "@/lib/b"), [(NOM, "autre/src/lib/b.ts")])  # un usage, que rien ne dit : supposé
        boucle = {"a/tsconfig.json": (("./tsconfig.json",), None, {})}
        self.assertEqual(resoudre.raccourcis(boucle, {}), {})


class FauxGit:
    """Des commits en mémoire, sous les fonctions que l'index demande à memoire/arbre.py."""

    def __init__(self, test):
        self.commits, self.objets, self.lus = {}, {}, []
        for cible, nom, valeur in (
            (arbre, "fichiers", self.fichiers), (arbre, "tailles", lambda blobs: {b: len(self.objets[b]) for b in blobs}), (arbre, "lire", self.lire),
            (graphe, "_lus", cache.Recents(50000)), (graphe, "_gardes", {}), (modules, "_charges", True), (commun, "dire", lambda *_: None),
        ):  # fmt: skip
            patch = mock.patch.object(cible, nom, valeur)
            patch.start()
            test.addCleanup(patch.stop)

    def commit(self, nom, fichiers):
        self.commits[nom] = {}
        for chemin, texte in fichiers.items():
            blob = hashlib.sha1(texte.encode()).hexdigest()
            self.objets[blob] = texte.encode()
            self.commits[nom][chemin] = blob
        return nom

    def fichiers(self, commit):
        siens = self.commits[commit]
        presents = set(siens) | {"/".join(c.split("/")[:n]) for c in siens for n in range(1, c.count("/") + 1)}
        return [arbre.Fichier(c, b) for c, b in siens.items()], presents

    def lire(self, blobs):
        self.lus += blobs
        return {b: self.objets[b] for b in blobs}


PROJET_INVENTE = {
    "package.json": '{"name": "tout", "workspaces": ["paquets/*"]}',
    "paquets/ui/package.json": '{"name": "@x/ui", "main": "dist/index.js"}', "paquets/ui/src/index.ts": "export * from './bouton';\n", "paquets/ui/src/bouton.ts": "export const b = 1;\n",
    "paquets/ui/src/bouton.test.ts": "import { b } from './bouton';\n",
    "paquets/site/package.json": '{"name": "site", "dependencies": {"@x/ui": "*"}}', "paquets/site/src/page.ts": "import { b } from '@x/ui';\n",
    "paquets/outil/package.json": '{"name": "outil", "dependencies": {"site": "*"}}', "paquets/outil/lire.go": "package outil\n",
    "api/__init__.py": "", "api/base.py": "x = 1\n", "api/routes.py": "from api.base import x\n", "tests/test_routes.py": "from api import routes\n",
    "taches/nuit.py": "from api.routes import x\n", "seul/a.py": "y = 2\n", "LISEZMOI.md": "# Mon projet\n",
}  # fmt: skip


class AvecIndex(unittest.TestCase):
    """De quoi indexer un projet inventé, sans dépôt."""

    def setUp(self):
        self.git = FauxGit(self)

    def index(self, fichiers=PROJET_INVENTE, avant=None, nom="c"):
        return graphe.Index(self.git.commit(nom, fichiers), avant)

    def mesurer(self, *chemins, index=None, geste=portee.CHANGE):
        return portee.mesurer(index or self.index(), "base", dict.fromkeys(chemins, geste))


class IndexEtPortee(AvecIndex):
    def test_un_composant_est_un_paquet_sinon_un_dossier(self):
        i = self.index()
        self.assertEqual([i.composant(c) for c in ("paquets/ui/src/bouton.ts", "api/base.py", "LISEZMOI.md", "paquets/ui/")], ["paquets/ui", "api", "", "paquets/ui"])

    def test_sans_paquet_le_dossier_ou_le_code_se_partage(self):
        i = self.index({
            "pyproject.toml": '[project]\nname = "tout"\n', "outil/__init__.py": "", "outil/ventes/a.py": "", "outil/ventes/fin/b.py": "", "outil/stock/c.py": "", "outil/tests/test_a.py": "", "outil/notes.md": "",
            "src/main/java/org/x/un/A.java": "", "src/main/java/org/x/deux/B.java": "", "src/test/java/org/x/un/ATest.java": "", "src/main/logo.svg": "", "tests/unite/t.py": "", "tests/ecran/t.py": "",
            "page/js/a.js": "", "page/index.html": "", "melange/ui/package.json": '{"name": "ui"}', "melange/ui/a.js": "", "melange/autre/b.js": "", **{f"miettes/m{n}/x.py": "" for n in range(60)},
        })  # fmt: skip
        vus = {c: i.composant(c) for c in i.fichiers}
        self.assertEqual([vus[c] for c in ("outil/ventes/a.py", "outil/ventes/fin/b.py", "outil/stock/c.py", "outil/__init__.py", "outil/tests/test_a.py", "outil/notes.md")], ["outil/ventes"] * 2 + ["outil/stock"] + ["outil"] * 3)
        self.assertEqual([vus[c] for c in ("src/main/java/org/x/un/A.java", "src/main/java/org/x/deux/B.java", "src/main/logo.svg", "src/test/java/org/x/un/ATest.java")], ["src/main/java/org/x/un", "src/main/java/org/x/deux", "src", "src"])
        self.assertEqual({vus[c] for c in vus if c.startswith(("tests/", "page/", "miettes/"))}, {"tests", "page", "miettes"})  # de test, d'un seul tenant, en miettes
        self.assertEqual((vus["melange/ui/a.js"], vus["melange/autre/b.js"], vus["pyproject.toml"]), ("melange/ui", "melange", ""))  # ses paquets le découpent déjà
        self.assertEqual((i.ou("outil/ventes"), i.paquet("outil/ventes")), ("outil/ventes", ""))

    def test_direct_par_dependance_et_les_tests(self):
        vu = self.mesurer("api/base.py")
        self.assertEqual(([x["nom"] for x in vu["directs"]], [(x["nom"], x["sur"], x["depuis"]) for x in vu["indirects"]]), (["api"], [("taches", True, "api")]))
        self.assertEqual([m["chemin"] for m in vu["indirects"][0]["chemin"]], ["api/base.py", "api/routes.py", "taches/nuit.py"])
        self.assertEqual((vu["tests"], vu["directs"][0]["tests"]), ([{"chemin": "tests/test_routes.py", "composants": ["api"]}], 1))
        self.assertEqual(vu["resume"], {"directs": 1, "indirects": 1, "supposes": 0, "tests": 1})

    def test_ce_qui_est_suppose_se_dit(self):
        vu = self.mesurer("paquets/ui/src/bouton.ts")
        self.assertEqual([(x["nom"], x["sur"], [m["genre"] for m in x["chemin"]]) for x in vu["indirects"]], [("paquets/site", False, ["", "import", "entree"]), ("paquets/outil", False, ["", "import", "entree", "manifeste"])])
        self.assertEqual((vu["resume"]["supposes"], [x["chemin"] for x in vu["tests"]]), (2, ["paquets/ui/src/bouton.test.ts"]))

    def test_un_langage_non_lu_se_dit_et_ne_se_devine_pas(self):
        vu = self.mesurer("paquets/outil/lire.go")
        self.assertEqual((vu["non_lus"], vu["indirects"], vu["directs"][0]["tests"]), ([{"langue": "Go", "ici": 1, "depot": 1}], [], None))
        self.assertEqual(self.mesurer("seul/a.py")["directs"][0]["tests"], 0)  # du code lu, et aucun test
        self.assertIsNone(self.mesurer("LISEZMOI.md")["directs"][0]["tests"])  # rien à essayer

    def test_un_fichier_retire_encore_importe(self):
        apres = {c: t for c, t in PROJET_INVENTE.items() if c not in ("api/base.py", "paquets/ui/src/bouton.ts")}
        vu = self.mesurer("api/base.py", "paquets/ui/src/bouton.ts", index=self.index(apres), geste=portee.RETIRE)
        self.assertEqual({x["chemin"]: x["par"] for x in vu["encore"]}, {"api/base.py": ["api/routes.py"], "paquets/ui/src/bouton.ts": ["paquets/ui/src/index.ts", "paquets/ui/src/bouton.test.ts"]})
        self.assertIn("taches", [x["nom"] for x in vu["indirects"]])

    def test_un_fichier_qui_l_utilise_et_ce_qu_il_utilise(self):
        i = self.index()
        vu = i.fiche("api/routes.py")
        self.assertEqual(([x["chemin"] for x in vu["utilise"]], {x["chemin"] for x in vu["utilise_par"]}), (["api/base.py"], {"tests/test_routes.py", "taches/nuit.py"}))
        self.assertEqual((vu["langue"], vu["lue"], vu["utilise_par_total"]), ("Python", True, 2))
        self.assertEqual([(x["chemin"], x["genre"]) for x in i.fiche("paquets/site/src/page.ts")["utilise_par"]], [("paquets/outil/package.json", MANIFESTE)])
        self.assertIsNone(i.fiche("../../etc/passwd"))

    def test_un_cycle_se_parcourt_une_fois(self):
        i = self.index({"a/x.ts": "import '../b/y';", "b/y.ts": "import '../a/x';", "c/z.ts": "import '../b/y';"})
        self.assertEqual([x["nom"] for x in self.mesurer("a/x.ts", index=i)["indirects"]], ["b", "c"])

    def test_une_longue_chaine_se_resserre(self):
        i = self.index({f"d{n}/x.ts": f"import '../d{n - 1}/x';" for n in range(60)})
        chemin = self.mesurer("d0/x.ts", index=i)["indirects"][-1]["chemin"]
        self.assertEqual((len(chemin), sum(m.get("saute", 1) for m in chemin)), (portee.MAILLONS + 1, 60))

    def test_ce_que_le_projet_ajoute(self):
        dits = {"composants": {"API": ["api", "taches/nuit.py"], "Rien": ["absent", "../..", 3], "": ["seul"]}, "liens": [{"de": "seul/a.py", "vers": "api", "raison": "lit sa file"}, {"de": "seul/a.py", "vers": "/etc"}, "x"]}
        with mock.patch.object(modules, "branches", lambda _: True), mock.patch.object(modules, "rassembler", lambda *_, **__: [dits, None, {"composants": 3, "liens": 4}]):
            i = self.index()
        self.assertEqual([i.composant(c) for c in ("api/base.py", "taches/nuit.py", "taches/x.py", "seul/a.py")], ["API", "API", "taches", "seul"])
        vu = self.mesurer("api/base.py", index=i)["indirects"]
        self.assertEqual([(x["nom"], x["sur"], x["chemin"][-1]) for x in vu], [("seul", True, {"chemin": "seul/a.py", "genre": PROJET, "raison": "lit sa file"})])

    def test_les_controles_a_la_main_suivent_ce_qui_est_touche_pour_de_bon(self):
        dits = {"composants": {"API": "api"}, "liens": [{"de": "seul/a.py", "vers": "api"}],
                "controles": {"API": ["Essai  réel", "Essai réel", 3, ""], "seul": "Essai réel", "taches": ["Mesure"], "Ailleurs": ["Jamais"], "": ["x"], "paquets/ui": 4}}  # fmt: skip
        with mock.patch.object(modules, "branches", lambda _: True), mock.patch.object(modules, "rassembler", lambda *_, **__: [dits, {"controles": [1]}]):
            i = self.index()
        self.assertEqual(self.index().controles, {})
        vu = self.mesurer("api/base.py", index=i)
        self.assertEqual([(x["nom"], sorted(x["composants"])) for x in vu["controles"]], [("Essai réel", ["API", "seul"]), ("Mesure", ["taches"])])
        self.assertEqual(self.mesurer("LISEZMOI.md", index=i)["controles"], [])
        with mock.patch.object(portee, "_remonter", lambda *_: ({"api/base.py": None, "seul/a.py": "api/base.py"}, {"api/base.py"})):  # un lien supposé n'en demande aucun
            self.assertEqual([x["composants"] for x in self.mesurer("api/base.py", index=i)["controles"]], [["API"]])

    def test_l_exemple_du_guide(self):
        bloc = next(b for b in re.findall(r"```python\n(.*?)```", lire("docs/modules.md"), re.S) if 'brancher("impact"' in b)
        with mock.patch.object(modules, "_branches", {"impact": []}):
            exec(compile(bloc, "docs/modules.md", "exec"), {"modules": modules})
            i = self.index({"services/api/routes.py": "", "scripts/migrer.py": "", "apps/site/page.ts": "", "apps/autre/x.ts": ""})
        self.assertEqual([i.composant(c) for c in ("services/api/routes.py", "scripts/migrer.py", "apps/site/page.ts", "apps/autre/x.ts")], ["API", "API", "Site", "apps/autre"])
        self.assertEqual([(x["nom"], x["sur"]) for x in self.mesurer("services/api/routes.py", index=i)["indirects"]], [("Site", True)])

    def test_des_noms_hostiles_restent_des_noms(self):
        noms = ["a/<img src=x>.py", "a/-rf", "a/\n.ts", "a/'\".js", "__proto__/x.ts", "a/" + "x/" * 200 + "y.ts", "a//b", ".."]
        i = self.index({**dict.fromkeys(noms, "import './x'"), "package.json": '{"name": "__proto__", "dependencies": 3, "exports": [[[]]]}', "b/package.json": "[" * 5000, "b/tsconfig.json": '{"extends": "./tsconfig.json", "compilerOptions": {"paths": 3}}'})
        json.dumps([self.mesurer(*noms, index=i), *map(i.fiche, noms)])


    # ── D'un commit au suivant ───────────────────────────────────────────

    def test_un_contenu_deja_lu_ne_se_relit_pas(self):
        premier = self.index()
        self.git.lus.clear()
        second = self.index({**PROJET_INVENTE, "api/base.py": "x = 3\n"}, premier, "d")
        self.assertEqual([self.git.objets[b] for b in self.git.lus], [b"x = 3\n"])
        self.assertEqual(second.liens, premier.liens)

    def test_repris_ou_refait_l_index_est_le_meme(self):
        """Des fichiers arrivent, partent et changent au hasard, toujours le même : l'index bâti sur le précédent vaut celui qui part de rien."""
        r = random.Random(20260105)
        noms = ["index", "a", "b", "ui", "c.d"]
        dossiers = ["", "src/", "ui/", "ui/src/", "p/ui/", "p/ui/src/", "p/b/", "p/b/lib/"]
        chemins = [f"{d}{n}{s}" for d in dossiers for n in noms for s in (".ts", ".js", ".py")] + [f"{d}__init__.py" for d in dossiers] + [f"{d}__init__.pyi" for d in dossiers[:4]]
        js = [f"import '{x}'" for x in ("./a", "../ui", "./ui", "ui", "@x/b", "../b/lib/a", "./c.d", "./a?raw", "@/a", "../..", "./index.js", "@x/b/lib/b")]
        py = ["from . import a, b", "from .ui import *", "from ui import a, c", "import ui.src.a", "import b", "from .. import ui", "from .. import *", "from src.ui import x", "import p.ui"]
        config = {"p/ui/package.json": ['{"name": "ui"}', '{"name": "ui", "main": "src/b.js"}'], "p/b/package.json": ['{"name": "@x/b", "exports": {"./lib/*": "./lib/*.ts", ".": "./dist/a.js"}}'], "tsconfig.json": ['{"compilerOptions": {"paths": {"@/*": ["./src/*"]}}}', "{}"], "p/b/pyproject.toml": ['[project]\nname = "b"\n']}
        ecrire = lambda c: "\n".join(r.sample(py if c.endswith((".py", ".pyi")) else js, 4))  # noqa: E731
        fichiers, avant = {c: ecrire(c) for c in r.sample(chemins, 50)}, None
        for n in range(250):
            for c in r.sample(chemins, 3):
                if c in fichiers and r.random() < .6:
                    del fichiers[c]
                else:
                    fichiers[c] = ecrire(c)
            if n % 10 == 0:
                c = r.choice(list(config))
                fichiers.pop(c, None) if r.random() < .3 else fichiers.update({c: r.choice(config[c])})
            avant = self.index(fichiers, avant, f"c{n}")
            neuf = graphe.Index(f"c{n}")
            self.assertEqual({c: set(x) for c, x in avant.liens.items()}, {c: set(x) for c, x in neuf.liens.items()}, n)

    def test_dix_mille_fichiers(self):
        r = random.Random(5)
        corps = "".join(f"export function f{i}(a) {{\n  // une remarque\n  return 'texte' + a;\n}}\n" for i in range(12))
        gros = {f"p{n % 100}/d{n // 100 % 10}/f{n // 100}.ts": "".join(f"import '../../p{r.randrange(100)}/d{(k := r.randrange(100)) % 10}/f{k}';\n" for _ in range(6)) + corps + f"// {n}" for n in range(10000)}
        debut = time.process_time()
        premier = self.index(gros)
        cout_premier, debut = time.process_time() - debut, time.process_time()
        second = self.index({**gros, "p3/d3/f3.ts": corps, "p3/neuf.ts": "import './d3/f3';"}, premier, "d")
        self.mesurer("p3/d3/f3.ts", "p3/neuf.ts", index=second)
        cout_second = time.process_time() - debut
        self.assertEqual((len(second.lus), second.coupe), (10001, False))
        self.assertLess(cout_premier, 30)  # deux secondes d'ordinaire
        self.assertLess(cout_second, cout_premier)

    def test_ce_qui_se_garde_a_une_borne(self):
        """Le service a une mémoire comptée : peu d'index, et un seul quand le dépôt est très gros."""
        for n in range(5):
            self.git.commit(f"c{n}", PROJET_INVENTE)
            graphe.de(f"c{n}")
        graphe.de("c2")  # redevient le plus récent
        self.assertEqual(list(graphe._gardes), ["c3", "c4", "c2"])
        with mock.patch.object(graphe, "FICHIERS_MAX", len(PROJET_INVENTE) + 5):
            graphe.de("c0")
        self.assertEqual(list(graphe._gardes), ["c0"])

    def test_un_depot_demesure_se_coupe_et_le_dit(self):
        with mock.patch.object(graphe, "FICHIERS_MAX", 3):
            self.assertTrue(self.index().coupe)
        with mock.patch.object(graphe, "OCTETS_TOUT", 40), mock.patch.object(graphe, "_lus", cache.Recents(10)):
            self.assertTrue(self.index(nom="d").coupe)
        with mock.patch.object(graphe, "OCTETS_FICHIER", 5), mock.patch.object(graphe, "_lus", cache.Recents(10)):
            i = self.index(nom="e")
        self.assertEqual((i.lus["api/routes.py"].lue, i.lus["api/routes.py"].langue), (False, "Python"))  # trop long : se dit non lu


class Calcul(Depot):
    """Avec un vrai dépôt git : le départ de la branche, le travail à côté, ce qui se garde."""

    NOTES = PROJET_INVENTE

    def setUp(self):
        for cible, nom, valeur in ((calcul, "_faits", cache.Recents(9)), (calcul, "_departs", cache.Recents(9)), (calcul, "_rates", cache.Recents(9)), (graphe, "_gardes", {}), (modules, "_charges", True)):
            patch = mock.patch.object(cible, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)
        super().setUp()
        self.tache("une", {"api/base.py": "x = 2\n", "seul/a.py": None, "seul/é <b>.py": "import api.base\n"})
        self.tete = self.git("rev-parse", "tache/une")

    def vu(self, tete, patience=20):
        return calcul.demander([tete], patience)[tete]

    def test_une_branche(self):
        fini, vu = self.vu(self.tete)
        self.assertEqual((fini, vu["commit"], vu["base"]), (True, self.tete, self.git("merge-base", "HEAD", self.tete)))
        self.assertEqual({(f["chemin"], f["geste"]) for x in vu["directs"] for f in x["fichiers"]}, {("api/base.py", "change"), ("seul/a.py", "retire"), ("seul/é <b>.py", "ajoute")})

    def test_rien_n_attend_et_rien_ne_se_refait(self):
        self.assertEqual(calcul.demander([self.tete]), {self.tete: (False, None)})  # tout de suite, sans le résultat
        vu = self.vu(self.tete)
        self.enregistrer({"LISEZMOI.md": "# Autre\n"})  # la principale avance : la branche part toujours du même commit
        with mock.patch.object(portee, "mesurer", side_effect=AssertionError):
            self.assertIs(self.vu(self.tete)[1], vu[1])

    def test_un_commit_inconnu_se_dit_et_se_retente_plus_tard(self):
        self.assertEqual(self.vu("a" * 40), (True, None))
        with mock.patch.object(calcul, "_mesurer", side_effect=AssertionError):
            self.assertEqual(self.vu("a" * 40), (True, None))  # pas deux fois dans la minute
        with mock.patch.object(calcul, "REESSAI", 0):
            self.assertEqual(calcul.demander(["a" * 40])["a" * 40], (False, None))
            self.vu("a" * 40)
        self.assertTrue(self.vu(self.tete)[1])  # la file continue


if __name__ == "__main__":
    unittest.main()
