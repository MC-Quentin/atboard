"""La version de l'outil que fixe le dépôt du PROJET : le fichier qui la dit (`[outil] fichier_version`), lu et changé sans rien d'autre.

    # d'où vient l'outil, et le commit à poser
    https://github.com/compte/depot.git
    0123456789abcdef0123456789abcdef01234567

Des lignes vides et des commentaires en « # », puis l'adresse du dépôt de l'outil et un commit de 40 caractères, chacun seul sur sa
ligne et dans cet ordre. Tout autre contenu est refusé : on ne devine pas ce qu'un installateur y lirait. Ce qui se change est ce
commit ; le reste, fins de ligne comprises, garde ses octets.

Ce n'est pas version.py (ce qui est posé est-il ce que décrit main ?), ni miseajour.py (une installation que son dépôt ne décrit pas)."""

import re
import subprocess

from atboard.socle import reglages

ADRESSE = re.compile(rb"(?:https://|ssh://git@|git@)github\.com[:/]([A-Za-z0-9][A-Za-z0-9-]*/[\w.-]+?)(?:\.git)?/?")
COMMIT = re.compile(rb"[0-9a-f]{40}")
FORME = "il lui faut l'adresse GitHub de l'outil sur une ligne, un commit de 40 caractères sur la suivante, et rien d'autre que des commentaires en « # »"


class Refus(Exception):
    """Pourquoi la version fixée ne se lit pas, ou ne se change pas : ce que lit le propriétaire."""


def reglee():
    """Le dépôt du projet dit-il où sa version de l'outil est fixée ? Seulement s'il décrit aussi son installation."""
    return bool(reglages.OUTIL_INSTALLE and reglages.OUTIL_FICHIER_VERSION.strip())


def chemin():
    """Ce fichier, relatif au dépôt du projet. Refusé s'il en sort, ou si sa fusion ne mettrait rien en service."""
    relatif = reglages.OUTIL_FICHIER_VERSION.strip()
    if relatif.startswith(("/", "-")) or any(x in ("", ".", "..") for x in relatif.split("/")):
        raise Refus(f"`[outil] fichier_version` doit être le chemin d'un fichier du dépôt du projet : {relatif}")
    if not reglages.OUTIL_INSTALLE.match(relatif):
        raise Refus(f"{relatif} n'est pas suivi par `[outil] chemins` : sa fusion n'installerait rien")
    return relatif


def _git(*args):
    fait = subprocess.run(["git", *args], cwd=reglages.MAIN, capture_output=True, timeout=30)
    return fait.stdout if fait.returncode == 0 else None


def fichier(commit):
    """(droits, octets) de ce fichier à ce commit. Des octets : un texte relu puis réécrit perdrait ses fins de ligne."""
    relatif = chemin()
    droits, genre = ((_git("ls-tree", "--full-tree", commit, "--", relatif) or b"").decode(errors="replace").split() + ["", ""])[:2]
    contenu = _git("cat-file", "blob", f"{commit}:{relatif}") if genre == "blob" and droits.startswith("100") else None
    if contenu is None:
        raise Refus(f"{relatif} n'est pas un fichier de cette version du dépôt")
    return droits, contenu


def _lignes(contenu):
    """[(début, fin)] de ce qui n'est ni vide ni un commentaire, sans les blancs du bord."""
    trouvees = (m.span() for m in re.finditer(rb"[^\s](?:[^\n]*[^\s])?", contenu))
    return [(a, b) for a, b in trouvees if contenu[a:a + 1] != b"#"]


def _lire(contenu):
    """(« compte/depot » de l'outil, où est le commit)."""
    lignes = _lignes(contenu)
    adresse = ADRESSE.fullmatch(contenu[slice(*lignes[0])]) if len(lignes) == 2 else None
    if not adresse or not COMMIT.fullmatch(contenu[slice(*lignes[1])]):
        raise Refus(f"{chemin()} est mal formé : {FORME}")
    return adresse[1].decode(), slice(*lignes[1])


def lire(contenu):
    """(« compte/depot » de l'outil, commit fixé) ; Refus s'il est mal formé."""
    ou, place = _lire(contenu)
    return ou, contenu[place].decode()


def remplacer(contenu, commit):
    """Le même fichier, à cet autre commit."""
    if not COMMIT.fullmatch(commit.encode()):
        raise Refus("un commit s'écrit en 40 caractères")
    place = _lire(contenu)[1]
    return contenu[:place.start] + commit.encode() + contenu[place.stop:]
