"""Où en est l'agent, en une phrase : l'étape qu'il s'est donnée, si son programme la dit ; sinon l'action en cours, et ce qu'il a écrit
qu'il allait faire. Rien n'est déduit : ni étape inventée, ni raison supposée."""

import re

from atboard.conversations import presentation
from atboard.moteurs.faits import A_FAIRE, AVANCEES, EN_COURS
from atboard.socle import commun

LISTE = re.compile(r"(?:[-*+•|>#]|\d+[.)])\s|\|")
PHRASE = re.compile(r"(?<=[.!?…:])[»”\")*_]*\s+(?=[^\s?!:;»])")


def etape(faits):
    """{"texte", "rang", "total"} de l'étape en cours, ou None. Une liste que l'agent n'a pas touchée depuis son dernier tour est peut-être
    celle d'une autre demande : elle ne se montre pas. `rang` et `total` manquent quand le début de la liste est trop loin pour être lu."""
    liste, neuves, touchee, coupee = {}, {}, False, False  # {numéro: [texte, texte au présent, état]}
    for f in faits:
        if f[0] == "fin":
            touchee = False
        elif f[0] == "etapes":
            liste, touchee, coupee = {rang: [texte, "", etat] for rang, (texte, etat) in enumerate(f[1]) if etat}, True, False
        elif f[0] == "etape":
            _, action, numero, dit = f
            touchee = True
            if numero is None:  # posée ; le résultat de l'action dira son numéro
                neuves[action] = [dit["texte"] or "", dit["actif"] or "", A_FAIRE]
            elif action is not None:
                if action in neuves:
                    liste[numero] = neuves.pop(action)
            elif dit["etat"] == "deleted":
                liste.pop(numero, None)
            else:
                coupee = coupee or numero not in liste
                avant = liste.get(numero) or ["", "", ""]
                liste[numero] = [dit["texte"] or avant[0], dit["actif"] or avant[1], dit["etat"] if dit["etat"] in AVANCEES else avant[2]]
    rang = next((k for k, x in enumerate(liste.values(), 1) if x[2] == EN_COURS), None)
    if not touchee or not rang:
        return None
    texte, actif, _ = [*liste.values()][rang - 1]
    if not (texte or actif):
        return None
    return {"texte": commun.court(" ".join((actif or texte).split()), 160), **({} if coupee else {"rang": rang, "total": len(liste)})}


def pourquoi(faits):
    """La dernière phrase qu'il a écrite avant ce qu'il fait, dans ce tour ; None s'il n'a rien dit, ou n'a rien fait depuis."""
    dit = fait = None
    for f in faits:
        if f[0] in ("moi", "fin", "reponse"):
            dit = None
        elif f[0] == "agent":
            dit, fait = f[3], False
        elif f[0] == "outil":
            fait = True
    if not (dit and fait):
        return None
    lignes = [x.strip() for x in re.sub(r"```.*?(?:```|$)", " ", dit, flags=re.S).splitlines() if x.strip()]
    if not lignes or LISTE.match(lignes[-1]):  # la fin d'une liste ou d'un tableau n'annonce rien
        return None
    phrase = PHRASE.split(presentation.allege(lignes[-1]).strip())[-1].strip()
    return commun.court(phrase.rstrip(" :"), 160) or None
