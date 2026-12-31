"""Le worktree d'une tâche : le créer et le préparer, savoir ce qu'on y perdrait, le retirer."""

import json
import os
import shutil
import subprocess
import sys
import time

from atboard.contexte import archives
from atboard.pr import acquis, github
from atboard.socle import commun, depot, modules, reglages, systeme
from atboard.socle.depot import dirty_files, liens
from atboard.taches import depart, gardes, registre, trouver

# La préparation d'un worktree (`reglages.WT_PREPARER`) : son enveloppe mémoire dans la tranche des agents, et sa durée.
CROCHET = "hook-create"  # la commande que Claude Code lance pour avoir un worktree (`cmd_hook_create`, installation/crochets.py)
INTROUVABLE, TROP_LONGUE = 127, 124  # ses codes de sortie quand elle n'a pas pu partir, ou pas finir : ceux d'un shell


def account_of_env():
    """Le compte de la session qui appelle : celui du dossier de Claude Code que nomme son environnement."""
    return systeme.compte_du_dossier(os.environ.get("CLAUDE_CONFIG_DIR"))


def link_local_files(path):
    for rel in liens():
        src = os.path.join(reglages.MAIN, rel)
        dst = os.path.join(path, rel)
        if not os.path.lexists(src) or os.path.lexists(dst):
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        os.symlink(src, dst)


def preparer(path):
    """Lance dans ce worktree la commande qui le prépare (`reglages.WT_PREPARER` : ses dépendances, que chaque worktree a pour
    lui) et rend (code, durée, journal) ; None si l'installation n'en a réglé aucune."""
    if not reglages.WT_PREPARER:
        return None
    log = f"{reglages.STATE}/logs/{os.path.basename(path)}.preparation.log"
    os.makedirs(os.path.dirname(log), exist_ok=True)
    env = dict(os.environ)
    if reglages.WT_PREPARER_PATH:  # là où vit l'outil du projet (son Node, son Python), que le PATH d'un crochet ne connaît pas toujours
        env["PATH"] = f"{reglages.WT_PREPARER_PATH}:{env.get('PATH') or os.defpath}"
    cmd = list(reglages.WT_PREPARER)
    if os.geteuid() == 0 and shutil.which("systemd-run"):
        cmd = ["systemd-run", "--scope", "--quiet", "--collect", f"--slice={reglages.SLICE}",
               "-p", f"MemoryMax={reglages.WT_PREPARER_MEMOIRE}", "-p", f"MemorySwapMax={reglages.WT_PREPARER_ECHANGE}", "--", "nice", "-n", "10", *cmd]  # fmt: skip
    began = time.monotonic()
    with open(log, "w", encoding="utf-8") as out:
        try:
            code = subprocess.run(cmd, cwd=path, env=env, stdout=out, stderr=subprocess.STDOUT, timeout=reglages.WT_PREPARER_DELAI).returncode
        except OSError as exc:  # la commande réglée n'existe pas sur cette machine, ou pas dans ce PATH
            code = INTROUVABLE
            out.write(f"atboard : « {reglages.WT_PREPARER[0]} » n'a pas pu être lancé : {exc}\n")
        except subprocess.TimeoutExpired:
            code = TROP_LONGUE
            out.write(f"atboard : arrêtée après {reglages.WT_PREPARER_DELAI} s.\n")
    os.chmod(log, 0o644)
    return code, time.monotonic() - began, log


def unique_name(base, pris=()):
    name, n = base, 1
    existing = set(commun.run(["git", "branch", "--list", "--format=%(refname:short)"]).splitlines())
    while name in pris or any(os.path.lexists(f"{r}/{name}") for r in (reglages.WT_ROOT, reglages.DISCUSSIONS)) or f"tache/{name}" in existing or archives.existe(name):
        n += 1
        name = f"{base}-{n}"
    return name


