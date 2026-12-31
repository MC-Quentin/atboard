"""Ce que le projet dit de sa production, croisé avec le registre d'Atboard (registre.py) : qui croire, composant par composant.

    1. un seul des deux en parle                              il est cru
    2. ils disent le même commit                              rien à trancher
    3. le projet a interrogé sa production (`vu`) après la note du registre       le projet est cru : c'est la production qui parle
    4. l'un dit le commit, l'autre seulement la même version  le commit complète la version
    5. le plus ancien des deux dires est une étape déjà passée du plus récent     le plus récent est cru, l'autre n'est qu'en retard
       (son commit est dans l'historique du plus récent, ou ce dernier l'a noté avant), ou le plus récent note un retour en arrière
    6. un jour au moins les sépare                            le plus récent est cru
    7. tout le reste : la même version pour deux commits, deux commits sans lien notés le même jour, une bascule échouée en route,
       le dire le plus récent sans commit                     rien n'est affirmé : « contenu inconnu », et la page dit qui dit quoi

Dans le doute la page ne montre pas de liste : une liste fausse ferait livrer, ou oublier, ce qu'il ne faut pas."""

from atboard.livraison import contenu
from atboard.socle import commun, depot

JOUR = 86400


def _heure(x):
    """Quand ce dire valait : le moment où la production a été interrogée, s'il est donné, sinon celui de la livraison."""
    vu = x.get("vu")
    return max(x["date"], vu) if isinstance(vu, (int, float)) and not isinstance(vu, bool) else x["date"]


def _dit(x, commit):
    return " ".join(m for m in (commun.court(str(x.get("version") or ""), 40), commit[:7] if commit else "sans dire le commit") if m)


def _trancher(projet, registre, passes):
    """(le dire retenu, pourquoi aucun des deux ne l'est). `passes` : {« projet » ou « registre » : les commits qu'il a dits de ce composant}."""
    p, r = contenu.reel(projet), contenu.reel(registre)
    if registre.get("doute"):
        return (projet, None) if _heure(projet) > registre["date"] and p else (None, registre["doute"])
    interroge = isinstance(projet.get("vu"), (int, float)) and _heure(projet) > registre["date"]
    if p and (p == r or interroge):
        return projet, None
    memes = bool(projet.get("version")) and str(projet["version"]) == str(registre.get("version"))
    doute = f"le projet dit {_dit(projet, p)}, le registre d'Atboard dit {_dit(registre, r)}"
    if memes:
        return (None, doute) if p and r else ({**projet, "livre": p or r}, None) if p or r else (projet, None)
    if interroge:
        return projet, None
    du_projet = _heure(projet) > registre["date"]
    recent, ancien, le_recent = (projet, r, p) if du_projet else (registre, p, r)
    if not le_recent:
        return None, doute
    depasse = not ancien or any(ancien.startswith(x) for x in passes["projet" if du_projet else "registre"] if len(x) >= 7) or depot.est_ancetre(ancien, le_recent)
    if depasse or recent.get("retour") or abs(_heure(projet) - registre["date"]) >= JOUR:
        return recent, None
    return None, doute


def croiser(dites, notees):
    """Les livraisons du projet et celles du registre en une liste. La dernière de chaque composant dont le registre parle y porte `retenue` ;
    `doute` : on ne sait pas ce qui tourne, et voici pourquoi. Sans rien dans le registre, ce que dit le projet passe tel quel."""
    if not notees:
        return dites
    dites = dites if isinstance(dites, list) else []
    du_projet, du_registre, mots, remplacees = contenu.dernieres(dites), contenu.dernieres(notees), [], []
    for composant, note in du_registre.items():
        dit = du_projet.get(composant)
        retenu, doute = (None, note["doute"]) if note.get("doute") else (note, None)
        if dit:
            passes = {qui: {str(x["livre"]) for x in liste if isinstance(x, dict) and x.get("composant") == composant and x.get("livre")} for qui, liste in (("projet", dites), ("registre", notees))}
            retenu, doute = _trancher(dit, note, passes)
        if doute:
            mots.append({"composant": composant, "version": str((dit or note).get("version") or ""), "sha": "", "livre": None, "date": max(x["date"] for x in (dit, note) if x), "doute": doute, "retenue": True})
        else:
            mots.append({**retenu, "retenue": True})
            remplacees.append(note if retenu is note else dit)
    # L'historique : ce que le registre a de plus que le projet, sans redire la même livraison.
    connues = {(x.get("composant"), x.get(cle)) for x in dites if isinstance(x, dict) for cle in ("livre", "version") if x.get(cle)}
    neuves = [x for x in notees if x.get("sha") and not {(x["composant"], x["livre"]), (x["composant"], x["version"])} & connues]
    return [x for x in (*dites, *neuves) if not any(x is y for y in remplacees)] + mots
