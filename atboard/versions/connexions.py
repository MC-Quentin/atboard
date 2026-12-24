"""Les comptes de l'installation, connectés depuis la page : ceux de chaque connecteur (socle/connecteurs.py), et GitHub.

C'est le programme OFFICIEL de chacun qui se connecte (`claude auth login`, `codex login`, `agy login`, `gh auth login`), dans son
unité à lui. L'outil montre au propriétaire le lien et le code qu'il donne, et lui passe le code que Claude ou Gemini demande de recoller. Il ne
lit, ne copie et n'écrit aucun identifiant : c'est le programme qui range le sien, là où il le range toujours. Ce qu'il écrit
n'est lu que pour en tirer le lien, le code court et le mot de la fin ; rien n'en va au journal.

Une connexion abandonnée ne change rien pour Claude et pour GitHub : l'ancienne reste jusqu'à ce que la neuve réussisse. Codex,
lui, efface la sienne dès le départ (`coupe`) : la page le dit avant. Vibe, de Mistral, ne se connecte que dans un terminal : la page
donne la commande, et voit seulement si son fichier de clé existe. D'un connecteur déclaré dans les réglages, elle donne la commande, et
ne sait rien de plus. Essayé avec Claude Code 2.1.354, Codex 0.177 et gh 2.108 ; Antigravity et Vibe suivent leur documentation."""

import json
import os
import re
import shlex
import shutil
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from atboard.socle import commun, comptes, connecteurs, depot, reglages, systeme
from atboard.socle.connecteurs import CHATGPT, CLAUDE, GEMINI, GITHUB, MISTRAL
from atboard.taches import rc
from atboard.versions import gardees, quotas

UNITE = f"{reglages.PREFIXE}-connexion-{{}}"  # .format(compte)
UNITE_ETAT = f"{reglages.PREFIXE}-etat-connexion-{{}}"
DUREE = 900  # s ; le code court de Codex ne vaut pas plus longtemps
GARDE = 60  # s ; un état relu depuis moins longtemps se redonne tel quel
# Où chaque programme envoie se connecter : tout autre lien ne se montre pas.
HOTES = {CLAUDE: ("claude.ai", "claude.com", "anthropic.com"), CHATGPT: ("openai.com", "chatgpt.com"), GEMINI: ("google.com", "antigravity.google"), GITHUB: ("github.com",)}
MEMOIRE = {CLAUDE: "700M", CHATGPT: "300M", GEMINI: "700M", GITHUB: "200M"}
A_RECOLLER = (CLAUDE, GEMINI)  # ceux qui rendent un code au navigateur, à coller ici
LIEN = re.compile(r"https://([a-z0-9.-]+)(?:/[^\s\"'<>]*)?")
COURT = re.compile(r"\b[A-Z0-9]{4,5}-[A-Z0-9]{4,6}\b")  # le code à taper chez ChatGPT ou GitHub
RECOLLE = re.compile(r"^[\w.~#+/=-]{8,2000}$", re.ASCII)  # celui que Claude ou Gemini donne à recoller ici
TERMINAL = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")

_verrou = threading.Lock()
_en_cours = {}  # {compte: Connexion}, la dernière demandée
_etats = {}  # {compte: (quand, état)}


def genre(compte):
    return GITHUB if compte == GITHUB else comptes.connecteur(compte)


def raccords():
    """Ce qui se connecte ici : les comptes de l'installation, et GitHub."""
    return [*comptes.tous(), GITHUB]


def programme(compte):
    """(le programme officiel, l'environnement de ce compte) ; (None, …) s'il n'est pas sur cette machine."""
    env = {"HOME": reglages.DOMICILE, "BROWSER": "/bin/true", "NO_COLOR": "1"}  # aucun navigateur ne s'ouvre sur la machine
    if compte == GITHUB:
        return shutil.which("gh"), env
    trouve = systeme.programme(genre(compte))
    return trouve, {**env, "PATH": f"{os.path.dirname(trouve or '')}:{os.defpath}", **systeme.variables(compte)}  # son interpréteur est souvent à côté de lui


def protocole():
    """Comment git parle à GitHub ici : comme le dépôt du projet le fait déjà."""
    adresse = (depot.essayer("remote", "get-url", "origin", cwd=reglages.MAIN) or "").strip()
    return "https" if adresse.startswith("https://") else "ssh"


def arguments(compte):
    """Ce qu'on demande au programme pour se connecter sans navigateur ni terminal."""
    if genre(compte) == CLAUDE:
        return ["auth", "login", "--claudeai"]
    if genre(compte) == CHATGPT:
        return ["login", "--device-auth"]
    if genre(compte) == GEMINI:
        return ["login", "--no-browser"]
    return ["auth", "login", "--hostname", "github.com", "--web", "--git-protocol", protocole(), "--skip-ssh-key"]


def dans_son_unite(unite, compte, env, commande, duree):
    return ["systemd-run", f"--unit={unite}", "--collect", "--quiet", "--pipe", "--wait", f"--slice={reglages.SLICE}", "-p", f"RuntimeMaxSec={duree}",
            "-p", f"MemoryMax={MEMOIRE[genre(compte)]}", "-p", "WorkingDirectory=/run", *(f"--setenv={k}={v}" for k, v in env.items()), *commande]  # fmt: skip


