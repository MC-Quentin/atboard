"""Mettre en veille les sessions qui n'attendent plus que leur propriétaire (le minuteur du suivi des PR, toutes les 3 min).

Une session de Claude Code garde de 150 à 250 Mo tant qu'elle est ouverte, même muette. Fermée, elle ne perd rien : son journal reste,
un message la rouvre là où elle en était, et passé une heure le cache du modèle est froid de toute façon."""

import time

from atboard import conversations
from atboard.pr import suivi
from atboard.socle import commun, depot, reglages, systeme
from atboard.taches import registre


def cmd_veille(argv):
    if reglages.VEILLE <= 0:
        print("La veille est coupée (`[machine] veille = 0`).")
        return 0
    avant, chemins = time.time() - reglages.VEILLE * 3600, {w["nom"]: w["chemin"] for w in depot.worktrees()}
    a_blanc, muettes = "--oui" not in argv, 0
    for nom, ouverte in suivi.sessions_tmux().items():
        # Rouverte sans rien dire, sa dernière parole est vieille : c'est son ouverture qui compte.
        if ouverte > avant or nom not in chemins or not systeme.session_alive(chemins[nom]):
            continue
        dit = conversations.resume(chemins[nom], True) or {}
        if not dit.get("dernier") or dit["dernier"] > avant or dit["etat"] != "attend":
            continue
        muettes += 1
        if a_blanc:
            print(f"À mettre en veille (à blanc ; --oui pour le faire) : {nom}")
        elif conversations.endormir(nom, avant):
            registre.reg_write(nom, {"nom": nom, "veille": commun.now_iso()})
            print(f"En veille : {nom} ; un message la rouvre.")
    if a_blanc and not muettes:
        print(f"Aucune session muette depuis {reglages.VEILLE} h.")
    return 0
