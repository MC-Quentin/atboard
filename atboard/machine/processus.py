"""Les processus, et ce que chacun fait vraiment : un `node …/vitest.mjs` est « Tests »."""

import os
import re
import time

from atboard.machine import mesure
from atboard.socle import commun, connecteurs, reglages, systeme

HZ = os.sysconf("SC_CLK_TCK")
PAGE_OCTETS = os.sysconf("SC_PAGE_SIZE")

# Les genres d'un travail lourd, et le nom que la page leur donne.
GENRES = {"build": "Build", "tests": "Tests", "types": "Types", "lint": "Lint", "dependances": "Dépendances"}
# Les programmes lourds que l'outil reconnaît, quel que soit le langage du projet ; `[machine] programmes` y ajoute les siens.
UN_METIER = {nom: genre for genre, noms in {
    "types": "tsc svelte-check vue-tsc mypy pyright",
    "tests": "vitest jest mocha pytest unittest tox phpunit rspec ctest",
    "lint": "eslint stylelint ruff flake8 pylint golangci-lint rubocop phpstan",
    "build": "webpack rollup ninja",
}.items() for nom in noms.split()}  # fmt: skip
# Ceux qui en font plusieurs : leur premier mot dit lequel (`cargo test`, `go build`, `make lint`).
PLUSIEURS = "npm pnpm yarn cargo go dotnet gradle gradlew mvn mvnw make pip pip3 uv poetry composer bundle playwright vite next nuxt astro ng".split()
MOTS = {mot: genre for genre, mots in {
    "build": "build assemble package compile", "tests": "test nextest", "lint": "lint clippy vet", "dependances": "install ci i sync restore",
}.items() for mot in mots.split()}  # fmt: skip
SITES = ("vite", "next", "nuxt", "astro", "ng")  # ils servent un site tant qu'on ne leur demande pas autre chose
SERVIR = ("", "dev", "serve", "start", "preview")


class Processus:
    __slots__ = ("pid", "ppid", "nom", "debut", "cpu", "mo", "argv", "cgroup", "tics")

    def __init__(self, pid, ppid, nom, debut, cpu, mo, argv, cgroup, tics=0):
        self.pid, self.ppid, self.nom, self.debut, self.tics = pid, ppid, nom, debut, tics
        self.cpu, self.mo, self.argv, self.cgroup = cpu, mo, argv, cgroup


_argv = {}  # (pid, démarrage, nom) → argv : relire la ligne de commande d'un processus parti en swap peut attendre


def processus():
    """{pid: Processus}, sans les fils du noyau."""
    global _argv
    uptime = float((commun.lire("/proc/uptime").split() or ["0"])[0])
    boot, out, vus = time.time() - uptime, {}, {}
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        head, _, tail = commun.lire(f"/proc/{entry}/stat").rpartition(")")
        fields = tail.split()
        if len(fields) < 22 or fields[1] == "2" or entry == "2":
            continue
        pid, nom = int(entry), head.partition("(")[2]
        key = (pid, fields[19], nom)
        argv = _argv.get(key)
        if argv is None:
            argv = [a for a in commun.lire(f"/proc/{entry}/cmdline").split("\0") if a]
        vus[key] = argv
        size = commun.lire(f"/proc/{entry}/statm").split()
        private = (int(size[1]) - int(size[2])) * PAGE_OCTETS if len(size) > 2 else 0
        out[pid] = Processus(pid, int(fields[1]), nom, boot + int(fields[19]) / HZ, sum(map(int, fields[11:15])) / HZ,
                             private / mesure.MO, argv, commun.lire(f"/proc/{entry}/cgroup").strip().partition("::")[2], int(fields[19]))  # fmt: skip
    _argv = vus
    return out


def enfants(procs):
    out = {}
    for p in procs.values():
        out.setdefault(p.ppid, []).append(p.pid)
    return out


def arbre(pid, fils):
    """Ce processus et tous ses descendants."""
    out, todo = [], [pid]
    while todo:
        current = todo.pop()
        out.append(current)
        todo.extend(fils.get(current, ()))
    return out


