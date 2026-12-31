"""Le journal technique d'une livraison : ses étapes, et ce qu'écrivent les commandes du module qui la mène. La page le suit pendant qu'il s'écrit,
puis le relit après coup ; au propriétaire seul (versions/revenir.py).

    from atboard.livraison import journal

    journal.etape(livraison["id"], "Construction")                         une étape commence
    code = journal.suivre(livraison["id"], ["make", "test"], cwd=dossier)     lance une commande, et note ce qu'elle écrit à mesure ; rend son code
    journal.ecrire(livraison["id"], "12 fichiers copiés")                  une ligne à toi

Un fichier par livraison, à côté du registre et hors du dépôt : `livraisons/<id>.jsonl`, dossier en 0700 et fichiers en 0600. Trop long, il perd son
milieu, jamais ses étapes, ni son début, ni sa fin, où se lit un échec ; les plus vieux s'effacent.

Ce qui s'y écrit n'est pas sûr : une commande écrit ce qu'elle veut. Rien n'en est exécuté ni interprété, les caractères de commande d'un terminal s'en vont,
et ce qui ressemble à un secret est masqué AVANT d'être écrit (socle/secret.py). Ce masque ne suffit pas : il ne reconnaît que des formes connues.

Un journal ne fait jamais échouer une livraison : ce qui n'a pas pu s'écrire est dit au journal du programme, et le travail continue."""

import codecs
import contextlib
import glob
import json
import os
import re
import signal
import subprocess
import threading
import time

from atboard.socle import commun, reglages, secret

GARDES = 50  # journaux gardés
OCTETS, DEBUT, FIN = 600_000, 100_000, 300_000  # au-delà du premier, il ne reste que son début, sa fin et ses étapes
ETAPES = 200  # étapes gardées dans la partie retirée
LIGNE, TITRE, BLOC = 2000, 120, 8000  # caractères d'une ligne, d'un titre d'étape, d'un morceau
ID = re.compile(r"[0-9a-f]{7,12}-\d{1,15}(?:-r)?")  # registre.ident
_COMMANDES = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)?|[@-_])")  # couleurs, curseur, titre de fenêtre
_INVISIBLES = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]")  # dont ceux qui retournent le sens de lecture


def dossier():
    return reglages.LIVRAISONS.removesuffix(".json") if reglages.LIVRAISONS else ""


def _fichier(ident):
    """Son chemin ; vide : pas de registre ici, ou ce nom n'est pas celui d'une livraison."""
    return f"{dossier()}/{ident}.jsonl" if reglages.LIVRAISONS and isinstance(ident, str) and ID.fullmatch(ident) else ""


def ecrit_le(ident):
    """L'heure de sa dernière ligne ; 0 : rien n'est écrit."""
    try:
        return os.stat(_fichier(ident)).st_mtime
    except OSError:
        return 0


# ── Écrire ─────────────────────────────────────────────────────────────────────────────────────


def etape(ident, titre):
    """Une étape commence. Faux si elle n'a pas pu s'écrire."""
    return _ajouter(ident, [{"t": int(time.time()), "etape": commun.court(" ".join(_propre(secret.Masque()(str(titre)) or "").split()), TITRE) or "Étape"}])


def ecrire(ident, texte):
    """Une ligne, ou plusieurs. Faux si elles n'ont pas pu s'écrire."""
    flux = _Flux(ident)
    flux.recevoir(f"{texte}\n".encode(errors="replace"))
    return flux.finir()


def suivre(ident, commande, titre="", timeout=None, **options):
    """Lance une commande, sans rien à lui donner à lire, et note ce qu'elle écrit à mesure, erreurs comprises ; rend son code de sortie.

    `titre` ouvre d'abord une étape ; `options` : celles de `subprocess.Popen` (`cwd`, `env`…). Comme `subprocess.run`, lève `OSError` si elle ne part pas, et
    `subprocess.TimeoutExpired` si elle n'a pas fini en `timeout` secondes : elle est alors arrêtée, avec ce qu'elle a lancé."""
    if titre:
        etape(ident, titre)
    enfant = subprocess.Popen(commande, **{**options, "stdin": subprocess.DEVNULL, "stdout": subprocess.PIPE, "stderr": subprocess.STDOUT, "start_new_session": True, "text": False})
    flux = _Flux(ident, options.get("env"))
    fil = threading.Thread(target=_copier, args=(enfant.stdout, flux), daemon=True)
    fil.start()
    try:
        code = enfant.wait(timeout)
    except BaseException:
        with contextlib.suppress(OSError):
            os.killpg(enfant.pid, signal.SIGKILL)
        enfant.wait()
        fil.join(5)
        _ajouter(ident, [{"t": int(time.time()), "texte": "arrêtée avant la fin"}])
        raise
    fil.join(5)  # un programme resté en arrière-plan peut garder la sortie ouverte : on ne l'attend pas
    if code:
        _ajouter(ident, [{"t": int(time.time()), "texte": f"code de sortie : {code}"}])
    return code


def copier(ident, entree, sortie):
    """Ce qui arrive d'un autre programme, noté à mesure et rendu tel quel à qui le lit."""
    flux = _Flux(ident)
    while octets := entree.read1(65536):
        flux.recevoir(octets)
        sortie.write(octets)
        sortie.flush()
    return flux.finir()


def _copier(tuyau, flux):
    with contextlib.suppress(OSError, ValueError), tuyau:
        while octets := os.read(tuyau.fileno(), 65536):
            flux.recevoir(octets)
    flux.finir()


