"""Ce qu'une session laisse derrière elle : ses programmes détachés (`nohup … &`), et ses petits fichiers.

tmux ne ferme que ce qui tient encore au terminal ; un serveur de développement lancé à part lui survit, et garde sa mémoire. Tout ce
qui naît dans une session porte dans son environnement l'adresse du tmux et le numéro du panneau (TMUX, TMUX_PANE) : c'est à cela
qu'il se reconnaît, quel que soit son parent. Un service de systemd ou un conteneur n'en hérite pas : il n'est pas touché."""

import contextlib
import os
import signal
import time

from atboard.conversations import session
from atboard.socle import commun, reglages, systeme

ADIEU = 5  # s laissées à l'agent pour finir d'écrire son journal
ARRETS = ((0.5, signal.SIGTERM), (3, signal.SIGKILL), (1, None))  # à ce qui lui survit : (secondes laissées, puis le signal)


def _nes(serveur, pane="", dossier=""):
    """[(pid, départ)] des programmes nés dans le tmux caché : de ce panneau, ou au travail dans ce dossier. Jamais celui qui le
    demande ni ses parents, ni un tmux (celui d'un agent peut tenir d'autres sessions)."""
    out, nous = [], systeme.lignee(os.getpid())
    for p in os.listdir("/proc"):
        if not p.isdigit() or int(p) in nous or commun.lire(f"/proc/{p}/comm").startswith("tmux"):
            continue
        with contextlib.suppress(OSError):  # fini entre-temps, ou à quelqu'un d'autre
            with open(f"/proc/{p}/environ", "rb") as f:
                env = f.read().split(b"\0")
            if not any(x.startswith(f"TMUX={serveur},".encode()) for x in env) or pane and f"TMUX_PANE={pane}".encode() not in env:
                continue
            ici = os.readlink(f"/proc/{p}/cwd") if dossier else ""
            if not dossier or ici == dossier or ici.startswith(dossier + "/"):
                out.append((int(p), systeme.depart(p)))
    return out


def _arreter(chercher):
    """Arrête ce que `chercher` trouve, de plus en plus fort. Un numéro resservi n'a pas le même départ."""
    for delai, signe in ARRETS:
        if session.attendre(lambda: not chercher(), delai, 0.2) or not signe:
            return
        for pid, depart in chercher():
            if depart and systeme.depart(pid) == depart:
                with contextlib.suppress(OSError):
                    os.kill(pid, signe)


def _panneau(nom):
    """(« socket,pid du tmux », numéro du panneau, pid de ce qui y tourne) ; None si tmux ne le dit pas."""
    vu = session.tmux("display-message", "-p", "-t", f"={nom}:", "#{pid} #{pane_id} #{pane_pid}").stdout.split()
    return (f"{reglages.SOCK},{vu[0]}", vu[1], int(vu[2])) if len(vu) == 3 and vu[2].isdigit() else None


def laisses(nom):
    """Ce que cette session a détaché et qui tourne encore."""
    vu = _panneau(nom)
    if not vu:
        return []
    a_elle = {vu[2], *(p for p, _ in systeme.descendance(vu[2]))}
    return [x for x in _nes(vu[0], vu[1]) if x[0] not in a_elle]


def nommer(programmes):
    """Leur commande, telle qu'elle a été lancée. Celui qu'un autre de la liste a lancé n'y ajoute rien."""
    pids, out = {p for p, _ in programmes}, []
    for pid in sorted(pids):
        champs = commun.lire(f"/proc/{pid}/stat").rpartition(")")[2].split()
        mots = [m for m in commun.lire(f"/proc/{pid}/cmdline").split("\0") if m]
        if mots and not (len(champs) > 1 and int(champs[1]) in pids):
            out.append(" ".join([os.path.basename(mots[0]), *mots[1:]]))
    return out


def fermer(nom):
    """Ferme la session, puis ce qui lui survit."""
    vu = _panneau(nom)
    session.tmux("kill-session", "-t", f"={nom}")
    if vu:
        session.attendre(lambda: systeme.depart(vu[2]) is None, ADIEU)
        _arreter(lambda: _nes(vu[0], vu[1]))


def balayer(chemin):
    """Un worktree se retire : ce qu'une session partie sans prévenir y a laissé tourner s'arrête."""
    _arreter(lambda: _nes(reglages.SOCK, dossier=chemin))


def menage(dossiers):
    """Dans le dossier du tmux caché, ce qui reste des tâches sans worktree ; et les sessions mortes restées affichées."""
    ici = os.path.dirname(reglages.SOCK)
    if not os.path.isdir(ici) or not os.path.isdir(dossiers[0]):  # aucun worktree visible ne veut pas dire aucune tâche
        return
    for f in os.scandir(ici):
        nom, _, sorte = f.name.rpartition(".")
        if sorte in ("saisie", "lancement", "place") and not any(os.path.isdir(f"{d}/{nom}") for d in dossiers):
            with contextlib.suppress(OSError):
                if time.time() - f.stat().st_mtime > 3600:  # un départ à l'instant n'a pas encore son worktree
                    os.unlink(f.path)
    with contextlib.suppress(OSError):
        for ligne in session.tmux("list-panes", "-a", "-F", "#{pane_dead} #{session_name}").stdout.splitlines():
            morte, _, nom = ligne.partition(" ")
            if morte == "1":
                session.tmux("kill-session", "-t", f"={nom}")
