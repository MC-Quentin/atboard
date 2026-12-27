"""Avant une poussée (`[pr] validation`) : le changement apporté à une PR déjà validée la remet d'abord en brouillon.

Le crochet git `pre-push` du projet (installation/crochets.py) lance `atboard hook-pousser` avant que rien ne parte. Là et pas dans la
page, parce qu'un message ne dit pas s'il demande un changement ou pose une question ; une poussée, si. Une question ne pousse rien : la PR
reste prête et sa CI ne repasse pas. Un changement pousse : redevenue brouillon à temps, la PR ne lance pas de CI pour lui.

Restent prêtes, sans nouvelle validation (`change`) :
- la poussée qui n'apporte que la branche principale, conflits réglés compris, par une fusion ou un rebase. Ce qu'une fusion change au-delà de ses conflits
  n'en fait pas partie : une correction glissée dans ce commit-là est un changement ;
- la correction d'une CI en échec, tant que le code du site que porte la PR ne bouge pas (la règle de pr/rendu.py). Un projet qui ne
  déclare pas de site ne dit pas ce qui se regarde : c'est alors à l'agent de le savoir, sa consigne le lui demande.

Le crochet n'arrête jamais une poussée, et il n'est pas partout : un dépôt garde les siens, l'installateur d'un projet pose le sien. GitHub
peut aussi se taire à cet instant. Le suivi des PR refait donc la même lecture après coup, toutes les trois minutes (`rattraper`) : une
CI a pu partir pour rien, mais une version que le propriétaire n'a pas vue ne reste pas validée. La consigne de l'agent lui dit aussi de le
faire lui-même (taches/lancement.py)."""

import os
import subprocess
import sys

from atboard.pr import github, regles, rendu, validation
from atboard.socle import commun, depot, reglages

CHAMPS = "number,state,isDraft,headRefOid,statusCheckRollup"
NEUF = "cette poussée apporte un changement"
PANNES = (OSError, RuntimeError, ValueError, subprocess.SubprocessError)
DU_CROCHET = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_PREFIX")  # git les donne à ses crochets : ils mèneraient ailleurs nos appels


def _ecart(ancienne, nouvelle):
    """({commits perdus}, {commits neufs}) entre deux têtes, hors de la branche principale et des fusions ; un commit rejoué tel quel par un rebase n'en est
    pas un. Chacun par son auteur, son heure et son titre, qu'un rebase garde. None : git ne sait pas."""
    dit = depot.essayer("log", "--left-right", "--cherry-pick", "--no-merges", "--format=%m%an%x1f%at%x1f%s", f"{ancienne}...{nouvelle}", f"^{reglages.ORIGINE}", cwd=reglages.MAIN)
    return None if dit is None else tuple({l[1:] for l in dit.splitlines() if l[:1] == cote} for cote in "<>")


def _meme_contenu(a, b):
    arbres = [depot.essayer("rev-parse", "--verify", "-q", f"{x}^{{tree}}", cwd=reglages.MAIN) for x in (a, b)]
    return arbres[0] is not None and arbres[0] == arbres[1]


def _que_main(ancienne, nouvelle):
    """`nouvelle` est-elle ce que git ferait seul d'`ancienne` et de la branche principale qu'elle contient ? Seuls les fichiers en conflit peuvent en différer."""
    fait = subprocess.run(["git", "merge-tree", "--write-tree", "--name-only", "--no-messages", "-z", ancienne, rendu.depart(nouvelle)], cwd=reglages.MAIN, capture_output=True, timeout=30)
    if fait.returncode not in (0, 1):
        return False
    arbre, *conflits = [x for x in os.fsdecode(fait.stdout).split("\0") if x]
    differe = depot.essayer("diff-tree", "-r", "-z", "--no-renames", "--name-only", arbre, nouvelle, cwd=reglages.MAIN, texte=False)
    return differe is not None and {x for x in os.fsdecode(differe).split("\0") if x} <= set(conflits)


