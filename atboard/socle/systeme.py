"""Ce qui vit sur la machine : les sessions Claude et leur compte, la relecture Codex, les unités de systemd.

Un compte est un dossier de Claude Code (`reglages.PROFILS`) que son propriétaire a connecté lui-même. L'outil dit seulement à
Claude Code QUEL dossier prendre (CLAUDE_CONFIG_DIR) : il n'en lit, n'en copie et n'y écrit jamais un identifiant."""

import glob
import os
import re
import shutil

from atboard.socle import commun, reglages


def is_codex_exec(argv):
    """`codex exec …`, lancé directement ou par node (paquet npm) ; ni `codex app-server`, ni un shell qui en parle."""
    for i, arg in enumerate(argv[:2]):
        if os.path.basename(arg) in ("codex", "codex.js"):
            return "exec" in argv[i + 1:]
    return False


def est_claude(programme):
    """Claude Code, lancé par son nom, par un chemin qui y mène, ou par celui que disent les réglages."""
    return programme == "claude" or programme.endswith("/claude") or programme == reglages.CLAUDE


def processes():
    """([(dossier, compte, argv)] des processus Claude vivants, une relecture Codex tourne-t-elle)."""
    out, codex = [], False
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                argv = [a.decode(errors="replace") for a in f.read().split(b"\0") if a]
            codex = codex or is_codex_exec(argv)
            if not argv or not est_claude(argv[0]):
                continue
            with open(f"/proc/{pid}/environ", "rb") as f:
                account = compte_de_l_environnement(f.read())
            out.append((os.readlink(f"/proc/{pid}/cwd"), account, argv))
        except OSError:
            continue
    return out, codex


def session_alive(path, procs=None):
    """Une session Claude travaille-t-elle dans ce worktree ? `procs` : le relevé de processes(), pour n'en faire qu'un."""
    procs = processes()[0] if procs is None else procs
    return any(d == path or d.startswith(path + "/") for d, _, _ in procs)


STATUTS = {"busy": "travaille", "idle": "repos", "shell": "arriere_plan"}


def statut(fiche):
    """Ce que Claude Code dit d'une session dans la fiche qu'il tient pour elle : `travaille` ; `autorisation` ou `question` (il attend
    le propriétaire) ; `arriere_plan` (tour fini, une commande tourne encore et le réveillera) ; `repos` ; None s'il ne le dit pas.
    Relevé sur une vraie session de Claude Code 2.1.353."""
    if fiche.get("status") == "waiting":
        return "autorisation" if fiche.get("waitingFor") == "permission prompt" else "question"
    return STATUTS.get(fiche.get("status"))


def depart(pid):
    """L'heure de départ d'un processus, en tics ; None s'il est fini. Un numéro resservi n'a pas la même."""
    champs = commun.lire(f"/proc/{pid}/stat").rpartition(")")[2].split()
    return champs[19] if len(champs) > 19 else None


def unite(pid):
    """L'unité de systemd où vit ce processus (la page : `reglages.PAGE_UNITE`). Le noyau le dit, pas lui."""
    return commun.lire(f"/proc/{pid}/cgroup").strip().rpartition("/")[2]


def fiche_session(pid):
    """La fiche que Claude Code tient pour ce processus ; vide s'il est fini."""
    for profil in reglages.PROFILS.values():
        fiche = commun.lire_json(f"{profil}/sessions/{pid}.json")
        if fiche and str(fiche.get("procStart")) == depart(pid):
            return fiche
    return {}


def session_ouverte(path):
    """La fiche de la session ouverte dans ce worktree (la dernière qui a changé, s'il y en a plusieurs) ; vide sans session."""
    trouves = []
    for profil in reglages.PROFILS.values():
        for fichier in glob.glob(f"{profil}/sessions/*.json"):
            fiche = commun.lire_json(fichier)
            ici = str(fiche.get("cwd") or "")
            if (ici == path or ici.startswith(path + "/")) and fiche.get("kind") != "print" and str(fiche.get("procStart")) == depart(fiche.get("pid")):
                trouves.append(fiche)
    return max(trouves, key=lambda x: x.get("statusUpdatedAt") or 0, default={})


