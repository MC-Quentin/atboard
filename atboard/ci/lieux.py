"""Où passent les tests d'une PR : chez GitHub (le défaut), sur cette machine, ou sur une machine associée au projet.

Le projet a un lieu, que le propriétaire choisit dans la page (« Réglages », « Tests ») ; sinon celui de `[tests] lieu`, sinon GitHub. Une PR
peut avoir le sien, jusqu'à ce qu'elle se ferme. Un lieu disparu (une machine retirée) ne compte plus : c'est GitHub, la règle la plus stricte.

Ce choix change ce que la fusion accepte (pr/regles.py) : il ne se fait donc que dans la page, par le propriétaire. Aucune commande ne le donne à
un agent, et un réglage du dépôt n'y peut rien. Il est gardé dans `tests.json`, dans le dossier d'état."""

import os

from atboard.socle import commun, reglages

GITHUB, ICI = "github", "ici"
PAGE, FICHIER, DEFAUT = "page", "fichier", "defaut"  # d'où vient le lieu du projet, comme pour les autres réglages (socle/ajustes.py)
GARDES = 200  # PR qui ont leur propre lieu, au plus


def lire():
    """{lieu, prs: {n°: lieu}} tel que la page l'a gardé."""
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


def connus():
    """{lieu: son nom} de ceux qu'on peut choisir, dans l'ordre où la page les montre."""
    return {GITHUB: "GitHub", ICI: "Cette machine"}


def nom(lieu):
    """Comme il se dit dans une phrase : « sur … »."""
    return {GITHUB: "GitHub", ICI: "cette machine"}.get(lieu, lieu)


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


def oublier_closes(ouvertes):
    """Une PR fermée rend son choix : son numéro ne resservira pas."""
    if set((lire().get("prs") or {})) - {str(n) for n in ouvertes}:
        changer(lambda garde: garde.update(prs={n: x for n, x in (garde.get("prs") or {}).items() if n in {str(o) for o in ouvertes}}))
