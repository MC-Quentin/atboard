"""Le graphe du dépôt : les PR closes, et le détail d'un commit."""

import re

from atboard.jetons import releve
from atboard.socle import commun, depot, reglages


def reach(start, parents, stop=()):
    """Les commits qu'on atteint depuis `start` sans entrer dans `stop`."""
    seen, todo = set(), [start]
    while todo:
        sha = todo.pop()
        if sha in parents and sha not in seen and sha not in stop:
            seen.add(sha)
            todo.extend(parents[sha])
    return seen


def past_prs(closed, commits, on_main, resume):
    """Les PR closes, pour le graphe, avec ce que leur tâche a consommé (`resume` : jetons/releve.py). Une PR écrasée en un commit n'y serait qu'un point de main : son commit reçoit `f`,
    la tête de la branche, que la page dessine comme un second parent (git, lui, ne les relie pas)."""
    by_sha = {c["s"]: c for c in commits}
    parents = {c["s"]: c["p"] for c in commits}
    out, closes = [], {}
    for pr in closed:
        closes.setdefault(pr["headRefName"], []).append(commun.epoch(pr.get("mergedAt") or pr.get("closedAt")) or 0)
    for pr in closed:
        tete = pr["headRefOid"][:12]
        if tete not in parents:
            continue
        fusion = ((pr.get("mergeCommit") or {}).get("oid") or "")[:12]
        if pr["state"] != "MERGED" or fusion not in parents:
            fusion = None
        avant = on_main
        if fusion and tete in on_main and parents[fusion]:  # vraie fusion : ce qu'elle a apporté à main
            avant = reach(parents[fusion][0], parents)
        elif fusion and fusion in on_main and tete not in on_main and pr.get("baseRefName") == reglages.BRANCHE:
            by_sha[fusion]["f"] = tete
        close = commun.epoch(pr.get("mergedAt") or pr.get("closedAt"))
        out.append({"numero": pr["number"], "titre": pr["title"], "nom": pr["headRefName"], "etat": pr["state"], "tete": tete,
                    "fusion": fusion, "date": close,
                    "commits": len(reach(tete, parents, avant)), "url": pr["url"],
                    "jetons": releve.de_pr(resume, pr["headRefName"], close or 0, max((x for x in closes[pr["headRefName"]] if x < (close or 0)), default=0))})  # fmt: skip
    return out


SEP = "\x1f"


def commit_detail(sha):
    if not depot.has_commit(sha):
        return None
    meta = depot.brut("show", "-s", f"--format=%H{SEP}%ct{SEP}%an{SEP}%B", sha, timeout=20)
    full, when, author, body = meta.split(SEP, 3)
    lines = body.strip().splitlines()
    numstat = depot.brut("show", "--format=", "--numstat", "-M", sha, timeout=30)
    files = []
    for line in numstat.splitlines():
        parts = line.split("\t")
        if len(parts) == 3:
            files.append({"chemin": parts[2], "plus": parts[0], "moins": parts[1]})
    trailers = [l for l in lines if re.match(r"^(Co-Authored-By|Claude-Session):", l)]
    message = "\n".join(l for l in lines[1:] if l not in trailers).strip()
    return {"sha": full, "date": int(when), "auteur": author, "sujet": lines[0] if lines else "", "message": message,
            "claude": any(l.startswith("Claude-Session") for l in trailers), "nb_fichiers": len(files), "fichiers": files[:80]}  # fmt: skip
