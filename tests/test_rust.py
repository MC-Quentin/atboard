"""Rust (atboard/impact/) : ce qu'un fichier nomme, où cela mène, les caisses d'un espace de travail Cargo.

    python3 -m unittest tests.test_rust
"""

import random
import time
import unittest

from atboard.impact import graphe, imports, lieux, paquets
from tests.test_impact import AvecIndex

IMPORT, PAQUET, NOM, MANIFESTE = lieux.IMPORT, lieux.PAQUET, lieux.NOM, lieux.MANIFESTE


def cites(texte):
    return list(imports.lire("a.rs", texte.encode()).cites)


class Lecture(unittest.TestCase):
    def test_les_use(self):
        for texte, attendu in (
            ("use crate::a::b;", ["crate::a::b"]),
            ("pub(crate) use super::a::{self, b as c, d::*, e::{f, g}};", ["super::a", "super::a::b", "super::a::d", "super::a::e::f", "super::a::e::g"]),
            ("use ::dehors::x; use r#type::y;\nextern crate vieux as v;", ["::dehors::x", "type::y", "::vieux"]),
            ("use crate::formes::Cercle;", ["crate::formes"]),  # un type n'est pas un module
            ("use {crate::a, self::b};", ["crate::a", "self::b"]),
            ("use std::fmt; use core::mem; fn f() { fmt::write(); }", []),  # ce que Rust fournit ne mène à aucun fichier
        ):
            self.assertEqual(cites(texte), attendu, texte)

    def test_les_modules(self):
        self.assertEqual(cites('mod a;\npub mod b;\n#[path = "loin/c.rs"]\n#[allow(dead_code)]\nmod c;\nmod d { mod e; }\nmod f;'), ["mod a", "mod b", "path loin/c.rs", "mod d::e", "mod f"])

    def test_dans_un_module_ecrit_sur_place(self):
        """`super` y est ce fichier même ; un nom sans rien devant n'y désigne pas un fichier d'à côté."""
        self.assertEqual(cites("mod tests {\n use super::*;\n use super::super::a;\n use crate::b;\n fn f() { if x { voisin::g() } }\n}\nuse super::c;"), ["self", "super::a", "crate::b", "super::c", "::voisin::g"])

    def test_les_chemins_du_code(self):
        self.assertEqual(cites("use crate::a;\nfn f() { a::b::g(); outil::h::<u8>(); Type::neuf(); self::k(); }"), ["crate::a", "crate::a::b::g", "outil::h", "self::k"])

    def test_ni_remarque_ni_chaine(self):
        texte = """// use crate::a;
/* use crate::b; /* use crate::c; */ use crate::d; */
/// use crate::e;
const S: &str = "use crate::f;"; const R: &str = r#"use crate::g; " mod h;"#; const C: char = '"'; const L: &'static str = "\\"; use crate::i;";
use crate::vrai;"""
        self.assertEqual(cites(texte), ["crate::vrai"])

    def test_un_fichier_inclus(self):
        vu = imports.lire("a.rs", b'include!("a.in"); const T: &str = include_str!("../t.sql"); include_bytes!(concat!("a", "b"));')
        self.assertEqual((vu.cites, vu.calcule), (("lit a.in", "lit ../t.sql"), False))
        self.assertTrue(imports.lire("a.rs", b'include!(concat!(env!("OUT_DIR"), "/x.rs"));').calcule)

    def test_un_texte_fait_pour_couter_cher_se_lit_d_un_trait(self):
        longs = ["use a::{" * 30000, "use " * 60000, '\\"' * 120000 + "\\", '"' + '\\"' * 120000 + "\\", "/*" * 120000, "/*/" * 80000, 'r#"' * 80000, "'" * 250000, "a::" * 80000, "mod " * 60000, "mod a{" * 40000,
                 "a " * 120000, "#[path=" * 35000, "include!(" * 27000, "{" * 250000, "use a::" + "b::" * 80000 + "c;", "use a::{" + "b," * 100000 + "};", "a" + " " * 250000, "::" * 120000, "'\\u{" * 60000]  # fmt: skip
        debut = time.process_time()
        for texte in longs:
            imports.lire("a.rs", texte.encode())
        self.assertLess(time.process_time() - debut, 10)  # moins de deux secondes d'ordinaire


