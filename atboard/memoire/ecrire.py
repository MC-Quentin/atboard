"""Changer une note de la branche principale, à la confirmation du propriétaire : un commit ordinaire, d'un seul fichier.

Le commit se fait dans les objets de git, comme « Poser sur main » : aucun dossier de travail n'est touché, ni le dépôt principal, ni celui
d'une tâche. Il part par la même poussée (versions/poser.py, `pousser`, que reçoit routes.py), jamais forcée, avec les mêmes gardes. Il se
pose sur le commit que la page a montré, et sur lui seul : si la branche a bougé, rien ne part, la page le dit et compare de nouveau.

Le chemin est celui d'une note déjà dans l'index, ou celui que `chemin_neuf` compose ici, dans un dossier qui a déjà des notes."""

import os
import posixpath
import re
import subprocess
import tempfile
import unicodedata

from atboard.memoire import arbre, notes
from atboard.memoire.index import OCTETS_NOTE, courant
from atboard.socle import commun, depot, reglages

OCTETS_ECRITS = 40 << 10  # ce que la page peut envoyer : nginx borne le corps à 64 Ko, où un guillemet ou un retour à la ligne en prend deux
MARQUE = b"\xef\xbb\xbf"
TOUJOURS_PR = "ce projet passe toujours par une PR : une note s'y change par une tâche"


class Bouge(Exception):
    """La branche principale n'est plus celle que la page a montrée : rien n'est parti."""


# ── Le texte ───────────────────────────────────────────────────────────────────────────────────


def ouvrir(octets):
    """(son texte, sa forme) : de quoi l'écrire comme il l'était, marque de début et fins de ligne comprises. ValueError : le récrire
    changerait des lignes que personne n'a touchées."""
    marque, crlf = octets.startswith(MARQUE), b"\r\n" in octets
    try:
        texte = octets.removeprefix(MARQUE).decode()
    except UnicodeDecodeError:
        raise ValueError("cette note n'est pas en UTF-8 : elle se change dans le dépôt") from None
    nu = texte.replace("\r\n", "\n")
    if "\r" in nu or "\0" in nu or crlf and nu.count("\n") != octets.count(b"\r\n"):
        raise ValueError("cette note mêle plusieurs fins de ligne : elle se change dans le dépôt")
    return nu, (marque, crlf)


def fermer(texte, forme=(False, False)):
    """Les octets de ce texte, dans cette forme."""
    marque, crlf = forme
    nu = texte.replace("\r\n", "\n")
    return (MARQUE if marque else b"") + (nu.replace("\n", "\r\n") if crlf else nu).encode()


def recu(texte):
    """Le texte envoyé par la page, tel qu'il peut devenir une note."""
    if not isinstance(texte, str) or "\0" in texte:
        raise ValueError("texte illisible")
    texte = texte.replace("\r\n", "\n").replace("\r", "\n")
    try:
        octets = len(texte.encode())
    except UnicodeEncodeError:
        raise ValueError("texte illisible") from None
    if octets > OCTETS_ECRITS:
        raise ValueError(f"trop long pour partir d'ici : {OCTETS_ECRITS >> 10} Ko au plus")
    if not texte.strip():
        raise ValueError("la note serait vide")
    return texte


def brute(index, chemin):
    """(la note, son texte entier, sa forme), en-tête compris. ValueError : elle ne se change pas d'ici."""
    note = index.notes.get(chemin)
    if not note:
        raise ValueError(f"cette note n'est plus dans {reglages.BRANCHE}")
    if not note.lue:
        raise ValueError("cette note est trop longue pour se changer ici")
    return (note, *ouvrir(arbre.lire([note.blob])[note.blob]))


# ── Une note neuve ─────────────────────────────────────────────────────────────────────────────


def lieux(index):
    """[dossier] où une note peut naître : ceux qui en ont déjà. D'abord ceux des décisions, puis les plus fournis."""
    compte = {}
    for chemin in index.notes:
        dossier = posixpath.dirname(chemin)
        compte[dossier] = compte.get(dossier, 0) + 1
    choisi = lambda d: bool(set(notes.plier(d).split("/")) & {"decisions", "decision", "adr"})  # noqa: E731
    return sorted(compte, key=lambda d: (not choisi(d), -compte[d], d))


def chemin_neuf(index, dossier, titre):
    """Où ira cette note. Le nom vient du titre, jamais de la page : ni « .. », ni chemin absolu, ni fichier d'une autre sorte."""
    if dossier not in lieux(index):
        raise ValueError("ce dossier n'a aucune note")
    if not isinstance(titre, str) or not re.search(r"\w", titre):
        raise ValueError("donne un titre à cette note")
    nom = commun.slug(titre, 60) if re.search(r"[a-z0-9]", notes.plier(titre)) else "note"
    chemin = posixpath.join(dossier, f"{nom}.md")
    if chemin.casefold() in {x.casefold() for x in index.presents}:
        raise ValueError(f"« {chemin} » existe déjà : change le titre")
    return chemin


