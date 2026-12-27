"""Combien de sessions restent ouvertes à la fois dans ce projet (`[charge] sessions`) : celle qui s'ouvre prend, s'il le faut, la place de
celle qui se tait depuis le plus longtemps.

Une session muette ne perd rien à se fermer (taches/veille.py) : un message la rouvre là où elle en était. Une session qui travaille, qui
attend une réponse, qui a un brouillon ou a laissé tourner un programme garde la sienne. Quand toutes en sont là, la nouvelle ne s'ouvre
pas, et l'on dit pourquoi : la tâche reste à lancer, son texte est gardé.

Ne comptent que les sessions que l'outil ouvre pour les tâches de ce projet : celles de l'app Claude ont leur limite, un compte à la fois
(`[comptes.<nom>] capacite`), et les relectures passent déjà l'une après l'autre.
"""

import contextlib
import os
import time

from atboard import conversations
from atboard.pr import suivi
from atboard.socle import commun, depot, reglages
from atboard.taches import registre

PROMISE = reglages.WT_PREPARER_DELAI + 300  # s ; une place retenue vaut le temps d'ouvrir la session, préparation du worktree comprise
FINIE = 12  # s ; une session ne se ferme qu'après quelques secondes de silence (conversations/fermeture.py) : celle qui vient de finir les a


def _promesse(nom):
    return f"{reglages.SOCK_DIR}/{nom}.place"


def _promises():
    """Les tâches dont la session va s'ouvrir : deux départs au même instant ne prennent pas la même place."""
    out = set()
    for vu in os.scandir(reglages.SOCK_DIR):
        with contextlib.suppress(OSError):
            if vu.name.endswith(".place") and time.time() - vu.stat().st_mtime < PROMISE:
                out.add(vu.name.removesuffix(".place"))
    return out


def rendre(nom):
    """Sa session est ouverte (elle compte d'elle-même), ou ne s'ouvrira pas."""
    with contextlib.suppress(OSError):
        os.unlink(_promesse(nom))


def _muettes(noms):
    """[(depuis quand, tâche)] de celles dont l'agent a fini son tour : celle qui se tait depuis le plus longtemps d'abord."""
    chemins, out = {w["nom"]: w["chemin"] for w in depot.worktrees()}, []
    for nom in noms:
        dit = conversations.resume(chemins[nom], True) if nom in chemins else None
        if dit and dit.get("etat") == "attend" and dit.get("dernier"):
            out.append((dit["dernier"], nom))
    return sorted(out)


def faire(nom):
    """Retient la place de la session de cette tâche, jusqu'à `rendre` : « », ou pourquoi il n'y en a pas."""
    limite = reglages.SESSIONS_MAX
    if not limite:
        return ""
    os.makedirs(reglages.SOCK_DIR, mode=0o700, exist_ok=True)
    with commun.verrou(reglages.SOCK_DIR, ".places"):
        fin = time.monotonic() + FINIE
        while True:
            retenues = _promises()  # AVANT les sessions : celle qui s'ouvre entre les deux lectures a déjà rendu la sienne, et se voit dans tmux
            autres = (retenues | set(suivi.sessions_tmux())) - {nom}
            muettes = _muettes(autres) if len(autres) >= limite else []
            for _, muette in muettes:
                if conversations.endormir(muette, time.time()):
                    registre.reg_write(muette, {"nom": muette, "veille": commun.now_iso()})
                    print(f"En veille, pour laisser la place : {muette} ; un message la rouvre.")
                    autres.discard(muette)
                if len(autres) < limite:
                    break
            if len(autres) < limite:
                open(_promesse(nom), "w").close()
                return ""
            # L'une d'elles vient de répondre : on attend qu'elle puisse se fermer, plutôt que de la dire au travail.
            if time.monotonic() >= fin or not any(time.time() - depuis < FINIE for depuis, _ in muettes):
                break
            time.sleep(1)
    return (f"{len(autres)} session(s) au travail, et cette installation en garde {limite} à la fois (`[charge] sessions`) : "
            "attends que l'une finisse, ferme-en une, ou relève la limite")  # fmt: skip
