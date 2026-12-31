"""Les adresses de ce que touche une PR, au propriétaire seul. Aucune n'écrit, ni dans le dépôt ni ailleurs.

    GET /__versions/impact/resumes?tetes=<sha>,<sha>…     {resumes: {sha: les comptes, ou null : illisible}, attend: [sha…]} : tout de suite,
                                                          avec ce qui est déjà su ; le reste se calcule, la page le redemande
    GET /__versions/impact/detail?tete=<sha>              tout ce que touche ce commit ; 202 : pas encore prêt
    GET /__versions/impact/fichier?tete=<sha>&chemin=     un fichier : ce qu'il utilise, qui l'utilise

`tete` est un commit entier ; `chemin` ne sert qu'à retrouver un nom dans la liste des fichiers de ce commit : inconnu, il répond 404."""

import re
import subprocess
import urllib.parse

from atboard.impact import calcul, graphe
from atboard.socle import commun, depot, modules

ICI = "/__versions/impact/"
RESERVE = (403, {"erreur": "réservé au compte du propriétaire"})
INCONNU = (404, {"erreur": "inconnu"})
ILLISIBLE = (500, {"erreur": "le dépôt ne se lit pas pour l'instant"})
ATTEND = (202, {"etat": "en_cours"})
TETES_MAX = 60
PATIENCE = 6  # secondes : au-delà, la page dit que ça vient et redemande
SHA = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")


def brancher():
    modules.route("GET", ICI, lire)


def _resumes(dit):
    tetes = [x for x in dict.fromkeys(dit("tetes").split(",")) if SHA.fullmatch(x)][:TETES_MAX]
    sus = calcul.demander(tetes) if tetes else {}
    return 200, {"resumes": {tete: vu and vu["resume"] for tete, (fini, vu) in sus.items() if fini}, "attend": [tete for tete, (fini, _) in sus.items() if not fini]}


def _detail(dit):
    tete = dit("tete")
    if not SHA.fullmatch(tete):
        return INCONNU
    fini, vu = calcul.demander([tete], PATIENCE, devant=True)[tete]
    return (200, vu) if vu else ILLISIBLE if fini else ATTEND


def _fichier(dit):
    tete = dit("tete")
    if not SHA.fullmatch(tete) or not depot.has_commit(tete):
        return INCONNU
    vu = graphe.de(tete).fiche(dit("chemin"))
    return (200, vu) if vu else INCONNU


def lire(handler, adresse):
    if not handler.proprietaire:
        return handler.send(*RESERVE)
    faire = {"resumes": _resumes, "detail": _detail, "fichier": _fichier}.get(adresse[len(ICI):])
    if not faire:
        return handler.send(*INCONNU)
    demande = urllib.parse.parse_qs(handler.path.partition("?")[2])
    try:
        return handler.send(*faire(lambda cle: (demande.get(cle) or [""])[0]))
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as exc:
        commun.dire(f"impact : {type(exc).__name__} : {str(exc)[:300]}")
        return handler.send(*ILLISIBLE)
