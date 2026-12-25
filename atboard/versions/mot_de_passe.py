"""Le mot de passe de la page (accès « proprietaire ») : le choisir, le vérifier, tenir les sessions qu'il ouvre.

UN mot de passe par installation, choisi sur la machine par `atboard acces` ; qui l'a est le propriétaire. Rien n'en est
gardé que son empreinte :

    reglages.ACCES_FICHIER    {"algo": "scrypt", "n", "r", "p", "sel", "empreinte", "marque", "cree"}       0600
    reglages.ACCES_SESSIONS   {"marque", "sessions": {sha256 du jeton: l'heure de sa fin}}                   0600

Une session est un jeton tiré au hasard, que seul le navigateur garde (cookie `reglages.TEMOIN_SESSION`) : ici, son
empreinte et sa fin. Lire ces deux fichiers ne donne donc ni le mot de passe, ni une session. Chaque session porte la
`marque` du mot de passe qui l'a ouverte : en choisir un autre les ferme toutes à l'instant, sans rien avoir à effacer.
"""

import contextlib
import getpass
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import tempfile
import threading
import time
import unicodedata

from atboard.socle import commun, reglages

LONGUEUR_MIN, LONGUEUR_MAX = 12, 1024
# Ce que coûte une empreinte (hashlib.scrypt) : 32 Mio et une fraction de seconde, par essai. Ces paramètres sont écrits
# avec elle : les changer ici ne défait pas un mot de passe déjà choisi.
COUT = {"n": 1 << 15, "r": 8, "p": 3}
MEMOIRE_MAX = 256 << 20  # au-delà, le fichier ne vient pas d'ici : il ne se lit pas
DUREE = reglages.ACCES_JOURS * 86400  # une session, en secondes
SESSIONS_MAX = 50  # les dernières ouvertes
JETON_RE = re.compile(r"^[A-Za-z0-9_-]{43}$")  # secrets.token_urlsafe(32)
# Les essais : rien aux premiers échecs (une faute de frappe), puis 2 s, 4 s, 8 s… un quart d'heure au plus. Des échecs
# vieux d'une heure sont oubliés. Dans ce processus : le service ne connaît pas l'appareil qui demande (nginx le joint par
# une socket), et le redémarrer remet le compte à zéro.
ESSAIS_LIBRES, ATTENTE, ATTENTE_MAX, OUBLI = 3, 2, 900, 3600


class Refus(ValueError):
    """Pourquoi ce mot de passe ne se garde pas : une phrase."""


# ── Les deux fichiers ──────────────────────────────────────────────────────────────────────────

_lus = {}  # chemin → (ce qui identifie le fichier lu, ce qu'il disait)


def _lire(chemin):
    """Ce que dit un de ces fichiers ({} : absent ou illisible), relu seulement quand il a changé : chaque requête le demande."""
    try:
        st = os.stat(chemin)
    except OSError:
        _lus.pop(chemin, None)
        return {}
    signature = (st.st_mtime_ns, st.st_size, st.st_ino)
    garde = _lus.get(chemin)
    if not garde or garde[0] != signature:
        garde = _lus[chemin] = (signature, commun.lire_json(chemin))
    return garde[1]


def _ecrire(chemin, contenu):
    """Remplace ce fichier d'un seul geste. Lisible de son seul propriétaire dès sa création, pas après coup."""
    dossier = os.path.dirname(chemin)
    os.makedirs(dossier, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=dossier, prefix=os.path.basename(chemin) + ".", suffix=".tmp")  # 0600
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(contenu, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, chemin)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(tmp)
        _lus.pop(chemin, None)  # relu à coup sûr : deux écritures dans le même instant auraient la même date


# ── Le mot de passe ────────────────────────────────────────────────────────────────────────────


def empreinte(mot, sel, n, r, p):
    """L'empreinte scrypt d'un mot de passe. NFKC : le même mot saisi sur un autre clavier donne la même."""
    clair = unicodedata.normalize("NFKC", mot).encode()
    return hashlib.scrypt(clair, salt=sel, n=n, r=r, p=p, dklen=32, maxmem=128 * r * (n + p + 2) + (1 << 20))


def lire():
    """Ce qui est gardé du mot de passe ({n, r, p, sel, empreinte, marque}), ou None : aucun n'est choisi, ou le fichier ne
    se lit pas. Dans les deux cas personne n'entre."""
    ecrit = _lire(reglages.ACCES_FICHIER)
    try:
        n, r, p, marque = (ecrit[cle] for cle in ("n", "r", "p", "marque"))
        sel, attendue = bytes.fromhex(ecrit["sel"]), bytes.fromhex(ecrit["empreinte"])
    except (KeyError, TypeError, ValueError):
        return None
    sain = (ecrit.get("algo") == "scrypt" and all(type(x) is int for x in (n, r, p)) and 1 << 10 <= n <= 1 << 20 and n & (n - 1) == 0
            and 1 <= r <= 32 and 1 <= p <= 16 and 128 * r * n <= MEMOIRE_MAX and len(sel) >= 16 and len(attendue) == 32
            and isinstance(marque, str) and bool(marque))  # fmt: skip
    return {"n": n, "r": r, "p": p, "sel": sel, "empreinte": attendue, "marque": marque} if sain else None


