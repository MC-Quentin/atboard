"""Les fichiers joints à un message : rangés hors du dépôt, nommés à l'agent par leur chemin.

Deux places : le dossier d'une tâche, et celui des brouillons (`~`), où attendent ceux d'une tâche pas encore lancée. Le nom
rangé, `<empreinte du contenu>.<sorte>`, est choisi ici ; le nom d'origine n'est jamais un chemin, seulement un texte à montrer.
Rien n'est ouvert ni décompressé."""

import contextlib
import hashlib
import os
import re
import shutil
import tempfile
import time
import unicodedata

from atboard.socle import commun, depot, reglages

BROUILLON = "~"  # aucune tâche ne peut porter ce nom
IMAGES = ("jpg", "png", "webp", "gif")
TEXTES = {"md": "md", "markdown": "md", "csv": "csv", "json": "json", "log": "log"}  # tout autre texte : .txt
JOINTE_RE = re.compile(r"^[0-9a-f]{16}\.(jpg|png|webp|gif|pdf|gz|zip|md|csv|json|log|txt)$")
NOM_RE = re.compile(r"^[A-Za-z0-9_-]{1,100}$")

BLOC = 64 << 10  # lu et écrit par morceaux : le service n'a que 300 Mo
OCTETS_IMAGE, OCTETS_FICHIER = 4 << 20, 25 << 20  # le second : aussi dans nginx, un peu au-dessus
JOINTES_MESSAGE = 4  # images, et autant d'autres fichiers
JOINTES_TACHE, OCTETS_TACHE = 60, 200 << 20
BROUILLON_JOURS = 7
FRAIS = 3600  # un fichier joint à l'instant n'est peut-être pas encore inscrit dans son brouillon
NOMS = "noms.json"  # dans chaque dossier : {nom rangé: nom d'origine}

SORTES = "image, PDF, texte, CSV, JSON, .gz ou .zip seulement"
ANNONCE, ANNONCE_FICHIERS = "Images jointes (ouvre-les avec Read) :", "Fichiers joints (lis-les par leur chemin) :"
LIGNE = r"- \S+(?: \(« [^\n]* », [^()\n]+\))?"
BLOC_JOINTES = re.compile(rf"(?:^|\n+)(?:{re.escape(ANNONCE)}|{re.escape(ANNONCE_FICHIERS)})\n((?:{LIGNE}(?:\n|$))+)\s*$")
UNE_LIGNE = re.compile(r"^- (\S+)(?: \(« (.*) », ([^()]+)\))?$")


def _dossier(place):
    if place == BROUILLON:
        return reglages.BROUILLONS
    return os.path.join(reglages.JOINTES, place) if NOM_RE.match(place or "") else None


def fiches():
    """Le dossier des brouillons eux-mêmes (brouillons.py), à côté de leurs fichiers."""
    return reglages.BROUILLONS + "/fiches"


def _tenus():
    """Les fichiers dont un brouillon a encore besoin : ni le ménage ni la place à faire ne les retirent."""
    with contextlib.suppress(OSError):
        return {n for f in os.listdir(fiches()) if f.endswith(".json") for n in commun.lire_json(f"{fiches()}/{f}").get("fichiers") or []}
    return set()


# ── Reconnaître ────────────────────────────────────────────────────────────────────────────────


def _est_texte(debut):
    if debut[:2] in (b"\xff\xfe", b"\xfe\xff"):  # UTF-16, ce qu'écrit parfois un tableur
        return True
    etranges = debut.translate(None, bytes(c for c in range(256) if c >= 32 or c in b"\t\n\r\f\b\x1b"))
    return b"\0" not in debut and len(etranges) * 100 <= len(debut)


