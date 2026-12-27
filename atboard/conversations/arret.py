"""Arrêter l'agent, comme Échap dans son terminal ; ses sous-agents, quand eux seuls travaillent.

Essayé sur de vraies sessions (Claude Code 2.1.353). Échap coupe le tour, et les messages en attente partent aussitôt après ; juste après un
envoi, elle rend le message à la saisie, comme si rien n'était parti ; elle ne touche pas aux sous-agents, qu'arrête Ctrl+X Ctrl+K, deux
fois. Deux Échap de suite sur une saisie vide ouvriraient le retour en arrière : une seule touche, puis la preuve de ce qu'elle a fait.

Un panneau ouvert à côté (dialogue.py) n'y change rien tant que la saisie a le clavier : Échap coupe le tour, et ne le ferme que si
l'agent ne travaille plus. S'il a le clavier, l'écran ne dit plus « esc to interrupt » : `session.degager` le reprend d'abord."""

import re
import subprocess
import time

from atboard.conversations import dialogue, etat, session, sous_agents, transcription
from atboard.moteurs import boite
from atboard.socle import systeme

INTERROMPRE = re.compile(r"\besc to interrupt\b")  # Claude Code ne le dit que pendant un tour, mais se tait s'il y a un brouillon
COUPE = b"[Request interrupted by user"
PAS_CONFIRME = "arrêt pas confirmé : vérifie dans l'app Claude"
RIEN = "l'agent ne travaille plus"
LIGNES = 60


def interrompre(nom, chemin):
    """(ce qui s'est arrêté, erreur) : « agent » ; « message », il n'avait pas commencé et ses mots reviennent au propriétaire ;
    « sous_agents »."""
    if not session.joignable(nom):
        return None, session.HORS_TMUX
    if boite.tenue(nom):
        return _arreter_le_tour(nom, chemin)
    try:
        with session.verrou(nom):
            return _interrompre(nom, chemin)
    except (OSError, subprocess.SubprocessError) as exc:
        return None, f"session injoignable ({exc.__class__.__name__})"


def _arreter_le_tour(nom, chemin):
    """L'agent d'un autre programme : sa session interrompt le tour, et le note dans son journal. Un message en file part aussitôt."""
    journal = transcription.journal(chemin)
    if not journal or systeme.statut_session(chemin) != "travaille":
        return None, RIEN
    if refus := boite.interrompre(nom):
        return None, refus
    return ("agent", None) if session.attendre(lambda: _coupe(journal), 15, 0.2) else (None, PAS_CONFIRME)


def _coupe(journal):
    """Le journal note un arrêt depuis qu'on l'a regardé."""
    with open(journal[1], "rb") as f:
        f.seek(journal[3])
        return COUPE in f.read()


def _interrompre(nom, chemin):
    saisie, ouvert = session.degager(nom)
    if ouvert:  # Échap y refuserait la demande
        return None, dialogue.dire(ouvert)
    journal = transcription.journal(chemin)
    if not saisie or not journal:
        return None, session.DIALOGUE
    touche = lambda *t: session.tmux("send-keys", "-t", f"={nom}:", *t)  # noqa: E731
    if _travaille(nom, chemin):
        touche("Escape")
        fait = session.attendre(lambda: _constat(nom, chemin, journal, bool(saisie.brouillon)), 4)
        if fait == "message":
            _vider(nom, touche)
        if not fait and not _travaille(nom, chemin):  # il venait de finir de lui-même : la touche n'a rien coupé
            return None, RIEN
        return (fait, None) if fait else (None, PAS_CONFIRME)
    depuis = (systeme.session_ouverte(chemin).get("startedAt") or 0) / 1000
    vises = set(sous_agents.en_cours(journal[1], depuis))
    if not vises:
        return None, RIEN
    if saisie.brouillon:  # Ctrl+K en couperait la fin
        return None, session.BROUILLON
    for _ in range(2):
        touche("C-x")
        touche("C-k")
        time.sleep(0.2)
    if session.attendre(lambda: not vises & set(sous_agents.en_cours(journal[1], depuis)), 4):
        return "sous_agents", None
    return None, PAS_CONFIRME


def _travaille(nom, chemin):
    """Un tour est en cours, dit l'écran, ou la fiche que Claude Code tient de sa session ; pas ses seuls sous-agents."""
    vu = session.tmux("capture-pane", "-p", "-t", f"={nom}:")
    if vu.returncode == 0 and INTERROMPRE.search(vu.stdout):
        return True
    return systeme.statut_session(chemin) == "travaille" and (etat.resume(chemin, True) or {}).get("detail") is None


def _constat(nom, chemin, journal, brouillon):
    """La preuve de l'arrêt : le journal le note, ou le message est revenu dans la saisie, vide jusque-là."""
    if _coupe(journal):
        return "agent"
    saisie = session.voir_saisie(nom)
    return "message" if saisie and saisie.brouillon and not brouillon and not _travaille(nom, chemin) else None


def _vider(nom, touche):
    """Le message rendu quitte la saisie de l'agent, ligne après ligne : resté là, il bloquerait le suivant."""
    for _ in range(LIGNES):
        saisie = session.voir_saisie(nom)
        if not saisie or not saisie.brouillon:
            return
        touche("C-u")
        time.sleep(0.05)
