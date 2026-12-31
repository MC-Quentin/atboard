"""Une question à laquelle l'agent a répondu s'archive seule, `[taches] menage` jours après le dernier mot (réglable dans la page).

Le suivi des PR le demande à chaque tour, le ménage de la nuit reste derrière lui. Rien ne s'y perd : ses échanges sont copiés avant que son
worktree ne parte, sa fiche et ses fichiers joints restent avec eux, et un message la rouvre (taches/rouvrir.py). Au moindre doute elle reste :
un commit à elle, une modification, une question en attente, un agent au travail, une copie qui n'a pas pris."""

import os
import subprocess
import time

from atboard import conversations
from atboard.pr import decider
from atboard.socle import ajustes, commun, depot, systeme
from atboard.taches import depart, finies, registre, terminer, worktrees


def delai():
    """En secondes ; 0 : rien ne s'archive seul."""
    return ajustes.valeur("taches.menage") * 86400


def dernier_mot(chemin, vue):
    """Quand il s'y est passé quelque chose : un message, ou un fichier posé dans son dossier. Le dossier seul ne vieillit pas avec la conversation."""
    return max(os.stat(chemin).st_mtime, (vue or {}).get("dernier") or 0)


def attend(nom, vue):
    """Son agent attend-il quelque chose du propriétaire ? Une phrase interrogative au bout d'une réponse en est une aussi : la page la montre."""
    return bool(decider.questions_de(nom, vue))


def part_le(nom, chemin, vue):
    """Quand elle s'archivera seule (epoch), None : jamais. Ce qui se lit sans git ni GitHub ; `archiver` vérifie le reste."""
    fiche = registre.reg_read(nom)
    if not delai() or not conversations.copie.dossier(nom) or not (vue or {}).get("extrait") or fiche.get("rejointe") or fiche.get("livraison"):
        return None
    return None if attend(nom, vue) else dernier_mot(chemin, vue) + delai()


def _pourquoi_elle_reste(wt, vivante, vue):
    """None : elle est archivée."""
    nom, chemin = wt["nom"], wt["chemin"]
    if decider.au_travail(vivante, vue) or depart.en_route(nom):
        return "l'agent travaille"
    if not worktrees.rien_a_elle(nom, chemin):
        return "elle a des commits à elle"
    conversations.copie.garder(chemin)
    if not conversations.copie.messages(nom):
        return "ses échanges n'ont pas pu être copiés"
    return terminer.retirer(wt)


def archiver(vraiment):
    """[(tâche, None ou pourquoi elle reste)] de celles dont l'heure est venue ; à blanc, rien ne part."""
    faites, procs = [], None
    for wt in depot.worktrees() if delai() else ():
        nom, chemin = wt["nom"], wt["chemin"]
        if time.time() - (commun.epoch(registre.reg_read(nom).get("cree")) or 0) < delai():
            continue  # plus jeune que le délai : aucun journal à lire
        try:
            procs = systeme.processes()[0] if procs is None else procs
            vivante = systeme.session_alive(chemin, procs)
            vue = conversations.situation(chemin, vivante, registre.reg_read(nom).get("veille"))
            quand = part_le(nom, chemin, vue)
            if quand and quand <= time.time():
                faites.append((nom, _pourquoi_elle_reste(wt, vivante, vue) if vraiment else None))
        except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as exc:  # elle attendra un tour, pas les autres
            faites.append((nom, type(exc).__name__))
    return faites


def cmd_archiver(argv):
    """Les tâches finies (finies.py), puis les questions répondues."""
    vraiment = "--oui" in argv
    for nom, par, reste in (rangees := finies.ranger(vraiment)):
        print(f"Gardée : {nom} ({par} ; {reste})" if reste else f"{'Rangée' if vraiment else 'À ranger (à blanc ; --oui pour le faire)'} : {nom} ({par})")
    faites = archiver(vraiment)
    for nom, reste in faites:
        if reste is None:
            print(f"Archivée : {nom} ; un message la rouvre." if vraiment else f"À archiver (à blanc ; --oui pour le faire) : {nom}")
    if not vraiment and not faites and not rangees:
        print("Aucune question répondue depuis assez longtemps." if delai() else "Rien ne s'archive seul (`[taches] menage = 0`).")
    return 0