def _sorte(debut, origine=""):
    """La sorte d'un fichier d'après ses premiers octets ; son nom ne départage que les textes. None : refusé."""
    if debut[:3] == b"\xff\xd8\xff":
        return "jpg"
    if debut[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if debut[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if debut[:4] == b"RIFF" and debut[8:12] == b"WEBP":
        return "webp"
    if debut[:5] == b"%PDF-":
        return "pdf"
    if debut[:2] == b"\x1f\x8b":
        return "gz"
    if debut[:4] in (b"PK\x03\x04", b"PK\x05\x06"):  # les documents d'Office en sont : leur nom d'origine le dit
        return "zip"
    return TEXTES.get(origine.rpartition(".")[2].lower(), "txt") if _est_texte(debut) else None


def montrable(nom):
    """Un nom d'origine réduit à ce qui se montre : une ligne, sans dossier, ni caractère invisible, ni guillemet du bloc."""
    nom = "".join(c if unicodedata.category(c)[0] != "C" else " " for c in re.split(r"[/\\]", nom or "")[-1])
    nom = " ".join(re.sub(r"[«»]", '"', nom).split())
    if len(nom) > 100:  # la fin porte l'extension
        nom = f"{nom[:80]}…{nom[-19:]}"
    return nom or "fichier"


def taille_dite(octets):
    if octets < 1 << 20:
        return f"{max(1, round(octets / 1024))} ko"
    return f"{octets / (1 << 20):.1f} Mo".replace(".", ",")


# ── Ranger ─────────────────────────────────────────────────────────────────────────────────────


def _ranges(dossier):
    return sorted((f for f in os.scandir(dossier) if JOINTE_RE.match(f.name)), key=lambda f: f.stat().st_mtime)


def _faire_place(dossier, nom, octets):
    """Les plus anciens partent d'abord : l'agent les a déjà lus, la conversation garde ce qu'il en a dit. Faux : il n'y a pas
    de place, tout le reste est tenu par un brouillon, ou vient d'être joint au sien."""
    autres = [f for f in _ranges(dossier) if f.name != nom]
    tenus = _tenus() if dossier == reglages.BROUILLONS else set()
    nombre, total, libres = len(autres), octets + sum(f.stat().st_size for f in autres), autres
    if dossier == reglages.BROUILLONS:
        libres = [f for f in autres if f.name not in tenus and time.time() - f.stat().st_mtime > FRAIS]
    while nombre >= JOINTES_TACHE or total > OCTETS_TACHE:
        if not libres:
            return False
        vieux = libres.pop(0)
        nombre, total = nombre - 1, total - vieux.stat().st_size
        with contextlib.suppress(OSError):
            os.unlink(vieux.path)
    return True


def _retenir_nom(dossier, nom, origine):
    with commun.verrou(dossier):
        noms = {n: o for n, o in commun.lire_json(f"{dossier}/{NOMS}").items() if os.path.exists(f"{dossier}/{n}")}
        commun.ecrire_json(f"{dossier}/{NOMS}", {**noms, nom: origine})


def joindre(place, flux, octets, origine=""):
    """Range les `octets` que rend `flux.read(n)`. (son nom, None), ou (None, pourquoi il est refusé)."""
    dossier = _dossier(place)
    if not dossier:
        return None, "tâche inconnue"
    if octets <= 0:
        return None, "fichier vide"
    if octets > OCTETS_FICHIER:
        return None, f"{OCTETS_FICHIER >> 20} Mo au plus"
    morceau = flux.read(min(BLOC, octets))
    sorte = _sorte(morceau, origine)
    if not sorte:
        return None, SORTES
    if sorte in IMAGES and octets > OCTETS_IMAGE:
        return None, f"image de {OCTETS_IMAGE >> 20} Mo au plus"
    os.makedirs(dossier, mode=0o700, exist_ok=True)
    fd, provisoire = tempfile.mkstemp(prefix="recu-", dir=dossier)  # 600
    try:
        empreinte, lus = hashlib.sha256(), 0
        with open(fd, "wb") as f:
            while morceau:
                f.write(morceau)
                empreinte.update(morceau)
                lus += len(morceau)
                morceau = flux.read(min(BLOC, octets - lus)) if lus < octets else b""
        if lus != octets:
            return None, "envoi interrompu"
        nom = f"{empreinte.hexdigest()[:16]}.{sorte}"
        if not _faire_place(dossier, nom, octets):
            return None, "les brouillons gardent déjà trop de fichiers"
        os.replace(provisoire, os.path.join(dossier, nom))
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(provisoire)
    if sorte not in IMAGES:
        _retenir_nom(dossier, nom, montrable(origine))
    return nom, None


def origine_de(place, nom):
    return str(commun.lire_json(f"{_dossier(place)}/{NOMS}").get(nom) or nom)


def _en_brouillon(chemin):
    dossier, nom = os.path.split(os.path.realpath(chemin))
    return dossier == os.path.realpath(reglages.BROUILLONS) and bool(JOINTE_RE.match(nom))


def joindre_fichier(place, chemin):
    """Range un fichier de cette machine (`--joindre`) ; un brouillon garde le nom d'origine qu'il avait."""
    nom = os.path.basename(chemin)
    try:
        with open(chemin, "rb") as f:
            return joindre(place, f, os.fstat(f.fileno()).st_size, origine_de(BROUILLON, nom) if _en_brouillon(chemin) else nom)
    except OSError as exc:
        return None, exc.strerror or type(exc).__name__


# ── Relire ─────────────────────────────────────────────────────────────────────────────────────


def ouvrir_jointe(place, nom):
    """(le fichier ouvert, sa sorte, son nom d'origine), ou None. Ceux d'une tâche archivée attendent avec ses échanges (taches/gardes.py)."""
    if not _dossier(place) or not JOINTE_RE.match(nom or ""):
        return None
    for dossier in (_dossier(place), *([f"{reglages.CONTEXTES}/{place}/jointes"] if reglages.CONTEXTES and place != BROUILLON else [])):
        with contextlib.suppress(OSError):
            return open(os.path.join(dossier, nom), "rb"), nom.rpartition(".")[2], str(commun.lire_json(f"{dossier}/{NOMS}").get(nom) or nom)
    return None


def chemins_joints(place, noms):
    """(les chemins de ces fichiers, chacun une fois, None), ou (None, pourquoi)."""
    noms, dossier = list(dict.fromkeys(n for n in noms or [] if isinstance(n, str))), _dossier(place)
    if not dossier or not all(JOINTE_RE.match(n) for n in noms):
        return None, "fichier inconnu"
    images = sum(n.rpartition(".")[2] in IMAGES for n in noms)
    if images > JOINTES_MESSAGE:
        return None, f"{JOINTES_MESSAGE} images au plus par message"
    if len(noms) - images > JOINTES_MESSAGE:
        return None, f"{JOINTES_MESSAGE} fichiers au plus par message"
    for n in noms:
        if not os.path.isfile(os.path.join(dossier, n)):
            dit = "une image" if n.rpartition(".")[2] in IMAGES else f"« {origine_de(place, n)} »"
            return None, f"{dit} n'est plus là : à joindre de nouveau"
    return [os.path.join(dossier, n) for n in noms], None


def rapatrier(tache, noms):
    """Un texte préparé pour une nouvelle tâche part dans celle-ci : ses fichiers, encore en brouillon, la rejoignent. None, ou l'erreur."""
    for nom in noms:
        chemin = os.path.join(reglages.BROUILLONS, str(nom))
        if _en_brouillon(chemin) and not os.path.exists(os.path.join(reglages.JOINTES, tache, nom)) and os.path.isfile(chemin):
            _, err = joindre_fichier(tache, chemin)
            if err:
                return err
    return None


def avec_jointes(place, message, noms):
    """(le message suivi du chemin de ses fichiers, None), ou (None, pourquoi). Aucun fichier : le message tel quel."""
    chemins, err = chemins_joints(place, noms)
    if err or not chemins:
        return (None, err) if err else (message, None)
    lignes, images = [], True
    for chemin in chemins:
        nom = os.path.basename(chemin)
        image = nom.rpartition(".")[2] in IMAGES
        images = images and image
        lignes.append(f"- {chemin}" + ("" if image else f" (« {origine_de(place, nom)} », {taille_dite(os.path.getsize(chemin))})"))
    liste = "\n".join([ANNONCE if images else ANNONCE_FICHIERS, *lignes])
    return f"{message}\n\n{liste}" if message else liste, None


def sans_jointes(texte):
    """(le message sans la liste de ses fichiers, [ses images], [ses autres fichiers : {nom, origine, taille}])."""
    bloc = BLOC_JOINTES.search(texte or "")
    if not bloc:
        return texte, [], []
    images, fichiers = [], []
    for ligne in bloc.group(1).splitlines():
        lue = UNE_LIGNE.match(ligne.strip())
        nom = os.path.basename(lue.group(1)) if lue else ""
        if not JOINTE_RE.match(nom):
            continue
        if nom.rpartition(".")[2] in IMAGES:
            images.append(nom)
        else:
            fichiers.append({"nom": nom, "origine": lue.group(2) or nom, "taille": lue.group(3) or ""})
    return texte[: bloc.start()].rstrip(), images, fichiers


# ── Effacer ────────────────────────────────────────────────────────────────────────────────────


def effacer_jointes(tache):
    """Les fichiers joints partent avec le worktree."""
    if NOM_RE.match(tache or ""):
        shutil.rmtree(os.path.join(reglages.JOINTES, tache), ignore_errors=True)


def oublier_brouillon(chemins):
    """Ceux de ces fichiers qui attendaient en brouillon : ils sont dans leur tâche maintenant, et aucun autre brouillon n'en a besoin."""
    tenus = _tenus()
    for chemin in chemins:
        if _en_brouillon(chemin) and os.path.basename(chemin) not in tenus:
            with contextlib.suppress(OSError):
                os.unlink(chemin)


def menage_jointes(dossiers):
    """Les tâches qui n'ont plus de worktree (retiré sans passer par `atboard`), sauf celle qui démarre à l'instant ; les
    fichiers que plus aucun brouillon ne tient, au bout d'une semaine : [effacés]."""
    now, perdues, tenus = time.time(), [], _tenus()
    for tache in depot.sans_worktree(reglages.JOINTES, dossiers):
        with contextlib.suppress(OSError):
            if now - os.stat(os.path.join(reglages.JOINTES, tache)).st_mtime > 3600:
                effacer_jointes(tache)
                perdues.append(tache)
    if os.path.isdir(reglages.BROUILLONS):
        for f in os.scandir(reglages.BROUILLONS):
            with contextlib.suppress(OSError):
                if f.name not in tenus and (JOINTE_RE.match(f.name) or f.name.startswith("recu-")) and now - f.stat().st_mtime > BROUILLON_JOURS * 86400:
                    os.unlink(f.path)
                    perdues.append(f"brouillon {f.name}")
    return perdues
