"""Les machines associées au projet, où ses tests peuvent passer : une autre machine, jointe par ssh.

Le propriétaire en ajoute une dans la page, par le nom que son ssh connaît déjà sur cette machine. L'outil appelle `ssh <nom>`, et rien d'autre : il
ne lit ni ne garde aucune clé, n'accepte aucune empreinte à sa place, et ne lui transmet pas son agent. Il vérifie ce qu'il y faut et dit ce qui
manque ; il n'installe rien. Un passage y laisse une unité de systemd le temps de tourner (ci/enveloppe.py), et plus rien ensuite.

Gardé dans `tests.json`, avec le choix du lieu (ci/lieux.py) : le nom, ce que la dernière vérification a vu, et si ses droits viennent de sudo."""

import contextlib
import os
import re
import shlex
import subprocess
import time

from atboard.ci import enveloppe, lieux, passages, passer
from atboard.socle import commun, reglages

NOM = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,60}")  # jamais un tiret en tête : ssh y lirait une option
PROGRAMME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._+-]{0,60}")
AU_PLUS = 10
SYSTEMD = 247  # la version qui connaît tout ce que demande l'enveloppe
PLACE = 1 << 30  # octets libres là où la copie se pose
VERIFIER = 40  # secondes
ARRET = 20
ECHELLE = {"K": 1 << 10, "M": 1 << 20, "G": 1 << 30, "T": 1 << 40}
# Sans question possible, sans rien transmettre de cette machine, et une connexion morte se voit en une minute.
OPTIONS = ("BatchMode=yes", "ConnectTimeout=10", "ServerAliveInterval=15", "ServerAliveCountMax=4", "ForwardAgent=no", "ForwardX11=no",
           "ClearAllForwardings=yes", "PermitLocalCommand=no", "ControlMaster=no", "ControlPath=none")  # fmt: skip

# Tourne sur la machine associée, reçu par son entrée ; ses arguments : le PATH de l'enveloppe, puis les programmes que le projet demande. Il
# lit et ne change rien ; son unité d'essai ne fait rien et s'efface.
SCRIPT = r"""
PATH="$1"; export PATH; shift
dire() { printf '%s=%s\n' "$1" "$2"; }
sudo=
if [ "$(id -u)" = 0 ]; then dire droit root
elif sudo -n true 2>/dev/null; then dire droit sudo; sudo="sudo -n"
else dire droit aucun; fi
for x in git python3 systemd-run "$@"; do command -v "$x" >/dev/null 2>&1 || dire absent "$x"; done
dire systemd "$(systemctl --version 2>/dev/null | sed -n '1s/^systemd \([0-9]*\).*/\1/p')"
dire place "$(df -Pk /var/tmp 2>/dev/null | awk 'NR==2{print $4}')"
dire memoire "$(awk '/^MemTotal:/{print $2}' /proc/meminfo 2>/dev/null)"
dire coeurs "$(getconf _NPROCESSORS_ONLN 2>/dev/null)"
if $sudo systemd-run --quiet --pipe --wait --collect --no-ask-password -p DynamicUser=yes -p PrivateTmp=yes -p ProtectSystem=strict -p MemoryMax=100M \
  python3 -I -c 'print("essai=ok")' </dev/null 2>/dev/null; then :; else dire essai non; fi
dire fin ok
"""

MUETTES = (("Host key verification failed", "cette machine ne la connaît pas encore : connecte-toi une fois à la main, « ssh {} », et vérifie son empreinte"),
           ("Permission denied", "elle refuse la connexion : il faut une clé sans mot de passe à taper, déjà acceptée chez elle"),
           ("Could not resolve", "ce nom n'est pas dans la configuration ssh de cette machine"),
           ("timed out", "elle ne répond pas"), ("Connection refused", "elle refuse la connexion"), ("No route", "elle ne répond pas"))  # fmt: skip


def _ssh(nom, *commande):
    """La ligne qui lance cette commande là-bas. Le nom est vérifié ici aussi : c'est le seul endroit où il devient un argument."""
    if not NOM.fullmatch(nom):
        raise ValueError("ce n'est pas un nom ssh")
    return ["ssh", "-T", *(x for option in OPTIONS for x in ("-o", option)), "--", nom, shlex.join(commande)]


def _env():
    """Ce qu'en voit ssh : de quoi trouver sa configuration, jamais les jetons de l'outil, qu'un `SendEnv` enverrait."""
    return {"HOME": reglages.DOMICILE, "PATH": os.environ.get("PATH", os.defpath), "LC_ALL": "C"}


def _octets(taille):
    """Une taille de systemd, en octets ; None : un pourcentage, ou pas de limite."""
    vu = re.fullmatch(r"(\d+)([KMGT]?)", taille.strip())
    return int(vu[1]) * ECHELLE.get(vu[2], 1) if vu else None


def _demandes():
    """Les programmes que nomment les réglages. Un chemin du dépôt (`./tests.sh`) n'est pas à chercher là-bas ; celui d'un module ne se sait qu'au moment de lancer."""
    return [c[0] for c in (reglages.WT_PREPARER, reglages.TESTS_COMMANDE) if c and PROGRAMME.fullmatch(c[0])]


def _lire(nom, fait):
    """Ce que dit le script, ou pourquoi il n'a rien dit (ValueError)."""
    dit = [ligne.partition("=")[::2] for ligne in fait.stdout.splitlines() if "=" in ligne]
    if ("fin", "ok") in dit:
        return dit
    erreur = fait.stderr.strip()
    raise ValueError(next((mot.format(nom) for signe, mot in MUETTES if signe in erreur), (erreur.splitlines() or ["elle n'a rien répondu"])[-1][-200:]))


