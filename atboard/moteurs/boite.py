"""Parler à la session d'un agent autre que Claude : une boîte par tâche, où l'on dépose un mot et que la session relève.

Claude Code a une zone de saisie dans son terminal ; ces sessions-là n'en ont pas. Un mot est un petit fichier posé d'un geste, dans
le dossier des sessions (0700) ; il disparaît quand la session l'a pris, et c'est ce qui prouve qu'il est passé : elle ne l'ôte
qu'une fois écrit là où elle le retrouvera."""

import contextlib
import json
import os
import time

from atboard.socle import commun, reglages, systeme

PRISE = 5  # s ; la session regarde sa boîte trois fois par seconde
PERDUE = "session injoignable (elle n'a pas pris le message)"


def _boite(nom):
    return f"{os.path.dirname(reglages.SOCK)}/{nom}.boite"


def _temoin(nom):
    return f"{os.path.dirname(reglages.SOCK)}/{nom}.agent.json"


def tenir(nom, compte):
    """Cette session est à moi : posé par le processus qui la tient."""
    commun.ecrire_json(_temoin(nom), {"pid": os.getpid(), "depart": systeme.depart(os.getpid()), "compte": compte})


def quitter(nom):
    """La session se ferme. Un mot qu'elle n'a pas pris reste : l'ôter dirait à qui l'attend qu'il est passé."""
    with contextlib.suppress(OSError):
        os.unlink(_temoin(nom))
    with contextlib.suppress(OSError):
        os.rmdir(_boite(nom))


def tenue(nom):
    """Le compte de la session d'agent ouverte sous ce nom ; None : fermée, ou c'est une session de Claude Code."""
    dit = commun.lire_json(_temoin(nom))
    return dit.get("compte") if dit.get("pid") and systeme.depart(dit["pid"]) == dit.get("depart") else None


def _mots(nom):
    with contextlib.suppress(OSError):
        return [(f"{_boite(nom)}/{f}", f) for f in sorted(os.listdir(_boite(nom))) if f.endswith(".json")]
    return []


def deposer(nom, **mot):
    """Le fichier de ce mot. Celui de l'écriture en cours a un autre nom : la session ne lit jamais une moitié."""
    os.makedirs(_boite(nom), mode=0o700, exist_ok=True)
    chemin = f"{_boite(nom)}/{time.time_ns()}-{os.getpid()}.json"
    provisoire = f"{chemin}.tmp"
    with open(os.open(provisoire, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        json.dump(mot, f, ensure_ascii=False)
    os.replace(provisoire, chemin)
    return chemin


def relever(nom, ranger=None):
    """Les mots déposés, dans l'ordre ; ils quittent la boîte, chacun après que `ranger` l'a pris. Celui qu'il ne peut pas écrire y
    reste : qui l'a envoyé apprend qu'il n'est pas passé."""
    out = []
    for chemin, _ in _mots(nom):
        mot = commun.lire_json(chemin)
        try:
            if mot and ranger:
                ranger(mot)
        except OSError as exc:
            commun.dire(f"{nom} : un message n'a pas pu être rangé ({type(exc).__name__})")
            break
        out.append(mot)
        with contextlib.suppress(OSError):
            os.unlink(chemin)
    return [m for m in out if m]


def _passer(nom, **mot):
    chemin, fin = deposer(nom, **mot), time.monotonic() + PRISE
    while os.path.exists(chemin):
        if time.monotonic() > fin:
            with contextlib.suppress(OSError):
                os.unlink(chemin)
                return PERDUE
            return None  # prise à l'instant
        time.sleep(0.05)
    return None


def ecrire(nom, texte):
    """Écrit à l'agent ; s'il travaille, son message attend la fin du tour. None s'il est pris, sinon pourquoi il ne l'est pas."""
    return _passer(nom, genre="message", texte=texte)


def regler(nom, modele=None, effort=None):
    """Le modèle et la réflexion des prochains tours."""
    return _passer(nom, genre="reglage", modele=modele or "", effort=effort or "")


def interrompre(nom):
    return _passer(nom, genre="arret")