def change(ci, validee, ancienne, nouvelle):
    """Ce que cette poussée change à ce que le propriétaire a validé, en mots ; None : rien, la PR reste prête. `ci` : celle de l'ancienne tête."""
    if _meme_contenu(ancienne, nouvelle):
        return None  # les mêmes commits rangés ou dits autrement
    ecart = _ecart(ancienne, nouvelle)
    if ecart is None:
        return NEUF
    perdus, neufs = ecart
    if perdus == neufs and _que_main(ancienne, nouvelle):  # aucun, par une fusion ; les mêmes, par un rebase
        return None
    if ci == "echec" or validee.get("repare") and ci != "ok":  # `repare` : une seconde poussée de la même correction, sa CI à peine repartie
        return None if rendu.tient(validee["sha"], nouvelle) else "cette correction change du code du site qu'il a essayé"
    return NEUF


def _couvrir(numero, ci, tete):
    if ci == "echec":
        validation.ajouter(numero, repare=True)
    validation.couvrir(numero, tete)


def _en_brouillon(numero):
    """Lève si GitHub refuse : la note reste alors, et `rattraper` recommence."""
    commun.sh("gh", "pr", "ready", str(numero), "--undo", *depot.depot_gh(), timeout=40)
    validation.oublier(numero)


def _du_projet(adresse):
    """Cette poussée va-t-elle au dépôt de la PR ? Une sauvegarde ailleurs peut porter une branche du même nom."""
    nom = depot.nom_dans(adresse)
    if nom:
        return nom.lower() == depot.nom_github().lower()
    return adresse == (depot.essayer("remote", "get-url", "--push", "origin", cwd=reglages.MAIN) or "").strip()  # un hôte renommé dans ssh, un chemin


def cmd_hook_pousser(argv):
    """<adresse du dépôt visé> <ref de GitHub> <commit qu'il a> <commit qui part> : ce que git dit à son crochet."""
    if len(argv) != 4 or not argv[1].startswith("refs/heads/") or not argv[3].strip("0"):
        return 0  # une étiquette, ou une branche qu'on supprime
    for nom in DU_CROCHET:
        os.environ.pop(nom, None)
    adresse, ref, ancienne, nouvelle = argv
    trouvee = validation.de_la_branche(ref.removeprefix("refs/heads/"))
    if not trouvee or not _du_projet(adresse):  # le cas ordinaire : rien n'est demandé à GitHub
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
    ci = regles.ci_state(pr)
    quoi = change(ci, validee, ancienne, nouvelle)
    if not quoi:
        _couvrir(numero, ci, nouvelle)
        return 0
    try:
        _en_brouillon(numero)
    except PANNES as exc:
        commun.dire(f"atboard : la PR #{numero} n'a pas pu revenir en brouillon ({str(exc)[-200:]}) ; le suivi des PR recommence dans quelques minutes.")
        return 0
    commun.dire(f"atboard : le propriétaire avait validé la PR #{numero}, et {quoi} : elle revient en brouillon, sa CI ne repart pas. "
                "Travail fini, dis-lui quoi essayer et arrête-toi : c'est lui qui la valide de nouveau.")  # fmt: skip
    return 0


def rattraper(prs, suivi):
    """(le suivi des PR) Une PR validée dont la tête est arrivée sans que le crochet la lise : même règle, après coup. `suivi` : l'état du tour
    précédent, où se lit la CI de la tête d'avant. Une PR remise en brouillon l'est aussi dans `prs` : ce tour n'annonce pas l'autre."""
    for pr in prs:
        numero, validee = pr["number"], validation.de(pr["number"])
        if not validee or pr["state"] != "OPEN" or pr["isDraft"] or pr["headRefOid"] in validation.couvertes(validee):
            continue  # le cas ordinaire
        try:
            tete, avant = github.fetch_pr_head(pr), suivi.get(str(numero)) or {}
            if not tete:
                continue  # pas encore arrivée ici : au tour suivant
            ci = avant.get("ci") if avant.get("sha") in validation.couvertes(validee) else None
            if not change(ci, validee, validation.couvertes(validee)[-1], tete):
                _couvrir(numero, ci, tete)
                continue
            vue = depot.gh("pr", "view", str(numero), *depot.depot_gh(), "--json", CHAMPS)  # la liste a quelques secondes : il a pu valider celle-ci
            if vue and vue["state"] == "OPEN" and not vue["isDraft"] and vue["headRefOid"] == tete and validation.de(numero) == validee:
                _en_brouillon(numero)
                pr["isDraft"] = True
        except PANNES as exc:  # au tour suivant : la note est toujours là
            print(f"PR #{numero}, validée à une autre version : {type(exc).__name__} : {str(exc)[-200:]}", file=sys.stderr)
