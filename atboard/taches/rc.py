"""Le serveur Remote Control d'un compte : depuis l'app Claude (téléphone, tablette, ordinateur, claude.ai/code › Code › la
machine), chaque nouvelle session part dans SON worktree (le crochet `atboard hook-create`).

    atboard-rc <compte> start|stop        lancé par l'unité du compte, `reglages.RC_UNITE` (bin/atboard-rc)

Claude Code veut un terminal : il tourne dans un tmux caché que personne n'a besoin d'ouvrir. Son écran, en cas de doute :
`tmux -S <reglages.RC_DIR>/<compte>.sock capture-pane -p`. C'est le binaire officiel, lancé tel quel avec le compte que son
propriétaire a connecté lui-même : rien ici ne lit ni n'écrit un identifiant.
"""

import os
import shlex
import subprocess

from atboard.socle import commun, reglages, systeme

QUI = "atboard-rc"
SESSION = "rc"  # la seule session de ce tmux


def socket(compte):
    return f"{reglages.RC_DIR}/{compte}.sock"


def fichier_pid(compte):
    """Ce que l'unité lit (`PIDFile=`) pour suivre le serveur, et le relancer s'il s'arrête."""
    return f"{reglages.RC_DIR}/{compte}.pid"


def commande(compte):
    """Ce que tmux lance : Claude Code dans l'environnement de ce compte, sans la clé ni le dossier qu'aurait le lanceur, et sans
    se croire dans tmux. `--spawn worktree` : chaque session demande son worktree au crochet de l'outil."""
    dossier = systeme.dossier_claude(compte)
    return ["env", "-u", "ANTHROPIC_API_KEY", "-u", "CLAUDE_CONFIG_DIR", "-u", "TMUX", f"HOME={reglages.DOMICILE}",
            *([f"CLAUDE_CONFIG_DIR={dossier}"] if dossier else []),
            reglages.CLAUDE, "remote-control", "--spawn", "worktree", "--no-create-session-in-dir",
            "--capacity", str(reglages.RC_CAPACITY[compte]), "--remote-control-session-name-prefix", reglages.PREFIXE]  # fmt: skip


def tmux(compte, *args):
    return subprocess.run(["tmux", "-S", socket(compte), *args], capture_output=True, text=True, errors="replace", timeout=30)


def arreter(compte):
    """Ferme le serveur, et avec lui les sessions qu'il a ouvertes. Rien à fermer n'est pas une erreur."""
    try:
        tmux(compte, "kill-server")
    except (OSError, subprocess.SubprocessError):
        pass
    return 0


def demarrer(compte):
    """Un serveur neuf dans son tmux, et le numéro de ce tmux pour l'unité. 0, ou 1 avec la raison."""
    arreter(compte)  # celui d'avant, s'il en reste un : ses sessions viendraient en double
    fait = tmux(compte, "new-session", "-d", "-s", SESSION, "-x", "200", "-y", "50", "-c", reglages.MAIN, shlex.join(commande(compte)))
    numero = tmux(compte, "display-message", "-p", "#{pid}") if fait.returncode == 0 else fait
    if numero.returncode != 0 or not numero.stdout.strip().isdigit():
        commun.dire(f"{QUI} : le serveur de « {compte} » n'a pas démarré : {(numero.stderr or numero.stdout).strip()[-300:] or 'tmux ne dit rien'}")
        return 1
    commun.ecrire(fichier_pid(compte), numero.stdout.strip() + "\n")
    return 0


def main(argv):
    """`atboard-rc <compte> [start|stop]` : le code de sortie. Sans action : start, comme l'unité le demande."""
    if not argv or argv[0].startswith("-") or argv[1:] not in ([], ["start"], ["stop"]):
        commun.die("usage : atboard-rc <compte> start|stop", qui=QUI)
    compte = systeme.exiger_compte(argv[0], qui=QUI, parmi=[*reglages.PROFILS])  # seul Claude Code a de tels serveurs
    if argv[1:] != ["stop"] and not reglages.RC_CAPACITY[compte]:
        commun.die(f"« {compte} » n'a pas de serveur ici (`[comptes.{compte}] capacite = 0`)", qui=QUI)
    os.makedirs(reglages.RC_DIR, mode=0o700, exist_ok=True)
    if argv[1:] == ["stop"]:
        return arreter(compte)
    try:
        return demarrer(compte)
    except (OSError, subprocess.SubprocessError) as exc:  # tmux absent, ou muet
        commun.die(f"le serveur de « {compte} » n'a pas démarré : {type(exc).__name__} : {exc}", 1, QUI)
