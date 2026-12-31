"""Ce qu'un fichier de code dit importer, tel qu'il l'écrit. Du texte seul : ni git, ni disque, et rien n'est résolu ici.

Le code d'une PR n'est pas cru. Il n'est ni exécuté, ni confié à l'analyseur de Python, qu'un fichier fait exprès peut faire tomber avec le
service : on retire les commentaires et les chaînes, puis on relève les formes d'import. Chaque motif avance sans revenir sur ses pas, donc un
fichier hostile coûte ce que coûte sa longueur.

Un langage absent de `LUS` n'est pas lu, et se dit par son nom (`NON_LUS`) : ses liens ne se devinent pas."""

import re
from typing import NamedTuple

from atboard.impact import rust

PYTHON, JAVASCRIPT, COMPOSANT, RUST = "Python", "JavaScript", "composant", "Rust"
LUS = {
    ".py": PYTHON, ".pyi": PYTHON, ".js": JAVASCRIPT, ".mjs": JAVASCRIPT, ".cjs": JAVASCRIPT, ".jsx": JAVASCRIPT,
    ".ts": JAVASCRIPT, ".tsx": JAVASCRIPT, ".mts": JAVASCRIPT, ".cts": JAVASCRIPT, ".vue": COMPOSANT, ".svelte": COMPOSANT,
    ".rs": RUST,
}  # fmt: skip
NON_LUS = {
    ".go": "Go", ".rb": "Ruby", ".java": "Java", ".kt": "Kotlin", ".kts": "Kotlin", ".swift": "Swift", ".scala": "Scala", ".c": "C", ".h": "C", ".cc": "C++", ".cpp": "C++",
    ".hpp": "C++", ".cs": "C#", ".php": "PHP", ".ex": "Elixir", ".exs": "Elixir", ".dart": "Dart", ".lua": "Lua", ".pl": "Perl", ".r": "R", ".sh": "Shell", ".bash": "Shell", ".sql": "SQL",
    ".css": "CSS", ".scss": "CSS", ".sass": "CSS", ".less": "CSS", ".html": "HTML", ".astro": "Astro", ".graphql": "GraphQL", ".proto": "Protobuf",
}  # fmt: skip
INTERPRETES = (("python", PYTHON), ("node", JAVASCRIPT), ("deno", JAVASCRIPT), ("bun", JAVASCRIPT), ("sh", "Shell"), ("ruby", "Ruby"), ("perl", "Perl"), ("php", "PHP"))
CITES_MAX = 1000  # imports retenus d'un seul fichier


class Lu(NamedTuple):
    langue: str  # vide : pas du code, ou rien ne le dit
    lue: bool
    cites: tuple = ()  # Python : (« .a.b », (« c », …)) ; JavaScript : « ./a » ; Rust : « crate::a », « mod a » (rust.py)
    calcule: bool = False  # il charge aussi du code par un nom calculé, que personne ne peut lire


def extension(chemin):
    nom = chemin.rpartition("/")[2]
    return "." + nom.rpartition(".")[2].lower() if "." in nom[1:] else ""


def langue(chemin):
    """(son langage, si on sait le lire), d'après son nom. Sans extension : (« », True), sa première ligne le dira."""
    ext = extension(chemin)
    if ext in LUS:
        return (LUS[ext] if LUS[ext] in (PYTHON, RUST) else "TypeScript" if ext in (".ts", ".tsx", ".mts", ".cts") else ext[1:].capitalize() if LUS[ext] == COMPOSANT else "JavaScript"), True
    return NON_LUS.get(ext, ""), not ext


def lire(chemin, octets):
    texte, ext = octets.decode("utf-8", "replace"), extension(chemin)
    dit, genre = langue(chemin)[0], LUS.get(ext)
    if not ext:  # un script sans extension : ce que dit sa première ligne, rien d'autre
        premiere = texte[:200].partition("\n")[0]
        dit = genre = next((g for mot, g in INTERPRETES if mot in premiere), "") if premiere.startswith("#!") else ""
        if genre not in (PYTHON, JAVASCRIPT):
            return Lu(dit, not dit)
    cites, calcule = _python(texte) if genre == PYTHON else rust.cites(texte, CITES_MAX) if genre == RUST else _javascript(_scripts(texte) if genre == COMPOSANT else texte)
    return Lu(dit, True, tuple(dict.fromkeys(cites))[:CITES_MAX], calcule)


# ── Python ────────────────────────────────────────────────────────────────────────────────────

# Une chaîne jamais fermée va jusqu'au bout de sa ligne (ou du fichier, entre trois guillemets) : chercher sa fin ne se refait pas.
_PY_BRUIT = re.compile(
    r'''"""[^"\\]*+(?:(?:\\.|"(?!""))[^"\\]*+)*+(?:"""|\Z)|\'\'\'[^'\\]*+(?:(?:\\.|'(?!''))[^'\\]*+)*+(?:\'\'\'|\Z)'''
    r'''|"[^"\\\n]*+(?:\\.[^"\\\n]*+)*+"?|'[^'\\\n]*+(?:\\.[^'\\\n]*+)*+'?|#[^\n]*+|\\\r?\n''', re.S)  # fmt: skip
