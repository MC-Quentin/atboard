"""Les fichiers d'une tâche archivée qu'un message peut rouvrir : ceux que le propriétaire a joints, et ses images. Ils rejoignent la copie de ses
échanges (`<reglages.CONTEXTES>/<tâche>/`), et reviennent avec elle (taches/rouvrir.py). Ceux d'une tâche finie par une PR partent avec son
worktree : la suite en est une tâche neuve, et les captures d'une PR ne servent plus après sa fusion."""

import contextlib
import os
import shutil

from atboard import conversations
from atboard.captures import images
from atboard.contexte import archives
from atboard.socle import commun, reglages

PLACE = 500 << 20  # octets de tous ces fichiers ensemble : au-delà, ceux des tâches archivées depuis le plus longtemps s'effacent. Leurs échanges restent


def _lieux(nom):
    """[(où ils vivent tant que la tâche est ouverte, où ils attendent)]."""
    ici = conversations.copie.dossier(nom)
    return [(f"{reglages.JOINTES}/{nom}", f"{ici}/jointes"), (f"{reglages.CAPTURES}/{nom}", f"{ici}/images")] if ici and reglages.NAME_RE.match(nom) else []


def _deplacer(source, cible):
    """Fichier par fichier : ce qui serait resté à l'arrivée, après un retour manqué, ne s'efface pas pour autant."""
    if not os.path.isdir(source):
        return
    os.makedirs(cible, mode=0o700, exist_ok=True)
    for nom in os.listdir(source):
        ici, la = f"{source}/{nom}", f"{cible}/{nom}"
        dits = [commun.lire_json(x) for x in (la, ici)] if nom.endswith(".json") and os.path.isfile(la) else []
        if all(dits) and dits and all(isinstance(x, dict) for x in dits):  # les noms d'origine des fichiers joints : ceux des deux côtés
            commun.ecrire_json(ici, {**dits[0], **dits[1]})
        if os.path.isdir(la):
            shutil.rmtree(la)
        shutil.move(ici, la)
    os.rmdir(source)


def ranger(nom, garder=True):
    """La tâche s'en va. Une seule qui ne se range pas ne la retient pas : elle n'a plus de worktree."""
    for vif, attente in _lieux(nom) if garder else ():
        try:
            if os.path.isdir(os.path.dirname(attente)):
                _deplacer(vif, attente)
        except OSError as exc:
            commun.dire(f"fichiers de {nom} pas gardés : {type(exc).__name__}")
    images.effacer(nom)
    conversations.effacer_jointes(nom)


def rendre(nom):
    """Elle est rouverte."""
    for vif, attente in _lieux(nom):
        with contextlib.suppress(OSError):
            os.makedirs(os.path.dirname(vif), exist_ok=True)
            _deplacer(attente, vif)


def _taille(dossier):
    return sum(os.path.getsize(os.path.join(ici, f)) for ici, _, noms in os.walk(dossier) for f in noms)


def menage():
    """Chaque nuit : l'ensemble garde sa taille."""
    total = 0
    for fin in archives.lister():  # la dernière archivée d'abord
        for _, attente in _lieux(fin["nom"]):
            with contextlib.suppress(OSError):
                total += _taille(attente)
                if total > PLACE:
                    shutil.rmtree(attente, ignore_errors=True)
