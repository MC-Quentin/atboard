"""Les adresses des traces entières, de leur afficheur et de la page témoin ; au propriétaire seul, lecture comprise (les gardes : lab/routes.py, le service).

    GET  /__versions/lab/trace/<trace>.json.gz    la trace telle que Chrome l'a écrite
    GET  /__versions/lab/trace-comparer/<avant>/<après>   mène à la vue de l'afficheur qui met ces deux-là côte à côte
    GET  /__versions/lab/afficheur/…              Firefox Profiler (lab/afficheur.py)
    GET  /__versions/lab/temoin/…                 la page aux réponses connues, et la requête qu'elle attend 300 ms
    GET  /__vue/lab/temoin/…                      la même, à l'adresse de l'app : le navigateur piloté n'ouvre que celle-là
    POST /__versions/lab/trace-effacer            {"trace"}
    POST /__versions/lab/trace-reference          {"trace", "retirer"} : ne s'efface plus toute seule
    POST /__versions/joindre/~lab-trace           le corps = une trace enregistrée par Chrome ; passe par la porte des fichiers joints.
                                                  `X-atboard-Version` : main, une tâche en cours, ou « inconnue »
"""

import os
import time
import urllib.parse

from atboard.lab import afficheur, fiches, prendre_afficheur, traces, visee
from atboard.socle import reglages

ENVOI = "/__versions/joindre/~lab-trace"
TEMOIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "temoin")
FICHIERS = {"": "text/html; charset=utf-8", "temoin.js": "text/javascript; charset=utf-8", "ouvrier.js": "text/javascript; charset=utf-8"}
ATTENTE = 0.3  # s : la réponse connue de la requête du témoin


def publique(dit):
    return {**dit, "ouvrir": adresse(dit), "conditions": fiches.en_clair(dit)}


def _la(dit):
    """(adresse, nom) de cette trace. Une page qui montre un autre projet le nomme dans cette adresse (socle/voisins.py)."""
    return f"{afficheur.TRACE}{dit['id']}.json.gz" + (f"?projet={reglages.PREFIXE}" if reglages.CHEZ else ""), dit["nom"]


def adresse(dit):
    """Celle de l'afficheur, sur cette trace."""
    return afficheur.lien(*_la(dit))


def adresse_de_deux(avant, apres):
    return afficheur.lien_de_deux(_la(avant), _la(apres))


def etat():
    return {"traces": [publique(x) for x in traces.liste()], "afficheur": prendre_afficheur.veiller(), "choix": visee.choix()}


def lire(handler, quoi):
    genre, _, nom = quoi.partition("/")
    if genre == "afficheur":
        return afficheur.servir(handler, nom)
    if genre == "temoin":
        return _temoin(handler, nom)
    try:
        if genre == "trace" and nom.endswith(".json.gz"):
            with open(traces.chemin(nom.removesuffix(".json.gz")), "rb") as f:
                return handler.emettre_fichier(200, {"Content-Type": "application/gzip", "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Content-Length": str(os.fstat(f.fileno()).st_size)}, f)
        if genre == "trace-comparer" and nom.count("/") == 1:
            return handler.send(302, "", "text/plain; charset=utf-8", {"Location": adresse_de_deux(*map(traces.trouver, nom.split("/"))), "Cache-Control": "no-store"})
    except RuntimeError as exc:
        return handler.send(404, {"erreur": str(exc)})
    return handler.send(404, {"erreur": "inconnu"})


def _temoin(handler, nom):
    if nom == "attente":
        time.sleep(ATTENTE)
        return handler.send(200, "fait", "text/plain; charset=utf-8")
    if nom not in FICHIERS:
        return handler.send(404, {"erreur": "inconnu"})
    with open(f"{TEMOIN}/{nom or 'index.html'}", encoding="utf-8") as f:
        return handler.send(200, f.read(), FICHIERS[nom])


def recevoir(handler, _adresse):
    """Un fichier que le propriétaire importe. Il n'est pas lu ici, seulement déplié pour savoir s'il est entier : c'est l'afficheur, dans le navigateur, qui le lit."""
    corps = handler.corps()
    if corps is None:
        return None
    if not 0 < corps.reste <= traces.OCTETS:
        corps.vider(2 * traces.OCTETS)
        return handler.send(413, {"erreur": f"{traces.OCTETS >> 20} Mo au plus, compressée : enregistre moins longtemps"})
    ici = traces.neuf()
    try:
        with open(os.open(ici, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
            while corps.reste:
                if not (lu := corps.read(min(1 << 20, corps.reste))):
                    return handler.send(400, {"erreur": "fichier coupé en route"})
                f.write(lu)
        dit = lambda quoi: urllib.parse.unquote(handler.headers.get(f"X-atboard-{quoi}") or "")[:200]  # noqa: E731
        return handler.send(200, {"trace": publique(fiches.ranger(ici, dit("Nom"), "import", **fiches.dite(dit("Version"))))})
    except RuntimeError as exc:  # illisible, ou une version qui n'est à aucune tâche
        return handler.send(400, {"erreur": str(exc)})
    finally:
        traces.jeter(ici)
