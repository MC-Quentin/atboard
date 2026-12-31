"""Ce que GitHub sait des PR et des branches, et les têtes qu'on y demande.

Tout passe par la commande `gh` du propriétaire, qu'il a connectée lui-même (`gh auth login`) : l'outil ne lit ni n'écrit aucun
jeton. Le dépôt est celui des réglages (`[projet] github`, « compte/depot ») ; sans lui, `gh` lit l'`origin` du dépôt principal."""

import json
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

from atboard.socle import cache, commun, depot, reglages


def refresh_remote():
    """Ce que GitHub sait (branches poussées d'une autre machine, d'un autre compte) : au plus une fois
    toutes les 45 s, à la demande de la page. Jamais de --prune (refs/remotes/origin/pr/N, posées par la
    relecture, n'existent pas sur GitHub) : les branches qui existent encore là-bas viennent de ls-remote."""

    def fetch():
        try:
            depot.brut("fetch", "-q", "origin", timeout=30, check=False)
            heads = depot.brut("ls-remote", "--heads", "origin", timeout=30, check=False)
        except subprocess.TimeoutExpired:  # GitHub muet : la page montre ce qu'on a déjà
            return None
        names = {line.split("refs/heads/", 1)[1] for line in heads.split("\n") if "refs/heads/" in line}
        return names or None

    return cache.cached("remote", 45, fetch)


def gh_prs(state, limit, fields):
    return depot.gh("pr", "list", *depot.depot_gh(), "--state", state, "--limit", str(limit), "--json", fields)


def github_prs():
    """Toutes les PR, la plus récente d'abord. Les contrôles et les conflits, lourds à calculer pour GitHub, ne se
    demandent que pour les PR ouvertes : l'historique entier reste lisible avec des centaines de PR."""

    def compute():
        fields = ("number,title,state,isDraft,headRefName,headRefOid,url,labels,mergedAt,closedAt,mergeCommit,updatedAt,"
                  "author,additions,deletions,changedFiles,baseRefName,isCrossRepository")  # fmt: skip
        with ThreadPoolExecutor(2) as pool:
            every = pool.submit(gh_prs, "all", 1000, fields)
            checks = pool.submit(gh_prs, "open", 200, "number,headRefOid,statusCheckRollup,mergeable,body")
        return with_checks(every.result(), checks.result())

    return cache.cached("prs", lambda prs: 5 if a_relire(prs) else 45, compute)


CALCUL = 120  # s laissées à GitHub pour dire si une PR se fusionne encore ; ensuite, elle se relit au rythme ordinaire
_incertaines = {}  # (n°, tête) d'une PR ouverte dont il ne le dit pas → depuis quand


def a_relire(prs):
    """GitHub calcule-t-il encore si une PR ouverte se fusionne ? Il recommence à chaque fois que main bouge, et ne rappelle pas."""
    global _incertaines
    now, avant = time.monotonic(), _incertaines
    _incertaines = {cle: avant.get(cle, now) for cle in ((pr["number"], pr.get("headRefOid")) for pr in prs or [] if pr["state"] == "OPEN" and pr.get("mergeable") == "UNKNOWN")}
    return any(now - depuis < CALCUL for depuis in _incertaines.values())


def with_checks(prs, checks):
    if prs is None or checks is None:
        return None
    known = {(c["number"], c["headRefOid"]): c for c in checks}
    # La même tête seulement : poussée entre les deux appels, elle n'a pas les contrôles de la précédente.
    return [{**pr, **known.get((pr["number"], pr["headRefOid"]), {})} if pr["state"] == "OPEN" else pr for pr in prs]


def avec_leur_ci(prs):
    """Ces PR closes, avec les contrôles de leur dernière version : une seule demande pour les soixante dernières fusionnées, de temps en temps."""
    closes = cache.cached("ci-closes", 600, lambda: gh_prs("merged", 60, "number,headRefOid,statusCheckRollup")) or []
    known = {(c["number"], c["headRefOid"]): c for c in closes}
    return [{**pr, **known.get((pr["number"], pr["headRefOid"]), {})} for pr in prs]


