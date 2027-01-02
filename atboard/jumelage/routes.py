"""Les machines jumelées dans la page ; au propriétaire seul, lecture comprise :

    GET  /__versions/jumelage/etat        les machines, l'invitation ouverte, les capacités qui existent
    POST /__versions/jumelage/inviter     {"duree"} : un code neuf, et les lignes à coller sur la machine
    POST /__versions/jumelage/annuler     l'invitation ne vaut plus rien
    POST /__versions/jumelage/confirmer   {"id"} : cette machine montre le même nombre
    POST /__versions/jumelage/retirer     {"id"} : la refuse, ou la retire tout de suite
    POST /__versions/jumelage/accorder    {"id", "capacite", "oui"}
    POST /__versions/jumelage/arreter     {"id", "oui"} : ferme son navigateur, et n'en laisse rouvrir aucun ; faux : les agents reprennent
    GET  /__versions/jumelage/image/<machine>/<image>   ce qu'on y a vu en dernier"""

import json

from atboard.jumelage import capacites, registre, travaux
from atboard.socle import modules, reglages

ICI = "/__versions/jumelage/"


def brancher():
    modules.route("GET", ICI, _lire)
    modules.route("POST", ICI, _ecrire)


def lignes(code):
    """Ce qui se colle dans un terminal. Un fichier qu'on peut lire avant, jamais un programme passé à un interpréteur par un tuyau : il a une
    question à poser. « && » n'existe pas dans le PowerShell que porte Windows."""
    return _coller(" ".join(["jumeler", reglages.ORIGIN, code, *travaux.adresses()]))


def _coller(suite):
    adresse = f"{reglages.ORIGIN}/__machine/compagnon.py"
    return {"unix": f"mkdir -p ~/.atboard && curl -fsSo ~/.atboard/compagnon.py {adresse} && python3 ~/.atboard/compagnon.py {suite}",
            "windows": f'mkdir "$HOME\\.atboard" -Force | Out-Null; irm {adresse} -OutFile "$HOME\\.atboard\\compagnon.py"; py "$HOME\\.atboard\\compagnon.py" {suite}'}  # fmt: skip


def _machine(ident, m):
    return {"id": ident, **{cle: m[cle] for cle in ("etat", "infos", "duree", "depuis", "fin", "vu", "arretee", "en_cours", "journal")}, "en_ligne": registre.en_ligne(m),
            "nombre": registre.nombre(m["jeton"]) if m["etat"] == registre.ATTENTE else None, "dit": registre.FINS.get(m["raison"], ""),
            "capacites": [{"id": c, "nom": x.nom, "dit": x.dit, "accordee": c in m["capacites"], "manque": capacites.manque(m, c)} for c, x in capacites.LISTE.items() if capacites.branchee(c)],
            **({"navigateur": {**travaux.montrer(ident), "ligne": _accepter(m)}} if m["etat"] == registre.JUMELEE else {})}  # fmt: skip


def _accepter(m):
    """La ligne à coller là-bas si cette machine n'a pas encore dit oui au navigateur ; vide : c'est fait, ou ce projet n'a aucune adresse à ouvrir."""
    if travaux.NAVIGATEUR in m["accepte"] or not (siennes := travaux.adresses()):
        return ""
    return _coller(" ".join(["navigateur", *siennes]))["windows" if m["infos"]["famille"] == "windows" else "unix"]


def etat():
    travaux.ranger()
    return {"machines": [_machine(ident, m) for ident, m in registre.machines().items()], "invitation": registre.invitation(), "durees": list(registre.DUREES)}


def _accorder(data):
    if not capacites.branchee(data.get("capacite")):
        raise ValueError("cette capacité n'existe pas encore")
    registre.accorder(data.get("id"), data["capacite"], data.get("oui") is True)


def _inviter(data):
    code = registre.inviter(data.get("duree"))
    return {"code": code, "lignes": lignes(code)}


def _arreter(data):
    if data.get("id") not in registre.machines(registre.JUMELEE):
        raise ValueError("cette machine n'est plus jumelée")
    travaux.arreter(data["id"], data.get("oui") is not False)


GESTES = {"arreter": _arreter, "inviter": _inviter, "annuler": lambda _: registre.annuler(), "confirmer": lambda data: registre.confirmer(data.get("id")),
          "retirer": lambda data: registre.retirer(data.get("id")), "accorder": _accorder}  # fmt: skip


def _lire(handler, adresse):
    if not handler.proprietaire:
        return handler.send(403, {"erreur": "réservé au compte du propriétaire"})
    genre, _, quoi = adresse[len(ICI):].partition("/")
    if genre == "image":
        vue = travaux.image(*quoi.split("/")) if quoi.count("/") == 1 else None
        return handler.send(200, vue, "image/jpeg") if vue else handler.send(404, {"erreur": "inconnu"})
    return handler.send(200, etat()) if adresse == ICI + "etat" else handler.send(404, {"erreur": "inconnu"})


def _ecrire(handler, adresse):
    faire, brut = GESTES.get(adresse[len(ICI):]), handler.read_body()
    if brut is None:  # la réponse est déjà partie
        return None
    if not faire:
        return handler.send(404, {"erreur": "inconnu"})
    try:
        data = json.loads(brut or b"{}")
        fait = faire(data if isinstance(data, dict) else {})
    except (ValueError, OSError) as exc:
        return handler.send(400, {"erreur": str(exc) or type(exc).__name__})
    return handler.send(200, {**etat(), **(fait or {})})
