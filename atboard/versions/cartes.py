"""Ce que montre la carte d'une branche : sa PR, sa tâche, sa conversation ; et l'occupation des comptes."""

import time

from atboard import conversations
from atboard.captures import images
from atboard.contexte import constats
from atboard.jetons import releve
from atboard.pr import decider, regles, tests, validation
from atboard.relecture import conseil, points
from atboard.seuils import regle
from atboard.socle import commun, connecteurs, depot, reglages, systeme
from atboard.socle import comptes as socle_comptes
from atboard.taches import registre, worktrees
from atboard.versions import apercus, quotas


def _validee(pr):
    """La version que couvre sa validation : celle de la PR si rien de neuf n'y est arrivé depuis, sinon celle qu'il avait essayée ; None : aucune."""
    validee = validation.de(pr["number"])
    return None if not validee else pr["headRefOid"] if pr["headRefOid"] in validation.couvertes(validee) else validee["sha"]


def pr_summary(pr, tache=None):
    """Sa PR, telle que la montre la carte. `verifications` : la liste des contrôles, chacun avec son état (pr/controles.py), ceux de la fiche de sa
    `tache` compris ; `controles` : les étapes de sa CI."""
    ouverte = pr["state"] == "OPEN"  # close, elle n'attend plus aucun contrôle
    notes = (commun.lire_json(reglages.SUIVI).get(str(pr["number"])) or {}).get("echecs") or [] if ouverte else []
    return {
        "numero": pr["number"], "titre": pr["title"], "description": conversations.extrait_pr(pr.get("body")), "etat": pr["state"], "brouillon": pr["isDraft"],
        "url": pr["url"], "ci": regles.ci_state(pr) if ouverte else "aucune", "risque": regles.risk_of(pr), "relecture": points.review_of(pr),
        "relecture_demande": points.review_request(pr["number"]) if ouverte else None, "controles": regles.ci_steps(pr) if ouverte else [],
        "fork": bool(pr.get("isCrossRepository")), "tete": pr.get("headRefOid"), "base": pr.get("baseRefName"), "apercu_ouvert": pr.get("headRefOid") in apercus.previews_opened(),
        "auteur": (pr.get("author") or {}).get("login"), "maj": pr.get("updatedAt"), "fusion": pr.get("mergedAt"),
        "ajouts": pr.get("additions"), "retraits": pr.get("deletions"), "fichiers": pr.get("changedFiles"),
        "echecs": regles.failed_checks(pr) if ouverte else [], "refus": regles.refus_de_github(pr) if ouverte else None, "echecs_passes": regles.echecs_passes(pr, notes), "conflit": ouverte and pr.get("mergeable") == "CONFLICTING",
        "tests": tests.montrer(pr) if ouverte else None,
        "validee": _validee(pr) if ouverte and not pr["isDraft"] else None, "verifications": constats.controles(pr, tache) if ouverte else [],
    }  # fmt: skip


def conversation_of(name, path, session, veille=None):
    """Où en est la conversation d'une tâche, pour sa carte. Un journal illisible ne prive pas la page du reste, et son
    contenu ne va pas au journal du service. `veille` : quand l'outil a fermé sa session de lui-même."""
    try:
        found = conversations.situation(path, session, veille)
        return found and {**decider.avec_sa_demande(name, found), "joignable": bool(conversations.joignable(name))}
    except Exception as exc:  # noqa: BLE001
        commun.dire(f"conversation de {name} : {type(exc).__name__}")
        return None


def agents_info(procs, codex_busy):
    """Sessions de tâche par compte, relecture Codex en cours (s'il sert ici), quotas. Un serveur Remote Control n'existe que chez Claude ;
    éteint par le propriétaire, il n'est ni une panne ni une place : ce compte se montre comme s'il n'en avait pas."""
    in_tasks = [(d, acc) for d, acc, argv in procs if d.startswith(reglages.WT_PREFIXES) and "remote-control" not in argv[1:2]]
    comptes = {acc: {"sessions": sum(1 for _, a in in_tasks if a == acc), "capacite": cap if systeme.serveur_voulu(acc) else 0,
                     "serveur": systeme.peuple(reglages.RC_UNITE.format(acc))} for acc, cap in reglages.RC_CAPACITY.items()}  # fmt: skip
    for acc in socle_comptes.autres():
        comptes[acc] = {"sessions": sum(1 for _, a in in_tasks if a == acc), "occupe": codex_busy and acc == connecteurs.CODEX}
    resume, lus = releve.lire(), quotas.quotas()
    for acc, compte in comptes.items():
        compte["conso"] = resume.get("comptes", {}).get(acc)
    return {"comptes": comptes, "quotas": lus, "propositions": quotas.propositions(lus, resume)}


