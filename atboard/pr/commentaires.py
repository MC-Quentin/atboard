"""Un fichier a-t-il changé ailleurs que dans ses commentaires ? Au moindre doute, la réponse est oui.

Les deux versions se lisent ensemble, ligne à ligne : ce qui n'a pas changé dit seulement où l'on est (code, commentaire,
texte, gabarit) ; ce qui a changé doit laisser, commentaires ôtés, exactement le même code des deux côtés.

Un `/` peut ouvrir une expression régulière ou diviser, et le caractère d'avant ne le dit pas toujours. Plutôt que de parier, on suit
les DEUX lectures : une lecture impossible s'éteint d'elle-même, et toutes celles qui restent doivent conclure pareil.

Lus : .ts .mts .cts .js .mjs .cjs, .css, et les blocs <script> et <style> d'un composant (.svelte, .vue : son balisage, commentaires HTML
compris, compte comme du code). Tout autre fichier, ajouté, retiré ou illisible, compte comme du code.
Limite connue : un outil qui lit aussi les commentaires (Tailwind y cherche des noms de classe) n'est pas suivi. Un nom de classe
écrit là et nulle part ailleurs, pour un nom composé à l'exécution, ne serait pas vu.
"""

import re

SCRIPTS = (".ts", ".mts", ".cts", ".js", ".mjs", ".cjs")
COMPOSANTS = (".svelte", ".vue")  # du balisage, avec des blocs <script> et <style>
TAILLE, LECTURES = 4 << 20, 16
# Un commentaire que le build lit (`@vite-ignore`, `#__PURE__`, `//# sourceMappingURL`) n'en est pas un.
AGIT = re.compile(r"@|#__|^#")


class Doute(Exception):
    """On ne sait pas lire ce fichier : il compte comme du code."""


# ── JavaScript et TypeScript ───────────────────────────────────────────────────────────────────
# Un état : (mode, gabarits ouverts, ce qui précède). Mode : "" le code, "*" un commentaire, ou le guillemet ouvert.
# Ce qui précède un `/` : "valeur" (il divise), "signe" (il ouvre une expression régulière), "?" (les deux se suivent).

DEBUT = ("", (), "?")
MOT, BLANC = re.compile(r"[\w$]+"), re.compile(r"\s+")
REGEX = re.compile(r"/(?![/*])(?:[^\\/\[]|\\.|\[(?:[^\\\]]|\\.)*\])+/[\w$]*")
TEXTES = {q: re.compile(rf"\\.|[^\\{q}]+|{q}") for q in "'\""}
GABARIT = re.compile(r"\\.|`|\$\{|[^\\`$]+|\$")
# Après un de ces mots, une expression régulière est permise ; après tout autre nom, `/` divise.
MOTS = frozenset("return typeof instanceof in of new delete void throw case do else await yield extends default as is satisfies async keyof".split())


def lire_script(etat, ligne):
    """{(état à la fin de la ligne, code qui reste)} : toutes les lectures possibles."""
    finies, voies = set(), [(*etat, 0, "")]
    while voies:
        mode, gabarits, avant, i, code = voies.pop()
        while i < len(ligne):
            if mode == "*":
                fin = ligne.find("*/", i)
                dit = ligne[i:] if fin < 0 else ligne[i:fin]
                code += (dit if AGIT.search(dit) else "") + " "
                mode, i = ("*", len(ligne)) if fin < 0 else ("", fin + 2)
                continue
            if mode:
                m = (GABARIT if mode == "`" else TEXTES[mode]).match(ligne, i)
                lu = m[0] if m else ligne[i:]  # une barre oblique inversée en bout de ligne : le texte continue dessous
                i += len(lu)
                code += lu
                if lu == mode:
                    mode, avant = "", "valeur"
                elif lu == "${" and mode == "`":
                    mode, gabarits, avant = "", (*gabarits, 0), "signe"
                continue
            c = ligne[i]
            if ligne.startswith("//", i):
                code += ligne[i:] if AGIT.search(ligne[i + 2 :]) else ""
                i = len(ligne)
            elif ligne.startswith("/*", i):
                mode, i = "*", i + 2
            elif c == "/":
                motif = REGEX.match(ligne, i) if avant != "valeur" else None
                if motif:
                    voies.append((mode, gabarits, "valeur", motif.end(), code + motif[0]))
                if avant == "signe":
                    break  # suivie par l'autre voie, si elle existe
                code, avant, i = code + c, "signe", i + 1
            elif c in "'\"`":
                mode, code, i = c, code + c, i + 1
            elif m := BLANC.match(ligne, i):
                code, i = code + m[0], m.end()
            elif m := MOT.match(ligne, i):
                code, i, avant = code + m[0], m.end(), "?" if m[0] in MOTS else "valeur"
            else:
                if c == "{" and gabarits:
                    gabarits = (*gabarits[:-1], gabarits[-1] + 1)
                elif c == "}" and gabarits:
                    mode, gabarits = ("`", gabarits[:-1]) if gabarits[-1] == 0 else ("", (*gabarits[:-1], gabarits[-1] - 1))
                double = c in "+-" and ligne.startswith(c, i + 1)
                avant = "valeur" if c == "]" else "signe" if c in "(,=:[{&|;*%~^<?+-" and not double else "?"
                code, i = code + c * (1 + double), i + 1 + double
        else:
            if mode in TEXTES and not ligne.endswith("\\"):
                continue  # un texte ne passe pas la ligne : cette lecture était fausse
            finies.add(((mode, gabarits, avant), code + "\n" if mode in ("`", "'", '"') else code.rstrip()))
        if len(voies) > LECTURES:
            raise Doute("trop de lectures possibles")
    return finies


