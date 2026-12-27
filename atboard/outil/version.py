"""L'installation de l'outil en service est-elle celle que décrit main ? La page compare ce qui a été posé à `origin/main`.

L'outil est un dépôt à part. Le dépôt du PROJET, lui, peut porter SON installation : ses réglages, ses modules, et un
installateur qui fixe la version de l'outil à poser. Les réglages disent quels chemins la décrivent (`[outil] chemins`, une
expression régulière sur les chemins du dépôt du projet : `reglages.OUTIL_INSTALLE`). Une fusion qui y touche se met en
service au geste du propriétaire (installer.py). Le reste de main ne se compare pas ici, et ne s'installe jamais par là.
Sans ce réglage, rien n'est suivi : la page n'en dit rien, et rien ici n'interroge git.

Ce qui a été posé se sait par un tampon : le commit du dépôt du projet, l'empreinte de ce qu'il a de suivi. Un installateur
qui pose lui-même la version de l'outil l'écrit dedans (`tamponner`) : un retour à la version d'avant ramène aussi son
tampon. S'il ne le fait pas, `atboard installer` le note à sa place, une fois l'installateur réussi. Le plus récent des deux
fait foi."""

import contextlib
import fcntl
import hashlib
import re
import subprocess
import time

from atboard.socle import cache, commun, depot, reglages

TAMPON = "version.json"  # dans le dossier d'une version de l'outil, écrit par l'installateur qui l'a posée
LANCEMENT = 30  # secondes laissées à l'unité demandée pour prendre son tour
NUMERO = re.compile(r"^(.*?)\s*\(#(\d+)\)$")


def suivie():
    """Le dépôt du projet décrit-il l'installation de l'outil (`[outil] chemins`) ?"""
    return reglages.OUTIL_INSTALLE is not None


def _etat():
    return reglages.STATE + "/installation.json"


def _note():
    return reglages.STATE + "/installation-posee.json"  # le tampon que note `atboard installer`


def empreinte(commit, ou=None):
    """Ce que ce commit du dépôt du projet a de suivi, en 16 caractères ; None si rien n'est suivi, ou si git ne répond pas."""
    if not suivie():
        return None
    arbre = depot.essayer("ls-tree", "-r", "-z", "--full-tree", commit, cwd=ou or reglages.MAIN)
    lignes = [x for x in (arbre or "").split("\0") if reglages.OUTIL_INSTALLE.match(x.partition("\t")[2])]
    return hashlib.sha256("\0".join(lignes).encode()).hexdigest()[:16] if lignes else None


def modifies(ou=None):
    """Les fichiers suivis que ce checkout a modifiés sans les commiter."""
    if not suivie():
        return []
    sortie = depot.essayer("status", "--porcelain", "-z", "--no-renames", "--untracked-files=all", cwd=ou or reglages.MAIN)
    return ["?"] if sortie is None else [x[3:] for x in sortie.split("\0") if reglages.OUTIL_INSTALLE.match(x[3:])]


def _tampon(source):
    commit = (depot.essayer("rev-parse", "HEAD", cwd=source) or "").strip()
    return {"commit": commit, "empreinte": empreinte(commit, source), "modifie": bool(modifies(source)), "t": int(time.time())}


def tamponner(source, dossier):
    """(un installateur, quand il pose une version de l'outil) Écrit dans cette version de quel checkout du dépôt du PROJET
    elle met l'installation en service ; sans `source`, l'arbre principal des réglages. Jamais le dépôt de l'outil : ce
    qui se compare à main, ce sont les chemins suivis du projet."""
    commun.ecrire_json(f"{dossier}/{TAMPON}", _tampon(source or reglages.MAIN))


def noter_posee():
    """(`atboard installer`, après un installateur réussi qui ne tamponne pas) Ce qui est en service vient de l'arbre principal."""
    commun.ecrire_json(_note(), _tampon(reglages.MAIN))


