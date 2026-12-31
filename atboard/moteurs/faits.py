"""Ce qu'un programme dit d'un tour, réduit à quelques faits que `ecriture.py` sait ranger. Chaque traducteur (codex.py,
antigravity.py, vibe.py, declare.py) rend ceux-ci, et rien d'autre."""

import re
from typing import NamedTuple

TRAVAILLE, FINI, ARRETE, RATE = ETATS = ("travaille", "fini", "arrete", "rate")  # ceux d'un sous-agent
A_FAIRE, EN_COURS, FAITE = AVANCEES = ("a_faire", "en_cours", "faite")  # celles d'une étape
IDENT = re.compile(r"[A-Za-z0-9_-]{1,80}")  # celui d'un sous-agent : il passe dans une adresse de la page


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


class SousAgent(NamedTuple):
    """Un travail que l'agent a confié à un autre, tel que le dit son programme : la même description pour tous. Seul `ident` est dû ; ce
    qu'un programme ne dit pas reste vide, et la page n'en montre rien. Redit plus tard, il complète ce qu'on en savait."""

    ident: str
    mission: str = ""  # ce qui lui est demandé
    type: str = ""  # sa sorte, avec le nom que lui donne le programme
    etat: str = ""  # l'un d'ETATS
    actions: tuple = ()  # ses dernières, la plus récente à la fin
    resultat: str = ""  # sa conclusion
    duree: int = 0  # s de travail
    jetons: int = 0  # ceux de son dernier appel au modèle, contexte compris : le nombre qu'annonce Claude Code pour les siens

    def dit(self):
        """Ce qu'on en sait, et cela seul."""
        return {cle: valeur for cle, valeur in self._asdict().items() if valeur}


class Etapes(NamedTuple):
    """La liste que l'agent tient de ce qu'il a à faire, en entier : ((texte, l'une d'AVANCEES), …)."""

    liste: tuple


def sous_agent(dit):
    """Le `SousAgent` d'un dictionnaire venu d'ailleurs, un champ illisible laissé vide ; None sans identifiant qui serve."""
    if not isinstance(dit, dict) or not IDENT.fullmatch(str(dit.get("ident") or "")):
        return None
    texte = lambda cle: dit[cle].strip() if isinstance(dit.get(cle), str) else ""  # noqa: E731
    actions = dit.get("actions") if isinstance(dit.get("actions"), list | tuple) else ()
    return SousAgent(str(dit["ident"]), texte("mission"), texte("type"), texte("etat") if texte("etat") in ETATS else "", tuple(str(a) for a in actions)[-3:],
                     texte("resultat"), int(dit["duree"]) if type(dit.get("duree")) in (int, float) and dit["duree"] > 0 else 0, entier(dit.get("jetons")))  # fmt: skip


def etapes(dites):
    """Les `Etapes` d'une liste venue d'ailleurs ; None si aucune ne se lit."""
    lues = [(" ".join(x[0].split()), x[1]) for x in dites if isinstance(x, list | tuple) and len(x) == 2 and isinstance(x[0], str) and x[0].strip() and x[1] in AVANCEES] if isinstance(dites, list | tuple) else []
    return Etapes(tuple(lues)) if lues else None


def entier(valeur):
    return valeur if type(valeur) is int and valeur > 0 else 0
