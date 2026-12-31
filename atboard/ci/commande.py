"""La commande qui lance les tests d'un projet ailleurs que chez GitHub, et le risque que son module sait dire d'une PR.

Elle vient d'un module du projet (le point « tests », docs/modules.md), sinon de `[tests] commande`. L'outil n'en invente aucune : sans elle, la
page montre laquelle écrire, d'après ce que le dépôt contient."""

import json
import os
import shlex
from typing import NamedTuple

from atboard.socle import commun, modules, reglages


class Voulue(NamedTuple):
    commande: tuple = ()
    preparer: tuple = ()
    risque: str = ""  # celui que dit le module ; vide : il n'en dit rien


def _mots(x):
    return tuple(x) if isinstance(x, (list, tuple)) and x and all(isinstance(m, str) and m for m in x) else ()


def pour(commit, fichiers):
    """Celle de ce commit. `fichiers` : ceux que la PR change, ou None si on l'ignore. Le premier module qui dit quelque chose l'emporte."""
    commande, preparer, risque = reglages.TESTS_COMMANDE, reglages.WT_PREPARER, ""
    for dit in modules.rassembler("tests", commit, fichiers):
        if not isinstance(dit, dict):
            continue
        commande = _mots(dit.get("commande")) or commande
        preparer = _mots(dit.get("preparer")) if "preparer" in dit else preparer
        risque = dit.get("risque") if dit.get("risque") in reglages.RISQUES else ""
        break
    return Voulue(commande, preparer, risque)


def connue():
    """Le projet a-t-il de quoi lancer ses tests ? Un module ne le dit qu'au moment de lancer : on le croit."""
    return bool(reglages.TESTS_COMMANDE) or modules.branches("tests")


def en_mots(commande):
    return shlex.join(commande)


def _du_paquet(texte, ici):
    try:
        scripts = json.loads(texte).get("scripts") or {}
    except (ValueError, AttributeError):
        return None
    outil = next((nom for fichier, nom in (("pnpm-lock.yaml", "pnpm"), ("yarn.lock", "yarn"), ("bun.lock", "bun")) if ici(fichier)), "npm")
    return [outil, "run", "test"] if "test" in scripts else None


def conseil():
    """La commande à proposer pour ce dépôt, d'après les fichiers de son arbre principal ; un exemple quand rien ne la dit."""
    ici = lambda nom: os.path.exists(f"{reglages.MAIN}/{nom}")  # noqa: E731
    lu = lambda nom: commun.lire(f"{reglages.MAIN}/{nom}")  # noqa: E731
    if ici("package.json") and (trouve := _du_paquet(lu("package.json"), ici)):
        return trouve
    if any(ligne.startswith("test:") for ligne in lu("Makefile").splitlines()):
        return ["make", "test"]
    for fichier, commande in (("Cargo.toml", ["cargo", "test"]), ("go.mod", ["go", "test", "./..."]), ("pytest.ini", ["python3", "-m", "pytest"]), ("tests/__init__.py", ["python3", "-m", "unittest", "discover"])):
        if ici(fichier):
            return commande
    return ["python3", "-m", "pytest"] if "pytest" in lu("pyproject.toml") else ["./tests.sh"]


def a_ecrire():
    """Les lignes à mettre dans le fichier de réglages."""
    return f"[tests]\ncommande = {json.dumps(conseil(), ensure_ascii=False)}"
