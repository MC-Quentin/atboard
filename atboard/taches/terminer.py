"""`atboard terminer <nom>` : une tâche qui a rendu sa réponse s'en va, sans PR. Rien ne part si quelque chose s'y perdrait. Une discussion
s'archive."""

import argparse

from atboard import conversations
from atboard.socle import commun, reglages, systeme
from atboard.taches import discussions, registre, trouver, worktrees


def retirer(wt):
    """Pourquoi cette tâche reste, en une phrase ; None : elle est partie. Le même geste pour la page, le terminal et le rangement d'une
    livraison réussie (livraison/ranger.py)."""
    nom, path = wt["nom"], wt["chemin"]
    if raisons := worktrees.unpushed_work(path):
        return f"« {nom} » reste : {' ; '.join(raisons)}."
    if (trouver.pr_de(nom, wt["branche"]) or {}).get("state") == "OPEN" and not registre.reg_read(nom).get("rejointe"):
        return f"« {nom} » porte une PR ouverte : elle se termine en la fusionnant ou en la fermant."
    if conversations.fermer(nom) == "occupee":
        return f"l'agent de « {nom} » travaille encore."
    if systeme.session_alive(path):
        return f"« {nom} » a une session ouverte hors de {reglages.NOM} : ferme-la d'abord."
    conversations.restes.balayer(path)
    worktrees.remove_worktree(path, force_branch=True)  # tout ce qu'elle porte est sur GitHub
    return None


def cmd_terminer(argv):
    p = argparse.ArgumentParser(prog=commun.nommer("atboard terminer"))
    p.add_argument("nom")
    wt = trouver.find_conversation(p.parse_args(argv).nom)
    if "chemin" not in wt:
        commun.die(f"la PR #{wt['pr']['number']} n'a pas de worktree ici.")
    if pourquoi := discussions.archiver(wt) if wt.get("discussion") else retirer(wt):
        commun.die(pourquoi, 1)
    if wt.get("discussion"):
        print(f"« {wt['nom']} » est archivée : ses échanges et sa fiche se relisent avec les tâches finies.")
        return 0
    print(f"« {wt['nom']} » est terminée : son worktree est retiré, ce qu'elle a coûté reste compté.")
    return 0
