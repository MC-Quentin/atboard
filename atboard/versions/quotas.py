"""Les quotas des comptes, pour la page : ce qui en est relevé (moteurs/quotas.py), ce qu'une tâche en risque, et quel compte proposer."""

from atboard.contexte import archives
from atboard.jetons import releve
from atboard.moteurs import choix
from atboard.moteurs import quotas as moteur
from atboard.socle import comptes, reglages
from atboard.versions import gardees


def refresh_quotas():
    """Au plus toutes les 10 min par compte. À l'essai : la page en service les relève déjà, on lit les siens."""
    if not reglages.ESSAI and moteur.relever():
        gardees.expire_payload()


def _genre(fin):
    return "discussion" if fin.get("discussion") else "pr" if fin["pr"] else "commit" if fin["commit"] else "reponse"


def quotas():
    return moteur.quotas()


def redemander():
    moteur.redemander()


def propositions(lus, resume):
    """{genre de tâche: {compte: ce qui vaudrait mieux que lui}}, pour les genres que dit le départ d'une tâche ; « » : on ne sait pas lequel.
    « discussion » : seulement un compte qu'on sait tenir en lecture seule."""
    habitudes = releve.habitudes(resume, {fin["nom"]: _genre(fin) for fin in archives.lister()})
    return {genre: {c: p for c in comptes.tous() if (p := choix.proposer(c, lus, habitudes=habitudes.get(genre), genre=bool(genre), lecture=genre == "discussion"))}
            for genre in ("", "reponse", "commit", "pr", "discussion")}  # fmt: skip


def d_une_tache(lus, conversation, compte, lecture=False):
    """{part, fin, dite, autre, phrase} quand le compte qui porte cette tâche arrive au bout de son quota ; None sinon. `lecture` : c'est une
    discussion, qui ne passe qu'à un compte qu'on sait tenir en lecture seule."""
    vu = conversation or {}
    compte, modele = vu.get("compte") or compte, vu.get("modele") or ""
    limite = moteur.bientot(lus.get(compte), modele)
    if not limite:
        return None
    autre = choix.proposer(compte, lus, modele, lecture=lecture)
    return {"compte": compte, "part": round(limite.part), "fin": limite.fin, "dite": limite.dite, **({"autre": autre["compte"], "phrase": autre["phrase"]} if autre else {})}
