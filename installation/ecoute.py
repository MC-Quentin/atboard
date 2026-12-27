"""Recharger nginx, et n'en revenir qu'une fois qu'il écoute sur les ports de la page.

`systemctl reload nginx` n'est qu'un signal : il réussit aussitôt, quoi qu'il arrive ensuite. nginx essaie alors d'ouvrir ses ports cinq fois,
à une demi-seconde d'écart. Si un autre programme en tient un, il garde son ancienne configuration, et ne le dit qu'à son journal. L'installation
annonçait donc une page que personne ne servait encore, ou ne servirait jamais."""

import re
import socket
import time

from installation import machine

ATTENTE = 4  # s laissées à un rechargement : les cinq essais de nginx en prennent deux et demie
RECHARGEMENTS = 3  # un port libéré après son dernier essai : nginx n'y revient pas de lui-même
PAS = 0.2
PARTOUT = ("0.0.0.0", "*")  # ce qu'ouvre `listen 443;`
JOURNAL = "/var/log/nginx/error.log"


def ports(texte):
    """Ceux qu'ouvre cette configuration de nginx."""
    return sorted({int(port) for port in re.findall(r"(?m)^\s*listen (\d+)\b", texte)})


def tenants(m, port, etats="l"):
    """[(adresse, programme)] de ce qui tient ce port de la machine ; None si elle ne sait pas le dire. `etats` : « l », ce qui écoute ;
    « a », une connexion qui en part ou finit d'y mourir aussi. Le programme est vide pour qui n'est pas root."""
    code, sortie, _ = m.sonder(["ss", f"-H{etats}tnp", f"sport = :{port}"], delai=10)
    if code != 0:
        return None
    vus = [(mots[3].rpartition(":")[0].partition("%")[0], ligne) for ligne in sortie.splitlines() if len(mots := ligne.split()) > 3]
    return [(adresse, programme) for adresse, ligne in vus for programme in dict.fromkeys(re.findall(r'\("([^"]+)",pid=', ligne)) or [""]]


def _prend(port):
    """Quelqu'un y prend les connexions."""
    try:
        socket.create_connection(("127.0.0.1", port), timeout=2).close()
        return True
    except OSError:
        return False


def _ecoute(m, port):
    qui = tenants(m, port)
    if qui is None or any(not programme for _, programme in qui):  # on ne sait pas qui : au moins, quelqu'un répond-il ?
        return _prend(port)
    return any(adresse in PARTOUT and programme == "nginx" for adresse, programme in qui)


def muets(m, voulus):
    """Ceux de ces ports où nginx n'écoute pas."""
    return [port for port in voulus if not _ecoute(m, port)]


def _tenu(m, port):
    autres = sorted({f"« {programme} » ({adresse})" for adresse, programme in tenants(m, port, "a") or [] if programme and programme != "nginx"})
    return f"le port {port} est tenu par {', '.join(autres)}" if autres else f"le port {port} ne s'ouvre pas"


def recharger(m, texte):
    """Recharge nginx avec cette configuration, déjà posée. Refus : le port qui ne s'ouvre pas, et qui le tient."""
    voulus, reste, dit = ports(texte), [], ""
    for _ in range(RECHARGEMENTS):
        m.lancer(["systemctl", "reload", "nginx"], "nginx ne se recharge pas")
        if m.a_blanc:
            return
        fin = time.monotonic() + ATTENTE
        while time.monotonic() < fin:
            if not (reste := muets(m, voulus)):
                return
            if dit != (dit := " ; ".join(_tenu(m, port) for port in reste)):
                m.dit(f"{dit} : nginx réessaie")
            time.sleep(PAS)
    raise machine.Refus(f"nginx n'écoute pas : {' ; '.join(_tenu(m, port) for port in reste)}. {JOURNAL} dit ce qu'il a essayé")