def arreter_unite(unite):
    subprocess.run(["systemctl", "stop", unite], capture_output=True, timeout=30)


# ── Où en est chaque compte ───────────────────────────────────────────────────────────────────


def lire_etat(compte, code, texte):
    """Ce que dit le programme de sa propre connexion, réduit à ce que la page montre."""
    if genre(compte) == CLAUDE:
        dit = json.loads(texte)
        return {"connecte": dit.get("loggedIn") is True, "qui": dit.get("email") or None, "offre": dit.get("subscriptionType") or None, "fin": commun.epoch(dit.get("loginExpiresAt") or "")}
    if genre(compte) == GEMINI:
        return {"connecte": code == 0}
    if genre(compte) == CHATGPT:  # par une clé, il l'écrit à moitié : elle ne se montre pas
        return {"connecte": code == 0, "offre": "ChatGPT" if "ChatGPT" in texte else "clé d'API" if code == 0 else None}
    if texte.lstrip().startswith("{"):
        actif = next((x for x in json.loads(texte)["hosts"].get("github.com") or [] if x.get("active")), {})
        return {"connecte": actif.get("state") == "success", "qui": actif.get("login") or None}
    return {"connecte": code == 0}  # un gh d'avant `--json`


def lignes(compte):
    """Ce que les réglages disent du programme de ce compte ; None pour un connecteur que l'outil connaît, et pour GitHub."""
    return None if compte == GITHUB else connecteurs.CONNECTEURS[genre(compte)].lignes


def au_terminal(compte, commande):
    """Cette commande, telle qu'elle se tape : avec ce qui dit au programme quel compte prendre."""
    return " ".join([*(f"{k}={shlex.quote(v)}" for k, v in systeme.variables(compte).items()), commande])


def etat_de_vibe(compte):
    """Vibe n'a pas de commande qui dise s'il est connecté : le fichier où il range sa clé est là, et n'est pas vide. Il n'est pas lu."""
    try:
        la = os.stat(f"{comptes.dossier(compte)}/.env").st_size > 0
    except OSError:
        la = False
    return {"connecte": la, "commande": au_terminal(compte, "vibe --setup")}


def demander_etat(compte):
    outil, env = programme(compte)
    if not outil:
        return {"absent": True}
    if genre(compte) == MISTRAL:
        return etat_de_vibe(compte)
    if lignes(compte):  # son programme ne dit rien que l'outil sache lire
        return {"inconnu": True, "commande": au_terminal(compte, lignes(compte).connexion or connecteurs.CONNECTEURS[genre(compte)].programme)}
    suite = {CLAUDE: ["auth", "status"], CHATGPT: ["login", "status"], GEMINI: ["login", "--status"], GITHUB: ["auth", "status", "--hostname", "github.com", "--json", "hosts"]}[genre(compte)]
    for essai in (suite, suite[:-2]) if compte == GITHUB else (suite,):
        fait = subprocess.run(dans_son_unite(UNITE_ETAT.format(compte), compte, env, [outil, *essai], 60), capture_output=True, text=True, timeout=75, stdin=subprocess.DEVNULL)
        if "unknown flag" not in fait.stderr:
            break
    return lire_etat(compte, fait.returncode, fait.stdout or fait.stderr)


def etat(compte, frais=False):
    quand, garde = _etats.get(compte, (None, None))
    if frais or quand is None or time.monotonic() - quand > GARDE:
        try:
            garde = demander_etat(compte)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as exc:
            commun.dire(f"connexion {compte} : {type(exc).__name__}")
            return {"inconnu": True}
        _etats[compte] = (time.monotonic(), garde)
    return garde


def tous():
    """Un compte par ligne : qui il est, s'il est connecté, et la connexion en cours s'il y en a une."""
    noms = raccords()
    with ThreadPoolExecutor(2) as ensemble:  # deux à la fois : chaque programme prend quelques centaines de Mio
        lus = list(ensemble.map(etat, noms))
    return [{"id": nom, "genre": genre(nom), **identite(nom), "coupe": genre(nom) == CHATGPT, **lu, "en_cours": suivre(nom)} for nom, lu in zip(noms, lus, strict=True)]


def identite(compte):
    """Son nom, son sigle, ce qu'une tâche y prend sans choix ; `retirable` : la page l'a ajouté, elle peut le retirer (parametres.py) ;
    `serveur` : celui des sessions de l'app, s'il y en a un à régler ici (taches/rc.py)."""
    if compte == GITHUB:
        return {"nom": "GitHub"}
    serveur = rc.etat(compte)
    return {"nom": comptes.nom(compte), "sigle": reglages.SIGLES.get(compte, ""), "defaut": comptes.defaut(compte), "retirable": getattr(reglages.COMPTES.get(compte), "source", "") == "page",
            **({"serveur": serveur} if serveur else {})}  # fmt: skip


def oublier(compte):
    """Ce compte vient de changer, ou de partir : son état se redemande."""
    _etats.pop(compte, None)


