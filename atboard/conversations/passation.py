"""Ce qu'un agent doit savoir pour prendre la suite d'un autre : la consigne de départ de la tâche, et ses derniers échanges.

Sa conversation est neuve, et personne d'autre que l'outil ne peut lui dire ce qui s'est dit avant : « applique la deuxième » ne veut
rien dire à qui n'a pas lu les deux propositions. Les échanges se lisent dans tous les journaux du worktree, quel que soit le compte."""

from atboard.conversations import fil, transcription

ECHANGES = 12  # les derniers, tous comptes confondus
DEPART, DERNIER, AUTRE, PLACE = 4000, 4000, 1500, 10000  # caractères : la consigne, le dernier échange, chacun des autres, tous ensemble
PLAFOND = 96 << 20
OUVRE, FERME = "<echanges>", "</echanges>"  # la page les retire avec ce qu'ils entourent (transcription.ATBOARD_AVANT)


def _paroles(faits):
    """Ce qu'ils se sont dit, les messages que l'agent n'a pas encore pris compris : [{id, qui, texte, fichiers…}]."""
    return [m for m in fil.messages(faits, True)[0] if m["qui"] in ("moi", "agent") and m["texte"].strip()]


def _coupe(texte, place):
    """Le début et la fin d'un texte trop long : une proposition finit souvent par ce qu'elle demande."""
    texte = texte.strip().replace(FERME, "(fin des échanges)")
    return texte if len(texte) <= place else f"{texte[: place * 2 // 3].rstrip()}\n[…]\n{texte[-(place // 3) :].lstrip()}"


def _depart(journaux, connue):
    """La première demande, en entier si son journal est encore là ; sinon ce que la fiche de la tâche en a gardé (`connue`)."""
    datees = sorted((transcription.debut(j[3]) or float("inf"), j[3]) for j in journaux)
    for _, fichier in datees[:1]:
        with open(fichier, "rb") as f:
            dite = next((m["texte"] for m in _paroles(transcription.lire_faits(f.read(transcription.BLOC * 4))) if m["qui"] == "moi"), "")
        serre = lambda x: " ".join(x.split())[:80]  # noqa: E731
        if dite and (not connue or serre(dite) == serre(connue)):
            return dite
    return connue


def _derniers(journaux):
    paroles = []
    for _, taille, _, fichier in sorted(journaux, reverse=True):  # du plus récent au plus ancien, jusqu'à en avoir assez
        faits, _ = transcription.remonter(fichier, taille, lambda x: len(_paroles(x)) > ECHANGES, PLAFOND)
        paroles = _paroles(faits) + paroles
        if len(paroles) >= ECHANGES:
            break
    return paroles[-ECHANGES:]


def recit(chemin, connue=""):
    """La consigne de départ et les derniers échanges, prêts à précéder le premier message ; « » s'il ne s'est rien dit ici."""
    journaux = transcription.journaux(chemin)
    try:
        depart, paroles = _depart(journaux, (connue or "").strip()), _derniers(journaux)
    except OSError:  # un journal parti pendant qu'on le lit
        depart, paroles = (connue or "").strip(), []
    paroles = [m for m in paroles if m["texte"] != depart]
    dits, reste = [], PLACE
    for rang, m in enumerate(reversed(paroles)):
        place = min(DERNIER if rang == 0 else AUTRE, reste)
        if place < 200:
            break
        texte = _coupe(m["texte"], place)
        reste -= len(texte)
        qui = "L'agent" if m["qui"] == "agent" else "Le propriétaire, sans réponse encore" if m["id"].startswith("file-") else "Le propriétaire"
        dits.insert(0, f"— {qui} :\n{texte}")
    morceaux = [f"Consigne de départ :\n{_coupe(depart, DEPART)}"] if depart else []
    if dits:
        morceaux.append("Derniers échanges, avec l'agent d'avant, du plus ancien au plus récent :\n" + "\n".join(dits))
    return "\n".join((OUVRE, "\n\n".join(morceaux), FERME)) if morceaux else ""
