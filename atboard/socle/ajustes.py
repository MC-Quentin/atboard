"""Les réglages que le propriétaire ajuste dans la page, sans toucher au fichier de réglages ni réinstaller.

D'où vient une valeur, dans l'ordre : ce qu'il a réglé dans la page, sinon le fichier de réglages, sinon le défaut de l'outil. La page dit
laquelle compte, et revient d'un geste à celle d'en dessous. Ce qu'il règle tient dans un fichier de l'état (`reglages.AJUSTES`), relu à
chaque fois : la page, les minuteurs et les commandes voient le changement tout de suite.

LISTE est fermée : elle seule dit ce qui s'ajuste ainsi. Des nombres et des oui ou non qui changent un comportement ; jamais un chemin, une
commande, un accès, un jeton ni une adresse, qui restent à qui tient la machine.

Pour en ajouter un : une ligne dans LISTE, sous le nom « section.clé » qu'il a dans le fichier de réglages, et `valeur("section.clé")` là où
le code lisait la constante de reglages.py. La page le montre par `ajustesHtml` (page/js/ajustes.js)."""

import os
from typing import NamedTuple

from atboard.socle import commun, reglages

PAGE, FICHIER, DEFAUT = "page", "fichier", "defaut"


class Ajuste(NamedTuple):
    constante: str  # ce que reglages.py en a lu : la valeur du fichier, sinon le défaut ; son genre est celui qu'on accepte
    nom: str
    minimum: int = 0
    maximum: int = 0
    unite: str = ""
    eteint: bool = False  # 0 l'éteint
    propose: int = 0  # éteint au départ : la valeur que la page suggère (au moins le double de `pas_sous`)
    pas_sous: str = ""  # un autre réglage de la liste, au-dessous duquel celui-ci n'a pas de sens


LISTE = {
    "taches.menage": Ajuste("MENAGE_JOURS", "Archiver après", 0, 60, "jours", eteint=True, propose=2),
    "seuils.alerte": Ajuste("SEUIL_ALERTE", "Alerte", 0, 10_000, "$", eteint=True, propose=50),
    "seuils.arret": Ajuste("SEUIL_ARRET", "Arrêt", 0, 10_000, "$", eteint=True, propose=100, pas_sous="seuils.alerte"),
    "pr.validation": Ajuste("VALIDATION", "Essayer et valider avant la CI"),
    "apercu.seul": Ajuste("APERCU_SEUL", "Préparer d'avance l'aperçu d'une PR"),
    "apercu.agent_delai": Ajuste("APERCU_AGENT_DELAI", "Un agent attend, entre deux neufs", 0, 1440, "min", eteint=True, propose=10),
    "apercu.agent_par_jour": Ajuste("APERCU_AGENT_PAR_JOUR", "Aperçus neufs par tâche, en 24 h", 0, 200, eteint=True, propose=10),
    "charge.reserve": Ajuste("RESERVE", "Mémoire à laisser libre", 0, 1_000_000, "Mo", eteint=True, propose=1500),
    "tests.delai": Ajuste("TESTS_DELAI", "Durée au plus", 1, 360, "min"),
    "minutes.alerte": Ajuste("MINUTES_ALERTE", "Prévenir à", 0, 100, "%", eteint=True, propose=80),
    "minutes.incluses": Ajuste("MINUTES_INCLUSES", "Forfait, si GitHub ne le dit pas", 1, 1_000_000, "min"),
    "lab.actif": Ajuste("LAB", "Allumé"),
    "jumelage.actif": Ajuste("JUMELAGE_ACTIF", "Jumeler des machines"),
    "lab.accord": Ajuste("LAB_ACCORD", "Un appareil reste prêt", 5, 480, "min"),
}


