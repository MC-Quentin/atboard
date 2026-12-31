"""Les adresses de ce que touche une PR, et de l'explorateur, au propriétaire seul. Aucune n'écrit dans le dépôt ; une seule écrit ailleurs.

    GET /__versions/impact/resumes?tetes=<sha>,<sha>…     {resumes: {sha: les comptes, ou null : illisible}, attend: [sha…]} : tout de suite,
                                                          avec ce qui est déjà su ; le reste se calcule, la page le redemande
    GET /__versions/impact/detail?tete=<sha>&pr=<n>       tout ce que touche ce commit, et ce que le propriétaire y a coché ; 202 : pas encore prêt
    POST /__versions/impact/cocher                        {"pr", "tete", "cle", "fait"} : il a fait ce contrôle à la main sur cette version, ou se reprend
                                                          (pr/a_la_main.py)

    GET /__versions/explorateur/dossier?chemin=           un dossier de la branche principale ; `&branche=` : d'une autre ; `&tete=` : à ce commit,
                                                          celui que rend la première réponse, pour que tout l'écran parle de la même version
    GET /__versions/explorateur/recherche?mot=            les fichiers dont le chemin porte ces mots
    GET /__versions/explorateur/fichier?chemin=           son texte, et ce que la branche y change ; `&montrer=1` : même s'il a l'air de porter un secret
    GET /__versions/explorateur/liens?chemin=             qui l'utilise, ce qu'il utilise, les notes qui le citent ; 202 : pas encore prêt
    GET /__versions/explorateur/histoire?chemin=          ses derniers commits
    GET /__versions/explorateur/composants                les composants et leurs liens ; 202 : pas encore prêt
    GET /__versions/explorateur/entre?de=&vers=           les fichiers par lesquels un composant en utilise un autre

`tete` est un commit entier ; `chemin` ne sert qu'à retrouver un nom dans la liste des fichiers de ce commit : inconnu, il répond 404."""

import json
import re
import subprocess
import urllib.parse

from atboard.impact import calcul, explorer
from atboard.impact.explorer import ATTEND, INCONNU, PATIENCE
from atboard.pr import a_la_main
from atboard.socle import commun, modules

ICI, EXPLORER = "/__versions/impact/", "/__versions/explorateur/"
RESERVE = (403, {"erreur": "réservé au compte du propriétaire"})
ILLISIBLE = (500, {"erreur": "le dépôt ne se lit pas pour l'instant"})
TETES_MAX = 60
SHA = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")


def brancher(expirer=None):
    """`expirer` : ce que la page garde d'une PR n'est plus à jour ; ses contrôles à la main ont changé."""
    calcul.prevenir[:] = [expirer] if expirer else []
    modules.route("GET", ICI, lire)
    modules.route("POST", ICI, ecrire)
    modules.route("GET", EXPLORER, lire)


def _resumes(dit):
    tetes = [x for x in dict.fromkeys(dit("tetes").split(",")) if SHA.fullmatch(x)][:TETES_MAX]
    sus = calcul.demander(tetes) if tetes else {}
    return 200, {"resumes": {tete: vu and vu["resume"] for tete, (fini, vu) in sus.items() if fini}, "attend": [tete for tete, (fini, _) in sus.items() if not fini]}


def _detail(dit):
    tete = dit("tete")
    if not SHA.fullmatch(tete):
        return INCONNU
    fini, vu = calcul.demander([tete], PATIENCE, devant=True)[tete]
    numero = dit("pr")
    return (200, {**vu, "controles": a_la_main.etats(int(numero) if numero.isascii() and numero.isdigit() and len(numero) < 10 else 0, tete)}) if vu else ILLISIBLE if fini else ATTEND


def ecrire(handler, adresse):
    brut = handler.read_body()
    if brut is None:  # la réponse est déjà partie
        return None
    if adresse != f"{ICI}cocher":
        return handler.send(*INCONNU)
    try:
        dit = json.loads(brut or b"{}")
        if not isinstance(dit, dict):
            raise ValueError("demande illisible")
        a_la_main.cocher(dit.get("pr"), dit.get("tete"), dit.get("cle"), dit.get("fait"))
    except (ValueError, OSError) as exc:
        return handler.send(400, {"erreur": str(exc) if isinstance(exc, ValueError) else "l'état ne s'écrit pas"})
    for dire in calcul.prevenir:
        dire()
    return handler.send(200, {"controles": a_la_main.etats(dit["pr"], dit["tete"])})


ADRESSES = {ICI: {"resumes": _resumes, "detail": _detail}, EXPLORER: explorer.ADRESSES}


def lire(handler, adresse):
    if not handler.proprietaire:
        return handler.send(*RESERVE)
    faire = next((siennes.get(adresse[len(ici):]) for ici, siennes in ADRESSES.items() if adresse.startswith(ici)), None)
    if not faire:
        return handler.send(*INCONNU)
    demande = urllib.parse.parse_qs(handler.path.partition("?")[2])
    try:
        return handler.send(*faire(lambda cle: (demande.get(cle) or [""])[0]))
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as exc:
        commun.dire(f"impact : {type(exc).__name__} : {str(exc)[:300]}")
        return handler.send(*ILLISIBLE)
