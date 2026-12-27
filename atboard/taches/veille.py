"""Mettre en veille les sessions qui n'attendent plus que leur propriétaire (le minuteur du suivi des PR, toutes les 3 min), ou celle
qu'il désigne, tout de suite (la page, `atboard endormir`).

Une session de Claude Code garde de 150 à 250 Mo tant qu'elle est ouverte, même muette. Fermée, elle ne perd rien : son journal reste,
un message la rouvre là où elle en était, et passé une heure le cache du modèle est froid de toute façon."""

import argparse
import time

from atboard import conversations
from atboard.pr import suivi
from atboard.socle import commun, depot, reglages, systeme
from atboard.taches import registre, trouver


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


def endormir(nom, chemin, malgre=False):
    """(ce qu'il en est, erreur) : conversations.mettre_en_veille, et sa carte le dit."""
    fait, erreur = conversations.mettre_en_veille(nom, chemin, malgre)
    if fait and fait["etat"] == "veille":
        registre.reg_write(nom, {"nom": nom, "veille": commun.now_iso()})
    return fait, erreur


def cmd_endormir(argv):
    p = argparse.ArgumentParser(prog=commun.nommer("\1"))
    p.add_argument("nom")
    p.add_argument("--oui", action="store_true")
    a = p.parse_args(argv)
    wt = trouver.find_task(a.nom)
    if "chemin" not in wt:
        commun.die(f"la PR #{wt['pr']['number']} n'a pas de worktree ici.")
    nom = wt["nom"]
    if not systeme.session_alive(wt["chemin"]):
        print(f"La session de « {nom} » est déjà fermée ; un message la rouvre.")
        return 0
    fait, erreur = endormir(nom, wt["chemin"], a.oui)
    if erreur:
        commun.die(f"« {nom} » n'est pas en veille : {erreur}.", 1)
    if fait["etat"] == "reste":
        print(f"« {nom} » reste ouverte : la fermer arrêterait {', '.join(fait['programmes'])}. Pour le faire quand même : {commun.commande()} endormir {nom} --oui")
        return 1
    print(f"En veille : {nom} ; un message la rouvre là où elle en était." + (" Arrêté avant d'avoir commencé : son dernier message est à renvoyer." if fait["arret"] == "message" else ""))
    return 0