_PY_NOM = re.compile(r"""(["'])[\w.]{1,200}\1""")
_PY_IMPORT = re.compile(
    r"(?:^|[;:])[ \t]*+(?:from[ \t]*+(\.++(?:[ \t]*+(?!import\b)[\w.]++)?|(?<=[ \t])[\w.]++)[ \t]*+import\b[ \t]*+(\([^()]*+\)|[^\n;]*+)|import[ \t]++([^\n;]*+))"
    r"|\b(?:import_module|__import__)[ \t]*+\((?:\s*+([\"'])(\w[\w.]*+)\4)?", re.M)  # fmt: skip
_MOT = re.compile(r"\s*+([\w.]++|\*)")


def _sans_bruit(m):
    dit = m[0]
    return "" if dit[0] == "#" else " " if dit[0] == "\\" else dit if _PY_NOM.fullmatch(dit) else '""'


def _mots(liste):
    return tuple(m[1] for x in liste.strip("()").split(",") if (m := _MOT.match(x)))


def _python(texte):
    cites, calcule = [], False
    if "import" not in texte:
        return cites, calcule
    for m in _PY_IMPORT.finditer(_PY_BRUIT.sub(_sans_bruit, texte)):
        depuis, noms, simples, _, charge = m.groups()
        if depuis:
            cites.append((re.sub(r"\s", "", depuis), _mots(noms)))
        elif simples is not None:
            cites += [(nom, ()) for nom in _mots(simples)]
        elif charge:
            cites.append((charge, ()))
        else:
            calcule = True
    return cites, calcule


# ── JavaScript, TypeScript ────────────────────────────────────────────────────────────────────

_CHAINES = r'''"[^"\\\n]*+(?:\\.[^"\\\n]*+)*+"?|'[^'\\\n]*+(?:\\.[^'\\\n]*+)*+'?'''
_REMARQUES = r"//[^\n]*+|/\*[^*]*+(?:\*(?!/)[^*]*+)*+(?:\*/|\Z)"
# Une expression régulière ne se distingue d'une division que par ce qui la précède ; bornée, parce qu'une division n'a pas de fin à trouver.
_JS_BRUIT = re.compile(rf"{_REMARQUES}|{_CHAINES}|`|(?<=[(,=:\[!&|?{{}};>])\s*+/(?![*/])(?:[^/\\\n]|\\.){{1,200}}+/", re.S)
_JS_GABARIT = re.compile(r"\\.|`|\$\{", re.S)  # dans le texte d'un gabarit
_JS_DEDANS = re.compile(rf"{_REMARQUES}|{_CHAINES}|[`{{}}]", re.S)  # dans son « ${…} »
_JS_NOM = re.compile(r"""(["'`])[^"'`\s\\$]{1,400}\1""")
_JS_IMPORT = re.compile(
    r"""(?<![\w$.#])(?:(?:import|require(?:\.resolve)?)\s*+\((?:\s*+(["'`])([^"'`]++)\1\s*+[,)])?"""
    r"""|new\s++URL\(\s*+(["'`])([^"'`]++)\3\s*+,\s*+import\.meta\.url"""
    r"""|(import|export)\b([\w$*{},\s]*+)(?:(["'])([^"']++)\7)?)""")  # fmt: skip


def _fin_du_gabarit(texte, ou):
    """Où finit le gabarit ouvert juste avant `ou`, ceux qu'il contient compris."""
    pile = ["`"]  # « ` » : dans un texte ; « { » : dans du code
    while pile:
        m = (_JS_GABARIT if pile[-1] == "`" else _JS_DEDANS).search(texte, ou)
        if not m:
            return len(texte)
        ou, dit = m.end(), m[0]
        if dit == "}" or dit == "`" and pile[-1] == "`":
            pile.pop()
        elif dit in ("`", "{", "${"):
            pile.append(dit[-1])
    return ou


def _nettoyer(texte):
    """Le code sans ses commentaires ; de ses chaînes ne restent que celles qui peuvent nommer un module."""
    morceaux, ou = [], 0
    while m := _JS_BRUIT.search(texte, ou):
        morceaux.append(texte[ou:m.start()])
        fin = _fin_du_gabarit(texte, m.end()) if m[0] == "`" else m.end()
        dit = texte[m.start():min(fin, m.start() + 500)]
        morceaux.append(dit if dit[0] in "\"'`" and _JS_NOM.fullmatch(dit) else '""' if dit[0] in "\"'`" else " ")
        ou = fin
    return "".join([*morceaux, texte[ou:]])


def _javascript(texte):
    cites, calcule = [], False
    if "import" not in texte and "export" not in texte and "require" not in texte:
        return cites, calcule
    for m in _JS_IMPORT.finditer(_nettoyer(texte)):
        _, charge, _, adresse, mot, corps, _, depuis = m.groups()
        if mot:  # « import a from 'x' », « import 'x' », « export * from 'x' » ; pas « export default 'x' »
            dernier = (corps.split() or [mot])[-1]
            if depuis and dernier in ("from", "import"):
                cites.append(depuis)
        elif charge or adresse:
            cites.append(charge or adresse)
        else:
            calcule = True
    return cites, calcule


def _scripts(texte):
    """Ce que disent les <script> d'un composant (Vue, Svelte)."""
    out, bas, ou = [], texte.lower(), 0
    while (debut := bas.find("<script", ou)) >= 0 and (debut := bas.find(">", debut)) >= 0:
        fin = bas.find("</script", debut)
        out.append(texte[debut + 1:fin if fin >= 0 else len(texte)])
        if fin < 0:
            break
        ou = fin + 1
    return "\n".join(out)
