"""Le serveur Remote Control d'un compte : depuis l'app Claude (téléphone, tablette, ordinateur, claude.ai/code › Code › la
machine), chaque nouvelle session part dans SON worktree (le crochet `atboard hook-create`).

    atboard-rc <compte> start|stop        lancé par l'unité du compte, `reglages.RC_UNITE` (bin/atboard-rc)

Son propriétaire l'allume ou l'éteint dans « Réglages » (`regler`) : éteint, il le reste après un redémarrage de la machine, une
réinstallation ou une mise à jour, car l'unité et l'installateur regardent tous deux `reglages.RC_ETEINTS`.

Claude Code veut un terminal : il tourne dans un tmux caché que personne n'a besoin d'ouvrir. Son écran, en cas de doute :
`tmux -S <reglages.RC_DIR>/<compte>.sock capture-pane -p`. C'est le binaire officiel, lancé tel quel avec le compte que son
propriétaire a connecté lui-même : rien ici ne lit ni n'écrit un identifiant.
"""

import contextlib
import os
import shlex
import subprocess

from atboard.socle import commun, connecteurs, reglages, systeme

QUI = "atboard-rc"
SESSION = "rc"  # la seule session de ce tmux
DELAI = 90  # s ; l'unité laisse 30 s au serveur pour finir, puis 30 à ses sessions


class Ouvertes(ValueError):
    """L'éteindre fermerait des sessions que le propriétaire n'a pas vues."""

    def __init__(self, nombre):
        super().__init__(f"{nombre} sessions de l'app se fermeraient avec lui" if nombre > 1 else "une session de l'app se fermerait avec lui")
        self.nombre = nombre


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


# ── Allumé ou éteint, au choix du propriétaire ─────────────────────────────────────────────────


def _groupe(compte, fichier):
    """Ce que le noyau dit de son unité ; vide si elle ne tourne pas."""
    return commun.lire(f"{reglages.CGROUPS}/{reglages.SLICE}/{reglages.RC_UNITE.format(compte)}/{fichier}")


def sessions(compte):
    """Combien de sessions ce serveur tient ouvertes : les processus Claude de son unité, sans lui, ni ceux qu'une session lance elle-même."""
    claudes = set()
    for pid in _groupe(compte, "cgroup.procs").split():
        argv = [a for a in commun.lire(f"/proc/{pid}/cmdline").split("\0") if a]
        if systeme.est_claude(argv) and "remote-control" not in argv[1:3]:  # lancé par Node, son nom passe devant
            claudes.add(int(pid))
    return sum(1 for pid in claudes if not claudes.intersection(systeme.lignee(pid)[1:]))


def etat(compte):
    """Ce que les réglages de la page en montrent : voulu ou non, s'il tourne, ses sessions ouvertes, sa mémoire en ce moment (octets).
    None : rien à régler. Ce compte n'a pas de serveur ici, ou cette page est à l'essai : le serveur est celui de l'installation en service."""
    voulu = systeme.serveur_voulu(compte)
    if voulu is None or reglages.ESSAI or not reglages.INSTALLE:
        return None
    prise = sum(int(x) for f in ("memory.current", "memory.swap.current") if (x := _groupe(compte, f).strip()).isdigit())
    return {"voulu": voulu, "tourne": systeme.peuple(reglages.RC_UNITE.format(compte)), "sessions": sessions(compte), "memoire": prise}


def regler(compte, voulu, vues=0):
    """Allume ou éteint ce serveur, pour de bon et pour cette installation seulement ; les tâches de l'outil n'en dépendent pas. `vues` :
    combien de sessions le propriétaire sait qu'il ferme ; s'il y en a plus, rien ne change (`Ouvertes`). Le choix se note d'abord : même
    si systemd tarde, rien ne rallume un serveur éteint. RuntimeError : ce que systemd en dit."""
    if etat(compte) is None:  # le nom vient de la liste des comptes, jamais de ce qu'on a reçu
        raise ValueError("ce compte n'a pas de serveur à régler ici")
    marque, unite = f"{reglages.RC_ETEINTS}/{compte}", reglages.RC_UNITE.format(compte)
    os.makedirs(reglages.RC_ETEINTS, mode=0o755, exist_ok=True)
    with commun.verrou(reglages.RC_ETEINTS):
        if voulu:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(marque)
        else:
            if (n := sessions(compte)) > vues:
                raise Ouvertes(n)
            commun.ecrire(marque, "")
        rate = "le serveur ne démarre pas" if voulu else "le serveur ne s'arrête pas"
        try:
            fait = subprocess.run(["systemctl", "enable" if voulu else "disable", "--now", unite], capture_output=True, text=True, timeout=DELAI)
        except subprocess.TimeoutExpired:
            raise RuntimeError(f"{rate} encore, systemd tarde à répondre : `systemctl status {unite}`") from None
        if fait.returncode != 0:
            raise RuntimeError(f"{rate} : {fait.stderr.strip()[-200:] or f'`journalctl -u {unite}`'}")


def main(argv):
    """`atboard-rc <compte> [start|stop]` : le code de sortie. Sans action : start, comme l'unité le demande."""
    if not argv or argv[0].startswith("-") or argv[1:] not in ([], ["start"], ["stop"]):
        commun.die("usage : atboard-rc <compte> start|stop", qui=QUI)
    if argv[1:] == ["stop"] and connecteurs.NOM_RE.fullmatch(argv[0]):  # le serveur d'un compte que les réglages n'ont plus se ferme aussi
        return arreter(argv[0])
    compte = systeme.exiger_compte(argv[0], qui=QUI, parmi=[*reglages.PROFILS])  # seul Claude Code a de tels serveurs
    if not reglages.RC_CAPACITY[compte]:
        commun.die(f"« {compte} » n'a pas de serveur ici (`[comptes.{compte}] capacite = 0`)", qui=QUI)
    if not systeme.serveur_voulu(compte):
        commun.die(f"le serveur de « {compte} » est éteint dans « Réglages » : c'est là qu'il se rallume", qui=QUI)
    os.makedirs(reglages.RC_DIR, mode=0o700, exist_ok=True)
    try:
        return demarrer(compte)
    except (OSError, subprocess.SubprocessError) as exc:  # tmux absent, ou muet
        commun.die(f"le serveur de « {compte} » n'a pas démarré : {type(exc).__name__} : {exc}", 1, QUI)
