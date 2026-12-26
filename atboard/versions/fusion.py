"""Fusionner une PR : tout est revérifié sur GitHub à l'instant, par les règles de pr/regles.py."""

import json
import re
import subprocess

from atboard.pr import conflits, github, regles, rendu
from atboard.socle import cache, commun, reglages
from atboard.versions import apercus, echanges, gardees, installation, publication


CONFLIT_GH = re.compile(r"cannot be cleanly created|merge conflict", re.I)
# Ce que `gh` dit en anglais d'une fusion refusée, et ce qu'il y a à faire.
REFUS_GH = ((re.compile(r"head (branch|commit|sha)\b.*\b(modified|match|changed)|expected head", re.I), "la PR a changé depuis : relis sa carte"),
            (re.compile(r"policy prohibits|protected branch|required status|review is required", re.I), "les règles de la branche main, sur GitHub, ne sont pas remplies"),
            (re.compile(r"could not resolve host|timeout|timed out|connection|HTTP 5\d\d", re.I), "GitHub ne répond pas : réessaie dans un instant"))  # fmt: skip


def refus_de_github(dit):
    return next((clair for motif, clair in REFUS_GH if motif.search(dit)), f"GitHub refuse : {dit[-300:]}" if dit else "GitHub refuse, sans dire pourquoi")


def en_conflit(siens):
    """Ce que la page en reçoit : elle propose de le faire régler par l'agent, et la carte le dit dès la prochaine lecture."""
    cache.oublier("prs")
    gardees.expire_payload()
    return {"conflit": siens[:20]}, f"elle est en conflit avec main{f' ({conflits.nommer(siens)})' if siens else ''}"


def merge_pr(number, tete, regarde, accord, installer=False, malgre=False):
    """Squash dans main de la tête que le propriétaire a confirmée, tout étant revérifié sur GitHub à l'instant. Ensuite le
    dépôt principal (`reglages.MAIN`) suit main tout de suite et, si la PR change l'installation de l'outil, celle-ci part.
    ({conversation, installation}, erreur) : conversation, voir close_conversation ; installation : « lancee », « ratee », « attente »
    (le bouton ne l'annonçait pas : la page propose « Installer ») ou None. En conflit avec main : ({conflit : ses fichiers}, erreur)."""
    if not isinstance(number, int) or isinstance(number, bool) or number <= 0:
        return None, "PR inconnue"
    done = subprocess.run(["gh", "pr", "view", str(number), "--json",
                           "number,state,isDraft,headRefName,headRefOid,baseRefName,isCrossRepository,statusCheckRollup,labels"],
                          cwd=reglages.MAIN, capture_output=True, text=True, timeout=40)  # fmt: skip
    if done.returncode != 0:
        return None, "PR introuvable"
    pr = json.loads(done.stdout)
    head = github.fetch_pr_head(pr)
    files = github.pr_files(head)
    refusal = regles.merge_refusal(pr, tete, regarde, accord, apercus.previews_opened(), files, rendu.examiner(pr, head), malgre)
    if refusal:
        return None, refusal
    siens = conflits.avec_main(head)  # avant d'essayer : GitHub ne dirait pas où
    if siens:
        return en_conflit(siens)
    done = subprocess.run(["gh", "pr", "merge", str(number), "--squash", "--match-head-commit", pr["headRefOid"]],
                          cwd=reglages.MAIN, capture_output=True, text=True, timeout=90)  # fmt: skip
    if done.returncode != 0:
        dit = (done.stderr or done.stdout).strip()
        return en_conflit(conflits.avec_main(head)) if CONFLIT_GH.search(dit) else (None, refus_de_github(dit))
    subprocess.Popen([reglages.ATBOARD, "sync-main"], cwd=reglages.MAIN, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for cle in ("prs", "remote"):  # main a bougé : l'état des autres PR ouvertes se redemande
        cache.oublier(cle)
    publication.oublier()  # la page propose la mise à jour sans attendre
    gardees.expire_payload()
    closed = echanges.close_conversation(pr)
    return {"conversation": closed, "installation": mettre_en_service(number, installer) if regles.installe(files) else None}, None


def mettre_en_service(number, installer):
    """En dernier : l'installation redémarre cette page. La PR est fusionnée, rien ici ne doit la dire en échec."""
    if installer is not True:
        return "attente"
    try:
        err = installation.demander(number)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        err = type(exc).__name__
    if err:
        commun.dire(f"installation après la PR #{number} : {err}")
    return "ratee" if err else "lancee"
