"""Ce que le propriétaire dit à une tâche arrêtée par son seuil de dépense : ses mots, ou « Continuer », lui accordent une tranche de plus
(seuils/accord.py). La page le dit avant l'envoi."""

from atboard import conversations
from atboard.seuils import accord, regle
from atboard.versions import echanges, gardees

CONTINUER = "Continue là où tu en étais. Tu avais été arrêté parce que cette tâche avait atteint son seuil de dépense ; je t'accorde la suite."


def ecrire(nom, message, *reglage, fichiers=(), compte=""):
    """`echanges.write_to_task` ; un réglage seul, sans message, n'accorde rien. Pas parti, il n'a rien accordé non plus."""
    accorde, parti = accord.donner(nom) if message.strip() or fichiers else None, False
    try:
        etat, err = echanges.write_to_task(nom, message, *reglage, fichiers=fichiers, compte=compte)
        parti = not err
        return etat, err
    finally:
        if accorde is not None and not parti:
            accord.reprendre(nom, accorde)


def continuer(nom):
    """(état, erreur) : « accordee » si l'agent n'a besoin que de cela, sinon ce que rend l'envoi du message."""
    pris = regle.arret_de(nom) if echanges.task_path(nom) else None
    if not pris:
        return None, "cette tâche n'est plus arrêtée par son seuil"
    if pris["etat"] == "arrete" and not conversations.attentes.de(nom):
        return ecrire(nom, CONTINUER)
    accord.donner(nom)  # il travaille encore, ou attend une réponse que ce message prendrait : rien à lui dire
    gardees.expire_payload()
    return "accordee", None