class Manifeste(unittest.TestCase):
    def lire(self, texte):
        return paquets.lire("Cargo.toml", texte.encode())

    def test_une_caisse(self):
        genre, nom, veut, entrees = self.lire('[package]\nname = "ma-caisse"\n[lib]\nname = "autre"\npath = "ici.rs"\n[[bin]]\nname = "x"\npath = "x.rs"\n[dependencies]\na = "1"\nb = { package = "vrai-b", path = "../b" }\n[target.\'cfg(unix)\'.dev-dependencies]\nc.workspace = true\n')
        self.assertEqual((genre, nom, veut), (paquets.RUST, "ma-caisse", {"a", "vrai-b", "c"}))
        self.assertEqual(entrees, {"caisses": {"a": ("a", "", False), "b": ("vrai-b", "../b", False), "c": ("c", "", True)}, "lib": ("autre", "ici.rs"), "bins": ("x.rs",)})

    def test_un_espace_de_travail(self):
        self.assertEqual(self.lire('[workspace]\nmembers = ["a"]\n[workspace.dependencies]\na = { path = "a" }\n'), (paquets.ESPACE, "", (), {"espace": {"a": ("a", "a", False)}}))
        self.assertIn("espace", self.lire('[package]\nname = "x"\n[workspace]\n')[3])

    def test_abime_ou_hostile_il_ne_dit_rien_de_faux(self):
        self.assertIsNone(self.lire("[package"))
        self.assertIsNone(self.lire("[profile.release]\nlto = true"))
        vu = self.lire('dependencies = 3\nlib = [1]\nbin = "x"\n[package]\nname = 4\n')
        self.assertEqual((vu[1], vu[2], vu[3]["lib"], vu[3]["bins"]), ("", set(), ("", ""), ()))


CARGO = lambda nom, *veut: f'[package]\nname = "{nom}"\n[dependencies]\n' + "\n".join(veut)  # noqa: E731
ESPACE_INVENTE = {
    "Cargo.toml": '[workspace]\nmembers = ["caisses/*"]\n[workspace.dependencies]\nformes = { path = "caisses/formes" }\nrendu = { package = "rendu-doux", path = "caisses/rendu" }\n',
    "caisses/formes/Cargo.toml": CARGO("formes"),
    "caisses/formes/src/lib.rs": "pub mod cercle;\nmod commun;\npub use cercle::Cercle;",
    "caisses/formes/src/cercle.rs": "use crate::commun::arrondi;\nuse super::commun;\nmod aire;\n#[cfg(test)]\nmod tests { use super::*; }",
    "caisses/formes/src/cercle/aire.rs": "use super::Cercle; use super::super::commun::arrondi; use crate::Forme;",
    "caisses/formes/src/commun/mod.rs": 'mod detail; pub use self::detail::x; const T: &str = include_str!("table.txt");',
    "caisses/formes/src/commun/detail.rs": "",
    "caisses/formes/src/commun/table.txt": "1",
    "caisses/formes/tests/entier.rs": "mod aide; use formes::cercle::Cercle; use aide::preparer;",
    "caisses/formes/tests/aide/mod.rs": "use crate::rien;",
    "caisses/rendu/Cargo.toml": CARGO("rendu-doux", "formes.workspace = true"),
    "caisses/rendu/src/lib.rs": "use formes::{cercle, Cercle}; use serde::Deserialize; fn f() { cercle::neuf(); }",
    "app/Cargo.toml": CARGO("app", "rendu.workspace = true", 'util = { package = "outils-divers", path = "../outils" }', 'solitaire = "1"', 'loin = "2"'),
    "app/src/main.rs": "mod vue; fn main() { rendu::dessiner(); util::noter::ligne(); solitaire::x(); loin::y(); }",
    "app/src/lib.rs": "pub mod vue;",
    "app/src/vue.rs": "use app::rien; use crate::Reglages;",
    "app/src/bin/deux.rs": "use app::vue::montrer;",
    "outils/Cargo.toml": '[package]\nname = "outils-divers"\n[lib]\nname = "outils"\npath = "racine.rs"\n',
    "outils/racine.rs": "pub mod noter;",
    "outils/noter.rs": "",
    "ailleurs/Cargo.toml": CARGO("solitaire"),
    "ailleurs/src/lib.rs": "",
    "engendre/Cargo.toml": CARGO("engendre"),
    "seul/Cargo.toml": CARGO("seul", 'engendre = { path = "../engendre" }', 'formes = { path = "../caisses/formes" }'),
    "seul/src/main.rs": "use engendre::x;",
}


