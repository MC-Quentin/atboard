#!/usr/bin/python3
"""La page de CE dossier, à l'essai À CÔTÉ de celle qui est en service, qui ne bouge pas : ce que lance `essai.sh`.

    ATBOARD_CONFIG=/etc/atboard/<nom>.toml python3 installation/essai.py [--port 9443] [--lab] [--a-blanc] [stop]

    la page → https://dev.<domaine>:<port>        l'app du projet (`[apercu] main`) → le port suivant

Les réglages sont ceux de l'installation ; le code, celui de ce dossier. Trois unités passagères (la page, son nginx, le
relevé de la machine), leurs sockets et leurs fichiers sous /run/<préfixe>-essai : rien n'est posé ailleurs, rien ne
survit à un redémarrage de la machine, et tout s'arrête seul au bout de 12 h. La page en service garde ses unités, ses
sockets et son nginx.

Une page à l'essai n'écrit rien de durable qui soit à elle (ATBOARD_PAGE_ORIGINE), mais elle montre les VRAIES données et
fait de VRAIES actions : « Fusionner » fusionne. Elle s'ouvre des mêmes réseaux que la page (`[page] reseaux`), avec la
même session.
"""

import argparse
import os
import re
import shutil
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
sys.path.insert(0, RACINE)

from atboard.socle import reglages  # noqa: E402
from installation import machine, rendre  # noqa: E402

PORT = 9443  # celui d'un essai quand on n'en dit pas d'autre ; l'app du projet prend le suivant
DUREE = "12h"
NGINX = "/etc/nginx"


class Essai:
    """Ce qu'un essai a à lui, d'après son port : ses noms, son dossier, ses adresses et ce que lisent ses services."""

    def __init__(self, port):
        self.port = port
        self.nom = f"{reglages.PREFIXE}-essai" if port == PORT else f"{reglages.PREFIXE}-essai-{port}"
        self.run = f"/run/{self.nom}"
        self.page, self.nginx, self.releve = (f"{self.nom}-{role}" for role in ("page", "nginx", "traitements"))
        self.origine, self.app = f"https://{reglages.HOTE}:{port}", f"https://{reglages.HOTE}:{port + 1}"

    def unites(self):
        return [self.page, self.nginx, self.releve]

    def environnement(self):
        """Ce qui fait d'un service celui de l'essai : ses adresses, ses sockets, la commande de ce dossier."""
        return {
            "ATBOARD_CONFIG": os.path.abspath(reglages.CONFIG),
            "ATBOARD_PAGE_ORIGINE": self.origine,
            "ATBOARD_APP_ORIGINE": self.app,
            "ATBOARD_VERSIONS_SOCKET": f"{self.run}/page.sock",
            "ATBOARD_TRAITEMENTS_SOCKET": f"{self.run}/traitements.sock",
            "ATBOARD_COMMANDE": f"{RACINE}/bin/atboard",
        }


def utilisateur_de_nginx(m):
    """Le compte sous lequel tourne le nginx de la machine : celui de l'essai prend le même. Sinon, le nom du groupe des sockets."""
    trouve = re.search(r"(?m)^\s*user\s+([A-Za-z0-9_.-]+)", m.lire(f"{NGINX}/nginx.conf") or "")
    return trouve[1] if trouve else reglages.SOCKET_GROUP


def configuration(e, utilisateur):
    """Un nginx entier, à part : le sien n'inclut rien de celui de la machine, sinon la liste des types de fichiers.
    `user`, et des dossiers tampons à lui : sans eux, il prendrait ceux du nginx en service."""
    site = rendre.nginx(pages=f"{e.run}/www", journaux=f"{e.run}/", cache=f"{e.run}/session")
    return "\n".join([
        f"user {utilisateur} {reglages.SOCKET_GROUP};",
        "worker_processes 1;",
        f"pid {e.run}/nginx.pid;",
        f"error_log {e.run}/erreurs.log warn;",
        "events { worker_connections 768; }",
        "http {",
        f"  include {NGINX}/mime.types;",
        "  default_type application/octet-stream;",
        "  server_tokens off;",
        "  gzip on;",
        *(f"  {nom}_temp_path {e.run}/tmp-{nom};" for nom in ("client_body", "proxy", "fastcgi", "uwsgi", "scgi")),
        *(f"  {ligne}" if ligne else "" for ligne in site.split("\n")),
        "}",
        "",
    ])  # fmt: skip


def _ailleurs(m, e):
    """Le dossier d'un AUTRE dépôt dont l'essai tourne sur ce port : son propriétaire le regarde peut-être. None sinon."""
    _, sortie, _ = m.sonder(["systemctl", "show", e.page, "-p", "ExecStart", "--value"], delai=20)
    trouve = re.search(r" (/[^ ;]+)/bin/atboard-versions", sortie)
    if trouve and trouve[1] != RACINE and m.sonder(["systemctl", "is-active", "--quiet", e.page], delai=20)[0] == 0:
        return trouve[1]
    return None


def _eteindre(m, e):
    m.lancer(["systemctl", "stop", *e.unites()], "", tolere=True, muet=True)
    m.lancer(["systemctl", "reset-failed", *e.unites()], "", tolere=True, muet=True)


