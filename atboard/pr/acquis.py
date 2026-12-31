"""Ce que la branche principale a déjà d'un travail, prouvé sans rien demander à GitHub : ses commits y sont, une PR fusionnée les portait, ou
la fusion d'essai n'y changerait rien (une PR écrasée en un commit). Un doute n'est pas une preuve."""

from atboard.pr import conflits
from atboard.socle import commun, depot, reglages


def connues(prs=None):
    """Les PR de ce dépôt, la plus récente d'abord : [{numero, branche, tete, etat, base, fusion}]. `prs` : celles qu'on a déjà lues chez GitHub ;
    sinon ce que le suivi en a noté à son dernier tour. Une note d'avant n'a ni branche ni base : elle ne prouve rien."""
    if prs is None:
        out = [{"numero": int(n), "fusion": 0, **{k: x.get(k) for k in ("branche", "base", "etat")}, "tete": x.get("sha"), **({"fusion": x["fusion"]} if x.get("fusion") else {})}
               for n, x in commun.lire_json(reglages.SUIVI).items() if n.isdigit() and isinstance(x, dict) and x.get("branche")]  # fmt: skip
    else:
        out = [{"numero": pr["number"], "branche": pr["headRefName"], "tete": pr.get("headRefOid"), "etat": pr["state"], "base": pr.get("baseRefName"),
                "fusion": commun.epoch(pr.get("mergedAt")) or 0} for pr in prs if not pr.get("isCrossRepository")]  # fmt: skip
    return sorted(out, key=lambda pr: -pr["numero"])


def fusionnees(prs):
    """{tête: n°} de celles, parmi `connues`, qui sont entrées dans la branche principale : une autre base n'est pas elle."""
    return {pr["tete"]: pr["numero"] for pr in prs if pr["etat"] == "MERGED" and pr["base"] == reglages.BRANCHE and reglages.SHA_RE.match(pr["tete"] or "")}


def manquent(tete, tetes=()):
    """Combien de commits de cette tête ne sont ni dans la branche principale, ni sous une de ces `tetes`. Au moindre doute, il en manque."""
    # --ignore-missing : une tête que ce dépôt n'a jamais reçue ne prouve rien, et n'empêche pas les autres de prouver.
    n = depot.brut("rev-list", "--count", "--ignore-missing", tete, "--not", reglages.ORIGINE, *tetes, timeout=20, check=False).strip() if depot.has_commit(tete) else ""
    return int(n) if n.isdigit() else 1


def prouve(tete, tetes=()):
    """La branche principale a-t-elle tout ce que porte ce commit ? `tetes` : celles des PR `fusionnees`."""
    if tete in tetes or not manquent(tete, tetes):
        return True
    main = depot.brut("rev-parse", "--verify", "-q", f"refs/remotes/{reglages.ORIGINE}", check=False).strip()
    return bool(main) and conflits.deja_dans(main, tete)