class Espace(AvecIndex):
    def liens(self, de, index=None):
        return {(genre, vers) for genre, vers in (index or self.index(ESPACE_INVENTE)).liens.get(de, ())}

    def lus(self, *vers):
        return {(IMPORT, x) for x in vers}

    def test_dans_une_caisse(self):
        i, f = self.index(ESPACE_INVENTE), "caisses/formes/src/"
        self.assertEqual(self.liens(f"{f}lib.rs", i), self.lus(f"{f}cercle.rs", f"{f}commun/mod.rs"))
        self.assertEqual(self.liens(f"{f}cercle.rs", i), self.lus(f"{f}commun/mod.rs", f"{f}cercle/aire.rs"))
        self.assertEqual(self.liens(f"{f}cercle/aire.rs", i), self.lus(f"{f}cercle.rs", f"{f}commun/mod.rs", f"{f}lib.rs"))
        self.assertEqual(self.liens(f"{f}commun/mod.rs", i), self.lus(f"{f}commun/detail.rs", f"{f}commun/table.txt"))

    def test_d_une_caisse_a_l_autre(self):
        i, f = self.index(ESPACE_INVENTE), "caisses/formes/src/"
        self.assertEqual(self.liens("caisses/rendu/src/lib.rs", i), self.lus(f"{f}lib.rs", f"{f}cercle.rs"))
        self.assertEqual(self.liens("app/src/main.rs", i), self.lus("app/src/vue.rs", "caisses/rendu/src/lib.rs", "outils/noter.rs") | {(NOM, "ailleurs/src/lib.rs")})
        self.assertEqual(self.liens("seul/src/main.rs", i), {(PAQUET, "engendre/")})
        self.assertEqual(self.liens("seul/Cargo.toml", i), {(MANIFESTE, "caisses/formes/")})
        self.assertNotIn("app/Cargo.toml", i.liens)  # un lien du code le montre déjà

    def test_les_programmes_et_les_tests_d_une_caisse(self):
        i, f = self.index(ESPACE_INVENTE), "caisses/formes/"
        self.assertEqual(self.liens("app/src/bin/deux.rs", i), self.lus("app/src/vue.rs"))
        self.assertEqual(self.liens("app/src/vue.rs", i), self.lus("app/src/lib.rs"))
        self.assertEqual(self.liens(f"{f}tests/entier.rs", i), self.lus(f"{f}tests/aide/mod.rs", f"{f}src/cercle.rs"))
        self.assertEqual(self.liens(f"{f}tests/aide/mod.rs", i), set())  # plusieurs tests peuvent s'en servir : lequel, rien ne le dit
        self.assertEqual([paquets.est_un_test(x) for x in (f"{f}tests/entier.rs", f"{f}tests/aide/mod.rs", "a/src/b/tests.rs", "a/src/b.rs")], [True, False, True, False])

    def test_un_composant_est_une_caisse_jamais_leur_espace(self):
        i = self.index({**{f"moteur/{c}": x for c, x in ESPACE_INVENTE.items()}, "moteur/LISEZMOI.md": ""})
        self.assertEqual([i.composant(f"moteur/{c}") for c in ("caisses/formes/src/lib.rs", "app/src/main.rs", "LISEZMOI.md")], ["moteur/caisses/formes", "moteur/app", "moteur"])
        self.assertEqual(self.liens("moteur/app/src/bin/deux.rs", i), self.lus("moteur/app/src/vue.rs"))

    def test_sans_manifeste_ou_a_la_racine(self):
        self.assertEqual(self.liens("src/a.rs", self.index({"src/lib.rs": "mod a;", "src/a.rs": "use crate::X; use super::b; use ../../x;", "src/b.rs": ""}, nom="s")), self.lus("src/lib.rs", "src/b.rs"))
        i = self.index({"Cargo.toml": CARGO("un"), "src/main.rs": "mod a;", "src/a.rs": "use b::c;", "src/b.rs": "", "build.rs": "mod src;"}, nom="r")
        self.assertEqual((self.liens("src/main.rs", i), self.liens("src/a.rs", i)), (self.lus("src/a.rs"), {(NOM, "src/b.rs")}))  # l'édition 2015 part de la racine

    def test_repris_ou_refait_l_index_est_le_meme(self):
        r, avant = random.Random(7), None
        noms = [c for c in ESPACE_INVENTE if c.endswith((".rs", ".toml"))]
        fichiers = dict(ESPACE_INVENTE)
        for n in range(60):
            for c in r.sample(noms, 3):
                fichiers.pop(c, None) if r.random() < .5 else fichiers.update({c: ESPACE_INVENTE[c]})
            avant = self.index(fichiers, avant, f"r{n}")
            self.assertEqual(avant.liens, graphe.Index(f"r{n}").liens, n)

    def test_dix_mille_fichiers(self):
        r = random.Random(5)
        corps = "".join(f"/// Une remarque.\npub fn f{i}(a: &'static str) -> String {{\n    outil::texte(a, \"b{i}\")\n}}\n" for i in range(12))
        gros = {f"p{p}/Cargo.toml": CARGO(f"p{p}", *(f'p{x} = {{ path = "../p{x}" }}' for x in range(100) if x != p)) for p in range(100)}
        gros.update({f"p{n % 100}/src/m{n // 100}.rs": "".join(f"use {x};\n" for _ in range(6) for x in (f"p{r.randrange(100)}::m{r.randrange(100)}::f1", f"crate::m{r.randrange(100)}::Forme")) + corps + f"// {n}" for n in range(10000)})
        gros.update({f"p{p}/src/lib.rs": "".join(f"pub mod m{n};\n" for n in range(100)) for p in range(100)})
        debut = time.process_time()
        index = self.index(gros)
        cout = time.process_time() - debut
        self.assertEqual((len(index.lus), index.coupe), (10100, False))
        self.assertGreater(sum(map(len, index.liens.values())), 100000)
        self.assertLess(cout, 30)  # quatre secondes d'ordinaire


if __name__ == "__main__":
    unittest.main()
