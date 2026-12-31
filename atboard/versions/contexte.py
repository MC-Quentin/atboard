"""La fiche d'une tâche et ses échanges gardés, dans le service de la page ; au propriétaire seul, lecture comprise :

    GET  /__versions/contexte/fiche/<tâche>             ses points, et ce que l'outil a constaté
    GET  /__versions/contexte/transmis/<tâche>[/<compte>]   mot pour mot, ce qu'a reçu l'agent en place, ce que recevrait celui qui prendrait la
                                                        suite, et les règles que le projet leur donne à lire
    GET  /__versions/contexte/echanges/<tâche>[/<id>]   ce qui s'est dit, tous agents confondus : la fin, ou ce qui précède ce message
    GET  /__versions/contexte/finies                    les tâches dont le worktree est parti
    POST /__versions/contexte/fiche                     {"tache", "geste", "genre" ou "ref", "texte"} : il la corrige ; rend la fiche
    POST /__versions/contexte/rouvrir                   {"tache", "message"} : ce message rouvre une tâche archivée, dont la page suit le départ"""

import json
import subprocess
import time
import urllib.parse

from atboard import conversations
from atboard.contexte import archives, constats, fiche, passation, regles
from atboard.pr import github
from atboard.socle import commun, depot, modules, reglages
from atboard.taches import depart, lancement, rouvrir, trouver, worktrees
from atboard.versions import echanges, gardees, lancer

ICI = "/__versions/contexte/"
RESERVE = (403, {"erreur": "réservé au compte du propriétaire"})
INCONNU = (404, {"erreur": "inconnu"})
MONTREES = 100  # les tâches finies de la liste ; une plus ancienne s'ouvre depuis sa PR, dans l'historique
GESTES = {
    "ajouter": lambda nom, data: fiche.ajouter(nom, data.get("genre"), data.get("texte"), fiche.LUI),
    "corriger": lambda nom, data: fiche.corriger(nom, data.get("ref"), data.get("texte")),
    "verifier": lambda nom, data: fiche.verifier(nom, data.get("ref")),
    "retirer": lambda nom, data: fiche.regler(nom, data.get("ref"), fiche.LUI),
}


def brancher():
    modules.route("GET", ICI, lire)
    modules.route("POST", ICI, ecrire)
    modules.brancher("donnees", _finies)


def _finies(donnees):
    """Les commits de l'historique qui ont encore leur conversation : par PR, et par commit posé sans PR."""
    toutes = archives.lister()
    donnees["finies"] = {"nombre": len(toutes), "pr": {str(x["pr"]): x["nom"] for x in reversed(toutes) if x["pr"]},
                         "commits": {x["commit"][:12]: x["nom"] for x in toutes if x["commit"]}}  # fmt: skip


def _prs():
    """Les PR par branche, la plus récente de chacune : celles que la page garde, jamais celles d'un seul lancement de la commande."""
    out = {}
    for pr in github.github_prs() or []:
        if not pr.get("isCrossRepository"):
            out.setdefault(pr["headRefName"], pr)
    return out


def _tache(nom):
    """{chemin, nom, branche} de la tâche en cours de ce nom, comme depot.worktrees ; None : elle n'a plus de worktree."""
    chemin = echanges.task_path(nom)
    if chemin and depot.en_lecture(chemin):  # git y répondrait la branche principale
        return {"chemin": chemin, "nom": nom, "branche": None}
    return {"chemin": chemin, "nom": nom, "branche": worktrees.tetes(chemin)[0]} if chemin else None  # la sienne, même HEAD détaché


def points(lue, tete=""):
    """{genres, points} d'une fiche, tels que la page les montre ; celle d'un chantier aussi (chantiers.py)."""
    return {"genres": [[k, titre] for k, (_, titre) in fiche.GENRES.items()],
            "points": [{**{k: p.get(k) for k in ("id", "genre", "texte", "t", "par")}, "preuve": fiche.preuve(p, tete), "rate": (p.get("verifie") or {}).get("code", 0) != 0, "regle": bool(p.get("regle"))}
                       for p in lue["points"]]}  # fmt: skip


