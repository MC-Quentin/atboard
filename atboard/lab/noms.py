"""Les noms qu'un profil garde : ceux d'une fonction, d'un fichier, d'une bibliothèque, d'une famille.

Ils viennent d'une page ou d'un fichier importé, qui ne sont pas de confiance, et d'une machine où un chemin dit souvent qui travaille. Rien
n'y entre sans passer ici : pas d'adresse avec ses paramètres, pas de compte, pas de dossier personnel, une longueur bornée."""

import re
import typing
import urllib.parse

LONG = 120
SANS_NOM = "(anonyme)"
REPOS = "(au repos)"  # le fil n'avait rien à faire, d'après l'outil qui a enregistré
NON_ATTRIBUE = "(non attribué)"  # du temps écoulé que rien ne nomme : c'est le temps propre de la racine d'un arbre
OCCUPE = "(occupé, sans nom)"  # le fil était pris, et rien ne dit par quoi (lab/fil.js)
SONDE = "La sonde du Lab"  # ce que la sonde prend elle-même (lab/direct.js)
PETITS = "(petits postes)"  # ce que le bornage a réuni : son temps reste compté, son détail non
GROUPES = ("nom", "famille", "fichier", "module", "bibliotheque")

_ADRESSE = re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s()\[\]{}<>\"']+", re.I)
_COMPTE = re.compile(r"[^\s@/()<>:]+@[^\s@/()<>:]+\.[A-Za-z]{2,}")
_PERSONNEL = re.compile(r"(?:/(?:var/)?home|/Users)/[^/\s]+|/root(?=/|\s|$)|[A-Za-z]:[\\/]Users[\\/][^\\/\s]+", re.I)
_PARAMETRES = re.compile(r"[?&][^\s?&=]*=[^\s]*")
_NUMERO = re.compile(r"\b(?:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f-]{20,}|(?=[0-9a-f]*\d)[0-9a-f]{12,}|\d{5,})\b", re.I)
_CONDENSAT = re.compile(r"[._-](?=[A-Za-z0-9_]*\d)[A-Za-z0-9_]{8,}(?=\.[a-z0-9]{1,5}$)", re.I)  # app-3f9a1c2b.js : il change à chaque construction
_PARTAGEE = re.compile(r"\.(?:so(?:[.\d]*)|dll|dylib|node)$", re.I)


class Nom(typing.NamedTuple):
    """Ce qui distingue un poste d'un autre."""

    nom: str
    famille: str = ""  # ce que le projet nomme
    fichier: str = ""
    ligne: int = 0  # celle où la fonction commence ; 0 : pas connue
    bibliotheque: str = ""


def _ligne(dit, long):
    """Ce texte sur une ligne, sans caractère qui ne s'écrit pas."""
    return "".join(c for c in " ".join(str(dit)[:4 * long].split()) if c.isprintable())


def nettoyer(dit, long=LONG):
    """Ce que dit cette page ou ce fichier, sans ce qui désigne quelqu'un ou une chose en particulier. Vide : il ne dit rien de lisible."""
    if not isinstance(dit, str):
        return ""
    vu = _ADRESSE.sub(lambda m: fichier(m[0])[0] or "(adresse)", _ligne(dit, long))
    for motif, mot in ((_COMPTE, ":compte"), (_PERSONNEL, "~"), (_PARAMETRES, ""), (_NUMERO, "#")):
        vu = motif.sub(mot, vu)
    return vu[:long].strip()


def _morceau(m):
    return m if len(m) <= 60 and not _NUMERO.search(m) and not _COMPTE.search(m) else ":id"


def fichier(dit, racines=()):
    """(chemin, bibliothèque) de ce fichier ou de cette adresse. `racines` : les dossiers du projet sur cette machine, retirés du chemin."""
    if not isinstance(dit, str) or not dit.strip():
        return "", ""
    vu = _ligne(dit, 1000).replace("\\", "/")
    if vu.startswith("node:"):
        return vu[:LONG], "node"
    sorte, _, reste = vu.partition("://")
    if reste:
        if sorte.endswith("-extension"):
            return "", "extension du navigateur"
        sans_hote = sorte.lower() not in ("file", "webpack", "webpack-internal")
        vu = urllib.parse.unquote(reste.split("?")[0].split("#")[0])
        vu = "/" + vu.partition("/")[2] if sans_hote or sorte == "webpack" else vu
    else:
        vu = vu.split("?")[0].split("#")[0]
    for racine in sorted((r.rstrip("/") + "/" for r in racines if r), key=len, reverse=True):
        if racine in vu:
            vu, sur_disque = vu.partition(racine)[2], False
            break
    else:
        sur_disque = bool(_PERSONNEL.search(vu)) or (not reste and vu.startswith("/")) or sorte == "file" or bool(re.match(r"/?[A-Za-z]:/", vu))
        vu = _PERSONNEL.sub("", vu)
    if "node_modules/" in vu:
        paquet = vu.rpartition("node_modules/")[2]
        morceaux = [m for m in paquet.split("/") if m]
        if morceaux[:2] == [".vite", "deps"] and len(morceaux) > 2:
            nom = morceaux[2].rpartition(".")[0] or morceaux[2]
        else:
            nom = "/".join(morceaux[:2 if morceaux and morceaux[0].startswith("@") else 1])
        return "node_modules/" + "/".join(_CONDENSAT.sub("-*", _morceau(m) if not m.startswith("@") else m[:60]) for m in morceaux[:8]), nom[:60]
    morceaux = [m for m in vu.split("/") if m not in ("", ".", "..", "@fs")]
    if not morceaux:
        return "", ""
    if _PARTAGEE.search(morceaux[-1]):
        nom = _PARTAGEE.sub("", morceaux[-1])[:60]
        return morceaux[-1][:60], nom
    if sur_disque:  # hors du projet, un chemin entier dit la machine : ses derniers morceaux suffisent à le reconnaître
        morceaux = morceaux[-3:]
    propres = [_morceau(m) for m in morceaux[-8:-1]] + [_CONDENSAT.sub("-*", morceaux[-1])]
    propres[-1] = _morceau(propres[-1])
    return "/".join(propres)[-LONG:], ""


def fonction(nom, ou="", ligne=0, famille="", racines=(), bibliotheque=""):
    """Le `Nom` d'une fonction, telle qu'un profil la donne. Une fonction sans nom se reconnaît à sa ligne."""
    chemin, sienne = fichier(ou, racines)
    ligne = ligne if type(ligne) is int and 0 < ligne < 10_000_000 else 0
    propre = nettoyer(nom)
    if propre in ("", "(anonymous)", "(anonymous function)", "anonymous"):
        propre = f"{SANS_NOM[:-1]}, ligne {ligne})" if ligne else SANS_NOM
    return Nom(propre, nettoyer(famille, 40), chemin, ligne, sienne or nettoyer(bibliotheque, 60))


def groupe(n, par):
    """Le groupe de ce poste, quand on classe `par` autre chose que lui-même."""
    if par == "module":
        dossier = n.fichier.rpartition("/")[0]
        return dossier or ("(racine du projet)" if n.fichier else "(sans fichier)")
    return {"famille": n.famille or "(sans famille)", "fichier": n.fichier or "(sans fichier)", "bibliotheque": n.bibliotheque or "(le projet)"}[par]
