"""Une note : ce que dit son en-tête, s'il y en a un, et ce qu'elle cite.

Une note est écrite par n'importe qui, souvent par un agent : tout y est facultatif, rien n'y est cru. Elle se lit ici comme du texte ; c'est
la page qui l'affiche, tout échappé (page/js/markdown.js). Les formes de lien sont les mêmes des deux côtés (`LIEN`, `RELIE`)."""

import re
import unicodedata
from typing import NamedTuple

from atboard.socle import commun

ENTETE = re.compile(r"\A---[ \t]*\n(.{0,8000}?)^(?:---|\.\.\.)[ \t]*(?:\n|\Z)", re.S | re.M)
CLE = re.compile(r"^([ \t]*)([^\W\d_][\w .-]{0,40}?)[ \t]*:(?:[ \t]+(.*))?$")
CLES = {"name": "nom", "nom": "nom", "title": "titre", "titre": "titre", "description": "description", "type": "genre", "status": "statut", "statut": "statut", "etat": "statut",
        "modified": "modifiee", "updated": "modifiee", "modifie": "modifiee", "date": "modifiee"}  # fmt: skip
ACTIF, TERMINE, CADUC = "actif", "termine", "caduc"
MOTS = {
    TERMINE: "termine terminee done fini finie finished complete completed closed clos close livre livree shipped resolu resolue resolved fait faite",
    CADUC: "caduc caduque obsolete perime perimee deprecated superseded remplace remplacee archive archived archivee abandonne abandonnee abandoned rejete rejetee rejected",
}
STATUTS = {mot: statut for statut, mots in MOTS.items() for mot in mots.split()}

# Du code (laissé tel quel), `[[note]]`, `[[note|texte]]`, `[texte](cible)`. Un crochet ouvrant arrête le libellé : une ligne de crochets
# jamais fermés se lit d'un trait.
LIEN = re.compile(r"`[^`\n]+`|\[\[([^\[\]|\n]{1,200})(?:\|[^\[\]\n]{1,200})?\]\]|\[[^\[\]\n]{1,300}\]\(([^\s()<>]{1,600})(?:\s+\"[^\"\n]{0,200}\")?\)")
AILLEURS = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|//|#)", re.I)  # un autre site, ou un endroit de la même page
_MOT = r"[\w.@+-]+"
_AVANT, _APRES = r"(?<![\w/.:@~$%{}<>*+\\-])", r"(?!\.?[\w/*{}<$@+\\-])"
CHEMIN = re.compile(rf"{_AVANT}((?:\.{{1,2}}/)*{_MOT}(?:/{_MOT})+/?|{_MOT}\.[A-Za-z][A-Za-z0-9]{{0,7}}){_APRES}")
CHEMIN_NU = re.compile(rf"{_AVANT}((?:\.{{1,2}}/)*{_MOT}(?:/{_MOT})*/{_MOT}\.[A-Za-z][A-Za-z0-9]{{0,7}}){_APRES}")  # hors du code : un dossier ET une extension
PR = re.compile(r"(?<![\w/&#])#(\d{1,6})\b")
ETAT_PR = re.compile(r"\b(?:(?P<brouillon>brouillons?|drafts?)|(?P<ouverte>ouvertes?|open|en attente de (?:fusion|relecture|validation)|a (?:fusionner|relire)"
                     r"|(?:non|pas(?: encore)?(?: ete)?|not(?: yet)?) (?:fusionnee?s?|merged|mergee?s?)|unmerged)|(?P<faite>fusionnee?s?|merged|mergee?s?|fermee?s?|closed))\b")  # fmt: skip
MOT_MAX, PHRASE_MAX = 300, 2000  # au-delà, ce n'est ni un chemin ni une phrase : une ligne faite pour coûter cher se lit d'un trait
CITES = 400  # chemins et liens gardés d'une note : au-delà, c'est une liste de fichiers

# Minuscules sans accent, un caractère pour un caractère : une place dans l'un est la même dans l'autre.
_SANS_ACCENT = {c: base.lower() for c in (*range(0xC0, 0x250), *range(0x1E00, 0x1F00)) if len(base := unicodedata.normalize("NFD", chr(c))[0]) == 1 and base.isascii()}


