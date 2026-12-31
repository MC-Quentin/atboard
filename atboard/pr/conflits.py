"""Une PR se fusionne-t-elle encore sans conflit ? Et main a-t-il déjà ce qu'elle porte ? Demandé à git, sur cette machine, entre deux commits : GitHub, lui, ne le sait que
quelques dizaines de secondes après que main a bougé, et ne nomme pas les fichiers. Aucun dossier de travail n'est touché."""

import subprocess

from atboard.socle import cache, depot, reglages

_VUS = cache.Recents(500)  # (main, tête) → l'arbre qu'elles feraient, et leurs fichiers en conflit : entre deux commits, la réponse ne change jamais
_DEJA = cache.Recents(500)  # (main, tête) → main a-t-il déjà tout de cette tête ?


def _essai(main, tete):
    """(l'arbre, [les fichiers en conflit]) de cette fusion d'essai, ou None si git n'a pas pu la faire (avant 2.38, il ne sait pas)."""
    if (main, tete) not in _VUS:
        try:
            fait = subprocess.run(["git", "merge-tree", "--write-tree", "--name-only", "--no-messages", "-z", main, tete], cwd=reglages.MAIN,
                                  capture_output=True, text=True, errors="replace", timeout=30)  # fmt: skip
        except subprocess.TimeoutExpired:
            return None
        dit = [x for x in fait.stdout.split("\0") if x]  # l'arbre, puis les fichiers en conflit
        if fait.returncode not in (0, 1) or not dit:  # un commit inconnu sort aussi en 1, sans rien écrire
            return None
        _VUS[main, tete] = dit[0], list(dict.fromkeys(dit[1:])) if fait.returncode else []
    return _VUS[main, tete]


def fichiers(main, tete):
    """Ceux que cette tête et ce main changent tous deux au même endroit ([] : elle se fusionne), ou None si git n'a pas pu le dire."""
    vu = _essai(main, tete)
    return vu and vu[1]


def deja_dans(main, tete):
    """Fusionner cette tête dans ce main n'y changerait-il rien ? C'est le cas d'un travail arrivé par une PR écrasée en un commit. Des commits
    qui, ensemble, ne changent rien (un essai, puis son retrait) ne prouvent pas que main ait eu ce qu'ils portaient : non."""
    if (main, tete) not in _DEJA:
        vu = _essai(main, tete)
        if not vu:
            return False
        arbre = lambda commit: depot.brut("rev-parse", "--verify", "-q", f"{commit}^{{tree}}", check=False).strip()  # noqa: E731
        depart = depot.brut("merge-base", main, tete, check=False).strip()
        _DEJA[main, tete] = bool(not vu[1] and depart and vu[0] == arbre(main) and arbre(tete) != arbre(depart))
    return _DEJA[main, tete]


def avec_main(tete):
    """Les mêmes, avec le main de GitHub à l'instant : une autre PR vient peut-être d'y entrer. [] si on ne peut pas le dire."""
    try:
        depot.brut("fetch", "-q", "origin", timeout=30, check=False)
    except subprocess.TimeoutExpired:  # GitHub muet : celui qu'on a déjà
        pass
    main = depot.brut("rev-parse", "--verify", "-q", f"refs/remotes/{reglages.ORIGINE}", check=False).strip()
    return main and fichiers(main, tete) or []


def nommer(siens, combien=4):
    """« a.txt, b.txt et 3 autres »."""
    reste = len(siens) - combien
    return ", ".join(siens[:combien]) + (f" et {reste} autre{'s' if reste > 1 else ''}" if reste > 0 else "")