def create_worktree(name, start=None, branch=None, detach=False):
    """Crée et prépare le worktree de ce nom, sous `reglages.WT_ROOT`, depuis `start` (sinon la branche principale). Rend (chemin, branche)."""
    start = start or reglages.ORIGINE
    os.makedirs(reglages.WT_ROOT, exist_ok=True)
    depot.git("fetch", "-q", "origin", reglages.BRANCHE, check=False, timeout=60)
    path = f"{reglages.WT_ROOT}/{name}"
    if detach:
        depot.git("worktree", "add", "-q", "--detach", path, start)
        branch = None
    else:
        branch = branch or f"tache/{name}"
        # --no-track : la branche n'a pas la principale pour amont (un `git push` nu ne la vise jamais).
        depot.git("worktree", "add", "-q", "--no-track", "-b", branch, path, start)
    try:
        link_local_files(path)
        fait = preparer(path)
        if fait and fait[0] != 0:
            commun.dire(f"{reglages.NOM} : la préparation du worktree a échoué (code {fait[0]}, journal {fait[2]}) — `{reglages.NOM} deps` pour réessayer.")
        elif fait:
            commun.dire(f"atboard : worktree préparé en {fait[1]:.0f} s.")
    except Exception as exc:  # le worktree existe : on le rend quand même, l'agent verra le problème
        commun.dire(f"atboard : préparation incomplète ({exc}).")
    modules.appeler("worktree_cree", path)
    return path, branch


def cmd_hook_create(_argv):
    data = json.load(sys.stdin)
    common = depot.git("rev-parse", "--path-format=absolute", "--git-common-dir", cwd=data.get("cwd") or reglages.MAIN, check=False)
    if common and os.path.realpath(common) != os.path.realpath(reglages.MAIN + "/.git"):
        commun.die(f"dépôt inattendu ({common}) : ce crochet ne sert que {reglages.MAIN}.", 1)
    name = unique_name(commun.slug(data.get("name") or "tache"))
    try:
        with commun.sortie_reservee():
            path, branch = create_worktree(name)
    except Exception as exc:
        commun.die(f"création du worktree impossible : {exc}", 1)
    registre.reg_write(name, {"nom": name, "chemin": path, "branche": branch, "cree": commun.now_iso(),
                              "compte": account_of_env(), "session_claude": data.get("session_id")})  # fmt: skip
    commun.dire(f"atboard : tâche « {name} » — {path}, branche {branch}.")
    print(path)
    return 0


def tetes(path):
    """(sa branche, ce qu'elle porte) : HEAD ; et, quand il est ailleurs (détaché, une `release/…`), sa branche aussi, dont les commits ne
    s'y voient plus."""
    branche = depot.git("rev-parse", "--abbrev-ref", "HEAD", cwd=path, check=False)
    nom = os.path.basename(path)
    if not depot.hors_de_sa_branche(nom, branche):
        return branche, ["HEAD"]
    branche = depot.branche_de_naissance(nom)
    return branche, ["HEAD", *([f"refs/heads/{branche}"] if branche else [])]


def rien_a_elle(nom, path):
    """Elle ne porte rien que main n'ait déjà : aucun commit, ou ceux que le propriétaire a posés sur main (`posee`)."""
    posee = (registre.reg_read(nom).get("posee") or {}).get("tete")
    dit = lambda *args: depot.git(*args, cwd=path, check=False)  # noqa: E731
    return all(bool(posee) and dit("rev-parse", tete) == posee or dit("rev-list", "--count", f"{reglages.ORIGINE}..{tete}") == "0" for tete in tetes(path)[1])


def hors_branche(wt):
    """Combien de commits faits sur un HEAD détaché ne sont ni sur la branche de la tâche, ni sur GitHub : rien d'autre ne les garde."""
    if not wt.get("detachee"):
        return 0
    sienne = [f"refs/heads/{wt['branche']}"] if wt["branche"] else []
    n = depot.git("rev-list", "--count", wt["detachee"], "--not", reglages.ORIGINE, *sienne, "--remotes=origin", check=False)
    return int(n) if n.isdigit() else 1


def dans_main(path, prs):
    """Tout ce que porte ce worktree est-il prouvé dans main ? `prs` : ce que rend `acquis.connues`."""
    entrees = acquis.fusionnees(prs)
    return all(acquis.prouve(depot.git("rev-parse", tete, cwd=path, check=False), entrees) for tete in tetes(path)[1])


