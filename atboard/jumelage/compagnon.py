#!/usr/bin/env python3
"""Le compagnon : ce programme jumelle CETTE machine avec un Atboard, et la tient jumelée tant qu'il tourne.

    python3 compagnon.py jumeler <adresse> <code>   la jumelle : il montre ce qu'il va dire d'elle, et demande
    python3 compagnon.py                            reprend, après un redémarrage ou un arrêt
    python3 compagnon.py infos                      montre ce qu'il dirait d'elle, sans rien envoyer
    python3 compagnon.py quitter                    la retire d'Atboard et oublie tout

Ctrl+C, ou fermer sa fenêtre, arrête tout. Il se lit en entier : c'est un seul fichier, sans rien à installer que Python 3.9.

Ce qu'il ne fait pas : ouvrir un port, demander des droits, se lancer seul, se mettre à jour, exécuter ce qu'on lui enverrait. Il appelle l'adresse
que tu lui as donnée, en https, et elle seule. Ce qu'il sait faire pour un agent est dans CAPACITES, ici, et vide : un serveur, même détourné, ne
peut pas en ajouter.

Il garde dans `~/.atboard` : `compagnon.json` (l'adresse et le jeton de cette machine : qui le lit peut se faire passer pour elle, rien de plus) et
`journal.txt`, ce qui s'est passé ici."""

import contextlib
import ctypes
import glob
import hashlib
import http.client
import json
import os
import platform
import random
import re
import secrets
import shutil
import signal
import ssl
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.request

DOSSIER = os.environ.get("ATBOARD_COMPAGNON") or os.path.join(os.path.expanduser("~"), ".atboard")
GARDE, JOURNAL = os.path.join(DOSSIER, "compagnon.json"), os.path.join(DOSSIER, "journal.txt")
ADRESSE = re.compile(r"https://[A-Za-z0-9.-]+(:\d{1,5})?|http://127\.0\.0\.1:\d{1,5}")  # en clair : cette machine elle-même, et c'est tout
CAPACITES = ()  # ce que CETTE version sait faire pour un agent : rien
REPONSE = 45  # secondes ; le service garde la question 25 s au plus
REPRISE = 60  # secondes, au plus, entre deux essais quand il ne répond pas
OCTETS = 64 << 10


class Refus(Exception):
    """Atboard a répondu non : la raison (un mot), et ce qu'il en dit."""

    def __init__(self, raison, dit):
        super().__init__(dit)
        self.raison = raison


def net(texte):
    """Ce que dit le serveur, sans rien qui commande le terminal."""
    return "".join(c for c in str(texte)[:300] if unicodedata.category(c)[0] != "C")


def dire(texte):
    print(texte, flush=True)