def arreter(m, e):
    _eteindre(m, e)
    if m.existe(e.run):
        m.retirer(e.run)
    m.sortie("À blanc : rien n'a été changé." if m.a_blanc else "Essai arrêté.")
    return 0


def lancer(m, e, lab=False):
    if not m.a_blanc and (autre := _ailleurs(m, e)):
        raise machine.Refus(f"le port {e.port} sert déjà l'essai de {autre} : prends-en un autre (--port {e.port + 10})")
    _eteindre(m, e)
    m.dossier(e.run)
    m.dossier(f"{e.run}/www")
    for nom, texte in rendre.pages().items():  # les pages de secours, avec les adresses de l'essai
        m.ecrire(f"{e.run}/www/{nom}", texte)
    m.ecrire(f"{e.run}/nginx.conf", configuration(e, utilisateur_de_nginx(m)))
    nginx = shutil.which("nginx") or "/usr/sbin/nginx"
    code, sortie, erreur = m.lancer([nginx, "-t", "-q", "-c", f"{e.run}/nginx.conf"], "", tolere=True)
    if code != 0:
        m.sortie((erreur or sortie).rstrip())
        raise machine.Refus("nginx refuse la configuration de l'essai")
    # Hors de la tranche des agents, comme en service : la page doit répondre quand les agents sont freinés.
    unite = ["systemd-run", "--quiet", "--collect", "--slice=system.slice", "-p", f"RuntimeMaxSec={DUREE}", "-p", "MemoryMax=300M"]
    env, commun = e.environnement(), [f"--setenv=HOME={reglages.DOMICILE}", "--setenv=PYTHONDONTWRITEBYTECODE=1"]

    def pour(*noms):
        return [f"--setenv={nom}={env[nom]}" for nom in ("ATBOARD_CONFIG", *noms)]

    option_lab = ["--setenv=ATBOARD_ESSAI_LAB=1"] if lab else []
    m.lancer([*unite, f"--unit={e.page}", "-p", f"EnvironmentFile=-{rendre.PAGE_ENV}", *commun, *option_lab,
              *pour("ATBOARD_VERSIONS_SOCKET", "ATBOARD_PAGE_ORIGINE", "ATBOARD_APP_ORIGINE", "ATBOARD_COMMANDE"),
              rendre.PYTHON, f"{RACINE}/bin/atboard-versions"], "la page à l'essai ne démarre pas")  # fmt: skip
    m.lancer([*unite, f"--unit={e.nginx}", nginx, "-c", f"{e.run}/nginx.conf", "-g", "daemon off;"], "le nginx de l'essai ne démarre pas")
    # Son journal des traitements finis est à lui : il n'écrit pas dans celui de l'installation en service.
    m.lancer([*unite, f"--unit={e.releve}", "-p", "MemorySwapMax=0", *commun, *pour("ATBOARD_TRAITEMENTS_SOCKET"),
              f"--setenv=ATBOARD_TRAITEMENTS_JOURNAL={e.run}/traitements.jsonl", rendre.PYTHON, f"{RACINE}/bin/atboard-traitements"],
             "le relevé de la machine à l'essai ne démarre pas")  # fmt: skip
    app = f", {e.app} (l'app du projet)" if reglages.APP_MAIN else ""
    m.sortie(("À blanc : rien n'a été changé. L'essai serait à " if m.a_blanc else "À l'essai : ") + f"{e.origine} (la page){app}, {e.origine}/traitements.json.")
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    p = argparse.ArgumentParser(prog="essai.sh", add_help=False)
    p.add_argument("--port", type=int, default=PORT)
    p.add_argument("--lab", action="store_true")
    p.add_argument("--a-blanc", action="store_true")
    p.add_argument("action", nargs="?", choices=["stop"])
    a = p.parse_args(argv)
    os.umask(0o022)
    if not reglages.CONFIG:
        print(f"✗ aucun fichier de réglages : dis de quelle installation c'est l'essai (`--config {reglages.DOSSIER_CONFIG}/<nom>.toml`).", file=sys.stderr)
        return 2
    if not 1024 <= a.port <= 65534:
        print(f"✗ le port {a.port} n'en est pas un pour un essai (de 1024 à 65534 : la page, puis l'app au suivant).", file=sys.stderr)
        return 2
    if not a.a_blanc and os.geteuid() != 0:
        print("✗ à lancer en root (`sudo`) : un essai lance des unités et écoute sur un port.", file=sys.stderr)
        return 1
    e = Essai(a.port)
    voulu = e.environnement()
    if any(os.environ.get(nom) != valeur for nom, valeur in voulu.items()):
        # Ce programme prend lui-même les réglages de l'essai, les mêmes que ses services : ce qu'il rend est ce qu'ils lisent.
        os.execve(sys.executable, [sys.executable, "-B", os.path.abspath(__file__), *argv], {**os.environ, **voulu})
    m = machine.Machine(a_blanc=a.a_blanc)
    try:
        return arreter(m, e) if a.action == "stop" else lancer(m, e, a.lab)
    except (machine.Refus, rendre.Erreur) as exc:
        if not a.a_blanc and a.action != "stop":
            _eteindre(m, e)  # ce qui était parti ne reste pas à moitié
        print(f"✗ {exc}.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
