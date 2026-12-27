"""Poser un choix de PR sur la production, sans aucun dossier de travail : `git merge-tree` fait la fusion dans les objets de git.

L'essai que voit le propriétaire et la préparation sont le même calcul. Auteurs, dates et messages viennent des commits d'origine : deux
fois le même choix sur la même production donnent le même commit, au caractère près. C'est lui que l'accord désigne."""

import os
import subprocess

from atboard.socle import depot, reglages

NEUTRE = {f"GIT_{qui}_{quoi}": v for qui in ("AUTHOR", "COMMITTER") for quoi, v in (("NAME", "atboard"), ("EMAIL", "atboard@localhost"), ("DATE", "@0 +0000"))}
CANDIDATS = 12  # au-delà, chercher laquelle manque prendrait trop longtemps : toutes sont proposées


def _git(*args, entree=None, env=None):
    return subprocess.run(["git", *args], cwd=reglages.MAIN, input=entree, capture_output=True, text=True, errors="surrogateescape", timeout=60, env={**os.environ, **(env or {})})


def _dit(*args, **kw):
    fait = _git(*args, **kw)
    if fait.returncode:
        raise RuntimeError(f"git {args[0]} : {fait.stderr.strip()[-300:]}")
    return fait.stdout


def _objet(arbre, *parents):
    return _dit("commit-tree", arbre, *(x for p in parents for x in ("-p", p)), entree="essai\n", env=NEUTRE).strip()


def poser(tete, commit):
    """(le commit posé sur `tete`, None), ou (None, les fichiers en conflit)."""
    avant = _objet(f"{commit}^1^{{tree}}")
    fait = _git("merge-tree", "--write-tree", "--name-only", "--no-messages", "-z", _objet(f"{tete}^{{tree}}", avant), _objet(f"{commit}^{{tree}}", avant))
    if fait.returncode not in (0, 1):
        raise RuntimeError(f"git merge-tree : {fait.stderr.strip()[-300:]}")
    arbre, *fichiers = [x for x in fait.stdout.split("\0") if x]
    if fait.returncode:
        return None, list(dict.fromkeys(fichiers))
    nom, mel, date, quand, corps = _dit("show", "-s", "--date=raw", "--format=%an%x1f%ae%x1f%ad%x1f%cd%x1f%B", commit).split("\x1f", 4)
    qui = {"GIT_AUTHOR_NAME": nom or "?", "GIT_AUTHOR_EMAIL": mel, "GIT_AUTHOR_DATE": f"@{date}", "GIT_COMMITTER_DATE": f"@{quand}",
           "GIT_COMMITTER_NAME": NEUTRE["GIT_COMMITTER_NAME"], "GIT_COMMITTER_EMAIL": NEUTRE["GIT_COMMITTER_EMAIL"]}  # fmt: skip
    message = f"{corps.strip()}\n\n(cherry picked from commit {commit})\n"
    return _dit("commit-tree", arbre, "-p", tete, entree=message, env=qui).strip(), None


def _enchainer(base, elements, choix):
    """(la tête obtenue, None), ou (None, (l'élément, le commit, ses fichiers en conflit)). Dans l'ordre de main."""
    ordre = {sha: i for i, sha in enumerate(depot.brut("rev-list", "--first-parent", "--reverse", reglages.ORIGINE).split())}
    a_poser = sorted(((ordre.get(sha, -1), sha, e) for e in elements if e["cle"] in choix for sha in e["commits"]), key=lambda x: x[0])
    tete = base
    for _, sha, element in a_poser:
        posee, fichiers = poser(tete, sha)
        if fichiers is not None:
            return None, (element, ordre.get(sha, -1), fichiers)
        tete = posee
    return tete, None


def _manquent(etat, choix, rang, fichiers):
    """Les lignes écartées qui règlent ce conflit : une seule si elle suffit, sinon toutes celles qui touchent les mêmes fichiers avant."""
    ordre = {sha: i for i, sha in enumerate(depot.brut("rev-list", "--first-parent", "--reverse", reglages.ORIGINE).split())}

    def touche(e):
        return any(ordre.get(sha, rang) < rang and set(depot.brut("diff-tree", "-r", "-z", "--name-only", f"{sha}^1", sha).split("\0")) & set(fichiers) for sha in e["commits"])

    def passe(cles):
        conflit = _enchainer(etat["base"], etat["elements"], choix | set(cles))[1]
        return conflit is None or conflit[1] > rang

    cles = [e["cle"] for e in etat["elements"] if e["cle"] not in choix and touche(e)]
    if len(cles) <= CANDIDATS:
        for cle in reversed(cles):  # la plus proche d'abord
            if passe([cle]):
                return [cle]
    return cles if cles and passe(cles) else []


def essayer(etat, choix):
    """{tout, commit, conflit} de ce choix (des clés d'`elements`) ; ValueError s'il ne veut rien dire."""
    connues, choix = {e["cle"] for e in etat["elements"]}, set(choix)
    if choix - connues:
        raise ValueError("ce choix nomme un élément qui n'attend plus")
    choix |= {e["cle"] for e in etat["elements"] if e["impose"]}
    if etat["connu"] and not choix:
        raise ValueError("rien n'est choisi")
    if choix == connues:  # contenu inconnu compris : tout main est la seule chose sûre
        return {"tout": True, "commit": etat["main"], "conflit": None}
    if not etat["partiel"]:
        raise ValueError(f"ici, seul tout {reglages.BRANCHE} peut partir")
    commit, conflit = _enchainer(etat["base"], etat["elements"], choix)
    if conflit:
        element, rang, fichiers = conflit
        return {"tout": False, "commit": None, "conflit": {"cle": element["cle"], "fichiers": fichiers[:5], "inclure": _manquent(etat, choix, rang, fichiers)}}
    return {"tout": False, "commit": commit, "conflit": None}
