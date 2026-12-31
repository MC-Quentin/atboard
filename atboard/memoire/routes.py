"""Les adresses de la mémoire du projet, au propriétaire seul, lecture comprise.

    GET  /__versions/memoire/index                       les notes, ce qui est à vérifier, ce qu'elles disent des PR, les épingles
    GET  /__versions/memoire/note?chemin=                une note : son texte, où mènent ses liens, qui la cite, son histoire
    GET  /__versions/memoire/brute?chemin=               son texte entier, en-tête compris, pour le modifier
    GET  /__versions/memoire/origine?chemin=             ses passages, chacun avec son commit, et la PR et la tâche de chaque commit
    GET  /__versions/memoire/correction?chemin=          la correction toute prête de ce qu'elle dit d'une PR fusionnée, comparée
    GET  /__versions/memoire/chercher?q=                 celles où sont tous ces mots
    GET  /__versions/memoire/propositions                ce que les tâches en cours y changent, et les décisions des tâches finies
    GET  /__versions/memoire/proposition?tache=&chemin=  l'une d'elles, comparée à la note d'aujourd'hui
    GET  /__versions/memoire/tache?nom=                  les notes qu'a changées une tâche, une fois sur la branche principale
    GET  /__versions/memoire/transmis                    mot pour mot, ce que les notes épinglées donnent à un agent
    GET  /__versions/memoire/dossiers                    où sont les notes, et où il pourrait y en avoir
Rien de ce qui suit ne touche au dépôt :
    POST /__versions/memoire/dossiers                    {"dossiers": ["docs", …]}, ou null : ceux d'usage
    POST /__versions/memoire/comparer                    {"chemin", ou "dossier" et "titre", "texte"} : ce que ce texte changerait
    POST /__versions/memoire/preparer                    {"tache", "points", "chemin" ou "dossier"} : la note que feraient ces décisions
    POST /__versions/memoire/ecarter                     {"tache"} : ses décisions ne se proposent plus
    POST /__versions/memoire/refuser                     {"tache", "chemin", "apres", "annuler"} : cette version ne se propose plus
    POST /__versions/memoire/epingler                    {"chemin", "voulu"}
Et ceux-ci posent un commit sur la branche principale, au commit `commit` que la page a montré ; 409 et "bouge" si elle a avancé :
    POST /__versions/memoire/poser                       {"commit", "avant", "chemin", ou "dossier" et "titre", "texte", "tache"}
    POST /__versions/memoire/corriger                    {"commit", "avant", "chemin", "prs"} : la correction montrée, refaite ici
    POST /__versions/memoire/accepter                    {"commit", "tache", "chemin", "apres"}

`chemin`, `dossier` et `tache` ne servent qu'à retrouver un nom dans une liste déjà faite : une valeur inconnue ne mène à rien."""

import json
import subprocess
import urllib.parse

from atboard.memoire import arbre, corrections, decisions, dossiers, ecrire, epingles, index, notes, origines, propositions
from atboard.pr import github
from atboard.socle import cache, commun, modules, reglages

ICI = "/__versions/memoire/"
RESERVE = (403, {"erreur": "réservé au compte du propriétaire"})
INCONNU = (404, {"erreur": "inconnu"})
DEMANDE_MAX, CORPS_MAX = 200, 64 << 10
_histoires, _surs = cache.Recents(100), cache.Recents(2 * index.NOTES_MAX)
_pousser = None  # la poussée de « Poser sur main » (versions/poser.py) : la mémoire n'en a pas d'autre


def brancher(pousser=None):
    global _pousser
    _pousser = pousser
    modules.route("GET", ICI, lire)
    modules.route("POST", ICI, ecrire_)


# ── Lire ───────────────────────────────────────────────────────────────────────────────────────


def surs(i, siennes):
    """{(note, PR)} : ce que la note dit de cette PR se corrigerait sans doute possible, si la PR était fusionnée. Lu d'un seul lot."""
    paires = [(n, numero) for n in siennes for numero, _, _ in n.prs]
    neuves = [(n, numero) for n, numero in paires if (n.blob, numero) not in _surs]
    textes = arbre.lire(sorted({n.blob for n, _ in neuves}))
    for n, numero in neuves:
        try:
            _surs[n.blob, numero] = corrections.corriger(ecrire.ouvrir(textes[n.blob])[0], [numero]) is not None
        except ValueError:
            _surs[n.blob, numero] = False
    return {(n.chemin, numero) for n, numero in paires if _surs.get((n.blob, numero))}