def _taches():
    """Les worktrees de tâche, chacun avec sa branche. Une tâche que le registre connaît y est toujours, même si sa branche n'existe plus :
    elle garde le nom de celle qu'elle a reçue. Un worktree détaché que le registre ne connaît pas (un essai à la main) n'est pas une tâche."""
    return [{**w, "branche": w["branche"] or f"tache/{w['nom']}"} for w in depot.worktrees() if w["branche"] or registre.reg_read(w["nom"])]


def task_worktrees():
    """[(nom, dossier, branche)] des tâches d'ici, HEAD détaché ou non."""
    return [(w["nom"], w["chemin"], w["branche"]) for w in _taches()]


def named(name, path, reg):
    """(titre, description) d'une tâche, pour sa carte : elle dit ce qu'elle change avant même sa PR."""
    try:
        return conversations.presenter(reg, path)
    except Exception as exc:  # noqa: BLE001  un journal illisible ne prive pas la page du reste
        commun.dire(f"titre de {name} : {type(exc).__name__}")
        return None, None


def tenir_corrections(summary, task):
    """Un point confié à l'agent est « en correction » jusqu'à ce que le propriétaire lui demande autre chose : sans cela, un point
    laissé de côté le redeviendrait à chaque tour suivant."""
    remarques = (summary.get("relecture") or {}).get("remarques") or []
    path = next((p for n, p, _ in task_worktrees() if n == task["nom"]), None) if task and any(r["en_cours"] for r in remarques) else None
    autre = conversations.autre_demande(path) if path else 0
    for r in remarques:
        r["en_cours"] = bool(path and r["en_cours"] and r["en_cours"] > autre)


def compte_de(name, pr, task):
    """Le compte qui porte une branche : celui de la conversation en cours, à défaut celui du lancement ; sans worktree ici, Codex
    s'il l'a poussée (sa branche commence par « codex/ », ou sa PR est de son application) et s'il sert ici ; None si on ne sait pas."""
    if task:
        return (task.get("conversation") or {}).get("compte") or task.get("compte")
    author = ((pr or {}).get("author") or {}).get("login") or ""
    return "codex" if reglages.CODEX_ACTIF and (name.startswith("codex/") or "codex" in author.lower()) else None


def relecteur_conseille(name, pr, task, compte):
    """À qui confier de préférence la relecture de cette PR : ceux qui y ont travaillé sont ceux de sa tâche, finie ou non (relecture/conseil.py)."""
    vues = task.get("jetons") if task else releve.de_pr(releve.lire(), name, time.time())
    return conseil.conseiller([compte, *(x["compte"] for x in (vues or {}).get("lignes") or [])], quotas.quotas())


def worktree_info(procs):
    """{branche: {nom, compte, session, conversation, jetons, quota}} des worktrees de tâche. `detachee` : le commit d'un HEAD détaché, et `seuls`,
    combien de ses commits ne sont ni sur sa branche, ni sur GitHub."""
    out, resume, lus = {}, releve.lire(), quotas.quotas()
    for wt in _taches():
        name, branch, reg = wt["nom"], wt["branche"], registre.reg_read(wt["nom"])
        out[branch] = {**de_base(name, wt["chemin"], reg, procs, resume, lus),
                       "rejointe": (reg.get("rejointe") or {}).get("numero"), "posee": (reg.get("posee") or {}).get("tete"),
                       "captures": images.presenter(name), **({"detachee": wt["detachee"], "seuls": worktrees.hors_branche(wt)} if wt["detachee"] else {}),
                       **({"livraison": {}} if reg.get("livraison") else {})}  # fmt: skip
    return out


def de_base(name, path, reg, procs, resume, lus):
    """Ce que toute conversation d'ici a, tâche ou discussion : son nom, son compte, où elle en est, ce qu'elle a coûté, et le quota de son compte
    quand il arrive au bout (`lus` : ceux de tous)."""
    alive = systeme.session_alive(path, procs)
    titre, description = named(name, path, reg)
    jetons, conversation = releve.de_tache(resume, name), conversation_of(name, path, alive, reg.get("veille"))
    return {"nom": name, "titre": titre, "nommee": bool(reg.get("titre")), "description": description, "jetons": jetons, "seuil": regle.situation(name, jetons),
            "cree": commun.epoch(reg.get("cree")) or (jetons or {}).get("debut"), "compte": reg.get("compte"), "session": alive,
            "conversation": conversation, "quota": quotas.d_une_tache(lus, conversation, reg.get("compte"), depot.en_lecture(path))}  # fmt: skip
