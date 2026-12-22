"""Le modèle et la réflexion d'une session vivante."""

import collections
import re
import subprocess

from atboard.conversations import dialogue, session
from atboard.moteurs import boite
from atboard.socle import reglages

# Par l'écran `/model`, touche « s » : la session seule. Écrit d'un trait (`/model fable`, `/effort max`), le choix deviendrait
# le défaut du COMPTE, pour toutes les sessions à venir. Les réglages de Claude Code, eux, ne se relisent qu'au lancement.
# Pourquoi rien n'a changé : dit tel quel au propriétaire, après « Pas réglé : » ou « Message pas envoyé : ».
PAS_PRIS = "la session n'a pas pris la demande de changer de modèle"
PAS_OUVERT = "Claude Code n'a pas ouvert le choix du modèle"
PAS_SUIVI = "le choix du modèle n'a pas répondu"
PAS_CONFIRME = "Claude Code n'a pas confirmé le changement de modèle ou de réflexion"
LIGNE_MODELE = re.compile(r"^\s*(❯?)\s*\d+\.\s+([A-Za-z]+)", re.M)
NIVEAU = re.compile(r"^\s*\S\s+(Low|Medium|High|xHigh|Max) effort\b", re.M)
REGLE = re.compile(r"Set model to\s+([A-Za-z]+)[^\n]*?for this session only(?: with (\w+) effort)?")
Selecteur = collections.namedtuple("Selecteur", "modeles ici effort")  # les familles dans l'ordre, celle du curseur, son niveau


def _ecran(nom):
    vu = session.tmux("capture-pane", "-p", "-t", f"={nom}:")
    return vu.stdout if vu.returncode == 0 else ""


def _lire_selecteur(ecran):
    """L'écran `/model`, ou None s'il n'est pas ouvert. Lu après son titre : la conversation au-dessus a ses propres listes."""
    _, titre, bas = ecran.rpartition("Select model")
    if not titre or "this session only" not in bas:
        return None
    lignes, niveau = LIGNE_MODELE.findall(bas), NIVEAU.search(bas)
    modeles = [nom.lower() for _, nom in lignes]
    ici = next((i for i, (curseur, _) in enumerate(lignes) if curseur), None)
    return None if ici is None else Selecteur(modeles, ici, niveau.group(1).lower() if niveau else None)


def _confirmation(ecran):
    """« Switch model? » est ouvert et le curseur est sur « Yes »."""
    _, titre, bas = ecran.rpartition("Switch model?")
    return bool(titre and re.search(r"^\s*❯\s*1\.\s+Yes\b", bas, re.M) and "esc to cancel" in bas)


def regler(nom, modele=None, effort=None):
    """Ce modèle (alias) et cette réflexion pour la session vivante, et elle seule. None si c'est fait, sinon pourquoi."""
    if not (modele or effort):
        return None
    if not session.joignable(nom):
        return session.HORS_TMUX
    if boite.tenue(nom):
        return boite.regler(nom, modele, effort)
    try:
        with session.verrou(nom):
            return _regler(nom, modele, effort)
    except (OSError, subprocess.SubprocessError) as exc:
        return f"session injoignable ({exc.__class__.__name__})"


def _regler(nom, modele, effort):
    if refus := session.prete(nom):
        return refus
    touche = lambda *t: session.tmux("send-keys", "-t", f"={nom}:", *t)  # noqa: E731
    choix = lambda: _lire_selecteur(_ecran(nom))  # noqa: E731

    def annuler(cause):
        # Échap seulement si l'un des deux écrans est ouvert : ailleurs, elle couperait l'agent en plein travail.
        if choix() or _confirmation(_ecran(nom)):
            touche("Escape")
            return cause
        saisie, ouvert = session.degager(nom)
        if saisie and saisie.brouillon == "/model":
            touche("C-u")
        return dialogue.dire(ouvert) if ouvert else cause

    def mener(voulu, lire, pas):
        """Une touche à la fois, l'écran relu après chacune, jusqu'à ce que `lire` rende `voulu`."""
        for _ in range(12):
            vu = choix()
            if not vu:
                return False
            if lire(vu) == voulu:
                return True
            touche(pas(vu))
            session.attendre(lambda: (n := choix()) and lire(n) != lire(vu), 1.5)
        return False

    touche("-l", "/model")
    if not session.attendre(lambda: (s := session.voir_saisie(nom)) and s.texte == "/model", 2):
        return annuler(PAS_PRIS)
    touche("Enter")
    vu = session.attendre(choix, 5)
    if not vu:
        return annuler(PAS_OUVERT)
    if modele:
        if modele not in vu.modeles:
            return annuler(f"{modele.capitalize()} n'est pas proposé dans cette session")
        rang = vu.modeles.index(modele)
        if not mener(rang, lambda s: s.ici, lambda s: "Down" if s.ici < rang else "Up"):
            return annuler(PAS_SUIVI)
    if effort:
        rang = reglages.EFFORTS.index(effort)
        if not mener(effort, lambda s: s.effort, lambda s: "Right" if s.effort and reglages.EFFORTS.index(s.effort) < rang else "Left"):
            return annuler(PAS_SUIVI)
    touche("s")
    session.attendre(lambda: not choix(), 3)
    if session.attendre(lambda: _confirmation(_ecran(nom)) or session.voir_saisie(nom), 3) is True:  # le cache est chaud : l'outil demande confirmation
        touche("Enter")
    famille = modele or vu.modeles[vu.ici]

    def fait():
        dits = [(m.lower(), e.lower()) for m, e in REGLE.findall(_ecran(nom))]  # un niveau inchangé n'est pas redit
        return session.voir_saisie(nom) and any(m == famille or famille == "default" for m, e in dits if not effort or e in ("", effort))

    return None if session.attendre(fait, 4) else annuler(PAS_CONFIRME)