def choisi():
    return lire() is not None


def juste(mot, garde):
    """Est-ce le mot de passe dont on garde l'empreinte ? En temps constant : la comparaison ne dit pas où elles diffèrent."""
    if not isinstance(mot, str) or len(mot) > 4 * LONGUEUR_MAX:  # la même borne qu'au choix, avant d'être normalisé
        return False
    return hmac.compare_digest(empreinte(mot, garde["sel"], garde["n"], garde["r"], garde["p"]), garde["empreinte"])


def enregistrer(mot):
    """Garde l'empreinte de ce mot de passe à la place de l'ancienne, et ferme toutes les sessions. `Refus` s'il ne convient pas."""
    mot = unicodedata.normalize("NFKC", mot)
    if len(mot) < LONGUEUR_MIN:
        raise Refus(f"{LONGUEUR_MIN} caractères au moins")
    if len(mot) > LONGUEUR_MAX:
        raise Refus(f"{LONGUEUR_MAX} caractères au plus")
    if any(unicodedata.category(c) == "Cc" for c in mot):  # il ne se saisirait pas dans la page
        raise Refus("pas de tabulation ni d'autre caractère de contrôle")
    sel = secrets.token_bytes(16)
    _ecrire(reglages.ACCES_FICHIER, {"algo": "scrypt", **COUT, "sel": sel.hex(), "empreinte": empreinte(mot, sel, **COUT).hex(),
                                     "marque": secrets.token_hex(16), "cree": commun.now_iso()})  # fmt: skip
    try:  # la marque neuve les a déjà fermées : il ne reste qu'à retirer leurs empreintes
        fermer_toutes()
    except OSError as exc:
        commun.dire(f"{reglages.ACCES_SESSIONS} : {exc.strerror or type(exc).__name__}")


# ── Les sessions ───────────────────────────────────────────────────────────────────────────────

_verrou = threading.Lock()  # lire, changer, réécrire les sessions : un seul à la fois dans ce processus


def _sha(jeton):
    return hashlib.sha256(jeton.encode()).hexdigest()


def _sessions(garde):
    """{empreinte du jeton: fin} des sessions qu'a ouvertes CE mot de passe, celles qui sont finies comprises."""
    ecrit = _lire(reglages.ACCES_SESSIONS)
    sessions = ecrit.get("sessions")
    if not garde or ecrit.get("marque") != garde["marque"] or not isinstance(sessions, dict):
        return {}
    return {cle: fin for cle, fin in sessions.items() if isinstance(fin, (int, float)) and not isinstance(fin, bool)}


def session_valide(jeton):
    """Ce jeton est-il celui d'une session ouverte, par le mot de passe d'aujourd'hui, et pas encore finie ?"""
    if not isinstance(jeton, str) or not JETON_RE.match(jeton):
        return False
    cherche, maintenant, trouve = _sha(jeton).encode(), time.time(), False
    for connue, fin in _sessions(lire()).items():
        trouve |= hmac.compare_digest(connue.encode(), cherche) and fin > maintenant
    return trouve


def ouvrir_session(marque):
    """Le jeton d'une session neuve, ou None si le mot de passe a changé depuis qu'il a été vérifié (`marque`). Son
    empreinte et sa fin sont gardées ; les sessions finies sont retirées, les plus anciennes au-delà de SESSIONS_MAX."""
    jeton = secrets.token_urlsafe(32)
    with _verrou:
        garde = lire()
        if not garde or garde["marque"] != marque:
            return None
        maintenant = time.time()
        sessions = {cle: fin for cle, fin in _sessions(garde).items() if fin > maintenant}
        sessions[_sha(jeton)] = int(maintenant) + DUREE
        gardees = dict(sorted(sessions.items(), key=lambda s: s[1])[-SESSIONS_MAX:])
        _ecrire(reglages.ACCES_SESSIONS, {"marque": marque, "sessions": gardees})
    return jeton


