"""Les épreuves : ce que l'outil demandera à cette machine, essayé une fois pour de vrai, avant de rien installer.

prerequis.py regarde ce qui est là. Ici, chaque mécanisme dont l'outil vit tourne une fois, dans les conditions où il tournera : avec
l'environnement d'une unité (`environnement`), pas celui du terminal d'où l'on installe. Un programme présent, à la bonne version, peut ne
pas démarrer d'un service ; une clé SSH que tient le terminal ne sera pas là quand un minuteur appellera git.

Rien n'en reste et rien n'y est dépensé : des dossiers provisoires, un tmux à elles, une unité qui part avec lui ; aucun message à un
agent, aucun identifiant lu, rien d'envoyé à GitHub (`push --dry-run`).

    OK          l'épreuve est passée
    ATTENTION   un défaut qui se règle sans réinstaller (un accès à GitHub, un programme à déplacer), ou une épreuve qui n'a pas pu finir
    BLOQUE      sans cela, l'outil ne marcherait pas ici
"""

import contextlib
import fcntl
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time

from atboard.socle import commun, comptes, connecteurs, depot, reglages, serveur, systeme
from installation import prerequis, rendre
from installation.prerequis import ATTENTION, BLOQUE, OK

MO = 1 << 20
PLAFOND = 64 * MO  # celui de l'unité d'essai : un tmux et `cat` tiennent dans dix fois moins
MEMOIRE = 1800  # Mo ; en dessous, une session d'agent (150 à 500 Mo) et un build ne tiennent pas ensemble
PLACE = 2000  # Mo libres là où vont les worktrees
PERSONNE = 65534  # « nobody » : un compte qui n'a aucun droit
DELAI = 5  # s laissées à une session pour rendre ce qu'on y tape
ECRIT = "Épreuve : « ça passe » ❯ ─"  # ce qui se tape dans la session d'essai : des accents, et les signes que l'outil lit à l'écran
# Tout le code de l'outil, chargé : une distribution découpe parfois la bibliothèque standard en paquets.
TOUT = "import importlib, pkgutil, atboard\nfor x in pkgutil.walk_packages(atboard.__path__, 'atboard.'):\n    importlib.import_module(x.name)"
# Le relevé de la machine, fait par le code qui le fera : le verrou que tient l'épreuve, les mesures, la fin d'un processus.
RELEVE = """import json, os
from atboard.machine import lourdes, mesure
try:
    suivi = os.close(os.pidfd_open(os.getpid())) is None
except (AttributeError, OSError):
    suivi = False
print(json.dumps([lourdes.verrou_pris(), suivi, mesure.machine()]))"""
CLIENT = "import socket, sys\nsocket.socket(socket.AF_UNIX).connect(sys.argv[1])"
# Ce qui, dans ce que dit un programme, dit pourquoi il refuse : git, ssh et `env` finissent par un conseil, pas par la raison. À défaut du
# premier motif, le second.
REFUS = (re.compile(r"denied|not found|refused|timed out|read.only|resolve|failed|unable|^(?:error|fatal)\b", re.I), re.compile(r"no such file", re.I))
# Un programme qui a démarré, et ne connaît pas l'option qu'on lui donne : ses mots, selon ce qui lit ses arguments. « usage » en tête de ligne :
# ailleurs, c'est aussi un nom de fichier dans la trace d'une panne.
MAUVAIS_USAGE = re.compile(r"^(\S+ ?: )?usage\b|(unknown|unrecogni[sz]ed|invalid|illegal|unexpected|no such) (option|argument|flag|command)|(option|argument|flag)\b.*(not defined|inconnue?|invalide)", re.I | re.M)


def environnement():
    """Celui d'une unité de l'installation, et rien du terminal d'où l'on installe."""
    return {"HOME": reglages.DOMICILE, "PATH": rendre.chemin_des_unites(), **({"ATBOARD_CONFIG": os.path.abspath(reglages.CONFIG)} if reglages.CONFIG else {})}


def raison(*textes):
    """Ce qu'un programme dit de son refus, en une ligne ; sans ce que peut porter une adresse (`https://jeton@…`)."""
    lignes = [x.strip() for texte in textes for x in (texte or "").splitlines() if x.strip()]
    dite = next((x for motif in REFUS for x in lignes if motif.search(x)), lignes[-1] if lignes else "il ne dit pas pourquoi")
    return re.sub(r"(\w+://)[^/@\s]+@", r"\1", dite)[:240]


