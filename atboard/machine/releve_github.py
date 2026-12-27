"""Ce que GitHub fait tourner (la CI) et les PR récentes, relevés en arrière-plan."""

import threading
import time

from atboard.socle import depot, reglages

GITHUB_GARDE, PR_GARDE = 60, 300
_github = {"runs": [], "prs": {}, "releve": None, "essai": 0.0, "essai_prs": 0.0}
_github_lock = threading.Lock()


def relever_github():
    """Les passes de CI et les dernières PR, en arrière-plan : une réponse n'attend jamais GitHub."""
    if not _github_lock.acquire(blocking=False):
        return
    try:
        now = time.monotonic()
        if not _github["essai_prs"] or now - _github["essai_prs"] >= PR_GARDE:
            _github["essai_prs"] = now
            prs = depot.gh("pr", "list", "--state", "all", "--limit", "60", "--json", "number,title,headRefName,isCrossRepository", timeout=25)
            if prs is not None:  # de la plus ancienne à la plus récente : une branche réutilisée porte sa dernière PR
                _github["prs"] = {p["headRefName"]: {"numero": p["number"], "titre": p["title"]}
                                  for p in sorted(prs, key=lambda p: p["number"]) if not p.get("isCrossRepository")}  # fmt: skip
        runs = depot.gh("run", "list", "--limit", "20", "--json",
                        "workflowName,headBranch,status,conclusion,startedAt,updatedAt,url", timeout=25)
        if runs is not None:
            _github.update(runs=runs, releve=int(time.time()))
            if any(r["headBranch"] not in _github["prs"] and r["headBranch"] != reglages.BRANCHE and r["status"] != "completed" for r in runs):
                _github["essai_prs"] = min(_github["essai_prs"], now - PR_GARDE + 60)  # une PR neuve : redemandée vite
    finally:
        _github_lock.release()


def demander_github():
    now = time.monotonic()
    if not _github["essai"] or now - _github["essai"] >= GITHUB_GARDE:
        _github["essai"] = now
        threading.Thread(target=relever_github, daemon=True).start()