def fermer_session(jeton):
    """Se déconnecter : cette session n'ouvre plus rien. Les finies partent avec elle."""
    if not isinstance(jeton, str) or not JETON_RE.match(jeton):
        return
    with _verrou:
        garde = lire()
        ouvertes, maintenant = _sessions(garde), time.time()
        restent = {cle: fin for cle, fin in ouvertes.items() if fin > maintenant and cle != _sha(jeton)}
        if restent != ouvertes:
            _ecrire(reglages.ACCES_SESSIONS, {"marque": garde["marque"], "sessions": restent})


def fermer_toutes():
    garde = lire()
    with _verrou:
        _ecrire(reglages.ACCES_SESSIONS, {"marque": garde["marque"] if garde else "", "sessions": {}})


def temoin(jeton):
    """Le cookie qui confie ce jeton au navigateur. `__Host-` : il le refuse hors HTTPS, avec un domaine ou un autre chemin ;
    HttpOnly : aucun script ne le lit ; pas de `Domain` : il ne vaut que pour l'hôte de la page."""
    return f"{reglages.TEMOIN_SESSION}={jeton}; Path=/; Max-Age={DUREE}; Secure; HttpOnly; SameSite=Lax"


def temoin_efface():
    return f"{reglages.TEMOIN_SESSION}=; Path=/; Max-Age=0; Secure; HttpOnly; SameSite=Lax"


# ── Se connecter ───────────────────────────────────────────────────────────────────────────────

_essai = threading.Lock()  # un essai à la fois : chaque empreinte prend 32 Mio, et le compte des échecs reste juste
_frein = {"echecs": 0, "dernier": 0.0, "jusqu_a": 0.0}


def delai(echecs):
    """L'attente qui suit ce nombre d'échecs de suite : elle double à chacun."""
    return 0 if echecs < ESSAIS_LIBRES else min(ATTENTE * 2 ** min(echecs - ESSAIS_LIBRES, 20), ATTENTE_MAX)


def attente():
    """Les secondes qui restent avant qu'un essai soit de nouveau comparé ; 0 : il le serait."""
    return max(0.0, _frein["jusqu_a"] - time.monotonic())


def connecter(mot):
    """(jeton, None) si c'est le mot de passe : une session est ouverte. Sinon (None, raison) : « absent » (aucun n'est
    choisi), « attente » (trop d'échecs : celui-ci n'a pas été comparé, juste ou non), « faux »."""
    with _essai:
        if attente() > 0:
            return None, "attente"
        garde = lire()
        if not garde:
            return None, "absent"
        jeton = ouvrir_session(garde["marque"]) if juste(mot, garde) else None
        maintenant = time.monotonic()
        if jeton:
            _frein.update(echecs=0, jusqu_a=0.0)
            return jeton, None
        echecs = 1 if maintenant - _frein["dernier"] > OUBLI else _frein["echecs"] + 1
        _frein.update(echecs=echecs, dernier=maintenant, jusqu_a=maintenant + delai(echecs))
        return None, "faux"


# ── La commande ────────────────────────────────────────────────────────────────────────────────


def cmd_acces(argv):
    """`atboard acces` : choisit le mot de passe de la page. Deux saisies sur un terminal, sinon une ligne sur l'entrée
    standard. Jamais sur la ligne de commande : elle se lit dans la liste des processus et reste dans l'historique."""
    if argv:
        commun.die(f"usage : {reglages.NOM} acces   (le mot de passe se saisit ; il ne s'écrit pas sur la ligne de commande)")
    if reglages.ACCES_MODE != "proprietaire":
        commun.die("l'accès de cette installation est délégué au serveur du projet ([acces] mode) : il n'y a pas de mot de passe à choisir.", 1)
    try:
        if sys.stdin is not None and sys.stdin.isatty():
            mot = getpass.getpass(f"Mot de passe de la page ({LONGUEUR_MIN} caractères au moins) : ")
            if mot != getpass.getpass("Encore une fois : "):
                commun.die("les deux saisies diffèrent : rien n'a changé.", 1)
        else:
            mot = sys.stdin.readline().rstrip("\r\n") if sys.stdin is not None else ""
    except (EOFError, KeyboardInterrupt):
        commun.die("saisie interrompue : rien n'a changé.", 1)
    except UnicodeDecodeError:
        commun.die("saisie illisible (elle n'est pas en UTF-8) : rien n'a changé.", 1)
    try:
        enregistrer(mot)
    except Refus as exc:
        commun.die(f"{exc} : rien n'a changé.", 1)
    except OSError as exc:
        commun.die(f"{exc.filename or reglages.ACCES_FICHIER} : {exc.strerror or type(exc).__name__}. Rien n'a changé.", 1)
    print(f"Mot de passe choisi. Seule son empreinte est gardée ({reglages.ACCES_FICHIER}) ; les sessions ouvertes sont fermées.")
    print(f"Se connecter : {reglages.ORIGIN}/__vue/connexion")
    return 0
