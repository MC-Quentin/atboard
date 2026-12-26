"""« Valider » (`[pr] validation`) : le propriétaire a essayé une PR en brouillon ; il la passe en prête, et sa CI part.

Le geste porte sur le commit qu'il a vu, et lui seul. Ni le risque ni l'aperçu ne sont exigés ici : la CI du projet peut poser l'étiquette de
risque elle-même, et la fusion, un second geste, demande ce qui manque encore (pr/regles.py). Ce qu'il valide se note dans pr/validation.py.

    atboard valider <N° de PR>              dit ce qui serait validé, et la commande qui le fait
    atboard valider <N° de PR> <commit>     valide ce commit-là"""

import json
import os
import subprocess

from atboard.pr import decider, validation
from atboard.socle import cache, commun, depot, reglages
from atboard.versions import apercus, gardees

CHAMPS = "number,title,url,state,isDraft,headRefName,headRefOid,baseRefName,isCrossRepository,mergeable"
BOUGE = "la PR a changé depuis : regarde sa dernière version"


def _gh(*args, delai=40):
    return subprocess.run(["gh", "pr", *args, *depot.depot_gh()], cwd=reglages.MAIN, capture_output=True, text=True, timeout=delai)


def _lire(numero):
    """La PR telle que GitHub la connaît à l'instant, ou None."""
    fait = _gh("view", str(numero), "--json", CHAMPS)
    return json.loads(fait.stdout) if fait.returncode == 0 else None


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
    fait = _gh("ready", str(numero))
    if fait.returncode:
        return f"GitHub a refusé : {(fait.stderr or fait.stdout).strip()[-300:]}"
    # GitHub ne sait pas ne passer en prête que CE commit : une poussée arrivée entre la lecture et le geste le défait.
    apres = _lire(numero)
    if apres and apres["headRefOid"] != tete:
        _gh("ready", str(numero), "--undo")
        return BOUGE
    validation.noter(numero, pr["headRefName"], tete, tete in apercus.previews_opened())
    cache.oublier("prs")
    gardees.expire_payload()
    return None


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
    print(f"PR #{numero} validée à {pr['headRefOid'][:12]} : elle est prête, " + ("sa CI passera une fois son conflit avec main réglé." if pr.get("mergeable") == "CONFLICTING" else "sa CI part."))
    return 0