# ── Se connecter ──────────────────────────────────────────────────────────────────────────────


class Connexion:
    """Une connexion en cours. `etat` : depart, attente (le lien est là), verifie (le code est passé), faite, ratee, annulee."""

    def __init__(self, compte):
        outil, env = programme(compte)
        if not outil:
            raise RuntimeError("ce programme n'est pas sur la machine")
        if genre(compte) == MISTRAL or lignes(compte):
            raise ValueError(f"{connecteurs.CONNECTEURS[genre(compte)].nom} se connecte dans un terminal de la machine")
        self.compte, self.unite, self.debut = compte, UNITE.format(compte), time.monotonic()
        self.etat, self.lien, self.court, self.erreur, self.texte, self.recolle = "depart", None, None, None, "", ""
        arreter_unite(self.unite)  # ce qu'un service redémarré entre-temps aurait laissé
        self.proc = subprocess.Popen(dans_son_unite(self.unite, compte, env, [outil, *arguments(compte)], DUREE), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=0)
        self.fil = threading.Thread(target=self.suivre, daemon=True)
        self.fil.start()

    def finie(self):
        return self.etat in ("faite", "ratee", "annulee")

    def suivre(self):
        while morceau := os.read(self.proc.stdout.fileno(), 65536):
            self.texte = TERMINAL.sub("", (self.texte + morceau.decode(errors="replace"))[-65536:])
            self.lire()
        code = self.proc.wait()
        self.proc.stdout.close()
        self.proc.stdin.close()
        if self.etat == "annulee":
            return
        lu = etat(self.compte, frais=True)
        if code == 0 and not lu.get("connecte"):
            self.erreur = "Le programme a fini, mais le compte n'est pas connecté"
        elif code:
            self.erreur = "Le délai est passé" if time.monotonic() - self.debut > DUREE - 5 else self.mot_de_la_fin()
        self.etat = "ratee" if self.erreur else "faite"
        self.texte = self.recolle = ""
        if self.etat == "faite":  # ses limites, ses PR : à redemander avec le compte neuf
            quotas.redemander()
            gardees.expire_payload()

    def lire(self):
        """Le lien et le code court, dès qu'ils sont là en entier : le programme les suit d'un blanc."""
        if self.etat != "depart":
            return
        sien = genre(self.compte)
        for m in LIEN.finditer(self.texte):
            if m.end() < len(self.texte) and any(m[1] == h or m[1].endswith(f".{h}") for h in HOTES[sien]):
                self.lien = m[0].rstrip(".,")
        court = COURT.search(LIEN.sub(" ", self.texte))
        self.court = court[0] if court and court.end() < len(self.texte) else None
        if self.lien and (sien in A_RECOLLER or self.court):
            self.etat = "attente"

    def mot_de_la_fin(self):
        """La dernière ligne du programme, sans lien ni code : ce qu'il dit de son refus."""
        lignes = [x.rpartition(" > ")[2].strip() for x in self.texte.replace(self.recolle or "\0", "").splitlines()]
        dit = next((x for x in reversed(lignes) if x and not LIEN.search(x) and not COURT.search(x)), "")
        return f"Refusé : « {dit[:200]} »" if dit else "Le programme s'est arrêté sans rien dire"

    def passer(self, code):
        """Le code que Claude ou Gemini a donné au propriétaire, tel quel, à lui seul."""
        if self.etat != "attente" or genre(self.compte) not in A_RECOLLER:
            raise ValueError("cette connexion n'attend pas de code")
        if not RECOLLE.match(code):
            raise ValueError(f"ce n'est pas un code de {connecteurs.CONNECTEURS[genre(self.compte)].nom} : copie-le en entier")
        self.etat, self.recolle = "verifie", code
        self.proc.stdin.write(code.encode() + b"\n")

    def annuler(self):
        if not self.finie():
            self.etat, self.texte = "annulee", ""
            arreter_unite(self.unite)

    def dite(self):
        return {"etat": self.etat, "lien": self.lien, "code": self.court, "a_recoller": genre(self.compte) in A_RECOLLER, "erreur": self.erreur}


def suivre(compte):
    """Où en est la dernière connexion demandée pour ce compte ; None s'il n'y en a pas, ou si elle est finie et déjà dite."""
    connexion = _en_cours.get(compte)
    if not connexion or connexion.etat == "annulee":
        return None
    if connexion.finie():
        _en_cours.pop(compte, None)
    return connexion.dite()


def demander(compte, code=None, annuler=False):
    """Commence la connexion de ce compte, lui passe le code recollé, ou l'abandonne. Redemandée pendant qu'elle attend : la même."""
    if compte not in raccords():
        raise ValueError("compte inconnu")
    with _verrou:
        connexion = _en_cours.get(compte)
        vive = connexion is not None and not connexion.finie()
        if annuler:
            if vive:
                connexion.annuler()
            _en_cours.pop(compte, None)
            return None
        if code is not None:
            if not vive:
                raise ValueError("cette connexion est finie : recommence")
            connexion.passer(code.strip())
        elif not vive:
            _en_cours[compte] = connexion = Connexion(compte)
    return connexion.dite()
