"""Ce commit de la branche principale a-t-il déjà été vérifié, à l'octet près ? Lancé par le travail « Preuve » de la CI (.github/workflows/tests.yml).

Une PR se vérifie sur sa fusion avec la branche principale. Son passage laisse un artefact au nom de l'arbre git de cette fusion ; si le commit
qui arrive sur la branche principale a ce même arbre, le même contenu serait rejoué par le même workflow : rien à y apprendre.

La preuve n'est pas l'artefact seul, que le passage d'un fork peut poser aussi : c'est un passage de CE workflow, pour une PR dont la branche est
dans CE dépôt (y pousser demande le droit d'écrire), réussi et complet. Au moindre doute, une réponse illisible comprise : tout se joue."""

import json
import os
import subprocess

WORKFLOW = ".github/workflows/tests.yml"
COMPLET = {"Python 3.11", "Installation"}


def api(route):
    return json.loads(subprocess.run(["gh", "api", route], check=True, capture_output=True, text=True, timeout=30).stdout)


def passage(ou, arbre):
    """Le numéro d'un passage qui a vérifié cet arbre en entier, ou None."""
    for artefact in api(f"repos/{ou}/actions/artifacts?name=arbre-{arbre}&per_page=100")["artifacts"]:
        origine = artefact["workflow_run"]
        if artefact["name"] != f"arbre-{arbre}" or artefact["expired"] or not origine["repository_id"] or origine["head_repository_id"] != origine["repository_id"]:
            continue
        vu = api(f"repos/{ou}/actions/runs/{origine['id']}")
        if (vu["event"], vu["path"], vu["status"], vu["conclusion"]) != ("pull_request", WORKFLOW, "completed", "success") or vu["head_repository"]["id"] != vu["repository"]["id"]:
            continue
        travaux = api(f"repos/{ou}/actions/runs/{origine['id']}/jobs?per_page=100")["jobs"]
        if COMPLET <= {t["name"] for t in travaux if t["conclusion"] == "success"}:
            return vu["id"]
    return None


def main():
    try:
        arbre = subprocess.run(["git", "rev-parse", "--verify", "HEAD^{tree}"], check=True, capture_output=True, text=True, timeout=30).stdout.strip()
        vu = passage(os.environ["GITHUB_REPOSITORY"], arbre)
        dit = f"l'arbre {arbre} est celui du passage {vu} : rien à rejouer" if vu else f"aucun passage vert et complet n'a vérifié l'arbre {arbre} : tout se joue"
    except (OSError, ValueError, LookupError, TypeError, subprocess.SubprocessError) as exc:
        vu, dit = None, f"preuve illisible ({type(exc).__name__}) : tout se joue"
    print(dit)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
        f.write(f"deja={'oui' if vu else 'non'}\n")


if __name__ == "__main__":
    main()