def commits_only_here(path):
    """Nombre de commits du worktree que GitHub n'a pas : ni main, ni la branche poussée, ni la tête de sa PR (gardée
    même quand la branche est supprimée), ni ce qui a été posé sur main. Ni ce qui est prouvé dans main sous une autre forme, quelle que soit
    la branche où l'agent s'est mis (pr/acquis.py). Au moindre doute, ils comptent : on garde le worktree."""
    nom = os.path.basename(path)
    if rien_a_elle(nom, path):
        return 0
    branch, siennes = tetes(path)
    if dans_main(path, acquis.connues()):
        return 0
    known = [reglages.ORIGINE, *(["--remotes=origin"] if len(siennes) > 1 or branch is None else [])]  # ailleurs que sur sa branche : ce que GitHub a sous un autre nom n'est pas perdu
    if branch and depot.git("rev-parse", "--verify", "-q", f"refs/remotes/origin/{branch}", cwd=path, check=False):
        known.append(f"refs/remotes/origin/{branch}")
    pr = trouver.pr_de(nom, branch)
    if pr:
        ref = f"refs/remotes/origin/pr/{pr['number']}"
        depot.git("fetch", "-q", "origin", f"+refs/pull/{pr['number']}/head:{ref}", cwd=path, check=False)
        if depot.git("rev-parse", "--verify", "-q", ref, cwd=path, check=False):
            known.append(ref)
    count = depot.git("rev-list", "--count", *siennes, "--not", *known, *([posee] if (posee := (registre.reg_read(nom).get("posee") or {}).get("tete")) else []), cwd=path, check=False)
    return int(count) if count.isdigit() else 1


def unpushed_work(path):
    """Ce qui serait perdu en retirant le worktree : [raison]."""
    reasons = []
    dirty = dirty_files(path)
    if dirty:
        reasons.append(f"{len(dirty)} fichier(s) modifié(s) non commité(s)")
    ahead = commits_only_here(path)
    if ahead:
        reasons.append(f"{ahead} commit(s) non poussé(s)")
    return reasons


def remove_worktree(path, force_branch=False):
    branch, name = tetes(path)[0], os.path.basename(path)
    pr = trouver.pr_de(name, branch) or trouver.pr_fusionnee(depot.git("rev-parse", "HEAD", cwd=path, check=False))
    archives.clore(name, path, branch, pr)  # avant : sa fiche et ses échanges lui survivent
    depot.git("worktree", "remove", "--force", path)
    if branch and branch.startswith("tache/") and (force_branch or github.pr_state(branch) in ("MERGED", "CLOSED")):
        depot.git("branch", "-D", branch, check=False)
    elif branch != f"tache/{name}" and depot.git("rev-list", "--count", f"refs/heads/tache/{name}", "--not", reglages.ORIGINE, check=False) == "0":
        depot.git("branch", "-D", f"tache/{name}", check=False)  # l'agent était sur une autre, qui reste ; la sienne n'a jamais rien porté
    registre.reg_effacer(name)
    gardes.ranger(name, garder=not pr)
    depart.effacer(name)
    modules.appeler("worktree_retire", name)


def cmd_hook_remove(_argv):
    data = json.load(sys.stdin)
    path = os.path.realpath(data.get("worktree_path", ""))
    if not path.startswith(reglages.WT_PREFIXES):
        depot.git("worktree", "remove", "--force", path, check=False)
        return 0
    if not os.path.isdir(path):
        return 0
    reasons = unpushed_work(path)
    if reasons:
        commun.dire(f"{reglages.NOM} : worktree gardé ({'; '.join(reasons)}) : {path}. `{reglages.NOM} menage` le retirera après la fusion.")
        return 1
    remove_worktree(path)
    return 0


def cmd_deps(argv):
    wt = trouver.find_task(argv[0]) if argv else {"chemin": os.getcwd()}
    if "chemin" not in wt:
        commun.die(f"la PR #{wt['pr']['number']} n'a pas de worktree ici.")
    top = depot.git("rev-parse", "--show-toplevel", cwd=wt["chemin"])
    if not top.startswith(reglages.WT_PREFIXES):
        commun.die("à lancer dans un worktree de tâche (ou avec son nom) : le dépôt principal garde ses dépendances.")
    link_local_files(top)
    fait = preparer(top)
    if not fait:
        print("Aucune préparation n'est réglée pour les worktrees de ce projet (`[worktree] preparer`) : rien à refaire.")
        return 0
    code, took, log = fait
    print(f"Préparation : code {code} en {took:.0f} s (journal {log}).")
    return code
