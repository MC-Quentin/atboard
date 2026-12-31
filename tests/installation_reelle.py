#!/usr/bin/python3
"""L'installation jouée pour de vrai, sur une machine jetable : ce que lance le travail « Installation » de la CI (.github/workflows/tests.yml).

Les autres tests ne touchent à rien. Celui-ci installe l'outil sur une machine qui n'a que Mistral, puis que Gemini, que ChatGPT, qu'un agent
déclaré, que Claude : la vérification, l'installation, le mot de passe, une tâche menée de la page jusqu'à la branche principale, les
minuteurs, les tests d'une PR passés sur la machine, une mise à jour, une version cassée, le retrait ; puis deux projets côte à côte. systemd, nginx, tmux, git, le certificat et la
page y sont vrais. Les programmes d'agents et `gh` sont faux (faux_agents.py) : aucun compte, aucun jeton.

Il ne part que sur la machine d'une CI, sans aucune trace de l'outil. Chez toi, `install.sh --verifier` dit si ta machine convient, et ne pose rien."""

import glob
import http.client
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import time
import urllib.parse
from typing import NamedTuple

DEPOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PYTHON = "/usr/bin/python3"
CLONE, CASSE = "/opt/atboard", "/opt/atboard-casse"  # un clone à root, comme chez un propriétaire ; et sa version qui ne démarre pas
UNITES, REGLAGES, VERSIONS, NGINX = "/etc/systemd/system", "/etc/atboard", "/usr/local/lib/{}-dev", "/etc/nginx/sites-{}/{}.conf"
TRACES = (REGLAGES, "/usr/local/lib/atboard-dev", "/usr/local/bin/atboard", "/var/lib/atboard-taches", f"{UNITES}/atboard-*", f"{UNITES}/agents.slice.d/atboard.conf", "/run/atboard-*")
# Le terminal de qui installe, et rien de celui de la CI.
ENV = {"HOME": "/root", "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C.UTF-8", "TERM": "dumb"}
MOT = "un mot de passe d'essai"
FAUSSE_PR = "/root/.faux-pr.json"  # celle que montre le faux `gh` (faux_agents.py)
MINUTEURS, A_LA_DEMANDE = ("sync-main", "suivi-pr", "jetons", "menage"), ("brief", "bilan", "relecture")
CONNU = re.compile(r"a été essayée avec \S+ — ce qu'elle lit de lui peut avoir changé")  # la version d'un programme : la CI n'a pas celles du dépôt
DECLARE = """[connecteurs.interne]
agent = "Mon agent"
programme = "mon-agent"
commencer = ["run", "{message}"]
reprendre = ["run", "--session", "{fil}", "{message}"]
relire = ["run", "--read-only", "{message}"]
fil = 'session: (\\S+)'
"""


class Cas(NamedTuple):
    programme: str  # le seul programme d'agent de la machine
    connecteur: str
    reglages: str = ""
    branche: str = "main"
    hote: str = "dev.example.org"
    nom: str = "essai"  # son dépôt et son fichier de réglages
    prefixe: str = "atboard"


CAS = (
    Cas("vibe", "mistral", "[charge]\nsessions = 1\n"),
    Cas("agy", "gemini", '[page]\nhote = "agents.example.com"\n', branche="trunk", hote="agents.example.com"),
    Cas("codex", "chatgpt", '[tests]\ncommande = ["sh", "verifier.sh"]\nmemoire = "200M"\ndelai = 1\n'),
    Cas("mon-agent", "interne", DECLARE),
    Cas("claude", "claude", '[charge]\nmemoire = "50%"\n'),
)
VOISIN = Cas("vibe", "mistral", hote="dev.example.net", nom="voisin", prefixe="second")


class Rate(Exception):
    """Ce qui devait arriver n'est pas arrivé."""


