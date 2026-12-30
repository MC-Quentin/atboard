"""Ce qui s'est dit, pour l'agent qui prend la suite d'un autre : la consigne de départ, ce que le propriétaire a tranché, les derniers échanges.

Sa conversation est neuve, et personne d'autre que l'outil ne peut lui dire ce qui s'est dit avant : « applique la deuxième » ne veut
rien dire à qui n'a pas lu les deux propositions. Les échanges se lisent dans tous les journaux du worktree, quel que soit le compte, et
dans la copie durable (copie.py) quand un journal n'est plus là. Ce qui les précède, la fiche de la tâche et l'état de Git, vient de
contexte/passation.py ; sans fiche, ce récit suffit."""

import os

from atboard.conversations import copie, fil, transcription
from atboard.socle import commun

ECHANGES = 12  # les derniers, tous comptes confondus
DEPART, DERNIER, AUTRE, PLACE = 4000, 4000, 1500, 10000  # caractères : la consigne, le dernier échange, chacun des autres, tous ensemble
TRANCHE = 2000  # caractères : ses réponses plus anciennes aux questions à choix, les plus récentes d'abord
PLAFOND = 96 << 20
OUVRE, FERME = "<echanges>", "</echanges>"  # la page les retire avec ce qu'ils entourent (transcription.ATBOARD_AVANT)


def _dite(m):
    """Un message et ses mots : ceux d'une réponse à une question à choix sont dans `reponses`, pas dans son texte."""
    return {**m, "texte": "\n".join(f"{q} → {r}" for q, r in m["reponses"])} if m.get("reponses") else m


def _paroles(faits):
    """Ce qu'ils se sont dit, les messages que l'agent n'a pas encore pris compris : [{id, qui, texte, fichiers…}]."""
    return _parlees(fil.messages(faits, True)[0])


def _parlees(messages):
    return [m for m in map(_dite, messages) if m["qui"] in ("moi", "agent", "reponse") and m["texte"].strip()]


def _coupe(texte, place):
    """Le début et la fin d'un texte trop long : une proposition finit souvent par ce qu'elle demande."""
    texte = texte.strip().replace(FERME, "(fin des échanges)")
    return texte if len(texte) <= place else f"{texte[: place * 2 // 3].rstrip()}\n[…]\n{texte[-(place // 3) :].lstrip()}"


def _depart(journaux, connue, gardees):
    """La première demande, en entier si la copie ou son journal est encore là ; sinon ce que la fiche de la tâche en a gardé (`connue`)."""
    serre = lambda x: " ".join(x.split())[:80]  # noqa: E731

    def premier_journal():
        for _, fichier in sorted((transcription.debut(j[3]) or float("inf"), j[3]) for j in journaux)[:1]:
            with open(fichier, "rb") as f:
                return _paroles(transcription.lire_faits(f.read(transcription.BLOC * 4)))
        return []

    for lire in (lambda: gardees, premier_journal):  # la copie d'abord : elle remonte plus loin que les journaux qui restent
        dite = next((m["texte"] for m in lire() if m["qui"] == "moi"), "")
        if dite and (not connue or serre(dite) == serre(connue)):
            return dite
    return connue


def _derniers(journaux, gardees):
    paroles = []
    for _, taille, _, fichier in sorted(journaux, reverse=True):  # du plus récent au plus ancien, jusqu'à en avoir assez
        faits, _ = transcription.remonter(fichier, taille, lambda x: len(_paroles(x)) > ECHANGES, PLAFOND)
        paroles = _paroles(faits) + paroles
        if len(paroles) >= ECHANGES:
            break
    if len(paroles) < ECHANGES:  # un journal effacé par son programme
        vues, debut = {m["id"] for m in paroles}, paroles[0]["t"] if paroles else float("inf")
        paroles = [m for m in gardees if m["id"] not in vues and m["t"] <= debut] + paroles
    return paroles[-ECHANGES:]


def _tranche(gardees, montres):
    """Ce qu'il a répondu à des questions à choix, avant les derniers échanges : une décision ne se perd pas parce qu'elle est ancienne."""
    dites, reste = [], TRANCHE
    for m in reversed([m for m in gardees if m["qui"] == "reponse" and m["id"] not in montres]):
        texte = f"- {_coupe(' '.join(m['texte'].split()), 400)}"
        reste -= len(texte)
        if reste < 0:
            break
        dites.insert(0, texte)
    return dites


def recit(chemin, connue=""):
    """La consigne de départ, ce qu'il a tranché et les derniers échanges, prêts à précéder le premier message ; « » s'il ne s'est rien dit ici."""
    journaux, connue, gardees = transcription.journaux(chemin), (connue or "").strip(), []
    try:
        copie.garder(chemin)
        gardees = _parlees(copie.messages(os.path.basename(chemin.rstrip("/"))))
    except OSError as exc:  # l'état ne s'écrit pas : les journaux suffisent
        commun.dire(f"copie des échanges : {type(exc).__name__}")
    try:
        depart, paroles = _depart(journaux, connue, gardees), _derniers(journaux, gardees)
    except OSError:  # un journal parti pendant qu'on le lit
        depart, paroles = connue, []
    paroles = [m for m in paroles if m["texte"] != depart]
    dits, reste = [], PLACE
    for rang, m in enumerate(reversed(paroles)):
        place = min(DERNIER if rang == 0 else AUTRE, reste)
        if place < 200:
            break
        texte = _coupe(m["texte"], place)
        reste -= len(texte)
        qui = "L'agent" if m["qui"] == "agent" else "Le propriétaire répond" if m["qui"] == "reponse" else "Le propriétaire, sans réponse encore" if m["id"].startswith("file-") else "Le propriétaire"
        dits.insert(0, f"— {qui} :\n{texte}")
    morceaux = [f"Consigne de départ :\n{_coupe(depart, DEPART)}"] if depart else []
    if tranche := _tranche(gardees, {m["id"] for m in paroles[len(paroles) - len(dits) :]}):
        morceaux.append("Ce que le propriétaire a répondu plus tôt, question → réponse :\n" + "\n".join(tranche))
    if dits:
        morceaux.append("Derniers échanges, avec l'agent d'avant, du plus ancien au plus récent :\n" + "\n".join(dits))
    return "\n".join((OUVRE, "\n\n".join(morceaux), FERME)) if morceaux else ""
