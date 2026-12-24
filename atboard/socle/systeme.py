"""Ce qui vit sur la machine : les sessions des agents et leur compte, la relecture Codex, les unités de systemd, les programmes.

Un compte est le dossier d'un programme (socle/connecteurs.py) que son propriétaire a connecté lui-même. L'outil dit seulement à ce
programme QUEL dossier prendre (CLAUDE_CONFIG_DIR, CODEX_HOME…) : il n'en lit, n'en copie et n'y écrit jamais un identifiant."""

import glob
import os
import re
import shutil

from atboard.socle import commun, comptes, connecteurs, reglages

# La commande qui tient la session d'un agent autre que Claude (atboard/moteurs/tour.py) : `atboard session-agent <tâche> <compte>`.
SESSION_AGENT = "session-agent"


def is_codex_exec(argv):
    """`codex exec …`, lancé directement ou par node (paquet npm) ; ni `codex app-server`, ni un shell qui en parle."""
    for i, arg in enumerate(argv[:2]):
        if os.path.basename(arg) in ("codex", "codex.js"):
            return "exec" in argv[i + 1:]
    return False


def est_claude(programme):
    """Claude Code, lancé par son nom, par un chemin qui y mène, ou par celui que disent les réglages."""
    return programme == "claude" or programme.endswith("/claude") or programme == reglages.CLAUDE


def session_agent(argv):
    """(tâche, compte) si ce processus tient la session d'un agent autre que Claude, sinon None."""
    return (argv[3], argv[4]) if argv[2:3] == [SESSION_AGENT] and len(argv) > 4 else None


def processes():
    """([(dossier, compte, argv)] des sessions vivantes, une relecture Codex tourne-t-elle) : le Codex d'une tâche n'en est pas une."""
    out, codex = [], False
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                argv = [a.decode(errors="replace") for a in f.read().split(b"\0") if a]
            if is_codex_exec(argv):
                codex = codex or not os.readlink(f"/proc/{pid}/cwd").startswith(reglages.WT_PREFIXES)
            if tenue := session_agent(argv):
                out.append((os.readlink(f"/proc/{pid}/cwd"), tenue[1], argv))
            if not argv or not est_claude(argv[0]):
                continue
            with open(f"/proc/{pid}/environ", "rb") as f:
                account = compte_de_l_environnement(f.read())
            out.append((os.readlink(f"/proc/{pid}/cwd"), account, argv))
        except OSError:
            continue
    return out, codex


def session_alive(path, procs=None):
    """Une session travaille-t-elle dans ce worktree ? `procs` : le relevé de processes(), pour n'en faire qu'un."""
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


def descendance(pid):
    """[(pid, départ)] de tout ce que ce processus a lancé. Codex donne un groupe à lui à chaque commande : arrêté, il les laisse."""
    enfants, out, a_voir = {}, [], [pid]
    for p in os.listdir("/proc"):
        if p.isdigit() and len(champs := commun.lire(f"/proc/{p}/stat").rpartition(")")[2].split()) > 1:
            enfants.setdefault(int(champs[1]), []).append(int(p))
    while a_voir:
        siens = enfants.get(a_voir.pop(), [])
        out += [(p, depart(p)) for p in siens]
        a_voir += siens
    return out


def lignee(pid):
    """Ce processus et ceux dont il descend."""
    out = []
    while pid and pid not in out:
        out.append(pid)
        champs = commun.lire(f"/proc/{pid}/stat").rpartition(")")[2].split()
        pid = int(champs[1]) if len(champs) > 1 else 0
    return out


def unite(pid):
    """L'unité de systemd où vit ce processus (la page : `reglages.PAGE_UNITE`). Le noyau le dit, pas lui."""
    return commun.lire(f"/proc/{pid}/cgroup").strip().rpartition("/")[2]


def fiche_session(pid):
    """La fiche que Claude Code tient pour ce processus ; vide s'il est fini."""
    for profil in comptes.journaux().values():
        fiche = commun.lire_json(f"{profil}/sessions/{pid}.json")
        if fiche and str(fiche.get("procStart")) == depart(pid):
            return fiche
    return {}


def session_ouverte(path):
    """La fiche de la session ouverte dans ce worktree (la dernière qui a changé, s'il y en a plusieurs) ; vide sans session."""
    trouves = []
    for profil in comptes.journaux().values():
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


def _numeros(chemin):
    """Les nombres d'un chemin : « node/v22.4.0 » se range après « node/v9.11.2 », pas avant."""
    return [int(n) for n in re.findall(r"\d+", chemin)]


def _chercher(voulu, regle):
    """Le programme de ce connecteur, ou None s'il n'est pas sur cette machine : tout ce qui s'en sert doit savoir s'en passer.
    Celui des réglages s'il y en a un ; sinon celui du PATH ; sinon le plus récent des endroits où il se pose d'habitude."""
    if regle:
        return shutil.which(regle)  # un nom ou un chemin ; None s'il ne mène à aucun programme
    connu = connecteurs.CONNECTEURS[voulu]
    trouve = shutil.which(connu.programme)
    if trouve:
        return trouve
    for motif in connu.habituels:
        for chemin in sorted(glob.glob(f"{reglages.DOMICILE}/{motif}"), key=_numeros, reverse=True):
            if shutil.which(chemin):
                return chemin
    return None


