"""Ce qui passe d'un chantier à ses tâches, et retour.

Vers une tâche : la fiche du chantier et le nom de ses autres tâches, au départ et à chaque changement d'agent (taches/lancement.py). La taille
est bornée : ce qui sert le moins à la suite cède d'abord, comme dans la fiche d'une tâche. Une conversation qui continue ne la reçoit pas une
seconde fois ; `atboard chantier` la montre telle qu'elle est maintenant.

Vers le chantier : rien d'office. Ce qu'une tâche finie a décidé, ou laissé à vérifier, s'y propose ; le propriétaire choisit."""

import os

from atboard.chantiers import registre
from atboard.contexte import archives, fiche
from atboard.socle import commun, depot, reglages

OUVRE, FERME = "<chantier>", "</chantier>"  # la conversation les retire (conversations/transcription.py, BLOCS)
PLACE, AUTRES, LIGNE = 4000, 12, 140  # caractères de la fiche ; autres tâches nommées ; caractères d'une ligne
MODE = ("Tu travailles pour le chantier « {nom} », plus grand que ta tâche. Voici ce qu'il a retenu, que toutes ses tâches reçoivent : des "
        "renseignements et des décisions à respecter, pas une demande de plus. Ta part est dans la demande, et elle seule.")  # fmt: skip
REMONTENT = ("decision", "reste")  # ce qu'une tâche finie peut laisser à son chantier


def taches(chantier):
    """[{nom, titre, finie, t, pr, commit, discussion}] : ses tâches, la dernière rattachée d'abord. Une tâche qui n'a rien laissé n'y est plus."""
    finies = {x["nom"]: x for x in archives.lister()}
    out = []
    for nom in reversed(chantier["taches"]):
        fin = finies.get(nom)
        if fin:
            out.append({"nom": nom, "finie": True, **{k: fin[k] for k in ("titre", "t", "pr", "commit", "discussion")}})
        elif (declare := commun.lire_json(f"{reglages.REGISTRE}/{nom}.json")) or os.path.isdir(depot.place(nom)):
            out.append({"nom": nom, "finie": False, "titre": archives.titre(nom, declare), "t": None, "pr": None, "commit": None, "discussion": bool(declare.get("discussion"))})
    return out


def texte(chantier, sauf="", place=PLACE):
    """Le chantier tel qu'un agent le lit."""
    dite = fiche.en_texte(registre.cle(chantier["id"]), place=place, suite="chantier")
    autres = [x for x in taches(chantier) if x["nom"] != sauf]
    etat = lambda x: ", ".join(filter(None, ("discussion" if x["discussion"] else "", f"PR #{x['pr']}" if x["pr"] else "", "finie" if x["finie"] else "en cours")))  # noqa: E731
    lignes = [f"- {commun.court(x['titre'], LIGNE)} ({etat(x)})" for x in autres[:AUTRES]]
    if len(autres) > AUTRES:
        lignes.append(f"- et {len(autres) - AUTRES} de plus")
    return "\n".join(x for x in (dite, fiche.net("Ses autres tâches :\n" + "\n".join(lignes)) if lignes else "") if x)


def bloc(tache):
    """Le bloc à joindre au premier message d'une session neuve, ou « ». Un chantier illisible n'empêche jamais une tâche de partir."""
    try:
        chantier = registre.de(tache)
        if not chantier:
            return ""
        return "\n".join(x for x in (OUVRE, fiche.net(MODE.format(nom=chantier["nom"])), texte(chantier, tache), FERME) if x)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        commun.dire(f"chantier de {tache} pas transmis : {type(exc).__name__}")
        return ""


def a_remonter(chantier):
    """[{tache, titre, points}] : ce que ses tâches finies ont décidé ou laissé à vérifier, et que sa fiche n'a pas encore."""
    vus = {(p["source"].get("tache"), p["source"].get("ref")) for p in chantier["points"] if isinstance(p.get("source"), dict)}
    dits = {(p["genre"], p["texte"]) for p in chantier["points"]}
    out = []
    for x in taches(chantier):
        points = [{k: p[k] for k in ("id", "genre", "texte", "par", "t")} for p in fiche.ouverts(fiche.lire(x["nom"])) if x["finie"] and p["genre"] in REMONTENT
                  and (x["nom"], p["id"]) not in vus and (p["genre"], p["texte"]) not in dits]  # fmt: skip
        if points:
            out.append({"tache": x["nom"], "titre": x["titre"], "points": points})
    return out


def remonter(ident, tache, ref):
    """Le propriétaire garde ce point pour le chantier : il y entre tel quel, avec qui l'a dit et la tâche d'où il vient."""
    chantier = registre.lire(ident)
    point = next((p for x in a_remonter(chantier) if x["tache"] == tache for p in x["points"] if p["id"] == ref), None) if chantier else None
    if not point:
        raise ValueError("ce point n'est plus à remonter")
    return fiche.ajouter(registre.cle(ident), point["genre"], point["texte"], point["par"], source={"tache": tache, "ref": ref})
