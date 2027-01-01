"""Ce qu'une machine jumelée peut faire pour un agent : une liste fermée, refusée par défaut. C'est ici qu'une capacité se branche.

Aucune ne l'est dans cette version : rien ne s'exécute sur une machine jumelée. Celle qui viendra apporte trois choses (docs/jumelage.md) :
  - ses gestes, pris dans LISTE, chacun avec la fonction qui refait ce qu'on lui demande clé par clé : `brancher("navigateur", {"ouvrir": refaire})` ;
  - de quoi les faire, dans le compagnon (`CAPACITES`, compagnon.py), que la machine accepte elle-même ;
  - le passage du travail, qui commence TOUJOURS par `controler`.

Il n'y a pas de geste « commande », et `brancher` refuse tout ce que LISTE ne nomme pas."""

from typing import NamedTuple

from atboard.jumelage import registre


class Capacite(NamedTuple):
    nom: str
    dit: str  # ce que l'accorder permet, pour le propriétaire
    gestes: tuple


LISTE = {
    "navigateur": Capacite("Navigateur", "un agent ouvre un navigateur à part, sur les adresses du projet seulement", ("ouvrir", "agir", "capturer", "tracer", "rendre")),
    "tests": Capacite("Tests", "les tests d'une PR y tournent, donc son code aussi", ("passer",)),
}
_branchees = {}  # capacité → {geste: fonction(ce qui est demandé) → la même chose refaite, ou ValueError}


def brancher(capacite, gestes):
    if capacite not in LISTE or not gestes or set(gestes) - set(LISTE[capacite].gestes):
        raise ValueError("cette capacité, ou l'un de ces gestes, n'est pas dans la liste")
    _branchees[capacite] = dict(gestes)


def branchee(capacite):
    return capacite in _branchees


def manque(machine, capacite):
    """Pourquoi cette machine ne peut pas le faire à l'instant, ou « »."""
    if not branchee(capacite):
        return "ce travail n'y est pas encore possible"
    if machine["etat"] != registre.JUMELEE:
        return "elle n'est plus jumelée"
    if capacite not in machine["capacites"]:
        return "tu ne le lui as pas accordé"
    if capacite not in machine["accepte"]:
        return "elle ne l'a pas accepté de son côté"
    if machine["arretee"]:
        return "elle a été arrêtée sur place"
    return "" if registre.en_ligne(machine) else "elle est hors ligne"


def lieux(capacite):
    """{identifiant: (nom, ce qui manque)} des machines où ce travail pourrait passer ; vide tant que la capacité n'est pas branchée."""
    return {ident: (m["infos"]["nom"], manque(m, capacite)) for ident, m in registre.machines(registre.JUMELEE).items()} if branchee(capacite) else {}


def controler(ident, capacite, geste, demande):
    """Ce qui est demandé, refait ; ValueError : pourquoi cela ne part pas. La seule porte d'un travail vers une machine."""
    machine = registre.machines().get(ident)
    if raison := manque(machine, capacite) if machine else "cette machine n'existe pas":
        raise ValueError(raison)
    if geste not in _branchees[capacite]:
        raise ValueError("ce geste n'existe pas")
    return _branchees[capacite][geste](demande)
