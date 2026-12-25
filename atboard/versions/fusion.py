"""Fusionner une PR : tout est revérifié sur GitHub à l'instant, par les règles de pr/regles.py."""

import json
import subprocess

from atboard.pr import github, regles, rendu
from atboard.socle import cache, commun, reglages
from atboard.versions import apercus, echanges, gardees, installation, publication


def merge_pr(number, tete, regarde, accord, installer=False, malgre=False):
    """Fusion dans main (`reglages.FUSION`) de la tête que le propriétaire a confirmée, tout étant revérifié sur GitHub à l'instant. Ensuite le
    dépôt principal (`reglages.MAIN`) suit main tout de suite et, si la PR change l'installation de l'outil, celle-ci part.
    ({conversation, installation}, erreur) : conversation, voir close_conversation ; installation : « lancee », « ratee », « attente »
    (le bouton ne l'annonçait pas : la page propose « Installer ») ou None."""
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
    done = subprocess.run(["gh", "pr", "merge", str(number), f"--{reglages.FUSION}", "--match-head-commit", pr["headRefOid"]],
                          cwd=reglages.MAIN, capture_output=True, text=True, timeout=90)  # fmt: skip
    if done.returncode != 0:
        return None, (done.stderr or done.stdout).strip()[-300:] or "fusion refusée"
    subprocess.Popen([reglages.ATBOARD, "sync-main"], cwd=reglages.MAIN, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    cache.oublier("prs")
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
