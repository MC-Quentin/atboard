"""Ce qui est fini, et combien de temps cela prend d'ordinaire."""

import json
import os
import select
import statistics
import time

from atboard.machine import lourdes, processus, rattachement
from atboard.socle import commun, reglages

JOURNAL_MAX = 256 * 1024

# Durée habituelle en secondes tant que le journal n'en a pas trois : des repères, que la médiane de la machine remplace.
HABITUDES = {"types": 90, "tests": 60, "lint": 60, "build": 300, "dependances": 40, "preparation": 90}


def lire_finis():
    """Les traitements finis de cette machine, le plus récent d'abord."""
    out = []
    try:
        with open(reglages.TRAITEMENTS, "rb") as f:
            f.seek(max(0, os.fstat(f.fileno()).st_size - JOURNAL_MAX))
            lines = f.read().decode(errors="replace").splitlines()
    except OSError:
        return out
    for text in reversed(lines):
        try:
            x = json.loads(text)
            debut, fin = float(x["debut"]), float(x["fin"])
            genre, nom = lourdes.lourde(str(x["quoi"]))
        except (ValueError, KeyError, TypeError):
            continue  # ligne coupée au début de la lecture, ou écrite à moitié
        code = x.get("code")
        # 137 : tué par son plafond mémoire ; 75 : rien n'a été lancé ; sans code : on ne sait pas.
        resultat = None if code is None else "ok" if code == 0 else "memoire" if code in (75, 137) else "coupe" if code >= 128 else "echec"
        if code == 5 and genre == "tests":  # aucun test n'a tourné (le code de pytest quand il n'en trouve aucun)
            resultat = "vide"
        path = rattachement.dossier_de(x.get("dossier"))  # None : hors de ce projet
        out.append({"genre": genre, "nom": nom, "ou": "machine", "debut": int(debut), "fin": int(fin),
                    "duree_s": round(fin - debut), "resultat": resultat, "dossier": path, "pid": x.get("pid")})  # fmt: skip
    return out


def habitudes(finis):
    """{clé: durée habituelle} : la médiane des dix derniers qui sont allés au bout, dès qu'il y en a trois."""
    durees = {}
    for x in finis:
        if x["resultat"] in ("ok", "echec", None):
            durees.setdefault(rattachement.cle(x["genre"], x["nom"]), []).append(x["duree_s"])
    return {k: statistics.median(d[:10]) for k, d in durees.items() if len(d) >= 3}


def habitude(quoi):
    """La durée habituelle de ce libellé d'après le journal, en secondes ; None s'il n'est pas encore connu."""
    return habitudes(lire_finis()).get(rattachement.cle(*lourdes.lourde(quoi)))


def juger(lignes, connues, now):
    """Pose `habitude_s`, et `long` quand un traitement dépasse le double de sa durée habituelle (et d'une minute). Pas la
    CI : elle dure selon ce que touche la PR."""
    for x in lignes:
        habitude = connues.get(rattachement.cle(x["genre"], x["nom"])) or HABITUDES.get(x["genre"])
        duree = now - x["depuis"] if x["depuis"] else 0
        x["habitude_s"] = round(habitude) if habitude else None
        x["long"] = bool(habitude and x["etat"] == "tourne" and duree > 2 * habitude and duree > habitude + 60)


def _notee(pid, debut):
    """Sa ligne est-elle déjà au journal ? À sa date, à la seconde, ET à son numéro : deux commandes courtes finissent dans la même seconde,
    même avec une seule place, et l'échec de l'une ne se perd pas derrière la réussite de l'autre."""
    return any(abs(x["debut"] - int(debut)) <= 1 and str(x["pid"]) in (str(pid), "None") for x in lire_finis()[: 10 * reglages.LOURDS])


def noter(pid, debut, quoi, path, code=None):
    """Une tâche lourde vient de finir : notée, sauf si elle l'a fait elle-même, avec son résultat (le protocole du verrou :
    machine/lourdes.py)."""
    if _notee(pid, debut):
        return
    text = json.dumps({"pid": pid, "debut": round(debut, 1), "fin": round(time.time(), 1), "quoi": quoi, "dossier": path, **({} if code is None else {"code": code})}, ensure_ascii=False)
    try:
        with open(os.open(reglages.TRAITEMENTS, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644), "a", encoding="utf-8") as f:
            f.write(text + "\n")
        if os.path.getsize(reglages.TRAITEMENTS) > JOURNAL_MAX:
            with open(reglages.TRAITEMENTS, encoding="utf-8", errors="replace") as f:
                garde = f.readlines()[-400:]
            with open(reglages.TRAITEMENTS + ".tmp", "w", encoding="utf-8") as f:
                f.writelines(garde)
            os.replace(reglages.TRAITEMENTS + ".tmp", reglages.TRAITEMENTS)
    except OSError as exc:
        commun.dire(f"journal des traitements : {exc}")


def veiller(verrou=None, annonce=None):
    """Suit la tâche qui tient cette place jusqu'à sa fin, dite par le noyau (pidfd) : rien ne tourne entre-temps."""
    while True:
        found = lourdes.detenteur(annonce)
        if found and lourdes.verrou_pris(verrou):
            pid, prise, quoi = found
            try:
                fd = os.pidfd_open(pid)
            except OSError:
                time.sleep(20)
                continue
            try:
                path = None
                while True:
                    if not path or path == reglages.MAIN:  # le worktree se lit sur ses processus tant qu'ils vivent
                        procs = processus.processus()
                        path = rattachement.dossier(pid, procs, processus.enfants(procs))
                    # Finie, ou elle a rendu le verrou et continue sans lui.
                    if select.select([fd], [], [], 20)[0] or lourdes.detenteur(annonce) != found:
                        break
            finally:
                os.close(fd)
            time.sleep(1)  # le temps qu'elle écrive elle-même sa ligne
            noter(pid, prise, quoi, path)
            continue
        time.sleep(20)