def pr_files(oid):
    """Les fichiers que la PR change par rapport à main, ou None si on ne peut pas le dire."""

    def compute():
        done = subprocess.run(["git", "diff", "--name-only", "--no-renames", "-z", f"{reglages.ORIGINE}...{oid}"],
                              cwd=reglages.MAIN, capture_output=True, text=True, timeout=30, errors="replace")  # fmt: skip
        return [f for f in done.stdout.split("\0") if f] if done.returncode == 0 else None

    return cache.cached(f"fichiers:{oid}", 300, compute) if oid else None


def fetch_pr_head(pr):
    """La tête de la PR, présente dans le dépôt local (poussée arrivée après notre fetch : on la demande)."""
    oid = pr.get("headRefOid") or ""
    if not depot.has_commit(oid):
        depot.brut("fetch", "-q", "origin", f"+refs/pull/{pr['number']}/head:refs/remotes/origin/pr/{pr['number']}", timeout=30, check=False)
    return oid if depot.has_commit(oid) else None


_demandees = {}  # tête de PR close → heure de la demande à GitHub : introuvable, elle ne se redemande qu'une fois par heure


def known_commits(oids):
    """Ceux de ces commits que le dépôt local a déjà (un seul processus, quel qu'en soit le nombre)."""
    done = subprocess.run(["git", "cat-file", "--batch-check"], input="".join(f"{o}\n" for o in oids), cwd=reglages.MAIN,
                          capture_output=True, text=True, timeout=30)  # fmt: skip
    return {line.split()[0] for line in done.stdout.splitlines() if line.split()[1:2] == ["commit"]}


def fetch_pull_refs(numbers):
    """GitHub garde refs/pull/N/head même quand la branche est supprimée. Une référence introuvable ferait échouer tout
    le lot : on le coupe en deux autour d'elle."""
    refs = [f"+refs/pull/{n}/head:refs/remotes/origin/pr/{n}" for n in numbers]
    try:
        done = subprocess.run(["git", "fetch", "-q", "origin", *refs], cwd=reglages.MAIN, capture_output=True, text=True, timeout=60,
                              env=dict(os.environ, LC_ALL="C"))  # fmt: skip
    except subprocess.TimeoutExpired:
        return commun.dire(f"têtes de {len(numbers)} PR : GitHub trop lent")
    if done.returncode and "couldn't find remote ref" in done.stderr and len(numbers) > 1:
        half = len(numbers) // 2
        fetch_pull_refs(numbers[:half])
        fetch_pull_refs(numbers[half:])


def closed_prs(prs):
    """Les PR fusionnées ou fermées dont la tête est lisible, les têtes manquantes étant demandées en un seul lot."""
    closed = [pr for pr in prs or [] if pr["state"] != "OPEN" and reglages.SHA_RE.match(pr.get("headRefOid") or "")]
    known, now = known_commits([pr["headRefOid"] for pr in closed]), time.monotonic()
    missing = [pr for pr in closed if pr["headRefOid"] not in known and now - _demandees.get(pr["headRefOid"], -3600) >= 3600]
    for i in range(0, len(missing), 100):
        fetch_pull_refs([pr["number"] for pr in missing[i:i + 100]])
    if missing:
        _demandees.update((pr["headRefOid"], now) for pr in missing)
        known |= known_commits([pr["headRefOid"] for pr in missing])
    return [pr for pr in closed if pr["headRefOid"] in known]


_PRS = None


def prs():
    """Les PR récentes, par branche (gh)."""
    global _PRS
    if _PRS is None:
        _PRS = {}
        try:
            out = commun.run(["gh", "pr", "list", *depot.depot_gh(), "--state", "all", "--limit", "100", "--json",
                              "number,headRefName,baseRefName,isCrossRepository,state,isDraft,title,url,labels,statusCheckRollup,headRefOid,mergedAt"],
                             timeout=60)  # fmt: skip
            for pr in json.loads(out or "[]"):
                _PRS.setdefault(pr["headRefName"], pr)  # la plus récente d'abord
        except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as exc:
            commun.dire(f"{reglages.NOM} : GitHub illisible ({exc}).")
    return _PRS


def pr_state(branch):
    pr = prs().get(branch)
    return pr["state"] if pr else None
