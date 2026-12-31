"""Ce que le module du projet ajoute (docs/modules.md, point « impact ») : le nom de ses composants, des liens qu'aucun import ne montre, le
graphe qu'il aurait déjà calculé avec ses propres outils, et les contrôles à faire à la main quand un composant est touché.

Sa réponse se vérifie comme le reste : ce qui n'a pas la bonne forme, ou nomme ce qui n'est pas dans ce commit, est laissé de côté.

Un graphe se calcule rarement à chaque commit. Il dit donc duquel il vient, et ne fait foi que des fichiers qui n'ont pas changé depuis : leur
numéro d'objet est le même. D'un fichier changé, l'outil lit les imports lui-même ; s'il ne sait pas les lire, le graphe reste supposé."""

import subprocess
from typing import NamedTuple

from atboard.impact.lieux import GRAPHE, PROJET, joindre
from atboard.memoire import arbre
from atboard.socle import commun, modules

NOMS_MAX, LIENS_MAX, GRAPHE_MAX, LONGUEUR, DELAI = 2000, 5000, 300_000, 80, 20
CONTROLES_MAX = 12  # par composant : une liste plus longue ne se fait pas


class Dit(NamedTuple):
    noms: dict  # {chemin ou « dossier/ »: composant}
    raisons: dict  # {(de, vers): raison}
    calcules: dict  # {fichier: ((genre, vers), …)} : son graphe fait foi, à la place de ce que l'outil lirait
    doutes: dict  # {fichier: ((genre, vers), …)} : il a changé depuis le graphe
    source: str  # ce qui a calculé le graphe, dans les mots du projet
    controles: dict  # {composant: (ce qui se vérifie à la main, …)}


def _lieu(dit, fichiers, presents):
    """Un fichier de ce commit, ou un dossier (« app/ ») ; None : ni l'un ni l'autre."""
    if isinstance(dit, str) and dit in fichiers:
        return dit
    chemin = joindre(dit.strip() or "/") if isinstance(dit, str) and "\0" not in dit else None
    if not chemin:
        return None
    return chemin if chemin in fichiers else f"{chemin}/" if chemin in presents else None


def _mot(x, sinon=""):
    return " ".join(x.split())[:LONGUEUR] if isinstance(x, str) else sinon


def _liste(x):
    return x if isinstance(x, (list, tuple)) else ()


def _table(x):
    return x if isinstance(x, dict) else {}


def _d_alors(commit, dit, fichiers):
    """{fichier: son objet} au commit du graphe ; None : ce commit n'est pas dans le dépôt."""
    if dit in (None, commit):
        return fichiers
    if not isinstance(dit, str) or not arbre.SHA.fullmatch(dit):
        return None
    try:
        return {f.chemin: f.blob for f in arbre.fichiers(dit)[0]}
    except (RuntimeError, OSError, subprocess.SubprocessError):
        return None


def _graphe(commit, dit, fichiers, presents):
    """(calcules, doutes, ce qui est mal écrit). Un fichier parti depuis n'est pas une faute : le graphe est seulement plus vieux."""
    alors = _d_alors(commit, dit.get("commit"), fichiers)
    if alors is None:
        commun.dire("module (impact) : graphe laissé de côté, son commit n'est pas dans le dépôt")
        return {}, {}, 0
    calcules, doutes, refuses, reste = {}, {}, 0, GRAPHE_MAX
    for cle, sur in (("liens", True), ("supposes", False)):
        for de, lieux in _table(dit.get(cle)).items():
            if not isinstance(de, str) or not isinstance(lieux, (list, tuple)):
                refuses += 1
                continue
            if de not in fichiers:
                continue
            garde, siens = alors.get(de) == fichiers[de], []
            for x in lieux[:reste]:
                vers = _lieu(x, fichiers, presents)
                if vers and vers != de:
                    siens.append((PROJET if sur and garde else GRAPHE, vers))
            reste -= len(siens)
            ou = calcules if garde else doutes
            deja = ou.get(de, ())
            ou[de] = (*deja, *(x for x in dict.fromkeys(siens) if all(x[1] != y[1] for y in deja)))
    if not reste:
        commun.dire(f"module (impact) : graphe coupé à {GRAPHE_MAX} liens")
    return calcules, doutes, refuses


def _controles(dit, deja):
    """({composant: ses contrôles}, ceux qui sont mal écrits), à la suite de ce qu'un autre module en a dit."""
    out, refuses = dict(deja), 0
    for nom, siens in _table(dit).items():
        mots = [_mot(x) for x in ((siens,) if isinstance(siens, str) else _liste(siens))]
        bons = [*out.get(_mot(nom), ()), *filter(None, mots)]
        refuses += len(mots) - sum(map(bool, mots)) + (not isinstance(siens, (str, list, tuple)))
        if _mot(nom) and bons:
            out[_mot(nom)] = tuple(dict.fromkeys(bons))[:CONTROLES_MAX]
    return out, refuses


def demander(commit, fichiers, presents):
    noms, liens, calcules, doutes, source, controles, refuses = {}, {}, {}, {}, "", {}, 0
    for dit in modules.rassembler("impact", commit, tuple(fichiers), delai=DELAI) if modules.branches("impact") else ():
        dit = _table(dit)
        for nom, lieux in _table(dit.get("composants")).items():
            for lieu in lieux if isinstance(lieux, (list, tuple)) else (lieux,):
                ou = _lieu(lieu, fichiers, presents)
                if ou and _mot(nom) and len(noms) < NOMS_MAX:
                    noms[ou] = _mot(nom)
                else:
                    refuses += 1
        for lien in _liste(dit.get("liens")):
            de, vers = (_lieu(lien.get(cle), fichiers, presents) for cle in ("de", "vers")) if isinstance(lien, dict) else (None, None)
            if de and vers and de != vers and len(liens) < LIENS_MAX:
                liens[de, vers] = _mot(lien.get("raison"))
            else:
                refuses += 1
        controles, faux = _controles(dit.get("controles"), controles)
        refuses += faux
        if graphe := _table(dit.get("graphe")):
            surs, supposes, faux = _graphe(commit, graphe, fichiers, presents)
            calcules, doutes, refuses = {**calcules, **surs}, {**doutes, **supposes}, refuses + faux
            source = _mot(graphe.get("source")) or source
    if refuses:
        commun.dire(f"module (impact) : {refuses} noms, liens ou contrôles laissés de côté (absents de ce commit, ou mal écrits)")
    return Dit(noms, liens, calcules, doutes, source, controles)
