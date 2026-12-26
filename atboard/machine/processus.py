"""Les processus, et ce que chacun fait vraiment : un `node …/vitest.mjs` est « Tests »."""

import itertools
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


# (pid, démarrage, nom, où sont ses arguments en mémoire) → argv : relire la ligne de commande d'un processus parti en swap peut attendre. Leur
# place change quand il devient un autre programme, même du même nom : vu juste avant, il garderait sinon la ligne de qui l'a lancé.
_argv = {}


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
        key = (pid, fields[19], nom, *fields[45:47])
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


# Un programme ou son chemin, dans une ligne de commande. Un blanc, un « = », un guillemet : c'est un texte donné à un interpréteur, ou une
# valeur. Ni l'un ni l'autre ne s'affiche : ils peuvent porter un secret.
CHEMIN = re.compile(r"[\w@./~][\w@./~+:,-]*")
# Ceux qui lancent le programme d'un autre, et leurs options d'une lettre, seules ou groupées (`bash -lc`, `python3 -Ic`) : celles que suit un
# texte à exécuter (`bash -s` le lit, et ne reçoit plus que des arguments), celles qui prennent le mot d'après, celle qui dit le programme.
LANCEURS = {
    **dict.fromkeys(("bash", "sh"), ("cs", "oO")), **dict.fromkeys(("node", "nodejs", "bun"), ("ep", "rC")), "env": ("S", "uCa"), "python": ("c", "WX", "m"),
}  # fmt: skip
UN_TEXTE = {"-", "--eval", "--print", "--split-string"}
AVEC_VALEUR = {"--require", "--import", "--loader", "--experimental-loader", "--conditions", "--env-file", "--rcfile", "--init-file", "--unset", "--chdir", "--signal"}


def nommer(mot):
    """Le nom du programme que dit ce mot, ou None s'il n'en dit pas un."""
    return (os.path.basename(mot) or None) if CHEMIN.fullmatch(mot) else None


def sans_options(mots, texte, valeur, module=""):
    """Retire de ces mots les options qui sont devant le programme. False : c'est un texte qui s'exécute, et aucun mot n'est un programme."""
    while mots and mots[0].startswith("-"):
        option = mots.pop(0)
        if option == "--":
            break
        if option.partition("=")[0] in UN_TEXTE:
            return False
        if option.startswith("--"):
            if option in AVEC_VALEUR:
                del mots[:1]
            continue
        for rang, lettre in enumerate(option[1:], 2):
            colle = option[rang:]  # ce qui suit la lettre dans le même mot : `-mpytest`, `-Wignore`
            if lettre in texte:
                return False
            if lettre in module:
                mots[:0] = [colle] if colle else []
                return True
            if lettre in valeur:
                if not colle:
                    del mots[:1]
                break
    return True


def programme(argv):
    """(nom, arguments) de ce qui tourne vraiment : `node --max-old… /x/node_modules/vitest/vitest.mjs --run` → vitest.
    (None, []) quand rien ne le nomme : le texte donné à un shell (`bash -lc "…"`) ou à `node -e` n'est pas un programme."""
    if len(argv) == 1 and " " in argv[0]:  # npm réécrit son titre en une seule chaîne : « npm ci --prefer-offline »
        argv = argv[0].split()
    nom, reste = nommer(argv[0]) if argv else None, list(argv[1:])
    if not nom:
        return None, []
    lanceur = LANCEURS.get("python" if re.fullmatch(r"python[\d.]*", nom) else nom)
    if lanceur:
        if not sans_options(reste, *lanceur):
            return None, []
        if nom == "env":
            return programme(list(itertools.dropwhile(lambda mot: "=" in mot, reste)))
        chemin = reste.pop(0) if reste else ""
        nom = nommer(chemin)
        if not nom:
            return None, []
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
