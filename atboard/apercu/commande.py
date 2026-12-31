"""`atboard apercu` : le même geste pour la page, une personne au terminal et un agent. Une version déjà servie se rend tout de suite ;
sinon elle se prépare, une fois, quel que soit le nombre de demandes.

Un module qui ne sert qu'un commit (apercu/etat.py) a apporté SA commande `apercu` : elle reçoit tout ce qui suit, tel quel. L'outil
n'y ajoute que `--json`, devant une tâche, une PR, une branche ou un commit."""

import argparse
import importlib
import json
import re

from atboard.apercu import etat, ouverts
from atboard.pr import github
from atboard.socle import commun, depot, modules, reglages

SANS = "ce projet n'a pas d'aperçu"
MOTS = {"pret": "prêt", "preparation": "en préparation", "echec": "échec"}


# ── Quelle version ─────────────────────────────────────────────────────────────────────────────


def _sha(ref):
    return depot.git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", check=False, timeout=10)


def _de_la_pr(pr):
    sha = github.fetch_pr_head(pr)
    if not sha:
        raise RuntimeError(f"la tête de la PR #{pr['number']} est introuvable")
    branche = None if pr.get("isCrossRepository") else pr["headRefName"]
    return {"sha": sha, "branche": branche, "pr": pr["number"], "libelle": f"#{pr['number']} · {pr['headRefName'].removeprefix('tache/')}"}


def _de_la_branche(nom):
    """La version que la page montre de cette branche : la tête de sa PR ouverte ; sinon ce qui est poussé, ou le travail local s'il
    est plus avancé. None si elle n'existe pas."""
    local, distant = _sha(f"refs/heads/{nom}"), _sha(f"refs/remotes/origin/{nom}")
    if not local and not distant:
        return None
    pr = github.prs().get(nom)
    if pr and pr["state"] == "OPEN" and not pr.get("isCrossRepository"):
        return _de_la_pr(pr)
    sha = local if local and (not distant or depot.est_ancetre(distant, local)) else distant
    return {"sha": sha, "branche": nom, "pr": None, "libelle": nom.removeprefix("tache/")}


def trouver(cible):
    """{sha, branche, pr, libelle} d'une tâche, d'une PR (« 12 », « #12 »), d'une branche ou d'un commit."""
    if cible == reglages.BRANCHE:  # ce que sert l'app du projet : l'arbre principal
        return {"sha": _sha(f"refs/heads/{cible}"), "branche": cible, "pr": None, "libelle": cible}
    if re.fullmatch(r"#\d+|\d{1,6}", cible):
        pr = depot.gh("pr", "view", cible.lstrip("#"), *depot.depot_gh(), "--json", "number,headRefName,headRefOid,isCrossRepository")
        if not pr:
            raise RuntimeError(f"PR {cible} introuvable")
        return _de_la_pr(pr)
    if not re.fullmatch(r"[0-9a-f]{40}", cible):
        tache = next((wt for wt in depot.worktrees() if wt["nom"] == cible), None)
        trouvee = _de_la_branche(tache["branche"] if tache and tache["branche"] else cible)
        if trouvee:
            return trouvee
    if not depot.has_commit(cible):
        raise RuntimeError(f"« {cible} » n'est ni une tâche, ni une PR, ni une branche, ni un commit d'ici")
    sha = _sha(cible)
    refs = depot.git("for-each-ref", f"--points-at={sha}", "--format=%(refname)", "refs/heads", "refs/remotes/origin", check=False).split()
    noms = [n for n in (re.sub(r"^refs/(heads|remotes/origin)/", "", ref) for ref in refs) if n not in (reglages.BRANCHE, "HEAD") and not n.startswith("pr/")]
    return {"sha": sha, "branche": noms[0] if noms else None, "pr": None, "libelle": noms[0].removeprefix("tache/") if noms else sha[:7]}


# ── Le geste ───────────────────────────────────────────────────────────────────────────────────


def _dire(x):
    """Ce qu'un programme lit d'un aperçu. `adresse` : seulement quand quelque chose y répond."""
    adresse = x.get("adresse")
    servi = x.get("etat") == "pret" or x.get("servi")
    return {"etat": x.get("etat"), "adresse": (adresse if adresse.startswith("http") else ouverts.url(adresse)) if adresse and servi else None, "sha": x.get("sha"),
            "etape": x.get("etape") if x.get("etat") == "preparation" else None, "libelle": x.get("libelle"), "message": x.get("message") if x.get("etat") == "echec" else None}  # fmt: skip


def _de_l_ancien(voulu, commande):
    """Le même geste devant un module qui ne sert qu'un commit : sa commande, celle qu'appelle la page."""
    vu = etat.constater()
    if vu.get("sha") == voulu["sha"] and vu.get("etat") in ("pret", "preparation"):
        return vu
    module, _, fonction = commande.partition(":")
    code = getattr(importlib.import_module(module), fonction)([voulu["sha"], "--detache"])
    if code:
        raise RuntimeError(f"le module du projet a refusé (code {code})")
    vu = etat.constater()
    return vu if vu.get("sha") == voulu["sha"] else {**voulu, "etat": "preparation"}