def _go(octets):
    return f"{octets / (1 << 30):.1f} Go".replace(".", ",")


def _manque(vu, absents):
    """Ce qu'il faut encore, chacun en une phrase que le propriétaire peut suivre ; vide : elle est prête."""
    nombre = lambda cle: int(vu[cle]) if vu.get(cle, "").isdigit() else 0  # noqa: E731
    voulue, out = _octets(reglages.TESTS_MEMOIRE), [f"{x} n'y est pas installé" for x in dict.fromkeys(absents)]
    if vu.get("droit") not in ("root", "sudo"):
        out.append("ce compte n'a pas les droits de lancer une unité : il faut root, ou sudo sans mot de passe")
    if nombre("systemd") < SYSTEMD and "systemd-run" not in absents:
        out.append(f"systemd {SYSTEMD} au moins ({vu.get('systemd') or 'aucun'} chez elle)")
    if nombre("place") << 10 < PLACE:
        out.append(f"{_go(PLACE)} libres dans /var/tmp ({_go(nombre('place') << 10)} chez elle)")
    if voulue and nombre("memoire") << 10 < voulue:
        out.append(f"{reglages.TESTS_MEMOIRE} de mémoire, celle que permettent tes réglages ({_go(nombre('memoire') << 10)} chez elle)")
    return out or ([] if vu.get("essai") == "ok" else ["elle refuse l'enveloppe où tournent les tests : une unité d'essai de systemd y a échoué"])


def verifier(nom):
    """{verifiee, manque, sudo, memoire, place, coeurs} de cette machine, à l'instant. ValueError : elle ne se laisse pas joindre."""
    chemin = f"{reglages.WT_PREPARER_PATH}:{enveloppe.PATH}" if reglages.WT_PREPARER_PATH else enveloppe.PATH
    try:
        fait = subprocess.run(_ssh(nom, "sh", "-s", "--", chemin, *_demandes()), input=SCRIPT, capture_output=True, text=True, errors="replace", timeout=VERIFIER, env=_env(), cwd="/")
    except subprocess.TimeoutExpired:
        raise ValueError("elle ne répond pas") from None
    dit = _lire(nom, fait)
    vu = dict(dit)
    octets = lambda cle: int(vu[cle]) << 10 if vu.get(cle, "").isdigit() else None  # noqa: E731
    return {"verifiee": time.time(), "manque": _manque(vu, [x for cle, x in dit if cle == "absent"]), "sudo": vu.get("droit") == "sudo",
            "memoire": octets("memoire"), "place": octets("place"), "coeurs": int(vu["coeurs"]) if vu.get("coeurs", "").isdigit() else None}  # fmt: skip


def ajouter(nom):
    """Vérifie cette machine et la garde, prête ou non : ce qui lui manque se lit à côté. Déjà là, elle est vérifiée de nouveau."""
    if not isinstance(nom, str) or not NOM.fullmatch(nom):
        raise ValueError("un nom ssh : des lettres, des chiffres, point, tiret ou souligné")
    connue = nom in lieux.machines()
    if not connue and len(lieux.machines()) >= AU_PLUS:
        raise ValueError(f"{AU_PLUS} machines au plus")
    if reglages.ESSAI:
        raise ValueError("cette page est à l'essai : une machine s'ajoute depuis celle qui est installée")
    try:
        vue = verifier(nom)
    except (OSError, ValueError) as exc:
        if not connue:
            raise ValueError(str(exc)) from None
        vue = {**lieux.machines()[nom], "verifiee": time.time(), "manque": [str(exc)]}
    lieux.changer(lambda garde: garde.update(machines={**(garde.get("machines") or {}), nom: vue}))


def retirer(nom):
    """L'oublie, et tout choix qui la nommait. Rien n'y est à défaire."""
    lieu = lieux.de_machine(nom)
    if any(vu.get("lieu") == lieu for vu in passages.en_route()):
        raise ValueError("des tests y tournent : arrête-les d'abord")

    def faire(garde):
        garde["machines"] = {n: x for n, x in (garde.get("machines") or {}).items() if n != nom}
        garde["prs"] = {n: x for n, x in (garde.get("prs") or {}).items() if x != lieu}
        if garde.get("lieu") == lieu:
            del garde["lieu"]

    lieux.changer(faire)


def _droits(nom):
    return ("sudo", "-n") if (lieux.machines().get(nom) or {}).get("sudo") else ()


def _arreter(nom, sha):
    """Couper ssh n'arrête pas ce qu'il a lancé. Muette, elle s'arrêtera seule : l'enveloppe a sa durée au plus."""
    with contextlib.suppress(OSError, ValueError, subprocess.SubprocessError):
        subprocess.run(_ssh(nom, *_droits(nom), "systemctl", "stop", f"{passer.unite_enveloppe(sha)}.service"), stdin=subprocess.DEVNULL, capture_output=True, timeout=ARRET, env=_env(), cwd="/")


def passer_sur(nom, sha, voulue):
    """Le passage de ce commit sur cette machine, un à la fois : elle a sa mémoire, et ce verrou lui tient lieu de file."""
    if nom not in lieux.machines():
        raise ValueError(f"{nom} n'est plus une machine du projet")
    ligne = _ssh(nom, *_droits(nom), *enveloppe.argv(passer.unite_enveloppe(sha)))
    with commun.verrou(passages.dossier(), f".machine-{nom}"):
        fini = False
        try:
            rendu = passer.passer(sha, voulue, ligne, _env())
            fini = rendu["etat"] != passages.IMPOSSIBLE  # impossible : ssh a pu se couper pendant qu'elle travaille encore
            return rendu
        finally:
            if not fini:
                _arreter(nom, sha)
