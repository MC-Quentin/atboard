"""La conversation d'une tâche : la lire dans le journal de Claude Code, écrire à l'agent, la fermer.

    resume(chemin, vivante)          état, cache encore chaud, question posée (appelé toutes les 30 s par tâche)
    situation(chemin, vivante, veille)   la même chose, pour une tâche que l'outil a pu mettre en veille
    lire(chemin, vivante, limite)    la même chose que resume, et les messages
    autre_demande(chemin)            quand le propriétaire a demandé autre chose que des points à corriger
    derniere_parole(chemin)          quand il a parlé pour la dernière fois, message ou réponse
    envoyer(nom, message)            écrit dans la session vivante (tmux caché) ; None, ou l'erreur
    regler(nom, modele, effort)      change le modèle et la réflexion de la session vivante ; None, ou l'erreur
    commandes(chemin), commande_de(chemin, texte), commander(nom, commande)   ce qui se lance par « /nom », et le lancer
    joindre(place, flux, octets, origine), joindre_fichier(place, chemin)   ranger un fichier joint ; place : une tâche, ou BROUILLON
    chemins_joints(place, noms), avec_jointes(place, message, noms), ouvrir_jointe(place, nom)   le retrouver, le nommer à l'agent
    brouillons.lister(), brouillons.enregistrer(data), brouillons.retirer(marque), brouillons.envoyes(cle)   ce qui s'écrit pour une tâche pas encore lancée
    attentes.de(nom), attentes.repondre(nom, ident, empreinte, reponse)   ce que Claude Code attend de lui (question, autorisation), y répondre
    contenu.questions(entree), contenu.NOMS   une demande, réduite à ce qui se montre
    lire_sous_agent(chemin, ident, vivante), actions(chemin, message, vivante, ident)   ce que font ses sous-agents ; ce qu'il a fait entre deux messages
    interrompre(nom, chemin)         arrête l'agent, ou ses sous-agents quand eux seuls travaillent ; (ce qui s'est arrêté, erreur)
    joignable(nom), fermer(nom, attente)
    endormir(nom, avant)             ferme une session où rien ne s'est passé depuis, si rien ne s'y perd
    mettre_en_veille(nom, chemin, malgre)   la même chose au geste du propriétaire, son agent d'abord arrêté ; (ce qu'il en est, erreur)
    restes.balayer(chemin), restes.menage(dossiers)   ce qu'une session laisse : ses programmes détachés, ses fichiers
    libre(nom)                       la session prendrait-elle un message maintenant (ni dialogue ouvert, ni brouillon) ?
    recit(chemin, consigne)          ce qui s'est dit avant, pour l'agent d'un autre compte qui prend la suite
    recu.premier(chemin)             ce qu'a reçu l'agent en place au départ, mot pour mot, ajouts de l'outil compris
    copie.garder(chemin), copie.page(nom, avant)   les paroles d'une tâche, tous agents confondus, gardées après son worktree
    presenter(registre, chemin), titrer(texte), extrait_pr(corps)   les mots d'une carte, avant même sa PR

`chemin` = le worktree de la tâche, `nom` = la tâche (et sa session tmux). Les autres sujets n'importent que ce module-ci ;
dedans, chaque fichier lit seul.
"""

from atboard.conversations import attentes, brouillons, contenu, copie, recu, restes
from atboard.conversations.arret import interrompre
from atboard.conversations.demandes import autre_demande, derniere_parole
from atboard.conversations.etat import actions, lire, lire_sous_agent, resume, situation
from atboard.conversations.fermeture import endormir, fermer, mettre_en_veille
from atboard.conversations.jointes import (
    BROUILLON, OCTETS_FICHIER, avec_jointes, chemins_joints, effacer_jointes, joindre, joindre_fichier, menage_jointes, oublier_brouillon, ouvrir_jointe, rapatrier,
)  # fmt: skip
from atboard.conversations.passation import recit
from atboard.conversations.transcription import journal
from atboard.conversations.presentation import extrait_pr, presenter, titrer
from atboard.conversations.selecteur import regler
from atboard.conversations.session import commander, envoyer, joignable, libre, propre
from atboard.conversations.skills import commande_de, commandes

__all__ = [
    "BROUILLON", "OCTETS_FICHIER", "actions", "attentes", "autre_demande", "avec_jointes", "brouillons", "chemins_joints", "commande_de", "commander", "commandes", "contenu", "copie", "derniere_parole", "effacer_jointes", "endormir", "envoyer",
    "extrait_pr", "fermer", "interrompre", "joignable", "joindre", "joindre_fichier", "journal", "libre", "lire", "lire_sous_agent", "menage_jointes", "mettre_en_veille", "oublier_brouillon",
    "ouvrir_jointe", "presenter", "propre", "rapatrier", "recit", "recu", "regler", "restes", "resume", "situation", "titrer",
]  # fmt: skip
