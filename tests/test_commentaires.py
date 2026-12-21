"""Un changement de commentaires, et rien d'autre : jamais cru sans preuve (pr/commentaires.py).

La règle se vérifie contre esbuild et le compilateur de Svelte : ce qu'elle dit « commentaires seuls » doit produire le même
code avant et après.
"""

import difflib
import unittest

from atboard.pr import commentaires


def differences(avant, apres):
    """Ce que rend `git diff -U<tout>` entre deux textes."""
    return "\n".join([*list(difflib.unified_diff(avant.split("\n"), apres.split("\n"), lineterm="", n=10**6)), ""]).encode()


class Base(unittest.TestCase):
    chemin = "app/src/x.ts"

    def change(self, avant, apres, chemin=None):
        return commentaires.code_change(chemin or self.chemin, differences(avant, apres))

    def pareil(self, avant, apres, chemin=None):
        self.assertFalse(self.change(avant, apres, chemin), (avant, apres))
        self.assertFalse(self.change(apres, avant, chemin), (apres, avant))

    def autre(self, avant, apres, chemin=None):
        self.assertTrue(self.change(avant, apres, chemin), (avant, apres))
        self.assertTrue(self.change(apres, avant, chemin), (apres, avant))


class Scripts(Base):
    def test_des_commentaires_seulement(self):
        self.pareil("/**\n * Voir a.py.\n */\nf();", "/**\n * Voir b.py,\n * ou c.py.\n */\nf();")  # un bloc de documentation réécrit
        self.pareil("f(); // ancien", "f(); // nouveau")
        self.pareil("f();\ng();", "// dit\nf();\n\n/* et\n   encore */\ng();")
        self.pareil("a = b / c; // ancien / texte", "a = b / c; // l'autre")
        self.pareil("if (x) { a(); }\n// un\nb();", "if (x) { a(); }\n// deux\nb();")

    def test_du_code(self):
        self.autre("f(1);", "f(2);")
        self.autre("f(); // x", "g(); // x")
        self.autre("// f();", "f();")
        self.autre("/* a */\nf();\n/* b */", "/* a\nf();\n b */")  # le commentaire avale l'appel
        self.autre("return (\n  x\n);", "return (\n  // dit\n  y\n);")

    def test_ce_qui_ressemble_a_un_commentaire(self):
        self.autre("const u = 'https://a.fr';", "const u = 'https://b.fr';")
        self.autre('f("/* a */");', 'f("/* b */");')
        self.autre("const s = `\n// a\n`;", "const s = `\n// b\n`;")  # du texte qui ressemble à un commentaire, dans un gabarit
        self.autre("const s = `\n\n`;", "const s = `\n`;")
        self.autre("const s = `a \nb`;", "const s = `a\nb`;")
        self.autre("const s = `${f({ a: `\n// a\n` })}`;", "const s = `${f({ a: `\n// b\n` })}`;")
        self.autre("const r = /[/*]/; f(1); /* a */", "const r = /[/*]/; f(2); /* a */")
        self.autre("const r = /\\/\\/a/;", "const r = /\\/\\/b/;")
        self.autre("const s = 'a\\\n// a';", "const s = 'a\\\n// b';")  # un texte continué à la ligne

    def test_une_barre_dont_on_ne_sait_pas_si_elle_divise(self):
        """Les deux lectures se suivent : toutes celles qui tiennent doivent conclure pareil."""
        self.pareil("const a = (b + c) / 2; // moitié\n// un\nf();", "const a = (b + c) / 2; // moitié\n// deux\nf();")
        self.pareil("if (x) /'/.test(y);\n// l'un\nf();", "if (x) /'/.test(y);\n// l'autre\nf();")
        self.autre("while (i--) /`/.exec(s);\n// un", "while (i--) /`/.exec(s);\n// deux")  # ou un gabarit ouvert : un doute
        self.autre("f(a) / `\n// un\n`.length;", "f(a) / `\n// deux\n`.length;")

    def test_un_commentaire_que_le_build_lit_est_du_code(self):
        self.autre("import(/* @vite-ignore */ u);", "import(/* dit */ u);")
        self.autre("const a = /* #__PURE__ */ f();", "const a = f();")
        self.autre("f();\n//# sourceMappingURL=a", "f();\n//# sourceMappingURL=b")
        self.pareil("// voir #1\nf();", "// voir #2\nf();")

    def test_au_moindre_doute_du_code(self):
        self.autre("// a\u2028f();", "// b\u2028f();")  # une fin de ligne qu'un éditeur ne montre pas
        self.autre("// a\rf();", "// b\rf();")
        self.autre("// a -->", "// b -->")
        self.assertTrue(commentaires.code_change("app/src/x.ts", b"Binary files a and b differ\n"))
        self.assertTrue(commentaires.code_change("app/src/x.ts", b"@@ -1 +1 @@\n-// \xe9\n+// \xe8\n"))
        self.assertTrue(commentaires.code_change("app/src/x.ts", b""))
        for chemin in ("app/src/app.html", "packages/commun/package.json", "app/static/x.svg", "packages/x/a.txt", "app/x.tsx"):
            self.autre("// a", "// b", chemin)


class Styles(Base):
    chemin = "app/src/app.css"

    def test_seul_l_etoile_commente(self):
        self.pareil("/* a */\n.x { color: red; }", "/* b\n c */\n.x { color: red; } /* d */")
        self.autre(".x { color: red; }", ".x { color: blue; }")
        self.autre("// a", "// b")
        self.autre(".x { background: url(a/*.png); }", ".x { background: url(b/*.png); }")
        self.autre('.x::after { content: "/* a */"; }', '.x::after { content: "/* b */"; }')
        self.autre(".w-1\\/2 { width: 1px; }", ".w-1\\/3 { width: 1px; }")


class Svelte(Base):
    chemin = "app/src/X.svelte"
    PAGE = '<script lang="ts">\n\t{}\n\tlet a = 1;\n</script>\n\n<p title="// {}">{{a / 2}}</p>\n\n<style>\n\t{}\n\tp {{ color: red; }}\n</style>'

    def test_dans_ses_deux_blocs_seulement(self):
        page = self.PAGE.format
        self.pareil(page("// un", "t", "/* un */"), page("// deux", "t", "/* deux */"))
        self.autre(page("// un", "t", ""), page("let b;", "t", ""))
        self.autre(page("", "un", ""), page("", "deux", ""))  # le balisage, au mot près
        self.autre("<!-- un -->\n<p></p>", "<!-- deux -->\n<p></p>")
        self.autre("<p></p>", "<p></p>\n")

    def test_un_bloc_ailleurs_qu_en_debut_de_ligne_est_un_doute(self):
        self.autre("<svelte:head><script>\n// un\n</script></svelte:head>", "<svelte:head><script>\n// deux\n</script></svelte:head>")
        self.autre('<style lang="scss">\n// un\n</style>', '<style lang="scss">\n// deux\n</style>')


if __name__ == "__main__":
    unittest.main()