def refus():
    """Pourquoi cette machine n'est pas pour lui ; vide s'il peut partir."""
    if os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("ATBOARD_ESSAI_REEL") != "oui":
        return "il installe l'outil pour de vrai, et ne part que sur la machine jetable de la CI ; ici : `install.sh --verifier`"
    if os.geteuid() != 0:
        return "il lui faut root"
    vues = [x for motif in TRACES for x in glob.glob(motif)]
    return f"l'outil est déjà sur cette machine ({', '.join(vues)}) : rien n'est touché" if vues else ""


def sh(*cmd, code=0, entree=None, cwd="/", delai=240, **env):
    """Ce que dit cette commande, sur ses deux sorties. `code` : ce qu'elle doit rendre ; None : peu importe."""
    fait = subprocess.run(cmd, input=entree, cwd=cwd, env={**ENV, **env}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", timeout=delai)
    if code is not None and fait.returncode != code:
        raise Rate(f"`{' '.join(cmd)}` rend {fait.returncode}, et non {code} :\n{fait.stdout}")
    return fait.stdout.strip()


def titre(texte):
    print(f"\n── {texte}", flush=True)


def egal(quoi, vu, voulu=True):
    if vu != voulu:
        raise Rate(f"{quoi} : {vu!r}, et non {voulu!r}")
    print(f"  ✓ {quoi}", flush=True)


def attendre(quoi, essai, delai=60):
    fin = time.monotonic() + delai
    while not (vu := essai()):
        if time.monotonic() > fin:
            raise Rate(f"{quoi} : toujours pas après {delai} s")
        time.sleep(0.5)
    print(f"  ✓ {quoi}", flush=True)
    return vu


def ecrire(chemin, texte):
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with open(chemin, "w", encoding="utf-8") as f:
        f.write(texte)


def lire(chemin):
    with open(chemin, encoding="utf-8") as f:
        return f.read()


# ── La machine ─────────────────────────────────────────────────────────────────────────────────


def programme(nom):
    shutil.copy(f"{CLONE}/tests/faux_agents.py", f"/usr/local/bin/{nom}")
    os.chmod(f"/usr/local/bin/{nom}", 0o755)


def preparer():
    """Ce qu'un propriétaire a déjà : un clone, `gh`, une identité git, un nom qui mène à la machine, un certificat."""
    titre("La machine")
    shutil.copytree(DEPOT, CLONE, symlinks=True)
    sh("chown", "-R", "root:root", CLONE)
    programme("gh")
    sh("git", "config", "--global", "user.name", "Essai")
    sh("git", "config", "--global", "user.email", "essai@example.invalid")
    hotes = sorted({cas.hote for cas in (*CAS, VOISIN)})
    with open("/etc/hosts", "a", encoding="utf-8") as f:
        f.write(f"\n127.0.0.1 {' '.join(hotes)}\n")
    for hote in hotes:
        la = f"/etc/letsencrypt/live/{hote}"
        os.makedirs(la)
        sh("openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "60", "-subj", f"/CN={hote}", "-addext", f"subjectAltName=DNS:{hote}", "-addext", "keyUsage=critical,digitalSignature,keyCertSign", "-keyout", f"{la}/privkey.pem", "-out", f"{la}/fullchain.pem")
        shutil.copy(f"{la}/fullchain.pem", f"/usr/local/share/ca-certificates/{hote}.crt")
    sh("update-ca-certificates")
    sh("systemctl", "enable", "--now", "nginx")
    print(sh("uname", "-sr"), sh("systemctl", "--version").splitlines()[0], sh("tmux", "-V"), sh("git", "--version"), sh("nginx", "-v"), sep=" ; ")


def projet(cas):
    """Son dépôt, et l'`origin` d'où il vient. Ses réglages, comme les écrirait son propriétaire."""
    ici, origine = f"/srv/{cas.nom}", f"/srv/{cas.nom}.git"
    sh("git", "init", "-q", "--bare", "-b", cas.branche, origine)
    sh("git", "init", "-q", "-b", cas.branche, ici)
    ecrire(f"{ici}/AGENTS.md", "Les règles du projet.\n")
    for args in (("add", "-A"), ("commit", "-q", "-m", "Un début"), ("remote", "add", "origin", origine), ("push", "-q", "-u", "origin", cas.branche)):
        sh("git", "-C", ici, *args)
    domaine = cas.hote.partition(".")[2]
    ecrire(f"{REGLAGES}/{cas.nom}.toml", f'prefixe = "{cas.prefixe}"\n[projet]\nnom = "Mon projet"\ndepot = "{ici}"\ndomaine = "{domaine}"\ngithub = "exemple/{cas.nom}"\nbranche = "{cas.branche}"\n'
           f'{cas.reglages}[comptes.principal]\nconnecteur = "{cas.connecteur}"\n')  # fmt: skip
    # Un compte connecté laisse son dossier ; Vibe, un fichier dont l'outil ne regarde que la taille.
    ecrire(f"/root/.{'gemini' if cas.programme == 'agy' else cas.programme}/.env", "# un faux compte\n")


# ── L'installation ─────────────────────────────────────────────────────────────────────────────


def sans_croix(quoi, texte):
    """Une vérification qui n'a rien trouvé à redire : ni croix, ni avertissement, hors les versions que la CI n'a pas."""
    egal(quoi, [ligne.strip() for ligne in texte.splitlines() if re.match(r"\s*[✗⚠]", ligne) and not CONNU.search(ligne)], [])


def installer(cas, depuis=CLONE, code=0):
    return sh("./install.sh", "--config", f"{REGLAGES}/{cas.nom}.toml", "--nginx", cwd=depuis, code=code)


def en_service(cas):
    unites = [f"{cas.prefixe}-{x}" for x in ("versions.service", "traitements.service", *(f"{m}.timer" for m in MINUTEURS))]
    egal("ses services tournent, et repartiront avec la machine", [sh("systemctl", quoi, *unites).split() for quoi in ("is-active", "is-enabled")], [["active"] * len(unites), ["enabled"] * len(unites)])


def commande(cas):
    return cas.prefixe if cas.prefixe == "atboard" else f"atboard-{cas.prefixe}"


def verifier(cas):
    sans_croix(f"`{commande(cas)} verifier` ne trouve rien à redire", sh(commande(cas), "verifier"))


def courant(cas):
    return os.readlink(f"{VERSIONS.format(cas.prefixe)}/courant")


class Page:
    """La page, demandée à son adresse comme par un navigateur : nginx, son certificat, puis le service."""

    def __init__(self, cas):
        self.hote, self.temoin = cas.hote, ""

    def demander(self, chemin, corps=None, forme="application/json"):
        lien = http.client.HTTPSConnection(self.hote, timeout=120, context=ssl.create_default_context())
        entetes = {"Origin": f"https://{self.hote}", "Content-Type": forme} if corps is not None else {}
        lien.request("GET" if corps is None else "POST", chemin, corps, {**entetes, **({"Cookie": self.temoin} if self.temoin else {})})
        reponse = lien.getresponse()
        return reponse.status, reponse.headers, reponse.read()

    def entrer(self):
        egal("la page s'ouvre, et ne dit rien sans session", [self.demander(x)[0] for x in ("/", "/__versions/donnees")], [200, 401])
        corps = urllib.parse.urlencode({"mot_de_passe": MOT})
        code, entetes, _ = self.demander("/__vue/connexion", corps, "application/x-www-form-urlencoded")
        egal("le mot de passe choisi sur la machine ouvre une session", code, 303)
        self.temoin = entetes["Set-Cookie"].partition(";")[0]
        egal("ses données se lisent", self.demander("/__versions/donnees")[0], 200)

    def lire(self, route):
        code, _, texte = self.demander(f"/__versions/{route}")
        return json.loads(texte) if code == 200 else {}

    def faire(self, route, voulu, /, **donnees):
        code, _, texte = self.demander(f"/__versions/{route}", json.dumps(donnees))
        if code != voulu:
            raise Rate(f"« {route} » : {code}, et non {voulu} : {texte.decode(errors='replace')[:600]}")
        return json.loads(texte)

    def dits(self, tache, nombre):
        """Ce que l'agent a répondu, une fois qu'il l'a fait `nombre` fois."""
        vus = [x["texte"] for x in self.lire(f"conversation/{tache}").get("messages", []) if x["qui"] == "agent"]
        return vus if len(vus) >= nombre else None

    def au_repos(self, tache):
        """La page dit que l'agent de cette tâche a fini son tour."""
        taches = [branche.get("tache") or {} for branche in self.lire("donnees").get("branches") or []]
        return any(x.get("nom") == tache and (x.get("conversation") or {}).get("etat") == "attend" for x in taches)

    def tache(self, titre_, consigne):
        nom = self.faire("tache", 202, consigne=consigne, titre=titre_, compte="principal")["tache"]
        attendre(f"« {titre_} » : l'agent a répondu", lambda: self.dits(nom, 1))
        attendre("sa carte dit qu'il a fini", lambda: self.au_repos(nom))
        return nom


# ── Ce que l'outil doit savoir y faire ─────────────────────────────────────────────────────────


def sessions():
    return set(sh("tmux", "-S", "/run/atboard-taches/tmux.sock", "list-sessions", "-F", "#{session_name}", code=None).split())


def une_tache(page, cas):
    """De la consigne à la branche principale, par les gestes du propriétaire sur la page."""
    ici, origine = f"/srv/{cas.nom}", f"/srv/{cas.nom}.git"
    tete = lambda ou, ref="HEAD": sh("git", "-C", ou, "rev-parse", ref)  # noqa: E731
    nom = page.tache("Un premier essai", "Livre. Ajoute un fichier au dépôt.")
    sienne = f"{ici}-worktrees/{nom}"
    egal("il a commité et poussé sa branche, de sa session", tete(origine, f"tache/{nom}"), tete(sienne))
    unite = lire(f"/proc/{sh('tmux', '-S', '/run/atboard-taches/tmux.sock', 'display-message', '-p', '#{pid}')}/cgroup")
    egal("elle vit dans la tranche des agents", "/agents.slice/" in unite)
    if cas.programme != "claude":  # la suite d'une session de Claude Code se tape à son écran, que le faux ne dessine pas
        page.faire("ecrire", 202, tache=nom, message="Et la suite ?")
        egal("un second message reprend la même conversation", attendre("il a répondu de nouveau", lambda: page.dits(nom, 2))[-1].rpartition(", ")[2], "fil-1")
    page.faire("poser", 200, tache=nom, tete=tete(sienne)[:12])
    egal(f"« Poser sur {cas.branche} » l'y met", sh("git", "-C", origine, "log", "-1", "--format=%s", cas.branche), "Un commit d'agent")
    attendre("l'arbre principal la suit", lambda: tete(ici) == tete(origine, cas.branche))
    attendre("la session se ferme d'elle-même", lambda: nom not in sessions())
    page.faire("terminer", 200, tache=nom)
    egal("« Terminer » retire son worktree", os.path.exists(sienne), False)


def minuteurs(cas):
    for nom in (*MINUTEURS, *A_LA_DEMANDE):
        sh("systemctl", "start", f"{cas.prefixe}-{nom}.service")
    egal("ce que lance chaque minuteur va au bout", True)


def une_session_a_la_fois(page, cas):
    """`[charge] sessions = 1` : la seconde prend la place de la première, qu'un message réveille."""
    premiere, seconde = (page.tache(f"La {rang}", "Réponds, sans rien changer.") for rang in ("première", "seconde"))
    egal("une seconde session prend la place de la première", sessions(), {seconde})
    page.faire("ecrire", 202, tache=premiere, message="Et la suite ?")
    attendre("un message la réveille, là où elle en était", lambda: (page.dits(premiere, 2) or [""])[-1].endswith(", fil-1"))
    egal("à la place de l'autre", sessions(), {premiere})


def mises_a_jour(page, cas):
    avant, ouvertes = courant(cas), sessions()
    installer(cas)
    egal("la relancer met en service une version neuve", courant(cas) != avant)
    egal("sans fermer les sessions des agents", sessions(), ouvertes)
    shutil.copytree(CLONE, CASSE, symlinks=True)
    ecrire(f"{CASSE}/bin/atboard-versions", f"#!{PYTHON}\nimport sys\nsys.exit('cassée exprès')\n")
    avant, dit = courant(cas), installer(cas, CASSE, code=1)
    egal("une version dont la page ne démarre pas ne reste pas", (dit.rpartition(" ; ")[2], courant(cas)), ("l'ancienne version est toujours en service.", avant))
    egal("et la page d'avant répond", page.demander("/__versions/donnees")[0], 200)


def plafond(page, cas):
    total = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
    poses = [int(sh("systemctl", "show", f"--property={x}", "--value", "agents.slice")) for x in ("MemoryHigh", "MemoryMax")]
    egal("`[charge] memoire` freine les agents à la moitié de la machine, et les arrête un dixième plus haut", [abs(pose - total * part // 100) < total // 100 for pose, part in zip(poses, (50, 55), strict=True)], [True, True])
    egal("le noyau les a pris", [lire(f"/sys/fs/cgroup/agents.slice/memory.{x}").strip() for x in ("high", "max")], [str(pose) for pose in poses])


def serveur(compte):
    """(tourne-t-il, partira-t-il avec la machine) : le serveur de l'app Claude de ce compte, tel que systemd le dit."""
    return tuple(sh("systemctl", quoi, f"atboard-rc@{compte}.service", code=None) for quoi in ("is-active", "is-enabled"))


def serveur_de_l_app(page, cas):
    """Celui des sessions ouvertes depuis l'app Claude, que la page allume et éteint."""
    unite = "atboard-rc@principal.service"
    etat = lambda: serveur("principal")  # noqa: E731
    egal("le serveur de l'app tourne", etat(), ("active", "enabled"))
    vu = next(x["serveur"] for x in page.lire("connexions")["comptes"] if x["id"] == "principal")
    egal("la page le montre, avec la mémoire qu'il prend", (vu["voulu"], vu["tourne"], vu["sessions"], vu["memoire"] > 0), (True, True, 0, True))
    page.faire("serveur", 200, compte="principal", voulu=False, sessions=0)
    egal("« Non » l'éteint", etat(), ("inactive", "disabled"))
    sh("systemctl", "start", unite)
    egal("systemd ne le rallume pas", etat()[0], "inactive")
    installer(cas)
    egal("une réinstallation non plus", etat(), ("inactive", "disabled"))
    verifier(cas)
    page.faire("serveur", 200, compte="principal", voulu=True)
    egal("« Oui » le rallume", etat(), ("active", "enabled"))


def compte_renomme(page, cas):
    """Plus rien, dans la page, ne montre le serveur d'un compte que les réglages n'ont plus : la mise à jour l'éteint."""
    fichier = f"{REGLAGES}/{cas.nom}.toml"
    avant = lire(fichier)
    for ancien, neuf, ecrit in (("principal", "autre", avant.replace("[comptes.principal]", "[comptes.autre]")), ("autre", "principal", avant)):
        ecrire(fichier, ecrit)
        dit = installer(cas)
        egal(f"le compte « {ancien} » devient « {neuf} » : un serveur s'éteint, l'autre s'allume", (serveur(ancien), serveur(neuf)), (("inactive", "disabled"), ("active", "enabled")))
        egal("l'installation le dit", f"« {ancien} » n'est plus dans les réglages" in dit)
    verifier(cas)


def deux_projets(page, cas):
    """Un second projet, à son adresse, sur la même machine ; il s'en va sans rien prendre au premier."""
    titre("Un second projet à côté, avec un autre agent")
    programme(VOISIN.programme)
    autre = monter(VOISIN)
    verifier(cas)
    autre.temoin = page.temoin
    egal("la session de l'un n'ouvre pas l'autre", autre.demander("/__versions/donnees")[0], 401)
    retirer(VOISIN)
    en_service(cas)
    egal("le premier répond encore", page.demander("/__versions/donnees")[0], 200)


CURIEUX = """set -e
test "$(id -u)" != 0
for x in /root/.codex /etc/atboard/essai.toml /var/lib/atboard-taches/ajustes.json /srv/essai/AGENTS.md; do if cat "$x" 2>/dev/null || ls "$x" 2>/dev/null; then echo "$x se lit"; exit 9; fi; done
if touch /srv/la /etc/la /usr/la 2>/dev/null; then echo "la machine s'écrit"; exit 8; fi
env | grep -i -e token -e atboard_config && exit 7
test "$(git log --oneline | wc -l)" = 1
touch /tmp/la /var/tmp/la ici
echo faible > "$ATBOARD_RISQUE"
"""


def tests_d_une_pr(page, cas):
    """Les tests d'une PR sur cette machine, dans leur enveloppe : ce qu'elle cache, sa mémoire, sa durée, et son arrêt."""
    ici = f"/srv/{cas.nom}"
    page.faire("tests/lieu", 200, lieu="ici")

    def passer(script):
        ecrire(f"{ici}-pr/verifier.sh", script)
        for args in (("add", "-A"), ("commit", "-q", "-m", "Une PR")):
            sh("git", "-C", f"{ici}-pr", *args)
        tete = sh("git", "-C", f"{ici}-pr", "rev-parse", "HEAD")
        ecrire(FAUSSE_PR, json.dumps({"number": 7, "state": "OPEN", "isDraft": False, "headRefOid": tete, "headRefName": "pr", "baseRefName": cas.branche, "isCrossRepository": False, "title": "Une PR", "url": "https://example.org/7"}))
        page.faire("tests/lancer", 200, pr=7, tete=tete)
        return tete

    def attendu(tete, etat):
        vu = attendre(f"l'issue est « {etat} »", lambda: (x := page.lire(f"tests/journal?tete={tete}")) and x["passage"]["etat"] not in ("attend", "en_cours") and x, 150)
        egal(f"son issue ({vu['passage']['dit'] or 'rien à en dire'})", (vu["passage"]["etat"], vu["texte"].strip()[-300:] if vu["passage"]["etat"] != etat else ""), (etat, ""))
        return vu["passage"]

    sh("git", "-C", ici, "worktree", "add", "-q", "-b", "pr", f"{ici}-pr")
    attendu(passer(CURIEUX), "reussi")
    attendu(passer("exit 3\n"), "echoue")
    egal("trop de mémoire l'arrête, et se dit", "mémoire" in attendu(passer("python3 -c 'x = bytearray(600 << 20)'\n"), "echoue")["dit"])
    attendu(passer("sleep 300\n"), "delai")
    tete = passer("sleep 301\n")
    attendre("il tourne", lambda: page.lire(f"tests/journal?tete={tete}")["passage"]["phase"] == "tests")
    page.faire("tests/arreter", 200, tete=tete)
    attendu(tete, "arrete")
    attendre("rien ne tourne plus", lambda: not sh("pgrep", "-f", "^sleep 30", code=None))
    os.unlink(FAUSSE_PR)
    page.faire("tests/lieu", 200, lieu=None)
    sh("git", "-C", ici, "worktree", "remove", "--force", f"{ici}-pr")


A_LUI = {"vibe": (une_session_a_la_fois, mises_a_jour), "codex": (tests_d_une_pr,), "claude": (plafond, serveur_de_l_app, compte_renomme, deux_projets)}


def monter(cas):
    projet(cas)
    sans_croix("`install.sh --verifier` ne trouve rien à redire", sh("./install.sh", "--config", f"{REGLAGES}/{cas.nom}.toml", "--verifier", "--nginx", cwd=CLONE))
    egal("et n'a rien posé", glob.glob(f"{UNITES}/{cas.prefixe}-*") + glob.glob(VERSIONS.format(cas.prefixe)), [])
    installer(cas)
    egal("elle est installée", os.path.realpath(f"/usr/local/bin/{commande(cas)}"), f"{courant(cas)}/bin/atboard")
    en_service(cas)
    sh(commande(cas), "acces", entree=f"{MOT}\n")
    page = Page(cas)
    page.entrer()
    return page


def retirer(cas):
    """Ce que fait `retirer.py`, puis ce que docs/fonctionnement.md laisse à faire à la main."""
    sh(PYTHON, "installation/retirer.py", cwd=CLONE, ATBOARD_CONFIG=f"{REGLAGES}/{cas.nom}.toml")
    egal("retirée : ni unité, ni commande", glob.glob(f"{UNITES}/{cas.prefixe}-*") + glob.glob(f"/usr/local/bin/{commande(cas)}"), [])
    claude = f"/srv/{cas.nom}/.claude/settings.json"
    egal("ni crochet dans le dépôt", (os.path.exists(f"/srv/{cas.nom}/.git/hooks/pre-push"), "hook-create" in (lire(claude) if os.path.exists(claude) else "")), (False, False))
    for ou in ("enabled", "available"):
        os.unlink(NGINX.format(ou, cas.prefixe))
    sh("systemctl", "reload", "nginx")
    sh("tmux", "-S", f"/run/{cas.prefixe}-taches/tmux.sock", "kill-server", code=None)
    for reste in (f"/var/lib/{cas.prefixe}-taches", f"/var/lib/{cas.prefixe}-discord", f"/run/{cas.prefixe}-taches", f"/run/{cas.prefixe}-rc", VERSIONS.format(cas.prefixe), f"/usr/local/libexec/{cas.prefixe}", *glob.glob(f"/srv/{cas.nom}*")):
        shutil.rmtree(reste, ignore_errors=True)


def essayer(cas):
    titre(f"Une machine qui n'a que « {cas.programme} »")
    programme(cas.programme)
    page = monter(cas)
    une_tache(page, cas)
    minuteurs(cas)
    verifier(cas)
    for suite in A_LUI.get(cas.programme, ()):
        suite(page, cas)
    retirer(cas)
    shutil.rmtree(REGLAGES)
    egal("rien ne reste de l'outil", [x for motif in TRACES for x in glob.glob(motif)], [])
    os.unlink(f"/usr/local/bin/{cas.programme}")


def traces():
    """De quoi comprendre un échec, la machine disparaissant avec lui."""
    for cmd in (("systemctl", "--failed", "--no-pager"), ("systemctl", "list-units", "--all", "--no-pager", "atboard*", "second*"), ("journalctl", "--no-pager", "-o", "cat", "-n", "250", "-u", "atboard*", "-u", "second*"), ("ss", "-tanp"), ("tail", "-n", "20", "/var/log/nginx/error.log")):
        print(f"\n$ {' '.join(cmd)}\n{sh(*cmd, code=None)}")


def main():
    if raison := refus():
        print(f"✗ {raison}.", file=sys.stderr)
        return 2
    try:
        preparer()
        for cas in CAS:
            essayer(cas)
    except (Rate, OSError, KeyError, ValueError, subprocess.SubprocessError) as exc:
        traces()
        print(f"\n✗ {type(exc).__name__} : {exc}", file=sys.stderr)
        return 1
    print("\n✓ L'outil s'installe, travaille, se met à jour et se retire, avec chacun de ces agents pour seul agent.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
