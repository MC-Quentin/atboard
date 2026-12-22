"""Ce qu'un programme dit d'un tour, réduit à quelques faits que `ecriture.py` sait ranger. Chaque traducteur (codex.py,
antigravity.py, vibe.py) rend ceux-ci, et rien d'autre."""

from typing import NamedTuple


class Fil(NamedTuple):
    """L'identifiant de la conversation chez ce programme : de quoi la reprendre."""

    ident: str


class Modele(NamedTuple):
    nom: str


class Texte(NamedTuple):
    texte: str


class Outil(NamedTuple):
    """Une action commence. `nom` et `entree` sont ceux qu'aurait un outil de Claude Code : la page en tire la même ligne."""

    ident: str
    nom: str
    entree: dict


class Rendu(NamedTuple):
    ident: str
    texte: str
    rate: bool


class Usage(NamedTuple):
    """Les jetons de ce tour : lus pour la première fois, relus du cache, écrits."""

    lus: int
    relus: int
    ecrits: int


class Erreur(NamedTuple):
    texte: str


def entier(valeur):
    return valeur if type(valeur) is int and valeur > 0 else 0
