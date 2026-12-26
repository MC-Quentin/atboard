"""Faire passer une commande à son tour, derrière le verrou des traitements lourds : `atboard lourd npm test`.

    atboard lourd [--quoi "tests : site"] [--] <commande…>

Les quatre gestes du protocole (machine/lourdes.py), pour la commande de n'importe quel projet, sans script à écrire : attendre une
place parmi `[charge] lourds`, s'annoncer, travailler, noter sa fin. La commande est lancée telle quelle, dans ce dossier, avec cet
environnement ; son code de sortie est le nôtre, et un signal reçu ici va à elle. Rien d'autre ne lui est ajouté : ni priorité, ni
plafond de mémoire (celui des agents est à leur tranche, `[charge] memoire`).
"""

import contextlib
import fcntl
import os
import signal
import subprocess
import sys
import time

from atboard.machine import lourdes, termines
from atboard.socle import commun, reglages

PAS = 1.0  # s entre deux regards sur les places, pour celui qui cherche
DEDANS = "ATBOARD_LOURD"  # posé pour la commande : ce qu'elle lance par `atboard lourd` a déjà sa place, et l'attendrait pour toujours


def _verrou(chemin):
    """Le fichier d'un verrou, créé s'il manque. Ouvert en lecture : /run/lock est à tous, et le noyau y refuse, même à root, d'ouvrir en
    écriture en le créant peut-être le fichier d'un autre compte (`fs.protected_regular`)."""
    if not os.path.exists(chemin):
        with contextlib.suppress(OSError):
            open(chemin, "a").close()
    return open(chemin, encoding="utf-8")


def _libre(places):
    """(fichier du verrou tenu, son annonce) de la première place libre, ou None."""
    for verrou, annonce in places:
        f = _verrou(verrou)
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return f, annonce
        except BlockingIOError:
            f.close()
    return None


def _dire_l_attente(places):
    """Qui passe d'abord : un agent qui attend sans savoir quoi recommence, et tout s'empile."""
    noms = []
    for verrou, annonce in places:
        vu = lourdes.detenteur(annonce) if lourdes.verrou_pris(verrou) else None
        if vu:
            noms.append(f"{lourdes.lourde(vu[2])[1]} (depuis {max(0, round((time.time() - vu[1]) / 60))} min)")
    print(f"En attente de son tour, {len(places)} à la fois ici{' : ' + ', '.join(noms) if noms else ''}.", file=sys.stderr, flush=True)


def _a_son_tour(places):
    """(fichier du verrou tenu, son annonce) d'une place parmi plusieurs. Un seul cherche, celui qui tient la file : les autres attendent
    derrière lui, et qui arrive passe par elle AVANT de regarder s'il y a une place, sinon il la prendrait devant eux."""
    with _verrou(lourdes.file_d_attente()) as file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            pris = _libre(places)
        except BlockingIOError:
            pris = None
        if not pris:
            _dire_l_attente(places)
            fcntl.flock(file, fcntl.LOCK_EX)
            while not (pris := _libre(places)):
                time.sleep(PAS)
        return pris


@contextlib.contextmanager
def place():
    """Une place, tenue jusqu'à la sortie ; rend le fichier où s'annoncer. Le noyau range ceux qui attendent : la page les voit."""
    places = lourdes.places()
    pris = _libre(places) if len(places) == 1 else _a_son_tour(places)
    if not pris:  # une seule place : son verrou est la file, que suivent aussi les scripts qui n'en connaissent pas d'autre
        _dire_l_attente(places)
        pris = _verrou(places[0][0]), places[0][1]
        fcntl.flock(pris[0], fcntl.LOCK_EX)
    with pris[0]:
        yield pris[1]


def _lancer(commande, enfant):
    """Le code de sortie de cette commande, comme le dirait un shell."""
    try:
        enfant.append(subprocess.Popen(commande, env={**os.environ, DEDANS: "1"}))
    except OSError as exc:
        print(f"{commande[0]} : {exc.strerror or exc}", file=sys.stderr)
        return 127 if isinstance(exc, FileNotFoundError) else 126
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # Ctrl-C va à tout le terminal : c'est elle qui s'arrête, et sa fin se note
    code = enfant[0].wait()
    return code if code >= 0 else 128 - code


def cmd_lourd(argv):
    quoi, commande = lourdes.dite(argv)
    if not commande or commande[0].startswith("-"):
        commun.die(commun.nommer('usage : atboard lourd [--quoi "tests : site"] <commande…>'))
    enfant = []
    if os.environ.get(DEDANS):
        return _lancer(commande, enfant)
    for signe in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(signe, lambda numero, _: enfant[0].send_signal(numero) if enfant else sys.exit(128 + numero))
    ici = os.getcwd()  # avant : le worktree d'une tâche peut s'en aller pendant qu'elle travaille
    with place() as annonce:
        try:
            commun.ecrire(annonce, f"{os.getpid()}\t{time.strftime('%H:%M:%S', time.gmtime())}\t{quoi}\n")
            debut = os.stat(annonce).st_mtime
        except OSError:  # l'annonce d'un autre compte de la machine : la page dira « Tâche lourde », et le travail se fait
            debut = time.time()
        code = _lancer(commande, enfant)
        termines.noter(os.getpid(), debut, quoi, ici, code)
    return code
