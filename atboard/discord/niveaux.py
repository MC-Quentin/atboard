"""Ce qu'un message mérite : faire sonner le téléphone du propriétaire, une ligne au prochain point, ou rien.

Chaque genre a son niveau (`[discord.niveaux]`), les mêmes au départ pour toutes les installations :

    decision    une PR est à essayer, ou prête à décider            maintenant
    question    un agent attend une réponse ou une autorisation, une
                livraison prête attend l'accord, une tâche a passé un
                seuil de dépense, ou un compte au travail arrive
                au bout de son quota (seuils/)                      maintenant
    fusion      une PR est fusionnée, ou fermée                     point
    relecture   une relecture est rendue                            point
    livraison   une livraison a réussi, la production a changé de
                version                                             point
    echec       une livraison a échoué, ou est revenue en arrière   maintenant
    tache       une tâche est lancée, ou reprise                    jamais
    pr          une PR est ouverte, ou n'est plus un brouillon      jamais
    ci          la CI d'une PR a réussi, ou échoué : l'agent s'en charge   jamais

« jamais » ne cache rien : l'état se lit sur la page, et sur la ligne de la PR (fils.py). Les alertes de l'outil (salon « alertes »)
n'ont pas de niveau : elles se publient toujours."""

from atboard.discord import annonces, api, point
from atboard.socle import reglages

MAINTENANT, POINT, JAMAIS = reglages.NIVEAUX


def niveau(genre):
    return reglages.DISCORD["niveaux"][genre]


def signaler(genre, texte, detache=False):
    """Dit cet événement au niveau de son genre. `detache` : depuis une commande, que la lenteur de Discord ne doit pas retenir."""
    voulu = niveau(genre)
    if voulu == JAMAIS:
        return
    if annonces.ESSAI:
        print(f"[{voulu}] {texte}")
    elif voulu == POINT:
        point.ajouter(genre, texte)
    elif detache:
        annonces.publish("taches", texte, sonne=True)
    elif api.pret("taches"):
        annonces.dire("taches", texte, sonne=True)
