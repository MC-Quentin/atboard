"""À qui confier une relecture : de préférence à un fournisseur qui n'a pas écrit ce code, un autre modèle voit ce que l'auteur n'a pas vu.

Un conseil, jamais un départ : la relecture reste à la demande du propriétaire, et il la confie à qui il veut."""

import time

from atboard.jetons import releve
from atboard.moteurs import quotas
from atboard.relecture import relecteurs
from atboard.socle import commun, comptes, connecteurs, depot, reglages


def conseiller(auteurs, releves):
    """{relecteur, raison}, ou None : auteur inconnu, ou aucun autre fournisseur n'a de quota connu. `auteurs` : les comptes qui ont travaillé à
    cette PR ; `releves` : quotas.quotas(). De plusieurs, le premier dans l'ordre des réglages (`[relecture] relecteur` d'abord)."""
    ont_ecrit = [connecteurs.CONNECTEURS[c].nom for c in dict.fromkeys(comptes.connecteur(a) for a in auteurs if a)]
    if not ont_ecrit:
        return None
    pauses, now = commun.lire_json(reglages.PAUSES), time.time()
    for r in relecteurs.disponibles():
        lu = releves.get(r)
        if connecteurs.CONNECTEURS[comptes.connecteur(r)].nom in ont_ecrit or pauses.get(r, 0) > now or not lu or now - lu["releve"] > quotas.RECENT:
            continue
        limite = quotas.serree(lu, comptes.defaut(r)["modele"])
        if limite and limite.part < quotas.BIENTOT:
            return {"relecteur": r, "raison": f"{commun.enumerer(ont_ecrit)} {'ont' if len(ont_ecrit) > 1 else 'a'} écrit ce code ; {reglages.RELECTEURS[r]} a utilisé {round(limite.part)} % {limite.dite}"}
    return None


def compte_de(branche, pr, tache):
    """Le compte qui porte une branche : celui de la conversation en cours, à défaut celui du lancement ; sans worktree ici, Codex
    s'il l'a poussée (sa branche commence par « codex/ », ou sa PR est de son application) et s'il sert ici ; None si on ne sait pas."""
    if tache:
        return (tache.get("conversation") or {}).get("compte") or tache.get("compte")
    auteur = ((pr or {}).get("author") or {}).get("login") or ""
    return "codex" if reglages.CODEX_ACTIF and (branche.startswith("codex/") or "codex" in auteur.lower()) else None


def de_la_pr(branche, pr, tache):
    """Le conseil pour cette PR, le même dans la page et pour `atboard relire`. Y ont travaillé ceux de sa tâche, finie ou non ; `tache` : ce qu'on en
    sait tant que son worktree existe, {compte, conversation ?, jetons ?}."""
    vues = tache.get("jetons") if tache else releve.de_pr(releve.lire(), branche, time.time())
    return conseiller([compte_de(branche, pr, tache), *(x["compte"] for x in (vues or {}).get("lignes") or [])], quotas.quotas())


def de_ce_numero(numero):
    """Le même, pour qui n'a que le numéro de la PR ; None aussi quand GitHub ne répond pas."""
    pr = depot.gh("pr", "view", str(numero), *depot.depot_gh(), "--json", "headRefName,author")
    if not pr:
        return None
    branche = pr["headRefName"]
    nom = next((w["nom"] for w in depot.worktrees() if w["branche"] == branche), None)
    fiche = commun.lire_json(f"{reglages.REGISTRE}/{nom}.json") if nom else {}
    return de_la_pr(branche, pr, {"compte": fiche.get("compte"), "jetons": releve.de_tache(releve.lire(), nom)} if nom else None)
