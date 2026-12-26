"""Avant une poussée (`[pr] validation`) : le changement apporté à une PR déjà validée la remet d'abord en brouillon.

Le crochet git `pre-push` du projet (installation/crochets.py) lance `atboard hook-pousser` avant que rien ne parte. Là et pas dans la
page, parce qu'un message ne dit pas s'il demande un changement ou pose une question ; une poussée, si. Une question ne pousse rien : la PR
reste prête et sa CI ne repasse pas. Un changement pousse : redevenue brouillon à temps, la PR ne lance pas de CI pour lui.

Restent prêtes, sans nouvelle validation (`change`) :
- la poussée qui n'apporte que main, conflits réglés compris, par une fusion ou un rebase ;
- la correction d'une CI en échec, tant que le code du site que porte la PR ne bouge pas (la règle de pr/rendu.py). Un projet qui ne
  déclare pas de site ne dit pas ce qui se regarde : c'est alors à l'agent de le savoir, sa consigne le lui demande.

Le crochet n'arrête jamais une poussée. GitHub muet, ou crochet pas posé (un dépôt qui a les siens) : la consigne de l'agent lui dit de le
faire lui-même (taches/lancement.py), et la page conseille de toute façon l'aperçu d'une version que le propriétaire n'a pas ouverte."""

import os
import subprocess

from atboard.pr import regles, rendu, validation
from atboard.socle import commun, depot, reglages

CHAMPS = "number,state,isDraft,headRefOid,statusCheckRollup"
NEUF = "cette poussée apporte un changement"
DU_CROCHET = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_PREFIX")  # git les donne à ses crochets : ils mèneraient ailleurs nos appels


def _ecart(ancienne, nouvelle):
    """({commits perdus}, {commits neufs}) entre deux têtes, hors de main et des fusions ; un commit rejoué tel quel par un rebase n'en est
    pas un. Chacun par son auteur, son heure et son titre, qu'un rebase garde. None : git ne sait pas."""
    dit = depot.essayer("log", "--left-right", "--cherry-pick", "--no-merges", "--format=%m%an%x1f%at%x1f%s", f"{ancienne}...{nouvelle}", "^origin/main", cwd=reglages.MAIN)
    return None if dit is None else tuple({l[1:] for l in dit.splitlines() if l[:1] == cote} for cote in "<>")


def _meme_contenu(a, b):
    arbres = [depot.essayer("rev-parse", "--verify", "-q", f"{x}^{{tree}}", cwd=reglages.MAIN) for x in (a, b)]
    return arbres[0] is not None and arbres[0] == arbres[1]


def _en_conflit(commit):
    fait = subprocess.run(["git", "merge-tree", "--write-tree", "--name-only", "--no-messages", "origin/main", commit], cwd=reglages.MAIN, capture_output=True, timeout=30)
    return fait.returncode == 1


def change(pr, validee, ancienne, nouvelle):
    """Ce que cette poussée change à ce que le propriétaire a validé, en mots ; None : rien, la PR reste prête."""
    ecart = _ecart(ancienne, nouvelle)
    if ecart is None:
        return None if _meme_contenu(ancienne, nouvelle) else NEUF
    perdus, neufs = ecart
    if not perdus and not neufs or _meme_contenu(ancienne, nouvelle):
        return None  # main seule, ou les mêmes commits rangés autrement
    if perdus == neufs and rendu.depart(ancienne) != rendu.depart(nouvelle) and _en_conflit(ancienne):
        return None  # un rebase sur main, qui a réglé leur conflit
    ci = regles.ci_state(pr)
    if ci == "echec" or validee.get("repare") and ci != "ok":  # `repare` : une seconde poussée de la même correction, sa CI à peine repartie
        return None if rendu.tient(validee["sha"], nouvelle) else "cette correction change du code du site qu'il a essayé"
    return NEUF


def cmd_hook_pousser(argv):
    """<ref de GitHub> <commit qu'il a> <commit qui part> : ce que git dit à son crochet."""
    if len(argv) != 3 or not argv[0].startswith("refs/heads/") or not argv[2].strip("0"):
        return 0  # une étiquette, ou une branche qu'on supprime
    for nom in DU_CROCHET:
        os.environ.pop(nom, None)
    ref, ancienne, nouvelle = argv
    trouvee = validation.de_la_branche(ref.removeprefix("refs/heads/"))
    if not trouvee:  # le cas ordinaire : rien n'est demandé à GitHub
        return 0
    numero, validee = trouvee
    a_la_main = f"si c'est un changement, `gh pr ready {numero} --undo` avant de pousser."
    pr = depot.gh("pr", "view", str(numero), *depot.depot_gh(), "--json", CHAMPS)
    if not pr:
        commun.dire(f"atboard : la PR #{numero} est validée et GitHub ne répond pas ; {a_la_main}")
        return 0
    if pr["state"] != "OPEN" or pr["isDraft"]:
        validation.oublier(numero)  # fermée, ou déjà remise en brouillon par l'agent
        return 0
    quoi = change(pr, validee, ancienne, nouvelle)
    if not quoi:
        if regles.ci_state(pr) == "echec":
            validation.ajouter(numero, repare=True)
        return 0
    try:
        commun.sh("gh", "pr", "ready", str(numero), "--undo", *depot.depot_gh(), timeout=40)
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        commun.dire(f"atboard : la PR #{numero} n'a pas pu revenir en brouillon ({str(exc)[-200:]}).")
        return 0
    finally:
        validation.oublier(numero)  # ce qui part n'est plus ce qu'il a validé, même si GitHub a refusé
    commun.dire(f"atboard : le propriétaire avait validé la PR #{numero}, et {quoi} : elle revient en brouillon, sa CI ne repart pas. "
                "Travail fini, dis-lui quoi essayer et arrête-toi : c'est lui qui la valide de nouveau.")  # fmt: skip
    return 0
