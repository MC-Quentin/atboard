"""Les chantiers et les discussions, dans le service de la page ; au propriétaire seul, lecture comprise :

    GET  /__versions/chantiers/<id>     sa fiche, ses tâches vives et finies, ce qu'une tâche finie pourrait y laisser
    POST /__versions/chantiers/<geste>  {"id", …} ; rend le chantier tel qu'il est ensuite, ou {"parti": true}
         creer {"nom"}   renommer {"nom"}   ranger   rouvrir   rattacher {"tache"} (sans "id" : la tâche n'est plus d'aucun)
         remonter {"tache", "ref"}   et ceux d'une fiche (contexte.py) : ajouter, corriger, verifier, retirer

Dans les données de la page : `chantiers`, [{id, nom, range, taches}] ; `discussions`, {ouvertes, lecture}. Une discussion ouverte a la forme d'une
branche qui n'aurait que sa tâche ; tout ce qui parle à une tâche lui parle aussi (echanges.py), et `terminer` l'archive."""

import json
import urllib.parse

from atboard.chantiers import registre, transmettre
from atboard.jetons import releve
from atboard.socle import commun, depot, modules, systeme
from atboard.taches import discussions
from atboard.taches import registre as fiches
from atboard.versions import cartes, contexte, gardees, quotas

ICI = "/__versions/chantiers/"
GESTES = {
    "creer": lambda ident, data: registre.ouvrir(data.get("nom"))["id"],
    "renommer": lambda ident, data: registre.renommer(ident, data.get("nom")),
    "ranger": lambda ident, data: registre.ranger(ident),
    "rouvrir": lambda ident, data: registre.ranger(ident, False),
    "rattacher": lambda ident, data: registre.rattacher(str(data.get("tache") or ""), ident),
    "remonter": lambda ident, data: transmettre.remonter(ident, data.get("tache"), data.get("ref")),
}


def brancher():
    modules.route("GET", ICI, lire)
    modules.route("POST", ICI, ecrire)
    modules.brancher("donnees", _donnees)


def _ouvertes():
    vues = depot.discussions()
    if not vues:
        return []
    procs, resume, lus = systeme.processes()[0], releve.lire(), quotas.quotas()
    out = []
    for d in vues:
        reg = fiches.reg_read(d["nom"])
        tache = cartes.de_base(d["nom"], d["chemin"], reg, procs, resume, lus)
        conv = tache["conversation"] or {}
        out.append({"nom": f"discussion/{d['nom']}", "discussion": True, "genre": "discussion", "compte": conv.get("compte") or tache["compte"],
                    "date": conv.get("dernier") or tache["cree"], "tache": tache})  # fmt: skip
    return sorted(out, key=lambda x: -(x["date"] or 0))


def _donnees(donnees):
    donnees["chantiers"] = [{k: c[k] for k in ("id", "nom", "range", "taches")} for c in registre.lister()]
    donnees["discussions"] = {"ouvertes": _ouvertes(), "lecture": discussions.promesses()}


def _montrer(chantier):
    return {**{k: chantier[k] for k in ("id", "nom", "cree", "range")}, **contexte.points(chantier), "taches": transmettre.taches(chantier), "remontent": transmettre.a_remonter(chantier)}


def lire(handler, adresse):
    if not handler.proprietaire:
        return handler.send(*contexte.RESERVE)
    chantier = registre.lire(urllib.parse.unquote(adresse[len(ICI):]))
    return handler.send(200, _montrer(chantier)) if chantier else handler.send(*contexte.INCONNU)


def _faire(quoi, ident, data):
    """L'identifiant du chantier que ce geste laisse devant le propriétaire."""
    if quoi in contexte.GESTES:
        if not registre.lire(ident):
            raise ValueError("chantier inconnu")
        contexte.GESTES[quoi](registre.cle(ident), data)
        return ident
    rendu = GESTES[quoi](ident, data)
    return rendu if quoi == "creer" else ident


def ecrire(handler, adresse):
    corps = handler.read_body()
    if corps is None:
        return None
    quoi = adresse[len(ICI):]
    try:
        data = json.loads(corps)
        ident = str(data.get("id") or "")
    except (ValueError, AttributeError):
        return handler.send(400, {"erreur": "demande illisible"})
    if quoi not in GESTES and quoi not in contexte.GESTES:
        return handler.send(*contexte.INCONNU)
    try:
        chantier = registre.lire(_faire(quoi, ident, data))
    except ValueError as exc:
        return handler.send(400, {"erreur": str(exc)})
    except OSError as exc:
        commun.dire(f"chantier : {type(exc).__name__}")
        return handler.send(500, {"erreur": "pas enregistré : réessaie"})
    gardees.expire_payload()
    return handler.send(200, _montrer(chantier) if chantier else {"parti": True})
