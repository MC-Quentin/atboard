"""L'état de la machine : calme, chargée ou saturée, et pourquoi. Quelques fichiers du noyau, rien qui puisse attendre."""

import os

from atboard.socle import commun, reglages

MO = 1 << 20


def entier(text):
    try:
        return int(str(text).strip())
    except ValueError:
        return None


def pression(text):
    """{some: {avg10, avg60}, full: {…}} d'un fichier de pression du noyau : part du temps passée à attendre."""
    out = {"some": {}, "full": {}}
    for line in text.splitlines():
        kind, *fields = line.split()
        if kind in out:
            out[kind] = {k: float(v) for k, v in (f.split("=") for f in fields if f.startswith("avg"))}
    return out


def etat_machine(memoire, cpu, dispo_mo, agents_freines, total_mo=0):
    """(état, cause), aux seuils des réglages (`[charge] alerte_…`). « Tout arrêté par la mémoire plus de 20 % du temps » désigne un
    étouffement, et rien d'autre : une machine qui travaille sans peiner reste loin en dessous. Sur dix secondes, le double, pour le dire
    sans attendre la minute."""
    bloque, attend = memoire["full"], memoire["some"]
    if bloque.get("avg60", 0) >= reglages.ALERTE_BLOCAGE or bloque.get("avg10", 0) >= 2 * reglages.ALERTE_BLOCAGE:
        # La tranche des agents à son frein (MemoryHigh) : ils étouffent alors que la machine a encore de la mémoire.
        return "saturee", "plafond_agents" if agents_freines else "memoire"
    if attend.get("avg60", 0) >= reglages.ALERTE_ATTENTE or dispo_mo < (reglages.ALERTE_LIBRE or total_mo // 8):
        return "chargee", "plafond_agents" if agents_freines else "memoire"
    if cpu["some"].get("avg60", 0) >= reglages.ALERTE_PROCESSEUR:
        return "chargee", "processeur"
    return "calme", None


def _meminfo():
    mem = {}
    for line in commun.lire("/proc/meminfo").splitlines():
        key, _, value = line.partition(":")
        mem[key] = entier(value.split()[0]) if value.split() else None
    return mem


def disponible():
    """Les Mo qu'un programme de plus peut prendre sans faire peiner les autres ; None si ce noyau ne le dit pas."""
    ko = _meminfo().get("MemAvailable")
    return None if ko is None else ko // 1024


def machine():
    mem = _meminfo()
    mo = lambda key: (mem.get(key) or 0) // 1024  # noqa: E731
    tranche = f"{reglages.CGROUPS}/{reglages.SLICE}"
    agents, frein = entier(commun.lire(f"{tranche}/memory.current")), entier(commun.lire(f"{tranche}/memory.high"))
    memoire, cpu = pression(commun.lire("/proc/pressure/memory")), pression(commun.lire("/proc/pressure/cpu"))
    agents_freines = bool(agents and frein and agents >= 0.95 * frein)
    etat, cause = etat_machine(memoire, cpu, mo("MemAvailable"), agents_freines, mo("MemTotal"))
    return {
        "etat": etat,
        "cause": cause,
        "attente_memoire_pct": round(memoire["full"].get("avg60", 0)),
        "charge": float((commun.lire("/proc/loadavg").split() or ["0"])[0]),
        "coeurs": os.cpu_count(),
        "memoire_mo": mo("MemTotal"),
        "dispo_mo": mo("MemAvailable"),
        "swap_mo": mo("SwapTotal") - mo("SwapFree"),
        "agents_mo": agents // MO if agents else None,
        "agents_frein_mo": frein // MO if frein else None,
    }
