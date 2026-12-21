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


def etat_machine(memoire, cpu, dispo_mo, agents_freines):
    """(état, cause). Seuils choisis pour une petite machine partagée par plusieurs agents : « tout arrêté par la mémoire plus
    de 20 % du temps » y désigne ses étouffements, et rien d'autre ; le plus clair du temps, elle reste loin en dessous."""
    bloque, attend = memoire["full"], memoire["some"]
    if bloque.get("avg60", 0) >= 20 or bloque.get("avg10", 0) >= 40:
        # La tranche des agents à son frein (MemoryHigh) : ils étouffent alors que la machine a encore de la mémoire.
        return "saturee", "plafond_agents" if agents_freines else "memoire"
    if attend.get("avg60", 0) >= 5 or dispo_mo < 1000:
        return "chargee", "plafond_agents" if agents_freines else "memoire"
    if cpu["some"].get("avg60", 0) >= 50:
        return "chargee", "processeur"
    return "calme", None


def machine():
    mem = {}
    for line in commun.lire("/proc/meminfo").splitlines():
        key, _, value = line.partition(":")
        mem[key] = entier(value.split()[0]) if value.split() else None
    mo = lambda key: (mem.get(key) or 0) // 1024  # noqa: E731
    tranche = f"{reglages.CGROUPS}/{reglages.SLICE}"
    agents, frein = entier(commun.lire(f"{tranche}/memory.current")), entier(commun.lire(f"{tranche}/memory.high"))
    memoire, cpu = pression(commun.lire("/proc/pressure/memory")), pression(commun.lire("/proc/pressure/cpu"))
    agents_freines = bool(agents and frein and agents >= 0.95 * frein)
    etat, cause = etat_machine(memoire, cpu, mo("MemAvailable"), agents_freines)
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
