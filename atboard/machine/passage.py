"""Faire passer une commande à son tour, derrière le verrou des traitements lourds : `atboard lourd npm test`.

    atboard lourd [--quoi "tests : site"] [--memoire 1500] [--court] [--] <commande…>

Les quatre gestes du protocole (machine/lourdes.py), pour la commande de n'importe quel projet, sans script à écrire : attendre une
place parmi `[charge] lourds` (et, à partir de la seconde, assez de mémoire), s'annoncer, travailler, noter sa fin. La commande est lancée telle quelle, dans ce dossier, avec cet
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

from atboard.machine import lourdes, mesure, processus, termines
from atboard.socle import ajustes, commun

PAS = 1.0  # s entre deux regards sur les places, pour celui qui cherche
DEDANS = "ATBOARD_LOURD"  # posé pour la commande : ce qu'elle lance par `atboard lourd` a déjà sa place, et l'attendrait pour toujours


def _verrou(chemin):
    """Le fichier d'un verrou, créé s'il manque. Ouvert en lecture : /run/lock est à tous, et le noyau y refuse, même à root, d'ouvrir en
    écriture en le créant peut-être le fichier d'un autre compte (`fs.protected_regular`)."""
    if not os.path.exists(chemin):
        with contextlib.suppress(OSError):
            open(chemin, "a").close()
    return open(chemin, encoding="utf-8")


def _manque(places, voulue):
    """Ce qui manque de mémoire pour travailler à côté de ceux qui tiennent ces places, dit en une ligne ; "" s'il y en a assez."""
    reserve = ajustes.valeur("charge.reserve")
    faut, dispo = reserve + voulue, mesure.disponible()
    if not faut or dispo is None:
        return ""
    promis = 0
    if dispo >= faut:  # lire tous les processus ne sert que si la réponse peut en changer
        procs = processus.processus()
        promis = lourdes.promise(places, procs, processus.enfants(procs))
    if dispo - promis >= faut:
        return ""
    return f"{dispo} Mo disponibles{f', dont {promis} attendus par ce qui tourne' if promis else ''}, et il en faut {faut}{f' ({reserve} de réserve)' if reserve and voulue else ''}"


def _libre(places, voulue=0):
    """((fichier du verrou tenu, son annonce) de la première place libre, ou None ; ce qui manque de mémoire pour prendre celle qui l'est).
    La première de toutes se prend sans regarder la mémoire : une machine où rien ne travaille ne fait attendre personne."""
    for rang, (verrou, annonce) in enumerate(places):
        if rang and not lourdes.verrou_pris(verrou) and (manque := _manque(places, voulue)):
            return None, manque
        f = _verrou(verrou)
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return (f, annonce), ""
        except BlockingIOError:
            f.close()
    return None, ""


def _dire_l_attente(places, manque=""):
    """Qui passe d'abord, ou ce qui manque : un agent qui attend sans savoir quoi recommence, et tout s'empile."""
    if manque:
        print(f"Une place est libre, mais pas la mémoire : {manque}. Elle partira dès qu'il y en aura assez, ou quand la première place se libère.", file=sys.stderr, flush=True)
        return
    noms = []
    for verrou, annonce in places:
        vu = lourdes.detenteur(annonce) if lourdes.verrou_pris(verrou) else None
        if vu:
            noms.append(f"{lourdes.lourde(vu[2])[1]} (depuis {max(0, round((time.time() - vu[1]) / 60))} min)")
    print(f"En attente de son tour, {len(lourdes.places())} à la fois ici{' : ' + ', '.join(noms) if noms else ''}.", file=sys.stderr, flush=True)


def _a_son_tour(places, court=False, voulue=0):
    """(fichier du verrou tenu, son annonce) d'une place parmi plusieurs. Un seul cherche, celui qui tient la file : les autres attendent
    derrière lui, et qui arrive passe par elle AVANT de regarder s'il y a une place, sinon il la prendrait devant eux. Une commande courte suit
    la file des courtes, et peut donc passer devant une longue : c'est voulu."""
    with _verrou(lourdes.file_d_attente(court)) as file:
        dits = set()
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            _dire_l_attente(places)
            dits.add(False)
            fcntl.flock(file, fcntl.LOCK_EX)
        while True:
            pris, manque = _libre(places, voulue)
            if pris:
                return pris
            if bool(manque) not in dits:  # chaque raison une fois, au moment où elle devient la sienne
                _dire_l_attente(places, manque)
                dits.add(bool(manque))
            time.sleep(PAS)


@contextlib.contextmanager
def place(court=False, voulue=0):
    """Une place, tenue jusqu'à la sortie ; rend le fichier où s'annoncer. Le noyau range ceux qui attendent : la page les voit. `court`, `voulue`
    (des Mo) ne comptent que s'il y en a plusieurs."""
    places = lourdes.places()
    pris = _libre(places)[0] if len(places) == 1 else _a_son_tour([*places, *lourdes.place_courte()] if court else places, court, voulue)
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
    quoi, commande, voulue, court = lourdes.demande(argv)
    if not commande or commande[0].startswith("-") or voulue is None:
        commun.die(commun.nommer('usage : atboard lourd [--quoi "tests : site"] [--memoire <Mo, ou 2G>] [--court] <commande…>'))
    enfant = []
    if os.environ.get(DEDANS):
        return _lancer(commande, enfant)
    for signe in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(signe, lambda numero, _: enfant[0].send_signal(numero) if enfant else sys.exit(128 + numero))
    ici = os.getcwd()  # avant : le worktree d'une tâche peut s'en aller pendant qu'elle travaille
    if not court and lourdes.place_courte():
        habitude = termines.habitude(quoi)
        court = habitude is not None and habitude < lourdes.COURTE
    with place(court, voulue) as annonce:
        try:
            commun.ecrire(annonce, f"{os.getpid()}\t{time.strftime('%H:%M:%S', time.gmtime())}\t{quoi}\n")
            debut = os.stat(annonce).st_mtime
        except OSError:  # l'annonce d'un autre compte de la machine : la page dira « Tâche lourde », et le travail se fait
            debut = time.time()
        code = _lancer(commande, enfant)
        termines.noter(os.getpid(), debut, quoi, ici, code)
    return code
