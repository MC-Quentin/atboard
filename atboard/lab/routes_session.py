"""Les adresses d'une session en direct (lab/sessions.py). Les gardes sont dans lab/routes.py et le service : au propriétaire seul.

  À l'adresse de l'app :
    POST /__vue/lab/direct          {"jeton", "morceau", "moments", …} : un morceau de la session ; 409 si elle n'est plus attendue
  À l'adresse de la page :
    GET  /__versions/lab/session/<session>              sa synthèse, ses gestes, ses moments et ce que l'appareil n'a pas donné
    GET  /__versions/lab/session/<session>/<n>          où part le temps pendant ce moment, au format d'un profil ; 0 : toute la session
    POST /__versions/lab/utiliser         {"cible"} : une session libre ; ce navigateur la commence en ouvrant l'app, sans rien redemander
    POST /__versions/lab/session-effacer  {"session"}
"""

from atboard.lab import cibles, missions, sessions, synthese_session
from atboard.lab.metriques import PAGE

OCTETS_ENVOI = 1 << 20  # ce que laisse passer nginx à l'adresse de l'app


def recevoir(handler, jeton, data):
    try:
        return handler.send(200, missions.suivre(jeton, handler.vue, data))
    except ValueError as exc:
        return handler.send(400, {"erreur": str(exc)[:200]})


def lire(handler, quoi):
    _, ident, *reste = quoi.split("/")
    try:
        s = sessions.trouver(ident)
        if not reste:
            return handler.send(200, {"session": synthese_session.montree(s)})
        if len(reste) == 1 and reste[0].isdecimal() and len(reste[0]) < 6:
            return handler.send(200, {"profil": sessions.arbre(s, int(reste[0])), "autres": []})
    except RuntimeError as exc:
        return handler.send(404, {"erreur": str(exc)})
    return handler.send(404, {"erreur": "inconnu"})


def utiliser(handler, nom):
    """La demande d'une session libre, et l'accord qui va avec : c'est le propriétaire qui vient de toucher le bouton."""
    cible, _ = cibles.choisir(nom)
    if cible.genre != PAGE:
        raise RuntimeError("une session se fait dans une page web")
    d = missions.demander(cible, [{"scenario": sessions.SCENARIO, "protocole": sessions.PROTOCOLE}], consignes=[])
    cookie = missions.consentir(d["id"])
    if not cookie:
        raise missions.Refus("une session est déjà en cours")
    return handler.send(202, {"mission": missions.publique(d), "ouvrir": missions.adresse(cible)}, extra={"Set-Cookie": cookie})


def effacer(handler, ident):
    sessions.effacer(sessions.trouver(ident)["id"])
    return handler.send(200, {"etat": "efface"})
