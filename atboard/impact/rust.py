"""Ce qu'un fichier Rust nomme : ses modules, ses `use`, les chemins de son code. Du texte seul, comme imports.py, et avec les mêmes précautions :
rien ne s'exécute, et un fichier hostile coûte ce que coûte sa longueur. Où ces noms mènent se cherche dans caisses.py.

    mod a          il déclare ce module ; « mod a::b » : dans un module écrit sur place
    path x.rs      il le déclare à cet endroit (`#[path = "x.rs"] mod a;`)
    lit x          il inclut ce fichier (`include!`, `include_str!`, `include_bytes!`)
    crate::a       depuis la racine de sa caisse ; « self::a », « super::a » : depuis lui, depuis le module qui le contient
    a::b           un module à côté, ou une caisse
    ::a            une caisse, et rien d'autre"""

import re

ETAGES = 12  # d'un `use a::{b::{…}}`, et de modules écrits l'un dans l'autre
ICI = ("crate", "self", "super")
FOURNIES = {"std", "core", "alloc", "proc_macro"}  # avec Rust

# Une chaîne jamais fermée va jusqu'au bout du fichier : chercher sa fin ne se refait pas.
_BRUIT = re.compile(
    r"""//[^\n]*+|/\*|\b[bc]?r(#{0,20})"|"[^"\\]*+(?:\\.[^"\\]*+)*+(?:"|\\?\Z)"""
    r"""|'(?:[^\\'\n]|\\(?:u\{[0-9a-fA-F_]{1,10}\}|x[0-9a-fA-F]{2}|.))'""", re.S)  # fmt: skip
_REMARQUE = re.compile(r"/\*|\*/")
_NOM = re.compile(r'"[\w./-]{1,300}"')
_JETON = re.compile(
    r"""#\[path\s*+=\s*+"([^"]*+)"\s*+\]"""
    r"""|\bmod\s++(?:r#)?(\w++)\s*+([;{])"""
    r"""|\buse\s++([^;]*+)"""
    r"""|\bextern\s++crate\s++(?:r#)?(\w++)"""
    r"""|\binclude(_str|_bytes)?!\s*+[(\[]\s*+(?:"([^"]*+)")?"""
    r"""|(?<![\w$:#])((?:r#)?[a-z_]\w*+(?:\s*+::\s*+(?:r#)?\w++)++)"""
    r"""|([{}])""")  # fmt: skip
_ARBRE = re.compile(r"::|[{},*]|\bas\s++(\w++)|(?:r#)?(\w++)")
_LIAISON = re.compile(r"\s|r#")


def _nettoyer(texte):
    """Le code sans ses commentaires, qui s'emboîtent ; de ses chaînes ne restent que celles qui peuvent nommer un fichier."""
    morceaux, ou = [], 0
    while m := _BRUIT.search(texte, ou):
        morceaux.append(texte[ou:m.start()])
        ou, dit = m.end(), m[0]
        if dit == "/*":
            creux = 1
            while creux and (borne := _REMARQUE.search(texte, ou)):
                creux, ou = creux + (1 if borne[0] == "/*" else -1), borne.end()
            ou = len(texte) if creux else ou
        elif m[1] is not None:  # une chaîne brute finit par autant de dièses
            fin = texte.find(f'"{m[1]}', ou)
            ou = fin + 1 + len(m[1]) if fin >= 0 else len(texte)
        chaine = m[1] is not None or dit[0] == '"'
        morceaux.append(dit if _NOM.fullmatch(dit) else '""' if chaine else " ")
    return "".join([*morceaux, texte[ou:]])


def _use(texte, retenus):
    """[(chemin, le nom qu'il donne ici)] : « a::{self, b as c, d::*} » → a (a), a::b (c), a::d (rien)."""
    out, pile, ici, nom = [], [], [], ""
    for m in _ARBRE.finditer(texte):
        dit, alias, mot = m[0], m[1], m[2]
        if alias:
            nom = alias
        elif dit == "*":
            nom = ""
        elif mot:
            debut = ici or list(pile[-1] if pile else ())
            ici = debut if mot == "self" and debut else [*debut, mot]
            nom = ici[-1]
        elif dit == "::":
            ici = ici or [*(pile[-1] if pile else [""])]  # « ::a » : une caisse, et rien d'ici
        elif dit == "{":
            if len(pile) == ETAGES:
                break
            pile.append(ici or list(pile[-1] if pile else ()))
            ici = []
        else:  # « , » ou « } »
            if ici:
                out.append((ici, nom))
            ici = []
            if dit == "}" and pile:
                pile.pop()
        if len(ici) > 2 * ETAGES or len(out) >= retenus:
            return out
    return [*out, (ici, nom)] if ici else out


def _depuis(chemin, dedans):
    """Ce chemin, tel que l'écrirait le module du fichier : dans un `mod tests { … }`, `super` est ce fichier même. Ce qui suit un type n'en
    nomme pas un module : « crate::a::Forme::neuve » → crate, a."""
    chemin, reste = list(chemin), list(dedans)
    if chemin[0] == "self" and chemin[1:2] == ["super"]:
        chemin.pop(0)
    if chemin[0] == "super":
        while reste and chemin and chemin[0] == "super":
            chemin.pop(0)
            reste.pop()
        if chemin[:1] != ["super"]:
            chemin = ["self", *reste, *chemin]
    elif chemin[0] == "self":
        chemin = ["self", *reste, *chemin[1:]]
    elif reste and chemin[0] not in ("crate", ""):
        chemin = ["", *chemin]
    fin = next((n for n, x in enumerate(chemin) if x[:1].isupper()), len(chemin))
    return chemin[:max(fin, 1)]


def cites(texte, retenus):
    """([ce qu'il nomme], s'il inclut un fichier dont le nom se calcule)."""
    out, ecrits, noms, calcule = [], [], {}, False
    creux, dedans, place = 0, [], ""  # les modules écrits sur place autour d'ici : (nom, à quelle accolade)
    for m in _JETON.finditer(_nettoyer(texte)):
        lieu, module, suite, use, caisse, sorte, inclus, chemin, borne = m.groups()
        autour = [nom for nom, _ in dedans]
        if lieu:
            place = lieu
        elif module and suite == ";":
            if not place:
                out.append(f"mod {'::'.join([*autour, module])}")
            elif not autour:  # sinon, Rust le cherche dans un dossier qui dépend du module sur place
                out.append(f"path {place}")
            place = ""
        elif module:
            creux, place = creux + 1, ""
            if len(dedans) < ETAGES:
                dedans.append((module, creux))
        elif use:
            for x, nom in _use(use, retenus):
                x = _depuis(x, autour)
                noms[nom] = x
                out.append("::".join(x))
            creux = max(0, creux + use.count("{") - use.count("}"))
        elif caisse:
            out.append(f"::{caisse}")
        elif inclus:
            out.append(f"lit {inclus}")
        elif chemin:
            ecrits.append((_LIAISON.sub("", chemin).split("::"), autour))
        elif borne == "{":
            creux += 1
        elif borne:
            if dedans and dedans[-1][1] == creux:
                dedans.pop()
            creux = max(0, creux - 1)
        elif not sorte and m[0].startswith("include"):
            calcule = True
    # Le premier nom d'un chemin du code est souvent celui qu'un `use` a fait venir : « use crate::a; … a::b::f() ».
    for x, autour in ecrits:
        venu = noms.get(x[0]) if x[0] not in ICI else None
        out.append("::".join([*venu, *x[1:]] if venu else _depuis(x, autour)))
    return [x for x in out if x.removeprefix("::").partition("::")[0] not in FOURNIES], calcule