def ancienne():
    """La commande « apercu » d'un module qui ne sert qu'un commit ; None : celle de l'outil suffit, ou il n'y a pas d'aperçu."""
    return None if modules.plusieurs_apercus() else modules.commandes().get("apercu", (None,))[0]


def ouvrir(cible, ancienne=None, **options):
    """`cible` : ce qu'on en a tapé, ou ce que `trouver` en a déjà rendu."""
    voulu = cible if isinstance(cible, dict) else trouver(cible)
    if reglages.APP_MAIN and voulu["sha"] == _sha(f"refs/heads/{reglages.BRANCHE}"):  # l'app du projet le sert déjà
        return {**voulu, "etat": "pret", "adresse": reglages.APP_MAIN}
    return _de_l_ancien(voulu, ancienne) if ancienne else ouverts.demander(**voulu, **options)


def _fermer(cible, tout):
    if tout == bool(cible):
        raise RuntimeError(f"dis lequel : {reglages.NOM} apercu stop <tâche, PR, branche ou commit>, ou --tout")
    if tout:
        for x in ouverts.constater()["apercus"]:
            ouverts.fermer(x["sha"])
        return "aperçus éteints"
    # Un aperçu ouvert se ferme par ce qu'il est, même si sa branche ou sa PR a avancé ou disparu depuis.
    def vise(x):
        noms = (x["sha"], x["branche"], (x["branche"] or "").removeprefix("tache/"), x["pr"] and str(x["pr"]))
        return cible.lstrip("#") in noms or reglages.SHA_RE.match(cible) and x["sha"].startswith(cible)

    siens = [x["sha"] for x in ouverts.constater()["apercus"] if vise(x)]
    faits = [ouverts.fermer(sha) for sha in siens or [trouver(cible)["sha"]]]
    return "aperçu éteint" if any(faits) else "aucun aperçu ouvert de cette version"


def _montrer(x):
    dit = _dire(x)
    print(" · ".join(mot for mot in (MOTS.get(dit["etat"], dit["etat"]), (dit["sha"] or "")[:8], dit["libelle"], dit["etape"], dit["adresse"], dit["message"]) if mot))


def cmd_apercu(argv):
    seul = ancienne()
    if not seul and not modules.plusieurs_apercus():
        raise RuntimeError(SANS)
    if seul and ("--json" not in argv or "stop" in argv):
        module, _, fonction = seul.partition(":")
        return getattr(importlib.import_module(module), fonction)(argv)
    p = argparse.ArgumentParser(prog=commun.nommer("atboard apercu"))
    p.add_argument("cible", nargs="?", help="une tâche, une PR, une branche ou un commit ; « stop » éteint la suivante")
    p.add_argument("a_fermer", nargs="?")
    p.add_argument("--json", action="store_true")
    p.add_argument("--refaire", action="store_true")
    p.add_argument("--tout", action="store_true")
    p.add_argument("--personne", action="store_true", help=argparse.SUPPRESS)  # la page : quelqu'un attend devant
    p.add_argument("--detache", action="store_true", help=argparse.SUPPRESS)  # celle de l'autre protocole : toujours vrai ici
    a = p.parse_args(argv)
    if a.a_fermer and a.cible != "stop" or a.tout and a.cible != "stop":
        p.error("une seule version à la fois")
    try:
        with commun.sortie_reservee():
            if a.cible == "stop":
                fait = _fermer(a.a_fermer, a.tout)
            elif a.cible:
                x = ouvrir(a.cible, seul, **({} if seul else {"personne": a.personne, "refaire": a.refaire}))
            else:
                vus = [etat.constater()] if seul else ouverts.constater()["apercus"]
                vus = [v for v in vus if v.get("sha")]
    except RuntimeError as exc:
        if not a.json:
            raise
        print(json.dumps({"etat": "echec", "adresse": None, "sha": None, "message": str(exc)}, ensure_ascii=False))
        return 1
    if a.cible == "stop":
        print(json.dumps({"etat": "aucun"}) if a.json else fait)
        return 0
    if not a.cible:
        if a.json:
            print(json.dumps({"apercus": [_dire(v) for v in vus], "max": 1 if seul else ouverts.maximum()}, ensure_ascii=False))
        else:
            for v in vus:
                _montrer(v)
            if not vus:
                print("Aucun aperçu ouvert.")
        return 0
    if a.json:
        print(json.dumps(_dire(x), ensure_ascii=False))
    else:
        _montrer(x)
        if x["etat"] == "echec":
            print(f"Pour le retenter : {commun.commande()} apercu {a.cible} --refaire")
    return 1 if x["etat"] == "echec" else 0