def tout(i):
    disent = [n for n in i.notes.values() if n.prs and n.statut != notes.CADUC]
    sur = surs(i, disent)
    return {
        "commit": i.commit, "dossiers": i.dossiers, "coupe": i.coupe, "notes": [i.carte(n) for n in i.notes.values()], "avis": i.avis + propositions.arrivees(i), "avis_coupes": len(i.avis) == index.AVIS_MAX,
        "prs": [{"chemin": n.chemin, "numero": numero, "dit": dit, "phrase": phrase, "sur": (n.chemin, numero) in sur} for n in disent for numero, dit, phrase in n.prs],
        "epingles": epingles.choisies(),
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


def brute(i, chemin):
    if chemin not in i.notes:
        return None
    if reglages.TOUJOURS_PR:
        raise ValueError(ecrire.TOUJOURS_PR)
    note, texte, _ = ecrire.brute(i, chemin)
    if len(texte.encode()) > ecrire.OCTETS_ECRITS:
        raise ValueError(f"cette note est trop longue pour se modifier ici : {ecrire.OCTETS_ECRITS >> 10} Ko au plus")
    return {"chemin": chemin, "titre": note.titre, "commit": i.commit, "avant": note.blob, "texte": texte}


def origine(i, chemin):
    if chemin not in i.notes:
        return None
    if not i.notes[chemin].lue:
        raise ValueError("cette note est trop longue pour se lire ici")
    lus, avant = origines.passages(i, chemin), histoire(i, chemin)
    return {"chemin": chemin, "passages": lus, "coupe": len(lus) == arbre.PASSAGES, "histoire": avant, "commits": origines.de_commits(i, [*lus, *avant])}


def _corrigee(i, chemin, voulues=None):
    """(la note, ses octets corrigés, les PR corrigées), ou None. Seules celles que GitHub donne fusionnées ; `voulues` : celles qu'a montrées la page."""
    prs = github.github_prs()
    if prs is None:
        raise ValueError("GitHub ne répond pas : rien ne dit que cette PR est fusionnée")
    note, texte, forme = ecrire.brute(i, chemin)
    faites = {pr["number"] for pr in prs if pr["state"] == "MERGED"}
    certaines = surs(i, [note])
    numeros = [n for n, _, _ in note.prs if n in faites and (chemin, n) in certaines]
    if voulues is not None and sorted(numeros) != voulues:
        raise ecrire.Bouge("ce que GitHub dit de ces PR a changé : regarde de nouveau")
    texte = corrections.corriger(texte, numeros) if numeros else None
    return (note, ecrire.fermer(texte, forme), sorted(numeros)) if texte else None


def correction(i, chemin):
    fait = _corrigee(i, chemin) if chemin in i.notes else None
    if not fait:
        return None
    note, octets, numeros = fait
    return {"chemin": chemin, "geste": propositions.CHANGE, "commit": i.commit, "avant": note.blob, "prs": numeros, **propositions.montrer(i, chemin, arbre.lire([note.blob])[note.blob], octets),
            "empeche": ecrire.TOUJOURS_PR if reglages.TOUJOURS_PR else ""}  # fmt: skip


def proposees(i):
    ici = decisions.lister() if i.notes and not reglages.TOUJOURS_PR else []  # sans mémoire, rien à y garder
    return {"taches": propositions.lister(i), "finies": ici, "lieux": ecrire.lieux(i) if ici else []}


def transmis(_):
    texte, vues = epingles.transmis()
    return {"texte": texte, "notes": vues, "place": epingles.PLACE}


def ou(i):
    return {"dossiers": i.dossiers, "deduits": i.deduits, "choisis": i.choisis is not None, "offerts": i.offerts}


def _repondre(handler, faire):
    """(code, réponse) de `faire`, ou ce qui l'en empêche : git muet ou trop lent se dit, sans faire tomber la page."""
    try:
        return handler.send(*faire())
    except ecrire.Bouge as exc:
        return handler.send(409, {"erreur": str(exc), "bouge": True})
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
        "index": tout,
        "note": lambda i: une(i, mot("chemin")),
        "brute": lambda i: brute(i, mot("chemin")),
        "origine": lambda i: origine(i, mot("chemin")),
        "correction": lambda i: correction(i, mot("chemin")),
        "chercher": lambda i: i.chercher(mot("q")[:DEMANDE_MAX]),
        "propositions": proposees,
        "proposition": lambda i: propositions.comparer(i, mot("tache"), mot("chemin")),
        "tache": lambda i: (lambda vues: None if vues is None else {"notes": vues})(origines.de_tache(i, mot("nom"))),
        "transmis": transmis,
        "dossiers": ou,
    }.get(quoi)
    if not faire:
        return handler.send(*INCONNU)

    def reponse():
        vu = faire(index.courant())
        return INCONNU if vu is None else (200, vu)

    return _repondre(handler, reponse)


# ── Écrire ─────────────────────────────────────────────────────────────────────────────────────


class Demande(dict):
    """Ce qu'envoie la page : un champ d'une autre sorte que celle attendue vaut son absence."""

    def mot(self, cle):
        return self[cle] if isinstance(self.get(cle), str) else ""


