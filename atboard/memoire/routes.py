"""Les adresses de la mémoire du projet, au propriétaire seul, lecture comprise. Aucune n'écrit dans le dépôt.

    GET  /__versions/memoire/index                       les notes, ce qui est à vérifier, ce qu'elles disent des PR
    GET  /__versions/memoire/note?chemin=                une note : son texte, où mènent ses liens, qui la cite, son histoire
    GET  /__versions/memoire/chercher?q=                 celles où sont tous ces mots
    GET  /__versions/memoire/propositions                ce que les tâches en cours y changent
    GET  /__versions/memoire/proposition?tache=&chemin=  l'une d'elles, comparée
    GET  /__versions/memoire/dossiers                    où sont les notes, et où il pourrait y en avoir
    POST /__versions/memoire/dossiers                    {"dossiers": ["docs", …]}, ou null : ceux d'usage

`chemin` et `tache` ne servent qu'à retrouver un nom dans une liste déjà faite : une valeur inconnue répond 404."""

import json
import subprocess
import urllib.parse

from atboard.memoire import arbre, dossiers, index, notes, propositions
from atboard.socle import cache, commun, modules

ICI = "/__versions/memoire/"
RESERVE = (403, {"erreur": "réservé au compte du propriétaire"})
INCONNU = (404, {"erreur": "inconnu"})
DEMANDE_MAX = 200
_histoires = cache.Recents(100)


def brancher():
    modules.route("GET", ICI, lire)
    modules.route("POST", ICI, ecrire)


def tout(i):
    return {
        "commit": i.commit, "dossiers": i.dossiers, "coupe": i.coupe, "notes": [i.carte(n) for n in i.notes.values()], "avis": i.avis, "avis_coupes": len(i.avis) == index.AVIS_MAX,
        "prs": [{"chemin": n.chemin, "numero": numero, "dit": dit, "phrase": phrase} for n in i.notes.values() if n.statut != notes.CADUC for numero, dit, phrase in n.prs],
    }  # fmt: skip


def histoire(i, chemin):
    cle = i.commit, chemin
    if cle not in _histoires:
        lue = index.sans_echec("histoire d'une note", lambda: arbre.histoire(*cle), None)
        if lue is None:  # la note se lit quand même ; l'histoire se redemandera
            return []
        _histoires[cle] = lue
    return _histoires.get(cle) or []


def une(i, chemin):
    note = i.notes.get(chemin)
    if not note:
        return None
    texte = notes.decouper(notes.propre(arbre.lire([note.blob])[note.blob]))[1] if note.lue else ""
    return {**i.carte(note), "commit": i.commit, "texte": texte, "liens": {brut: {"genre": genre, "chemin": vers} for brut, (genre, vers) in i.liens[chemin].items()},
            "citee_par": sorted(i.citee_par.get(chemin, ())), "histoire": histoire(i, chemin)}  # fmt: skip


def ou(i):
    return {"dossiers": i.dossiers, "deduits": i.deduits, "choisis": i.choisis is not None, "offerts": i.offerts}


def _repondre(handler, faire):
    """(code, réponse) de `faire`, ou ce qui l'en empêche : git muet ou trop lent se dit, sans faire tomber la page."""
    try:
        return handler.send(*faire())
    except ValueError as exc:
        return handler.send(400, {"erreur": str(exc)[:300]})
    except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
        commun.dire(f"mémoire : {type(exc).__name__} : {str(exc)[:300]}")
        return handler.send(500, {"erreur": "le dépôt ne se lit pas pour l'instant"})


def lire(handler, adresse):
    if not handler.proprietaire:
        return handler.send(*RESERVE)
    quoi, dit = adresse[len(ICI):], urllib.parse.parse_qs(handler.path.partition("?")[2])
    mot = lambda cle: (dit.get(cle) or [""])[0]  # noqa: E731
    faire = {
        "index": lambda i: tout(i),
        "note": lambda i: une(i, mot("chemin")),
        "chercher": lambda i: i.chercher(mot("q")[:DEMANDE_MAX]),
        "propositions": lambda i: {"taches": propositions.lister(i)},
        "proposition": lambda i: propositions.comparer(i, mot("tache"), mot("chemin")),
        "dossiers": ou,
    }.get(quoi)
    if not faire:
        return handler.send(*INCONNU)

    def reponse():
        vu = faire(index.courant())
        return INCONNU if vu is None else (200, vu)

    return _repondre(handler, reponse)


def ecrire(handler, adresse):
    corps = handler.read_body(8192)
    if corps is None:
        return None
    if not handler.proprietaire:
        return handler.send(*RESERVE)
    if adresse != ICI + "dossiers":
        return handler.send(*INCONNU)

    def reponse():
        data = json.loads(corps or b"{}")
        if not isinstance(data, dict) or "dossiers" not in data:
            raise ValueError("demande invalide")
        dossiers.regler(data["dossiers"], (f.chemin for f in arbre.fichiers(arbre.tete())[0]))
        return 200, ou(index.courant())

    return _repondre(handler, reponse)
