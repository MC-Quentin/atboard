"""Revenir en arrière et lire le journal d'une livraison, dans le service de la page ; au propriétaire seul, lecture comprise :

    GET  /__versions/livraison/retour?composant=<nom>   la version d'avant de ce composant et ce que la remettre retire, ou pourquoi ce n'est pas possible
    POST /__versions/livraison/revenir                  {"composant", "de", "vers", "t", "accord": true} : l'accord de la remettre, et rien d'autre ; il
                                                        ne vaut que pour ces deux commits-là, un quart d'heure
    GET  /__versions/livraison/journal?id=<livraison>&tour=&depuis=   ce qui s'est écrit de plus dans son journal technique (livraison/journal.py)

L'outil sait ce qui revient (livraison/retour.py), pas comment : c'est la fonction `revenir` du module du projet (`modules.livraison`) qui remet la version, dans
un travail à elle, et note le résultat. Sans elle, la page n'offre pas le geste. Un retour ne demande rien à GitHub : c'est quand tout va mal qu'il sert."""

import json
import subprocess
import time
import urllib.parse

from atboard.livraison import journal, registre, retour
from atboard.socle import modules
from atboard.versions import gardees, livrer

ICI = "/__versions/livraison/"
RESERVE = (403, {"erreur": "réservé au compte du propriétaire"})
INCONNU = (404, {"erreur": "inconnu"})
SANS_MODULE = (409, {"erreur": "ce projet ne sait pas revenir en arrière depuis la page"})
CHANGE = "ce qui tourne a changé : relis ce qui revient"


def brancher():
    modules.route("GET", ICI, lire)
    modules.route("POST", ICI, ecrire)


def _tenu(nom):
    """Pourquoi ce composant ne peut pas revenir en arrière maintenant, ou None : une bascule l'occupe déjà."""
    if not (op := registre.en_route([nom])):
        return None
    quoi = "un retour en arrière" if registre.est_un_retour(op) else "une mise en production"
    return f"{quoi} de {nom} est en route : attends son résultat ; sans nouvelles pendant une heure, ce ne sera plus un obstacle"


def _proposer(nom, etat, livraisons, prs):
    vu = retour.proposer(nom, etat, livraisons, registre.lire(), prs)
    return {**vu, "refus": raison} if "refus" not in vu and (raison := _tenu(nom)) else vu


def proposer(nom):
    """(code, réponse) : ce que montre la page avant de demander l'accord."""
    if not modules.remetteur():
        return SANS_MODULE
    etat, livraisons, prs = livrer.relever()
    if not etat:
        return 409, {"erreur": "aucune livraison n'est connue"}
    return 200, {"retour": _proposer(nom, etat, livraisons, prs), "t": int(time.time())}


def revenir(data):
    """(code, réponse). L'accord du propriétaire : relit tout, ouvre l'opération au registre, puis passe la main au module."""
    nom, de, vers, vu = (data.get(k) for k in ("composant", "de", "vers", "t"))
    if not isinstance(nom, str) or not isinstance(vers, str) or not (de is None or isinstance(de, str)) or type(vu) is not int or data.get("accord") is not True:
        raise ValueError("demande invalide")
    remetteur = modules.remetteur()
    if not remetteur:
        return SANS_MODULE
    if not livrer.une_seule.acquire(blocking=False):
        return 409, {"erreur": "une autre livraison se prépare en ce moment : réessaie dans un instant"}
    try:
        etat, livraisons, prs = livrer.relever(frais=True, sans_github=True)
        if not etat:
            return 409, {"erreur": "plus aucune livraison n'est connue"}
        if any(op["id"] == registre.ident(vers, vu, retour=True) and nom in op["composants"] for op in registre.lire()):  # la même confirmation, reçue deux fois
            return 200, {"dit": "", "livraison": livrer.montrer(etat)}
        propose = _proposer(nom, etat, livraisons, prs)
        refus = (propose.get("refus") or (CHANGE if (propose["remplace"]["livre"], propose["vers"]["livre"]) != (de, vers) else None)
                 or (None if 0 <= time.time() - vu <= livrer.DELAI else "ton accord date de plus d'un quart d'heure : relis ce qui revient"))  # fmt: skip
        if refus:
            return 409, {"erreur": refus, "retour": propose, "t": int(time.time())}
        op = registre.ouvrir_retour(nom, propose["vers"], etat["production"], vu)
        dit, erreur = livrer.au_module(remetteur, {"id": op["id"], "commit": op["commit"], "composants": [nom], "version": op["vers"]["version"], "identite": op["vers"]["identite"],
                                                   "remplace": propose["remplace"], "production": op["production"], "accord": op["accord"]})  # fmt: skip
        if erreur:
            ici = next(x for x in registre.lire() if x["id"] == op["id"])
            if ici["composants"][nom]["etat"] == registre.EN_COURS:  # le module a pu dire autre chose avant d'échouer
                registre.noter(op["commit"], registre.ECHOUEE, [nom], message=f"rien n'est parti : {erreur}", intacte=True, temoin=registre.PAGE, ident_=op["id"])
        gardees.expire_payload()
        return (409, {"erreur": f"rien n'est parti : {erreur}", "livraison": livrer.montrer(etat)}) if erreur else (200, {"dit": dit, "livraison": livrer.montrer(etat)})
    finally:
        livrer.une_seule.release()


def _entier(texte):
    return int(texte) if texte.isascii() and texte.isdigit() and len(texte) < 16 else 0


def lire_journal(demande):
    """(code, réponse) : la livraison doit être au registre ; `journal` est None tant que rien n'y est écrit. `vivante` : il peut encore grandir."""
    op = next((x for x in registre.toutes() if x["id"] == demande("id")), None)
    if not op:
        return INCONNU
    etat = registre.etat_de(op)
    return 200, {"id": op["id"], "etat": etat, "genre": op.get("genre"), "vivante": etat in registre.ATTENDENT and not registre.sans_nouvelles(op),
                 "journal": journal.lire(op["id"], _entier(demande("tour")), _entier(demande("depuis")))}  # fmt: skip


def lire(handler, adresse):
    if not handler.proprietaire:
        return handler.send(*RESERVE)
    dite = urllib.parse.parse_qs(handler.path.partition("?")[2])
    demande, quoi = lambda cle: dite.get(cle, [""])[0], adresse[len(ICI):]  # fmt: skip
    try:
        return handler.send(*(proposer(demande("composant")) if quoi == "retour" else lire_journal(demande) if quoi == "journal" else INCONNU))
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as exc:
        return handler.send(409, {"erreur": str(exc)[:300] or type(exc).__name__})


def ecrire(handler, adresse):
    brut = handler.read_body()
    if brut is None:  # la réponse est déjà partie
        return None
    if adresse[len(ICI):] != "revenir":
        return handler.send(*INCONNU)
    try:
        data = json.loads(brut or b"{}")
        if not isinstance(data, dict):
            raise ValueError("demande invalide")
        return handler.send(*revenir(data))
    except ValueError as exc:
        return handler.send(400, {"erreur": str(exc)})
    except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
        return handler.send(409, {"erreur": str(exc)[:300] or type(exc).__name__})
