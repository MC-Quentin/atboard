"""Les paquets d'un dépôt, d'après leurs manifestes : où ils sont, leur nom, ceux dont ils disent dépendre, par où l'on y entre.

Un manifeste se lit, il ne s'exécute pas : d'un `setup.py`, on sait seulement qu'un paquet est là. Celui qui est abîmé ou fait exprès ne dit
rien, et n'empêche pas de lire les autres."""

import configparser
import json
import re
import tomllib
from typing import NamedTuple

from atboard.impact.lieux import au_dessus, dossier_de

NPM, PIP, RUST, GO, PHP = "npm", "python", "rust", "go", "php"
ESPACE = "espace"  # la racine d'un espace de travail Cargo qui n'est pas elle-même une caisse
MARQUES = ("setup.py", "pom.xml", "build.gradle", "build.gradle.kts", "Package.swift", "pubspec.yaml", "mix.exs")  # un paquet est là, on n'en sait pas plus
ECARTES = {"node_modules", "vendor", "third_party", "bower_components", ".yarn", ".venv", "venv", "site-packages"}  # le code des autres
DE_TEST = {"test", "tests", "__tests__", "spec", "specs", "e2e", "testing", "testdata", "fixtures", "__fixtures__", "__mocks__"}
ETAGES = 12  # d'un objet JSON imbriqué, au plus
DOSSIERS = 40  # qu'un dossier sans paquet fait de composants, au plus
_TEST = re.compile(r"(?:test_.*|.*_test|conftest)\.pyi?|.*[.-](?:test|spec|e2e|cy)\.[cm]?[jt]sx?|(?:tests|test_.*|.*_tests?)\.rs")


class Paquet(NamedTuple):
    dossier: str  # « packages/ui »
    genre: str
    nom: str  # celui de son manifeste ; vide : il n'en dit pas
    manifeste: str
    veut: frozenset  # les noms dont il dit dépendre
    entrees: dict  # npm : « exports », « main », « imports »… tels qu'écrits ; Cargo : ce que dit `_cargo`


def decouper(code, paquets):
    """Les dossiers qui font chacun un composant là où aucun paquet ne découpe : dans un dossier de premier niveau, le premier étage où le code se
    partage entre plusieurs (« src/app/ventes », « src/app/stock »). Il reste entier s'il porte des paquets, s'il est de test, ou si ce serait le
    mettre en miettes. `code` : les fichiers de code ; `paquets` : les dossiers des manifestes."""
    pleins, sous = {dossier_de(c) for c in code}, {}
    for dossier in pleins:
        for ici in au_dessus(dossier):
            if ici:
                sous.setdefault(dossier_de(ici), set()).add(ici)
    portent, out = {p.partition("/")[0] for p in paquets}, set()
    dedans = lambda ici: {d for d in sous.get(ici, ()) if d.rpartition("/")[2] not in DE_TEST}  # noqa: E731
    for ici in sous.get("", set()) - portent - DE_TEST:
        siens = dedans(ici)
        while len(siens) == 1 and ici not in pleins:  # un étage qui ne fait que mener au suivant
            (ici,) = siens
            siens = dedans(ici)
        if 2 <= len(siens) <= DOSSIERS:
            out |= siens
    return out


def est_un_test(chemin):
    """Un fichier que lance un programme de tests, d'après son nom, `__tests__`, ou le dossier `tests` d'une caisse."""
    etages = chemin.split("/")
    return bool(_TEST.fullmatch(etages[-1])) and etages[-1] != "conftest.py" or "__tests__" in etages[:-1] or etages[-2:-1] == ["tests"] and etages[-1].endswith(".rs") and etages[-1] != "mod.rs"


def sert_aux_tests(chemin):
    return est_un_test(chemin) or not DE_TEST.isdisjoint(chemin.split("/")[:-1]) or chemin.endswith("conftest.py")


def ecarte(chemin):
    return not ECARTES.isdisjoint(chemin.split("/")[:-1])


def _table(x, *cles):
    for cle in cles:
        x = x.get(cle) if isinstance(x, dict) else None
    return x if isinstance(x, dict) else {}


def _texte(x):
    return x if isinstance(x, str) and len(x) <= 300 else ""


def normal(nom):
    """Un nom de paquet Python : « Mon_Paquet » et « mon-paquet » sont le même."""
    return re.sub(r"[-_.]+", "-", nom).lower()


def _exigences(liste):
    """« acme-core[x]>=1.2 ; python_version > '3' » → « acme-core »."""
    return {normal(m[0]) for x in (liste if isinstance(liste, list) else ()) if (m := re.match(r"[A-Za-z0-9][\w.-]*", _texte(x).strip()))}