class Note(NamedTuple):
    chemin: str
    blob: str
    nom: str
    titre: str
    description: str
    genre: str
    statut: str  # ACTIF, TERMINE ou CADUC
    statut_dit: str  # tel qu'il est écrit
    modifiee: int | None  # ce que dit l'en-tête ; la date de git est dans l'index
    lue: bool  # faux : trop longue, on n'en sait que le nom
    liens: tuple = ()  # les cibles, telles qu'elles sont écrites ; `[[…]]` garde ses crochets
    chemins: tuple = ()
    prs: tuple = ()  # (numéro, « brouillon » ou « ouverte », la phrase)
    plie: str = ""  # le corps, pour y chercher


def propre(octets):
    return unicodedata.normalize("NFC", octets.decode("utf-8", errors="replace").removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n").replace("\0", ""))


def plier(texte):
    return texte.translate(_SANS_ACCENT).lower()


def cle(nom):
    """Ce par quoi un `[[lien]]` trouve sa note : ni casse, ni accent, et un espace vaut un tiret."""
    return re.sub(r"[\s_-]+", "-", plier(unicodedata.normalize("NFC", nom))).strip("-")


def decouper(texte):
    """(l'en-tête en {clé d'ici: valeur}, le corps). Un trait en tête de page n'est pas un en-tête : il y faut une clé."""
    m = ENTETE.match(texte)
    lu = _entete(m[1]) if m else None
    return (lu, texte[m.end():]) if lu is not None else ({}, texte)


def _entete(brut):
    """Assez de YAML pour des notes : des clés, une valeur sur une ou plusieurs lignes, un étage de clés rangées sous une autre
    (`metadata:`). None : aucune clé."""
    valeurs, vues, courante, creux = {}, 0, None, 0
    for ligne in brut.split("\n"):
        m, retrait = CLE.match(ligne), len(ligne) - len(ligne.lstrip())
        if courante and ligne.strip() and retrait > creux and (not m or valeurs.get(courante)):
            valeurs[courante] = f"{valeurs[courante]} {ligne.strip()}".strip()
        elif m:
            vues += 1
            nom, valeur, creux = CLES.get(plier(m[2])), (m[3] or "").strip(), retrait
            courante = nom if nom and (not retrait or not valeurs.get(nom)) else None  # celle du premier étage l'emporte
            if courante:
                valeurs[courante] = "" if re.fullmatch(r"[>|][+-]?\d?", valeur) else valeur
    return {nom: _nue(valeur) for nom, valeur in valeurs.items()} if vues else None


def _nue(valeur):
    return valeur[1:-1].strip() if len(valeur) > 1 and valeur[0] == valeur[-1] and valeur[0] in "\"'" else valeur


def statut_de(dit):
    mots = re.findall(r"[a-z]+", plier(dit))
    return ACTIF if mots[:1] in (["pas"], ["non"], ["not"]) else next((STATUTS[mot] for mot in mots if mot in STATUTS), ACTIF)


def sans_blocs(texte):
    """Le texte, les blocs de code en moins : ce qu'on y écrit est un exemple."""
    out, dedans = [], False
    for ligne in texte.split("\n"):
        borne = ligne.lstrip().startswith("```")
        out.append("" if borne or dedans else ligne)
        dedans ^= borne
    return "\n".join(out)


def paragraphes(texte):
    """Les blocs du texte, chacun d'un trait : une phrase tient souvent sur plusieurs lignes."""
    out = [[]]
    for ligne in texte.split("\n"):
        nue = ligne.strip()
        if not nue or re.match(r"(?:[-*•+]|\d{1,9}[.)]|#{1,6}|\||>)(?:\s|$)|\|", nue):
            out.append([])
        if nue:
            out[-1].append(nue)
        if re.match(r"#{1,6}\s", nue):  # un titre tient sur sa ligne
            out.append([])
    return [" ".join(bloc) for bloc in out if bloc]


def _affichee(texte):
    """Un titre ou une description, sans ses signes de Markdown."""
    texte = re.sub(r"!?\[([^\[\]]*)\]\([^()]*\)", r"\1", texte)
    texte = re.sub(r"\[\[(?:[^\[\]|]*\|)?([^\[\]|]*)\]\]", r"\1", texte).replace("`", "").replace("**", "")
    return " ".join(re.sub(r"(?<![\w*])([*_])(?=\S)([^*_\n]+)(?<=\S)\1(?![\w*])", r"\2", texte).split())


def _titre(blocs):
    return next((_affichee(bloc[2:]) for bloc in blocs if bloc.startswith("# ")), "")


def _resume(blocs):
    """La première phrase d'une note qui n'a pas de description."""
    return next((commun.court(_affichee(bloc), 200) for bloc in blocs if not re.match(r"#{1,6}\s|[|>]|<|-{3,}|\*{3,}|!\[", bloc)), "")


def _liens(texte):
    """Les cibles, dans l'ordre, une fois chacune."""
    cibles = (f"[[{m[1].strip()}]]" if m[1] else m[2] for m in LIEN.finditer(texte) if m[1] or m[2])
    return tuple(dict.fromkeys(c for c in cibles if not AILLEURS.match(c)))[:CITES]


def _chemins(texte):
    """Ce qui a l'air d'un chemin du dépôt : dans du code, ou ailleurs s'il a un dossier et une extension."""
    mots = lambda t: (mot for mot in t.split() if len(mot) <= MOT_MAX and "://" not in mot and ("." in mot or "/" in mot))  # noqa: E731
    trouves = [m[1] for code in re.findall(r"`([^`\n]+)`", texte) for mot in mots(code) for m in CHEMIN.finditer(mot)]
    trouves += [m[1] for mot in mots(LIEN.sub(" ", texte)) if "/" in mot for m in CHEMIN_NU.finditer(mot)]
    return tuple(dict.fromkeys(c.rstrip(".") for c in trouves))[:CITES]


def etats_dits(blocs):
    """(numéro, ses états, la phrase), pour chaque phrase qui dit où en est une PR. Un état va à la PR nommée juste avant lui, sinon à la
    suivante."""
    for bloc in blocs:
        for phrase in re.split(r"(?<=[.;!?])\s+", bloc) if "#" in bloc else ():
            phrase = phrase[:PHRASE_MAX]
            nommees, dits = [(m.start(), int(m[1])) for m in PR.finditer(phrase)], {}
            for m in ETAT_PR.finditer(plier(phrase)) if nommees else ():
                avant = [n for ou, n in nommees if ou < m.start()]
                dits.setdefault(avant[-1] if avant else nommees[0][1], []).append(m.lastgroup)
            yield from ((numero, etats, phrase) for numero, etats in dits.items())


def _prs(blocs):
    """Les PR qu'une phrase dit en brouillon ou pas encore fusionnées. Une PR qu'elle dit aussi fusionnée n'en est pas : elle raconte."""
    out = {}
    for numero, etats, phrase in etats_dits(blocs):
        if "faite" not in etats:
            out.setdefault(numero, (numero, etats[0], commun.court(_affichee(phrase), 160)))
    return tuple(out.values())


def lire(chemin, blob, octets):
    """La note, entière."""
    entete, corps = decouper(propre(octets))
    utile = sans_blocs(corps)
    blocs, base = paragraphes(utile), _base(chemin)
    nom = entete.get("nom") or base
    dit = entete.get("statut") or ""
    description = _affichee(entete.get("description") or "")
    return Note(chemin, blob, nom[:200], (entete.get("titre") or _titre(blocs) or nom)[:200], commun.court(description, 400) or _resume(blocs), (entete.get("genre") or "")[:60],
                statut_de(dit), dit[:60], commun.epoch(entete.get("modifiee")), True, _liens(utile), _chemins(utile), _prs([description, *blocs]), plier(corps))  # fmt: skip


def sans_la_lire(chemin, blob):
    """Une note trop longue : son nom seul."""
    return Note(chemin, blob, _base(chemin), _base(chemin), "", "", ACTIF, "", None, False)


def _base(chemin):
    return re.sub(r"\.md$", "", chemin.rpartition("/")[2], flags=re.I)