AVEC_VALEUR = {"-r", "--require", "--import", "--loader", "--experimental-loader", "-C", "--conditions"}


def programme(argv):
    """(nom, arguments) de ce qui tourne vraiment : `node --max-old… /x/node_modules/vitest/vitest.mjs --run` → vitest.
    Un shell qui cite une commande, ou `node -e`, n'est pas cette commande."""
    if len(argv) == 1 and " " in argv[0]:  # npm réécrit son titre en une seule chaîne : « npm ci --prefer-offline »
        argv = argv[0].split()
    if not argv:
        return None, []
    nom, reste = os.path.basename(argv[0]), list(argv[1:])
    if nom in ("node", "nodejs", "bun", "bash", "sh", "env") or re.fullmatch(r"python[\d.]*", nom):
        while reste and reste[0].startswith("-"):
            option = reste.pop(0)
            if option in ("-c", "-e", "--eval", "-p", "--print", "-"):
                return None, []
            if option in AVEC_VALEUR and reste:
                reste.pop(0)
        if not reste:
            return None, []
        chemin = reste.pop(0)
        nom = os.path.basename(chemin)
        if "/node_modules/" in chemin and "/.bin/" not in chemin:
            paquet = chemin.rsplit("/node_modules/", 1)[1].split("/")
            nom = "/".join(paquet[:2]) if paquet[0].startswith("@") else paquet[0]
            if nom == "typescript":  # tsc, ou tsserver : le serveur permanent d'un éditeur n'est pas une passe de types
                nom = os.path.basename(chemin).removesuffix(".js").lstrip("_")
            if nom == "npm" and os.path.basename(chemin).startswith("npx"):
                nom = "npx"
    return nom, reste


def annonce(libelle):
    """(genre, titre) de « genre : précision », ou d'un genre seul ; None si ce texte n'annonce aucun genre."""
    genre, _, precision = (x.strip() for x in libelle.partition(":"))
    nom = GENRES.get(genre.lower())
    return nom and (genre.lower(), f"{nom} · {precision}" if precision else nom)


def outil(nom, args):
    """(genre, titre) d'un programme lourd, ou None."""
    declare = reglages.PROGRAMMES_LOURDS.get(nom or "")  # le projet sait mieux que l'outil ce que font ses programmes
    if declare:
        return annonce(declare) or ("autre", declare)
    if nom in UN_METIER:
        return UN_METIER[nom], "ESLint" if nom == "eslint" else GENRES[UN_METIER[nom]]
    if nom in ("npx", *PLUSIEURS):
        mots = [a for a in args if not a.startswith("-")]
        if nom == "npx" or mots[:1] in (["exec"], ["x"], ["dlx"]):
            mots = mots if nom == "npx" else mots[1:]
            return outil(mots[0].rsplit("@", 1)[0] if mots[0].rfind("@") > 0 else mots[0], mots[1:]) if mots else None
        if mots[:1] == ["run"] and mots[1:]:  # un script du projet, « build:site » ou « test:unit » : ce que dit son début
            return next(((genre, GENRES[genre]) for mot, genre in (("build", "build"), ("test", "tests")) if mots[1].startswith(mot)), None)
        premier = mots[0] if mots else ""
        genre = "types" if (nom, premier) == ("cargo", "check") else MOTS.get(premier)
        if genre:
            return genre, GENRES[genre]
        return ("serveur", f"Serveur {nom.capitalize()}") if nom in SITES and premier in SERVIR else None
    if re.fullmatch(r"(google-)?chrom(e|ium)(-browser|-headless-shell)?|headless_shell|firefox(-esr)?", nom or ""):
        return "captures", "Captures d'écran"
    return None


def est_agent(p, nom, procs):
    """Le programme d'un connecteur (déclaré compris), ou ce que lance la session d'un agent : un script peut en cacher un autre."""
    connus = {"@openai/codex", *(os.path.basename(c.programme) for c in connecteurs.CONNECTEURS.values())}
    parent = procs.get(p.ppid)
    return nom in connus or (nom or "").startswith("codex-") or bool(parent and systeme.session_agent(parent.argv))
