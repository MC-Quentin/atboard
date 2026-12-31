"""Le dépôt : git, GitHub par `gh`, les worktrees des tâches."""

import json
import os
import re
import subprocess

from atboard.socle import commun, reglages


LIVRAISON = "release/"  # le début du nom d'une branche que prépare une mise en production (versions/livrer.py)


def git(*args, cwd=None, check=True, timeout=120):
    return commun.run(["git", *args], cwd=cwd, check=check, timeout=timeout)


def brut(*args, timeout=60, check=True):
    """Ce que git écrit, blancs compris : une sortie découpée par champs peut finir par un champ vide."""
    return commun.run(["git", *args], check=check, timeout=timeout, brut=True)


def essayer(*args, cwd, texte=True):
    """Ce que dit git, ou None : refusé, ou trop long (GitHub muet n'empêche pas une capture)."""
    try:
        done = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=texte, timeout=30)
    except subprocess.TimeoutExpired:
        return None
    return done.stdout if done.returncode == 0 else None


def detourne():
    """Pourquoi git, lancé dans l'arbre principal, ne travaille pas dans cet arbre ; None s'il y travaille. Un `core.worktree` resté
    dans sa configuration (un `git init` lancé avec GIT_DIR et GIT_WORK_TREE y suffit) lui en fait regarder un autre : tout ce qu'il
    dirait de l'arbre principal serait faux, et ce qu'il y ferait irait ailleurs."""
    try:
        vu = essayer("rev-parse", "--show-toplevel", cwd=reglages.MAIN)
    except OSError:  # le dossier n'existe pas
        vu = None
    if vu is None:
        return f"{reglages.MAIN} n'est pas un dépôt que git sait lire (un `core.worktree` qui mène à un dossier disparu y suffit)"
    if os.path.realpath(vu.strip()) == os.path.realpath(reglages.MAIN):
        return None
    impose = (essayer("config", "--local", "--get", "core.worktree", cwd=reglages.MAIN) or "").strip()
    remede = " : `core.worktree` est resté dans sa configuration, `git config --local --unset core.worktree` l'en retire" if impose else ""
    return f"dans {reglages.MAIN}, git travaille en fait dans {vu.strip()}{remede}"


def has_commit(sha):
    return bool(reglages.SHA_RE.match(sha or "")) and git("cat-file", "-t", sha, check=False, timeout=10) == "commit"


def est_ancetre(ancien, recent):
    """`recent` contient-il déjà ce commit ?"""
    return commun.run(["git", "merge-base", "--is-ancestor", ancien, recent], check=False, quiet=True, timeout=10).returncode == 0


DECRIRE = ("describe", "--tags", "--match=v[0-9]*.[0-9]*.[0-9]*", "--exclude=*-*")  # git : ce commit, dit depuis la dernière version publiée


def numero(dit):
    """Le numéro de version que donne git (`DECRIRE`) : « v0.2.0 » → « 0.2.0 » ; trois commits plus loin, « v0.2.0-3-gabc1234 » →
    « 0.2.0+3 ». Vide : aucune version publiée derrière ce commit."""
    lu = re.fullmatch(r"v(\d+\.\d+\.\d+)(?:-(\d+)-g[0-9a-f]+)?", (dit or "").strip())
    return "" if not lu else f"{lu[1]}+{lu[2]}" if lu[2] else lu[1]


def gh_json(*args, timeout=90):
    return json.loads(commun.sh("gh", *args, timeout=timeout) or "null")


def gh(*args, timeout=40):
    """Comme gh_json, mais None si GitHub ne répond pas : une page ou un relevé s'en passe, le journal dit pourquoi."""
    try:
        return gh_json(*args, timeout=timeout)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        commun.dire(f"gh : {str(exc)[-200:] if isinstance(exc, RuntimeError) else type(exc).__name__}")
    return None


def _fiche(nom):
    """Ce que le registre des tâches sait de celle-ci (taches/registre.py)."""
    return commun.lire_json(f"{reglages.REGISTRE}/{nom}.json")


def hors_de_sa_branche(nom, tete):
    """Cette tâche est-elle ailleurs un moment, sa branche à elle inchangée ? HEAD détaché (« HEAD » : une livraison qui essaie un commit exact,
    un rebase en route), ou une tâche de livraison posée sur la branche qu'elle livre."""
    return tete == "HEAD" or tete.startswith(LIVRAISON) and bool(_fiche(nom).get("livraison"))


def branche_de_naissance(nom, prises=()):
    """La branche d'une tâche qui n'y est pas en ce moment : celle que dit sa fiche, sinon celle qu'elle a reçue en naissant. None si elle
    n'existe plus, ou si un autre worktree la porte (`prises`)."""
    dites = (_fiche(nom).get("branche"), f"tache/{nom}")
    return next((b for b in dict.fromkeys(dites) if b and b not in prises and git("rev-parse", "--verify", "-q", f"refs/heads/{b}", check=False, timeout=10)), None)