def posee(dossier=None):
    """Le tampon de ce qui est en service : celui de la version posée (par défaut celle que mène le lien `courant`), ou celui
    qu'a noté `atboard installer` ; le plus récent des deux, et la note à égalité (elle ne s'écrit qu'après un installateur
    réussi dont le tampon ne disait pas « à jour »). Vide : posée avant tout tampon, ou à la main."""
    ecrit, note = commun.lire_json(f"{dossier or reglages.INSTALLATION + '/courant'}/{TAMPON}"), commun.lire_json(_note())
    return note if note and (note.get("t") or 0) >= (ecrit.get("t") or 0) else ecrit


def est_celle_de(tampon, voulue):
    return bool(voulue) and tampon.get("empreinte") == voulue and not tampon.get("modifie")


# ── Une installation à la fois, et ce qu'elle est devenue ──────────────────────────────────────


def _verrou():
    return reglages.STATE + "/installation.lock"


@contextlib.contextmanager
def une_a_la_fois():
    with open(_verrou(), "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def occupe():
    """Une installation tient-elle le verrou ? Un processus mort l'a rendu : rien ne reste « en cours » pour toujours."""
    try:
        with open(_verrou()) as f:
            fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    except OSError:
        pass
    return False


def noter(etat, **plus):
    """« demandee », « en_cours », « ok » ou « echec » (avec sa raison)."""
    commun.ecrire_json(_etat(), {"etat": etat, "t": int(time.time()), **plus})


def en_attente(depuis, main):
    """[{numero, titre}] des fusions arrivées dans main depuis ce commit et qui changent l'installation, la plus récente d'abord."""
    if not suivie() or not depot.has_commit(depuis):
        return []
    sortie = depot.essayer("log", "--no-renames", "--name-only", "--format=%x00%s", "-n", "500", f"{depuis}..{main}", cwd=reglages.MAIN)
    out = []
    for bloc in (sortie or "").split("\0")[1:]:
        sujet, *fichiers = bloc.split("\n")
        if any(reglages.OUTIL_INSTALLE.match(f) for f in fichiers):
            m = NUMERO.match(sujet)
            out.append({"numero": int(m[2]) if m else None, "titre": m[1] if m else sujet})
    return out[:6]


def constater():
    """Ce que la page en dit : {etat: a_jour | en_cours | attente | echec | inconnu | non_suivie, commit, date, fusions, raison}.
    Une machine qui peine ne prive pas la page du reste."""
    rien = {"commit": None, "date": None, "fusions": [], "raison": None}
    if not suivie():
        return {"etat": "non_suivie", **rien}
    try:
        return _constater()
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as exc:
        commun.dire(f"version de l'outil : {type(exc).__name__}")
        return {"etat": "inconnu", **rien}


def _constater():
    ici = posee(reglages.OUTIL if reglages.INSTALLE else None)  # la version qui répond, même si le lien a déjà bougé
    vu = {"commit": (ici.get("commit") or "")[:8] or None, "date": ici.get("t"), "fusions": [], "raison": None}
    dernier, tenu = commun.lire_json(_etat()), occupe()
    age = time.time() - (dernier.get("t") or 0)
    if tenu or dernier.get("etat") == "demandee" and age < LANCEMENT:
        return {**vu, "etat": "en_cours"}
    main = (depot.essayer("rev-parse", reglages.ORIGINE, cwd=reglages.MAIN) or "").strip()
    voulue = cache.cached(f"outil:{main}", 3600, lambda: empreinte(main)) if main else None
    if not voulue:
        return {**vu, "etat": "inconnu"}
    if est_celle_de(ici, voulue):
        return {**vu, "etat": "a_jour"}
    vu["fusions"] = cache.cached(f"outil:{vu['commit']}:{main}", 3600, lambda: en_attente(ici.get("commit") or "", main))
    if dernier.get("etat") in ("demandee", "en_cours"):  # plus personne ne tient le verrou
        return {**vu, "etat": "echec", "raison": "l'installation s'est interrompue"}
    if dernier.get("etat") == "echec" and dernier.get("empreinte") in (None, voulue):
        return {**vu, "etat": "echec", "raison": dernier.get("raison")}
    return {**vu, "etat": "attente"}


def a_jour():
    """(l'installateur) Ce qui est posé est-il déjà ce que décrit l'arbre principal ?"""
    return est_celle_de(posee(), empreinte("HEAD"))
