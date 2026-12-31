"""L'enveloppe où tourne le code d'une PR : une unité de systemd, le temps d'un passage.

Ce code n'est à personne de confiance, et la machine peut porter des secrets. Il tourne donc sous un compte inventé pour l'occasion, sans aucun
droit, sans l'environnement de l'outil ni ses jetons, sans voir les dossiers personnels, l'état de l'outil ni les dépôts du projet, avec une
mémoire et une durée au plus. Il ne reçoit que la copie du commit, par son entrée, et n'écrit que dans un /tmp à lui, effacé avec l'unité.

Ce qui n'est PAS isolé est dit dans docs/tests.md : le réseau (sauf `[tests] reseau = false`), les fichiers que tout compte de la machine peut
lire, le noyau et le disque.

La même enveloppe sert sur une machine associée, à travers ssh : rien de ce qui s'y écrit ne vient d'une PR, sauf son commit, en hexadécimal.
Ce que l'unité doit faire (la commande, son PATH) passe lui aussi par son entrée, en tête de la copie : aucune ligne de commande ne le porte."""

import json
import os

from atboard.socle import ajustes, reglages

PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
MAISONS = ("/root", "/home")
BASE = "/var/tmp"  # où il travaille : à lui seul (PrivateTmp), sur le disque et non en mémoire
# La première ligne de l'entrée dit quoi faire, programme compris ; la suite est la copie, en tar.
AMORCE = "import json,sys;d=json.loads(sys.stdin.buffer.readline());exec(d['programme'])"

# Tourne DANS l'enveloppe, avec le Python de la machine, sans rien de l'outil. `d` : jeton, commande, preparer, path. Un mot de l'outil est une ligne
# qui commence par le jeton : le code de la PR ne le connaît pas. Avant « depart », rien n'a tourné ; l'erreur va sur la sortie d'erreur d'origine,
# que ce code ne tient jamais.
PROGRAMME = r'''
import os, subprocess, tarfile, tempfile

def mot(dit):
    os.write(1, ("\n" + d["jeton"] + " " + dit + "\n").encode())

def lancer(commande):
    try:
        code = subprocess.call(commande, env=env)
    except OSError as exc:
        print(commande[0] + " : " + (exc.strerror or str(exc)), flush=True)
        return 127
    return code if code >= 0 else 128 - code

base = tempfile.mkdtemp(prefix="tests-", dir=d["base"])
projet, maison = base + "/projet", base + "/maison"
os.mkdir(projet)
os.mkdir(maison)
with tarfile.open(fileobj=sys.stdin.buffer, mode="r|") as copie:
    if hasattr(tarfile, "fully_trusted_filter"):
        copie.extraction_filter = tarfile.fully_trusted_filter
    copie.extractall(projet)
rien = os.open("/dev/null", os.O_RDONLY)
os.dup2(rien, 0)
os.dup2(1, 2)
os.chdir(projet)
env = {"PATH": d["path"], "HOME": maison, "LANG": "C.UTF-8", "CI": "true", "ATBOARD_RISQUE": base + "/risque"}
mot("depart")
if d["preparer"]:
    mot("preparation")
    code = lancer(d["preparer"])
    if code:
        mot("fin " + str(code))
        sys.exit(code)
mot("tests")
code = lancer(d["commande"])
try:
    with open(env["ATBOARD_RISQUE"], encoding="utf-8") as f:
        mot("risque " + f.read(20).strip())
except (OSError, UnicodeError):
    pass
mot("fin " + str(code))
sys.exit(code)
'''


def entree(jeton, commande, preparer=()):
    """La première ligne de son entrée."""
    chemin = f"{reglages.WT_PREPARER_PATH}:{PATH}" if reglages.WT_PREPARER_PATH else PATH
    return json.dumps({"programme": PROGRAMME, "jeton": jeton, "commande": list(commande), "preparer": list(preparer), "path": chemin, "base": BASE}).encode() + b"\n"


def _montres():
    """Les programmes que le projet range dans un dossier personnel (`[worktree] path`, souvent le Node d'un compte) : leur dossier et celui de
    leurs bibliothèques, en lecture, et rien d'autre de ce compte."""
    for d in filter(None, reglages.WT_PREPARER_PATH.split(":")):
        chemin = os.path.normpath(d)
        if chemin.startswith(tuple(f"{m}/" for m in MAISONS)) and os.path.basename(chemin) == "bin":
            yield from (chemin, f"{os.path.dirname(chemin)}/lib")


def _caches():
    """Ce qu'il ne doit pas pouvoir lire, même ouvert à tous les comptes : les dépôts et l'état du projet, les réglages, les sockets."""
    config = os.path.dirname(reglages.CONFIG) if reglages.CONFIG else ""
    voulus = (reglages.MAIN, *reglages.WT_RACINES, reglages.STATE, reglages.STATE_DISCORD, config, reglages.SOCK_DIR, reglages.RC_DIR, "/run/docker.sock", "/run/podman", "/run/containerd")
    return [c for c in dict.fromkeys(os.path.normpath(v) for v in voulus if v) if c.count("/") > 1]  # jamais /srv ou /etc entiers


def argv(unite, liee_a=None):
    """La ligne de commande de l'enveloppe. `liee_a` : l'unité dont l'arrêt l'arrête aussi (sur cette machine)."""
    memoire, delai = reglages.TESTS_MEMOIRE, ajustes.valeur("tests.delai") * 60
    voulu = {
        "Type": "exec", "DynamicUser": "yes", "NoNewPrivileges": "yes", "CapabilityBoundingSet": "", "PrivateTmp": "yes", "PrivateDevices": "yes",
        "ProtectSystem": "strict", "ProtectHome": "tmpfs", "ProtectProc": "invisible", "ProtectClock": "yes", "ProtectHostname": "yes",
        "ProtectKernelLogs": "yes", "ProtectKernelModules": "yes", "ProtectKernelTunables": "yes", "ProtectControlGroups": "yes", "RestrictSUIDSGID": "yes", "RestrictRealtime": "yes",
        "UMask": "0077", "LimitCORE": "0", "KeyringMode": "private", "Nice": "10", "IOSchedulingClass": "idle", "TasksMax": "2048",
        "MemoryMax": memoire, "MemorySwapMax": "256M", "OOMPolicy": "stop", "RuntimeMaxSec": str(delai), "TimeoutStopSec": "15",
        **({"PrivateNetwork": "yes"} if not reglages.TESTS_RESEAU else {}), **({"BindsTo": liee_a, "After": liee_a} if liee_a else {}),
    }  # fmt: skip
    listes = [("BindReadOnlyPaths", f"-{c}") for c in _montres()] + [("InaccessiblePaths", f"-{c}") for c in _caches()]
    return ["systemd-run", f"--unit={unite}", "--description=Tests d'une PR", f"--slice={reglages.SLICE}", "--pipe", "--wait", "--collect", "--no-ask-password",
            *(x for nom, valeur in [*voulu.items(), *listes] for x in ("-p", f"{nom}={valeur}")), "python3", "-I", "-c", AMORCE]  # fmt: skip
