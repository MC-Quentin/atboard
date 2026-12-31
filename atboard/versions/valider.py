"""« Valider » (`[pr] validation`) : le propriétaire a essayé une PR en brouillon ; il la passe en prête, et sa CI part.

Le geste porte sur le commit qu'il a vu, et lui seul. Ni le risque ni l'aperçu ne sont exigés ici : la CI du projet peut poser l'étiquette de
risque elle-même, et la fusion, un second geste, demande ce qui manque encore (pr/regles.py). Ce qu'il valide se note dans pr/validation.py.

    atboard valider <N° de PR>              dit ce qui serait validé, et la commande qui le fait
    atboard valider <N° de PR> <commit>     valide ce commit-là"""

import contextlib
import json
import os
import subprocess
import time

from atboard.ci import lieux
from atboard.pr import decider, regles, tests, validation
from atboard.socle import cache, commun, depot, reglages
from atboard.versions import apercus, gardees

CHAMPS = "number,title,url,state,isDraft,headRefName,headRefOid,baseRefName,isCrossRepository,mergeable"
BOUGE = "la PR a changé depuis : regarde sa dernière version"
MUET = "GitHub ne répond pas ; recommence dans un instant"
# Passée en prête, puis plus rien : le suivi des PR relit ce qui est noté (pr/pousser.py, `rattraper`) et défait ce qui n'est pas cette version.
A_VERIFIER = "GitHub ne répond plus, et rien ne dit que c'est bien cette version qui est passée en prête. C'est revérifié tout seul dans quelques minutes : une autre version reviendrait en brouillon"
RESTEE = f"{BOUGE}. GitHub n'a pas voulu la remettre en brouillon : c'est retenté tout seul dans quelques minutes"
ESSAIS, PAUSE = 3, 2  # relire la PR juste après le geste, et les secondes entre deux essais


def _gh(*args, delai=40):
    """Ce qu'a fait `gh`, ou None : pas de réponse, et le geste a peut-être eu lieu quand même."""
    try:
        return subprocess.run(["gh", "pr", *args, *depot.depot_gh()], cwd=reglages.MAIN, capture_output=True, text=True, timeout=delai)
    except (OSError, subprocess.SubprocessError):
        return None


def _lire(numero, essais=1):
    """La PR telle que GitHub la connaît à l'instant, ou None."""
    for reste in reversed(range(essais)):
        fait = _gh("view", str(numero), "--json", CHAMPS, delai=20)
        if fait and fait.returncode == 0:
            with contextlib.suppress(ValueError):
                return json.loads(fait.stdout)
        if reste:
            time.sleep(PAUSE)
    return None


def valider(numero, tete):
    """None, ou pourquoi rien n'est validé. `tete` : le commit entier qu'il a vu."""
    if type(numero) is not int or numero <= 0:
        return "PR inconnue"
    pr = _lire(numero)
    if not pr:
        return "PR introuvable, ou GitHub ne répond pas"
    refus = decider.pas_a_essayer(pr, decider.taches())
    if refus or not tete or pr["headRefOid"] != tete:
        return refus or BOUGE
    # Noté AVANT le geste : quoi qu'il arrive ensuite, le suivi des PR sait quelle version il a vue, et défait la validation d'une autre.
    vu = tete in apercus.previews_opened()
    validation.noter(numero, pr["headRefName"], tete, vu)
    refus, garder = _passer_en_prete(numero, tete)
    if garder:
        validation.noter(numero, pr["headRefName"], tete, vu)  # de nouveau : une poussée au même instant a pu l'oublier
    else:
        validation.oublier(numero)
    if not refus:  # ses tests passent peut-être ailleurs que chez GitHub
        tests.tenir([{**pr, "isDraft": False}])
    cache.oublier("prs")
    gardees.expire_payload()
    return refus


def _passer_en_prete(numero, tete):
    """(None une fois vu sur GitHub que la PR est prête à CE commit, sinon pourquoi pas ; vrai si la note reste : validée, ou une autre version
    est peut-être prête)."""
    fait = _gh("ready", str(numero))
    if fait and fait.returncode:
        return f"GitHub a refusé : {(fait.stderr or fait.stdout).strip()[-300:]}", False
    # GitHub ne sait pas ne passer en prête que CE commit : une poussée arrivée entre la lecture et le geste le défait.
    apres = _lire(numero, ESSAIS)
    if not apres:
        return A_VERIFIER, True
    if apres["isDraft"]:  # le geste n'a pas pris, ou la poussée d'un changement vient de le défaire
        return MUET if apres["headRefOid"] == tete and not fait else BOUGE, False
    if apres["headRefOid"] == tete:
        return None, True
    defait = _gh("ready", str(numero), "--undo")
    return (BOUGE, False) if defait and not defait.returncode else (RESTEE, True)


def _par_un_agent():
    ici = os.path.realpath(os.getcwd()) + "/"
    return bool(os.environ.get("CLAUDECODE")) or ici.startswith(tuple(os.path.realpath(p) + "/" for p in reglages.WT_PREFIXES))


def cmd_valider(argv):
    numero = argv[0].lstrip("#") if argv else ""
    if not numero.isdigit() or len(argv) > 2:
        commun.die(f"usage : {commun.commande()} valider <N° de PR> [<commit>]")
    if _par_un_agent():  # il arrête une méprise ; ce n'est pas une barrière, un agent a les droits de la machine
        commun.die("valider est le geste du propriétaire, qui a essayé la PR : depuis la page, ou son terminal hors du worktree d'une tâche.", 1)
    pr = _lire(int(numero))
    if not pr:
        commun.die(f"PR #{numero} introuvable, ou GitHub ne répond pas.", 1)
    if len(argv) == 1:
        refus = decider.pas_a_essayer(pr, decider.taches())
        if refus:
            commun.die(f"PR #{numero} : {refus}.", 1)
        print(f"PR #{numero} « {pr['title']} », à essayer au commit {pr['headRefOid'][:12]} ({pr['url']}).\n"
              f"Essayée, elle se valide par : {commun.commande()} valider {numero} {pr['headRefOid'][:12]}")  # fmt: skip
        return 0
    vu = argv[1].lower()
    refus = valider(int(numero), pr["headRefOid"]) if len(vu) >= 7 and pr["headRefOid"].startswith(vu) else BOUGE
    if refus:
        commun.die(f"PR #{numero} pas validée : {refus}.", 1)
    print(f"PR #{numero} validée à {pr['headRefOid'][:12]} : elle est prête. " +
          (f"Sa CI passera une fois son conflit avec {reglages.BRANCHE} réglé." if pr.get("mergeable") == "CONFLICTING" else f"Ses tests passent sur {lieux.nom(lieux.de(pr))}." if regles.hors_de_github(pr) else "Sa CI part, si le projet en a une qui n'a pas déjà tourné."))  # fmt: skip
    return 0