# ── Le commit ──────────────────────────────────────────────────────────────────────────────────


def nu(titre, n=70):
    """Un titre dans un message de commit. Il vient souvent d'un agent : sans signe, il ne ferme aucun ticket (« fixes #12 »), ne prévient
    personne (« @nom »), ne saute aucune CI (« [skip ci] ») et ne passe pas pour le numéro d'une PR."""
    propre = "".join(c for c in str(titre) if unicodedata.category(c)[0] != "C" or c == " ")
    return commun.court(" ".join(re.sub(r"[#@\[\]]+", "", propre).split()), n) or "une note"


def _git(*args, entree=None, env=None):
    fait = subprocess.run(["git", *args], cwd=reglages.MAIN, input=entree, capture_output=True, timeout=60, env={**os.environ, **(env or {})})
    if fait.returncode:
        raise RuntimeError(f"git {args[0]} : {(fait.stderr or fait.stdout).decode(errors='replace').strip()[-250:]}")
    return fait.stdout.decode().strip()


def _droits(base, chemin, avant):
    """Ceux du fichier, gardés tels quels ; un fichier neuf n'est pas exécutable. Un nom que git ne retrouve pas à l'identique n'est pas
    remplacé : il en naîtrait un second à côté."""
    if not avant:
        return arbre.ORDINAIRES[0]
    vu = depot.brut("--literal-pathspecs", "ls-tree", "-z", base, "--", chemin).split("\0")[0].partition("\t")
    if vu[2] != chemin or vu[0].split()[2] != avant:
        raise ValueError("le nom de ce fichier ne s'écrit pas en UTF-8 : il se change dans le dépôt")
    return vu[0].split()[0]


def _commit(base, chemin, avant, octets, message):
    """Un commit de plus sur `base`, où seule cette note change ; `octets` à None : elle est retirée."""
    droits, blob = _droits(base, chemin, avant), arbre.RIEN if octets is None else _git("hash-object", "-w", "--stdin", entree=octets)
    ligne = f"{'0' if octets is None else droits} {blob}\t{chemin}\0"
    with tempfile.TemporaryDirectory() as tmp:
        index = {"GIT_INDEX_FILE": f"{tmp}/index"}
        _git("read-tree", base, env=index)
        _git("update-index", "-z", "--index-info", entree=ligne.encode(), env=index)
        fait = _git("write-tree", env=index)
    if fait == depot.brut("rev-parse", f"{base}^{{tree}}").strip():
        raise ValueError("rien ne change")
    return _git("commit-tree", fait, "-p", base, entree=f"{message}\n".encode())


def a_jour(vu):
    """L'index de la branche principale, redemandée à GitHub, si elle est encore au commit `vu` ; Bouge sinon."""
    try:
        depot.brut("fetch", "-q", "origin", timeout=60)
    except (RuntimeError, subprocess.SubprocessError) as exc:
        commun.dire(f"mémoire, fetch : {type(exc).__name__} : {str(exc)[-200:]}")
        raise ValueError("GitHub ne répond pas : rien n'est parti") from None
    ici = courant()
    if ici.commit != vu:
        raise Bouge(f"{reglages.BRANCHE} a avancé depuis : rien n'est parti")
    return ici


def poser(pousser, index, chemin, avant, octets, message, noter=None):
    """Met cette version de la note sur la branche principale ; rend le commit. ValueError : pourquoi rien n'est parti.
    `avant` : l'objet que la page a montré (« » : la note n'existait pas) ; `octets` à None : la retirer ; `noter(commit)` : une fois arrivé.
    Qui appelle vient de vérifier la branche (`a_jour`) ; la poussée, jamais forcée, refuse ce qui aurait bougé depuis."""
    if reglages.TOUJOURS_PR:
        raise ValueError(TOUJOURS_PR)
    ici = index.notes[chemin].blob if chemin in index.notes else ""
    if ici != avant or not ici and chemin in index.presents:
        raise Bouge("cette note a changé depuis : rien n'est parti")
    if octets is not None and len(octets) > OCTETS_NOTE:
        raise ValueError("cette note serait trop longue pour s'ouvrir ici")
    commit = _commit(index.commit, chemin, avant, octets, message)

    def arrive():
        try:
            noter(commit)
        except (OSError, ValueError) as exc:  # la note est sur la branche : ne pas l'avoir noté ici n'en fait pas un échec
            commun.dire(f"mémoire, commit {commit[:12]} : origine pas notée ({type(exc).__name__})")

    refus = pousser(commit, noter=arrive if noter else None)
    if refus:
        raise ValueError(refus)
    return commit
