"""`atboard chantier` : le chantier d'une tâche tel qu'il est maintenant, et le lien entre les deux (atboard/chantiers/)."""

import argparse
import os

from atboard.chantiers import registre, transmettre
from atboard.socle import commun, depot
from atboard.taches import trouver


def _dire(chantier):
    print(f"Chantier « {chantier['nom']} »" + (" (rangé)" if chantier["range"] else ""))
    print(transmettre.texte(chantier, place=float("inf")) or "Rien de noté encore.")


def cmd_chantier(argv):
    p = argparse.ArgumentParser(prog=commun.nommer("atboard chantier"))
    p.add_argument("nom", nargs="?", help="celui à montrer, ou auquel rattacher --tache ; créé s'il n'existe pas")
    p.add_argument("--tache", help="rattache cette tâche, ou cette discussion, à ce chantier")
    p.add_argument("--sortir", action="store_true", help="avec --tache : elle n'est plus d'aucun chantier")
    a = p.parse_args(argv)
    if a.sortir and (a.nom or not a.tache) or a.tache and not (a.nom or a.sortir):
        p.error("chantier \"<nom>\" --tache <tâche>, ou chantier --tache <tâche> --sortir")
    try:
        if a.tache:
            nom = trouver.find_conversation(a.tache).get("nom") or commun.die(f"« {a.tache} » n'a pas de worktree ici.")
            chantier = registre.ouvrir(a.nom) if a.nom else None
            registre.rattacher(nom, chantier["id"] if chantier else "")
            print(f"« {nom} » est du chantier « {chantier['nom']} »." if chantier else f"« {nom} » n'est plus d'aucun chantier.")
            return 0
    except ValueError as exc:
        commun.die(str(exc))
    if a.nom:
        _dire(registre.trouver(a.nom) or commun.die(f"aucun chantier « {a.nom} »."))
        return 0
    ici = os.path.realpath(os.getcwd()) + "/"
    tache = next((nom for nom, chemin in depot.dossiers().items() if ici.startswith(os.path.realpath(chemin) + "/")), None)
    chantier = registre.de(tache) if tache else None
    if chantier:
        _dire(chantier)
        return 0
    if tache:
        print("Cette tâche n'est d'aucun chantier.")
        return 0
    tous = [c for c in registre.lister() if not c["range"]]
    for c in tous:
        print(f"• {c['nom']} — {len(c['taches'])} tâche(s)")
    if not tous:
        print("Aucun chantier.")
    return 0