def repond(chemin, adresse, delai=10):
    """Le service derrière cette socket répond-il ? « Démarré » ne suffit pas : il peut mourir aussitôt."""
    fin = time.monotonic() + delai
    while True:
        try:
            with contextlib.closing(socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)) as s:
                s.settimeout(2)
                s.connect(chemin)
                s.sendall(f"GET {adresse} HTTP/1.0\r\nHost: localhost\r\n\r\n".encode())
                if s.recv(64).split(b" ")[1:2] == [b"200"]:
                    return True
        except OSError:
            pass
        if time.monotonic() >= fin:
            return False
        time.sleep(0.5)


def existant(m, chemin):
    """Le dossier où ce chemin se fera : lui, ou le premier de ses parents qui existe. ValueError pour un chemin relatif : il ne part d'aucun
    dossier qu'un service connaisse (prerequis.py le refuse), et on le remonterait sans jamais arriver à la racine."""
    if not os.path.isabs(chemin):
        raise ValueError(f"« {chemin} » n'est pas un chemin absolu")
    while not os.path.isdir(m.ici(chemin)) and os.path.dirname(chemin) != chemin:
        chemin = os.path.dirname(chemin)
    return chemin


def _provisoire(m, ou):
    """Un dossier de passage là où l'outil écrira ; ailleurs si ce compte n'y écrit pas (sans root)."""
    la = m.ici(existant(m, ou))
    return tempfile.TemporaryDirectory(prefix="atboard-epreuve-", dir=la if os.access(la, os.W_OK) else None)


# ── L'outil et le noyau ────────────────────────────────────────────────────────────────────────


def _code(m):
    code, _, erreur = m.sonder([rendre.PYTHON, "-B", "-c", TOUT], env=environnement(), cwd=reglages.OUTIL, delai=60)
    if code:
        yield BLOQUE, f"le code de l'outil ne se charge pas avec {rendre.PYTHON} : {raison(erreur)}"
        return
    code, _, erreur = m.sonder([rendre.PYTHON, "-B", f"{reglages.OUTIL}/bin/atboard", "--help"], env=environnement(), cwd="/", delai=60)
    if code:
        yield BLOQUE, f"la commande `atboard` ne se lance pas avec ces réglages : {raison(erreur)}"
        return
    # Un module du projet qui casse n'arrête pas l'outil : il le dit, et continue sans lui (socle/modules.py).
    if rates := [x.strip() for x in erreur.splitlines() if "pas chargé" in x]:
        yield ATTENTION, f"l'outil se lancerait sans ce que ton projet lui ajoute (`[modules]`) : {' ; '.join(rates)[:300]}"
    else:
        yield OK, "le code de l'outil se charge en entier, et sa commande se lance avec ces réglages"