def worktrees():
    """[{chemin, branche, nom, detachee}] des worktrees de tâche (sous `reglages.WT_RACINES`). `detachee` : le commit où elle est quand ce
    n'est pas sur sa branche, sinon None ; `branche` reste la sienne : None seulement si elle n'existe pas."""
    out, cur = [], {}
    for line in git("worktree", "list", "--porcelain").splitlines() + [""]:
        if not line:
            if cur.get("worktree", "").startswith(reglages.WT_PREFIXES) and not os.path.basename(cur["worktree"]).startswith("_"):
                path, branche = cur["worktree"], cur.get("branch", "").removeprefix("refs/heads/")
                out.append({"chemin": path, "nom": os.path.basename(path), "branche": branche or None,
                            "detachee": cur.get("HEAD") if hors_de_sa_branche(os.path.basename(path), branche or "HEAD") else None})  # fmt: skip
            cur = {}
            continue
        key, _, value = line.partition(" ")
        cur[key] = value or True
    prises = {w["branche"] for w in out}
    for w in out:
        if w["detachee"]:
            w["branche"] = branche_de_naissance(w["nom"], prises)
    return out


def place(nom):
    """Le dossier de cette tâche ou de cette discussion ; celui qu'aurait son worktree, s'il n'y en a pas encore."""
    return next((f"{r}/{nom}" for r in reglages.WT_RACINES if os.path.isdir(f"{r}/{nom}")), f"{reglages.WT_ROOT}/{nom}")


def en_lecture(chemin):
    """Ce dossier est-il celui d'une discussion ? Tout agent qui s'y ouvre est en lecture seule, qui que ce soit qui l'ouvre."""
    return chemin.startswith(reglages.DISCUSSIONS + "/")


def discussions():
    """[{chemin, nom, branche, detachee, discussion}] des discussions ouvertes, comme `worktrees` ; elles n'ont pas de branche."""
    try:
        noms = sorted(e.name for e in os.scandir(reglages.DISCUSSIONS) if e.is_dir(follow_symlinks=False) and reglages.NAME_RE.match(e.name))
    except OSError:
        return []
    return [{"chemin": f"{reglages.DISCUSSIONS}/{nom}", "nom": nom, "branche": None, "detachee": None, "discussion": True} for nom in noms]


def dossiers():
    """{nom: dossier} de toutes les conversations d'ici, tâches et discussions : ce qui se met en veille, se compte et se surveille."""
    return {w["nom"]: w["chemin"] for w in (*worktrees(), *discussions())}


def liens():
    """Les fichiers locaux du dépôt principal (non versionnés) que chaque worktree lit comme lui, reliés et jamais copiés :
    `reglages.WT_LIENS`, en chemins propres. Un chemin qui sortirait du dépôt est ignoré."""
    propres = [os.path.normpath(rel) for rel in reglages.WT_LIENS if rel.strip()]
    return [rel for rel in propres if rel != "." and not os.path.isabs(rel) and rel.split(os.sep)[0] != ".."]


def dirty_files(path):
    """Fichiers modifiés ou nouveaux du worktree, hors des liens locaux posés par le crochet (une branche
    partie avant que .gitignore ne les couvre les voit comme nouveaux)."""
    out = git("status", "--porcelain", cwd=path, check=False)
    relies = set(liens())
    return [l for l in out.splitlines() if l and l[3:].rstrip("/") not in relies]


def sans_worktree(racine, dossiers):
    """Les dossiers de `racine` (un par tâche) dont la tâche n'a plus de worktree. Le disque fait foi, pas une liste : vide
    ou fausse, elle effacerait les images de tout le monde. Aucun dossier de worktrees visible : rien."""
    if not os.path.isdir(racine) or not os.path.isdir(dossiers[0]):
        return []
    return sorted(t for t in os.listdir(racine) if not any(os.path.isdir(os.path.join(d, t)) for d in dossiers))


def nom_dans(adresse):
    """« compte/depot » que dit cette adresse ; vide si elle ne mène pas à GitHub."""
    trouve = re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?/?$", adresse.strip())
    return trouve[1] if trouve else ""


def nom_github():
    """« compte/depot » du projet : celui des réglages, sinon celui que dit `origin` ; vide si ce n'est pas GitHub."""
    return reglages.DEPOT_GITHUB or nom_dans(brut("remote", "get-url", "origin", check=False))


def depot_gh():
    """Ce qui dit à `gh` de quel dépôt on parle : celui des réglages. Vide : il le lit lui-même là où on le lance."""
    return ["--repo", reglages.DEPOT_GITHUB] if reglages.DEPOT_GITHUB else []