def _package_json(texte):
    d = json.loads(texte)
    veut = {nom for cle in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies") for nom in _table(d, cle)}
    nom = _texte(_table(d) and d.get("name"))
    if not (nom or veut or _table(d, "scripts")):  # « {"type": "module"} » dit comment lire un dossier, pas qu'un paquet y est
        return None
    return NPM, nom, veut, {cle: d[cle] for cle in ("exports", "imports", "source", "module", "main", "types", "typings", "svelte") if cle in d}


def _pyproject(texte):
    d = tomllib.loads(texte)
    projet, poetry = _table(d, "project"), _table(d, "tool", "poetry")
    if not (projet or poetry or _table(d, "build-system")):  # les seuls réglages d'un outil
        return None
    veut = _exigences(projet.get("dependencies"))
    for groupe in [*_table(projet, "optional-dependencies").values(), *_table(d, "dependency-groups").values()]:
        veut |= _exigences(groupe)
    for groupe in [poetry, *_table(poetry, "group").values()]:
        veut |= {normal(nom) for cle in ("dependencies", "dev-dependencies") for nom in _table(groupe, cle)}
    return PIP, normal(_texte(projet.get("name")) or _texte(poetry.get("name"))), veut, {}


def _setup_cfg(texte):
    d = configparser.ConfigParser(interpolation=None, strict=False)
    d.read_string(texte)
    if not d.has_section("metadata"):
        return None
    return PIP, normal(d.get("metadata", "name", fallback="")), _exigences(d.get("options", "install_requires", fallback="").split("\n")), {}


def _caisses_dites(table):
    """{le nom qu'elle y a: (sa caisse, son dossier ou « », si c'est l'espace de travail qui le dit)} d'une table de dépendances."""
    out = {}
    for nom, dit in table.items():
        dit = dit if isinstance(dit, dict) else {}
        out[nom] = _texte(dit.get("package")) or nom, _texte(dit.get("path")), dit.get("workspace") is True
    return out


def _cargo(texte):
    """`caisses` : celles dont elle dépend. `lib`, `bins` : par où l'on y entre, si elle le dit. `espace` : ce que la racine d'un espace de travail
    dit pour toutes celles qu'elle réunit."""
    d = tomllib.loads(texte)
    espace = {"espace": _caisses_dites(_table(d, "workspace", "dependencies"))} if "workspace" in d else {}
    if not _table(d, "package"):
        return (ESPACE, "", (), espace) if espace else None
    lieux, dites = [d, *(x for x in _table(d, "target").values() if isinstance(x, dict))], {}
    for lieu in lieux:
        for cle in ("dependencies", "dev-dependencies", "build-dependencies"):
            dites.update(_caisses_dites(_table(lieu, cle)))
    lib, bins = _table(d, "lib"), d.get("bin")
    entrees = {**espace, "caisses": dites, "lib": (_texte(lib.get("name")), _texte(lib.get("path"))), "bins": tuple(filter(None, (_texte(_table(x).get("path")) for x in (bins if isinstance(bins, list) else ()))))}
    return RUST, _texte(d["package"].get("name")), {caisse for caisse, _, _ in dites.values()}, entrees


def _go_mod(texte):
    nom = re.search(r"^module[ \t]++\"?([^\s\"]++)", texte, re.M)
    return (GO, nom[1], set(re.findall(r"^(?:require[ \t]++)?[ \t]*+([\w.~/-]++)[ \t]++v\d", texte, re.M)), {}) if nom else None


def _composer(texte):
    d = json.loads(texte)
    return PHP, _texte(_table(d) and d.get("name")), {*_table(d, "require"), *_table(d, "require-dev")}, {}


LECTEURS = {"package.json": _package_json, "pyproject.toml": _pyproject, "setup.cfg": _setup_cfg, "Cargo.toml": _cargo, "go.mod": _go_mod, "composer.json": _composer}


def est_un_manifeste(chemin):
    """Celui d'un paquet du projet : ni du code des autres, ni un faux dépôt gardé pour des tests."""
    dossier, _, nom = chemin.rpartition("/")
    return (nom in LECTEURS or nom in MARQUES) and not ecarte(chemin) and DE_TEST.isdisjoint(dossier.split("/"))


def lire(chemin, octets):
    """(genre, nom, ceux dont il dit dépendre, ses entrées), ou None."""
    try:
        return LECTEURS[chemin.rpartition("/")[2]](octets.decode("utf-8", "replace").removeprefix("\ufeff"))
    except (ValueError, TypeError, AttributeError, KeyError, RecursionError, configparser.Error):
        return None


# ── Les raccourcis de TypeScript ──────────────────────────────────────────────────────────────

_JSONC = re.compile(r'"[^"\\\n]*+(?:\\.[^"\\\n]*+)*+"?|//[^\n]*+|/\*[^*]*+(?:\*(?!/)[^*]*+)*+(?:\*/|\Z)', re.S)
_VIRGULE = re.compile(r'("[^"\\\n]*+(?:\\.[^"\\\n]*+)*+"?)|,(?=\s*+[}\]])', re.S)


def est_un_tsconfig(chemin):
    """`tsconfig.json`, ceux qu'il réunit, et le paquet qui porte d'ordinaire celui de tous."""
    nom = chemin.rpartition("/")[2]
    return nom.endswith(".json") and not ecarte(chemin) and (nom.startswith(("tsconfig", "jsconfig")) or bool(re.search(r"(?:tsconfig|typescript-config|config-typescript)/[^/]+$", chemin)))


def lire_tsconfig(octets):
    """(ce qu'il prolonge, « baseUrl » ou None, {motif: cibles}), ou None. Il porte des commentaires et des virgules en trop."""
    try:
        texte = _JSONC.sub(lambda m: m[0] if m[0][0] == '"' else " ", octets.decode("utf-8", "replace").removeprefix("\ufeff"))
        d = json.loads(_VIRGULE.sub(lambda m: m[1] or "", texte))
    except (ValueError, RecursionError):
        return None
    options, suite = _table(d, "compilerOptions"), d.get("extends") if isinstance(d, dict) else None
    paths = {motif: tuple(filter(None, map(_texte, cibles))) for motif, cibles in _table(options, "paths").items() if isinstance(cibles, list)}
    return tuple(filter(None, map(_texte, suite if isinstance(suite, list) else [suite]))), _texte(options.get("baseUrl")) or None, paths


def chemins_dits(x, etage=0):
    """Les chemins d'une entrée de package.json, conditions (« import », « default »…) comprises, dans l'ordre où elles sont écrites."""
    if isinstance(x, str):
        yield x
    elif etage < ETAGES and isinstance(x, (dict, list)):
        for y in x.values() if isinstance(x, dict) else x:
            yield from chemins_dits(y, etage + 1)