def _refus(x, voulu):
    """Pourquoi cette valeur ne va pas à ce réglage ; None si elle va."""
    if isinstance(getattr(reglages, x.constante), bool):
        return None if isinstance(voulu, bool) else f"« {x.nom} » se règle par oui ou non"
    if type(voulu) is not int:
        return f"« {x.nom} » veut un nombre entier"
    if not x.minimum <= voulu <= x.maximum:
        return f"« {x.nom} » va de {x.minimum} à {x.maximum}" + (" (0 : éteint)" if x.eteint else "")
    return None


def _dessous(cle):
    """(valeur, d'où elle vient) sans la page. Hors de ses bornes, celle du fichier est ramenée à la plus proche."""
    x, lue = LISTE[cle], getattr(reglages, LISTE[cle].constante)
    if not isinstance(lue, bool):
        lue = min(max(lue, x.minimum), x.maximum)
    return lue, FICHIER if reglages.est_ecrit(*cle.split("."), type(lue)) else DEFAUT


def _poses():
    """{clé: valeur} de ce que la page a réglé. Une clé partie de la liste, ou une valeur qui n'y va plus, ne compte pas."""
    lus = commun.lire_json(reglages.AJUSTES) if reglages.AJUSTES else {}
    return {cle: lus[cle] for cle, x in LISTE.items() if cle in lus and _refus(x, lus[cle]) is None}


def valeur(cle):
    poses = _poses()
    return poses[cle] if cle in poses else _dessous(cle)[0]


def dire(section=""):
    """Ce que la page montre de chacun : sa valeur, d'où elle vient, et celle qui reviendrait (`retour`) si la page n'en disait plus rien."""
    poses, out = _poses(), []
    en_cours = {cle: poses.get(cle, _dessous(cle)[0]) for cle in LISTE}
    for cle, x in LISTE.items():
        if section and cle.split(".")[0] != section:
            continue
        dessous, source = _dessous(cle)
        out.append({"cle": cle, "nom": x.nom, "minimum": x.minimum, "maximum": x.maximum, "unite": x.unite, "eteint": x.eteint,
                    "propose": min(x.maximum, max(x.propose, 2 * en_cours.get(x.pas_sous, 0))), "valeur": en_cours[cle], "source": PAGE if cle in poses else source,
                    "retour": {"valeur": dessous, "source": source} if cle in poses else None})  # fmt: skip
    return out


def regler(voulus):
    """Garde ces valeurs ({clé: valeur}), toutes ou aucune ; None rend un réglage au fichier, ou au défaut. Une valeur qui redit la leur
    ne se garde pas non plus : ils continuent d'en décider. ValueError : pourquoi pas."""
    if reglages.ESSAI:
        raise ValueError("cette page est à l'essai : ce réglage se change depuis celle qui est installée")
    if not reglages.AJUSTES:
        raise ValueError("cette installation ne garde rien de réglé depuis la page")
    if not isinstance(voulus, dict) or not voulus or set(voulus) - set(LISTE):
        raise ValueError("ce réglage ne s'ajuste pas depuis la page")
    dossier = os.path.dirname(reglages.AJUSTES)
    os.makedirs(dossier, mode=0o755, exist_ok=True)
    with commun.verrou(dossier, ".ajustes"):
        poses = _poses()
        for cle, voulu in voulus.items():
            if voulu is not None and (refus := _refus(LISTE[cle], voulu)):
                raise ValueError(refus)
            if voulu is None or voulu == _dessous(cle)[0]:
                poses.pop(cle, None)
            else:
                poses[cle] = voulu
        _accorder({cle: poses.get(cle, _dessous(cle)[0]) for cle in LISTE})
        commun.ecrire_json(reglages.AJUSTES, poses)


def _accorder(ensemble):
    for cle, x in LISTE.items():
        ici, autre = ensemble[cle], ensemble.get(x.pas_sous)
        if ici and autre and ici < autre:
            raise ValueError(f"« {x.nom} » ({ici} {x.unite}) ne peut pas être sous « {LISTE[x.pas_sous].nom} » ({autre} {x.unite})")