def _propre(ligne):
    return _INVISIBLES.sub("", _COMMANDES.sub("", ligne)).rstrip()


class _Flux:
    """Ce qu'écrit un programme, morceau par morceau : seules des lignes entières se notent, un secret coupé en deux passerait."""

    def __init__(self, ident, environ=None):
        self.ident, self.ecrit = ident, True
        self._lire, self._masque, self._reste = codecs.getincrementaldecoder("utf-8")("replace"), secret.Masque({**os.environ, **(environ or {})}), ""
        self._saute = False  # la suite d'une ligne démesurée, déjà coupée : elle s'en va jusqu'au prochain retour à la ligne

    def recevoir(self, octets):
        *lignes, self._reste = (self._reste + self._lire.decode(octets)).replace("\r\n", "\n").split("\n")
        if self._saute and lignes:
            del lignes[0]
            self._saute = False
        if self._saute:
            self._reste = ""
        elif len(self._reste) > secret.LIGNE:
            lignes, self._reste, self._saute = [*lignes, self._reste], "", True
        self._noter(lignes)

    def finir(self):
        reste, self._reste = self._reste, ""
        self._noter([reste] if reste else [])
        return self.ecrit

    def _noter(self, lignes):
        gardees, morceaux = [], []
        for ligne in lignes:  # « 10 %\r20 %\r » : une barre qui avance se récrit sur elle-même, seul son dernier état compte
            dite = self._masque(_propre(ligne.rstrip("\r").rpartition("\r")[2]))
            if dite is not None:
                gardees.append(dite if len(dite) <= LIGNE else f"{dite[:LIGNE]} […]")
        while gardees:
            n = pris = 0
            while n < len(gardees) and (not n or pris + len(gardees[n]) < BLOC):
                pris += len(gardees[n]) + 1
                n += 1
            morceaux.append({"t": int(time.time()), "texte": "\n".join(gardees[:n])})
            del gardees[:n]
        if morceaux:
            self.ecrit = _ajouter(self.ident, morceaux) and self.ecrit


def _ajouter(ident, entrees):
    chemin = _fichier(ident)
    if not chemin:
        return False
    try:
        os.makedirs(dossier(), mode=0o700, exist_ok=True)
        with commun.verrou(dossier()):
            if not os.path.exists(chemin):
                for vieux in sorted(glob.glob(f"{glob.escape(dossier())}/*.jsonl"), key=os.path.getmtime)[: -(GARDES - 1)]:
                    os.unlink(vieux)
                _poser(chemin, 1, [])
            with open(os.open(chemin, os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW), "a", encoding="utf-8") as f:
                f.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in entrees)
            if os.path.getsize(chemin) > OCTETS:
                _resserrer(chemin)
        return True
    except (OSError, ValueError) as exc:
        commun.dire(f"journal d'une livraison : {type(exc).__name__} : {str(exc)[:200]}")
        return False


def _poser(chemin, tour, lignes):
    """`tour` : combien de fois ce journal a été resserré. Qui le suit apprend ainsi que ce qu'il avait compté ne vaut plus."""
    commun.ecrire(chemin, "".join([json.dumps({"tour": tour}) + "\n", *lignes]), mode=0o600)


def _resserrer(chemin):
    """Son début, sa fin, et entre les deux ses étapes : le reste s'en va, et sa place le dit."""
    with open(chemin, encoding="utf-8") as f:
        tete, *lignes = f.readlines()
    lues, poids = [json.loads(x) for x in lignes], [len(x.encode()) for x in lignes]
    debut = fin = octets = 0
    while debut < len(lignes) and "coupe" not in lues[debut] and octets + poids[debut] <= DEBUT:
        octets += poids[debut]
        debut += 1
    octets = 0
    while debut + fin < len(lignes) and octets + poids[-1 - fin] <= FIN:
        octets += poids[-1 - fin]
        fin += 1
    au_milieu = range(debut, len(lignes) - fin)
    etapes = [i for i in au_milieu if "etape" in lues[i]][-ETAPES:]
    coupe = sum(lues[i].get("coupe") or len((lues[i].get("texte") or "").encode()) for i in au_milieu)
    marque = json.dumps({"t": int(time.time()), "coupe": coupe}) + "\n"
    _poser(chemin, json.loads(tete)["tour"] + 1, [*lignes[:debut], marque, *(lignes[i] for i in etapes), *lignes[len(lignes) - fin :]])


# ── Lire ───────────────────────────────────────────────────────────────────────────────────────


def lire(ident, tour=0, depuis=0):
    """{tour, depuis, entier, entrees} : ce qui s'est écrit depuis cet endroit de ce tour-là, et où reprendre ; `entier` : tout depuis le début.
    None : cette livraison n'a pas de journal. Une entrée : {t, etape}, {t, texte} ou {t, coupe : octets retirés}."""
    try:
        with open(_fichier(ident) or os.devnull, "rb") as f:
            entete = f.readline()
            ici, apres = json.loads(entete)["tour"], len(entete)
            entier = tour != ici or not apres <= depuis <= os.fstat(f.fileno()).st_size
            f.seek(apres if entier else depuis)
            octets = f.read()
    except (OSError, ValueError, KeyError, TypeError):
        return None
    octets = octets[: octets.rfind(b"\n") + 1]  # une ligne en train de s'écrire attend son tour
    entrees = []
    for ligne in octets.splitlines():
        with contextlib.suppress(ValueError):
            entrees.append(json.loads(ligne))
    return {"tour": ici, "depuis": (apres if entier else depuis) + len(octets), "entier": entier, "entrees": entrees}