# ── CSS ────────────────────────────────────────────────────────────────────────────────────────

ADRESSE = re.compile(r"url\(\s*(?![\"'\s])[^)]*(\)?)", re.I)


def lire_style(mode, ligne):
    i, code = 0, ""
    while i < len(ligne):
        if mode == "*":
            fin = ligne.find("*/", i)
            mode, i, code = ("*", len(ligne), code) if fin < 0 else ("", fin + 2, code + " ")
        elif mode:
            m = TEXTES[mode].match(ligne, i)
            lu = m[0] if m else ligne[i:]
            mode, i, code = "" if lu == mode else mode, i + len(lu), code + lu
        elif ligne.startswith("/*", i):
            mode, i = "*", i + 2
        elif m := ADRESSE.match(ligne, i):
            if not m[1]:
                raise Doute("adresse sur plusieurs lignes")
            i, code = m.end(), code + m[0]
        else:
            lu = ligne[i : i + 2] if ligne[i] == "\\" else ligne[i]
            mode, i, code = lu if lu in TEXTES else "", i + len(lu), code + lu
    if mode in TEXTES and not ligne.endswith("\\"):
        return set()
    return {(mode, code + "\n" if mode in TEXTES else code.rstrip())}


# ── Svelte : son balisage au mot près, ses deux blocs comme ci-dessus ──────────────────────────

OUVRE_SCRIPT, OUVRE_STYLE = re.compile(r"<script(\s[^<>]*)?>"), "<style>"


def lire_composant(etat, ligne):
    bloc, dedans = etat
    if bloc:
        ferme, lire = ("</script", lire_script) if bloc == "script" else ("</style", lire_style)
        if ferme not in ligne.lower():
            return {((bloc, e), code) for e, code in lire(dedans, ligne)}
        if ligne != ferme + ">":
            raise Doute("bloc fermé ailleurs qu'en début de ligne")
        return {(("", None), ligne)} if (dedans[0] if bloc == "script" else dedans) == "" else set()
    if OUVRE_SCRIPT.fullmatch(ligne):
        return {(("script", DEBUT), ligne)}
    if ligne == OUVRE_STYLE:
        return {(("style", ""), ligne)}
    if "<script" in ligne.lower() or "<style" in ligne.lower():
        raise Doute("bloc ouvert ailleurs qu'en début de ligne")
    return {(("", None), ligne + "\n")}


# ── Les deux versions ensemble ─────────────────────────────────────────────────────────────────


def lire_bloc(lire, etat, lignes):
    """{(état, lignes de code qui restent)} après ces lignes ; une ligne vide, ou faite d'un commentaire, ne reste pas."""
    lectures = {(etat, ())}
    for ligne in lignes:
        lectures = {(apres, (*code, reste) if reste else code) for e, code in lectures for apres, reste in lire(e, ligne)}
        if len(lectures) > LECTURES:
            raise Doute("trop de lectures possibles")
    return lectures


def lecteur(chemin):
    if chemin.endswith(SCRIPTS):
        return lire_script, DEBUT
    if chemin.endswith(".css"):
        return lire_style, ""
    if chemin.endswith(COMPOSANTS):
        return lire_composant, ("", None)
    raise Doute("un fichier dont on ne connaît pas les commentaires")


def decouper(differences):
    """[(ligne commune ou None, retirées, ajoutées)] d'un `git diff` à contexte entier."""
    if len(differences) > TAILLE:
        raise Doute("trop long")
    try:
        texte = differences.decode("utf-8")
    except UnicodeDecodeError:
        raise Doute("pas du texte") from None
    if re.search("[\r\u2028\u2029]", texte):  # d'autres fins de ligne : un commentaire finirait sans qu'on le voie
        raise Doute("fins de ligne")
    lignes = texte.split("\n")
    debuts = [k for k, x in enumerate(lignes) if x.startswith("@@")]
    if len(debuts) != 1:
        raise Doute("différences illisibles")
    out, moins, plus = [], [], []
    for x in lignes[debuts[0] + 1 : -1]:
        if x[:1] in ("-", "+"):
            (moins if x[0] == "-" else plus).append(x[1:])
        elif x[:1] in (" ", ""):
            out += [(None, moins, plus)] * bool(moins or plus) + [(x[1:], (), ())]
            moins, plus = [], []
        elif x[0] != "\\":  # « \ No newline at end of file »
            raise Doute("différences illisibles")
    return out + [(None, moins, plus)] * bool(moins or plus)


def code_change(chemin, differences):
    """Ce `git diff -U<tout>` d'un fichier change-t-il autre chose que ses commentaires ?"""
    try:
        lire, debut = lecteur(chemin)
        etats = {debut}
        for commune, moins, plus in decouper(differences):
            if commune is not None:
                etats = {apres for e in etats for apres, _ in lire(e, commune)}
            else:
                if any(x in ligne for ligne in (*moins, *plus) for x in ("<!--", "-->")):
                    raise Doute("commentaire HTML")
                suite = set()
                for e in etats:
                    avant, apres = lire_bloc(lire, e, moins), lire_bloc(lire, e, plus)
                    if not avant or not apres:
                        continue  # impossible d'un côté : ce n'était pas la bonne lecture, les deux versions sont du code valide
                    if len(avant) > 1 or avant != apres:
                        return True
                    suite.add(next(iter(avant))[0])
                etats = suite
            if not etats or len(etats) > LECTURES:
                raise Doute("aucune lecture sûre")
    except Doute:
        return True
    return False