def statut_session(path):
    return statut(session_ouverte(path))


def peuple(unite):
    """Cette unité de la tranche des agents (`reglages.SLICE`) a-t-elle des processus ? Lu dans son cgroup : quand la machine
    sature, `systemctl` ne répond plus à temps et la page resterait sans données. Pas de cgroup : elle ne tourne pas."""
    return "populated 1" in commun.lire(f"{reglages.CGROUPS}/{reglages.SLICE}/{unite}/cgroup.events")


# Où Codex se pose d'habitude sous le dossier personnel : le PATH d'un service ne connaît ni le Node de nvm, ni ces dossiers.
CODEX_HABITUELS = (".nvm/versions/node/*/bin/codex", ".local/bin/codex", ".npm-global/bin/codex", ".volta/bin/codex", ".bun/bin/codex")


def _numeros(chemin):
    """Les nombres d'un chemin : « node/v22.4.0 » se range après « node/v9.11.2 », pas avant."""
    return [int(n) for n in re.findall(r"\d+", chemin)]


def codex():
    """Le programme de Codex, ou None s'il n'est pas sur cette machine : tout ce qui s'en sert doit savoir s'en passer.
    Celui des réglages (`reglages.CODEX`) s'il y en a un ; sinon celui du PATH ; sinon le plus récent des endroits habituels."""
    if reglages.CODEX:
        return shutil.which(reglages.CODEX)  # un nom ou un chemin ; None s'il ne mène à aucun programme
    trouve = shutil.which("codex")
    if trouve:
        return trouve
    for motif in CODEX_HABITUELS:
        for chemin in sorted(glob.glob(f"{reglages.DOMICILE}/{motif}"), key=_numeros, reverse=True):
            if shutil.which(chemin):
                return chemin
    return None


def claude_env(account):
    """L'environnement d'une session Claude de ce compte, sans rien de celle qui la lance."""
    env = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_CONFIG_DIR", "ANTHROPIC_API_KEY", "TMUX", "BASH_ENV", "ENV")}
    env["HOME"] = reglages.DOMICILE
    dossier = dossier_claude(account)
    if dossier:
        env["CLAUDE_CONFIG_DIR"] = dossier
    return env


def dossier_claude(compte):
    """Le CLAUDE_CONFIG_DIR à donner à Claude Code pour ce compte ; None pour le dossier qu'il prend de lui-même."""
    dossier = reglages.PROFILS[compte]
    return None if dossier == reglages.CLAUDE_NATIF else dossier


def compte_du_dossier(dossier):
    """Le compte dont c'est le dossier de Claude Code (CLAUDE_CONFIG_DIR ; vide ou absent : le dossier natif).
    Un dossier qui n'est à aucun compte : le compte par défaut."""
    dossier = (dossier or reglages.CLAUDE_NATIF).rstrip("/")
    return next((nom for nom, sien in reglages.PROFILS.items() if sien == dossier), reglages.COMPTE_DEFAUT)


def compte_de_l_environnement(environ):
    """Le compte d'un processus, lu dans son environnement tel que le noyau le donne (les octets de /proc/<pid>/environ)."""
    for variable in environ.split(b"\0"):
        if variable.startswith(b"CLAUDE_CONFIG_DIR="):
            return compte_du_dossier(variable.partition(b"=")[2].decode(errors="replace"))
    return compte_du_dossier(None)


def compte_connu(compte):
    """Ce compte s'il est de l'installation, sinon celui par défaut : une fiche peut nommer un compte retiré des réglages depuis."""
    return compte if compte in reglages.PROFILS else reglages.COMPTE_DEFAUT


def exiger_compte(compte, qui=None):
    """Ce compte, s'il est de l'installation ; sinon s'arrête en nommant ceux qu'elle a, et d'où elle les tient."""
    if compte not in reglages.PROFILS:
        source = f"`[comptes.<nom>]` de {reglages.CONFIG}" if reglages.CONFIG else "aucun fichier de réglages"
        commun.die(f"compte « {compte} » inconnu : cette installation a {', '.join(reglages.PROFILS)} ({source}).", qui=qui)
    return compte