def _montrer(nom, wt):
    lue = fiche.lire(nom)
    fin, tete = None if wt else lue.get("fin"), passation.tete(wt["chemin"]) if wt else ""
    vus = constats.de(trouver.pr_de(nom, wt["branche"], _prs()) if wt["branche"] else None) if wt else (fin or {}).get("constats") or []
    return {"tache": nom, **points(lue, tete), "constats": vus, "fin": fin and {**{k: fin.get(k) for k in ("titre", "t", "pr", "commit", "compte", "discussion")}, "rouvrable": not rouvrir.refus(nom)}}


def lire(handler, adresse):
    if not handler.proprietaire:
        return handler.send(*RESERVE)
    quoi, nom, avant = [*map(urllib.parse.unquote, adresse[len(ICI):].split("/", 2)), "", ""][:3]
    if quoi == "finies":
        return handler.send(200, {"finies": archives.lister()[:MONTREES]})
    wt = _tache(nom)  # un nom refusé n'a pas de chemin
    if not wt and not (reglages.NAME_RE.match(nom) and archives.existe(nom)):
        return handler.send(*INCONNU)
    try:
        if quoi == "fiche":
            return handler.send(200, _montrer(nom, wt))
        if quoi == "transmis" and wt:
            projet = reglages.MAIN if depot.en_lecture(wt["chemin"]) else wt["chemin"]  # le dossier d'une discussion est vide : elle lit la branche principale
            return handler.send(200, {"texte": lancement.passer(wt, _prs(), avant), "recu": conversations.recu.premier(wt["chemin"]), "regles": regles.du_projet(projet)})
        if quoi == "echanges":
            if wt:
                conversations.copie.garder(wt["chemin"])
            messages, reste = conversations.copie.page(nom, avant)
            return handler.send(200, {"tache": nom, "messages": messages, "tronque": reste})
    except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
        commun.dire(f"contexte de {nom} : {type(exc).__name__}")  # son texte peut citer la conversation
        return handler.send(500, {"erreur": "illisible pour l'instant"})
    return handler.send(*INCONNU)


def reveiller(nom, message):
    """(la tâche, None), ou (None, pourquoi) : la réouverture part dans son unité, la page suit son départ comme celui d'une tâche neuve."""
    message = conversations.propre(message).strip()
    if not 0 < len(message) <= echanges.MAX_MESSAGE:
        return None, "message vide" if not message else "message de 12 000 caractères au plus"
    if err := depart.EN_ROUTE if depart.en_route(nom) else rouvrir.refus(nom):
        return None, err
    depart.ouvrir(nom)
    if err := lancer.in_unit(f"{reglages.PREFIXE}-rouvre-{nom}-{int(time.time())}", "rouvrir", nom, f"--consigne={message}"):
        depart.effacer(nom)
        return None, err
    gardees.expire_payload()
    return {"tache": nom}, None


def ecrire(handler, adresse):
    corps = handler.read_body()
    if corps is None:
        return None
    try:
        data = json.loads(corps)
        nom, geste = str(data.get("tache") or ""), GESTES.get(data.get("geste"))
    except (ValueError, AttributeError):
        return handler.send(400, {"erreur": "demande illisible"})
    if adresse == ICI + "rouvrir":
        fait, err = reveiller(nom, str(data.get("message") or ""))
        return handler.send(400, {"erreur": err}) if err else handler.send(200, fait)
    wt = _tache(nom)
    if adresse != ICI + "fiche" or not geste or not wt:  # une tâche finie se relit, elle ne se récrit plus
        return handler.send(*INCONNU)
    try:
        geste(nom, data)
    except ValueError as exc:
        return handler.send(400, {"erreur": str(exc)})
    return handler.send(200, _montrer(nom, wt))
