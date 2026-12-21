"""La page agit par la commande `atboard`, jamais à sa place : tout de suite, ou dans une unité qui survit à la requête."""

import os
import subprocess

from atboard.socle import reglages


def run_atboard(*args, timeout=90):
    done = subprocess.run([reglages.ATBOARD, *args], capture_output=True, text=True, timeout=timeout, cwd=reglages.MAIN, env=dict(os.environ, HOME=reglages.DOMICILE))
    return done.returncode, (done.stdout or "").strip(), (done.stderr or "").strip()


def in_unit(unit, *args, wait=False, tranche=reglages.SLICE):
    """Une commande `atboard` dans une unité transitoire (journal : journalctl) ; None, ou l'erreur. wait : jusqu'à sa fin,
    sinon elle survit à la requête. `$$` : systemd remplacerait `${…}` dans la consigne."""
    # --description : par défaut la commande, consigne comprise, dont les lignes casseraient le fichier de l'unité.
    cmd = ["systemd-run", f"--unit={unit}", f"--description=atboard — {args[0]}", "--collect", "--quiet", f"--slice={tranche}", f"--setenv=HOME={reglages.DOMICILE}",
           *([f"--setenv=ATBOARD_CONFIG={reglages.CONFIG}"] if reglages.CONFIG else []),  # elle tourne dans « / » : ses réglages ne se devinent pas
           *(("--wait", "--pipe") if wait else ()), reglages.ATBOARD, *(a.replace("$", "$$") for a in args)]  # fmt: skip
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=90, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:  # l'unité, elle, continue
        return "toujours en cours après 90 s : ne renvoie pas le message, il est parti"
    return None if done.returncode == 0 else (done.stderr.strip()[-300:] or "refusé")
