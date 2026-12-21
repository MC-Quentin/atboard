"""Des processus inventés."""

import os

from atboard.machine import processus
from atboard.socle import reglages

WT = reglages.WT_PREFIXES[0]
NODE = f"{reglages.MAIN}/.runtime/node-v22/bin/node"
TRANCHE = f"/{reglages.SLICE}"  # là où vivent les agents


def proc(pid, ppid, *argv, mo=10, cpu=1, nom=None, cgroup=f"{TRANCHE}/x.scope", debut=1000.0):
    return processus.Processus(pid, ppid, nom or os.path.basename(argv[0]), debut, cpu, mo, list(argv), cgroup, tics=pid * 10)


def table(*procs):
    found = {p.pid: p for p in procs}
    return found, processus.enfants(found)
