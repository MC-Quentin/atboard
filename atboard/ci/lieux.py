"""Où passent les tests d'une PR : chez GitHub (le défaut), sur cette machine, ou sur une machine associée au projet par ssh.
Une machine jumelée a déjà son nom de lieu, mais rien ne s'y exécute encore : aucune ne se propose.

Le projet a un lieu, que le propriétaire choisit dans la page (« Réglages », « Tests ») ; sinon celui de `[tests] lieu`, sinon GitHub. Une PR
peut avoir le sien, jusqu'à ce qu'elle se ferme. Un lieu disparu (une machine retirée) ne compte plus : c'est GitHub, la règle la plus stricte.

Ce choix change ce que la fusion accepte (pr/regles.py) : il ne se fait donc que dans la page, par le propriétaire. Aucune commande ne le donne à
un agent, et un réglage du dépôt n'y peut rien. Il est gardé dans `tests.json`, dans le dossier d'état."""

import os

from atboard.jumelage import capacites, registre
from atboard.socle import commun, reglages

GITHUB, ICI, MACHINE = "github", "ici", "ssh:"  # une machine associée : « ssh:<son nom> » (ci/machines.py)
JUMELEE = "jumelee:"  # une machine jumelée : « jumelee:<son identifiant> » (jumelage/registre.py). Aucune ne se propose tant que la capacité « tests » n'est pas branchée
PAGE, FICHIER, DEFAUT = "page", "fichier", "defaut"  # d'où vient le lieu du projet, comme pour les autres réglages (socle/ajustes.py)
GARDES = 200  # PR qui ont leur propre lieu, au plus


def lire():
    """{lieu, prs: {n°: lieu}, machines: {nom: ce qu'on en a vu}} tel que la page l'a gardé."""
    return commun.lire_json(reglages.TESTS) if reglages.TESTS else {}


def changer(faire):
    """Change ce qui est gardé, sous verrou. ValueError : cette page ne garde rien."""
    if reglages.ESSAI:
        raise ValueError("cette page est à l'essai : ce choix se fait depuis celle qui est installée")
    if not reglages.TESTS:
        raise ValueError("cette installation ne garde rien de réglé depuis la page")
    dossier = os.path.dirname(reglages.TESTS)
    os.makedirs(dossier, exist_ok=True)
    with commun.verrou(dossier, ".tests"):
        garde = commun.lire_json(reglages.TESTS)
        faire(garde)
        commun.ecrire_json(reglages.TESTS, garde)


def machines():
    """{nom: ce que la dernière vérification en a vu} des machines associées, dans l'ordre où elles ont été ajoutées."""
    return lire().get("machines") or {}


def de_machine(nom):
    return f"{MACHINE}{nom}"


def jumelees():
    """{lieu: (nom, ce qui manque)} des machines jumelées où des tests pourraient passer."""
    return {JUMELEE + ident: dit for ident, dit in capacites.lieux("tests").items()}


def manques(lieu):
    """Ce qui manque à cette machine, à l'instant si elle est jumelée, sinon selon sa dernière vérification ; vide : rien, ou ce n'en est pas une."""
    if lieu.startswith(JUMELEE):
        manque = jumelees().get(lieu, ("", ""))[1]
        return [manque] if manque else []
    return (machines().get(lieu.removeprefix(MACHINE)) or {}).get("manque") or [] if lieu.startswith(MACHINE) else []


def connus():
    """{lieu: son nom} de ceux qu'on peut choisir, dans l'ordre où la page les montre."""
    return {GITHUB: "GitHub", ICI: "Cette machine", **{de_machine(n): n for n in machines()}, **{lieu: dit[0] for lieu, dit in jumelees().items()}}


def nom(lieu):
    """Comme il se dit dans une phrase : « sur … »."""
    if lieu.startswith(JUMELEE):
        machine = registre.machines().get(lieu.removeprefix(JUMELEE))
        return machine["infos"]["nom"] if machine else "une machine retirée"
    return {GITHUB: "GitHub", ICI: "cette machine"}.get(lieu, lieu.removeprefix(MACHINE))


def du_projet():
    """(lieu, d'où il vient) du projet entier."""
    choisi, possibles = lire().get("lieu"), connus()
    if choisi in possibles:
        return choisi, PAGE
    return (reglages.TESTS_LIEU, FICHIER) if reglages.est_ecrit("tests", "lieu", str) and reglages.TESTS_LIEU in possibles else (GITHUB, DEFAUT)


def de(pr):
    """Le lieu où passent les tests de cette PR. Celle d'un fork reste chez GitHub, quoi qu'on ait choisi : son code vient de n'importe qui."""
    if pr.get("isCrossRepository"):
        return GITHUB
    choisi = (lire().get("prs") or {}).get(str(pr.get("number")))
    return choisi if choisi in connus() else du_projet()[0]


def propre(numero):
    """Cette PR a-t-elle un lieu à elle ?"""
    return (lire().get("prs") or {}).get(str(numero)) in connus()


def _verifier(lieu):
    if lieu is not None and lieu not in connus():
        raise ValueError("ce lieu n'existe pas")
    if manque := manques(lieu or ""):
        raise ValueError(f"{nom(lieu)} n'est pas prête : {manque[0]}")


def choisir(lieu):
    """Le lieu du projet ; None : le fichier de réglages, ou GitHub, en décide de nouveau."""
    _verifier(lieu)
    changer(lambda garde: garde.pop("lieu", None) if lieu is None else garde.update(lieu=lieu))


def choisir_pr(numero, lieu):
    """Le lieu de cette PR seulement ; None : comme le projet."""
    _verifier(lieu)
    if type(numero) is not int or numero <= 0:
        raise ValueError("PR inconnue")

    def faire(garde):
        siens = {n: x for n, x in (garde.get("prs") or {}).items() if n != str(numero)}
        garde["prs"] = dict([*siens.items(), *([(str(numero), lieu)] if lieu else [])][-GARDES:])

    changer(faire)


def oublier_closes(numeros):
    """Une PR fermée rend son choix : son numéro ne resservira pas."""
    closes = {str(n) for n in numeros} & set(lire().get("prs") or {})
    if closes:
        changer(lambda garde: garde.update(prs={n: x for n, x in (garde.get("prs") or {}).items() if n not in closes}))