def _noyau(m):
    """Ce que le noyau dit de la machine : les unités et leur mémoire (cgroups v2), ce qui attend (PSI), qui tient un verrou."""
    controleurs, manque = commun.lire(f"{reglages.CGROUPS}/cgroup.controllers").split(), False
    if not controleurs:
        yield BLOQUE, f"les cgroups v2 manquent ({reglages.CGROUPS}) : l'outil ne verrait ni ses unités ni la mémoire des agents — `systemd.unified_cgroup_hierarchy=1` au démarrage du noyau les donne"
        return
    if "some" not in commun.lire("/proc/pressure/memory"):
        manque = True
        yield ATTENTION, "le noyau ne dit pas ce qui attend (`/proc/pressure`) : la page ne saura pas quand la machine sature — `psi=1` au démarrage du noyau l'active"
    with _provisoire(m, os.path.dirname(reglages.VERROU)) as d, open(f"{d}/epreuve.lock", "w", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        code, sortie, erreur = m.sonder([rendre.PYTHON, "-B", "-c", RELEVE], env={**environnement(), "HEAVY_LOCK": f.name}, cwd=reglages.OUTIL, delai=60)
    if code:
        yield BLOQUE, f"le relevé de la machine ne se fait pas : {raison(erreur)}"
        return
    verrou, suivi, vue = json.loads(sortie)
    if not verrou:
        yield ATTENTION, "le noyau ne montre pas qui tient un verrou (`/proc/locks`) : la page ne verra pas les traitements lourds"
    if not suivi:
        yield ATTENTION, "le noyau ne sait pas prévenir de la fin d'un processus (`pidfd_open`, Linux 5.3) : la page ne notera pas celle des traitements lourds"
    if vue["memoire_mo"] < MEMOIRE:
        yield ATTENTION, f"{vue['memoire_mo']} Mo de mémoire : une session d'agent en prend de 150 à 500, un build bien plus — un agent à la fois, et des traitements lourds ailleurs"
    if verrou and suivi and not manque:
        yield OK, f"la machine se mesure : {vue['memoire_mo']} Mo de mémoire, {vue['coeurs']} cœurs ; ses traitements lourds se voient"


# ── La page et les sessions ────────────────────────────────────────────────────────────────────


class _Essai(serveur.Reponses):
    def do_GET(self):
        self.emettre(200, {"Content-Length": "2"}, b"ok")


def _entre(chemin, groupe):
    """Un processus sans aucun droit, dans ce groupe, ouvre-t-il cette socket ?"""
    return subprocess.run([rendre.PYTHON, "-I", "-c", CLIENT, chemin], cwd="/", user=PERSONNE, group=groupe, extra_groups=[], capture_output=True, timeout=20).returncode == 0


def _sockets(m):
    """Le serveur de la page, sur une socket de passage : il répond, au groupe de nginx et à lui seul."""
    if not prerequis.groupe_existe(reglages.SOCKET_GROUP):
        return  # prerequis.py l'a dit
    with _provisoire(m, "/run") as d:
        os.chmod(d, 0o711)  # comme le dossier que systemd donne aux deux services
        chemin = f"{d}/page.sock"
        try:
            service = serveur.ServeurUnix(chemin, _Essai)
        except PermissionError:
            yield ATTENTION, f"la socket de la page ne s'essaie qu'en root (elle est donnée au groupe « {reglages.SOCKET_GROUP} »)"
            return
        threading.Thread(target=service.serve_forever, daemon=True).start()
        try:
            if not repond(chemin, "/", 5):
                yield BLOQUE, "un serveur sur une socket Unix ne répond pas : la page ne se servirait pas"
            elif os.geteuid() != 0:
                yield OK, "la page se sert sur une socket Unix ; à qui elle s'ouvre ne s'essaie qu'en root"
            elif not _entre(chemin, reglages.SOCKET_GROUP):
                yield BLOQUE, f"le groupe « {reglages.SOCKET_GROUP} » n'ouvre pas la socket de la page : nginx ne la joindrait pas"
            elif _entre(chemin, PERSONNE):
                yield BLOQUE, "la socket de la page s'ouvre à n'importe quel compte de la machine : ses droits n'y tiennent pas"
            else:
                yield OK, f"la page se sert sur une socket Unix, ouverte au groupe « {reglages.SOCKET_GROUP} » et à lui seul"
        finally:
            service.shutdown()
            service.server_close()


def _tmux(sock, *args, entree=None):
    return subprocess.run(["tmux", "-u", "-S", sock, *args], input=entree, env=environnement(), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)


def _attendre(essai):
    fin = time.monotonic() + DELAI
    while not (vu := essai()) and time.monotonic() < fin:
        time.sleep(0.1)
    return vu


def _session(m):
    """La session cachée d'une tâche, telle que l'outil la lance (taches/lancement.py) : un tmux dans la tranche des agents, avec un plafond
    de mémoire ; on y colle un texte, on le valide, on relit l'écran. `cat` y tient la place de l'agent."""
    if not shutil.which("tmux"):
        return
    en_tranche = os.geteuid() == 0
    with _provisoire(m, "/run") as d:
        sock, unite = f"{d}/essai.sock", f"{reglages.PREFIXE}-epreuve-{os.getpid()}.scope"
        depart = ["tmux", "-S", sock, "new-session", "-d", "-s", "essai", "-x", "200", "-y", "50", "-c", d, "cat"]
        if en_tranche:
            depart = ["systemd-run", "--scope", "--quiet", "--collect", f"--unit={unite}", f"--slice={reglages.SLICE}", "-p", f"MemoryMax={PLAFOND}", "-p", "MemorySwapMax=0", *depart]
        code, _, erreur = m.sonder(depart, env=environnement(), delai=40)
        if code:
            yield BLOQUE, f"une session cachée ne s'ouvre pas (`{' '.join(depart[:2])}…`) : {raison(erreur)}"
            return
        try:
            if en_tranche:
                yield from _tranche(unite)
            for args, entree in ((("load-buffer", "-b", "essai", "-"), ECRIT), (("paste-buffer", "-p", "-d", "-b", "essai", "-t", "=essai:"), None), (("send-keys", "-t", "=essai:", "Enter"), None)):
                _tmux(sock, *args, entree=entree)
            # Deux fois : ce qui se tape, puis ce que rend le programme qui l'a reçu.
            if _attendre(lambda: _tmux(sock, "capture-pane", "-p", "-t", "=essai:").stdout.count(ECRIT) >= 2):
                yield OK, "une session cachée s'ouvre, reçoit un message et se relit" + ("" if en_tranche else " ; dans la tranche des agents, elle ne s'essaie qu'en root")
            else:
                vu = " ".join(_tmux(sock, "capture-pane", "-p", "-t", "=essai:").stdout.split())[:120]
                yield BLOQUE, f"ce qui se tape dans une session cachée n'en revient pas tel quel (l'écran dit : « {vu} ») : l'outil n'y lirait pas l'agent — une configuration de tmux ({reglages.DOMICILE}/.tmux.conf) peut en être la cause"
        finally:
            _tmux(sock, "kill-server")


def _tranche(unite):
    """L'unité d'essai est là où l'outil cherchera les siennes, et son plafond de mémoire tient."""
    if not _attendre(lambda: systeme.peuple(unite)):
        yield BLOQUE, f"une unité lancée dans {reglages.SLICE} ne se voit pas dans {reglages.CGROUPS}/{reglages.SLICE}" + (" : systemd range une tranche dont le nom a un tiret dans une autre — donne-lui un nom sans tiret (`[machine] tranche`)" if "-" in reglages.SLICE else "")
    elif commun.lire(f"{reglages.CGROUPS}/{reglages.SLICE}/{unite}/memory.max").strip() != str(PLAFOND):
        yield ATTENTION, "un plafond de mémoire posé à une unité n'y tient pas (contrôleur « memory » du noyau) : un agent qui s'emballe pourrait étouffer la machine — `cgroup_enable=memory` au démarrage du noyau, sur certaines cartes"
    else:
        yield OK, f"une unité s'ouvre dans {reglages.SLICE}, et son plafond de mémoire tient"


# ── Git et GitHub ──────────────────────────────────────────────────────────────────────────────


def _worktree(m):
    """Le trajet d'une tâche dans un dépôt de passage, là où iront les worktrees : sa branche, son dossier, un commit, puis rien."""
    ou, env = existant(m, reglages.WT_ROOT), {**environnement(), "LC_ALL": "C"}
    try:
        passage = tempfile.TemporaryDirectory(prefix=".atboard-epreuve-", dir=m.ici(ou))
    except OSError as exc:
        yield BLOQUE, f"rien ne s'écrit dans {ou}, où iront les worktrees ({exc.strerror}) : `[projet] worktrees` en nomme un autre"
        return
    with passage as d:
        moi = ["-c", "user.name=Atboard", "-c", "user.email=atboard@example.invalid"]
        git = lambda *args: m.sonder(["git", *args], env=env, cwd=d, delai=60, seul=True)  # noqa: E731
        for args in (("init", "-q", "-b", reglages.BRANCHE, "depot"), ("-C", "depot", *moi, "-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", "base"),
                     ("-C", "depot", "worktree", "add", "-q", "--no-track", "-b", "tache/essai", f"{d}/essai", reglages.BRANCHE)):  # fmt: skip
            code, _, erreur = git(*args)
            if code:
                yield BLOQUE, f"git ne fait pas de worktree dans {ou} : {raison(erreur)}"
                return
        code, _, erreur = git("-C", "essai", *moi, "commit", "-q", "--allow-empty", "-m", "un commit d'agent")
        if code:
            yield ATTENTION, f"un commit ne se fait pas hors d'un terminal (une signature qui demande sa clé ?) : {raison(erreur)}"
        code, _, erreur = git("-C", "depot", "worktree", "remove", "--force", f"{d}/essai")
        if code:
            yield ATTENTION, f"un worktree ne se retire pas de {ou} : {raison(erreur)}"
        else:
            yield OK, f"un worktree se crée dans {ou}, avec sa branche, et s'en retire"
    if not m.sonder(["git", "-C", m.ici(reglages.MAIN), "config", "user.email"], env=env, delai=20)[1].strip():
        yield ATTENTION, "git n'a pas d'identité pour ce projet : les commits des agents seraient refusés, ou sans auteur — `git config --global user.name` et `user.email`"


def _preparation(m):
    """La commande qui prépare un worktree : son programme se trouve-t-il d'un service ?"""
    if not reglages.WT_PREPARER:
        return
    nom, chemin = reglages.WT_PREPARER[0], ":".join(x for x in (reglages.WT_PREPARER_PATH, rendre.chemin_des_unites()) if x)
    if os.access(m.ici(os.path.join(reglages.MAIN, nom)), os.X_OK) if os.sep in nom else shutil.which(nom, path=chemin):
        yield OK, f"la préparation d'un worktree trouve « {nom} »"
    else:
        yield ATTENTION, f"`[worktree] preparer` : « {nom} » ne se trouve pas d'un service ({chemin}) — nomme son dossier dans `[worktree] path`"


def _origin(m):
    """Le dépôt de GitHub, joint comme le fera un minuteur : personne à qui demander un mot de passe, aucune clé tenue par un terminal."""
    env, ici = {**environnement(), "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"}, m.ici(reglages.MAIN)
    code, _, erreur = m.sonder(["git", "-C", ici, "ls-remote", "--exit-code", "origin", f"refs/heads/{reglages.BRANCHE}"], env=env, delai=45, seul=True)
    if code == 2:  # joint, et elle n'y est pas : aucune tâche ne partirait
        yield BLOQUE, f"`origin` n'a pas de branche « {reglages.BRANCHE} », d'où partent les tâches : pousse-la (`git push -u origin {reglages.BRANCHE}`), ou nomme la bonne (`[projet] branche`)"
        return
    if code:
        yield ATTENTION, f"un service ne lit pas `origin`, même si ce terminal y arrive : {raison(erreur)}"
        return
    code, _, erreur = m.sonder(["git", "-C", ici, "push", "--dry-run", "--no-verify", "origin", f"HEAD:refs/heads/{reglages.PREFIXE}-epreuve"], env=env, delai=45, seul=True)
    if code:
        yield ATTENTION, f"un service lit `origin`, mais n'y pousserait pas la branche d'une tâche : {raison(erreur)}"
    else:
        yield OK, f"`origin` se lit d'un service, et une branche s'y pousserait (essayé à blanc) ; « {reglages.BRANCHE} » y est"


def _github(m):
    # Ni lu ni gardé : c'est le terminal du propriétaire qui dira pourquoi.
    lu = m.sonder(["gh", "pr", "list", "--limit", "1", *depot.depot_gh()], env=environnement(), cwd=m.ici(reglages.MAIN), delai=45, muet=True, seul=True)[0] == 0
    yield (OK, "gh lit les PR du projet, d'un service") if lu else (ATTENTION, f"gh ne lit pas les PR du projet comme le fera un service : `cd {reglages.MAIN} && env -i HOME={reglages.DOMICILE} PATH=$PATH gh pr list` dit pourquoi")


# ── Les agents, les heures, la place ───────────────────────────────────────────────────────────


def _demarre(code, sortie, erreur):
    """Ce programme d'agent a-t-il démarré ? Il a répondu à `--version`, ou dit qu'il ne connaît pas cette option. Tout autre échec est une panne,
    une bibliothèque qui manque par exemple : il l'aurait à chaque tâche. À partir de 125, c'est `env` ou le shell qui le dit."""
    return code == 0 or 0 < code < 125 and bool(MAUVAIS_USAGE.search(f"{sortie}\n{erreur}"))


def _agents(m):
    """Chaque programme d'agent démarre-t-il d'un service ? Son interpréteur (un Node à soi, souvent) ou une bibliothèque n'y sont pas toujours.
    Aucun message ne lui est envoyé : seulement sa version."""
    vus = []
    for voulu in dict.fromkeys(comptes.connecteur(nom) for nom in comptes.tous()):
        if trouve := systeme.programme(voulu):
            env = environnement()
            vus.append((voulu, *m.sonder([trouve, "--version"], env={**env, "PATH": f"{os.path.dirname(trouve)}:{env['PATH']}"}, cwd="/", delai=40, seul=True)))
    partis = [_demarre(*dit) for _, *dit in vus]
    for (voulu, _, sortie, erreur), parti in zip(vus, partis, strict=True):
        agent = connecteurs.CONNECTEURS[voulu].agent
        if parti:
            yield OK, f"{agent} démarre d'un service{f' ({version})' if (version := prerequis.version_dans(sortie)) else ''}"
        else:
            attendu = " (à `--version`, un agent déclaré répond, ou dit qu'il ne connaît pas l'option)" if connecteurs.CONNECTEURS[voulu].lignes else ""
            yield ATTENTION if any(partis) else BLOQUE, f"{agent} ne démarre pas d'un service : {raison(erreur, sortie)}{attendu}"


def _minuteurs(m):
    heures = [heure for texte in rendre.unites().values() for heure in re.findall(r"(?m)^OnCalendar=(.+)$", texte)]
    if not shutil.which("systemd-analyze"):
        return
    code, _, erreur = m.sonder(["systemd-analyze", "calendar", *heures], env={**environnement(), "LC_ALL": "C"}, delai=20)
    yield (BLOQUE, f"systemd ne comprend pas l'heure d'un minuteur (`[machine] fuseau` ?) : {raison(erreur)}") if code else (OK, "systemd comprend l'heure de chaque minuteur")


def _taille(m):
    """Ce que pèse un worktree du projet, en Mo, sans ses dépendances ; 0 si git ne le dit pas."""
    code, sortie, _ = m.sonder(["git", "-C", m.ici(reglages.MAIN), "ls-tree", "-r", "-l", "HEAD"], env=environnement(), delai=60)
    return sum(int(champs[3]) for ligne in sortie.splitlines() if len(champs := ligne.split(None, 4)) == 5 and champs[3].isdigit()) // MO if code == 0 else 0


def _place(m):
    """La place là où l'outil écrit : les worktrees, ses versions, son état. Un disque n'est dit qu'une fois."""
    disques, poids = {}, _taille(m)
    for chemin in (reglages.WT_ROOT, reglages.INSTALLATION, reglages.STATE):
        disques.setdefault(os.stat(m.ici(existant(m, chemin))).st_dev, chemin)
    for chemin in disques.values():
        libre = shutil.disk_usage(m.ici(existant(m, chemin))).free // MO
        voulu = max(PLACE, 5 * poids) if chemin == reglages.WT_ROOT else PLACE // 10
        if libre < voulu:
            yield (BLOQUE if libre < PLACE // 10 else ATTENTION), f"{libre} Mo libres pour {chemin}" + (f" : chaque tâche y a sa copie du projet ({poids} Mo, plus ses dépendances)" if chemin == reglages.WT_ROOT else "")
        elif chemin == reglages.WT_ROOT:
            yield OK, f"{libre // 1000} Go libres pour les worktrees ; une copie du projet en prend {poids} Mo, plus ses dépendances"


EPREUVES = {
    "le code de l'outil": _code, "le noyau": _noyau, "la socket de la page": _sockets, "une session cachée": _session, "un worktree": _worktree, "sa préparation": _preparation,
    "`origin`": _origin, "GitHub": _github, "les agents": _agents, "les minuteurs": _minuteurs, "la place": _place,
}  # fmt: skip


def jouer(m):
    """[(niveau, texte)], au fil des épreuves. Une épreuve qui casse d'elle-même le dit, et n'empêche pas les suivantes."""
    for nom, epreuve in EPREUVES.items():
        try:
            yield from epreuve(m)
        except (OSError, ValueError, LookupError, TypeError, rendre.Erreur, subprocess.SubprocessError) as exc:
            yield ATTENTION, f"{nom} : l'épreuve n'a pas pu finir ({type(exc).__name__} : {str(exc)[:200]})"
