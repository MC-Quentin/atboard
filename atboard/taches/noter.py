"""`atboard noter` : un agent note au passage ce que devrait savoir celui qui prendrait sa suite (contexte/fiche.py).

    atboard noter                                   la fiche de la tâche
    atboard noter decision "<phrase>" [<genre> "<phrase>"]…
    atboard noter --regler R1 Q2                    ces points n'ont plus cours
    atboard noter --test <commande…>                lance ce test, et note son issue comme vérifiée
    atboard demander "<question>"                   pose cette question au propriétaire, et la note

La commande répond en une ligne : elle est relue à chaque tour de la conversation, comme tout ce qu'un agent lance."""

import argparse
import signal
import subprocess
import sys

from atboard import conversations
from atboard.contexte import constats, fiche, passation
from atboard.socle import commun, depot, systeme
from atboard.taches import registre, trouver

ACCENTS = {"décision": "decision", "problème": "probleme", "vérifié": "verifie", "référence": "ref", "reference": "ref"}


def _tester(commande, chemin, nom, par):
    """Lance ce test ici, tel quel, et note ce que l'outil a vu : le commit, le code de sortie. Rend ce code."""
    commit, modifie = passation.tete(chemin), depot.dirty_files(chemin)  # avant : le test peut écrire des fichiers
    try:
        enfant = subprocess.Popen(commande)
    except OSError as exc:
        commun.die(f"{commande[0]} : {exc.strerror or exc} ; rien n'est noté", 127)
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # Ctrl-C va à tout le terminal : c'est lui qui s'arrête
    code = enfant.wait()
    if code < 0:  # interrompu : il n'a rien prouvé, ni dans un sens ni dans l'autre
        print("Test interrompu : rien n'est noté.", file=sys.stderr)
        return 128 - code
    point = fiche.prouver(nom, " ".join(commande), code, commit, modifie, par)
    print(f"{point['id']} noté : {fiche.preuve(point)}.", file=sys.stderr)  # à part de ce que dit le test
    return code


def _qui(wt):
    return (conversations.journal(wt["chemin"]) or [None])[0] or systeme.compte_connu(registre.reg_read(wt["nom"]).get("compte"))


def cmd_demander(argv):
    """Une demande dite telle, plutôt que devinée à la dernière phrase d'un message (pr/decider.py, `questions_de`). Rien ne s'y répond d'office :
    l'agent finit son tour, la réponse vient dans la conversation."""
    p = argparse.ArgumentParser(prog=commun.nommer("atboard demander"))
    p.add_argument("question", help=f"une phrase, {fiche.TEXTE} caractères au plus")
    p.add_argument("--tache")
    a = p.parse_args(argv)
    wt = trouver.task_here(a.tache)
    try:
        point = fiche.demander(wt["nom"], a.question, _qui(wt))
    except ValueError as exc:
        commun.die(str(exc))
    print(f"{point['id']} demandé : la page le montre jusqu'à sa réponse, Discord aussi s'il est réglé. Finis ton tour : elle viendra dans la conversation ; le silence n'est pas un oui.")
    return 0


def cmd_noter(argv):
    p = argparse.ArgumentParser(prog=commun.nommer("atboard noter"))
    p.add_argument("mots", nargs="*", metavar="genre phrase", help=f"genres : {', '.join(fiche.GENRES)}")
    p.add_argument("--regler", nargs="+", default=[], metavar="RÉF")
    p.add_argument("--tache")
    p.add_argument("--test", nargs=argparse.REMAINDER, metavar="COMMANDE")
    a = p.parse_args(argv)
    if len(a.mots) % 2 or a.test == []:
        p.error('un genre puis sa phrase : noter decision "…" ; un test : noter --test <commande>')
    wt = trouver.task_here(a.tache)
    nom, chemin, par = wt["nom"], wt["chemin"], _qui(wt)
    faits = []
    fiche.repondues(nom, conversations.derniere_parole(chemin))
    try:
        for genre, phrase in zip(a.mots[::2], a.mots[1::2], strict=True):
            faits.append(f"{fiche.ajouter(nom, ACCENTS.get(genre, genre), phrase, par)['id']} noté")
        faits += [f"{fiche.regler(nom, ref, par)['id']} réglé" for ref in a.regler]
        dits = fiche.changes_par_lui(nom)
    except ValueError as exc:
        commun.die(" ; ".join([*faits, str(exc)]))
    if faits:
        print(", ".join(faits) + ".")
    elif not a.test:
        print(fiche.en_texte(nom, constats.de(trouver.pr_de(nom, wt["branche"])), passation.tete(chemin), place=float("inf")) or f"Rien de noté. Genres : {', '.join(fiche.GENRES)}.")
        dits = []  # il vient de la lire en entier
    if dits:
        print("Le propriétaire a changé la fiche depuis ton dernier passage :\n" + "\n".join(f"- {x}" for x in dits))
    return _tester(a.test, chemin, nom, par) if a.test else 0
