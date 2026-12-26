"""Ce que l'outil retient de chaque tâche devant ses seuils (`reglages.SEUILS`), écrit par le relevé et par les gestes du propriétaire.

    {"alerte": le seuil d'alerte au dernier relevé,
     "taches": {nom: {"cree":   la tâche dont il s'agit : un nom peut resservir,
                      "alerte": ce qu'elle coûtait quand l'alerte a été donnée, ou tue,
                      "base":   ce qu'elle coûtait au dernier accord ; le prochain arrêt est une tranche plus loin,
                      "arret":  {"t", "vu", "montant", "part", "au_moins", "etat", "raison", "rendu"}}}}

`arret.etat` : « arrete » ; « demande », une question ou une autorisation est ouverte, l'agent ne dépense plus et on n'y touche pas ;
« rate », l'arrêt n'a pas pris (`raison`), le prochain relevé recommence. `t` : depuis quand ; `vu` : le dernier relevé qui l'a constaté.
`rendu` : son dernier message n'avait pas été lu."""

import contextlib
import copy
import os

from atboard.socle import commun, reglages


def _lire():
    lu = commun.lire_json(reglages.SEUILS)
    return {"alerte": lu.get("alerte"), "taches": lu["taches"] if isinstance(lu.get("taches"), dict) else {}}


def _cree(nom):
    return commun.lire_json(f"{reglages.REGISTRE}/{nom}.json").get("cree")


@contextlib.contextmanager
def tenir():
    """L'état, relu et réécrit d'un seul tenant. Jamais le temps d'un arrêt : la page attendrait."""
    dossier = os.path.dirname(reglages.SEUILS)
    os.makedirs(dossier, mode=0o755, exist_ok=True)
    with commun.verrou(dossier, ".seuils"):
        etat = _lire()
        avant = copy.deepcopy(etat)
        yield etat
        if etat != avant:
            commun.ecrire_json(reglages.SEUILS, etat)


def note(etat, nom):
    """Ce qui est retenu de cette tâche, à changer sur place ; vierge si c'en est une autre, du même nom."""
    cree = _cree(nom)
    if (etat["taches"].get(nom) or {}).get("cree", cree) != cree or nom not in etat["taches"]:
        etat["taches"][nom] = {"cree": cree}
    return etat["taches"][nom]


def de(nom):
    """La même chose, à lire seulement."""
    return note(_lire(), nom)