def _cible(i, data):
    """(le chemin, l'objet qu'il a aujourd'hui, sa forme) : une note d'ici, ou une neuve."""
    if data.mot("chemin"):
        note, _, forme = ecrire.brute(i, data["chemin"])
        return note.chemin, note.blob, forme
    return ecrire.chemin_neuf(i, data.mot("dossier"), data.mot("titre")), "", (False, False)


def _comparer(i, data):
    chemin, avant, forme = _cible(i, data)
    vue = propositions.montrer(i, chemin, arbre.lire([avant])[avant] if avant else b"", ecrire.fermer(ecrire.recu(data.get("texte")), forme))
    return {"chemin": chemin, "commit": i.commit, "avant": avant, "geste": propositions.CHANGE if avant else propositions.AJOUTE, **vue}


def _poser(i, data):
    chemin, avant, forme = _cible(i, data)
    if avant != data.mot("avant"):
        raise ecrire.Bouge("cette note a changé depuis : rien n'est parti")
    octets, tache = ecrire.fermer(ecrire.recu(data.get("texte")), forme), data.mot("tache")
    suite, noter = (f"\n\n{decisions.message(tache)}", lambda commit: decisions.garder(commit, tache)) if tache else ("", None)
    titre = notes.lire(chemin, "", octets).titre
    return ecrire.poser(_pousser, i, chemin, avant, octets, f"Mémoire : {ecrire.nu(titre)}{suite}", noter)


def _corriger(i, data):
    voulues, chemin = data.get("prs"), data.mot("chemin")
    if not isinstance(voulues, list) or not voulues or not all(type(n) is int for n in voulues):
        raise ValueError("demande invalide")
    fait = _corrigee(i, chemin, sorted(voulues))
    if not fait:
        raise ValueError("cette note n'a plus rien à corriger")
    note, octets, numeros = fait
    dites = f"PR #{numeros[0]} : fusionnée." if len(numeros) == 1 else f"PR {commun.enumerer([f'#{n}' for n in numeros])} : fusionnées."
    return ecrire.poser(_pousser, i, chemin, data.mot("avant"), octets, f"Mémoire : {ecrire.nu(note.titre)}\n\n{dites}")


def _titre_de(tache):
    return commun.lire_json(f"{reglages.REGISTRE}/{tache}.json").get("titre") or tache if reglages.NAME_RE.match(tache) else tache


def _accepter(i, data):
    return propositions.accepter(_pousser, i, data.mot("tache"), data.mot("chemin"), data.mot("apres"), _titre_de(data.mot("tache")))


def _refuser(i, data):
    propositions.refuser(i, data.mot("tache"), data.mot("chemin"), data.mot("apres"), _titre_de(data.mot("tache")), data.get("annuler") is not True)
    return {"etat": "ouverte" if data.get("annuler") is True else "refusee"}


def _epingler(i, data):
    epingles.epingler(i, data.mot("chemin"), data.get("voulu") is True)
    return {"epingles": epingles.choisies()}


def _ecarter(_, data):
    decisions.ecarter(data.mot("tache"))
    return {"etat": "ecartee"}


def _regler(_, data):
    if "dossiers" not in data:
        raise ValueError("demande invalide")
    dossiers.regler(data["dossiers"], (f.chemin for f in arbre.fichiers(arbre.tete())[0]))
    return ou(index.courant())


def _preparer(i, data):
    points = data.get("points")
    return decisions.preparer(i, data.mot("tache"), points if isinstance(points, list) else [], data.mot("chemin"), data.mot("dossier"))


GESTES = {"dossiers": _regler, "comparer": _comparer, "preparer": _preparer, "ecarter": _ecarter, "refuser": _refuser, "epingler": _epingler}
POSENT = {"poser": _poser, "corriger": _corriger, "accepter": _accepter}  # sur la branche principale


def ecrire_(handler, adresse):
    corps = handler.read_body(CORPS_MAX)
    if corps is None:
        return None
    if not handler.proprietaire:
        return handler.send(*RESERVE)
    quoi = adresse[len(ICI):]
    if quoi not in GESTES and quoi not in POSENT:
        return handler.send(*INCONNU)

    def reponse():
        data = json.loads(corps or b"{}")
        if not isinstance(data, dict):
            raise ValueError("demande invalide")
        if quoi in GESTES:
            return 200, GESTES[quoi](index.courant(), Demande(data))
        if reglages.TOUJOURS_PR:
            raise ValueError(ecrire.TOUJOURS_PR)
        commit = POSENT[quoi](ecrire.a_jour(data.get("commit")), Demande(data))
        commun.dire(f"mémoire : {quoi}, commit {commit[:12]} sur {reglages.BRANCHE}")
        return 200, {"commit": commit}

    return _repondre(handler, reponse)