def codex():
    """Le programme de Codex, ou None."""
    return _chercher(connecteurs.CHATGPT, reglages.CODEX)


def programme(voulu):
    """Le programme de ce connecteur, ou None s'il n'est pas sur cette machine."""
    if voulu == connecteurs.CLAUDE:
        return shutil.which(reglages.CLAUDE)
    return codex() if voulu == connecteurs.CHATGPT else _chercher(voulu, reglages.PROGRAMMES[voulu])


def pret(compte):
    """Ce compte peut-il travailler ici ? Claude Code est exigé par l'installation ; les autres programmes sont facultatifs."""
    return comptes.est_claude(compte) or bool(programme(comptes.connecteur(compte)))


# Une clé d'API de l'environnement passerait devant le compte connecté, et ferait payer un autre que lui.
CLES = ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "CODEX_API_KEY", "MISTRAL_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "ANTIGRAVITY_API_KEY")


def variables(compte):
    """Ce qui dit au programme de ce compte quel dossier prendre ; vide pour celui qu'il prend de lui-même."""
    if comptes.est_claude(compte):
        dossier = dossier_claude(compte)
        return {"CLAUDE_CONFIG_DIR": dossier} if dossier else {}
    connu, dossier = connecteurs.CONNECTEURS[comptes.connecteur(compte)], comptes.dossier(compte)
    if dossier == f"{reglages.DOMICILE}/{connu.natif}":
        return {}
    if connu.variable != "HOME":
        return {connu.variable: dossier}
    # Antigravity ne se déplace qu'avec son dossier personnel : git et gh gardent les réglages du vrai.
    return {"HOME": dossier, "GIT_CONFIG_GLOBAL": f"{reglages.DOMICILE}/.gitconfig", "GH_CONFIG_DIR": f"{reglages.DOMICILE}/.config/gh"}


def env_agent(compte):
    """L'environnement du programme de ce compte ; son interpréteur est souvent à côté de lui."""
    trouve, env = programme(comptes.connecteur(compte)), env_neutre()
    chemin = env.get("PATH") or os.defpath
    return {**env, "PATH": f"{os.path.dirname(trouve)}:{chemin}" if trouve else chemin, **variables(compte)}


def env_neutre():
    """L'environnement d'une session, sans rien de celle qui la lance : ni le dossier de son compte, ni une clé."""
    ailleurs = {c.variable for c in connecteurs.CONNECTEURS.values()}
    env = {k: v for k, v in os.environ.items() if k not in CLES and k not in ailleurs and k not in ("TMUX", "BASH_ENV", "ENV")}
    return {**env, "HOME": reglages.DOMICILE}


def claude_env(account):
    """L'environnement d'une session Claude de ce compte."""
    dossier = dossier_claude(account)
    return {**env_neutre(), **({"CLAUDE_CONFIG_DIR": dossier} if dossier else {})}


def dossier_claude(compte):
    """Le CLAUDE_CONFIG_DIR à donner à Claude Code pour ce compte ; None pour le dossier qu'il prend de lui-même."""
    dossier = reglages.PROFILS[compte]
    return None if dossier == reglages.CLAUDE_NATIF else dossier


def compte_du_dossier(dossier):
    """Le compte dont c'est le dossier de Claude Code (CLAUDE_CONFIG_DIR ; vide ou absent : le dossier natif).
    Un dossier qui n'est à aucun compte : le compte par défaut."""
    dossier = (dossier or reglages.CLAUDE_NATIF).rstrip("/")
    return next((nom for nom, sien in reglages.PROFILS.items() if sien == dossier), reglages.COMPTE_CLAUDE)


def compte_de_l_environnement(environ):
    """Le compte d'un processus, lu dans son environnement tel que le noyau le donne (les octets de /proc/<pid>/environ)."""
    for variable in environ.split(b"\0"):
        if variable.startswith(b"CLAUDE_CONFIG_DIR="):
            return compte_du_dossier(variable.partition(b"=")[2].decode(errors="replace"))
    return compte_du_dossier(None)


def compte_connu(compte):
    """Ce compte s'il est de l'installation, sinon celui par défaut : une fiche peut nommer un compte retiré des réglages depuis."""
    return compte if compte in comptes.tous() else reglages.COMPTE_DEFAUT


def exiger_compte(compte, qui=None, parmi=None):
    """Ce compte, s'il est de l'installation (ou `parmi` ceux-ci) ; sinon s'arrête en nommant ceux qu'elle a, et d'où elle les tient."""
    connus = comptes.tous() if parmi is None else parmi
    if compte not in connus:
        source = f"`[comptes.<nom>]` de {reglages.CONFIG}" if reglages.CONFIG else "aucun fichier de réglages"
        commun.die(f"compte « {compte} » inconnu : cette installation a {', '.join(connus)} ({source}).", qui=qui)
    return compte