def noter(texte):
    with contextlib.suppress(OSError):
        with open(JOURNAL, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S  ") + texte + "\n")


# ── Ce que cette machine dit d'elle ────────────────────────────────────────────────────────────


def _sortie(*commande):
    return subprocess.run(commande, capture_output=True, text=True, errors="replace", timeout=15, stdin=subprocess.DEVNULL).stdout.strip()


def _registre(cle, valeur, racine="HKEY_LOCAL_MACHINE"):
    import winreg

    with winreg.OpenKey(getattr(winreg, racine), cle) as ouverte:
        return str(winreg.QueryValueEx(ouverte, valeur)[0]).strip()


class MacOS:
    famille = "macos"
    APPLIS = {"Chrome": "Google Chrome", "Chromium": "Chromium", "Edge": "Microsoft Edge", "Firefox": "Firefox", "Safari": "Safari", "Brave": "Brave Browser"}

    def systeme(self):
        return f"macOS {platform.mac_ver()[0]}"

    def processeur(self):
        return _sortie("/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string")

    def memoire(self):
        return int(_sortie("/usr/sbin/sysctl", "-n", "hw.memsize"))

    def carte(self):
        vues = json.loads(_sortie("/usr/sbin/system_profiler", "SPDisplaysDataType", "-json"))["SPDisplaysDataType"]
        return ", ".join(v.get("sppci_model") or v["_name"] for v in vues)

    def navigateurs(self):
        return [nom for nom, app in self.APPLIS.items() if any(os.path.isdir(f"{d}/{app}.app") for d in ("/Applications", os.path.expanduser("~/Applications")))]


class Windows:
    famille = "windows"
    PROGRAMMES = {"Chrome": "chrome.exe", "Edge": "msedge.exe", "Firefox": "firefox.exe", "Brave": "brave.exe"}
    CARTES = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"

    def systeme(self):
        return f"Windows {11 if sys.getwindowsversion().build >= 22000 else platform.release()}"  # Windows 11 se dit encore « 10 »

    def processeur(self):
        return _registre(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString")

    def memoire(self):
        champs = ("total", "libre", "total_fichier", "libre_fichier", "total_virtuel", "libre_virtuel", "etendu")

        class Etat(ctypes.Structure):
            _fields_ = [("longueur", ctypes.c_ulong), ("charge", ctypes.c_ulong), *((c, ctypes.c_ulonglong) for c in champs)]

        vu = Etat(longueur=ctypes.sizeof(Etat))
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(vu)):
            raise OSError("mémoire inconnue")
        return vu.total

    def carte(self):
        vues = []
        for n in range(10):
            with contextlib.suppress(OSError):
                vues.append(_registre(rf"{self.CARTES}\{n:04d}", "DriverDesc"))
        return ", ".join(dict.fromkeys(vues))

    def navigateurs(self):
        def present(programme):
            for racine in ("HKEY_LOCAL_MACHINE", "HKEY_CURRENT_USER"):
                with contextlib.suppress(OSError):
                    return bool(_registre(rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{programme}", "", racine))
            return False

        return [nom for nom, programme in self.PROGRAMMES.items() if present(programme)]


class Linux:
    famille = "linux"
    PROGRAMMES = {"Chrome": ("google-chrome", "google-chrome-stable"), "Chromium": ("chromium", "chromium-browser"), "Edge": ("microsoft-edge",),
                  "Firefox": ("firefox", "firefox-esr"), "Brave": ("brave-browser",)}  # fmt: skip

    def systeme(self):
        with open("/etc/os-release", encoding="utf-8") as f:
            return re.search(r'^PRETTY_NAME="?([^"\n]+)', f.read(), re.M)[1]

    def processeur(self):
        with open("/proc/cpuinfo", encoding="utf-8") as f:
            return re.search(r"^model name\s*:\s*(.+)", f.read(), re.M)[1]

    def memoire(self):
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")

    def carte(self):
        if not shutil.which("lspci"):
            return "présente, modèle inconnu" if glob.glob("/dev/dri/renderD*") else ""
        return ", ".join(re.findall(r"(?:VGA compatible|3D|Display) controller: (.+)", _sortie("lspci")))

    def navigateurs(self):
        return [nom for nom, noms in self.PROGRAMMES.items() if any(map(shutil.which, noms))]


def infos():
    """Ce qui ne se lit pas est laissé vide : une machine inattendue se jumelle quand même."""
    ici = {"Darwin": MacOS, "Windows": Windows}.get(platform.system(), Linux)()
    dit = {"nom": platform.node().split(".")[0], "famille": ici.famille, "coeurs": os.cpu_count()}
    for cle, vide in (("systeme", platform.system()), ("processeur", platform.machine()), ("memoire", None), ("carte", ""), ("navigateurs", [])):
        try:
            dit[cle] = getattr(ici, cle)() or vide
        except Exception:  # noqa: BLE001  un registre, un programme ou un fichier qui n'est pas là
            dit[cle] = vide
    return dit


def montrer(dit):
    go = f"{dit['memoire'] / (1 << 30):.0f} Go" if dit["memoire"] else "inconnue"
    for nom, valeur in (("Nom", dit["nom"]), ("Système", dit["systeme"]), ("Processeur", f"{dit['processeur']} ({dit['coeurs']} cœurs)"), ("Mémoire", go),
                        ("Carte graphique", dit["carte"] or "aucune vue"), ("Navigateurs", ", ".join(dit["navigateurs"]) or "aucun vu")):  # fmt: skip
        dire(f"  {nom:<16} {valeur}")


# ── Parler à Atboard ───────────────────────────────────────────────────────────────────────────


class SansDetour(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args, **_options):  # suivre un renvoi porterait le jeton à une autre adresse
        return None


def _ouvreur():
    sur = ssl.create_default_context()
    if not sur.cert_store_stats()["x509_ca"] and os.path.exists("/etc/ssl/cert.pem"):  # le Python de python.org n'a pas d'autorités sur un Mac neuf
        sur.load_verify_locations("/etc/ssl/cert.pem")
    return urllib.request.build_opener(SansDetour, urllib.request.HTTPSHandler(context=sur))


def appeler(adresse, geste, demande, jeton="", delai=REPONSE):
    """La réponse du service. Refus : il a dit non. OSError : il n'a pas répondu, ou ce n'est pas lui."""
    entetes = {"Content-Type": "application/json", "User-Agent": "atboard-compagnon", **({"Authorization": f"Bearer {jeton}"} if jeton else {})}
    requete = urllib.request.Request(f"{adresse}/__machine/{geste}", json.dumps(demande).encode(), entetes, method="POST")
    try:
        with _ouvreur().open(requete, timeout=delai) as reponse:
            return _lu(reponse)
    except http.client.HTTPException as exc:
        raise OSError("réponse coupée") from exc
    except urllib.error.HTTPError as exc:
        with exc:
            try:
                dit = _lu(exc)
            except OSError:
                dit = {}
        if dit.get("raison"):
            raise Refus(str(dit["raison"]), net(dit.get("erreur"))) from None
        if exc.code in (403, 404) and dit:  # le service lui-même, qui ne connaît pas cette adresse
            raise OSError("le jumelage y est éteint") from None
        raise OSError("cette machine n'est pas sur un réseau d'où la page s'ouvre (le réseau privé est-il connecté ?)" if exc.code == 403 else f"réponse {exc.code}") from None


def _lu(reponse):
    try:
        dit = json.loads(reponse.read(OCTETS))
    except (ValueError, http.client.HTTPException):
        dit = None
    if not isinstance(dit, dict):
        raise OSError("ce n'est pas Atboard qui répond")
    return dit


def _a_cote(faire):
    """Ce que rend cet appel, fait dans un fil à part : Windows ne coupe pas une attente du réseau, et Ctrl+C doit arrêter tout de suite."""
    rendu = []

    def appel():
        try:
            rendu.append((faire(), None))
        except BaseException as exc:  # noqa: BLE001  rendue à qui attend
            rendu.append((None, exc))

    fil = threading.Thread(target=appel, daemon=True)
    fil.start()
    while fil.is_alive():
        fil.join(0.2)
    vu, erreur = rendu[0]
    if erreur:
        raise erreur
    return vu


# ── Ce qui est gardé ici ───────────────────────────────────────────────────────────────────────


def lire():
    try:
        with open(GARDE, encoding="utf-8") as f:
            garde = json.load(f)
        return garde if ADRESSE.fullmatch(garde["adresse"]) and isinstance(garde["jeton"], str) else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def garder(garde):
    """À ce compte seul, dès sa création (sous Windows, le dossier personnel l'est déjà)."""
    os.makedirs(DOSSIER, mode=0o700, exist_ok=True)
    with contextlib.suppress(FileNotFoundError):
        os.unlink(GARDE + ".neuf")
    with open(os.open(GARDE + ".neuf", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        json.dump(garde, f)
    os.replace(GARDE + ".neuf", GARDE)


def oublier(pourquoi):
    noter(pourquoi)
    with contextlib.suppress(FileNotFoundError):
        os.unlink(GARDE)


# ── Les gestes ─────────────────────────────────────────────────────────────────────────────────


def _empreinte(texte):
    return hashlib.sha256(texte.encode()).hexdigest()


def nombre(jeton):
    """Le même calcul que celui d'Atboard (registre.py) : il ne l'envoie pas, chacun le trouve de son côté."""
    n = int(_empreinte(f"atboard:{_empreinte(jeton)}"), 16) % 1_000_000
    return f"{n // 1000:03d} {n % 1000:03d}"


def _duree(secondes):
    return "jusqu'à ce que tu la retires" if secondes is None else f"pour {secondes // 86400} jours" if secondes > 86400 else f"pour {max(1, secondes // 3600)} h"


def jumeler(adresse, code):
    adresse = adresse.rstrip("/")
    if not ADRESSE.fullmatch(adresse):
        dire("L'adresse d'Atboard commence par https:// et ne dit que son nom.")
        return 2
    if garde := lire():
        dire(f"Cette machine est déjà jumelée avec {garde['adresse']}. Pour en changer : « {sys.argv[0]} quitter », puis recommence.")
        return 1
    dit = infos()
    dire(f"\nAtboard, à {adresse}, saura de cette machine :\n")
    montrer(dit)
    dire("\nAucun agent ne peut rien y exécuter avec cette version. Ctrl+C arrête tout, à tout moment.\n")
    try:
        oui = input("Jumeler cette machine ? [o/N] ").strip().lower() in ("o", "oui", "y", "yes")
    except EOFError:
        oui = False
    if not oui:
        dire("Rien n'est parti.")
        return 1
    jeton = secrets.token_urlsafe(32)
    try:
        duree = appeler(adresse, "jumeler", {"code": code, "empreinte": _empreinte(jeton), "infos": dit}).get("duree")
    except (Refus, OSError) as exc:
        dire(f"Pas jumelée : {_pourquoi(exc)}.")
        return 1
    duree = duree if type(duree) is int and duree > 0 else None
    garder({"adresse": adresse, "jeton": jeton, "duree": duree, "fin": None})
    noter(f"code rendu à {adresse}")
    dire(f"\nDans la page, vérifie que ce nombre est le même, puis « Confirmer » :\n\n    {nombre(jeton)}\n")
    return tenir(dit)


def _pourquoi(exc):
    vu = getattr(exc, "reason", None) or exc  # urllib range la vraie erreur dans `reason`
    return net(vu.strerror if isinstance(vu, OSError) and vu.strerror else vu) or type(vu).__name__


def _reprendre():
    return f"{os.path.basename(sys.executable) or 'python3'} {sys.argv[0]}"


def tenir(dit=None):
    """Donne des nouvelles jusqu'à ce que ce soit fini. Une veille, une coupure ou un redémarrage du serveur : il réessaie, de plus en plus
    lentement."""
    garde = lire()
    if not garde:
        dire("Cette machine n'est pas jumelée. Dans la page : « Réglages », « Machines », « Jumeler ».")
        return 1
    dit, tour, marque, etat, attente = dit or infos(), secrets.token_hex(8), "", "", 1
    try:
        while True:
            if garde["fin"] and time.time() >= garde["fin"]:  # comptée ici aussi : aucun serveur ne l'allonge
                return _finie("sa durée est passée")
            try:
                nouvelles = {"tour": tour, "marque": marque, "infos": dit, "accepte": CAPACITES, "en_cours": [], "arret": False}
                vu = _a_cote(lambda nouvelles=nouvelles: appeler(garde["adresse"], "vivre", nouvelles, garde["jeton"]))
            except Refus as exc:
                return _finie(str(exc))
            except OSError as exc:
                if attente == 1:
                    dire(f"Atboard ne répond pas ({_pourquoi(exc)}). Nouvel essai tout seul.")
                time.sleep(attente * random.uniform(0.8, 1.2))
                attente, etat = min(REPRISE, attente * 2), ""
                continue
            attente, marque = 1, str(vu.get("marque") or "")
            if vu.get("etat") == "finie":
                return _finie(net(vu.get("dit") or "retirée"))
            if vu.get("etat") == "jumelee" and etat != "jumelee":
                if garde["duree"] and not garde["fin"]:
                    garde["fin"] = time.time() + garde["duree"]
                    garder(garde)
                noter(f"en ligne avec {garde['adresse']}")
                dire(f"Jumelée avec {garde['adresse']}, {_duree(garde['duree'])}. Rien ne tourne ici.\nLaisse cette fenêtre ouverte ; Ctrl+C arrête tout.")
            etat = vu.get("etat")
    except KeyboardInterrupt:
        with contextlib.suppress(Refus, OSError, KeyboardInterrupt):
            appeler(garde["adresse"], "vivre", {"tour": tour, "arret": True}, garde["jeton"], delai=5)
        noter("arrêtée ici")
        dire(f"\nArrêtée. Elle reste jumelée.\n  Reprendre : {_reprendre()}\n  La retirer : {_reprendre()} quitter")
        return 0


def _finie(pourquoi):
    oublier(f"fin : {pourquoi}")
    dire(f"Cette machine n'est plus jumelée : {pourquoi}.")
    return 0


def quitter():
    garde = lire()
    if not garde:
        dire("Cette machine n'est pas jumelée.")
        return 0
    try:
        appeler(garde["adresse"], "quitter", {}, garde["jeton"], delai=15)
        suite = "Atboard le sait."
    except (Refus, OSError) as exc:
        suite = f"Atboard n'a pas pu être prévenu ({_pourquoi(exc)}) : retire-la aussi dans la page."
    oublier("fin : quittée d'ici")
    dire(f"Cette machine n'est plus jumelée : son jeton est effacé. {suite}")
    return 0


def main(argv):
    for flux in (sys.stdout, sys.stderr):
        with contextlib.suppress(AttributeError, ValueError):
            flux.reconfigure(errors="replace")  # une console Windows n'a pas tous les signes
    for nom in ("SIGTERM", "SIGHUP"):  # fermer la fenêtre arrête comme Ctrl+C
        if hasattr(signal, nom):
            signal.signal(getattr(signal, nom), signal.default_int_handler)
    try:
        if argv == ["infos"]:
            montrer(infos())
            return 0
        if argv == ["quitter"]:
            return quitter()
        if len(argv) == 3 and argv[0] == "jumeler":
            return jumeler(*argv[1:])
        if not argv:
            return tenir()
    except KeyboardInterrupt:
        dire("\nArrêté.")
        return 1
    dire(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
